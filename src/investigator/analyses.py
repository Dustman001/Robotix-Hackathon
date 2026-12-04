"""In-memory registry of analyses: starts runs, keeps their event log, fans events out to SSE
subscribers, and replays the log after a reconnect.

Single process by design (plan Q-14): ``start`` is synchronous, so the active-analysis cap check
and the insert can't interleave with another request on the event loop.
"""

from __future__ import annotations

import asyncio
import logging
import time
import uuid
from collections import Counter, OrderedDict
from collections.abc import AsyncIterator, Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

from investigator.config import Settings
from investigator.domain import AnalysisEvent, FindingResult, ProviderChoice, Source
from investigator.graph import GraphDeps, SearchClient, build_graph, run_with_results
from investigator.llm.base import LimitedLLM, LLMClient, LLMError

logger = logging.getLogger(__name__)

SUBSCRIBER_QUEUE_SIZE = 1000
TERMINAL_EVENTS = frozenset({"analysis_done", "analysis_failed"})


class Busy(Exception):
    """Too many analyses running."""


ClientBuilder = Callable[[ProviderChoice], LLMClient]


@dataclass
class Analysis:
    id: str
    article: str
    choice: ProviderChoice
    created_at: datetime
    status: Literal["running", "done", "failed"] = "running"
    events: list[AnalysisEvent] = field(default_factory=list)
    findings: list[dict[str, Any]] = field(default_factory=list)
    results: dict[str, FindingResult] = field(default_factory=dict)
    error: str | None = None
    subscribers: set[asyncio.Queue[AnalysisEvent | None]] = field(default_factory=set)
    task: asyncio.Task[None] | None = None

    def snapshot(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "status": self.status,
            "provider": self.choice.provider,
            "model": self.choice.model,
            "provider_label": self.choice.label,
            "created_at": self.created_at.isoformat(),
            "article": self.article,
            "findings": self.findings,
            "results": [
                r.model_dump(mode="json", exclude={"sources": {"__all__": {"content"}}})
                for r in self.results.values()
            ],
            "events": len(self.events),
            "error": self.error,
        }


class _CountingSearch:
    def __init__(self, inner: SearchClient) -> None:
        self._inner = inner
        self.calls = 0

    async def search(self, query: str, limit: int) -> list[Source]:
        self.calls += 1
        return await self._inner.search(query, limit)


