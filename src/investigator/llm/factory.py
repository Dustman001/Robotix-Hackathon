"""Build the LLM client for a provider choice, and list a provider's models."""

from __future__ import annotations

import asyncio
from typing import Protocol

from investigator.config import Settings
from investigator.domain import ProviderChoice, ProviderName
from investigator.llm.anthropic_client import AnthropicLLM
from investigator.llm.base import LLMAuthError, LLMClient, LLMConfigError, LLMError
from investigator.llm.claude_cli import ClaudeCliClient
from investigator.llm.gemini_client import GeminiLLM
from investigator.llm.openai_client import OpenAILLM

LIST_MODELS_TIMEOUT_S = 15.0


class _Lister(LLMClient, Protocol):
    async def list_models(self) -> list[str]: ...


def _api_client(provider: ProviderName, api_key: str, model: str, timeout_s: float) -> _Lister:
    if provider == "anthropic":
        return AnthropicLLM(api_key, model, timeout_s)
    if provider == "openai":
        return OpenAILLM(api_key, model, timeout_s)
    return GeminiLLM(api_key, model, timeout_s)


def build_client(choice: ProviderChoice, api_key: str | None, settings: Settings) -> LLMClient:
    if choice.provider == "claude-cli":
        return ClaudeCliClient(settings.claude_cli_path, choice.model, settings.llm_timeout_s)
    if not api_key:
        raise LLMConfigError(choice.provider, "Falta la clave de API del proveedor seleccionado")
    return _api_client(choice.provider, api_key, choice.model, settings.llm_timeout_s)


def _status_of(err: Exception) -> int | None:
    for attr in ("status_code", "code"):
        value = getattr(err, attr, None)
        if isinstance(value, int):
            return value
    return None


async def list_models(provider: ProviderName, api_key: str) -> list[str]:
    """List the provider's models with the given key.

    Raises ``LLMAuthError`` for a rejected key and ``LLMError`` for anything else (network,
    timeout, server error), so callers never see SDK-specific exceptions.
    """
    client = _api_client(provider, api_key, "", LIST_MODELS_TIMEOUT_S)
    try:
        return await asyncio.wait_for(client.list_models(), timeout=LIST_MODELS_TIMEOUT_S)
    except LLMError:
        raise
    except TimeoutError as err:
        raise LLMError(provider, "sin respuesta del proveedor (tiempo agotado)", retryable=True) from err
    except Exception as err:  # SDK-specific error types differ per provider; mapped by status code
        status = _status_of(err)
        if status in (400, 401, 403):
            raise LLMAuthError(provider, "clave inválida") from err
        if status is None:
            raise LLMError(provider, "sin conexión con el proveedor", retryable=True) from err
        raise LLMError(provider, f"error del proveedor ({status})", retryable=status >= 500) from err
    finally:
        await client.aclose()
