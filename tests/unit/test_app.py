import asyncio
import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fakes import ARTICLE, FakeLLM, FakeSearch
from fastapi import FastAPI

from investigator import app as app_module
from investigator.app import create_app
from investigator.config import Settings
from investigator.llm import factory
from investigator.llm.base import LLMAuthError

ORIGIN = "http://127.0.0.1:8765"
KEY = "sk-proj-ABCDEFGHIJKLMNOP1234"
STATIC = Path(app_module.__file__).parent / "static"


def _settings(tmp_path: Path, **overrides: Any) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data", **overrides)  # type: ignore[call-arg]


@pytest.fixture
def llm() -> FakeLLM:
    return FakeLLM()


@pytest.fixture
async def app(tmp_path: Path, llm: FakeLLM) -> AsyncIterator[FastAPI]:
    application = create_app(_settings(tmp_path), client_builder=lambda choice: llm, search=FakeSearch())
    async with application.router.lifespan_context(application):
        yield application


@pytest.fixture
async def client(app: FastAPI) -> AsyncIterator[httpx.AsyncClient]:
    transport = httpx.ASGITransport(app=app)
    async with httpx.AsyncClient(transport=transport, base_url=ORIGIN, headers={"Origin": ORIGIN}) as c:
        yield c


async def _wait_done(app: FastAPI, analysis_id: str) -> None:
    analysis = app.state.registry.get(analysis_id)
    await asyncio.wait_for(analysis.task, timeout=10)


def _parse_sse(text: str) -> list[dict[str, Any]]:
    events = []
    for block in text.replace("\r\n", "\n").split("\n\n"):
        fields: dict[str, str] = {}
        for line in block.split("\n"):
            if ":" in line and not line.startswith(":"):
                k, v = line.split(":", 1)
                fields[k] = v.lstrip(" ")
        if "event" in fields:
            events.append(
                {"id": int(fields["id"]), "event": fields["event"], "data": json.loads(fields["data"])}
            )
    return events


async def test_post_analysis_returns_202_and_id(client: httpx.AsyncClient, app: FastAPI) -> None:
    r = await client.post("/analyses", json={"text": ARTICLE})
    assert r.status_code == 202
    analysis_id = r.json()["id"]
    await _wait_done(app, analysis_id)
    snap = (await client.get(f"/analyses/{analysis_id}")).json()
    assert snap["status"] == "done"
    assert snap["provider"] == "claude-cli"  # no keys configured → headless fallback recorded
    assert snap["article"] == ARTICLE.strip()
    assert all("content" not in s for r_ in snap["results"] for s in r_["sources"])


async def test_empty_text_422(client: httpx.AsyncClient) -> None:
    r = await client.post("/analyses", json={"text": "   "})
    assert r.status_code == 422


async def test_too_long_text_422_mentions_limit(tmp_path: Path, llm: FakeLLM) -> None:
    application = create_app(
        _settings(tmp_path, max_article_chars=100), client_builder=lambda c: llm, search=FakeSearch()
    )
    transport = httpx.ASGITransport(app=application)
    async with (
        application.router.lifespan_context(application),
        httpx.AsyncClient(transport=transport, base_url=ORIGIN) as c,
    ):
        r = await c.post("/analyses", json={"text": "x" * 101})
    assert r.status_code == 422
    assert "100" in r.json()["detail"]


async def test_extra_fields_rejected(client: httpx.AsyncClient) -> None:
    r = await client.post("/analyses", json={"text": "abc", "provider": "openai"})
    assert r.status_code == 422


async def test_third_analysis_429(tmp_path: Path) -> None:
    gate = asyncio.Event()
    blocked = FakeLLM(block=gate)
    application = create_app(_settings(tmp_path), client_builder=lambda c: blocked, search=FakeSearch())
    async with application.router.lifespan_context(application):
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app=application), base_url=ORIGIN) as c:
            codes = [(await c.post("/analyses", json={"text": ARTICLE})).status_code for _ in range(3)]
            assert codes == [202, 202, 429]
            r = await c.post("/analyses", json={"text": ARTICLE})
            assert "demasiados" in r.json()["detail"]
        gate.set()


async def test_unknown_analysis_404(client: httpx.AsyncClient) -> None:
    r = await client.get("/analyses/00000000-0000-4000-8000-000000000000")
    assert r.status_code == 404
    r = await client.get("/analyses/not-a-uuid")
    assert r.status_code == 422


async def test_events_stream_full_run(client: httpx.AsyncClient, app: FastAPI) -> None:
    analysis_id = (await client.post("/analyses", json={"text": ARTICLE})).json()["id"]
    await _wait_done(app, analysis_id)
    r = await client.get(f"/analyses/{analysis_id}/events")
    assert r.headers["content-type"].startswith("text/event-stream")
    events = _parse_sse(r.text)
    assert events[0]["event"] == "analysis_started"
    assert events[-1]["event"] == "analysis_done"
    assert [e["id"] for e in events] == list(range(1, len(events) + 1))


