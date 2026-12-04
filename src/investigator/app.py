"""FastAPI application: pages, analysis API with SSE, and the configuration API."""

from __future__ import annotations

import asyncio
import json
import logging
import shutil
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Literal
from uuid import UUID

import httpx
import uvicorn
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sse_starlette.sse import EventSourceResponse

from investigator import logging_setup
from investigator.analyses import AnalysisRegistry, Busy
from investigator.config import Settings, get_settings
from investigator.domain import ProviderChoice, ProviderName
from investigator.firecrawl import FirecrawlClient
from investigator.graph import SearchClient
from investigator.llm import factory
from investigator.llm.base import LLMAuthError, LLMClient, LLMError
from investigator.llm.claude_cli import ClaudeCliClient
from investigator.provider_settings import SettingsStore, SettingsValidationError
from investigator.security import HostOriginMiddleware

logger = logging.getLogger(__name__)

PACKAGE_DIR = Path(__file__).resolve().parent
CLI_STATUS_TTL_S = 60.0
CLI_PROBE_TIMEOUT_S = 60.0
CLI_VERSION_TIMEOUT_S = 10.0

ProviderPath = Literal["anthropic", "openai", "google"]


# --- request models -----------------------------------------------------------------------


class AnalysisRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str


class ProviderUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: SecretStr | None = Field(default=None, min_length=10, max_length=300)
    model: str | None = Field(default=None, min_length=1, max_length=100)

    @field_validator("api_key")
    @classmethod
    def _no_whitespace(cls, v: SecretStr | None) -> SecretStr | None:
        if v is not None and any(c.isspace() for c in v.get_secret_value()):
            raise ValueError("la clave no puede contener espacios")
        return v


class ProviderTest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    api_key: SecretStr | None = Field(default=None, min_length=10, max_length=300)


class PriorityUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    order: list[ProviderName]


# --- app factory --------------------------------------------------------------------------


