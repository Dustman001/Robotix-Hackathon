import asyncio
from collections.abc import AsyncIterator

import httpx
import pytest
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import PlainTextResponse, StreamingResponse
from starlette.routing import Route

from investigator.security import HostOriginMiddleware

ORIGIN = "http://127.0.0.1:8765"


async def ok(request: Request) -> PlainTextResponse:
    return PlainTextResponse("ok")


app = Starlette(routes=[Route("/", ok, methods=["GET", "POST"])])
guarded = HostOriginMiddleware(
    app, allowed_hosts={"127.0.0.1:8765", "localhost:8765"}, allowed_origins={ORIGIN, "http://localhost:8765"}
)


@pytest.fixture
async def client() -> AsyncIterator[httpx.AsyncClient]:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=guarded), base_url=ORIGIN) as c:
        yield c


async def test_foreign_host_rejected_400(client: httpx.AsyncClient) -> None:
    r = await client.get("/", headers={"Host": "evil.example"})
    assert r.status_code == 400


async def test_cross_origin_post_rejected_403(client: httpx.AsyncClient) -> None:
    r = await client.post("/", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


async def test_cross_site_fetch_metadata_rejected_403(client: httpx.AsyncClient) -> None:
    r = await client.post("/", headers={"Sec-Fetch-Site": "cross-site"})
    assert r.status_code == 403


async def test_same_origin_post_allowed(client: httpx.AsyncClient) -> None:
    r = await client.post("/", headers={"Origin": ORIGIN, "Sec-Fetch-Site": "same-origin"})
    assert r.status_code == 200


async def test_localhost_origin_allowed(client: httpx.AsyncClient) -> None:
    r = await client.post("/", headers={"Origin": "http://localhost:8765", "Host": "localhost:8765"})
    assert r.status_code == 200


async def test_get_without_origin_allowed(client: httpx.AsyncClient) -> None:
    r = await client.get("/")
    assert r.status_code == 200 and r.text == "ok"


async def test_sse_not_buffered() -> None:
    """Drive the middleware at the ASGI level: the first body chunk must reach the server's send
    callable while the generator is still blocked (httpx's ASGITransport buffers, so not used)."""
    local_gate = asyncio.Event()

    async def blocking_stream(request: Request) -> StreamingResponse:
        async def gen() -> AsyncIterator[bytes]:
            yield b"first"
            await local_gate.wait()
            yield b"second"

        return StreamingResponse(gen(), media_type="text/event-stream")

    inner = Starlette(routes=[Route("/stream", blocking_stream)])
    mw = HostOriginMiddleware(inner, allowed_hosts={"127.0.0.1:8765"}, allowed_origins={ORIGIN})
    sent: list[dict[str, object]] = []
    first_chunk = asyncio.Event()

    async def receive() -> dict[str, object]:
        await asyncio.Event().wait()  # never disconnects
        return {"type": "http.disconnect"}

    async def send(message: dict[str, object]) -> None:
        sent.append(message)
        if message.get("type") == "http.response.body" and message.get("body") == b"first":
            first_chunk.set()

    scope = {
        "type": "http",
        "method": "GET",
        "path": "/stream",
        "raw_path": b"/stream",
        "query_string": b"",
        "headers": [(b"host", b"127.0.0.1:8765")],
        "scheme": "http",
        "server": ("127.0.0.1", 8765),
        "client": ("127.0.0.1", 50000),
        "root_path": "",
        "http_version": "1.1",
        "asgi": {"version": "3.0"},
    }
    task = asyncio.create_task(mw(scope, receive, send))  # type: ignore[arg-type]
    await asyncio.wait_for(first_chunk.wait(), timeout=2)
    assert not any(m.get("body") == b"second" for m in sent)
    local_gate.set()
    await asyncio.wait_for(task, timeout=2)
    assert any(m.get("body") == b"second" for m in sent)
