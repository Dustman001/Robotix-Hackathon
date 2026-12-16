import asyncio
import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from review_fakes import (
    CLAIMS,
    EXTERNAL_QUOTE,
    EXTERNAL_URL,
    PAPER_COPY_URL,
    SYNTHESIS,
    ClaimsExtraction,
    FakeWeb,
    ReviewFakeLLM,
    cite,
    correction_claims,
    external_id_with,
)
from review_fixtures import PAPER_PAGES, make_paper, spec

from investigator import review_prompts as prompts
from investigator.collection import discover
from investigator.config import Settings
from investigator.domain import STAGES, ProviderChoice
from investigator.llm.base import LLMAuthError, LLMResponseError
from investigator.llm.factory import StagePlan
from investigator.review_graph import ReviewDeps, _external_all_failed, review_paper, run_review, trim_summary
from investigator.review_models import (
    ClaimAssessment,
    DataCheckPlan,
    Dossier,
    DossierSynthesis,
    ExternalQuery,
    ExternalQueryPlan,
    FigureReading,
    SuggestedCorrectionItem,
)

CHOICE = ProviderChoice(provider="claude-cli", model="opus")
PLAN = StagePlan.single(CHOICE)


def _deps(tmp_path: Path, llm: Any, web: Any = None, **settings: Any) -> ReviewDeps:
    s = Settings(_env_file=None, **settings)  # type: ignore[call-arg]
    return ReviewDeps(
        llm=llm,
        web=web,
        settings=s,
        out_dir=tmp_path / "out",
        paper_semaphore=asyncio.Semaphore(s.paper_concurrency),
    )


async def _review(tmp_path: Path, llm: Any, web: Any = None, **kw: Any) -> Dossier:
    root = tmp_path / "papers"
    if not root.exists():
        make_paper(root, **kw)
    paper = discover(root)[0]
    return await review_paper(paper, _deps(tmp_path, llm, web))


async def test_full_paper_produces_seven_sections(tmp_path: Path) -> None:
    llm = ReviewFakeLLM()
    d = await _review(tmp_path, llm, FakeWeb())
    assert d.status == "ok", d.error
    assert d.summary and d.summary_words <= 150
    assert [c.id for c in d.claims] == ["C1", "C2", "C3"]
    # plan v2: "Supported" stands because each claim cites the independent page the fake web returns
    assert len(d.verdicts) == 3 and all(v.verdict == "Supported" for v in d.verdicts)
    assert all(any(c.kind == "external" and c.stance == "supports" for c in v.citations) for v in d.verdicts)
    assert d.external_queries and d.problems and d.missing_information and d.questions
    assert d.recommendation == "Minor revision" and d.confidence == "Medium"
    out = tmp_path / "out" / "01_Test_Paper"
    assert (out / "dossier.html").is_file()
    saved = json.loads((out / "dossier.json").read_text(encoding="utf-8"))
    assert saved["paper_id"] == "01_Test_Paper" and saved["recommendation"] == "Minor revision"
    assert d.llm_calls == llm.count("ClaimsExtraction") + llm.count("FigureReading") + llm.count(
        "DataCheckPlan"
    ) + llm.count("ExternalQueryPlan") + llm.count("ClaimAssessment") + llm.count("DossierSynthesis")


async def test_claim_quote_verified_sets_citation(tmp_path: Path) -> None:
    d = await _review(tmp_path, ReviewFakeLLM())
    c1 = d.claims[0]
    assert c1.quote_verified and c1.citation is not None and c1.citation.page == 2
    assert c1.citation.href.endswith("paper.pdf#page=2")


async def test_verdict_citations_verified_and_unverifiable_dropped(tmp_path: Path) -> None:
    d = await _review(tmp_path, ReviewFakeLLM())
    v = d.verdicts[0]
    assert {c.kind for c in v.citations} == {"paper", "data_check", "figure"}
    assert v.dropped_citations == 1  # the sentence that is not in the paper