def create_app(
    settings: Settings | None = None,
    *,
    client_builder: Callable[[ProviderChoice], LLMClient] | None = None,
    search: SearchClient | None = None,
) -> FastAPI:
    """Build the app. ``client_builder``/``search`` replace the real LLM/Firecrawl boundaries
    (used by tests); by default they are built from settings in the lifespan."""
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        logging_setup.configure(settings.log_level)
        store = SettingsStore(settings.settings_file, settings.claude_cli_model)
        await store.load()
        http = httpx.AsyncClient(timeout=httpx.Timeout(settings.firecrawl_timeout_s, connect=5.0))
        search_client: SearchClient = search or FirecrawlClient(
            settings.firecrawl_url,
            http,
            asyncio.Semaphore(settings.firecrawl_concurrency),
            max_source_chars=settings.max_source_chars,
            min_source_chars=settings.min_source_chars,
        )

        def build(choice: ProviderChoice) -> LLMClient:
            return factory.build_client(choice, store.api_key(choice.provider), settings)

        registry = AnalysisRegistry(
            settings,
            resolve_choice=store.resolve,
            client_builder=client_builder or build,
            search=search_client,
            llm_semaphore=asyncio.Semaphore(settings.llm_concurrency),
        )
        app.state.settings = settings
        app.state.store = store
        app.state.registry = registry
        app.state.cli_status = None
        app.state.cli_status_lock = asyncio.Lock()
        logger.info(
            "listening on %s:%s provider=%s firecrawl=%s",
            settings.host,
            settings.port,
            store.resolve().provider,
            settings.firecrawl_url,
        )
        try:
            yield
        finally:
            await registry.shutdown()
            await http.aclose()

    app = FastAPI(title="Investigator", lifespan=lifespan, docs_url=None, redoc_url=None)
    app.add_middleware(
        HostOriginMiddleware,
        allowed_hosts=settings.allowed_hosts,
        allowed_origins=settings.allowed_origins,
    )
    app.mount("/static", StaticFiles(directory=PACKAGE_DIR / "static"), name="static")
    templates = Jinja2Templates(directory=PACKAGE_DIR / "templates")

    def _store(request: Request) -> SettingsStore:
        store: SettingsStore = request.app.state.store
        return store

    def _registry(request: Request) -> AnalysisRegistry:
        registry: AnalysisRegistry = request.app.state.registry
        return registry

    # --- pages ------------------------------------------------------------------------------

    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "max_chars": settings.max_article_chars,
                "active_label": _store(request).resolve().label,
                "page": "analysis",
            },
        )

    @app.get("/config", response_class=HTMLResponse)
    async def config_page(request: Request) -> HTMLResponse:
        return templates.TemplateResponse(
            request,
            "config.html",
            {"view": _store(request).public_view(), "cli_model": settings.claude_cli_model, "page": "config"},
        )

    # --- analyses ---------------------------------------------------------------------------

    @app.post("/analyses", status_code=202)
    async def start_analysis(body: AnalysisRequest, request: Request) -> dict[str, str]:
        text = body.text.strip()
        if not text:
            raise HTTPException(422, "El texto del artículo está vacío.")
        if len(text) > settings.max_article_chars:
            raise HTTPException(
                422,
                f"El texto supera el límite de {settings.max_article_chars:,} caracteres ({len(text):,}).",
            )
        try:
            analysis = _registry(request).start(text)
        except Busy as err:
            raise HTTPException(429, "Hay demasiados análisis en curso; espere a que termine uno.") from err
        return {"id": analysis.id}

    @app.get("/analyses/{analysis_id}")
    async def get_analysis(analysis_id: UUID, request: Request) -> dict[str, Any]:
        analysis = _registry(request).get(str(analysis_id))
        if analysis is None:
            raise HTTPException(404, "Análisis no encontrado.")
        return analysis.snapshot()

    @app.get("/analyses/{analysis_id}/events")
    async def analysis_events(analysis_id: UUID, request: Request) -> EventSourceResponse:
        registry = _registry(request)
        if registry.get(str(analysis_id)) is None:
            raise HTTPException(404, "Análisis no encontrado.")
        try:
            last_seq = max(0, int(request.headers.get("last-event-id", "0")))
        except ValueError:
            last_seq = 0

        async def stream() -> AsyncIterator[dict[str, str]]:
            async for event in registry.subscribe(str(analysis_id), last_seq):
                yield {
                    "id": str(event.seq),
                    "event": event.type,
                    "data": json.dumps(event.data, ensure_ascii=False),
                }

        return EventSourceResponse(stream(), ping=15)

    # --- configuration ----------------------------------------------------------------------

    @app.get("/api/config")
    async def get_config(request: Request) -> dict[str, Any]:
        return _store(request).public_view()

    @app.put("/api/config/providers/{provider}")
    async def update_provider(
        provider: ProviderPath, body: ProviderUpdate, request: Request
    ) -> dict[str, Any]:
        if body.api_key is None and body.model is None:
            raise HTTPException(422, "Indique una clave o un modelo.")
        store = _store(request)
        try:
            await store.save_provider(
                provider,
                api_key=body.api_key.get_secret_value() if body.api_key else None,
                model=body.model,
            )
        except SettingsValidationError as err:
            raise HTTPException(422, str(err)) from err
        return store.public_view()

    @app.delete("/api/config/providers/{provider}")
    async def delete_provider(provider: ProviderPath, request: Request) -> dict[str, Any]:
        store = _store(request)
        await store.delete_provider(provider)
        return store.public_view()

    @app.post("/api/config/providers/{provider}/test")
    async def test_provider(provider: ProviderPath, body: ProviderTest, request: Request) -> JSONResponse:
        store = _store(request)
        saved = store.api_key(provider)
        key = body.api_key.get_secret_value() if body.api_key else saved
        if not key:
            raise HTTPException(422, "No hay clave que probar.")
        try:
            models = await factory.list_models(provider, key)
        except LLMAuthError:
            logger.info("provider test failed provider=%s error=auth", provider)
            return JSONResponse({"ok": False, "error": "clave inválida", "view": store.public_view()})
        except LLMError as err:
            logger.info("provider test failed provider=%s error=%s", provider, type(err).__name__)
            return JSONResponse({"ok": False, "error": err.user_message, "view": store.public_view()})
        if key == saved:
            await store.mark_tested(provider, models)
        return JSONResponse({"ok": True, "models": models, "view": store.public_view()})

    @app.put("/api/config/priority")
    async def update_priority(body: PriorityUpdate, request: Request) -> dict[str, Any]:
        store = _store(request)
        try:
            await store.set_priority(body.order)
        except SettingsValidationError as err:
            raise HTTPException(422, str(err)) from err
        return store.public_view()

    @app.get("/api/config/cli-status")
    async def cli_status(request: Request) -> dict[str, Any]:
        state = request.app.state
        async with state.cli_status_lock:
            cached = state.cli_status
            if cached is not None and time.monotonic() - cached[0] < CLI_STATUS_TTL_S:
                result: dict[str, Any] = cached[1]
                return result
            result = await _check_cli(settings)
            state.cli_status = (time.monotonic(), result)
            return result

    return app


async def _check_cli(settings: Settings) -> dict[str, Any]:
    status: dict[str, Any] = {
        "installed": False,
        "version": None,
        "logged_in": False,
        "model": settings.claude_cli_model,
        "message": "",
    }
    path = shutil.which(settings.claude_cli_path)
    if path is None:
        status["message"] = "claude no está instalado o no está en el PATH"
        return status
    try:
        proc = await asyncio.create_subprocess_exec(
            path, "--version", stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE
        )
        out, _ = await asyncio.wait_for(proc.communicate(), timeout=CLI_VERSION_TIMEOUT_S)
        status["installed"] = True
        status["version"] = out.decode("utf-8", errors="replace").strip()[:80]
    except (OSError, TimeoutError):
        status["message"] = "no se pudo ejecutar claude --version"
        return status
    client = ClaudeCliClient(path, settings.claude_cli_model, CLI_PROBE_TIMEOUT_S)
    try:
        status["logged_in"] = await client.probe()
        status["message"] = "listo"
    except LLMError as err:
        status["message"] = err.user_message
    return status


def main() -> None:
    settings = get_settings()
    uvicorn.run(
        create_app(settings),
        host=settings.host,
        port=settings.port,
        workers=1,
        log_level=settings.log_level.lower(),
    )
