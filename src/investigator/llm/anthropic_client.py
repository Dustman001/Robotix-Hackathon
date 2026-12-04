"""Anthropic (Claude API) backend: ``beta.messages.parse`` with structured output.

Per the claude-api skill: Opus 5.5 runs adaptive thinking by default (``thinking`` is not set;
``disabled`` is a 400), sampling parameters don't exist in SDK 2.x, and the server-side refusal
fallback (``fallbacks="default"``) is enabled for Opus/Sonnet 5.x models.
"""

from __future__ import annotations

import logging

import anthropic

from investigator.llm.base import (
    LLMAuthError,
    LLMConfigError,
    LLMError,
    LLMRateLimitError,
    LLMRefusalError,
    LLMResponseError,
    LLMTimeoutError,
    T,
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

    async def generate(self, *, system: str, user: str, schema: type[T]) -> T:
        try:
            resp = await self._client.beta.messages.parse(
                model=self.model,
                max_tokens=MAX_TOKENS,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_format=schema,
                betas=[FALLBACK_BETA],
                fallbacks="default",
            )
        except (anthropic.AuthenticationError, anthropic.PermissionDeniedError) as err:
            raise LLMAuthError(
                PROVIDER, "La clave de Anthropic fue rechazada; revísela en Configuración"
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
        except ValueError as err:
            # parse() validates the text against the schema inside the SDK, so truncated or
            # non-JSON output raises pydantic's ValidationError before stop_reason is visible (CR-17).
            logger.warning("anthropic unparseable output model=%s error=%s", self.model, type(err).__name__)
            raise LLMResponseError(
                PROVIDER, "Anthropic devolvió datos que no cumplen el esquema (posiblemente truncados)"
            ) from err

        if resp.stop_reason == "refusal":
            category = getattr(resp.stop_details, "category", None) if resp.stop_details else None
            logger.warning("anthropic refusal category=%s request_id=%s", category, resp._request_id)
            raise LLMRefusalError(PROVIDER, "El modelo de Anthropic rechazó la solicitud")
        if resp.stop_reason == "max_tokens":
            raise LLMResponseError(PROVIDER, "La respuesta de Anthropic quedó truncada")
        parsed = resp.parsed_output
        if parsed is None:
            raise LLMResponseError(PROVIDER, "Anthropic no devolvió datos estructurados")
        return parsed

    async def list_models(self) -> list[str]:
        return [m.id async for m in self._client.models.list()]

    async def aclose(self) -> None:
        await self._client.close()
