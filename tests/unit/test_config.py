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


# --- per-stage providers and the local server (per-stage-providers Task 2) ---


@pytest.fixture
def clean_stage_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in (
        "INVESTIGATOR_STAGE_PROVIDERS",
        "INVESTIGATOR_LOCAL_BASE_URL",
        "INVESTIGATOR_LOCAL_MODEL",
        "INVESTIGATOR_LOCAL_API_KEY",
        "INVESTIGATOR_LOCAL_CONCURRENCY",
        "INVESTIGATOR_LOCAL_SUPPORTS_IMAGES",
        "INVESTIGATOR_LOCAL_STRUCTURED_OUTPUT",
        "INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS",
        "INVESTIGATOR_LOCAL_REPAIR_ATTEMPTS",
    ):
        monkeypatch.delenv(key, raising=False)


def test_stage_providers_default_empty(clean_stage_env: None) -> None:
    assert _settings().stage_providers == {}  # EC-1


def test_stage_providers_parsed_with_models(clean_stage_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    # AC-3, EC-4: the target splits on its first ":" only, so Ollama-style models survive
    monkeypatch.setenv(
        "INVESTIGATOR_STAGE_PROVIDERS", "claims=local, assess=claude-cli:opus,queries=local:qwen3:30b"
    )
    stages = _settings().stage_providers
    assert {k: (v.provider, v.model) for k, v in stages.items()} == {
        "claims": ("local", ""),
        "assess": ("claude-cli", "opus"),
        "queries": ("local", "qwen3:30b"),
    }


def test_stage_providers_unknown_stage_rejected(
    clean_stage_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INVESTIGATOR_STAGE_PROVIDERS", "claim=local")  # EC-2
    with pytest.raises(ValidationError, match=r"unknown stage 'claim'.*claims, figures"):
        _settings()


def test_stage_providers_unknown_provider_rejected(
    clean_stage_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INVESTIGATOR_STAGE_PROVIDERS", "claims=ollama")  # EC-3
    with pytest.raises(ValidationError, match=r"unknown provider 'ollama'.*claude-cli, local"):
        _settings()


def test_stage_providers_duplicate_rejected(clean_stage_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVESTIGATOR_STAGE_PROVIDERS", "claims=local,claims=claude-cli")
    with pytest.raises(ValidationError, match="listed twice"):
        _settings()


def test_stage_providers_missing_equals_rejected(
    clean_stage_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INVESTIGATOR_STAGE_PROVIDERS", "claims")
    with pytest.raises(ValidationError, match=r"must be stage=provider\[:model\]"):
        _settings()


def test_local_base_url_must_be_http(clean_stage_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVESTIGATOR_LOCAL_BASE_URL", "127.0.0.1:1919/v1")  # EC-18
    with pytest.raises(ValidationError, match="must start with http"):
        _settings()
    monkeypatch.setenv("INVESTIGATOR_LOCAL_BASE_URL", "http://127.0.0.1:1919/v1/")
    assert _settings().local_base_url == "http://127.0.0.1:1919/v1"


@pytest.mark.parametrize(
    "url",
    [
        "http://user:pass@127.0.0.1:1919/v1",
        "https://token@llm.example/v1",
        "http://127.0.0.1:1919/v1?api_key=SECRET",  # CR-16
        "http://127.0.0.1:1919/v1#tok=SECRET",
    ],
)
def test_local_base_url_with_credentials_rejected(
    clean_stage_env: None, monkeypatch: pytest.MonkeyPatch, url: str
) -> None:
    # CR-2: userinfo would show up in error messages, logs and the review output
    monkeypatch.setenv("INVESTIGATOR_LOCAL_BASE_URL", url)
    with pytest.raises(ValidationError, match="no credentials, query or fragment") as info:
        _settings()
    msg = str(info.value.errors()[0]["msg"])
    assert not any(secret in msg for secret in ("pass", "token", "SECRET"))


def test_local_defaults(clean_stage_env: None) -> None:
    s = _settings()
    assert (s.local_base_url, s.local_model, s.local_api_key) == ("", "", None)
    assert s.local_concurrency == 1 and s.local_supports_images is False
    assert s.local_structured_output == "auto" and s.local_repair_attempts == 1
    assert s.local_max_output_tokens is None


def test_local_api_key_is_secret(clean_stage_env: None, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVESTIGATOR_LOCAL_API_KEY", "sk-local-secret")
    s = _settings()
    assert "sk-local-secret" not in repr(s) and s.api_key("local") == "sk-local-secret"


def test_blank_local_values_from_env_example_parse(
    clean_stage_env: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    # a .env copied from .env.example leaves these keys blank
    for key in (
        "STAGE_PROVIDERS",
        "LOCAL_BASE_URL",
        "LOCAL_MODEL",
        "LOCAL_API_KEY",
        "LOCAL_MAX_OUTPUT_TOKENS",
    ):
        monkeypatch.setenv(f"INVESTIGATOR_{key}", "")
    s = _settings()
    assert s.stage_providers == {} and s.local_max_output_tokens is None and s.local_base_url == ""


def test_dossier_language_defaults_to_english(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("INVESTIGATOR_DOSSIER_LANGUAGE", raising=False)
    assert _settings().dossier_language == "en"


@pytest.mark.parametrize("value", ["es", " ES ", "Es"])
def test_dossier_language_from_env(monkeypatch: pytest.MonkeyPatch, value: str) -> None:
    monkeypatch.setenv("INVESTIGATOR_DOSSIER_LANGUAGE", value)
    assert _settings().dossier_language == "es"


def test_dossier_language_rejects_other_values(monkeypatch: pytest.MonkeyPatch) -> None:
    # EC-1
    monkeypatch.setenv("INVESTIGATOR_DOSSIER_LANGUAGE", "fr")
    with pytest.raises(ValidationError) as info:
        _settings()
    message = str(info.value)
    assert "dossier_language" in message and "'en'" in message and "'es'" in message
