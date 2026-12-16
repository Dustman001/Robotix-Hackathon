"""The review pipeline: one dossier per paper, then the collection summary.

LangGraph runs the collection: ``Send`` fans out one ``review`` node per paper (bounded by the
paper semaphore), then ``summarize`` writes the cross-paper summary. Each paper review is a
sequence of typed async stages (plan D-6):

ingest → claims → (figures ∥ data checks ∥ code ∥ web context) → external evidence → assess each
claim → synthesis → render. A claim is valid only with independent external evidence (plan v2,
D-13): the code enforces it on the verified citations.

Failure handling (plan: Failure and concurrency design): provider-level errors (bad key, CLI not
logged in) propagate and abort the run; any other error in claims/synthesis fails only that paper
(its dossier says so and is still written); errors in figures, data, code, web or external
evidence degrade only that item. All blocking work (PDF, pandas, file writes) runs in
``asyncio.to_thread``; LLM fan-out is bounded by the shared semaphore inside ``LimitedLLM``.
"""

from __future__ import annotations

import asyncio
import logging
import operator
import time
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Annotated, Any, TypedDict

from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from investigator import review_prompts as prompts
from investigator.checks import CheckResult, checks_dropped, execute
from investigator.citations import (
    CitationContext,
    code_citation,
    enforce_verdict,
    href_for_file,
    verify,
    verify_all,
    verify_suggestion,
)
from investigator.collection import PaperFile, PaperInput
from investigator.config import Settings
from investigator.datafiles import DataFileError, PaperData, profile_tables
from investigator.domain import STAGES, ProviderChoice, Stage
from investigator.external_evidence import gather_external
from investigator.i18n import label, t
from investigator.llm.base import PROVIDER_LEVEL_ERRORS, ImageInput, LLMClient, LLMError, T, Usage
from investigator.llm.factory import StagePlan
from investigator.pdf_text import (
    PdfError,
    PdfPages,
    extract_pages,
    figure_pages,
    low_text_pages,
    paper_text_for_prompt,
    render_page_png,
)
from investigator.render import write_dossier, write_index
from investigator.review_models import (
    Claim,
    ClaimAssessment,
    ClaimsExtraction,
    ClaimVerdict,
    CodeResult,
    CodeReview,
    CollectionSummary,
    CollectionSynthesis,
    DataCheckPlan,
    Dossier,
    DossierSynthesis,
    FigureReading,
    FigureResult,
    FileStatus,
    LLMCitation,
    Problem,
    ProviderUsage,
    RunInfo,
    StageProvider,
    WebSource,
)
from investigator.web_context import WebClient, all_failed, gather_collection, gather_paper

logger = logging.getLogger(__name__)

MAX_SUMMARY_WORDS = 150


class PaperFailure(Exception):
    """A paper cannot be reviewed; the message goes into its dossier."""


@dataclass
class ReviewDeps:
    llm: LLMClient  # the default client: every stage not in ``stage_llms``
    web: WebClient | None
    settings: Settings
    out_dir: Path
    paper_semaphore: asyncio.Semaphore
    stage_llms: dict[Stage, LLMClient] = field(default_factory=dict)

    def llm_for(self, stage: Stage) -> LLMClient:
        """The client for one review stage (per-stage-providers D-12)."""
        return self.stage_llms.get(stage, self.llm)


@dataclass
class _Work:
    """Everything one paper review accumulates (kept out of the dossier until rendering)."""

    paper: PaperInput
    pages: PdfPages
    pdfs: dict[str, PdfPages]
    paper_text: str
    code: list[tuple[str, str]] = field(default_factory=list)
    files: dict[str, FileStatus] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)


@dataclass
class _Tally:
    calls: int = 0


class _CountingLLM:
    """Counts one paper's LLM calls (papers run concurrently, so a global delta would mix them).

    Every stage client of a paper shares one tally, so ``llm_calls`` covers all of them."""

    def __init__(self, inner: LLMClient, tally: _Tally) -> None:
        self._inner = inner
        self._tally = tally
        self.name = inner.name
        self.model = inner.model

    @property
    def usage(self) -> Usage:
        return self._inner.usage

    async def generate(
        self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput] = ()
    ) -> T:
        self._tally.calls += 1
        return await self._inner.generate(system=system, user=user, schema=schema, images=images)

    async def aclose(self) -> None:
        return None


