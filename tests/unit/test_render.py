import re
from pathlib import Path

from investigator.render import SECTIONS, dossier_html, index_html, write_dossier, write_index
from investigator.review_models import (
    Citation,
    ClaimVerdict,
    CollectionFinding,
    CollectionSummary,
    Dossier,
    ProviderUsage,
    RunInfo,
    StageProvider,
    WebSource,
)

RUN = RunInfo(
    started_at="2026-12-07T10:00:00+00:00",
    duration_s=125.0,
    provider="Claude Code (headless) · opus",
    model="opus",
    llm_calls=42,
    input_tokens=1000,
    output_tokens=200,
    tokens_reported=True,
    firecrawl_calls=3,
    web_enabled=True,
    web_all_failed=False,
    papers_ok=1,
    papers_failed=1,
)


def _dossier(**kw: object) -> Dossier:
    base: dict[str, object] = {
        "paper_id": "01_A",
        "title": "Paper A",
        "status": "ok",
        "summary": "S",
        "summary_words": 1,
    }
    base.update(kw)
    return Dossier.model_validate(base)


def _h2(html: str) -> list[str]:
    return re.findall(r"<h2[^>]*>(.*?)</h2>", html)


def test_dossier_has_seven_sections_in_order() -> None:
    assert _h2(dossier_html(_dossier())) == list(SECTIONS)
    assert _h2(dossier_html(_dossier(status="failed", error="boom", failed_stage="ingest"))) == list(SECTIONS)


def test_citations_rendered_as_links() -> None:
    cite = Citation(
        kind="paper",
        paper_id="01_A",
        label="01_A · paper.pdf p. 2",
        href="file:///x/paper.pdf#page=2",
        quote="The C statistic was 0.581.",
        page=2,
    )
    verdict = ClaimVerdict(
        claim_id="C1",
        verdict="Supported",
        rationale="r",
        citations=[cite],
        dropped_citations=1,
        downgraded=False,
    )
    html = dossier_html(_dossier(verdicts=[verdict]))
    assert '<a href="file:///x/paper.pdf#page=2">01_A · paper.pdf p. 2</a>' in html
    assert "1 citation(s) dropped" in html


def test_script_in_text_is_escaped() -> None:
    html = dossier_html(
        _dossier(
            summary="<script>alert(1)</script>",
            web=[WebSource(id="W1", url="javascript:alert(1)", title="evil", purpose="p", status="ok")],
        )
    )
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in html
    assert 'href="javascript:' not in html


def test_index_links_every_dossier_and_shows_run_info(tmp_path: Path) -> None:
    dossiers = [_dossier(), _dossier(paper_id="02_B", status="failed", error="paper.pdf not found")]
    summary = CollectionSummary(compared_papers=["01_A"], conflicts=[], shared_data=[], further_evidence=[])
    write_index(summary, dossiers, RUN, tmp_path)
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert 'href="01_A/dossier.html"' in html and 'href="02_B/dossier.html"' in html
    assert "125 s" in html and "42" in html and "1000 input · 200 output" in html
    assert "paper.pdf not found" in html
    assert (tmp_path / "collection.json").is_file()


def test_no_conflicts_text() -> None:
    summary = CollectionSummary(
        compared_papers=["01_A", "02_B"], conflicts=[], shared_data=[], further_evidence=[]
    )
    html = index_html(summary, [_dossier()], RUN)
    assert "No conflicts found." in html and "No shared data found." in html and "01_A, 02_B" in html
    with_conflict = summary.model_copy(
        update={
            "conflicts": [CollectionFinding(description="Opposite effect sizes", paper_ids=["01_A", "02_B"])]
        }
    )
    assert "Opposite effect sizes" in index_html(with_conflict, [_dossier()], RUN)


def test_tokens_not_reported_text() -> None:
    summary = CollectionSummary(compared_papers=[], conflicts=[], shared_data=[], further_evidence=[])
    html = index_html(summary, [], RUN.model_copy(update={"tokens_reported": False}))
    assert "not reported by the provider" in html


def test_failed_dossier_renders_error(tmp_path: Path) -> None:
    path = write_dossier(
        _dossier(status="failed", error="paper.pdf not found", failed_stage="ingest"), tmp_path
    )
    html = path.read_text(encoding="utf-8")
    assert "Review failed" in html and "paper.pdf not found" in html and "ingest" in html
    assert (tmp_path / "01_A" / "dossier.json").is_file()


