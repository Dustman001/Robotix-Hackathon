"""OpenAI backend: Responses API ``responses.parse`` with a Pydantic ``text_format``."""

from __future__ import annotations

import base64
import logging
from collections.abc import Sequence
from typing import Any

import openai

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

logger = logging.getLogger(__name__)

PROVIDER = "openai"


def _data_url(image: ImageInput) -> str:
    return f"data:{image.media_type};base64,{base64.b64encode(image.data).decode('ascii')}"


class OpenAILLM:
    name = PROVIDER

    def __init__(self, api_key: str, model: str, timeout_s: float) -> None:
        self.model = model
        self._client = openai.AsyncOpenAI(api_key=api_key, timeout=timeout_s, max_retries=2)
        self.usage = Usage()

    async def generate(
        self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput] = ()
    ) -> T:
        model_input: Any = user
        if images:
            parts: list[dict[str, str]] = [
                {
                    "type": "input_image",
                    "image_url": _data_url(image),
                }
                for image in images
            ]
            parts.append({"type": "input_text", "text": user})
            model_input = [{"role": "user", "content": parts}]
        try:
            resp = await self._client.responses.parse(
                model=self.model, instructions=system, input=model_input, text_format=schema
            )
        except (openai.AuthenticationError, openai.PermissionDeniedError) as err:
            raise LLMAuthError(
                PROVIDER, "La clave de OpenAI fue rechazada; revise INVESTIGATOR_OPENAI_API_KEY"
            ) from err
        except openai.NotFoundError as err:
            raise LLMConfigError(PROVIDER, f"OpenAI no reconoce el modelo {self.model}") from err
        except openai.RateLimitError as err:
            raise LLMRateLimitError(PROVIDER, "OpenAI limitó las solicitudes; inténtelo más tarde") from err
        except openai.APITimeoutError as err:
            raise LLMTimeoutError(PROVIDER, "OpenAI no respondió a tiempo") from err
        except openai.APIStatusError as err:
            logger.warning("openai status=%s request_id=%s", err.status_code, err.request_id)
            raise LLMError(
                PROVIDER, f"Error de OpenAI ({err.status_code})", retryable=err.status_code >= 500
            ) from err
        except openai.APIConnectionError as err:
            raise LLMError(PROVIDER, "No se pudo conectar con OpenAI", retryable=True) from err
        except ValueError as err:
            # parse() validates inside the SDK: truncated or non-JSON output raises pydantic's
            # ValidationError rather than returning output_parsed=None (CR-17).
            logger.warning("openai unparseable output model=%s error=%s", self.model, type(err).__name__)
            raise LLMResponseError(
                PROVIDER, "OpenAI devolvió datos que no cumplen el esquema (posiblemente truncados)"
            ) from err

        usage = getattr(resp, "usage", None)
        self.usage.add(getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None))
        for item in resp.output or []:
            for content in getattr(item, "content", None) or []:
                if getattr(content, "type", None) == "refusal":
                    raise LLMRefusalError(PROVIDER, "El modelo de OpenAI rechazó la solicitud")
        parsed = resp.output_parsed
        if parsed is None:
            raise LLMResponseError(PROVIDER, "OpenAI no devolvió datos estructurados")
        return parsed

    async def aclose(self) -> None:
        await self._client.close()