async def test_verdict_without_verified_citation_downgraded(tmp_path: Path) -> None:
    def assess(user: str) -> ClaimAssessment:
        return ClaimAssessment(
            verdict="Not supported",
            rationale="r",
            citations=[
                cite(
                    "paper",
                    "paper.pdf",
                    page=1,
                    quote="Totally invented sentence about mice.",
                    stance="contradicts",
                )
            ],
        )

    d = await _review(tmp_path, ReviewFakeLLM(assess=assess))
    assert all(v.verdict == "Cannot be assessed" and v.downgraded for v in d.verdicts)
    # plan v2 (D-13): the enforcement note replaces the v1 "downgraded" wording
    assert "changed to “Cannot be assessed”" in d.verdicts[0].rationale
    assert d.verdicts[0].enforcement_note in d.verdicts[0].rationale


async def test_web_only_verdict_downgraded(tmp_path: Path) -> None:
    def assess(user: str) -> ClaimAssessment:
        return ClaimAssessment(
            verdict="Supported",
            rationale="r",
            citations=[cite("web", "W1", quote="q", stance="supports")],
        )

    d = await _review(tmp_path, ReviewFakeLLM(assess=assess), FakeWeb())
    assert d.verdicts[0].verdict == "Cannot be assessed" and d.verdicts[0].downgraded
    assert [(c.kind, c.stance) for c in d.verdicts[0].citations] == [("web", "neutral")]
    assert "no verified independent external source" in d.verdicts[0].enforcement_note


async def test_internal_only_claim_not_independently_verified(tmp_path: Path) -> None:
    # Q-13/Q-14: the paper, its figures and its data alone never make a claim "Supported"
    d = await _review(tmp_path, ReviewFakeLLM())  # no web: the fake assessment has no external citation
    assert all(v.verdict == "Not independently verified" for v in d.verdicts)
    assert "Supported" in d.verdicts[0].enforcement_note
    assert {c.kind for c in d.verdicts[0].citations} == {"paper", "data_check", "figure"}


async def test_external_support_keeps_supported(tmp_path: Path) -> None:
    d = await _review(tmp_path, ReviewFakeLLM(), FakeWeb())
    v = d.verdicts[0]
    assert v.verdict == "Supported" and v.enforcement_note == "" and not v.downgraded
    ext = [c for c in v.citations if c.kind == "external"]
    assert ext[0].href == EXTERNAL_URL and EXTERNAL_QUOTE[:40] in ext[0].quote


async def test_paper_copy_excluded_from_external(tmp_path: Path) -> None:
    # EC-21: a search result that is the paper itself is listed as excluded and never sent as evidence
    llm = ReviewFakeLLM()
    d = await _review(tmp_path, llm, FakeWeb())
    copy = next(x for x in d.external if x.url == PAPER_COPY_URL)
    assert copy.status == "excluded" and "same publication" in copy.note
    sent = [u for name, u, _ in llm.calls if name == "ClaimAssessment"]
    # the copy may appear in <web> context (correction lookups), never as an <external> source
    assert sent and all(f'url="{PAPER_COPY_URL}"' not in u.split("Web context")[0] for u in sent)
    assert all(f'<external id="X2" origin="web" kind="page" url="{EXTERNAL_URL}"' in u for u in sent)


async def test_no_web_warns_and_niv(tmp_path: Path) -> None:
    # EC-22: --no-web and no external/ folder
    llm = ReviewFakeLLM()
    d = await _review(tmp_path, llm)
    assert llm.count("ExternalQueryPlan") == 0 and d.external == []
    assert any("External web search is off" in w for w in d.warnings)
    assert not any(v.verdict in ("Supported", "Partially supported") for v in d.verdicts)


async def test_external_search_failure_degrades(tmp_path: Path) -> None:
    # EC-27: Firecrawl / SearXNG down: the paper still completes, claims are not independently verified
    d = await _review(tmp_path, ReviewFakeLLM(), FakeWeb(fail=True))
    assert d.status == "ok"
    assert d.external and all(x.status == "unavailable" for x in d.external)
    assert any("Every external search failed" in w for w in d.warnings)
    assert all(v.verdict == "Not independently verified" for v in d.verdicts)


