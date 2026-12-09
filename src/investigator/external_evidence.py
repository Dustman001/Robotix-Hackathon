"""Independent evidence for verifying claims (plan v2, D-14..D-17).

Sources come from two places:

* the optional ``<paper>/external/`` folder (PDF, TXT, MD) — read locally, also with ``--no-web``;
* web searches through Firecrawl (SearXNG backend): one LLM call writes per-claim queries and one
  query per data-check mismatch; each query's results are scraped by Firecrawl.

A result that is the paper itself or its authors' material is kept but marked ``excluded``
(D-15): it must never verify a claim. Failures never stop the paper (plan: Failure design rows
"External query plan", "External search", "Local external/ document read"); provider-level LLM
errors propagate so the run aborts.
"""

from __future__ import annotations

import asyncio
import difflib
import logging
import re
from dataclasses import dataclass, field
from urllib.parse import unquote, urlsplit

from investigator import review_prompts as prompts
from investigator.checks import CheckResult
from investigator.collection import PaperInput
from investigator.config import Settings
from investigator.firecrawl import SearchError
from investigator.llm.base import PROVIDER_LEVEL_ERRORS, LLMClient, LLMError
from investigator.pdf_text import PdfError, extract_pages
from investigator.review_models import Claim, ExternalQuery, ExternalQueryPlan, ExternalSource
from investigator.web_context import WebClient

logger = logging.getLogger(__name__)

MAX_QUERY_CHARS = 200
MAX_LOCAL_FILES = 20  # plan: Expected volumes, local external/ documents
TITLE_RATIO = 0.9
TITLE_CONTAINS_MIN = 30
_NON_WORD = re.compile(r"[^a-z0-9]+")
# A trailing " - Site" / " | Site" (≤ 40 chars), as search engines append to result titles.
_SITE_SUFFIX = re.compile(r"\s+[-|–—]\s+[^-|–—]{1,40}$")
_PDF_TAG = re.compile(r"^\s*\[?pdf\]?\s+", re.IGNORECASE)
# A leading "Site: " (≤ 40 chars), e.g. "Scholars@Duke publication: <title>".
_SITE_PREFIX = re.compile(r"^[^:]{1,40}:\s+")


@dataclass
class ExternalEvidence:
    sources: list[ExternalSource] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    searches: int = 0
    empty_searches: int = 0  # searches that ran without error and returned nothing (CR-23)


# --- independence (D-15) ---------------------------------------------------------------------


def _norm_title(title: str) -> str:
    return _NON_WORD.sub(" ", title.lower()).strip()


def _result_titles(title: str) -> list[str]:
    """The result title as given and with what search engines add removed (VD-17): a leading
    ``PDF``/``[PDF]`` tag, a short site suffix (``- PubMed``, ``| NEJM``) and, as a further
    candidate, a short ``Site: `` prefix. A cut-off title (``...``) then matches as a part of the
    paper's title through the containment rule, which needs ≥ ``TITLE_CONTAINS_MIN`` characters."""
    cleaned = _PDF_TAG.sub("", _SITE_SUFFIX.sub("", title.strip()))
    forms = (title, cleaned, _SITE_PREFIX.sub("", cleaned))
    return [t for t in dict.fromkeys(_norm_title(f) for f in forms) if t]


def _host_and_path(url: str) -> tuple[str, str]:
    try:
        parts = urlsplit(url.strip().lower())
    except ValueError:
        return "", ""
    return parts.hostname or "", parts.path.rstrip("/")


def _same_site_and_path(a: str, b: str) -> bool:
    """Same path on hosts of the same site (``web.stanford.edu`` vs ``www.stanford.edu``)."""
    host_a, path_a = _host_and_path(a)
    host_b, path_b = _host_and_path(b)
    if not path_a or path_a != path_b or not host_a or not host_b:
        return False
    return host_a.split(".")[-2:] == host_b.split(".")[-2:]


def _norm_url(url: str) -> str:
    try:
        parts = urlsplit(url.strip().lower())
    except ValueError:
        return url.strip().lower()
    host = (parts.hostname or "").removeprefix("www.")
    return f"{host}{parts.path.rstrip('/')}" + (f"?{parts.query}" if parts.query else "")


