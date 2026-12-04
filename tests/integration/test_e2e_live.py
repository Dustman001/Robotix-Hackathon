"""End-to-end: real app (uvicorn) → LangGraph → headless Claude Code → real Firecrawl.

Uses an empty data dir, so no API keys are configured and the headless CLI is the provider.
Spends real subscription usage (≈ 1 + 2 × findings CLI calls); findings are capped at 5.
"""

import asyncio
import json
import os
import shutil
import socket
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
import uvicorn

from investigator import quotes
from investigator.app import create_app
from investigator.config import Settings

pytestmark = pytest.mark.integration

FIRECRAWL_URL = os.environ.get("INVESTIGATOR_FIRECRAWL_URL", "http://localhost:3002")
ARTICLE = (Path(__file__).resolve().parents[1] / "fixtures" / "sample_article.md").read_text(encoding="utf-8")
VERDICTS = {"supported", "contradicted", "mixed", "insufficient"}


def _firecrawl_up() -> bool:
    try:
        return httpx.get(f"{FIRECRAWL_URL}/", timeout=5).status_code == 200
    except httpx.HTTPError:
        return False


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


@pytest.fixture
async def server(tmp_path: Path) -> AsyncIterator[tuple[str, Any]]:
    port = _free_port()
    settings = Settings(
        _env_file=None,  # type: ignore[call-arg]
        port=port,
        data_dir=tmp_path / "data",
        firecrawl_url=FIRECRAWL_URL,
        max_findings=5,
        claude_cli_model=os.environ.get("INVESTIGATOR_E2E_MODEL", "sonnet"),
    )
    app = create_app(settings)
    srv = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    task = asyncio.create_task(srv.serve())
    while not srv.started:
        await asyncio.sleep(0.05)
    try:
        yield f"http://127.0.0.1:{port}", app
    finally:
        srv.should_exit = True
        await task


@pytest.mark.skipif(shutil.which("claude") is None, reason="claude CLI not on PATH")
@pytest.mark.skipif(not _firecrawl_up(), reason=f"Firecrawl not reachable at {FIRECRAWL_URL}")
async def test_e2e_live(server: tuple[str, Any]) -> None:
    base, app = server
    async with httpx.AsyncClient(base_url=base, timeout=httpx.Timeout(30, read=None)) as client:
        r = await client.post("/analyses", json={"text": ARTICLE}, headers={"Origin": base})
        assert r.status_code == 202, r.text
        analysis_id = r.json()["id"]

        events: list[dict[str, Any]] = []
        current: dict[str, str] = {}

        async def consume() -> None:
            async with client.stream("GET", f"/analyses/{analysis_id}/events") as resp:
                async for line in resp.aiter_lines():
                    if not line:
                        if "event" in current:
                            events.append({"event": current["event"], "data": json.loads(current["data"])})
                            if current["event"] in ("analysis_done", "analysis_failed"):
                                return
                        current.clear()
                    elif not line.startswith(":") and ":" in line:
                        k, v = line.split(":", 1)
                        current[k] = v.lstrip(" ")

        await asyncio.wait_for(consume(), timeout=15 * 60)

    types = [e["event"] for e in events]
    assert types[0] == "analysis_started"
    assert events[0]["data"]["provider"] == "claude-cli"
    assert types[-1] == "analysis_done", events[-1]

    findings = next(e["data"]["findings"] for e in events if e["event"] == "findings_extracted")
    assert len(findings) >= 3
    assert sum(f["quote_located"] for f in findings) >= len(findings) / 2
    for f in findings:
        if f["quote_located"]:
            start, end = f["span"]
            assert quotes.verify(f["quote"], ARTICLE[start:end])

    done = [e["data"] for e in events if e["event"] == "finding_done"]
    assert done, "no finding completed"
    assert all(d["verdict"] in VERDICTS for d in done)

    # Every displayed evidence quote must appear in its retrieved source text.
    analysis = app.state.registry.get(analysis_id)
    evidence_count = 0
    for result in analysis.results.values():
        by_id = {s.id: s for s in result.sources}
        for ev in result.evidence:
            evidence_count += 1
            assert ev.quote in by_id[ev.source_id].content  # displayed verbatim from the source (CR-1)
    assert evidence_count >= 1, "expected at least one verified evidence item"