def _counting(deps: ReviewDeps, tally: _Tally) -> ReviewDeps:
    """``deps`` with each distinct client wrapped once, all counting into ``tally``."""
    wrapped: dict[int, LLMClient] = {}

    def wrap(client: LLMClient) -> LLMClient:
        return wrapped.setdefault(id(client), _CountingLLM(client, tally))

    return replace(
        deps, llm=wrap(deps.llm), stage_llms={stage: wrap(c) for stage, c in deps.stage_llms.items()}
    )


# --- helpers ---------------------------------------------------------------------------------


def word_count(text: str) -> int:
    return len(text.split())


def trim_summary(text: str, limit: int = MAX_SUMMARY_WORDS) -> str:
    """Cut to at most ``limit`` words, at the last sentence end inside the limit when there is one."""
    words = text.split()
    if len(words) <= limit:
        return text.strip()
    cut = " ".join(words[:limit])
    end = max(cut.rfind(". "), cut.rfind("! "), cut.rfind("? "))
    if cut.endswith((".", "!", "?")):
        return cut
    if end > len(cut) // 2:
        return cut[: end + 1]
    return " ".join(words[: limit - 1]) + " …"


def _status(paper_file: PaperFile, status: str, note: str) -> FileStatus:
    return FileStatus(
        rel=paper_file.rel,
        role=paper_file.role,
        kind=paper_file.kind,
        material_type=paper_file.material_type,
        status=status,  # type: ignore[arg-type]
        note=note,
        href=href_for_file(paper_file.path),
    )


def _corrections_text(work: _Work) -> list[tuple[str, str]]:
    out = []
    for f in work.paper.by_role("correction"):
        pdf = work.pdfs.get(f.rel)
        if pdf is not None:
            text, _ = paper_text_for_prompt(pdf.pages, 50_000)
            out.append((f.rel, text))
    return out


# --- stages ----------------------------------------------------------------------------------


async def _ingest(paper: PaperInput, settings: Settings) -> _Work:
    if paper.pdf is None:
        raise PaperFailure("paper.pdf not found in the paper folder")
    try:
        pages = await asyncio.to_thread(extract_pages, paper.pdf)
    except PdfError as err:
        raise PaperFailure(str(err)) from err
    if not pages.pages:
        raise PaperFailure("paper.pdf has no pages")
    paper_text, truncated = paper_text_for_prompt(pages.pages, settings.max_paper_chars)
    work = _Work(paper=paper, pages=pages, pdfs={"paper.pdf": pages}, paper_text=paper_text)
    lang = settings.dossier_language
    if truncated:
        work.warnings.append(t(lang, "warn.truncated", chars=settings.max_paper_chars))
    low = low_text_pages(pages.pages)
    if low:
        work.warnings.append(t(lang, "warn.low_text", pages=", ".join(map(str, low))))
    if not paper.sources_csv_found:
        work.warnings.append(t(lang, "warn.no_sources_csv"))

    code_budget = settings.max_code_chars
    for f in paper.files:
        if f.role == "paper":
            work.files[f.rel] = _status(f, "read", t(lang, "file.pages", n=len(pages.pages)))
        elif f.role in ("supplement", "correction"):
            try:
                work.pdfs[f.rel] = await asyncio.to_thread(extract_pages, f.path)
                note = t(lang, "file.role_pages", role=label(lang, f.role), n=len(work.pdfs[f.rel].pages))
                work.files[f.rel] = _status(f, "read", note)
            except PdfError as err:
                work.files[f.rel] = _status(f, "not_read", str(err))
        elif f.role == "code":
            text = await asyncio.to_thread(f.path.read_text, encoding="utf-8", errors="replace")
            if code_budget <= 0:
                work.files[f.rel] = _status(f, "not_read", t(lang, "file.code_limit"))
                continue
            work.code.append((f.rel, text[:code_budget]))
            code_budget -= len(text)
            work.files[f.rel] = _status(f, "not_run", t(lang, "file.code_not_run"))
        elif f.role == "documentation":
            work.files[f.rel] = _status(f, "read", t(lang, "file.documentation"))
        elif f.role == "readme":
            work.files[f.rel] = _status(f, "read", t(lang, "file.readme"))
        elif f.role == "data":
            work.files[f.rel] = _status(f, "read", "")
        else:
            work.files[f.rel] = _status(f, "not_read", t(lang, "file.unrecognised"))
    return work


