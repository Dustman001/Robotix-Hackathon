import pytest
from pydantic import ValidationError

from investigator.config import Settings


def _settings() -> Settings:
    return Settings(_env_file=None)  # type: ignore[call-arg]


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "INVESTIGATOR_PROVIDER_PRIORITY",
        "INVESTIGATOR_ANTHROPIC_API_KEY",
        "INVESTIGATOR_MAX_FIGURE_PAGES",
        "INVESTIGATOR_MAX_EXTERNAL_QUERIES_PER_CLAIM",
        "INVESTIGATOR_EXTERNAL_RESULTS_PER_QUERY",
        "INVESTIGATOR_MAX_EXTERNAL_SOURCES_PER_PAPER",
        "INVESTIGATOR_MAX_MISMATCH_SEARCHES",
        "INVESTIGATOR_EXTERNAL_PROMPT_CHARS",
    ):
        monkeypatch.delenv(key, raising=False)
    s = _settings()
    assert s.firecrawl_url == "http://localhost:3002"
    assert s.provider_priority == ["anthropic", "openai", "google"]
    assert s.paper_concurrency == 2
    assert s.max_figure_pages == 12
    assert s.max_data_checks == 15
    assert s.anthropic_api_key is None
    assert s.api_key("anthropic") is None
    assert s.max_external_queries_per_claim == 2
    assert s.external_results_per_query == 3
    assert s.max_external_sources_per_paper == 30
    assert s.max_mismatch_searches == 3
    assert s.external_prompt_chars == 6000


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVESTIGATOR_MAX_DATA_CHECKS", "7")
    monkeypatch.setenv("INVESTIGATOR_CLAUDE_CLI_MODEL", "sonnet")
    s = _settings()
    assert s.max_data_checks == 7
    assert s.claude_cli_model == "sonnet"


def test_out_of_range_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVESTIGATOR_LLM_CONCURRENCY", "0")
    with pytest.raises(ValidationError):
        _settings()


def test_priority_from_comma_list(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVESTIGATOR_PROVIDER_PRIORITY", "google, anthropic,openai")
    assert _settings().provider_priority == ["google", "anthropic", "openai"]


@pytest.mark.parametrize("value", ["google,google,openai", "anthropic,openai", "anthropic,openai,google,x"])
def test_priority_rejects_duplicates(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("INVESTIGATOR_PROVIDER_PRIORITY", value)
    with pytest.raises(ValidationError):
        _settings()


def test_api_key_is_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVESTIGATOR_OPENAI_API_KEY", "sk-very-secret-value")
    s = _settings()
    assert "sk-very-secret-value" not in repr(s)
    assert "sk-very-secret-value" not in str(s.model_dump())
    assert s.api_key("openai") == "sk-very-secret-value"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("INVESTIGATOR_MAX_EXTERNAL_QUERIES_PER_CLAIM", "5"),
        ("INVESTIGATOR_EXTERNAL_RESULTS_PER_QUERY", "0"),
        ("INVESTIGATOR_MAX_EXTERNAL_SOURCES_PER_PAPER", "101"),
        ("INVESTIGATOR_MAX_MISMATCH_SEARCHES", "11"),
        ("INVESTIGATOR_EXTERNAL_PROMPT_CHARS", "999"),
    ],
)
def test_external_limits_out_of_range_rejected(monkeypatch: pytest.MonkeyPatch, key: str, value: str) -> None:
    monkeypatch.setenv(key, value)
    with pytest.raises(ValidationError):
        _settings()
