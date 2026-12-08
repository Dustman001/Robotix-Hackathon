"""Anthropic (Claude API) backend: ``beta.messages.create`` with ``output_config.format``.

The response is validated here rather than with ``beta.messages.parse``: ``parse`` validates
inside the SDK, so a refusal or a truncated answer that carries text surfaces as a pydantic
error before ``stop_reason`` can be read (CR-22). Here ``stop_reason`` is checked first.

Per the claude-api skill: Opus 5.5 runs adaptive thinking by default (``thinking`` is not set;
``disabled`` is a 400), sampling parameters don't exist in SDK 2.x, and the server-side refusal
fallback (``fallbacks="default"``) is enabled for Opus/Sonnet 5.x models.
"""

from __future__ import annotations

import base64
import logging
from collections.abc import Sequence
from typing import Any

import anthropic
import pydantic
from anthropic.types.beta import BetaTextBlock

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

PROVIDER = "anthropic"
FALLBACK_BETA = "server-side-fallback-2026-07-01"
MAX_TOKENS = 16_000


class AnthropicLLM:
    name = PROVIDER

    def __init__(self, api_key: str, model: str, timeout_s: float) -> None:
        self.model = model
        self._client = anthropic.AsyncAnthropic(api_key=api_key, timeout=timeout_s, max_retries=2)
        self.usage = Usage()

    async def generate(
        self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput] = ()
    ) -> T:
        content: Any = user
        if images:
            content = [
                {
                    "type": "image",
                    "source": {
                        "type": "base64",
                        "media_type": image.media_type,
                        "data": base64.b64encode(image.data).decode("ascii"),
                    },
                }
                for image in images
            ] + [{"type": "text", "text": user}]
        try:
            resp = await self._client.beta.messages.create(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": content}],
                output_config={
                    "format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)}
                },
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as err:
            raise LLMAuthError(
                PROVIDER, "La clave de Anthropic fue rechazada; revise INVESTIGATOR_ANTHROPIC_API_KEY"
            ) from err
        except anthropic.NotFoundError as err:
            raise LLMConfigError(PROVIDER, f"Anthropic no reconoce el modelo {self.model}") from err
        except anthropic.RateLimitError as err:
            raise LLMRateLimitError(
                PROVIDER, "Anthropic limitó las solicitudes; inténtelo más tarde"
            ) from err
        except anthropic.APITimeoutError as err:
            raise LLMTimeoutError(PROVIDER, "Anthropic no respondió a tiempo") from err
        except anthropic.APIStatusError as err:
            logger.warning("anthropic status=%s request_id=%s", err.status_code, err.request_id)
            raise LLMError(
                PROVIDER, f"Error de Anthropic ({err.status_code})", retryable=err.status_code >= 500
            ) from err
        except anthropic.APIConnectionError as err:
            raise LLMError(PROVIDER, "No se pudo conectar con Anthropic", retryable=True) from err

        usage = getattr(resp, "usage", None)
        self.usage.add(getattr(usage, "input_tokens", None), getattr(usage, "output_tokens", None))
        if resp.stop_reason == "refusal":
            category = getattr(resp.stop_details, "category", None) if resp.stop_details else None
            logger.warning("anthropic refusal category=%s request_id=%s", category, resp._request_id)
            raise LLMRefusalError(PROVIDER, "El modelo de Anthropic rechazó la solicitud")
        if resp.stop_reason == "max_tokens":
            raise LLMResponseError(PROVIDER, "La respuesta de Anthropic quedó truncada")
        text = next((b.text for b in resp.content if isinstance(b, BetaTextBlock)), None)
        if text is None:
            raise LLMResponseError(PROVIDER, "Anthropic no devolvió datos estructurados")
        try:
            return schema.model_validate_json(text)
        except pydantic.ValidationError as err:
            logger.warning(
                "anthropic output failed schema model=%s stop_reason=%s request_id=%s",
                self.model,
                resp.stop_reason,
                resp._request_id,
            )
            raise LLMResponseError(PROVIDER, "Anthropic devolvió datos que no cumplen el esquema") from err

    async def aclose(self) -> None:
        await self._client.close()
