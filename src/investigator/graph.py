"""LangGraph pipeline: extract findings → (per finding, in parallel) plan queries → search →
assess sources → verdict → finalize.

Each node emits custom stream events (``{"type": ..., "data": ...}``) through
``get_stream_writer``; the registry turns them into the SSE event log. Concurrency is bounded by
the semaphores inside the LLM and search clients, not by the number of ``Send``s.
"""

from __future__ import annotations

import logging
import operator
from collections import Counter
from collections.abc import AsyncIterator
from dataclasses import dataclass
from typing import Annotated, Any, Protocol, TypedDict

from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from investigator import prompts, quotes
from investigator.config import Settings
from investigator.domain import (
    Assessment,
    Evidence,
    Finding,
    FindingExtraction,
    FindingResult,
    QueryPlan,
    Source,
    Verdict,
)
from investigator.firecrawl import SearchError, dedupe
from investigator.llm.base import PROVIDER_LEVEL_ERRORS, LLMClient, LLMError

logger = logging.getLogger(__name__)

SEARCH_EMPTY_WARNING = (
    "La búsqueda no devolvió fuentes para ningún hallazgo. Es posible que el buscador de Firecrawl "
    "esté bloqueado o no disponible; los resultados «evidencia insuficiente» pueden no ser fiables."
)


class SearchClient(Protocol):
    async def search(self, query: str, limit: int) -> list[Source]: ...


class AnalysisState(TypedDict):
    article: str
    findings: list[Finding]
    results: Annotated[list[FindingResult], operator.add]


class InvestigateState(TypedDict):
    finding: Finding


@dataclass
class GraphDeps:
    llm: LLMClient
    search: SearchClient
    settings: Settings
    analysis_id: str = "-"


def _emit(event_type: str, data: dict[str, Any]) -> None:
    get_stream_writer()({"type": event_type, "data": data})


def enforce_verdict(verdict: Verdict, evidence: list[Evidence]) -> Verdict:
    """Keep the model's verdict only if verified evidence backs it; otherwise 'insufficient'."""
    stances = {e.stance for e in evidence}
    if verdict == "supported" and "supports" in stances:
        return verdict
    if verdict == "contradicted" and "contradicts" in stances:
        return verdict
    if verdict == "mixed" and {"supports", "contradicts"} <= stances:
        return verdict
    return "insufficient"


def filter_evidence(assessment: Assessment, sources: list[Source]) -> tuple[list[Evidence], int]:
    """Keep judgements that take a stance, name a known source and quote it verbatim.

    Verbatim means an exact whole-word match after normalisation, at least
    ``quotes.MIN_EVIDENCE_WORDS`` long; the displayed quote is the source sentence around the
    match, never the model's wording (CR-1, CR-18).
    """
    by_id = {s.id: s for s in sources}
    kept: list[Evidence] = []
    discarded = 0
    for j in assessment.judgements:
        if j.stance == "irrelevant":
            continue
        source = by_id.get(j.source_id)
        span = quotes.evidence_span(j.quote, source.content) if source is not None else None
        if source is None or span is None:
            discarded += 1
            continue
        kept.append(
            Evidence(
                source_id=source.id,
                url=source.url,
                title=source.title,
                stance=j.stance,
                quote=source.content[span[0] : span[1]],
                rationale=j.rationale,
                kind=source.kind,
            )
        )
    return kept, discarded