async def _claims(work: _Work, deps: ReviewDeps) -> tuple[ClaimsExtraction, list[str]]:
    paper = work.paper
    corrections = _corrections_text(work)
    lang = deps.settings.dossier_language

    async def ask(note: str) -> ClaimsExtraction:
        return await deps.llm_for("claims").generate(
            system=prompts.for_language(prompts.claims_system(), lang),
            user=prompts.claims_user(
                paper_id=paper.paper_id,
                title=paper.title,
                readme=paper.readme,
                corrections=corrections,
                paper_text=work.paper_text,
                truncated=False,
                retry_note=note,
            ),
            schema=ClaimsExtraction,
        )

    def problems(x: ClaimsExtraction) -> list[str]:
        found = []
        if word_count(x.summary) > MAX_SUMMARY_WORDS:
            found.append(f"the summary has {word_count(x.summary)} words; it must have at most 140")
        if not prompts.MIN_CLAIMS <= len(x.claims) <= prompts.MAX_CLAIMS:
            found.append(f"you returned {len(x.claims)} claims; return between 3 and 7")
        return found

    extraction = await ask("")
    warnings: list[str] = []
    issues = problems(extraction)
    if issues:
        try:
            retry = await ask("; ".join(issues) + ".")
        except PROVIDER_LEVEL_ERRORS:
            raise
        except LLMError as err:
            logger.warning("claims retry failed paper_id=%s error=%s", paper.paper_id, type(err).__name__)
            retry = extraction
        if len(problems(retry)) <= len(issues):
            extraction = retry
    if len(extraction.claims) > prompts.MAX_CLAIMS:
        extraction = extraction.model_copy(update={"claims": extraction.claims[: prompts.MAX_CLAIMS]})
    if len(extraction.claims) < prompts.MIN_CLAIMS:
        warnings.append(t(lang, "warn.few_claims", min=prompts.MIN_CLAIMS, n=len(extraction.claims)))
    if word_count(extraction.summary) > MAX_SUMMARY_WORDS:
        extraction = extraction.model_copy(update={"summary": trim_summary(extraction.summary)})
        warnings.append(t(lang, "warn.summary_trimmed", words=MAX_SUMMARY_WORDS))
    return extraction, warnings


def _build_claims(extraction: ClaimsExtraction, ctx: CitationContext) -> list[Claim]:
    claims = []
    for i, c in enumerate(extraction.claims, start=1):
        citation = verify(
            LLMCitation(kind="paper", ref="paper.pdf", page=c.page, quote=c.quote, stance="neutral"), ctx
        )
        claims.append(
            Claim(
                id=f"C{i}",
                text=c.text,
                section=c.section,
                page=citation.page if citation else c.page,
                quote_verified=citation is not None,
                citation=citation,
            )
        )
    return claims