async def test_every_search_empty_flags_index(tmp_path: Path) -> None:
    # CR-23: every search answered with no results (rate-limited engine): dossier and index both warn
    root = tmp_path / "papers"
    make_paper(root)
    result = await run_review(discover(root), _deps(tmp_path, ReviewFakeLLM(), FakeWeb(results=[])), PLAN)
    [d] = result.dossiers
    assert d.status == "ok" and any("returned nothing" in w for w in d.warnings)
    assert result.run.external_all_failed is True
    index = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert "Every external search failed or returned nothing" in index


async def test_every_search_empty_with_local_documents_banner_names_them(tmp_path: Path) -> None:
    # CR-27/CR-31: an outage is still flagged; the banner says external/ documents can still verify
    root = tmp_path / "papers"
    folder = make_paper(root)
    (folder / "external").mkdir()
    (folder / "external" / "notes.txt").write_text(
        "An independent cohort replicated it. " * 40, encoding="utf-8"
    )
    result = await run_review(discover(root), _deps(tmp_path, ReviewFakeLLM(), FakeWeb(results=[])), PLAN)
    [d] = result.dossiers
    assert any(x.origin == "local" and x.status == "ok" for x in d.external)
    assert any("only the external/ documents can verify claims" in w for w in d.warnings)
    assert result.run.external_all_failed is True
    index = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert "a paper without them has no “Supported” claim" in index


async def test_one_paper_with_web_hits_clears_the_banner(tmp_path: Path) -> None:
    # CR-31: paper A's searches came back empty, paper B's found sources: not an outage
    empty = await run_review(
        discover(make_paper(tmp_path / "a").parent),
        _deps(tmp_path / "ra", ReviewFakeLLM(), FakeWeb(results=[])),
        PLAN,
    )
    hits = await run_review(
        discover(make_paper(tmp_path / "b").parent),
        _deps(tmp_path / "rb", ReviewFakeLLM(), FakeWeb()),
        PLAN,
    )
    assert _external_all_failed(empty.dossiers) is True
    assert _external_all_failed(empty.dossiers + hits.dossiers) is False


async def test_search_with_results_does_not_flag_index(tmp_path: Path) -> None:
    root = tmp_path / "papers"
    make_paper(root)
    result = await run_review(discover(root), _deps(tmp_path, ReviewFakeLLM(), FakeWeb()), PLAN)
    assert result.run.external_all_failed is False


async def test_external_query_plan_failure_degrades(tmp_path: Path) -> None:
    llm = ReviewFakeLLM(errors={ExternalQueryPlan: LLMResponseError("fake", "bad plan")})
    web = FakeWeb()
    d = await _review(tmp_path, llm, web)
    assert d.status == "ok" and any("could not be planned" in w for w in d.warnings)
    assert d.external_queries == [] and d.external == []
    assert not any(q.startswith("independent evidence") for q in web.queries)


async def test_mismatch_search_and_suggestion(tmp_path: Path) -> None:
    # AC-22 / Q-14: a mismatch is searched for; a correction is suggested only with an external source
    plan = DataCheckPlan(
        checks=[
            spec(
                "cases", op="cell", cell="D2", has_reported_value=True, reported_value=44, reported_text="44"
            )
        ]
    )

    def queries(user: str) -> ExternalQueryPlan:
        return ExternalQueryPlan(
            queries=[
                ExternalQuery(claim_id="C1", check_id="", query="independent evidence for C1"),
                ExternalQuery(claim_id="", check_id="cases", query="true number of incident cases"),
            ]
        )

    def synthesis(user: str) -> DossierSynthesis:
        xid = external_id_with(user)
        backed = SuggestedCorrectionItem(
            check_id="cases", paper_value="44", suggested_value="41", explanation="The registry reports 41.",
            citations=[cite("external", xid, quote=EXTERNAL_QUOTE, stance="supports")],
        )  # fmt: skip
        unbacked = backed.model_copy(
            update={"citations": [cite("data_check", "cases", stance="contradicts")]}
        )
        on_matching_check = backed.model_copy(update={"check_id": "at_risk"})
        return SYNTHESIS.model_copy(update={"suggested_corrections": [backed, unbacked, on_matching_check]})

    llm = ReviewFakeLLM(data_plan=plan, queries=queries, synthesis=synthesis)
    web = FakeWeb()
    d = await _review(tmp_path, llm, web)
    assert d.checks[0].status == "mismatch"
    assert "true number of incident cases" in web.queries
    sent = next(u for name, u, _ in llm.calls if name == "ExternalQueryPlan")
    assert "cases:" in sent and "the paper reports 44, the data gives 41" in sent
    assert [(s.check_id, s.suggested_value) for s in d.suggested_corrections] == [("cases", "41")]
    assert d.suggested_corrections[0].citations[0].kind == "external"
    source = next(x for x in d.external if x.url == EXTERNAL_URL)
    assert source.check_ids == ["cases"]


