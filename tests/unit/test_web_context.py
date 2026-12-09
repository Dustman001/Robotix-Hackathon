import asyncio
from pathlib import Path

import httpx
import pytest
from review_fixtures import make_paper

from investigator.collection import PaperInput, discover
from investigator.domain import Source
from investigator.firecrawl import FirecrawlClient, SearchError
from investigator.web_context import all_failed, gather_collection, gather_paper

TEXT = "Supplementary methods. " * 50


class FakeWeb:
    def __init__(self, *, fail_search: bool = False, fail_scrape: bool = False) -> None:
        self.fail_search = fail_search
        self.fail_scrape = fail_scrape
        self.scraped: list[str] = []
        self.queries: list[str] = []
        self.calls = 0

    async def search(self, query: str, limit: int) -> list[Source]:
        self.calls += 1
        self.queries.append(query)
        if self.fail_search:
            raise SearchError("search down")
        return [
            Source(
                id="",
                url="https://journal.org/erratum",
                title="Erratum",
                content=TEXT,
                kind="page",
                truncated=False,
            )
        ]

    async def scrape(self, url: str) -> Source | None:
        self.calls += 1
        self.scraped.append(url)
        if self.fail_scrape:
            raise SearchError("scrape down")
        if "localhost" in url:
            return None  # the real client's SSRF guard returns None
        return Source(id="", url=url, title="Supp", content=TEXT, kind="page", truncated=False)


def _paper(tmp_path: Path, links: list[tuple[str, str]]) -> PaperInput:
    make_paper(tmp_path / "papers", readme_links=links, with_data=False)
    return discover(tmp_path / "papers")[0]


async def test_supplement_links_scraped_up_to_max(tmp_path: Path) -> None:
    links = [(f"Supplementary appendix {i}", f"https://pmc.example.org/s{i}.pdf") for i in range(4)]
    links.append(("DOI", "https://doi.org/10.1/x"))
    web = FakeWeb()
    sources = await gather_paper(_paper(tmp_path, links), web, max_scrapes=2, min_chars=100)
    assert web.scraped == ["https://pmc.example.org/s0.pdf", "https://pmc.example.org/s1.pdf"]
    assert [s.status for s in sources[:4]] == ["ok", "ok", "skipped", "skipped"]
    assert sources[-1].purpose == "corrections/retractions search" and sources[-1].status == "ok"
    assert [s.id for s in sources] == [f"W{i}" for i in range(1, len(sources) + 1)]
    assert "correction OR retraction" in web.queries[0]


async def test_github_link_not_retrieved(tmp_path: Path) -> None:
    web = FakeWeb()
    sources = await gather_paper(
        _paper(tmp_path, [("CancerSEEKv1", "https://github.com/x/CancerSEEKv1")]),
        web,
        max_scrapes=3,
        min_chars=100,
    )
    assert sources[0].status == "not_retrieved" and web.scraped == []


async def test_search_failure_marks_unavailable(tmp_path: Path) -> None:
    web = FakeWeb(fail_search=True, fail_scrape=True)
    sources = await gather_paper(
        _paper(tmp_path, [("Appendix", "https://pmc.example.org/a.pdf")]), web, max_scrapes=3, min_chars=100
    )
    assert [s.status for s in sources] == ["unavailable", "unavailable"]
    assert all_failed(sources)


async def test_localhost_link_skipped(tmp_path: Path) -> None:
    web = FakeWeb()
    sources = await gather_paper(
        _paper(tmp_path, [("Supplement", "http://localhost:8000/supp")]), web, max_scrapes=3, min_chars=100
    )
    assert sources[0].status == "skipped" and sources[0].text == ""


@pytest.mark.parametrize("url", ["http://[::1/x", "https://a..b.com/x"])
async def test_malformed_readme_link_skipped_with_real_client(tmp_path: Path, url: str) -> None:
    # CR-2: an unclosed IPv6 bracket in a README link loses that link only; the paper isn't failed
    paper = _paper(tmp_path, [("Supplementary data", url)])
    async with httpx.AsyncClient(timeout=5) as http:
        client = FirecrawlClient("http://firecrawl.invalid", http, asyncio.Semaphore(1),
                                 max_source_chars=1000, min_source_chars=100)  # fmt: skip
        sources = await gather_paper(paper, client, max_scrapes=3, min_chars=100)
    # (the corrections search fails here: no Firecrawl server; that source is "unavailable")
    assert [s.status for s in sources if s.url == url] == ["skipped"]


async def test_short_page_unavailable(tmp_path: Path) -> None:
    web = FakeWeb()
    sources = await gather_paper(
        _paper(tmp_path, [("Appendix", "https://pmc.example.org/a.pdf")]),
        web,
        max_scrapes=3,
        min_chars=10_000,
    )
    assert sources[0].status == "unavailable" and "too little text" in sources[0].note


async def test_no_client_returns_empty(tmp_path: Path) -> None:
    paper = _paper(tmp_path, [("Appendix", "https://pmc.example.org/a.pdf")])
    assert await gather_paper(paper, None, max_scrapes=3, min_chars=100) == []
    assert await gather_collection([paper], None) == []


async def test_collection_search_per_paper(tmp_path: Path) -> None:
    web = FakeWeb()
    sources = await gather_collection([_paper(tmp_path, [])], web)
    assert sources[0].id == "WC1" and "follow-up" in web.queries[0]
