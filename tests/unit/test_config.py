import pytest
from pydantic import ValidationError

from investigator.config import Settings


def test_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    for key in ("INVESTIGATOR_PORT", "INVESTIGATOR_HOST"):
        monkeypatch.delenv(key, raising=False)
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.host == "127.0.0.1"
    assert s.port == 8765
    assert s.firecrawl_url == "http://localhost:3002"
    assert s.max_article_chars == 200_000
    assert s.max_active_analyses == 2
    assert "127.0.0.1:8765" in s.allowed_hosts


def test_env_override(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVESTIGATOR_MAX_FINDINGS", "7")
    monkeypatch.setenv("INVESTIGATOR_CLAUDE_CLI_MODEL", "sonnet")
    s = Settings(_env_file=None)  # type: ignore[call-arg]
    assert s.max_findings == 7
    assert s.claude_cli_model == "sonnet"


def test_out_of_range_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("INVESTIGATOR_LLM_CONCURRENCY", "0")
    with pytest.raises(ValidationError):
        Settings(_env_file=None)  # type: ignore[call-arg]