async def test_local_external_document_cited(tmp_path: Path) -> None:
    root = tmp_path / "papers"
    folder = make_paper(root)
    (folder / "external").mkdir()
    (folder / "external" / "guideline.md").write_text(
        "Guideline summary. " + EXTERNAL_QUOTE + " End.", encoding="utf-8"
    )
    d = await _review(tmp_path, ReviewFakeLLM())  # --no-web: local documents still count
    assert [(x.id, x.origin, x.status) for x in d.external] == [("X1", "local", "ok")]
    v = d.verdicts[0]
    assert v.verdict == "Supported"
    ext = next(c for c in v.citations if c.kind == "external")
    assert ext.label == "X1 · external/guideline.md" and ext.href.startswith("file:///")
    assert not any("External web search is off" in w for w in d.warnings)


async def test_figure_pages_sent_as_images(tmp_path: Path) -> None:
    llm = ReviewFakeLLM()
    d = await _review(tmp_path, llm)
    figure_calls = [c for c in llm.calls if c[0] == "FigureReading"]
    assert len(figure_calls) == 1 and figure_calls[0][2] == 1
    assert d.figures[0].id == "FIG-p2-1" and d.figures[0].page == 2
    png = tmp_path / "out" / "01_Test_Paper" / "figures" / "page-002.png"
    assert png.read_bytes().startswith(b"\x89PNG")


async def test_no_figures_no_vision_calls(tmp_path: Path) -> None:
    llm = ReviewFakeLLM()
    pages = [p.replace("Figure 1.", "As described") for p in PAPER_PAGES]
    d = await _review(tmp_path, llm, pages=pages)
    assert llm.count("FigureReading") == 0 and d.figures == []


async def test_figure_cap_warns(tmp_path: Path) -> None:
    llm = ReviewFakeLLM()
    pages = [f"Figure {i}. Caption {i}\nSome text." for i in range(1, 5)]
    root = tmp_path / "papers"
    make_paper(root, pages=pages)
    deps = _deps(tmp_path, llm, max_figure_pages=2)
    d = await review_paper(discover(root)[0], deps)
    assert llm.count("FigureReading") == 2
    assert any("only the first 2 were read" in w and "page(s) 3, 4" in w for w in d.warnings)


async def test_data_check_executed_and_cited(tmp_path: Path) -> None:
    d = await _review(tmp_path, ReviewFakeLLM())
    statuses = {r.spec.id: r.status for r in d.checks}
    assert statuses == {"cases": "match", "at_risk": "computed", "pct": "computed"}
    data_file = next(f for f in d.files if f.rel == "data/figure_1b_counts.csv")
    assert data_file.status == "verified" and data_file.kind == "extract"
    cited = [c for c in d.verdicts[0].citations if c.kind == "data_check"][0]
    assert "data/figure_1b_counts.csv · D2" in cited.label


async def test_code_never_executed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    import subprocess

    def boom(*a: Any, **k: Any) -> Any:
        raise AssertionError("code must never be executed")

    monkeypatch.setattr(subprocess, "Popen", boom)
    monkeypatch.setattr(os, "system", boom)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", boom)
    d = await _review(tmp_path, ReviewFakeLLM(), with_code=True)
    code_file = next(f for f in d.files if f.rel == "code/analysis.py")
    assert code_file.status == "not_run" and "never executed" in code_file.note
    assert d.code and d.code[0].citation is not None and "line 2" in d.code[0].citation.label
    assert not (tmp_path / "papers" / "01_Test_Paper" / "executed.txt").exists()