def _external_dossier() -> Dossier:
    from investigator.review_models import ExternalSource, SuggestedCorrection

    ext = Citation(
        kind="external", paper_id="01_A", label="X1 · journal.example.org", href="https://journal.example.org/r",
        quote="An independent cohort confirmed it.", stance="supports",
    )  # fmt: skip
    paper = Citation(kind="paper", paper_id="01_A", label="01_A · paper.pdf p. 2", href="", quote="q", page=2)
    verdicts = [
        ClaimVerdict(claim_id="C1", verdict="Supported", rationale="r1", citations=[ext, paper],
                     dropped_citations=0, downgraded=False),
        ClaimVerdict(claim_id="C2", verdict="Not independently verified", rationale="r2", citations=[paper],
                     dropped_citations=0, downgraded=True,
                     enforcement_note="Model verdict “Supported” changed to “Not independently verified”."),
    ]  # fmt: skip
    external = [
        ExternalSource(id="X1", origin="web", url="https://journal.example.org/r", title="Replication",
                       kind="page", status="ok", claim_ids=["C1"], query="genotype score replication"),
        ExternalSource(id="X2", origin="web", url="https://pubmed.example.org/1", title="Paper A",
                       kind="page", status="excluded", note="same publication (same title)"),
        ExternalSource(id="X3", origin="web", title="q3", query="q3", kind="snippet", status="unavailable",
                       note="search down"),
    ]  # fmt: skip
    suggestion = SuggestedCorrection(
        check_id="cases", paper_value="44", suggested_value="41", explanation="The registry reports 41.",
        citations=[ext],
    )  # fmt: skip
    return _dossier(
        verdicts=verdicts, external=external, external_queries=["genotype score replication"],
        suggested_corrections=[suggestion],
    )  # fmt: skip


def test_niv_badge_and_external_sources_rendered() -> None:
    html = dossier_html(_external_dossier())
    assert '<span class="badge not-independently-verified">Not independently verified</span>' in html
    assert "changed to “Not independently verified”" in html
    assert "<h4>External evidence</h4>" in html and "<h4>Paper and data</h4>" in html
    assert '<a href="https://journal.example.org/r">Replication</a>' in html
    assert "same publication (same title)" in html and "search down" in html
    assert '<span class="badge excluded">excluded</span>' in html
    assert "<code>genotype score replication</code>" in html
    assert _h2(html) == list(SECTIONS)


def test_suggested_corrections_in_section_6() -> None:
    html = dossier_html(_external_dossier())
    section6 = html.split(SECTIONS[5])[1].split(SECTIONS[6])[0]
    assert "Suggested corrections" in section6
    assert (
        "The paper reports <strong>44</strong>; an independent source gives <strong>41</strong>" in section6
    )
    assert "X1 · journal.example.org" in section6
    empty = dossier_html(_dossier())
    assert "a correction is suggested only when a data check did not match" in empty


def test_index_warns_when_external_search_failed() -> None:
    summary = CollectionSummary(compared_papers=[], conflicts=[], shared_data=[], further_evidence=[])
    html = index_html(
        summary, [], RUN.model_copy(update={"external_all_failed": True, "external_searches": 6})
    )
    assert "Every external search failed" in html and "<td>6</td>" in html
    assert "verdicts are unaffected" not in html
    off = index_html(summary, [], RUN.model_copy(update={"web_enabled": False}))
    assert "external/ folder" in off and "Every external search failed" not in off
    counts = index_html(summary, [_external_dossier()], RUN)
    assert "Not independently verified: 1" in counts


def test_index_shows_stage_providers_and_usage() -> None:
    # AC-8: mapped stages and per-provider calls are visible on the index
    default, local = "Claude Code (headless) · opus", "Local (OpenAI-compatible) · gpt-oss-20b"
    run = RUN.model_copy(
        update={
            "stages": [
                StageProvider(stage="claims", provider=local),
                StageProvider(stage="assess", provider=default),
                StageProvider(stage="queries", provider=local),
            ],
            "providers": [
                ProviderUsage(
                    provider=default, calls=30, input_tokens=900, output_tokens=150, tokens_reported=True
                ),
                ProviderUsage(
                    provider=local, calls=12, input_tokens=100, output_tokens=50, tokens_reported=True
                ),
            ],
        }
    )
    summary = CollectionSummary(compared_papers=[], conflicts=[], shared_data=[], further_evidence=[])
    html = index_html(summary, [], run)
    assert f"claims → {local}; queries → {local}; every other stage: default" in html
    assert "assess →" not in html
    assert f"{default}: 30 calls · 900 input · 150 output" in html and f"{local}: 12 calls" in html


def test_index_single_provider_shows_default_only() -> None:
    summary = CollectionSummary(compared_papers=[], conflicts=[], shared_data=[], further_evidence=[])
    html = index_html(summary, [], RUN)
    assert "Claude Code (headless) · opus" in html and "opus · opus" not in html
    assert "all stages: default" in html and "Calls by provider" not in html