def same_publication_reason(url: str, title: str, paper: PaperInput) -> str:
    """Why a search result is not independent of the paper, or ``""`` when it is."""
    decoded = unquote(url).lower()
    if paper.doi and paper.doi in decoded:
        return "same publication (the paper's DOI)"
    for ref in paper.self_refs:
        if ref.startswith("10.") and ref in decoded:
            return f"the paper's own material (DOI {ref})"
        if ref.startswith("http") and (_norm_url(ref) == _norm_url(url) or _same_site_and_path(ref, url)):
            return "linked from the paper's README or sources.csv"
    mine = _norm_title(paper.title)
    for theirs in _result_titles(title) if mine else []:
        if difflib.SequenceMatcher(None, mine, theirs).ratio() >= TITLE_RATIO:
            return "same publication (same title)"
        # Containment counts only when the shorter title is long enough to be specific.
        shorter, longer = sorted((mine, theirs), key=len)
        if len(shorter) >= TITLE_CONTAINS_MIN and shorter in longer:
            return "same publication (same title)"
    return ""


def is_same_publication(url: str, title: str, paper: PaperInput) -> bool:
    return bool(same_publication_reason(url, title, paper))


# --- local external/ documents ---------------------------------------------------------------


def _cap_pages(pages: list[str], max_chars: int) -> tuple[list[str], bool]:
    """Keep page boundaries (citations name pages) but at most ``max_chars`` characters in total."""
    kept: list[str] = []
    left = max_chars
    for text in pages:
        if left <= 0:
            return kept, True
        kept.append(text[:left])
        left -= len(text)
    return kept, left < 0


def load_local(paper: PaperInput, max_chars: int) -> list[ExternalSource]:
    """Read ``external/`` files (blocking: call through ``asyncio.to_thread``). Ids are set later.

    Bounded (plan: Expected volumes): at most ``MAX_LOCAL_FILES`` files, each at most ``max_chars``
    characters of text; extra files are listed as not read.
    """
    out: list[ExternalSource] = []
    for n, f in enumerate(paper.by_role("external"), start=1):
        base = ExternalSource(id="", origin="local", rel=f.rel, title=f.rel, kind="document", status="ok")
        if n > MAX_LOCAL_FILES:
            base.status, base.note = (
                "not_read",
                f"not read: limit of {MAX_LOCAL_FILES} external/ files reached",
            )
            out.append(base)
            continue
        try:
            if f.path.suffix.lower() == ".pdf":
                pdf = extract_pages(f.path)
                base.pages, truncated = _cap_pages(pdf.pages, max_chars)
                base.note = f"{len(pdf.pages)} pages" + (
                    f"; text truncated to {max_chars} characters" if truncated else ""
                )
            else:
                base.text = f.path.read_text(encoding="utf-8", errors="replace")[:max_chars]
        except (PdfError, OSError) as err:
            logger.warning("external document not read paper_id=%s file=%s", paper.paper_id, f.rel)
            base.status, base.note = "not_read", f"could not be read: {err}"
        out.append(base)
    return out


# --- queries and searches --------------------------------------------------------------------


def cap_queries(
    plan: ExternalQueryPlan, claims: list[Claim], mismatches: list[CheckResult], per_claim: int
) -> list[ExternalQuery]:
    """Keep known ids only, ≤ ``per_claim`` per claim, one per mismatch, ≤ 200 chars, no duplicates."""
    claim_ids = {c.id for c in claims}
    check_ids = {r.spec.id for r in mismatches}
    per: dict[str, int] = {}
    seen: set[str] = set()
    kept: list[ExternalQuery] = []
    for q in plan.queries:
        text = " ".join(q.query.split())[:MAX_QUERY_CHARS]
        if not text or text.lower() in seen:
            continue
        if q.check_id:
            if q.check_id not in check_ids or per.get(f"check:{q.check_id}", 0) >= 1:
                continue
            key = f"check:{q.check_id}"
            q = ExternalQuery(claim_id="", check_id=q.check_id, query=text)
        elif q.claim_id in claim_ids:
            key = f"claim:{q.claim_id}"
            if per.get(key, 0) >= per_claim:
                continue
            q = ExternalQuery(claim_id=q.claim_id, check_id="", query=text)
        else:
            continue
        per[key] = per.get(key, 0) + 1
        seen.add(text.lower())
        kept.append(q)
    return kept