async def _figures(work: _Work, claims: list[Claim], deps: ReviewDeps) -> list[FigureResult]:
    settings = deps.settings
    lang = settings.dossier_language
    found = figure_pages(work.pages.pages)
    if not found:
        return []
    selected = found[: settings.max_figure_pages]
    if len(found) > len(selected):
        skipped = ", ".join(str(p) for p, _ in found[len(selected) :])
        work.warnings.append(
            t(lang, "warn.figure_limit", found=len(found), read=len(selected), skipped=skipped)
        )
    folder = deps.out_dir / work.paper.paper_id / "figures"
    pdf = work.paper.pdf
    if pdf is None:  # _ingest already fails a paper without a PDF
        return []

    async def one(page: int, labels: list[str]) -> list[FigureResult]:
        image = f"figures/page-{page:03d}.png"
        try:
            png = await asyncio.to_thread(render_page_png, pdf, page, settings.figure_dpi)
            await asyncio.to_thread(_write_bytes, folder / f"page-{page:03d}.png", png)
            reading = await deps.llm_for("figures").generate(
                system=prompts.for_language(prompts.FIGURE_SYSTEM, lang),
                user=prompts.figure_user(
                    page=page, labels=labels, page_text=work.pages.pages[page - 1], claims=claims
                ),
                schema=FigureReading,
                images=[ImageInput(png)],
            )
        except PROVIDER_LEVEL_ERRORS:
            raise
        except (LLMError, PdfError, OSError) as err:
            message = err.user_message if isinstance(err, LLMError) else str(err)
            logger.warning(
                "figure failed paper_id=%s page=%d error=%s", work.paper.paper_id, page, type(err).__name__
            )
            return [
                FigureResult(
                    id=f"FIG-p{page}-1",
                    page=page,
                    labels=labels,
                    image=image,
                    observation=None,
                    error=message,
                )
            ]
        if not reading.figures:
            return [
                FigureResult(
                    id=f"FIG-p{page}-1",
                    page=page,
                    labels=labels,
                    image=image,
                    observation=None,
                    error=t(lang, "figure.none_found"),
                )
            ]
        return [
            FigureResult(id=f"FIG-p{page}-{i}", page=page, labels=labels, image=image, observation=obs)
            for i, obs in enumerate(reading.figures, start=1)
        ]

    results = await asyncio.gather(*(one(page, labels) for page, labels in selected))
    return [r for group in results for r in group]


def _write_bytes(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)


async def _data(work: _Work, claims: list[Claim], deps: ReviewDeps) -> tuple[list[CheckResult], int]:
    paper = work.paper
    data_files = paper.by_role("data")
    if not data_files:
        return [], 0
    lang = deps.settings.dossier_language
    data = PaperData(paper.folder, deps.settings.max_data_file_mb)
    profiles: list[str] = []
    for f in data_files:
        try:
            tables = await asyncio.to_thread(data.get, f.rel)
        except DataFileError as err:
            work.files[f.rel] = _status(f, "not_read", t(lang, "file.unreadable", reason=err.reason))
            continue
        profiles.append(profile_tables(tables, f.rel, f.kind))
    if not profiles or deps.settings.max_data_checks == 0:
        return [], 0
    try:
        plan = await deps.llm_for("data").generate(
            system=prompts.for_language(prompts.data_system(deps.settings.max_data_checks), lang),
            user=prompts.data_user(claims=claims, profiles=profiles),
            schema=DataCheckPlan,
        )
    except PROVIDER_LEVEL_ERRORS:
        raise
    except LLMError as err:
        work.warnings.append(t(lang, "warn.data_plan_failed", error=err.user_message))
        return [], 0
    results = await asyncio.to_thread(execute, plan.checks, paper, data, deps.settings.max_data_checks)
    for f in data_files:
        if work.files[f.rel].status == "not_read":
            continue
        mine = [r for r in results if r.file_rel == f.rel]
        if any(r.status == "mismatch" for r in mine):
            n = sum(r.status == "mismatch" for r in mine)
            status, note = "failed", t(lang, "note.checks_mismatch", n=n)
        elif any(r.status == "match" for r in mine):
            status, note = (
                "verified",
                t(lang, "note.checks_matched", n=sum(r.status == "match" for r in mine)),
            )
        elif any(r.status == "approximate" for r in mine):
            n = sum(r.status == "approximate" for r in mine)
            status, note = "read", t(lang, "note.checks_approximate", n=n)
        else:
            status, note = "read", t(lang, "note.profiled")
        work.files[f.rel] = _status(f, status, note)
    return results, checks_dropped(plan.checks, deps.settings.max_data_checks)


async def _code(work: _Work, claims: list[Claim], ctx: CitationContext, deps: ReviewDeps) -> list[CodeResult]:
    if not work.code:
        return []
    lang = deps.settings.dossier_language
    try:
        review = await deps.llm_for("code").generate(
            system=prompts.for_language(prompts.CODE_SYSTEM, lang),
            user=prompts.code_user(claims=claims, methods_text=work.paper_text, code=work.code),
            schema=CodeReview,
        )
    except PROVIDER_LEVEL_ERRORS:
        raise
    except LLMError as err:
        work.warnings.append(t(lang, "warn.code_failed", error=err.user_message))
        return []
    return [
        CodeResult(note=n, citation=code_citation(f"{n.file}:{n.line_start}-{n.line_end}", ctx, n.note[:300]))
        for n in review.notes
    ]