async def test_events_resume_with_last_event_id(client: httpx.AsyncClient, app: FastAPI) -> None:
    analysis_id = (await client.post("/analyses", json={"text": ARTICLE})).json()["id"]
    await _wait_done(app, analysis_id)
    total = len(app.state.registry.get(analysis_id).events)
    r = await client.get(f"/analyses/{analysis_id}/events", headers={"Last-Event-ID": "3"})
    ids = [e["id"] for e in _parse_sse(r.text)]
    assert ids == list(range(4, total + 1))


async def test_config_put_then_get_masks_key(client: httpx.AsyncClient) -> None:
    r = await client.put("/api/config/providers/openai", json={"api_key": KEY, "model": "gpt-x"})
    assert r.status_code == 200
    assert KEY not in r.text and "ABCDEFGHIJKLMNOP" not in r.text
    view = (await client.get("/api/config")).json()
    assert view["providers"]["openai"]["key_masked"] == "sk-…1234"
    assert KEY not in json.dumps(view)


async def test_config_page_renders_no_full_key(client: httpx.AsyncClient) -> None:
    await client.put("/api/config/providers/openai", json={"api_key": KEY, "model": "gpt-x"})
    page = await client.get("/config")
    assert page.status_code == 200
    assert KEY not in page.text and "ABCDEFGHIJKLMNOP" not in page.text
    assert "Configuración de modelos" in page.text


async def test_config_rejects_bad_provider_and_key(client: httpx.AsyncClient) -> None:
    assert (await client.put("/api/config/providers/mistral", json={"model": "m"})).status_code == 422
    assert (
        await client.put("/api/config/providers/openai", json={"api_key": "has space 12345"})
    ).status_code == 422
    assert (await client.put("/api/config/providers/openai", json={})).status_code == 422


async def test_config_test_success_marks_valid_and_returns_models(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_list(provider: str, key: str) -> list[str]:
        assert key == KEY
        return ["gpt-a", "gpt-b"]

    monkeypatch.setattr(factory, "list_models", fake_list)
    await client.put("/api/config/providers/openai", json={"api_key": KEY})
    body = (await client.post("/api/config/providers/openai/test", json={})).json()
    assert body["ok"] is True and body["models"] == ["gpt-a", "gpt-b"]
    assert body["view"]["providers"]["openai"]["valid"] is True
    assert KEY not in json.dumps(body)


async def test_config_test_invalid_key_returns_error_not_valid(
    client: httpx.AsyncClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fake_list(provider: str, key: str) -> list[str]:
        raise LLMAuthError(provider, "clave inválida")

    monkeypatch.setattr(factory, "list_models", fake_list)
    await client.put("/api/config/providers/openai", json={"api_key": KEY})
    body = (await client.post("/api/config/providers/openai/test", json={})).json()
    assert body == {"ok": False, "error": "clave inválida", "view": body["view"]}
    assert body["view"]["providers"]["openai"]["valid"] is False


async def test_priority_must_be_permutation_422(client: httpx.AsyncClient) -> None:
    r = await client.put("/api/config/priority", json={"order": ["openai", "openai", "google"]})
    assert r.status_code == 422


async def test_active_choice_reflects_priority(client: httpx.AsyncClient) -> None:
    await client.put("/api/config/providers/openai", json={"api_key": KEY, "model": "gpt-x"})
    await client.put(
        "/api/config/providers/google", json={"api_key": "g-key-1234567890", "model": "gemini-x"}
    )
    view = (
        await client.put("/api/config/priority", json={"order": ["google", "openai", "anthropic"]})
    ).json()
    assert view["active"]["provider"] == "google"
    view = (await client.delete("/api/config/providers/google")).json()
    assert view["active"]["provider"] == "openai"
    await client.delete("/api/config/providers/openai")
    assert (await client.get("/api/config")).json()["active"]["provider"] == "claude-cli"


async def test_analysis_uses_configured_provider(client: httpx.AsyncClient, app: FastAPI) -> None:
    await client.put("/api/config/providers/anthropic", json={"api_key": KEY, "model": "claude-opus-5-5"})
    analysis_id = (await client.post("/analyses", json={"text": ARTICLE})).json()["id"]
    await _wait_done(app, analysis_id)
    snap = (await client.get(f"/analyses/{analysis_id}")).json()
    assert (snap["provider"], snap["model"]) == ("anthropic", "claude-opus-5-5")


async def test_cross_origin_post_rejected(app: FastAPI) -> None:
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url=ORIGIN) as c:
        r = await c.post("/analyses", json={"text": ARTICLE}, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


async def test_index_renders_spanish_ui(client: httpx.AsyncClient) -> None:
    r = await client.get("/")
    assert r.status_code == 200
    for text in ("Analizar", "Configuración", "Pegue el texto del artículo", "Claude Code (headless)"):
        assert text in r.text


def test_static_js_has_no_innerhtml_with_data() -> None:
    for name in ("app.js", "config.js"):
        source = (STATIC / name).read_text(encoding="utf-8")
        assert "innerHTML" not in source and "outerHTML" not in source and "insertAdjacentHTML" not in source