async def plan_queries(
    llm: LLMClient,
    claims: list[Claim],
    mismatches: list[CheckResult],
    paper: PaperInput,
    settings: Settings,
) -> list[ExternalQuery]:
    per_claim = settings.max_external_queries_per_claim
    if per_claim == 0 and not mismatches:
        return []
    plan = await llm.generate(
        system=prompts.external_query_system(per_claim),
        user=prompts.external_query_user(
            title=paper.title, doi=paper.doi, claims=claims, mismatches=mismatches, per_claim=per_claim
        ),
        schema=ExternalQueryPlan,
    )
    return cap_queries(plan, claims, mismatches, per_claim)


async def search_all(
    client: WebClient, queries: list[ExternalQuery], paper: PaperInput, settings: Settings
) -> tuple[list[ExternalSource], int]:
    """Run every (already capped) query; dedupe by URL; mark copies of the paper ``excluded``.

    Returns the sources and the number of searches that returned no results without failing: a
    rate-limited engine answers with an empty list, not an error (CR-23).
    """

    async def one(q: ExternalQuery) -> tuple[ExternalQuery, list[ExternalSource], str]:
        try:
            results = await client.search(q.query, settings.external_results_per_query)
        except SearchError as err:
            logger.warning("external search failed paper_id=%s error=%s", paper.paper_id, err.user_message)
            return q, [], err.user_message
        found = [
            ExternalSource(
                id="",
                origin="web",
                url=r.url,
                title=r.title,
                query=q.query,
                kind="page" if r.kind == "page" else "snippet",
                status="ok",
                text=r.content,
            )
            for r in results
        ]
        return q, found, ""

    by_url: dict[str, ExternalSource] = {}
    queues: dict[str, list[str]] = {}  # claim or check → its results' URL keys, in result order
    failed: list[ExternalSource] = []
    empty = 0
    for q, found, error in await asyncio.gather(*(one(q) for q in queries)):
        if not error and not found:
            empty += 1
        if error:
            failed.append(
                ExternalSource(
                    id="",
                    origin="web",
                    title=q.query,
                    query=q.query,
                    kind="snippet",
                    status="unavailable",
                    note=error,
                    claim_ids=[q.claim_id] if q.claim_id else [],
                    check_ids=[q.check_id] if q.check_id else [],
                )  # fmt: skip
            )
            continue
        owner = f"check:{q.check_id}" if q.check_id else f"claim:{q.claim_id}"
        for source in found:
            key = _norm_url(source.url)
            queues.setdefault(owner, []).append(key)
            kept = by_url.setdefault(key, source)
            if q.claim_id and q.claim_id not in kept.claim_ids:
                kept.claim_ids.append(q.claim_id)
            if q.check_id and q.check_id not in kept.check_ids:
                kept.check_ids.append(q.check_id)

    for source in by_url.values():
        reason = same_publication_reason(source.url, source.title, paper)
        if reason:
            source.status, source.note, source.text = "excluded", reason, ""
    selected = _fair_share(queues, by_url, settings.max_external_sources_per_paper)
    for key, source in by_url.items():
        if source.status == "excluded":
            continue
        if key not in selected:
            source.status, source.note, source.text = "excluded", "source limit reached", ""
        elif source.kind == "snippet":
            source.note = "search snippet only (the page could not be read)"
    return list(by_url.values()) + failed, empty


def _fair_share(queues: dict[str, list[str]], by_url: dict[str, ExternalSource], limit: int) -> set[str]:
    """Pick at most ``limit`` usable sources round-robin across claims and checks (plan v3, VD-3).

    Each round gives every claim (and mismatch check) its next not-yet-picked usable result, so the
    per-paper limit never leaves a claim without sources while another has several.
    """
    selected: set[str] = set()
    positions = dict.fromkeys(queues, 0)
    while len(selected) < limit:
        progressed = False
        for owner, urls in queues.items():
            while positions[owner] < len(urls):
                key = urls[positions[owner]]
                positions[owner] += 1
                if key not in selected and by_url[key].status != "excluded":
                    selected.add(key)
                    progressed = True
                    break
            if len(selected) >= limit:
                break
        if not progressed:
            break
    return selected