async def _assess(
    claims: list[Claim],
    work: _Work,
    ctx: CitationContext,
    code: list[CodeResult],
    corrections: list[str],
    deps: ReviewDeps,
) -> list[ClaimVerdict]:
    code_notes = [
        f"{c.note.file}:{c.note.line_start}-{c.note.line_end} "
        f"matches methods: {c.note.matches_methods}; {c.note.note}"
        for c in code
    ]
    lang = deps.settings.dossier_language

    async def one(claim: Claim) -> ClaimVerdict:
        linked = [x for x in ctx.external if x.origin == "local" or claim.id in x.claim_ids]
        try:
            assessment = await deps.llm_for("assess").generate(
                system=prompts.for_language(prompts.ASSESS_SYSTEM, lang),
                user=prompts.assess_user(
                    claim=claim,
                    paper_text=work.paper_text,
                    figures=list(ctx.figures.values()),
                    checks=list(ctx.checks.values()),
                    code_notes=code_notes,
                    web=ctx.web,
                    corrections=corrections,
                    external=linked,
                    external_chars=deps.settings.external_prompt_chars,
                ),
                schema=ClaimAssessment,
            )
        except PROVIDER_LEVEL_ERRORS:
            raise
        except LLMError as err:
            logger.warning(
                "assessment failed paper_id=%s claim=%s error=%s",
                work.paper.paper_id,
                claim.id,
                type(err).__name__,
            )
            return ClaimVerdict(
                claim_id=claim.id,
                verdict="Cannot be assessed",
                rationale="",
                citations=[],
                dropped_citations=0,
                downgraded=False,
                error=t(lang, "assess.failed", error=err.user_message),
            )
        kept, dropped = verify_all(assessment.citations, ctx)
        verdict, note = enforce_verdict(assessment.verdict, kept, lang)
        rationale = f"{assessment.rationale} ({note})".strip() if note else assessment.rationale
        return ClaimVerdict(
            claim_id=claim.id,
            verdict=verdict,
            rationale=rationale,
            citations=kept,
            dropped_citations=dropped,
            downgraded=bool(note),
            enforcement_note=note,
        )

    return list(await asyncio.gather(*(one(c) for c in claims)))


async def _synthesis(
    dossier: Dossier, work: _Work, ctx: CitationContext, corrections: list[str], deps: ReviewDeps
) -> None:
    verdict_lines = [
        f"{v.claim_id} ({next((c.text for c in dossier.claims if c.id == v.claim_id), '')}): {v.verdict} — "
        f"{v.rationale} [citations: {'; '.join(c.label for c in v.citations) or 'none'}]"
        for v in dossier.verdicts
    ]
    files = [f"{f.rel}: {f.role}, {f.kind}, {f.status} {f.note}".strip() for f in work.files.values()]
    synthesis = await deps.llm_for("synthesis").generate(
        system=prompts.for_language(prompts.SYNTH_SYSTEM, deps.settings.dossier_language),
        user=prompts.synth_user(
            title=work.paper.title,
            summary=dossier.summary,
            verdict_lines=verdict_lines,
            figures=dossier.figures,
            checks=dossier.checks,
            code_notes=[
                f"{c.note.file}:{c.note.line_start}-{c.note.line_end} {c.note.note}" for c in dossier.code
            ],
            files=files,
            corrections=corrections,
            web=ctx.web,
            paper_text=work.paper_text,
            mismatch_sources=[x for x in ctx.external if x.check_ids],
            external_chars=deps.settings.external_prompt_chars,
        ),
        schema=DossierSynthesis,
    )
    for item in synthesis.problems:
        kept, dropped = verify_all(item.citations, ctx)
        dossier.problems.append(
            Problem(description=item.description, citations=kept, dropped_citations=dropped)
        )
    mismatched = {r.spec.id for r in dossier.checks if r.status == "mismatch"}
    for suggestion in synthesis.suggested_corrections:
        verified = verify_suggestion(suggestion, ctx) if suggestion.check_id in mismatched else None
        if verified is None:
            logger.info(
                "suggested correction dropped paper_id=%s check=%s", work.paper.paper_id, suggestion.check_id
            )
            continue
        dossier.suggested_corrections.append(verified)
    dossier.missing_information = synthesis.missing_information
    dossier.questions = synthesis.questions
    dossier.recommendation = synthesis.recommendation
    dossier.confidence = synthesis.confidence
    dossier.confidence_reason = synthesis.confidence_reason


