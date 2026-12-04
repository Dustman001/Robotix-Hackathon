"""Live headless Claude Code tests. Require a logged-in `claude` CLI on PATH (uses subscription)."""

import shutil

import pytest
from pydantic import BaseModel

from investigator.llm.claude_cli import ClaudeCliClient

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(shutil.which("claude") is None, reason="claude CLI not on PATH"),
]

MODEL = "haiku"  # cheapest tier: these tests check the transport, not answer quality


class Echo(BaseModel):
    ok: bool
    word: str


class Count(BaseModel):
    marker_found: bool


async def test_live_structured_output() -> None:
    client = ClaudeCliClient("claude", MODEL, 120)
    result = await client.generate(
        system="Return the requested JSON object.", user='Return ok=true and word="hola".', schema=Echo
    )
    assert result.ok is True
    assert result.word.lower() == "hola"


async def test_live_large_stdin() -> None:
    prompt = "Filler sentence about clinical trials. " * 1600 + "\nThe secret marker is ZEBRA-42."
    assert len(prompt) > 60_000
    client = ClaudeCliClient("claude", MODEL, 180)
    result = await client.generate(
        system="Answer whether the text contains the marker ZEBRA-42.", user=prompt, schema=Count
    )
    assert result.marker_found is True


async def test_live_empty_setting_sources_arg_accepted() -> None:
    # If the empty "" argument were dropped on Windows, the CLI would treat the next flag as the
    # value of --setting-sources and fail; a successful probe proves it is passed through.
    assert await ClaudeCliClient("claude", MODEL, 120).probe() is True
