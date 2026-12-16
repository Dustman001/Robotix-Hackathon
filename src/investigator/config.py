"""Application settings, read from ``INVESTIGATOR_*`` environment variables or ``.env``.

API keys are optional: without a key and model for any provider, the reviewer uses headless
Claude Code (``claude -p``) with its logged-in session. Keys are ``SecretStr`` and are only
unwrapped when an LLM client is built.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Any, Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from investigator.domain import PROVIDERS, STAGES, ChoiceProvider, ProviderName, Stage
from investigator.i18n import Language

STAGE_TARGET_PROVIDERS: tuple[ChoiceProvider, ...] = ("anthropic", "openai", "google", "claude-cli", "local")


class StageTarget(BaseModel):
    """The provider (and optional model override) one review stage uses."""

    model_config = ConfigDict(frozen=True)

    provider: ChoiceProvider
    model: str = ""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="INVESTIGATOR_", env_file=".env", extra="ignore")

    firecrawl_url: str = "http://localhost:3002"
    firecrawl_timeout_s: float = Field(default=90, gt=0, le=600)
    firecrawl_concurrency: int = Field(default=4, ge=1, le=16)

    claude_cli_path: str = "claude"
    claude_cli_model: str = "opus"

    llm_timeout_s: float = Field(default=180, gt=0, le=1800)
    llm_concurrency: int = Field(default=4, ge=1, le=16)

    anthropic_api_key: SecretStr | None = None
    anthropic_model: str = ""
    openai_api_key: SecretStr | None = None
    openai_model: str = ""
    google_api_key: SecretStr | None = None
    google_model: str = ""
    provider_priority: Annotated[list[ProviderName], NoDecode] = Field(
        default_factory=lambda: list(PROVIDERS)
    )

    # Per-stage providers: "claims=local,assess=claude-cli:opus"; unmapped stages use the default.
    stage_providers: Annotated[dict[Stage, StageTarget], NoDecode] = Field(default_factory=dict)

    # A local OpenAI-compatible server (llama.cpp, vLLM, LM Studio, Ollama), provider "local".
    local_base_url: str = ""
    local_model: str = ""
    local_api_key: SecretStr | None = None
    local_concurrency: int = Field(default=1, ge=1, le=16)
    local_supports_images: bool = False
    local_structured_output: Literal["auto", "schema", "prompt"] = "auto"
    local_max_output_tokens: int | None = Field(default=None, ge=256, le=200_000)
    local_repair_attempts: int = Field(default=1, ge=0, le=3)

    paper_concurrency: int = Field(default=2, ge=1, le=5)
    max_paper_chars: int = Field(default=250_000, ge=10_000, le=2_000_000)
    max_figure_pages: int = Field(default=12, ge=0, le=60)
    figure_dpi: int = Field(default=150, ge=72, le=300)
    max_data_checks: int = Field(default=15, ge=0, le=50)
    max_data_file_mb: int = Field(default=50, ge=1, le=500)
    max_code_chars: int = Field(default=200_000, ge=0, le=2_000_000)
    max_web_scrapes: int = Field(default=3, ge=0, le=10)

    # External verification of claims (plan v2, D-14): per-claim web searches + external/ docs.
    max_external_queries_per_claim: int = Field(default=2, ge=0, le=4)
    external_results_per_query: int = Field(default=3, ge=1, le=5)
    max_external_sources_per_paper: int = Field(default=30, ge=1, le=100)
    max_mismatch_searches: int = Field(default=3, ge=0, le=10)
    external_prompt_chars: int = Field(default=6000, ge=1000, le=20_000)

    max_source_chars: int = Field(default=15_000, ge=500, le=200_000)
    min_source_chars: int = Field(default=500, ge=0, le=10_000)

    log_level: str = "INFO"
    dossier_language: Language = "en"  # dossier-language: en | es

    @field_validator("provider_priority", mode="before")
    @classmethod
    def _parse_priority(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = [part.strip() for part in value.split(",") if part.strip()]
        if isinstance(value, list) and sorted(value) != sorted(PROVIDERS):
            raise ValueError(f"provider_priority must list each of {', '.join(PROVIDERS)} exactly once")
        return value

    @field_validator("stage_providers", mode="before")
    @classmethod
    def _parse_stages(cls, value: Any) -> Any:
        if not isinstance(value, str):
            return value
        stages: dict[str, StageTarget] = {}
        for item in (part.strip() for part in value.split(",")):
            if not item:
                continue
            if "=" not in item:
                raise ValueError(f"stage_providers item {item!r} must be stage=provider[:model]")
            stage, target = (part.strip() for part in item.split("=", 1))
            provider, _, model = (part.strip() for part in target.partition(":"))
            if stage not in STAGES:
                raise ValueError(f"unknown stage {stage!r} in stage_providers; stages: {', '.join(STAGES)}")
            if provider not in STAGE_TARGET_PROVIDERS:
                raise ValueError(
                    f"unknown provider {provider!r} for stage {stage!r}; "
                    f"providers: {', '.join(STAGE_TARGET_PROVIDERS)}"
                )
            if stage in stages:
                raise ValueError(f"stage {stage!r} is listed twice in stage_providers")
            stages[stage] = StageTarget.model_validate({"provider": provider, "model": model})
        return stages

    @field_validator("local_max_output_tokens", mode="before")
    @classmethod
    def _empty_is_none(cls, value: Any) -> Any:
        # .env.example leaves it blank, meaning "the server's default"
        return None if isinstance(value, str) and not value.strip() else value

    @field_validator("dossier_language", mode="before")
    @classmethod
    def _normalise_language(cls, value: Any) -> Any:
        # " ES " -> "es"; the Literal then rejects anything but en / es
        return value.strip().lower() if isinstance(value, str) else value

    @field_validator("local_base_url")
    @classmethod
    def _check_base_url(cls, value: str) -> str:
        value = value.strip()
        if value and not value.startswith(("http://", "https://")):
            raise ValueError("local_base_url must start with http:// or https://")
        parts = urlsplit(value)
        # it would show in errors, logs and the review (CR-2); a query or fragment also breaks the
        # SDK's path joining (it appends /models after it) and is where keys usually hide (CR-16)
        if parts.username or parts.password or parts.query or parts.fragment:
            raise ValueError(
                "local_base_url must be scheme://host[:port]/path with no credentials, query or fragment; "
                "put the key in INVESTIGATOR_LOCAL_API_KEY"
            )
        return value.rstrip("/")

    def api_key(self, provider: str) -> str | None:
        secret: SecretStr | None = getattr(self, f"{provider}_api_key", None)
        return secret.get_secret_value() if secret is not None else None

    def model_for(self, provider: str) -> str:
        return str(getattr(self, f"{provider}_model", "") or "")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