class AnalysisRegistry:
    def __init__(
        self,
        settings: Settings,
        *,
        resolve_choice: Callable[[], ProviderChoice],
        client_builder: ClientBuilder,
        search: SearchClient,
        llm_semaphore: asyncio.Semaphore,
    ) -> None:
        self._settings = settings
        self._resolve_choice = resolve_choice
        self._client_builder = client_builder
        self._search = search
        self._llm_semaphore = llm_semaphore
        self._analyses: OrderedDict[str, Analysis] = OrderedDict()

    # --- lifecycle --------------------------------------------------------------------------

    def running_count(self) -> int:
        return sum(1 for a in self._analyses.values() if a.status == "running")

    def start(self, article: str) -> Analysis:
        """Create and start an analysis. Synchronous on purpose: cap check + insert are atomic."""
        if self.running_count() >= self._settings.max_active_analyses:
            raise Busy
        choice = self._resolve_choice()
        analysis = Analysis(
            id=str(uuid.uuid4()), article=article, choice=choice, created_at=datetime.now(UTC)
        )
        self._analyses[analysis.id] = analysis
        self._evict()
        self._emit(
            analysis,
            "analysis_started",
            {"provider": choice.provider, "model": choice.model, "label": choice.label},
        )
        logger.info(
            "analysis started analysis_id=%s provider=%s model=%s chars=%d",
            analysis.id,
            choice.provider,
            choice.model,
            len(article),
        )
        analysis.task = asyncio.create_task(self._run(analysis), name=f"analysis-{analysis.id}")
        return analysis

    def get(self, analysis_id: str) -> Analysis | None:
        return self._analyses.get(analysis_id)

    async def shutdown(self) -> None:
        tasks = [a.task for a in self._analyses.values() if a.task is not None and not a.task.done()]
        for t in tasks:
            t.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)

    def _evict(self) -> None:
        excess = len(self._analyses) - self._settings.max_stored_analyses
        if excess <= 0:
            return
        for analysis_id in [a.id for a in self._analyses.values() if a.status != "running"][:excess]:
            del self._analyses[analysis_id]

    # --- running ----------------------------------------------------------------------------

    async def _run(self, analysis: Analysis) -> None:
        started = time.monotonic()
        llm: LimitedLLM | None = None
        search = _CountingSearch(self._search)
        try:
            llm = LimitedLLM(self._client_builder(analysis.choice), self._llm_semaphore)
            graph = build_graph(
                GraphDeps(llm=llm, search=search, settings=self._settings, analysis_id=analysis.id)
            )
            async for kind, item in run_with_results(graph, analysis.article):
                if kind == "event":
                    self._emit(analysis, item["type"], item["data"])
                else:
                    analysis.results[item.finding_id] = item
            analysis.status = "done"
        except asyncio.CancelledError:
            self._fail(analysis, "El análisis se canceló porque el servidor se detuvo.")
            raise
        except LLMError as err:
            logger.warning(
                "analysis failed analysis_id=%s provider=%s error=%s",
                analysis.id,
                err.provider,
                type(err).__name__,
            )
            self._fail(analysis, err.user_message)
        except Exception:
            logger.exception("analysis crashed analysis_id=%s", analysis.id)
            self._fail(analysis, "Error inesperado durante el análisis; consulte el registro del servidor.")
        finally:
            if llm is not None:
                try:
                    await llm.aclose()
                except Exception:
                    logger.warning("closing LLM client failed analysis_id=%s", analysis.id, exc_info=True)
            self._log_summary(analysis, llm, search, time.monotonic() - started)
            self._close_subscribers(analysis)

    def _fail(self, analysis: Analysis, message: str) -> None:
        analysis.status = "failed"
        analysis.error = message
        self._emit(analysis, "analysis_failed", {"message": message})

    def _log_summary(
        self, analysis: Analysis, llm: LimitedLLM | None, search: _CountingSearch, duration: float
    ) -> None:
        verdicts = Counter(r.verdict for r in analysis.results.values() if r.status == "done")
        logger.info(
            "analysis finished analysis_id=%s status=%s provider=%s model=%s findings=%d supported=%d "
            "contradicted=%d mixed=%d insufficient=%d errors=%d llm_calls=%d search_calls=%d duration_s=%.1f",
            analysis.id,
            analysis.status,
            analysis.choice.provider,
            analysis.choice.model,
            len(analysis.findings),
            verdicts["supported"],
            verdicts["contradicted"],
            verdicts["mixed"],
            verdicts["insufficient"],
            sum(r.status == "error" for r in analysis.results.values()),
            llm.calls if llm else 0,
            search.calls,
            duration,
        )

    # --- events -----------------------------------------------------------------------------

    def _emit(self, analysis: Analysis, event_type: str, data: dict[str, Any]) -> None:
        event = AnalysisEvent(seq=len(analysis.events) + 1, type=event_type, data=data)
        analysis.events.append(event)
        if event_type == "findings_extracted":
            analysis.findings = list(data.get("findings", []))
        for queue in list(analysis.subscribers):
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                # Slow consumer: drop it; the browser reconnects and replays from Last-Event-ID.
                analysis.subscribers.discard(queue)
                queue.get_nowait()
                queue.put_nowait(None)
                logger.warning("dropped slow SSE subscriber analysis_id=%s", analysis.id)

    def _close_subscribers(self, analysis: Analysis) -> None:
        for queue in list(analysis.subscribers):
            try:
                queue.put_nowait(None)
            except asyncio.QueueFull:
                queue.get_nowait()
                queue.put_nowait(None)
        analysis.subscribers.clear()

    async def subscribe(self, analysis_id: str, last_seq: int = 0) -> AsyncIterator[AnalysisEvent]:
        analysis = self._analyses.get(analysis_id)
        if analysis is None:
            return
        queue: asyncio.Queue[AnalysisEvent | None] = asyncio.Queue(maxsize=SUBSCRIBER_QUEUE_SIZE)
        # Register before copying the log (no await in between) so no event falls in a gap.
        running = analysis.status == "running"
        if running:
            analysis.subscribers.add(queue)
        replay = [e for e in analysis.events if e.seq > last_seq]
        last = last_seq
        try:
            for event in replay:
                last = event.seq
                yield event
            if not running:
                return
            while True:
                item = await queue.get()
                if item is None:
                    return
                if item.seq <= last:
                    continue
                last = item.seq
                yield item
        finally:
            analysis.subscribers.discard(queue)