async def gather_external(
    paper: PaperInput,
    claims: list[Claim],
    checks: list[CheckResult],
    *,
    llm: LLMClient,
    web: WebClient | None,
    settings: Settings,
) -> ExternalEvidence:
    evidence = ExternalEvidence()
    local = await asyncio.to_thread(load_local, paper, settings.max_paper_chars)
    web_sources: list[ExternalSource] = []
    mismatches = [r for r in checks if r.status == "mismatch"][: settings.max_mismatch_searches]
    if web is None:
        if not any(s.status == "ok" for s in local):
            evidence.warnings.append(
                "External web search is off and there is no external/ folder: "
                "claims cannot be independently verified."
            )
    else:
        try:
            queries = await plan_queries(llm, claims, mismatches, paper, settings)
        except PROVIDER_LEVEL_ERRORS:
            raise
        except LLMError as err:
            logger.warning(
                "external query plan failed paper_id=%s error=%s", paper.paper_id, type(err).__name__
            )
            evidence.warnings.append(f"External search could not be planned: {err.user_message}")
            queries = []
        evidence.queries = [q.query for q in queries]
        evidence.searches = len(queries)
        web_sources, evidence.empty_searches = await search_all(web, queries, paper, settings)
        evidence.warnings.extend(_search_warnings(queries, web_sources, evidence.empty_searches, local))
    for i, source in enumerate(local + web_sources, start=1):
        source.id = f"X{i}"
    evidence.sources = local + web_sources
    usable = [s for s in web_sources if s.status == "ok"]
    snippets = sum(s.kind == "snippet" for s in usable)
    if snippets:  # CR-24: a snippet alone can make a claim at most "Partially supported"
        evidence.warnings.append(
            f"{snippets} of {len(usable)} external web sources are search snippets only (the pages "
            "could not be read): a snippet can make a claim at most “Partially supported”."
        )
    logger.info(
        "external evidence paper_id=%s queries=%d sources=%d excluded=%d failed=%d empty=%d local=%d",
        paper.paper_id,
        len(evidence.queries),
        sum(s.status == "ok" for s in evidence.sources),
        sum(s.status == "excluded" for s in evidence.sources),
        sum(s.status == "unavailable" for s in evidence.sources),
        evidence.empty_searches,
        len(local),
    )
    return evidence


def _search_warnings(
    queries: list[ExternalQuery], web_sources: list[ExternalSource], empty: int, local: list[ExternalSource]
) -> list[str]:
    """Dossier warnings for searches that failed or found nothing (CR-23)."""
    if not queries:
        return []
    failed = sum(s.status == "unavailable" for s in web_sources)
    has_local = any(s.status == "ok" for s in local)
    # CR-27: with usable external/ documents, claims can still be verified from those
    outcome = (
        "only the external/ documents can verify claims"
        if has_local
        else "claims could not be independently verified"
    )
    if not any(s.status in ("ok", "excluded") for s in web_sources):
        if empty == 0:
            return [f"Every external search failed: {outcome}."]
        return [
            f"No external search returned results ({failed} failed, {empty} returned nothing; "
            f"the search engine may be rate-limited): {outcome}."
        ]
    warnings = []
    if empty:
        warnings.append(
            f"{empty} of {len(queries)} external searches returned no results "
            "(the search engine may be rate-limited)."
        )
    covered = {c for s in web_sources if s.status == "ok" for c in s.claim_ids}
    searched = list(dict.fromkeys(q.claim_id for q in queries if q.claim_id))
    alone = [c for c in searched if c not in covered]
    if alone and has_local:  # CR-27: say so even when external/ documents exist
        warnings.append(
            f"No independent web source was found for claim(s) {', '.join(alone)}: only the "
            "external/ documents can verify them."
        )
    elif alone:
        warnings.append(
            f"No independent source was found for claim(s) {', '.join(alone)}: "
            "they cannot be independently verified."
        )
    return warnings