def build_graph(deps: GraphDeps) -> Any:
    settings = deps.settings

    async def extract_findings(state: AnalysisState) -> dict[str, Any]:
        article = state["article"]
        extraction = await deps.llm.generate(
            system=prompts.extract_system(settings.max_findings),
            user=prompts.extract_user(article),
            schema=FindingExtraction,
        )
        capped = len(extraction.findings) > settings.max_findings
        findings: list[Finding] = []
        for i, f in enumerate(extraction.findings[: settings.max_findings], start=1):
            span = quotes.locate(f.quote, article)
            findings.append(
                Finding(
                    id=f"F{i}",
                    claim=f.claim,
                    section=f.section,
                    quote=f.quote,
                    kind=f.kind,
                    span=span,
                    quote_located=span is not None,
                )
            )
        logger.info(
            "findings extracted analysis_id=%s count=%d capped=%s located=%d",
            deps.analysis_id,
            len(findings),
            capped,
            sum(f.quote_located for f in findings),
        )
        _emit(
            "findings_extracted",
            {"findings": [f.model_dump(mode="json") for f in findings], "capped": capped},
        )
        return {"findings": findings}

    def route_findings(state: AnalysisState) -> list[Send] | str:
        if not state["findings"]:
            return "finalize"
        return [Send("investigate", {"finding": f}) for f in state["findings"]]

    async def gather_sources(finding: Finding, queries: list[str]) -> list[Source]:
        collected: list[Source] = []
        failures = 0
        for query in queries:
            try:
                collected.extend(await deps.search.search(query, settings.results_per_query))
            except SearchError as err:
                failures += 1
                logger.warning(
                    "search failed analysis_id=%s finding_id=%s error=%s",
                    deps.analysis_id,
                    finding.id,
                    err.user_message,
                )
        if queries and failures == len(queries):
            raise SearchError("búsqueda no disponible")
        unique = dedupe(collected)
        return [s.model_copy(update={"id": f"S{i}"}) for i, s in enumerate(unique, start=1)]

    async def investigate(state: InvestigateState) -> dict[str, Any]:
        finding = state["finding"]
        try:
            result = await _investigate(finding)
        except PROVIDER_LEVEL_ERRORS:
            raise
        except (LLMError, SearchError) as err:
            message = err.user_message
            logger.warning(
                "finding failed analysis_id=%s finding_id=%s error=%s",
                deps.analysis_id,
                finding.id,
                type(err).__name__,
            )
            _emit("finding_error", {"finding_id": finding.id, "message": message})
            result = FindingResult(
                finding_id=finding.id,
                status="error",
                verdict="insufficient",
                rationale="",
                evidence=[],
                discarded=0,
                error=message,
            )
        return {"results": [result]}

    async def _investigate(finding: Finding) -> FindingResult:
        plan = await deps.llm.generate(
            system=prompts.queries_system(settings.queries_per_finding),
            user=prompts.queries_user(finding),
            schema=QueryPlan,
        )
        queries = [q.strip() for q in plan.queries if q.strip()][: settings.queries_per_finding]
        _emit("queries_planned", {"finding_id": finding.id, "queries": queries})

        sources = await gather_sources(finding, queries)
        _emit(
            "sources_found",
            {
                "finding_id": finding.id,
                "sources": [s.model_dump(mode="json", exclude={"content"}) for s in sources],
            },
        )
        if not sources:
            result = FindingResult(
                finding_id=finding.id,
                status="done",
                verdict="insufficient",
                rationale="No se encontraron fuentes para esta afirmación.",
                evidence=[],
                discarded=0,
                sources=[],
            )
            _emit_result(result)
            return result

        assessment = await deps.llm.generate(
            system=prompts.ASSESS_SYSTEM, user=prompts.assess_user(finding, sources), schema=Assessment
        )
        evidence, discarded = filter_evidence(assessment, sources)
        _emit(
            "evidence_assessed",
            {
                "finding_id": finding.id,
                "evidence": [e.model_dump(mode="json") for e in evidence],
                "discarded": discarded,
            },
        )
        verdict = enforce_verdict(assessment.verdict, evidence)
        rationale = assessment.rationale
        if verdict != assessment.verdict:
            rationale = (
                f"{rationale} (Veredicto del modelo «{assessment.verdict}» rebajado: "
                "no hay citas verificadas que lo respalden.)"
            ).strip()
        result = FindingResult(
            finding_id=finding.id,
            status="done",
            verdict=verdict,
            rationale=rationale,
            evidence=evidence,
            discarded=discarded,
            sources=sources,
        )
        _emit_result(result)
        return result

    def _emit_result(result: FindingResult) -> None:
        _emit(
            "finding_done",
            {"finding_id": result.finding_id, "verdict": result.verdict, "rationale": result.rationale},
        )

    async def finalize(state: AnalysisState) -> dict[str, Any]:
        counts = Counter(r.verdict for r in state["results"])
        errors = sum(r.status == "error" for r in state["results"])
        # Firecrawl reports a blocked search engine as success with no results, which would otherwise
        # read as "no evidence exists" on every finding (VD-11).
        search_warning = None
        if state["results"] and not any(r.sources for r in state["results"]):
            search_warning = SEARCH_EMPTY_WARNING
            logger.warning(
                "no sources for any finding analysis_id=%s findings=%d",
                deps.analysis_id,
                len(state["results"]),
            )
        _emit(
            "analysis_done",
            {
                "counts": {
                    v: counts.get(v, 0) for v in ("supported", "contradicted", "mixed", "insufficient")
                },
                "errors": errors,
                "findings": len(state["findings"]),
                "search_warning": search_warning,
            },
        )
        return {}

    graph = StateGraph(AnalysisState)
    graph.add_node("extract_findings", extract_findings)
    graph.add_node("investigate", investigate)
    graph.add_node("finalize", finalize)
    graph.add_edge(START, "extract_findings")
    graph.add_conditional_edges("extract_findings", route_findings, ["investigate", "finalize"])
    graph.add_edge("investigate", "finalize")
    graph.add_edge("finalize", END)
    return graph.compile()


async def run(graph: Any, article: str) -> AsyncIterator[dict[str, Any]]:
    """Yield the custom events of one run, in order."""
    async for kind, item in run_with_results(graph, article):
        if kind == "event":
            yield item


async def run_with_results(graph: Any, article: str) -> AsyncIterator[tuple[str, Any]]:
    """Yield ``("event", {...})`` for custom events and ``("result", FindingResult)`` per finding."""
    initial: AnalysisState = {"article": article, "findings": [], "results": []}
    async for mode, chunk in graph.astream(initial, stream_mode=["custom", "updates"]):
        if mode == "custom":
            yield "event", chunk
        elif mode == "updates":
            for node, update in chunk.items():
                if node == "investigate" and update:
                    for result in update.get("results", []):
                        yield "result", result