async def review_paper(paper: PaperInput, deps: ReviewDeps) -> Dossier:
    started = time.monotonic()
    tally = _Tally()
    deps = _counting(deps, tally)
    dossier = Dossier(
        paper_id=paper.paper_id,
        title=paper.title,
        status="ok",
        pdf_href=href_for_file(paper.pdf, 1) if paper.pdf else "",
        language=deps.settings.dossier_language,
    )
    stage = "ingest"
    work: _Work | None = None
    try:
        work = await _ingest(paper, deps.settings)
        stage = "claims"
        extraction, claim_warnings = await _claims(work, deps)
        work.warnings.extend(claim_warnings)
        ctx = CitationContext(paper=paper, pdfs=work.pdfs, language=deps.settings.dossier_language)
        claims = _build_claims(extraction, ctx)
        dossier.summary = extraction.summary
        dossier.summary_words = word_count(extraction.summary)
        dossier.claims = claims
        dossier.corrections = extraction.corrections

        stage = "evidence gathering"
        ctx.code_lines = {rel: len(text.splitlines()) for rel, text in work.code}
        figures, (checks, dropped), code, web = await asyncio.gather(
            _figures(work, claims, deps),
            _data(work, claims, deps),
            _code(work, claims, ctx, deps),
            gather_paper(
                paper,
                deps.web,
                max_scrapes=deps.settings.max_web_scrapes,
                min_chars=deps.settings.min_source_chars,
            ),
        )
        ctx.figures = {f.id: f for f in figures}
        ctx.checks = {r.spec.id: r for r in checks}
        ctx.web = web
        dossier.figures, dossier.checks, dossier.checks_dropped, dossier.code, dossier.web = (
            figures,
            checks,
            dropped,
            code,
            web,
        )

        stage = "external evidence"
        external = await gather_external(
            paper, claims, checks, llm=deps.llm_for("queries"), web=deps.web, settings=deps.settings
        )
        ctx.external = external.sources
        dossier.external, dossier.external_queries = external.sources, external.queries
        dossier.external_searches = external.searches
        work.warnings.extend(external.warnings)

        stage = "assessment"
        corrections = [f"{c.source_file} p. {c.page}: {c.change}" for c in extraction.corrections]
        dossier.verdicts = await _assess(claims, work, ctx, code, corrections, deps)

        stage = "synthesis"
        await _synthesis(dossier, work, ctx, corrections, deps)
    except PROVIDER_LEVEL_ERRORS:
        raise
    except Exception as err:  # paper boundary (AC-7): one paper's failure never stops the run
        message = err.user_message if isinstance(err, LLMError) else str(err) or type(err).__name__
        logger.warning(
            "paper failed paper_id=%s stage=%s error=%s", paper.paper_id, stage, type(err).__name__
        )
        logger.debug("paper failure detail paper_id=%s", paper.paper_id, exc_info=True)
        dossier.status = "failed"
        dossier.failed_stage = stage
        dossier.error = message
    if work is not None:
        dossier.files = list(work.files.values())
        dossier.warnings = work.warnings
    dossier.llm_calls = tally.calls
    dossier.duration_s = time.monotonic() - started
    try:
        await asyncio.to_thread(write_dossier, dossier, deps.out_dir)
    except OSError as err:
        logger.warning("dossier not written paper_id=%s error=%s", paper.paper_id, err)
        dossier.status = "failed"
        dossier.error = f"the dossier could not be written: {err}"
    logger.info(
        "paper done paper_id=%s status=%s claims=%d checks=%d figures=%d external=%d enforced=%d "
        "verdicts=%s duration=%.0fs",
        paper.paper_id,
        dossier.status,
        len(dossier.claims),
        len(dossier.checks),
        len(dossier.figures),
        sum(x.status == "ok" for x in dossier.external),
        sum(bool(v.enforcement_note) for v in dossier.verdicts),
        dict(Counter(v.verdict for v in dossier.verdicts)),
        dossier.duration_s,
    )
    return dossier


