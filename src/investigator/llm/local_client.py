"""Local OpenAI-compatible backend (llama.cpp, vLLM, LM Studio, Ollama) over Chat Completions.

Many local servers can't constrain decoding to a JSON schema: they answer ``response_format`` with
a 400 (the user's ``gpt-oss-20b`` server: "no constrained decoding"). In ``auto`` mode the client
tries ``response_format`` and switches to prompt-mode JSON for the rest of the run on evidence the
server can't enforce a schema: that 400, a reply that isn't JSON at all, or JSON that ignores the
schema twice in a row (a single wrong-shape reply is treated as a model slip and repaired). In prompt
mode the schema goes into the system prompt, the reply is validated here, and an invalid reply gets
up to ``repair_attempts`` follow-up turns quoting the validation error (plan D-6, D-7).
"""

from __future__ import annotations

import json
import logging
from collections.abc import Awaitable, Callable, Sequence
from typing import Any, Literal, cast

import openai
from pydantic import ValidationError

from investigator.llm.base import (
    ImageInput,
    LLMAuthError,
    LLMConfigError,
    LLMError,
    LLMRateLimitError,
    LLMRefusalError,
    LLMResponseError,
    LLMTimeoutError,
    T,
    Usage,
)
from investigator.llm.openai_client import _data_url

logger = logging.getLogger(__name__)

PROVIDER = "local"
PREFLIGHT_TIMEOUT_S = 10.0
MAX_ERROR_ECHO_CHARS = 2000
# Wrong-shape JSON replies in a row (no schema-path success between) before auto mode concludes the
# server only forces plain JSON mode and switches to prompt mode (CR-20)
SCHEMA_MISSES_BEFORE_SWITCH = 2
StructuredMode = Literal["auto", "schema", "prompt"]

_JSON_INSTRUCTION = (
    "\n\nReply with exactly one JSON object and nothing else. It must validate against this JSON Schema:\n"
)


_NO_COMPLETION = "the local LLM server returned a reply without a completion"
_TRUNCATED = (
    "the local model's answer was cut off; raise INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS "
    "or use a model with a longer output"
)


class _NoConstrainedDecoding(Exception):
    """The server rejected ``response_format`` (it can't constrain decoding to a schema)."""


def _extract_json(text: str) -> str:
    """The JSON object in a reply that may wrap it in a ```json fence or surrounding prose."""
    start, end = text.find("{"), text.rfind("}")
    return text[start : end + 1] if start != -1 and end > start else text.strip()


def _is_json_invalid(err: ValueError) -> bool:
    """The reply was not JSON at all (as opposed to JSON that failed the schema)."""
    if isinstance(err, ValidationError):
        errors = err.errors()
        return bool(errors) and errors[0].get("type") == "json_invalid"
    return False


def _is_malformed(err: ValueError) -> bool:
    """The reply itself is broken, not the model's JSON (CR-19). parse() reports a reply that fails
    the schema only as a pydantic ValidationError, so any other ValueError comes from reading the
    body (cut off by a proxy, even inside a UTF-8 character). A root-level ``json_type`` error means
    the content wasn't text, so there was no string to validate."""
    if not isinstance(err, ValidationError):
        return True
    errors = err.errors()
    return bool(errors) and errors[0].get("type") == "json_type" and not errors[0].get("loc")


def _is_json_object(text: str) -> bool:
    try:
        return isinstance(json.loads(_extract_json(text)), dict)
    except ValueError:
        return False


def _describe(err: ValueError) -> str:
    """The validation error for logs: type and first failing location, never the model's text."""
    if isinstance(err, ValidationError) and err.errors():
        first = err.errors()[0]
        return f"{type(err).__name__} at {'.'.join(str(p) for p in first.get('loc', ())) or '(root)'}"
    return type(err).__name__


def _tokens(value: Any) -> int | None:
    """A token count the server reported, or None: the SDK doesn't validate usage (CR-30)."""
    return value if isinstance(value, int) and not isinstance(value, bool) else None


def _has_completion(resp: Any) -> bool:
    """The reply has the shape generate() reads: a list of choices whose first has a message with
    string (or null) content. The SDK builds responses without validating them (CR-19)."""
    choices = getattr(resp, "choices", None)
    if not isinstance(choices, list) or not choices:
        return False
    message = getattr(choices[0], "message", None)
    if message is None or not hasattr(message, "content"):
        return False
    return message.content is None or isinstance(message.content, str)


