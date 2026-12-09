"""Resolve the provider choice for each review stage from settings and build the LLM clients."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field

from investigator.config import Settings
from investigator.domain import CLI_PROVIDER, LOCAL_PROVIDER, STAGES, ProviderChoice, ProviderName, Stage
from investigator.llm.anthropic_client import AnthropicLLM
from investigator.llm.base import LLMClient, LLMConfigError
from investigator.llm.claude_cli import ClaudeCliClient
from investigator.llm.gemini_client import GeminiLLM
from investigator.llm.local_client import LocalLLM
from investigator.llm.openai_client import OpenAILLM


@dataclass(frozen=True)
class StagePlan:
    """The default choice plus the stages mapped to another one (``INVESTIGATOR_STAGE_PROVIDERS``)."""

    default: ProviderChoice
    stages: Mapping[Stage, ProviderChoice] = field(default_factory=dict)

    @classmethod
    def single(cls, choice: ProviderChoice) -> StagePlan:
        return cls(default=choice)

    def choice_for(self, stage: Stage) -> ProviderChoice:
        return self.stages.get(stage, self.default)

    def distinct(self) -> list[ProviderChoice]:
        """Each choice once: the default first, then mapped stages in ``STAGES`` order (EC-14)."""
        seen = [self.default]
        for stage in STAGES:
            choice = self.stages.get(stage)
            if choice is not None and choice not in seen:
                seen.append(choice)
        return seen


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


def resolve_stages(settings: Settings) -> StagePlan:
    """The default choice plus each mapped stage's choice, validated before any paper is read.

    Raises ``LLMConfigError`` for the first misconfigured stage in ``STAGES`` order.
    """
    default = resolve_choice(settings)
    stages: dict[Stage, ProviderChoice] = {}
    for stage in STAGES:
        target = settings.stage_providers.get(stage)
        if target is None:
            continue
        provider = target.provider
        if provider == CLI_PROVIDER:
            model = target.model or settings.claude_cli_model
        elif provider == LOCAL_PROVIDER:
            model = target.model or settings.local_model
            if not settings.local_base_url:
                raise LLMConfigError(
                    provider,
                    f"stage {stage} uses the local provider but INVESTIGATOR_LOCAL_BASE_URL is not set",
                )
            if not model:
                raise LLMConfigError(
                    provider,
                    f"stage {stage} uses the local provider but no model is set "
                    "(INVESTIGATOR_LOCAL_MODEL or local:<model>)",
                )
            if stage == "figures" and not settings.local_supports_images:
                raise LLMConfigError(
                    provider,
                    "stage figures needs a model that reads images; the local model is text-only "
                    "unless INVESTIGATOR_LOCAL_SUPPORTS_IMAGES=true",
                )
        else:
            model = target.model or settings.model_for(provider)
            env = provider.upper()
            if not settings.api_key(provider):
                raise LLMConfigError(
                    provider, f"stage {stage} uses {provider} but INVESTIGATOR_{env}_API_KEY is not set"
                )
            if not model:
                raise LLMConfigError(
                    provider,
                    f"stage {stage} uses {provider} but no model is set "
                    f"(INVESTIGATOR_{env}_MODEL or {provider}:<model>)",
                )
        stages[stage] = ProviderChoice(provider=provider, model=model)
    return StagePlan(default=default, stages=stages)


def api_key_for(settings: Settings, provider: str) -> str | None:
    if provider == CLI_PROVIDER:
        return None
    return settings.api_key(provider)


def build_client(choice: ProviderChoice, api_key: str | None, settings: Settings) -> LLMClient:
    if choice.provider == "claude-cli":
        return ClaudeCliClient(settings.claude_cli_path, choice.model, settings.llm_timeout_s)
    if choice.provider == "local":
        return LocalLLM(
            settings.local_base_url,
            api_key,
            choice.model,
            settings.llm_timeout_s,
            mode=settings.local_structured_output,
            max_output_tokens=settings.local_max_output_tokens,
            repair_attempts=settings.local_repair_attempts,
            supports_images=settings.local_supports_images,
        )
    if not api_key:
        raise LLMConfigError(choice.provider, "Falta la clave de API del proveedor seleccionado")
    return _api_client(choice.provider, api_key, choice.model, settings.llm_timeout_s)


def build_clients(plan: StagePlan, settings: Settings) -> dict[ProviderChoice, LLMClient]:
    """One client per distinct (provider, model) in the plan."""
    return {
        choice: build_client(choice, api_key_for(settings, choice.provider), settings)
        for choice in plan.distinct()
    }
