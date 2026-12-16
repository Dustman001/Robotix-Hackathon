"""Verify the model's citations against what the pipeline actually has, and build their links.

A citation survives only if the code can confirm its location:

* ``paper`` — the quote is found verbatim (whole words, ≥ 4 words; ``quotes.evidence_span``) on the
  cited page of a PDF of the paper; if it is on another page, the page is corrected.
* ``figure`` — the id names a figure page the vision model actually read.
* ``data_check`` — the id names a check that was executed (match / approximate / mismatch /
  computed); an approximate check is always cited as neutral (CR-26).
* ``code`` — ``ref`` is ``<code file>:<start>-<end>`` and the lines exist.
* ``external`` — the id names an independent source (search result or ``external/`` document)
  with status ``ok``, and the quote is found verbatim in its retrieved text (on the cited page of
  an ``external/`` PDF, page corrected like ``paper``).
* ``web`` — the URL or id names a context web source that was retrieved. Context only: it never
  counts for a verdict.

Never fuzzy matching for citations (plan D-7): a one-word change such as an inserted "not" stays
above 90 % similarity. ``href`` values are produced only here (plan: Threat considerations).

Verdicts (plan v2, D-13): a claim is valid only with independent external evidence (Q-13).
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from investigator import quotes
from investigator.checks import EXECUTED, CheckResult
from investigator.collection import PaperInput
from investigator.i18n import Language, label, t
from investigator.pdf_text import PdfPages
from investigator.review_models import (
    Citation,
    ExternalSource,
    FigureResult,
    LLMCitation,
    SuggestedCorrection,
    SuggestedCorrectionItem,
    Verdict,
    WebSource,
)

_CODE_REF_RE = re.compile(r"^(?P<file>.+?):(?P<start>\d+)(?:-(?P<end>\d+))?$")
CANNOT: Verdict = "Cannot be assessed"
NIV: Verdict = "Not independently verified"
PARTIAL: Verdict = "Partially supported"
INTERNAL_KINDS = frozenset({"paper", "figure", "data_check", "code"})


@dataclass
class CitationContext:
    paper: PaperInput
    pdfs: dict[str, PdfPages]  # rel path → pages (paper.pdf, supplements, corrections)
    figures: dict[str, FigureResult] = field(default_factory=dict)
    checks: dict[str, CheckResult] = field(default_factory=dict)
    code_lines: dict[str, int] = field(default_factory=dict)  # rel path → line count
    web: list[WebSource] = field(default_factory=list)
    external: list[ExternalSource] = field(default_factory=list)
    language: Language = "en"  # labels the code writes (dossier-language)


def href_for_file(path: Path, page: int | None = None) -> str:
    uri = path.resolve().as_uri()
    return f"{uri}#page={page}" if page else uri


def href_for_url(url: str) -> str:
    """Only http(s) URLs become links; anything else (javascript:, data:, file:) is not linked."""
    try:
        scheme = urlsplit(url).scheme.lower()
    except ValueError:
        return ""
    return url if scheme in ("http", "https") else ""


def _paper(c: LLMCitation, ctx: CitationContext) -> Citation | None:
    rel = (c.ref or "paper.pdf").replace("\\", "/").removeprefix("./")
    pdf = ctx.pdfs.get(rel)
    if pdf is None:
        return None
    order = list(range(1, len(pdf.pages) + 1))
    if 1 <= c.page <= len(pdf.pages):
        order.remove(c.page)
        order.insert(0, c.page)
    for page in order:
        text = pdf.pages[page - 1]
        shown = quotes.evidence_display(c.quote, text)
        if shown is not None:
            return Citation(
                kind="paper",
                paper_id=ctx.paper.paper_id,
                label=f"{ctx.paper.paper_id} · {rel} p. {page}",
                href=href_for_file(pdf.path, page),
                quote=shown,
                page=page,
            )
    return None


def _figure(c: LLMCitation, ctx: CitationContext) -> Citation | None:
    fig = ctx.figures.get(c.ref.strip())
    if fig is None or fig.observation is None or ctx.paper.pdf is None:
        return None
    return Citation(
        kind="figure",
        paper_id=ctx.paper.paper_id,
        label=f"{ctx.paper.paper_id} · paper.pdf p. {fig.page}, {fig.observation.figure_label}",
        href=href_for_file(ctx.paper.pdf, fig.page),
        quote=fig.observation.shows,
        page=fig.page,
    )


def _data_check(c: LLMCitation, ctx: CitationContext) -> Citation | None:
    result = ctx.checks.get(c.ref.strip())
    if result is None or result.status not in EXECUTED:
        return None
    if result.spec.op == "expression":
        check = t(ctx.language, "citation.check")
        label = f"{ctx.paper.paper_id} · {check} {result.spec.id} = {result.spec.expression}"
        href = ""
    else:
        paper_file = ctx.paper.file(result.file_rel)
        sheet = f" · {t(ctx.language, 'citation.sheet')} {result.sheet}" if result.sheet else ""
        label = f"{ctx.paper.paper_id} · {result.file_rel}{sheet} · {result.range_ref}"
        href = href_for_file(paper_file.path) if paper_file else ""
    reported = ""
    if result.spec.has_reported_value:
        reported = f" vs reported {result.spec.reported_text or format(result.spec.reported_value, 'g')}"
    return Citation(
        kind="data_check",
        paper_id=ctx.paper.paper_id,
        label=label,
        href=href,
        quote=f"{result.spec.description}: computed {result.computed:.6g}{reported} ({result.status})",
    )


def code_citation(ref: str, ctx: CitationContext, quote: str = "") -> Citation | None:
    match = _CODE_REF_RE.match(ref.strip().replace("\\", "/"))
    if match is None:
        return None
    rel = match.group("file").removeprefix("./")
    start = int(match.group("start"))
    end = int(match.group("end") or start)
    lines = ctx.code_lines.get(rel)
    paper_file = ctx.paper.file(rel)
    if lines is None or paper_file is None or not 1 <= start <= end <= lines:
        return None
    span = f"line {start}" if start == end else f"lines {start}–{end}"
    return Citation(
        kind="code",
        paper_id=ctx.paper.paper_id,
        label=f"{ctx.paper.paper_id} · {rel} {span}",
        href=href_for_file(paper_file.path),
        quote=quote,
    )


def _web(c: LLMCitation, ctx: CitationContext) -> Citation | None:
    ref = c.ref.strip()
    source = next((w for w in ctx.web if w.status == "ok" and ref in (w.id, w.url)), None)
    if source is None:
        return None
    return Citation(
        kind="web",
        paper_id=ctx.paper.paper_id,
        label=f"{source.id} · {urlsplit(source.url).hostname or source.url}",
        href=href_for_url(source.url),
        quote=c.quote[:300],
    )


def _external(c: LLMCitation, ctx: CitationContext) -> Citation | None:
    source = next((x for x in ctx.external if x.status == "ok" and x.id == c.ref.strip()), None)
    if source is None:
        return None
    paper_file = ctx.paper.file(source.rel) if source.origin == "local" else None
    if source.pages:  # local PDF: the cited page first, then the others (page corrected)
        order = list(range(1, len(source.pages) + 1))
        if 1 <= c.page <= len(source.pages):
            order.remove(c.page)
            order.insert(0, c.page)
        for page in order:
            shown = quotes.evidence_display(c.quote, source.pages[page - 1])
            if shown is not None:
                return Citation(
                    kind="external",
                    paper_id=ctx.paper.paper_id,
                    label=f"{source.id} · {source.rel} p. {page}",
                    href=href_for_file(paper_file.path, page) if paper_file else "",
                    quote=shown,
                    page=page,
                    stance=c.stance,
                )
        return None
    shown = quotes.evidence_display(c.quote, source.text)
    if shown is None:
        return None
    if source.origin == "local":
        label, href = f"{source.id} · {source.rel}", href_for_file(paper_file.path) if paper_file else ""
    else:
        host = urlsplit(source.url).hostname or source.url
        snippet = t(ctx.language, "citation.snippet_suffix") if source.kind == "snippet" else ""
        label, href = f"{source.id} · {host}{snippet}", href_for_url(source.url)
    return Citation(
        kind="external",
        paper_id=ctx.paper.paper_id,
        label=label,
        href=href,
        quote=shown,
        stance=c.stance,
        snippet=source.origin != "local" and source.kind == "snippet",
    )


def verify(c: LLMCitation, ctx: CitationContext) -> Citation | None:
    if c.kind == "external":
        return _external(c, ctx)
    if c.kind == "paper":
        found = _paper(c, ctx)
    elif c.kind == "figure":
        found = _figure(c, ctx)
    elif c.kind == "data_check":
        found = _data_check(c, ctx)
    elif c.kind == "code":
        found = code_citation(c.ref, ctx, c.quote[:300])
    else:
        found = _web(c, ctx)
    if found is None:
        return None
    stance = c.stance
    if c.kind == "data_check":
        result = ctx.checks.get(c.ref.strip())
        if stance == "contradicts":
            # A check contradicts a claim only when it did not match the reported value (plan D-13).
            stance = "contradicts" if result is not None and result.status == "mismatch" else "neutral"
        elif result is not None and result.status == "approximate":
            stance = "neutral"  # agreement only within a loose model-set tolerance (CR-26)
    if c.kind == "web":
        stance = "neutral"  # context pages never support or contradict (D-13)
    return found.model_copy(update={"stance": stance})


def verify_all(citations: list[LLMCitation], ctx: CitationContext) -> tuple[list[Citation], int]:
    kept: list[Citation] = []
    seen: set[tuple[str, str]] = set()
    dropped = 0
    for c in citations:
        verified = verify(c, ctx)
        if verified is None:
            dropped += 1
            continue
        key = (verified.label, verified.quote)
        if key not in seen:
            seen.add(key)
            kept.append(verified)
    return kept, dropped


def enforce_verdict(verdict: Verdict, kept: list[Citation], language: Language = "en") -> tuple[Verdict, str]:
    """Apply the verdict rule (plan D-13) to verified citations; returns the verdict and why it changed.

    * "Supported" / "Partially supported": ≥ 1 ``external`` citation with stance ``supports``;
      "Supported" needs one that is not a search snippet, else it becomes "Partially supported"
      (plan v5, D-13 / CR-24: a snippet is ~200 characters the engine returned, no page was read).
    * "Not supported": ≥ 1 non-web citation with stance ``contradicts`` (a data check only when it
      mismatched — enforced in ``verify``).
    * "Not independently verified": ≥ 1 internal citation (paper, figure, data check, code).

    Otherwise → "Not independently verified" when an internal citation exists, else "Cannot be
    assessed". The note is ``""`` when the verdict is kept; it is written in ``language``, while the
    returned verdict stays the English value (dossier-language D-2).
    """
    if verdict == CANNOT:
        return verdict, ""
    internal = any(c.kind in INTERNAL_KINDS for c in kept)
    if verdict in ("Supported", "Partially supported"):
        backing = [c for c in kept if c.kind == "external" and c.stance == "supports"]
        if verdict == "Supported" and backing and all(c.snippet for c in backing):
            return PARTIAL, t(language, "verdict.snippet_only")
        if backing:
            return verdict, ""
        reason = t(language, "verdict.reason.no_external")
    elif verdict == "Not supported":
        if any(c.kind != "web" and c.stance == "contradicts" for c in kept):
            return verdict, ""
        reason = t(language, "verdict.reason.no_contradiction")
    else:  # Not independently verified
        if internal:
            return verdict, ""
        reason = t(language, "verdict.reason.no_citation")
    changed: Verdict = NIV if internal and verdict != NIV else CANNOT
    note = t(
        language,
        "verdict.changed",
        model=label(language, verdict),
        changed=label(language, changed),
        reason=reason,
    )
    return changed, note


def verify_suggestion(item: SuggestedCorrectionItem, ctx: CitationContext) -> SuggestedCorrection | None:
    """Keep a suggested correction only when a verified independent external source backs it (D-18)."""
    kept, _ = verify_all(item.citations, ctx)
    if not any(c.kind == "external" and c.stance != "contradicts" for c in kept):
        return None
    return SuggestedCorrection(
        check_id=item.check_id,
        paper_value=item.paper_value,
        suggested_value=item.suggested_value,
        explanation=item.explanation,
        citations=kept,
    )