# --- collection ------------------------------------------------------------------------------


def _dossier_block(d: Dossier, paper: PaperInput) -> str:
    claims = "\n".join(
        f"  {c.id}: {c.text} → {next((v.verdict for v in d.verdicts if v.claim_id == c.id), 'n/a')}"
        for c in d.claims
    )
    data = "\n".join(
        f"  {f.rel} ({f.material_type or f.kind}){': ' + f.description if f.description else ''}"
        for f in paper.by_role("data")
    )
    return (
        f'<dossier paper_id="{d.paper_id}">\nTitle: {d.title}\nSummary: {d.summary}\nClaims:\n{claims}\n'
        f"Data files:\n{data or '  (none)'}\nREADME:\n{paper.readme[:2000]}\n"
        f"Recommendation: {d.recommendation} ({d.confidence})\n</dossier>"
    )


async def summarize(dossiers: list[Dossier], papers: list[PaperInput], deps: ReviewDeps) -> CollectionSummary:
    ok = [d for d in dossiers if d.status == "ok"]
    lang = deps.settings.dossier_language
    if not ok:
        return CollectionSummary(
            compared_papers=[],
            conflicts=[],
            shared_data=[],
            further_evidence=[],
            note=t(lang, "collection.none"),
        )
    by_id = {p.paper_id: p for p in papers}
    ok_papers = [by_id[d.paper_id] for d in ok]
    web = await gather_collection(ok_papers, deps.web)
    try:
        synthesis = await deps.llm_for("collection").generate(
            system=prompts.for_language(prompts.COLLECTION_SYSTEM, lang),
            user=prompts.collection_user(
                dossier_blocks=[_dossier_block(d, by_id[d.paper_id]) for d in ok], web=web
            ),
            schema=CollectionSynthesis,
        )
    except PROVIDER_LEVEL_ERRORS:
        raise
    except LLMError as err:
        return CollectionSummary(
            compared_papers=[d.paper_id for d in ok],
            conflicts=[],
            shared_data=[],
            further_evidence=[],
            web=web,
            note=t(lang, "collection.failed", error=err.user_message),
        )
    known = {d.paper_id for d in ok}
    return CollectionSummary(
        compared_papers=[p for p in synthesis.compared_papers if p in known] or sorted(known),
        conflicts=synthesis.conflicts,
        shared_data=synthesis.shared_data,
        further_evidence=synthesis.further_evidence,
        web=web,
        note="" if len(ok) > 1 else t(lang, "collection.single"),
    )


class CollectionState(TypedDict):
    papers: list[PaperInput]
    dossiers: Annotated[list[Dossier], operator.add]
    summary: CollectionSummary | None


class PaperState(TypedDict):
    paper: PaperInput


def build_collection_graph(deps: ReviewDeps) -> Any:
    async def review(state: PaperState) -> dict[str, Any]:
        async with deps.paper_semaphore:
            dossier = await review_paper(state["paper"], deps)
        return {"dossiers": [dossier]}

    def route(state: CollectionState) -> list[Send] | str:
        if not state["papers"]:
            return "summarize"
        return [Send("review", {"paper": p}) for p in state["papers"]]

    async def summarize_node(state: CollectionState) -> dict[str, Any]:
        dossiers = sorted(state["dossiers"], key=lambda d: d.paper_id)
        return {"summary": await summarize(dossiers, state["papers"], deps)}

    graph = StateGraph(CollectionState)
    graph.add_node("review", review)
    graph.add_node("summarize", summarize_node)
    graph.add_conditional_edges(START, route, ["review", "summarize"])
    graph.add_edge("review", "summarize")
    graph.add_edge("summarize", END)
    return graph.compile()


def _external_all_failed(dossiers: list[Dossier]) -> bool:
    """Searches ran and none of them, for any paper, found anything: Firecrawl or SearXNG down, or
    the engine answering every search with no results (rate-limited, CR-23). One paper's web hits
    clear the flag (CR-31); the banner says papers with external/ documents can still be verified."""
    searched = [d for d in dossiers if d.external_searches]
    return bool(searched) and not any(
        x.status in ("ok", "excluded") for d in searched for x in d.external if x.origin == "web"
    )


