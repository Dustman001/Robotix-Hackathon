"""Web context from Firecrawl: linked supplements, corrections/retractions, follow-up studies.

Context only (spec: never the basis of a verdict). Every failure becomes a ``WebSource`` with a
status and a reason; nothing here raises (plan: Failure design, "Firecrawl search / scrape").
Scrapes go through ``FirecrawlClient.scrape``, which applies the SSRF guard first.
"""

from __future__ import annotations

import logging
import re
from typing import Protocol
from urllib.parse import urlsplit

from investigator.collection import PaperInput
from investigator.domain import Source
from investigator.firecrawl import SearchError
from investigator.review_models import WebSource

logger = logging.getLogger(__name__)

_SUPPLEMENT_RE = re.compile(r"supplement|appendix|supporting|supplementary", re.IGNORECASE)
_CODE_HOSTS = ("github.com", "gitlab.com", "bitbucket.org")
SEARCH_LIMIT = 3


class WebClient(Protocol):
    calls: int

    async def search(self, query: str, limit: int) -> list[Source]: ...

    async def scrape(self, url: str) -> Source | None: ...


def _host(url: str) -> str:
    try:
        return (urlsplit(url).hostname or "").lower()
    except ValueError:
        return ""


def _from_source(source: Source, wid: str, purpose: str, min_chars: int) -> WebSource:
    if len(source.content) < min_chars:
        return WebSource(
            id=wid,
            url=source.url,
            title=source.title,
            purpose=purpose,
            status="unavailable",
            note=f"too little text retrieved ({len(source.content)} characters)",
        )
    return WebSource(
        id=wid, url=source.url, title=source.title, purpose=purpose, text=source.content, status="ok"
    )


async def _search(client: WebClient, query: str, prefix: str, start: int, purpose: str) -> list[WebSource]:
    try:
        results = await client.search(query, SEARCH_LIMIT)
    except SearchError as err:
        logger.warning("web search failed purpose=%s error=%s", purpose, err.user_message)
        return [
            WebSource(
                id=f"{prefix}{start}",
                url="",
                title=query,
                purpose=purpose,
                status="unavailable",
                note=err.user_message,
            )
        ]
    return [
        WebSource(
            id=f"{prefix}{start + i}", url=s.url, title=s.title, purpose=purpose, text=s.content, status="ok"
        )
        for i, s in enumerate(results)
    ]


async def gather_paper(
    paper: PaperInput, client: WebClient | None, *, max_scrapes: int, min_chars: int
) -> list[WebSource]:
    if client is None:
        return []
    sources: list[WebSource] = []

    def next_id() -> str:
        return f"W{len(sources) + 1}"

    scraped = 0
    for text, url in paper.links:
        host = _host(url)
        if any(host == h or host.endswith("." + h) for h in _CODE_HOSTS):
            sources.append(
                WebSource(
                    id=next_id(),
                    url=url,
                    title=text,
                    purpose="code repository",
                    status="not_retrieved",
                    note=(
                        "code repositories are not downloaded; "
                        "supplied code is read only when in the paper folder"
                    ),
                )
            )
            continue
        if not (_SUPPLEMENT_RE.search(text) or _SUPPLEMENT_RE.search(url)) or host == "doi.org":
            continue
        if scraped >= max_scrapes:
            sources.append(
                WebSource(
                    id=next_id(),
                    url=url,
                    title=text,
                    purpose="linked supplement",
                    status="skipped",
                    note=f"limit of {max_scrapes} scraped links reached",
                )
            )
            continue
        scraped += 1
        try:
            source = await client.scrape(url)
        except SearchError as err:
            sources.append(
                WebSource(
                    id=next_id(),
                    url=url,
                    title=text,
                    purpose="linked supplement",
                    status="unavailable",
                    note=err.user_message,
                )
            )
            continue
        if source is None:
            sources.append(
                WebSource(
                    id=next_id(),
                    url=url,
                    title=text,
                    purpose="linked supplement",
                    status="skipped",
                    note="address not allowed or no content",
                )
            )
            continue
        sources.append(_from_source(source, next_id(), "linked supplement", min_chars))

    query = f'"{paper.title}" correction OR retraction OR erratum'
    sources.extend(await _search(client, query, "W", len(sources) + 1, "corrections/retractions search"))
    return sources


async def gather_collection(papers: list[PaperInput], client: WebClient | None) -> list[WebSource]:
    if client is None:
        return []
    sources: list[WebSource] = []
    for paper in papers:
        query = f'"{paper.title}" replication OR follow-up OR validation'
        found = await _search(
            client, query, "WC", len(sources) + 1, f"follow-up studies for {paper.paper_id}"
        )
        sources.extend(found)
    return sources


def all_failed(sources: list[WebSource]) -> bool:
    """True when web calls were attempted and none returned usable content."""
    attempted = [s for s in sources if s.status in ("ok", "unavailable")]
    return bool(attempted) and not any(s.status == "ok" for s in attempted)
