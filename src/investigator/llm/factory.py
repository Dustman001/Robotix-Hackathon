"""Resolve the provider choice from settings and build its LLM client."""

from __future__ import annotations

from investigator.config import Settings
from investigator.domain import CLI_PROVIDER, ProviderChoice, ProviderName
from investigator.llm.anthropic_client import AnthropicLLM
from investigator.llm.base import LLMClient, LLMConfigError
from investigator.llm.claude_cli import ClaudeCliClient
from investigator.llm.gemini_client import GeminiLLM
from investigator.llm.openai_client import OpenAILLM


def _api_client(provider: ProviderName, api_key: str, model: str, timeout_s: float) -> LLMClient:
    if provider == "anthropic":
        return AnthropicLLM(api_key, model, timeout_s)
    if provider == "openai":
        return OpenAILLM(api_key, model, timeout_s)
    return GeminiLLM(api_key, model, timeout_s)


def resolve_choice(settings: Settings) -> ProviderChoice:
    """First provider in priority order with both a key and a model; else headless Claude Code."""
    for name in settings.provider_priority:
        model = settings.model_for(name)
        if settings.api_key(name) and model:
            return ProviderChoice(provider=name, model=model)
    return ProviderChoice(provider="claude-cli", model=settings.claude_cli_model)


def api_key_for(settings: Settings, provider: str) -> str | None:
    if provider == CLI_PROVIDER:
        return None
    return settings.api_key(provider)


def build_client(choice: ProviderChoice, api_key: str | None, settings: Settings) -> LLMClient:
    if choice.provider == "claude-cli":
        return ClaudeCliClient(settings.claude_cli_path, choice.model, settings.llm_timeout_s)
    if not api_key:
        raise LLMConfigError(choice.provider, "Falta la clave de API del proveedor seleccionado")
    return _api_client(choice.provider, api_key, choice.model, settings.llm_timeout_s)