async def test_missing_pdf_failed_dossier_others_continue(tmp_path: Path) -> None:
    root = tmp_path / "papers"
    make_paper(root, "01_No_Pdf", with_pdf=False)
    make_paper(root, "02_Good")
    deps = _deps(tmp_path, ReviewFakeLLM())
    result = await run_review(discover(root), deps, PLAN)
    by_id = {d.paper_id: d for d in result.dossiers}
    assert by_id["01_No_Pdf"].status == "failed" and "paper.pdf not found" in by_id["01_No_Pdf"].error
    assert by_id["01_No_Pdf"].failed_stage == "ingest"
    assert by_id["02_Good"].status == "ok"
    assert (tmp_path / "out" / "01_No_Pdf" / "dossier.html").is_file()
    assert result.run.papers_failed == 1 and result.run.papers_ok == 1


async def test_corrupt_pdf_failed_dossier(tmp_path: Path) -> None:
    root = tmp_path / "papers"
    folder = make_paper(root)
    (folder / "paper.pdf").write_bytes(b"garbage")
    d = await review_paper(discover(root)[0], _deps(tmp_path, ReviewFakeLLM()))
    assert d.status == "failed" and d.failed_stage == "ingest"


async def test_stage_error_degrades_not_fails(tmp_path: Path) -> None:
    llm = ReviewFakeLLM(errors={FigureReading: LLMResponseError("fake", "bad figure output")})
    d = await _review(tmp_path, llm)
    assert d.status == "ok"
    assert d.figures[0].observation is None and d.figures[0].error == "bad figure output"


async def test_unrenderable_figure_page_degrades_not_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # CR-4: a page pdfium cannot render degrades that figure; the paper is still reviewed
    import pypdfium2 as pdfium

    def broken_render(self: object, **kw: object) -> object:
        raise pdfium.PdfiumError("Failed to render page")

    monkeypatch.setattr(pdfium.PdfPage, "render", broken_render)
    llm = ReviewFakeLLM()
    d = await _review(tmp_path, llm)
    assert d.status == "ok", d.error
    assert d.figures[0].observation is None and "could not render page 2" in (d.figures[0].error or "")
    assert llm.count("FigureReading") == 0 and d.verdicts


async def test_provider_auth_error_aborts_run(tmp_path: Path) -> None:
    root = tmp_path / "papers"
    make_paper(root)
    llm = ReviewFakeLLM(errors={ClaimsExtraction: LLMAuthError("fake", "not logged in")})
    with pytest.raises(LLMAuthError):
        await run_review(discover(root), _deps(tmp_path, llm), PLAN)


async def test_summary_over_150_words_retried_then_trimmed(tmp_path: Path) -> None:
    long = "This sentence has exactly eight words in it. " * 25  # 200 words
    llm = ReviewFakeLLM(claims=CLAIMS.model_copy(update={"summary": long}))
    d = await _review(tmp_path, llm)
    assert llm.count("ClaimsExtraction") == 2
    assert "140" in [c for c in llm.calls if c[0] == "ClaimsExtraction"][1][1]  # retry note sent
    assert d.summary_words <= 150 and d.summary.endswith(".")
    assert any("trimmed" in w for w in d.warnings)


def test_trim_summary_without_sentence_end() -> None:
    text = " ".join(["word"] * 200)
    trimmed = trim_summary(text)
    assert len(trimmed.split()) <= 150 and trimmed.endswith("…")


async def test_claim_count_enforced(tmp_path: Path) -> None:
    many = CLAIMS.model_copy(update={"claims": CLAIMS.claims * 3})  # 9 claims
    llm = ReviewFakeLLM(claims=many)
    d = await _review(tmp_path, llm)
    assert len(d.claims) == 7 and llm.count("ClaimsExtraction") == 2

    few = CLAIMS.model_copy(update={"claims": CLAIMS.claims[:2]})
    llm2 = ReviewFakeLLM(claims=few)
    d2 = await _review(tmp_path / "second", llm2)
    assert len(d2.claims) == 2 and llm2.count("ClaimsExtraction") == 2
    assert any("Fewer than 3 main claims" in w for w in d2.warnings)


