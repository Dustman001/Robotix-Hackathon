from typing import Any

import pytest

from investigator.config import Settings
from investigator.domain import STAGES, ProviderChoice
from investigator.llm import factory
from investigator.llm.base import LLMConfigError
from investigator.llm.claude_cli import ClaudeCliClient
from investigator.llm.local_client import LocalLLM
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


# --- per-stage providers (Task 4) ---


@pytest.fixture(autouse=True)
def _clean_stage_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("STAGE_PROVIDERS", "LOCAL_BASE_URL", "LOCAL_MODEL", "LOCAL_API_KEY", "LOCAL_SUPPORTS_IMAGES"):
        monkeypatch.delenv(f"INVESTIGATOR_{key}", raising=False)


LOCAL = {"local_base_url": "http://127.0.0.1:1919/v1", "local_model": "gpt-oss-20b"}


def test_resolve_stages_empty_maps_nothing() -> None:
    plan = factory.resolve_stages(_settings(claude_cli_model="opus"))  # EC-1, AC-1
    assert plan.stages == {}
    assert plan.default == ProviderChoice(provider="claude-cli", model="opus")
    assert all(plan.choice_for(s) == plan.default for s in STAGES)
    assert plan.distinct() == [plan.default]


def test_resolve_stages_model_override_and_default_model() -> None:
    s = _settings(
        stage_providers="claims=local, queries=local:qwen3:30b, assess=claude-cli:sonnet", **LOCAL
    )  # AC-3
    plan = factory.resolve_stages(s)
    assert plan.choice_for("claims") == ProviderChoice(provider="local", model="gpt-oss-20b")
    assert plan.choice_for("queries") == ProviderChoice(provider="local", model="qwen3:30b")
    assert plan.choice_for("assess") == ProviderChoice(provider="claude-cli", model="sonnet")
    assert plan.choice_for("figures") == plan.default


def test_stage_on_unconfigured_api_provider_is_config_error() -> None:
    with pytest.raises(
        LLMConfigError, match="stage assess uses openai but INVESTIGATOR_OPENAI_API_KEY"
    ):  # EC-5
        factory.resolve_stages(_settings(stage_providers="assess=openai:gpt-x"))
    with pytest.raises(LLMConfigError, match="INVESTIGATOR_OPENAI_MODEL"):
        factory.resolve_stages(_settings(stage_providers="assess=openai", openai_api_key="sk-o"))


def test_stage_on_local_without_base_url_is_config_error() -> None:
    with pytest.raises(
        LLMConfigError, match="stage claims uses the local provider but INVESTIGATOR_LOCAL_BASE_URL"
    ):
        factory.resolve_stages(_settings(stage_providers="claims=local", local_model="m"))  # EC-5
    with pytest.raises(LLMConfigError, match="INVESTIGATOR_LOCAL_MODEL"):
        factory.resolve_stages(_settings(stage_providers="claims=local", local_base_url="http://h/v1"))


def test_figures_on_local_without_images_is_config_error() -> None:
    with pytest.raises(LLMConfigError, match="stage figures.*INVESTIGATOR_LOCAL_SUPPORTS_IMAGES"):  # EC-6
        factory.resolve_stages(_settings(stage_providers="figures=local", **LOCAL))
    plan = factory.resolve_stages(
        _settings(stage_providers="figures=local", local_supports_images=True, **LOCAL)
    )
    assert plan.choice_for("figures").provider == "local"


def test_first_error_in_stage_order_is_reported() -> None:
    s = _settings(stage_providers="assess=openai,claims=local")  # both bad: claims comes first in STAGES
    with pytest.raises(LLMConfigError, match="stage claims"):
        factory.resolve_stages(s)


def test_distinct_dedupes_same_provider_and_model() -> None:
    s = _settings(
        stage_providers="claims=local,queries=local,data=local:other,assess=claude-cli", **LOCAL
    )  # EC-14
    plan = factory.resolve_stages(s)
    assert plan.distinct() == [
        ProviderChoice(provider="claude-cli", model="opus"),
        ProviderChoice(provider="local", model="gpt-oss-20b"),
        ProviderChoice(provider="local", model="other"),
    ]
    clients = factory.build_clients(plan, s)
    assert list(clients) == plan.distinct()


def test_build_client_local() -> None:
    s = _settings(local_api_key="sk-l", local_repair_attempts=2, local_structured_output="prompt", **LOCAL)
    client = factory.build_client(
        ProviderChoice(provider="local", model="gpt-oss-20b"), factory.api_key_for(s, "local"), s
    )
    assert isinstance(client, LocalLLM)
    assert client.model == "gpt-oss-20b" and client.base_url == "http://127.0.0.1:1919/v1"
    assert client._client.api_key == "sk-l" and client._repair_attempts == 2 and client._mode == "prompt"
