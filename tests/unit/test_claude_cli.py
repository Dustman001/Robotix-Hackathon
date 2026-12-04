import json
import sys
import time
from pathlib import Path

import pytest
from pydantic import BaseModel

from investigator.llm.base import (
    LLMAuthError,
    LLMConfigError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
)
from investigator.llm.claude_cli import ClaudeCliClient

FAKE = str(Path(__file__).resolve().parents[1] / "fake_claude.py")


class Answer(BaseModel):
    ok: bool


@pytest.fixture
def log_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    log = tmp_path / "calls.jsonl"
    monkeypatch.setenv("FAKE_CLAUDE_LOG", str(log))
    return log


def _client(timeout: float = 30.0) -> ClaudeCliClient:
    return ClaudeCliClient([sys.executable, FAKE], "opus", timeout, retry_delay_s=0.01)


def _calls(log: Path) -> list[dict[str, object]]:
    return [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]


async def test_args_include_isolation_flags_and_no_bare(log_file: Path) -> None:
    await _client().generate(system="SYS", user="hello", schema=Answer)
    argv = _calls(log_file)[0]["argv"]
    assert isinstance(argv, list)
    assert "-p" in argv
    assert argv[argv.index("--setting-sources") + 1] == ""
    assert argv[argv.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in argv
    assert "--no-session-persistence" in argv
    assert argv[argv.index("--output-format") + 1] == "json"
    assert argv[argv.index("--system-prompt") + 1] == "SYS"
    assert argv[argv.index("--model") + 1] == "opus"
    assert json.loads(argv[argv.index("--json-schema") + 1])["properties"]["ok"]["type"] == "boolean"
    assert "--bare" not in argv


async def test_prompt_sent_via_stdin_not_argv(log_file: Path) -> None:
    prompt = "x" * 50_000
    await _client().generate(system="SYS", user=prompt, schema=Answer)
    call = _calls(log_file)[0]
    assert call["stdin_len"] == 50_000
    assert all(len(a) < 1000 for a in call["argv"])  # type: ignore[attr-defined]


async def test_structured_output_parsed(log_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_OUTPUT", '{"ok": false}')
    result = await _client().generate(system="s", user="u", schema=Answer)
    assert result == Answer(ok=False)


async def test_no_credential_maps_to_auth_error(log_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "no_credential")
    with pytest.raises(LLMAuthError) as exc:
        await _client().generate(system="s", user="u", schema=Answer)
    assert "/login" in exc.value.user_message


async def test_rate_limit_retried_once_then_raises(log_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "rate_limit")
    with pytest.raises(LLMRateLimitError):
        await _client().generate(system="s", user="u", schema=Answer)
    assert len(_calls(log_file)) == 2


async def test_rate_limit_once_then_succeeds(log_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "rate_limit_once")
    assert (await _client().generate(system="s", user="u", schema=Answer)).ok
    assert len(_calls(log_file)) == 2


async def test_timeout_kills_process(log_file: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "sleep")
    started = time.monotonic()
    with pytest.raises(LLMTimeoutError):
        await _client(timeout=1.0).generate(system="s", user="u", schema=Answer)
    # Not retried (timeouts aren't retried by the CLI adapter) and returned promptly after kill.
    assert time.monotonic() - started < 10
    assert len(_calls(log_file)) == 1


async def test_missing_binary_maps_to_config_error() -> None:
    client = ClaudeCliClient("definitely-not-a-real-claude-binary", "opus", 5)
    with pytest.raises(LLMConfigError):
        await client.generate(system="s", user="u", schema=Answer)


async def test_invalid_structured_output_maps_to_response_error(
    log_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "invalid")
    with pytest.raises(LLMResponseError):
        await _client().generate(system="s", user="u", schema=Answer)


async def test_non_json_output_maps_to_response_error(
    log_file: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("FAKE_CLAUDE_MODE", "nonjson")
    with pytest.raises(LLMResponseError):
        await _client().generate(system="s", user="u", schema=Answer)
