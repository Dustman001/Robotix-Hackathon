"""Live Firecrawl test. Requires Firecrawl at INVESTIGATOR_FIRECRAWL_URL (default localhost:3002)."""

import asyncio
import os

import httpx
import pytest

from investigator.firecrawl import FirecrawlClient, url_allowed

pytestmark = pytest.mark.integration

FIRECRAWL_URL = os.environ.get("INVESTIGATOR_FIRECRAWL_URL", "http://localhost:3002")


def _firecrawl_up() -> bool:
    try:
        return httpx.get(f"{FIRECRAWL_URL}/", timeout=5).status_code == 200
    except httpx.HTTPError:
        return False


@pytest.mark.skipif(not _firecrawl_up(), reason=f"Firecrawl not reachable at {FIRECRAWL_URL}")
async def test_live_search_returns_sources() -> None:
    async with httpx.AsyncClient(timeout=httpx.Timeout(90, connect=5)) as http:
        client = FirecrawlClient(
            FIRECRAWL_URL, http, asyncio.Semaphore(2), max_source_chars=15_000, min_source_chars=500
        )
        sources = await client.search("aspirin primary prevention cardiovascular randomized trial", 3)
    assert sources, "expected at least one source"
    for s in sources:
        assert await url_allowed(s.url)
        assert s.content.strip()
        assert s.kind in ("page", "snippet")