async def test_correction_reported(tmp_path: Path) -> None:
    llm = ReviewFakeLLM(claims=lambda n: correction_claims())
    d = await _review(tmp_path, llm, with_correction=True)
    first_call = [c for c in llm.calls if c[0] == "ClaimsExtraction"][0][1]
    assert "<correction" in first_call and "hazard ratio should read 1.12" in first_call
    assert first_call.index("<correction") < first_call.index("<paper")
    assert d.corrections and d.corrections[0].change == "HR 1.12 not 1.21"
    assert next(f for f in d.files if f.rel == "supplements/correction.pdf").role == "correction"


async def test_paper_concurrency_bounded(tmp_path: Path) -> None:
    root = tmp_path / "papers"
    for i in range(4):
        make_paper(root, f"0{i}_P")
    active = 0
    peak = 0
    import investigator.review_graph as rg

    original = rg.review_paper

    async def tracking(paper: Any, deps: Any) -> Any:
        nonlocal active, peak
        active += 1
        peak = max(peak, active)
        try:
            await asyncio.sleep(0.05)
            return await original(paper, deps)
        finally:
            active -= 1

    rg_review = rg.review_paper
    rg.review_paper = tracking  # type: ignore[assignment]
    try:
        await run_review(discover(root), _deps(tmp_path, ReviewFakeLLM(), paper_concurrency=2), PLAN)
    finally:
        rg.review_paper = rg_review  # type: ignore[assignment]
    assert peak == 2


async def test_collection_summary_and_index_written(tmp_path: Path) -> None:
    root = tmp_path / "papers"
    make_paper(root, "01_A")
    make_paper(root, "02_B")
    result = await run_review(discover(root), _deps(tmp_path, ReviewFakeLLM(), FakeWeb()), PLAN)
    out = tmp_path / "out"
    index = (out / "index.html").read_text(encoding="utf-8")
    assert 'href="01_A/dossier.html"' in index and 'href="02_B/dossier.html"' in index
    collection = json.loads((out / "collection.json").read_text(encoding="utf-8"))
    assert collection["run"]["llm_calls"] > 0 and collection["run"]["tokens_reported"] is True
    assert result.summary.compared_papers == ["01_A", "02_B"]
    assert result.summary.further_evidence == ["Replication."]
    assert result.run.firecrawl_calls > 0


async def test_approximate_check_file_status_not_verified(tmp_path: Path) -> None:
    # CR-26/CR-32: a check that agrees only under a loose model tolerance doesn't verify its file
    plan = DataCheckPlan(
        checks=[
            spec(
                "cases",
                op="cell",
                cell="D2",
                has_reported_value=True,
                reported_value=45,
                reported_text="45",
                tolerance=6,
            ),  # D2 is 41: 4 away, printed ±0.5  # fmt: skip
        ]
    )
    d = await _review(tmp_path, ReviewFakeLLM(data_plan=plan))
    assert [r.status for r in d.checks] == ["approximate"]
    data_file = next(f for f in d.files if f.rel == "data/figure_1b_counts.csv")
    assert data_file.status == "read" and "approximately" in data_file.note
    cited = [c for v in d.verdicts for c in v.citations if c.kind == "data_check"]
    assert cited and all(c.stance == "neutral" for c in cited)


# --- per-stage providers (Task 6) ---

STAGE_SCHEMAS = {
    "claims": "ClaimsExtraction",
    "figures": "FigureReading",
    "data": "DataCheckPlan",
    "code": "CodeReview",
    "queries": "ExternalQueryPlan",
    "assess": "ClaimAssessment",
    "synthesis": "DossierSynthesis",
    "collection": "CollectionSynthesis",
}


async def test_stage_routing_sends_each_stage_to_its_client(tmp_path: Path) -> None:
    # AC-2: one fake per stage; each receives only its own stage's schema
    root = tmp_path / "papers"
    make_paper(root, with_code=True)
    fakes = {stage: ReviewFakeLLM() for stage in STAGE_SCHEMAS}
    default = ReviewFakeLLM()
    deps = replace(_deps(tmp_path, default, FakeWeb()), stage_llms=dict(fakes))  # type: ignore[arg-type]
    result = await run_review(discover(root), deps, PLAN)
    assert result.dossiers[0].status == "ok", result.dossiers[0].error
    for stage, fake in fakes.items():
        assert fake.calls, f"stage {stage} got no call"
        assert {c[0] for c in fake.calls} == {STAGE_SCHEMAS[stage]}, stage
    assert default.calls == []


