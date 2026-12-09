import asyncio
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest
import respx

from investigator import firecrawl
from investigator.domain import Source
from investigator.firecrawl import FirecrawlClient, SearchError, dedupe, url_allowed

BASE = "http://firecrawl.test"
LONG_MD = "Main study text. " * 100  # > 500 chars


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch: pytest.MonkeyPatch) -> None:
    """Resolve every host to a public address except names containing 'private'.

    Like ``getaddrinfo``, the host is IDNA-encoded first, so "a..b.com" raises ``UnicodeError``."""

    async def resolve_host(host: str, port: int) -> set[str]:
        host.encode("idna")
        return {"192.168.1.5"} if "private" in host else {"93.184.216.34"}

    monkeypatch.setattr(firecrawl, "resolve_host", resolve_host)


@pytest.fixture
async def client() -> AsyncIterator[FirecrawlClient]:
    async with httpx.AsyncClient(timeout=5) as http:
        yield FirecrawlClient(
            BASE, http, asyncio.Semaphore(4), max_source_chars=1000, min_source_chars=500, retry_delay_s=0.01
        )


def _result(
    url: str, markdown: str = LONG_MD, status: int = 200, description: str = "snippet text"
) -> dict[str, Any]:
    return {
        "url": url,
        "title": "Title " + url,
        "description": description,
        "markdown": markdown,
        "metadata": {"statusCode": status},
    }


@respx.mock
async def test_search_returns_page_sources_with_markdown(client: FirecrawlClient) -> None:
    route = respx.post(f"{BASE}/v1/search").respond(
        json={"success": True, "data": [_result("https://a.org/x")]}
    )
    sources = await client.search("aspirin trial", 3)
    assert len(sources) == 1
    s = sources[0]
    assert s.kind == "page" and s.content.startswith("Main study text")
    body = route.calls[0].request.content
    assert b'"scrapeOptions"' in body and b'"markdown"' in body and b'"limit":3' in body.replace(b" ", b"")


@respx.mock
async def test_blocked_page_falls_back_to_snippet(client: FirecrawlClient) -> None:
    respx.post(f"{BASE}/v1/search").respond(
        json={"success": True, "data": [_result("https://nejm.org/x", status=403)]}
    )
    (s,) = await client.search("q", 3)
    assert s.kind == "snippet" and s.content == "snippet text"


@respx.mock
async def test_short_markdown_falls_back_to_snippet(client: FirecrawlClient) -> None:
    respx.post(f"{BASE}/v1/search").respond(
        json={"success": True, "data": [_result("https://pmc.org/x", markdown="tiny")]}
    )
    (s,) = await client.search("q", 3)
    assert s.kind == "snippet"


@respx.mock
async def test_truncates_long_content_and_flags_it(client: FirecrawlClient) -> None:
    respx.post(f"{BASE}/v1/search").respond(
        json={"success": True, "data": [_result("https://a.org/long", markdown="y" * 5000)]}
    )
    (s,) = await client.search("q", 3)
    assert s.truncated is True and len(s.content) == 1000


@respx.mock
async def test_retries_once_on_503_then_succeeds(client: FirecrawlClient) -> None:
    route = respx.post(f"{BASE}/v1/search").mock(
        side_effect=[httpx.Response(503), httpx.Response(200, json={"success": True, "data": []})]
    )
    assert await client.search("q", 3) == []
    assert route.call_count == 2


@respx.mock
async def test_raises_search_error_after_second_failure(client: FirecrawlClient) -> None:
    route = respx.post(f"{BASE}/v1/search").mock(side_effect=httpx.ConnectError("down"))
    with pytest.raises(SearchError):
        await client.search("q", 3)
    assert route.call_count == 2


@respx.mock
async def test_client_error_not_retried(client: FirecrawlClient) -> None:
    route = respx.post(f"{BASE}/v1/search").respond(400, json={"success": False})
    with pytest.raises(SearchError):
        await client.search("q", 3)
    assert route.call_count == 1


def test_dedupe_normalises_urls() -> None:
    def src(url: str) -> Source:
        return Source(id="", url=url, title="t", content="c", kind="page", truncated=False)

    out = dedupe(
        [
            src("https://Example.org/a/"),
            src("https://example.org/a#section"),
            src("https://example.org/a?utm_source=x"),
            src("https://example.org/b"),
        ]
    )
    assert [s.url for s in out] == ["https://Example.org/a/", "https://example.org/b"]


