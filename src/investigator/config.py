"""Application settings, read from ``INVESTIGATOR_*`` environment variables or ``.env``.

API keys are deliberately not configurable here: they are entered on the configuration page
and stored by :mod:`investigator.provider_settings`.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="INVESTIGATOR_", env_file=".env", extra="ignore")

    host: str = "127.0.0.1"
    port: int = Field(default=8765, ge=1, le=65535)

    firecrawl_url: str = "http://localhost:3002"
    firecrawl_timeout_s: float = Field(default=90, gt=0, le=600)
    firecrawl_concurrency: int = Field(default=4, ge=1, le=16)

    claude_cli_path: str = "claude"
    claude_cli_model: str = "opus"

    llm_timeout_s: float = Field(default=180, gt=0, le=1800)
    llm_concurrency: int = Field(default=4, ge=1, le=16)

    max_article_chars: int = Field(default=200_000, ge=100, le=2_000_000)
    max_findings: int = Field(default=25, ge=1, le=100)
    queries_per_finding: int = Field(default=2, ge=1, le=5)
    results_per_query: int = Field(default=3, ge=1, le=10)
    max_source_chars: int = Field(default=15_000, ge=500, le=200_000)
    min_source_chars: int = Field(default=500, ge=0, le=10_000)

    max_active_analyses: int = Field(default=2, ge=1, le=10)
    max_stored_analyses: int = Field(default=20, ge=1, le=500)

    data_dir: Path = Path("data")
    log_level: str = "INFO"

    @property
    def app_origin(self) -> str:
        return f"http://{self.host}:{self.port}"

    @property
    def allowed_origins(self) -> frozenset[str]:
        return frozenset({self.app_origin, f"http://localhost:{self.port}", f"http://127.0.0.1:{self.port}"})

    @property
    def allowed_hosts(self) -> frozenset[str]:
        return frozenset({f"{self.host}:{self.port}", f"localhost:{self.port}", f"127.0.0.1:{self.port}"})

    @property
    def settings_file(self) -> Path:
        return self.data_dir / "settings.json"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