class LocalLLM:
    name = PROVIDER

    def __init__(
        self,
        base_url: str,
        api_key: str | None,
        model: str,
        timeout_s: float,
        *,
        mode: StructuredMode = "auto",
        max_output_tokens: int | None = None,
        repair_attempts: int = 1,
        supports_images: bool = False,
    ) -> None:
        self.model = model
        self.base_url = base_url
        self.usage = Usage()
        self._mode: StructuredMode = mode
        self._max_output_tokens = max_output_tokens
        self._repair_attempts = repair_attempts
        self._schema_misses = 0
        self._supports_images = supports_images
        # No SDK retries: a slow local server would triple an already long timeout (D-10).
        self._client = openai.AsyncOpenAI(
            base_url=base_url, api_key=api_key or "local", timeout=timeout_s, max_retries=0
        )

    async def preflight(self) -> None:
        """Check the server answers and serves the model before any paper is read (D-9)."""
        try:
            page = await self._client.with_options(timeout=PREFLIGHT_TIMEOUT_S).models.list()
            ids = [str(getattr(m, "id", "")) for m in page.data]
        except openai.NotFoundError:
            logger.warning("local LLM server has no /models endpoint base_url=%s; continuing", self.base_url)
            return
        except (openai.AuthenticationError, openai.PermissionDeniedError) as err:
            raise LLMAuthError(
                PROVIDER, "the local LLM server rejected the API key; check INVESTIGATOR_LOCAL_API_KEY"
            ) from err
        except openai.APIConnectionError as err:  # includes APITimeoutError
            logger.error("local LLM not reachable base_url=%s error=%s", self.base_url, type(err).__name__)
            raise LLMConfigError(
                PROVIDER, f"the local LLM server is not reachable at {self.base_url}"
            ) from err
        except openai.APIStatusError as err:
            logger.error("local LLM preflight failed base_url=%s status=%s", self.base_url, err.status_code)
            raise LLMConfigError(
                PROVIDER, f"the local LLM server at {self.base_url} answered {err.status_code} to /models"
            ) from err
        except (openai.APIError, AttributeError, TypeError, ValueError) as err:
            # 200 with something that isn't a model list, e.g. a web UI's HTML (CR-3)
            logger.error(
                "local LLM preflight bad /models answer base_url=%s error=%s",
                self.base_url,
                type(err).__name__,
            )
            raise LLMConfigError(
                PROVIDER,
                f"the server at {self.base_url} did not answer /models like an OpenAI-compatible API; "
                "check INVESTIGATOR_LOCAL_BASE_URL (it usually ends in /v1)",
            ) from err
        if self.model not in ids:
            logger.error("local LLM model not served model=%s available=%s", self.model, ids[:10])
            raise LLMConfigError(
                PROVIDER,
                f"the local server does not serve model {self.model}; "
                f"available: {', '.join(ids[:10]) or 'none'}",
            )

    async def generate(
        self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput] = ()
    ) -> T:
        try:
            return await self._generate(system=system, user=user, schema=schema, images=images)
        except LLMError:
            raise
        except Exception as err:
            # stage handlers and summarize catch only LLMError, so a reply this client fails to
            # handle (or a bug in it) must not crash the run. ERROR with the type, traceback at
            # DEBUG: its messages may quote the reply (CR-27)
            logger.error("local LLM unexpected error model=%s error=%s", self.model, type(err).__name__)
            logger.debug("local LLM unexpected error", exc_info=True)
            raise LLMResponseError(
                PROVIDER, f"unexpected error in the local LLM client ({type(err).__name__})"
            ) from err

    async def _generate(self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput]) -> T:
        if images and not self._supports_images:
            raise LLMConfigError(
                PROVIDER, "the local model does not take images; set INVESTIGATOR_LOCAL_SUPPORTS_IMAGES=true"
            )
        content: Any = user
        if images:
            content = [{"type": "image_url", "image_url": {"url": _data_url(image)}} for image in images]
            content.append({"type": "text", "text": user})
        messages: list[dict[str, Any]] = [
            {"role": "system", "content": system},
            {"role": "user", "content": content},
        ]
        if self._mode != "prompt":
            try:
                resp = await self._call(
                    self._client.chat.completions.parse, messages=messages, response_format=schema
                )
            except _NoConstrainedDecoding as err:
                if self._mode == "schema":
                    raise LLMConfigError(
                        PROVIDER,
                        "the local server does not support structured output; "
                        "set INVESTIGATOR_LOCAL_STRUCTURED_OUTPUT=prompt",
                    ) from err
                self._switch_to_prompt("has no constrained decoding")
            except ValueError as err:  # parse() validates inside the SDK and raises on bad JSON
                if self._mode == "auto" and _is_json_invalid(err):
                    # not JSON at all: the server took response_format but didn't enforce it (CR-1).
                    # Prompt mode from now on; this reply doesn't count against repairs.
                    self._switch_to_prompt("accepted response_format but did not enforce it")
                elif not self._schema_miss():
                    # JSON of the wrong shape: a model slip until it repeats, so repair and keep
                    # constrained decoding (CR-14); schema mode always repairs
                    return await self._prompt_mode(messages, schema, invalid=("", err))
            else:
                choice = resp.choices[0]
                self._check_finish(choice)
                parsed = choice.message.parsed
                if parsed is not None:
                    self._schema_misses = 0
                    return cast(T, parsed)
                text = choice.message.content or ""
                blank = not text.strip()
                if self._switched_meanwhile():
                    pass  # redo fresh in prompt mode, without a repair (CR-26)
                elif self._mode == "auto" and not blank and not _is_json_object(text):
                    self._switch_to_prompt("returned free text instead of structured output")
                elif blank or not self._schema_miss():
                    # empty reply (no evidence either way) or a first wrong-shape one: repair
                    return await self._prompt_mode(
                        messages, schema, invalid=(text, ValueError("no structured output in the reply"))
                    )
        return await self._prompt_mode(messages, schema)

    def _switched_meanwhile(self) -> bool:
        """A concurrent request switched to prompt mode while this one awaited its reply (CR-26)."""
        return self._mode == "prompt"

    def _schema_miss(self) -> bool:
        """Count a wrong-shape JSON reply in auto mode; True once the client is in prompt mode (CR-20).

        A server that maps ``response_format`` to plain JSON mode never shows the model the schema,
        so it answers with JSON of its own shape every time; one slip from a real model doesn't.
        A reply to a request sent before a concurrent request switched is that same evidence, so it
        retries in prompt mode without being charged a repair (CR-26).
        """
        if self._mode == "prompt":
            return True
        if self._mode != "auto":
            return False
        self._schema_misses += 1
        if self._schema_misses < SCHEMA_MISSES_BEFORE_SWITCH:
            return False
        self._switch_to_prompt("returned JSON that ignores the schema twice in a row")
        return True

    def _switch_to_prompt(self, why: str) -> None:
        """One-way ``auto → prompt``; logs once per client (no await between check and set, CR-8)."""
        if self._mode == "auto":
            self._mode = "prompt"
            logger.warning("local LLM %s base_url=%s; using prompt-mode JSON", why, self.base_url)

    async def _prompt_mode(
        self,
        messages: list[dict[str, Any]],
        schema: type[T],
        *,
        invalid: tuple[str, ValueError] | None = None,
    ) -> T:
        """Schema in the system prompt, validation here, bounded repair turns (D-7)."""
        schema_text = json.dumps(schema.model_json_schema())
        turns = [
            {**messages[0], "content": messages[0]["content"] + _JSON_INSTRUCTION + schema_text},
            *messages[1:],
        ]
        repairs = 0
        while True:
            if invalid is not None:
                text, err = invalid
                if repairs >= self._repair_attempts:
                    raise LLMResponseError(
                        PROVIDER,
                        f"the local model did not return valid JSON for {schema.__name__} "
                        f"after {repairs + 1} attempt(s)",
                    ) from err
                repairs += 1
                logger.warning(
                    "local LLM invalid JSON model=%s attempt=%d/%d error=%s",
                    self.model,
                    repairs,
                    self._repair_attempts,
                    _describe(err),
                )
                turns += [
                    {"role": "assistant", "content": text},
                    {
                        "role": "user",
                        "content": f"Your reply was not valid: {str(err)[:MAX_ERROR_ECHO_CHARS]}. "
                        "Reply again with only the corrected JSON object.",
                    },
                ]
            resp = await self._call(self._client.chat.completions.create, messages=turns)
            choice = resp.choices[0]
            self._check_finish(choice)
            text = choice.message.content or ""  # gpt-oss puts its reasoning elsewhere: content only
            try:
                return schema.model_validate_json(_extract_json(text))
            except ValueError as err:  # pydantic ValidationError is a ValueError
                invalid = (text, err)

    def _check_finish(self, choice: Any) -> None:
        # content_filter: a refusal on every path, not invalid JSON to repair (CR-15)
        if getattr(choice.message, "refusal", None) or choice.finish_reason == "content_filter":
            raise LLMRefusalError(PROVIDER, "the local model declined the request")
        if choice.finish_reason == "length":
            logger.warning("local LLM output truncated model=%s", self.model)
            raise LLMResponseError(PROVIDER, _TRUNCATED)

    async def _call(self, method: Callable[..., Awaitable[Any]], **kwargs: Any) -> Any:
        if self._max_output_tokens is not None:
            kwargs["max_completion_tokens"] = self._max_output_tokens
        try:
            resp = await method(model=self.model, **kwargs)
        except ValueError as err:
            self.usage.add(None, None)  # the server answered: the call counts
            if _is_malformed(err):
                logger.warning("local LLM malformed reply model=%s error=%s", self.model, type(err).__name__)
                raise LLMResponseError(PROVIDER, _NO_COMPLETION) from err
            raise  # parse() got a reply but it failed the schema
        # parse() raises these itself on finish_reason "length" / "content_filter", before
        # _check_finish sees the reply (VD-3); they are OpenAIError, not APIError.
        except openai.LengthFinishReasonError as err:
            self._add_usage(err.completion)
            logger.warning("local LLM output truncated model=%s", self.model)
            raise LLMResponseError(PROVIDER, _TRUNCATED) from err
        except openai.ContentFilterFinishReasonError as err:
            self.usage.add(None, None)
            raise LLMRefusalError(PROVIDER, "the local model declined the request") from err
        except (openai.APIResponseValidationError, TypeError, AttributeError, RecursionError) as err:
            # a 200 that isn't a completion (an error object, HTML, absurd nesting, CR-29): the SDK
            # trips while reading it.
            # Must surface as an LLMError: stage handlers and summarize catch only those (CR-19)
            self.usage.add(None, None)
            logger.warning("local LLM malformed reply model=%s error=%s", self.model, type(err).__name__)
            raise LLMResponseError(PROVIDER, _NO_COMPLETION) from err
        except (openai.AuthenticationError, openai.PermissionDeniedError) as err:
            raise LLMAuthError(
                PROVIDER, "the local LLM server rejected the API key; check INVESTIGATOR_LOCAL_API_KEY"
            ) from err
        except openai.NotFoundError as err:
            raise LLMConfigError(
                PROVIDER,
                f"the local server does not serve model {self.model}; check INVESTIGATOR_LOCAL_MODEL",
            ) from err
        except openai.RateLimitError as err:
            raise LLMRateLimitError(PROVIDER, "the local LLM server is rate-limiting requests") from err
        except openai.BadRequestError as err:
            text = str(err).lower()
            # only a request that sent response_format can be refused for it (CR-5)
            if "response_format" in kwargs and ("response_format" in text or "json_schema" in text):
                raise _NoConstrainedDecoding from err
            logger.warning("local LLM status=400 model=%s", self.model)
            raise LLMError(PROVIDER, "the local LLM server rejected the request (400)") from err
        except openai.APIStatusError as err:
            logger.warning("local LLM status=%s model=%s", err.status_code, self.model)
            raise LLMError(
                PROVIDER,
                f"the local LLM server returned an error ({err.status_code})",
                retryable=err.status_code >= 500,
            ) from err
        except openai.APITimeoutError as err:
            raise LLMTimeoutError(
                PROVIDER, "the local model did not answer in time; raise INVESTIGATOR_LLM_TIMEOUT_S"
            ) from err
        except openai.APIConnectionError as err:
            raise LLMError(
                PROVIDER, f"could not connect to the local LLM server at {self.base_url}", retryable=True
            ) from err
        self._add_usage(resp)
        if not _has_completion(resp):  # e.g. "choices": [] or a string message (CR-19)
            logger.warning("local LLM reply without a completion model=%s", self.model)
            raise LLMResponseError(PROVIDER, _NO_COMPLETION)
        return resp

    def _add_usage(self, resp: Any) -> None:
        usage = getattr(resp, "usage", None)
        self.usage.add(
            _tokens(getattr(usage, "prompt_tokens", None)), _tokens(getattr(usage, "completion_tokens", None))
        )

    async def aclose(self) -> None:
        await self._client.close()