@pytest.mark.parametrize(
    "url",
    [
        "ftp://x.com/file",
        "http://10.0.0.1/admin",
        "http://localhost:3002/",
        "http://intranet.local/",
        "http://private-host.example.com/",  # resolves to 192.168.1.5 in fake DNS
        "http://[::1]/",
        "javascript:alert(1)",
        "http://singlelabel/",
        "http://example.com:99999/x",  # CR-2: invalid ports are rejected, never raised
        "https://example.com:abc/",
        "http://[::1/x",  # CR-2: unclosed IPv6 bracket
        "http://a..b.com/x",  # CR-2: IDNA "label empty or too long" (UnicodeError)
        "http://" + "a" * 70 + ".com/",
        "https://­.com/",  # soft hyphen
        "http://．.com/",  # fullwidth dot
        # CR-30: a backslash makes WHATWG parsers (Firecrawl, browsers) fetch the private host
        "http://127.0.0.1\\@evil.com/",
        "http://localhost\\@evil.com/",
        "http://redis:6379\\@evil.com/",
        "http://169.254.169.254\\@evil.com/latest/meta-data",
        "http://user:pw@public.example.org/",  # any userinfo
        "http://public.example.org@evil.com/",
        "http://evil.com/a b",  # whitespace / control characters
        "http://loc\talhost/",
        "http://evil.com/\x7f",
    ],
)
async def test_url_guard_rejects_private_and_non_http(url: str) -> None:
    assert not await url_allowed(url)


async def test_url_guard_accepts_public_https() -> None:
    assert await url_allowed("https://pmc.ncbi.nlm.nih.gov/articles/PMC1/")
    assert await url_allowed("https://example.org/search?q=a%20b&x=%5C#frag")  # encoded forms are fine


@respx.mock
async def test_scrape_backslash_url_never_reaches_firecrawl(client: FirecrawlClient) -> None:
    route = respx.post(f"{BASE}/v1/scrape")
    assert await client.scrape("http://169.254.169.254\\@evil.com/latest/meta-data") is None
    assert not route.called


@respx.mock
async def test_disallowed_results_are_dropped(client: FirecrawlClient) -> None:
    respx.post(f"{BASE}/v1/search").respond(
        json={"success": True, "data": [_result("http://10.1.1.1/x"), _result("https://ok.org/y")]}
    )
    sources = await client.search("q", 3)
    assert [s.url for s in sources] == ["https://ok.org/y"]


@respx.mock
async def test_result_with_malformed_port_dropped_not_raised(client: FirecrawlClient) -> None:
    # CR-2: one bad result URL must not fail the search (and with it the paper)
    respx.post(f"{BASE}/v1/search").respond(
        json={"success": True, "data": [_result("https://x.org:abc/"), _result("https://ok.org/y")]}
    )
    sources = await client.search("q", 3)
    assert [s.url for s in sources] == ["https://ok.org/y"]


@respx.mock
@pytest.mark.parametrize("url", ["http://example.com:99999/supp", "http://[::1/x", "http://[abc/"])
async def test_scrape_malformed_url_returns_none(client: FirecrawlClient, url: str) -> None:
    # CR-2: rejected by the guard, and the log line after it must not raise either
    route = respx.post(f"{BASE}/v1/scrape")
    assert await client.scrape(url) is None
    assert not route.called


@respx.mock
async def test_result_with_unclosed_bracket_dropped_not_raised(client: FirecrawlClient) -> None:
    respx.post(f"{BASE}/v1/search").respond(
        json={"success": True, "data": [_result("http://[abc/"), _result("https://ok.org/y")]}
    )
    sources = await client.search("q", 3)
    assert [s.url for s in sources] == ["https://ok.org/y"]


def test_module_exposes_search_error() -> None:
    assert issubclass(firecrawl.SearchError, Exception)


@respx.mock
async def test_scrape_returns_markdown_source(client: FirecrawlClient) -> None:
    route = respx.post(f"{BASE}/v1/scrape").respond(
        json={
            "success": True,
            "data": {"markdown": LONG_MD, "metadata": {"statusCode": 200, "title": "Supp"}},
        }
    )
    source = await client.scrape("https://pmc.example.org/supp.pdf")
    assert source is not None and source.kind == "page" and source.title == "Supp"
    assert b'"url":"https://pmc.example.org/supp.pdf"' in route.calls[0].request.content.replace(b" ", b"")


@respx.mock
async def test_scrape_disallowed_url_not_called(client: FirecrawlClient) -> None:
    route = respx.post(f"{BASE}/v1/scrape").respond(json={"success": True, "data": {}})
    assert await client.scrape("http://localhost:8000/admin") is None
    assert await client.scrape("https://private.example.org/x") is None
    assert route.call_count == 0


@respx.mock
async def test_scrape_failure_raises_search_error(client: FirecrawlClient) -> None:
    respx.post(f"{BASE}/v1/scrape").respond(status_code=503)
    with pytest.raises(SearchError):
        await client.scrape("https://pmc.example.org/supp.pdf")
