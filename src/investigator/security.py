"""Local-only guards (plan Q-2, confirmed by the user on 2026-12-02).

The app has one local user and no login. It is bound to 127.0.0.1; this middleware adds:

* a ``Host`` allow-list, against DNS-rebinding from a malicious site;
* an ``Origin`` / ``Sec-Fetch-Site`` check on state-changing methods, against cross-site
  requests from other pages open in the same browser (CSRF: e.g. swapping the API key).

Pure ASGI (not ``BaseHTTPMiddleware``) so SSE responses are streamed, not buffered.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable

from starlette.responses import PlainTextResponse
from starlette.types import ASGIApp, Receive, Scope, Send

logger = logging.getLogger(__name__)

UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})


class HostOriginMiddleware:
    def __init__(self, app: ASGIApp, *, allowed_hosts: Iterable[str], allowed_origins: Iterable[str]) -> None:
        self.app = app
        self.allowed_hosts = frozenset(h.lower() for h in allowed_hosts)
        self.allowed_origins = frozenset(o.lower() for o in allowed_origins)

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        headers = {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}
        method = scope["method"]
        path = scope.get("path", "")

        host = headers.get("host", "").lower()
        if host not in self.allowed_hosts:
            logger.warning("rejected host method=%s path=%s host=%s", method, path, host[:100])
            await PlainTextResponse("host no permitido", status_code=400)(scope, receive, send)
            return

        if method in UNSAFE_METHODS:
            origin = headers.get("origin")
            fetch_site = headers.get("sec-fetch-site", "").lower()
            if (
                origin is not None and origin.lower() not in self.allowed_origins
            ) or fetch_site == "cross-site":
                logger.warning(
                    "rejected origin method=%s path=%s origin=%s sec_fetch_site=%s",
                    method,
                    path,
                    (origin or "")[:100],
                    fetch_site[:20],
                )
                await PlainTextResponse("origen no permitido", status_code=403)(scope, receive, send)
                return

        await self.app(scope, receive, send)
