"""Live test against a local OpenAI-compatible server (e.g. llama.cpp serving gpt-oss-20b).

Runs only when INVESTIGATOR_LOCAL_BASE_URL and INVESTIGATOR_LOCAL_MODEL are set and the server
answers ``GET /models`` within 5 s.
"""

import os

import httpx
import pytest
from pydantic import BaseModel

from investigator.llm.local_client import LocalLLM

BASE_URL = os.environ.get("INVESTIGATOR_LOCAL_BASE_URL", "").rstrip("/")
MODEL = os.environ.get("INVESTIGATOR_LOCAL_MODEL", "")
TIMEOUT_S = 600  # a local model can take minutes for one answer


def _server_up() -> bool:
    if not (BASE_URL and MODEL):
        return False
    try:
        return httpx.get(f"{BASE_URL}/models", timeout=5).status_code < 500
    except httpx.HTTPError:
        return False


pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not _server_up(), reason="local LLM server not configured or not answering"),
]


class Answer(BaseModel):
    answer: str
    number: int


def _llm() -> LocalLLM:
    return LocalLLM(
        BASE_URL, os.environ.get("INVESTIGATOR_LOCAL_API_KEY"), MODEL, TIMEOUT_S, repair_attempts=1
    )


async def test_preflight_ok() -> None:
    llm = _llm()
    try:
        await llm.preflight()
    finally:
        await llm.aclose()


async def test_small_schema_in_auto_mode() -> None:
    llm = _llm()
    try:
        result = await llm.generate(
            system="You answer arithmetic questions.",
            user='What is 2 + 3? Put the number in "number" and one word describing it in "answer".',
            schema=Answer,
        )
        print(f"\nlocal LLM mode used: {llm._mode}; result: {result!r}; calls: {llm.usage.calls}")
        assert result.number == 5
    finally:
        await llm.aclose()
