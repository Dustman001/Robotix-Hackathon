"""Client for the local self-hosted Firecrawl (search + inline scrape).

Verified 2026-12-02: ``POST /v1/search`` with ``scrapeOptions`` returns per result ``url``,
``title``, ``description``, ``markdown`` and ``metadata.statusCode``; publishers often answer
403 or return little text, so those results fall back to the search snippet.
"""

from __future__ import annotations

import asyncio
import ipaddress
import logging
import random
import socket
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from investigator.domain import Source

logger = logging.getLogger(__name__)

DNS_TIMEOUT_S = 5.0
_BLOCKED_SUFFIXES = (".local", ".internal", ".localhost", ".lan", ".home", ".corp")


class SearchError(Exception):
    """Firecrawl search failed; ``user_message`` is safe to show."""

    def __init__(self, user_message: str) -> None:
        super().__init__(user_message)
        self.user_message = user_message


def _is_public_ip(value: str) -> bool:
    ip = ipaddress.ip_address(value)
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


async def url_allowed(url: str) -> bool:
    """SSRF guard: http(s) only, a real public hostname that doesn't resolve to a private address."""
    # CR-30: Python and WHATWG parsers (Firecrawl's Node engines, browsers) must agree on the host.
    # "http://127.0.0.1\@evil.com/" is evil.com to urlsplit but 127.0.0.1 to WHATWG, which reads
    # "\" as "/"; urlsplit also silently drops tabs and newlines. Reject both, and any userinfo.
    if any(c == "\\" or ord(c) <= 0x20 or ord(c) == 0x7F for c in url):
        return False
    try:
        parts = urlsplit(url)
        port = parts.port  # raises ValueError for "x.org:abc" or ":99999" (CR-2)
    except ValueError:
        return False
    if parts.username is not None or parts.password is not None:
        return False
    if parts.scheme not in ("http", "https") or not parts.hostname:
        return False
    host = parts.hostname.lower().rstrip(".")
    if host == "localhost" or host.endswith(_BLOCKED_SUFFIXES) or "." not in host:
        return False
    try:
        ipaddress.ip_address(host)
        return False  # IP literals are never used as evidence URLs
    except ValueError:
        pass
    try:
        addresses = await asyncio.wait_for(
            resolve_host(host, port or (443 if parts.scheme == "https" else 80)), timeout=DNS_TIMEOUT_S
        )
    except (OSError, TimeoutError, ValueError):
        # ValueError: UnicodeError from IDNA for hosts like "a..b.com" or a label > 63 chars (CR-2)
        return False
    return bool(addresses) and all(_is_public_ip(a.split("%")[0]) for a in addresses)


async def resolve_host(host: str, port: int) -> set[str]:
    infos = await asyncio.get_running_loop().getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return {str(info[4][0]) for info in infos}


def _host(url: str) -> str:
    """The URL's host for logging; never raises (CR-2: "http://[::1/x" makes ``hostname`` raise)."""
    try:
        return urlsplit(url).hostname or ""
    except ValueError:
        return "(malformed url)"


def normalize_url(url: str) -> str:
    parts = urlsplit(url)
    query = urlencode([(k, v) for k, v in parse_qsl(parts.query) if not k.lower().startswith("utm_")])
    path = parts.path.rstrip("/") or "/"
    return urlunsplit((parts.scheme.lower(), (parts.netloc or "").lower(), path, query, ""))


def dedupe(sources: list[Source]) -> list[Source]:
    seen: set[str] = set()
    out: list[Source] = []
    for s in sources:
        key = normalize_url(s.url)
        if key in seen:
            continue
        seen.add(key)
        out.append(s)
    return out


