from typing import Any

import pytest

from investigator.config import Settings
from investigator.domain import ProviderChoice
from investigator.llm import factory
from investigator.llm.claude_cli import ClaudeCliClient
from investigator.llm.openai_client import OpenAILLM


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for provider in ("ANTHROPIC", "OPENAI", "GOOGLE"):
        monkeypatch.delenv(f"INVESTIGATOR_{provider}_API_KEY", raising=False)
        monkeypatch.delenv(f"INVESTIGATOR_{provider}_MODEL", raising=False)
    monkeypatch.delenv("INVESTIGATOR_PROVIDER_PRIORITY", raising=False)


def _settings(**kw: Any) -> Settings:
    return Settings(_env_file=None, **kw)  # type: ignore[call-arg]


def test_resolve_prefers_priority_order() -> None:
    s = _settings(
        anthropic_api_key="sk-a",
        anthropic_model="claude-x",
        google_api_key="g-key",
        google_model="gemini-x",
        provider_priority=["google", "anthropic", "openai"],
    )
    assert factory.resolve_choice(s) == ProviderChoice(provider="google", model="gemini-x")


def test_resolve_skips_provider_without_model() -> None:
    s = _settings(openai_api_key="sk-o", anthropic_api_key="sk-a", anthropic_model="claude-x")
    assert factory.resolve_choice(s) == ProviderChoice(provider="anthropic", model="claude-x")


def test_resolve_falls_back_to_cli() -> None:
    s = _settings(claude_cli_model="sonnet")
    assert factory.resolve_choice(s) == ProviderChoice(provider="claude-cli", model="sonnet")
    assert factory.api_key_for(s, "claude-cli") is None


def test_build_client_cli_and_api() -> None:
    s = _settings(openai_api_key="sk-test", openai_model="gpt-x")
    cli = factory.build_client(ProviderChoice(provider="claude-cli", model="opus"), None, s)
    assert isinstance(cli, ClaudeCliClient)
    assert cli.model == "opus"
    api = factory.build_client(
        ProviderChoice(provider="openai", model="gpt-x"), factory.api_key_for(s, "openai"), s
    )
    assert isinstance(api, OpenAILLM)