async def test_unmapped_stages_use_default_llm(tmp_path: Path) -> None:
    # AC-1: only "queries" is mapped; everything else goes to the default client
    root = tmp_path / "papers"
    make_paper(root)
    queries, default = ReviewFakeLLM(), ReviewFakeLLM()
    deps = replace(_deps(tmp_path, default, FakeWeb()), stage_llms={"queries": queries})
    await run_review(discover(root), deps, PLAN)
    assert {c[0] for c in queries.calls} == {"ExternalQueryPlan"}
    assert "ExternalQueryPlan" not in {c[0] for c in default.calls}
    assert {"ClaimsExtraction", "ClaimAssessment", "DossierSynthesis"} <= {c[0] for c in default.calls}


async def test_dossier_llm_calls_counts_all_stage_clients(tmp_path: Path) -> None:
    # AC-8: the dossier's llm_calls is the sum over every stage client the paper used
    root = tmp_path / "papers"
    make_paper(root)
    queries, default = ReviewFakeLLM(), ReviewFakeLLM()
    deps = replace(_deps(tmp_path, default, FakeWeb()), stage_llms={"queries": queries, "claims": default})
    paper = discover(root)[0]
    d = await review_paper(paper, deps)
    assert queries.calls and d.llm_calls == len(queries.calls) + len(default.calls)


async def test_run_info_lists_stages_and_provider_usage(tmp_path: Path) -> None:
    # AC-8: RunInfo names each stage's provider and gives calls/tokens per distinct client
    root = tmp_path / "papers"
    make_paper(root)
    local = ProviderChoice(provider="local", model="gpt-oss-20b")
    plan = StagePlan(default=CHOICE, stages={"queries": local, "claims": local})
    shared_local, default = ReviewFakeLLM(), ReviewFakeLLM()
    deps = replace(
        _deps(tmp_path, default, FakeWeb()), stage_llms={"queries": shared_local, "claims": shared_local}
    )
    result = await run_review(discover(root), deps, plan)
    run = result.run
    stages = {s.stage: s.provider for s in run.stages}
    assert list(stages) == list(STAGES)
    assert stages["queries"] == stages["claims"] == "Local (OpenAI-compatible) · gpt-oss-20b"
    assert stages["assess"] == "Claude Code (headless) · opus"
    assert [(p.provider, p.calls) for p in run.providers] == [
        ("Claude Code (headless) · opus", len(default.calls)),
        ("Local (OpenAI-compatible) · gpt-oss-20b", len(shared_local.calls)),
    ]
    assert run.llm_calls == len(default.calls) + len(shared_local.calls)
    assert run.input_tokens == 10 * run.llm_calls and run.tokens_reported
    saved = json.loads((tmp_path / "out" / "collection.json").read_text(encoding="utf-8"))["run"]
    assert len(saved["stages"]) == 8 and len(saved["providers"]) == 2


async def test_provider_level_error_in_stage_client_aborts(tmp_path: Path) -> None:
    # EC-17: a bad key on one stage's client still aborts the whole run
    root = tmp_path / "papers"
    make_paper(root)
    broken = ReviewFakeLLM(errors={ExternalQueryPlan: LLMAuthError("local", "key rejected")})
    deps = replace(_deps(tmp_path, ReviewFakeLLM(), FakeWeb()), stage_llms={"queries": broken})
    with pytest.raises(LLMAuthError):
        await run_review(discover(root), deps, PLAN)


# --- dossier-language ---------------------------------------------------------------------------

PROSE_SCHEMAS = {
    "ClaimsExtraction",
    "FigureReading",
    "DataCheckPlan",
    "CodeReview",
    "ClaimAssessment",
    "DossierSynthesis",
}