class FirecrawlClient:
    def __init__(
        self,
        base_url: str,
        http: httpx.AsyncClient,
        semaphore: asyncio.Semaphore,
        *,
        max_source_chars: int,
        min_source_chars: int,
        retry_delay_s: float = 2.0,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._http = http
        self._semaphore = semaphore
        self._max_chars = max_source_chars
        self._min_chars = min_source_chars
        self._retry_delay_s = retry_delay_s
        self.calls = 0

    async def search(self, query: str, limit: int) -> list[Source]:
        """Search and scrape. Source ids are left empty; the caller numbers them per finding."""
        payload = {
            "query": query,
            "limit": limit,
            "scrapeOptions": {"formats": ["markdown"], "onlyMainContent": True},
        }
        body = await self._post_with_retry("/v1/search", payload)
        if not body.get("success"):
            raise SearchError("la búsqueda no devolvió resultados válidos")
        sources: list[Source] = []
        for item in body.get("data") or []:
            source = await self._to_source(item)
            if source is not None:
                sources.append(source)
        return sources

    async def scrape(self, url: str) -> Source | None:
        """Scrape one URL as markdown. ``None`` when the URL is not allowed (SSRF guard) or empty.

        Raises ``SearchError`` when Firecrawl fails; the caller records the source as unavailable.
        """
        if not await url_allowed(url):
            logger.info("scrape skipped: disallowed url host=%r", _host(url))
            return None
        payload = {"url": url, "formats": ["markdown"], "onlyMainContent": True}
        body = await self._post_with_retry("/v1/scrape", payload)
        data = body.get("data")
        if not body.get("success") or not isinstance(data, dict):
            raise SearchError("Firecrawl could not scrape the page")
        item = {**data, "url": url}
        metadata = data.get("metadata") or {}
        if isinstance(metadata, dict) and not item.get("title"):
            item["title"] = metadata.get("title") or url
        return await self._to_source(item)

    async def _post_with_retry(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        for attempt in (1, 2):
            try:
                async with self._semaphore:
                    self.calls += 1
                    resp = await self._http.post(f"{self._base}{path}", json=payload)
                if resp.status_code == 429 or resp.status_code >= 500:
                    raise _Transient(f"status {resp.status_code}")
                if resp.status_code >= 400:
                    logger.warning("firecrawl %s status=%s", path, resp.status_code)
                    raise SearchError("la búsqueda fue rechazada por Firecrawl")
                data = resp.json()
                if not isinstance(data, dict):
                    raise SearchError("Firecrawl devolvió una respuesta no válida")
                return data
            except (_Transient, httpx.TimeoutException, httpx.TransportError) as err:
                if attempt == 2:
                    logger.warning("firecrawl %s failed after retry: %s", path, type(err).__name__)
                    raise SearchError("búsqueda no disponible (Firecrawl no responde)") from err
                await asyncio.sleep(self._retry_delay_s + random.uniform(0, 1))  # noqa: S311 - jitter
            except ValueError as err:  # invalid JSON
                raise SearchError("Firecrawl devolvió una respuesta no válida") from err
        raise SearchError("búsqueda no disponible")  # pragma: no cover - loop always returns/raises

    async def _to_source(self, item: Any) -> Source | None:
        if not isinstance(item, dict):
            return None
        url = str(item.get("url") or "")
        if not url or not await url_allowed(url):
            if url:
                logger.info("dropping disallowed evidence url host=%r", _host(url))
            return None
        metadata = item.get("metadata") or {}
        status = metadata.get("statusCode") if isinstance(metadata, dict) else None
        markdown = str(item.get("markdown") or "")
        description = str(item.get("description") or "")
        page_ok = isinstance(status, int) and status < 400 and len(markdown) >= self._min_chars
        content, kind = (markdown, "page") if page_ok else (description, "snippet")
        content = content.strip()
        if not content:
            return None
        truncated = len(content) > self._max_chars
        title = str(item.get("title") or (metadata.get("title") if isinstance(metadata, dict) else "") or url)
        return Source(
            id="",
            url=url,
            title=title[:300],
            content=content[: self._max_chars],
            kind=kind,  # type: ignore[arg-type]
            truncated=truncated,
        )


class _Transient(Exception):
    pass