@dataclass
class ReviewResult:
    dossiers: list[Dossier]
    summary: CollectionSummary
    run: RunInfo
    index_path: Path


def _stage_text(plan: StagePlan) -> str:
    """``claims:local/gpt-oss-20b,assess:claude-cli/opus`` for the log, or ``default``."""
    mapped = [f"{s}:{c.provider}/{c.model}" for s, c in plan.stages.items()]
    return ",".join(mapped) or "default"


def _clients_with_choice(deps: ReviewDeps, plan: StagePlan) -> list[tuple[ProviderChoice, LLMClient]]:
    """Each distinct client once, with the choice it serves (the default first)."""
    pairs = [(plan.default, deps.llm)] + [
        (plan.choice_for(stage), deps.stage_llms[stage]) for stage in STAGES if stage in deps.stage_llms
    ]
    seen: dict[int, tuple[ProviderChoice, LLMClient]] = {}
    for choice, client in pairs:
        seen.setdefault(id(client), (choice, client))
    return list(seen.values())


async def run_review(papers: list[PaperInput], deps: ReviewDeps, plan: StagePlan) -> ReviewResult:
    started_at = datetime.now(UTC)
    started = time.monotonic()
    choice = plan.default
    logger.info(
        "review started papers=%d provider=%s model=%s stages=%s web=%s language=%s",
        len(papers),
        choice.provider,
        choice.model,
        _stage_text(plan),
        deps.web is not None,
        deps.settings.dossier_language,
    )
    graph = build_collection_graph(deps)
    state = await graph.ainvoke({"papers": papers, "dossiers": [], "summary": None})
    dossiers: list[Dossier] = sorted(state["dossiers"], key=lambda d: d.paper_id)
    summary: CollectionSummary = state["summary"]
    clients = _clients_with_choice(deps, plan)
    providers = [
        ProviderUsage(
            provider=c.label,
            calls=client.usage.calls,
            input_tokens=client.usage.input_tokens,
            output_tokens=client.usage.output_tokens,
            tokens_reported=client.usage.tokens_reported,
        )
        for c, client in clients
    ]
    used = [p for p in providers if p.calls]
    web_sources: list[WebSource] = [w for d in dossiers for w in d.web] + summary.web
    run = RunInfo(
        started_at=started_at.isoformat(timespec="seconds"),
        duration_s=time.monotonic() - started,
        provider=choice.label,
        model=choice.model,
        llm_calls=sum(p.calls for p in providers),
        input_tokens=sum(p.input_tokens for p in providers),
        output_tokens=sum(p.output_tokens for p in providers),
        tokens_reported=bool(used) and all(p.tokens_reported for p in used),
        stages=[StageProvider(stage=s, provider=plan.choice_for(s).label) for s in STAGES],
        providers=providers,
        firecrawl_calls=deps.web.calls if deps.web is not None else 0,
        web_enabled=deps.web is not None,
        web_all_failed=deps.web is not None and all_failed(web_sources),
        external_searches=sum(d.external_searches for d in dossiers),
        external_all_failed=_external_all_failed(dossiers),
        papers_ok=sum(d.status == "ok" for d in dossiers),
        papers_failed=sum(d.status == "failed" for d in dossiers),
        language=deps.settings.dossier_language,
    )
    index_path = await asyncio.to_thread(write_index, summary, dossiers, run, deps.out_dir)
    logger.info(
        "review done ok=%d failed=%d llm_calls=%d calls_by_provider=%s duration=%.0fs out=%s",
        run.papers_ok,
        run.papers_failed,
        run.llm_calls,
        ",".join(f"{c.provider}/{c.model}:{client.usage.calls}" for c, client in clients),
        run.duration_s,
        deps.out_dir,
    )
    return ReviewResult(dossiers=dossiers, summary=summary, run=run, index_path=index_path)


__all__ = [
    "PaperFailure",
    "ReviewDeps",
    "ReviewResult",
    "build_collection_graph",
    "review_paper",
    "run_review",
    "summarize",
    "trim_summary",
]