async def test_spanish_run_prompts_and_dossier(tmp_path: Path) -> None:
    # AC-3, AC-5, AC-6: prose stages get the Spanish rule, query planning does not; quotes still verify
    llm = ReviewFakeLLM()
    root = tmp_path / "papers"
    make_paper(root, with_code=True)
    d = await review_paper(discover(root)[0], _deps(tmp_path, llm, FakeWeb(), dossier_language="es"))
    assert d.status == "ok", d.error
    rule = prompts.language_rule("es")
    seen = {schema for schema, _ in llm.systems}
    assert seen >= PROSE_SCHEMAS and "ExternalQueryPlan" in seen
    for schema, system in llm.systems:
        assert (rule in system) == (schema in PROSE_SCHEMAS), schema
    assert d.language == "es"
    assert all(v.verdict == "Supported" for v in d.verdicts)
    assert all(c.citation is not None for c in d.claims)
    data_file = next(f for f in d.files if f.rel == "data/figure_1b_counts.csv")
    assert data_file.note == "1 verificación(es) coincidieron"
    # VD-2: the Files-table notes the code writes are Spanish too
    notes = {f.rel: f.note for f in d.files}
    assert notes["paper.pdf"].endswith(" páginas")
    assert notes["code/analysis.py"] == "solo se leyó; el código aportado nunca se ejecuta"
    saved = json.loads((tmp_path / "out" / "01_Test_Paper" / "dossier.json").read_text(encoding="utf-8"))
    assert saved["language"] == "es" and saved["verdicts"][0]["verdict"] == "Supported"


async def test_english_run_prompts_say_write_in_english(tmp_path: Path) -> None:
    # EC-8: the default run is English and every prose stage says so
    llm = ReviewFakeLLM()
    d = await _review(tmp_path, llm, FakeWeb())
    assert d.language == "en"
    assert all(s.endswith("Write in English.") for schema, s in llm.systems if schema in PROSE_SCHEMAS)


async def test_spanish_warnings(tmp_path: Path) -> None:
    # AC-4: code-written warnings and verdict notes are Spanish
    few = CLAIMS.model_copy(update={"claims": CLAIMS.claims[:2]})
    root = tmp_path / "papers"
    make_paper(root)
    d = await review_paper(
        discover(root)[0], _deps(tmp_path, ReviewFakeLLM(claims=few), dossier_language="es")
    )
    assert "Se identificaron menos de 3 afirmaciones principales (2)." in d.warnings
    assert any(w.startswith("La búsqueda web externa está desactivada") for w in d.warnings)
    assert not any("Fewer than" in w for w in d.warnings)
    notes = [v.enforcement_note for v in d.verdicts if v.enforcement_note]
    assert notes and all(n.startswith("Veredicto del modelo “Respaldada” cambiado a") for n in notes)


async def test_collection_language_and_note_in_spanish(
    tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    # AC-7, AC-9: one paper → Spanish "nothing to compare" note, run.language, log line
    root = tmp_path / "papers"
    make_paper(root, "01_A")
    llm = ReviewFakeLLM()
    with caplog.at_level("INFO", logger="investigator.review_graph"):
        result = await run_review(
            discover(root), _deps(tmp_path, llm, FakeWeb(), dossier_language="es"), PLAN
        )
    assert result.summary.note == "Solo hay un dossier completo: no hay nada que comparar entre artículos."
    assert result.run.language == "es"
    assert any("review started" in r.message and "language=es" in r.message for r in caplog.records)
    collection = json.loads((tmp_path / "out" / "collection.json").read_text(encoding="utf-8"))
    assert collection["run"]["language"] == "es"
    assert any(
        schema == "CollectionSynthesis" and prompts.language_rule("es") in s for schema, s in llm.systems
    )
    assert '<html lang="es">' in (tmp_path / "out" / "index.html").read_text(encoding="utf-8")


async def test_unreadable_data_file_note_in_spanish(tmp_path: Path) -> None:
    # CR-1: the Files-table note of a data file that cannot be read follows the dossier language
    root = tmp_path / "papers"
    folder = make_paper(root)
    (folder / "data" / "broken.xlsx").write_bytes(b"not a workbook")
    d = await review_paper(discover(root)[0], _deps(tmp_path, ReviewFakeLLM(), dossier_language="es"))
    broken = next(f for f in d.files if f.rel == "data/broken.xlsx")
    assert broken.status == "not_read" and broken.note.startswith("no se pudo leer: ")
