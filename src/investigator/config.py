"""Application settings, read from ``INVESTIGATOR_*`` environment variables or ``.env``.

API keys are optional: without a key and model for any provider, the reviewer uses headless
Claude Code (``claude -p``) with its logged-in session. Keys are ``SecretStr`` and are only
unwrapped when an LLM client is built.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Annotated, Any

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from investigator.domain import PROVIDERS, ProviderName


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

    @field_validator("provider_priority", mode="before")
    @classmethod
    def _parse_priority(cls, value: Any) -> Any:
        if isinstance(value, str):
            value = [part.strip() for part in value.split(",") if part.strip()]
        if isinstance(value, list) and sorted(value) != sorted(PROVIDERS):
            raise ValueError(f"provider_priority must list each of {', '.join(PROVIDERS)} exactly once")
        return value

    def api_key(self, provider: str) -> str | None:
        secret: SecretStr | None = getattr(self, f"{provider}_api_key", None)
        return secret.get_secret_value() if secret is not None else None

    def model_for(self, provider: str) -> str:
        return str(getattr(self, f"{provider}_model", "") or "")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
