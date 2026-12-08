"""Google Gemini backend: ``generate_content`` with ``response_schema``."""

from __future__ import annotations

import asyncio
import logging
import random
from collections.abc import Sequence
from typing import Any

import httpx2
from google import genai
from google.genai import errors as genai_errors
from google.genai import types

from investigator.llm.base import (
    ImageInput,
    LLMAuthError,
    LLMConfigError,
    LLMError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
    T,
    Usage,
)

logger = logging.getLogger(__name__)

PROVIDER = "google"


def _is_invalid_key(err: genai_errors.ClientError) -> bool:
    """Google answers a bad API key with 400 INVALID_ARGUMENT / reason API_KEY_INVALID (CR-23).

    Only the structured ``error.details[].reason`` counts, not the message text (CR-30).
    """
    if err.status == "UNAUTHENTICATED":
        return True
    if err.code != 400 or not isinstance(err.details, dict):
        return False
    error = err.details.get("error")
    details = error.get("details") if isinstance(error, dict) else None
    if not isinstance(details, list):
        return False
    return any(isinstance(d, dict) and d.get("reason") == "API_KEY_INVALID" for d in details)


class GeminiLLM:
    name = PROVIDER

    def __init__(self, api_key: str, model: str, timeout_s: float, *, retry_delay_s: float = 5.0) -> None:
        self.model = model
        self._retry_delay_s = retry_delay_s
        self._client = genai.Client(
            api_key=api_key, http_options=types.HttpOptions(timeout=int(timeout_s * 1000))
        )
        self.usage = Usage()

    async def generate(
        self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput] = ()
    ) -> T:
        try:
            return await self._generate_once(system=system, user=user, schema=schema, images=images)
        except LLMError as err:
            if not err.retryable:
                raise
            delay = self._retry_delay_s + random.uniform(0, 2)  # noqa: S311 - jitter
            logger.warning("gemini transient error; retrying once in %.1fs", delay)
            await asyncio.sleep(delay)
            return await self._generate_once(system=system, user=user, schema=schema, images=images)

    async def _generate_once(
        self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput]
    ) -> T:
        contents: Any = user
        if images:
            contents = [types.Part.from_bytes(data=i.data, mime_type=i.media_type) for i in images] + [user]
        config = types.GenerateContentConfig(
            system_instruction=system,
            response_mime_type="application/json",
            response_schema=schema,
        )
        try:
            resp = await self._client.aio.models.generate_content(
                model=self.model, contents=contents, config=config
            )
        except genai_errors.ClientError as err:
            if err.code in (401, 403) or _is_invalid_key(err):
                raise LLMAuthError(
                    PROVIDER, "La clave de Google fue rechazada; revise INVESTIGATOR_GOOGLE_API_KEY"
                ) from err
            if err.code == 404:
                raise LLMConfigError(PROVIDER, f"Google no reconoce el modelo {self.model}") from err
            if err.code == 429:
                raise LLMRateLimitError(
                    PROVIDER, "Google limitó las solicitudes; inténtelo más tarde"
                ) from err
            raise LLMError(PROVIDER, f"Error de Google ({err.code})", retryable=err.code == 408) from err
        except genai_errors.ServerError as err:
            raise LLMError(PROVIDER, f"Error de Google ({err.code})", retryable=True) from err
        except genai_errors.APIError as err:
            raise LLMError(PROVIDER, f"Error de Google ({err.code})", retryable=True) from err
        except (TimeoutError, httpx2.TimeoutException) as err:
            # google-genai's transport is httpx2; its timeouts are not TimeoutError (CR-2).
            raise LLMTimeoutError(PROVIDER, "Google no respondió a tiempo") from err
        except httpx2.TransportError as err:
            raise LLMError(PROVIDER, "No se pudo conectar con Google", retryable=True) from err
        except httpx2.HTTPError as err:
            # Redirect loops and undecodable bodies are RequestErrors but not TransportErrors.
            raise LLMError(PROVIDER, "Respuesta HTTP inválida de Google", retryable=True) from err
        except ValueError as err:
            # A 200 with a non-JSON body (proxy, captive portal) raises JSONDecodeError or
            # UnknownApiResponseError inside the SDK (CR-17).
            logger.warning("gemini unparseable response model=%s error=%s", self.model, type(err).__name__)
            raise LLMResponseError(
                PROVIDER, "Google devolvió una respuesta que no se pudo interpretar"
            ) from err

        meta = getattr(resp, "usage_metadata", None)
        self.usage.add(
            getattr(meta, "prompt_token_count", None), getattr(meta, "candidates_token_count", None)
        )
        parsed = resp.parsed
        if parsed is None:
            raise LLMResponseError(PROVIDER, "Google no devolvió datos estructurados")
        if isinstance(parsed, schema):
            return parsed
        try:
            return schema.model_validate(parsed)
        except ValueError as err:
            raise LLMResponseError(PROVIDER, "Google devolvió datos que no cumplen el esquema") from err

    async def aclose(self) -> None:
        await self._client.aio.aclose()
