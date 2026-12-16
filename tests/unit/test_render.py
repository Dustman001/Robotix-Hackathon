import json
import re
from pathlib import Path
from string import Formatter

from investigator.i18n import _TEXT, sections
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


# --- dossier-language ---------------------------------------------------------------------------


def _english_fragments(prefixes: tuple[str, ...]) -> set[str]:
    """Every fixed piece (≥ 4 chars) of the English catalog labels that differs in Spanish."""
    out: set[str] = set()
    for key, texts in _TEXT.items():
        if key.startswith(prefixes) and texts["en"] != texts["es"]:
            for literal, *_ in Formatter().parse(texts["en"]):
                piece = literal.strip(" :·.“”")
                if len(piece) >= 4 and piece not in texts["es"]:
                    out.add(piece)
    return out


def _body(html: str) -> str:
    """The page without its <style> block (CSS words such as "none" are not labels)."""
    return re.sub(r"<style>.*?</style>", "", html, flags=re.S)


def _full_spanish_dossier() -> Dossier:
    from review_fixtures import spec

    from investigator.checks import CheckResult
    from investigator.review_models import (
        CodeNote,
        CodeResult,
        CorrectionNote,
        FigureObservation,
        FigureResult,
        FileStatus,
        Problem,
    )

    base = _external_dossier()
    verdicts = [v.model_copy(update={"enforcement_note": "nota"}) for v in base.verdicts]
    verdicts[0] = verdicts[0].model_copy(update={"dropped_citations": 2, "error": "fallo"})
    obs = FigureObservation(
        figure_label="Figure 1",
        shows="muestra",
        values=["0.58"],
        consistent_with_text="unclear",
        issue="",
        claim_ids=[],
    )
    check = CheckResult(
        spec=spec("m1", description="casos", has_reported_value=True, reported_value=41, reported_text="41"),
        status="mismatch", computed=40.0, reason="", file_rel="d.csv", sheet="", range_ref="D2",
        data_kind="extract",
    )  # fmt: skip
    return base.model_copy(
        update={
            "language": "es",
            "title": "Artículo A",
            "verdicts": verdicts,
            "warnings": ["<b>{x}</b>"],
            "corrections": [CorrectionNote(source_file="erratum.pdf", page=1, change="cambio")],
            "files": [
                FileStatus(
                    rel="d.csv",
                    role="data",
                    kind="unknown",
                    material_type="",
                    status="failed",
                    note="",
                    href="",
                ),
                FileStatus(
                    rel="code/a.py",
                    role="code",
                    kind="unknown",
                    material_type="",
                    status="not_run",
                    note="",
                    href="",
                ),
            ],  # fmt: skip
            "checks": [check],
            "checks_dropped": 1,
            "figures": [
                FigureResult(id="FIG-p2-1", page=2, labels=["Figure 1"], image="f.png", observation=obs),
                FigureResult(
                    id="FIG-p3-1", page=3, labels=["Figure 2"], image="g.png", observation=None, error="e"
                ),
            ],
            "code": [
                CodeResult(
                    note=CodeNote(
                        file="code/a.py",
                        line_start=1,
                        line_end=2,
                        matches_methods="no",
                        note="n",
                        claim_ids=[],
                    ),
                    citation=None,
                )
            ],  # fmt: skip
            "web": [
                WebSource(
                    id="W1",
                    url="https://x.org",
                    title="t",
                    purpose="linked supplement",
                    status="not_retrieved",
                ),
                WebSource(
                    id="W2",
                    url="https://y.org",
                    title="u",
                    purpose="corrections/retractions search",
                    status="ok",
                ),
            ],
            "problems": [Problem(description="problema", citations=[], dropped_citations=1)],
            "missing_information": ["dato"],
            "questions": ["¿pregunta?"],
            "recommendation": "Minor revision",
            "confidence": "High",
            "confidence_reason": "motivo",
            "pdf_href": "file:///x/paper.pdf",
        }
    )


def test_spanish_dossier_labels_and_lang() -> None:
    # AC-3, EC-4
    html = dossier_html(_full_spanish_dossier())
    assert '<html lang="es">' in html
    assert _h2(html) == list(sections("es"))
    assert '<span class="badge supported">Respaldada</span>' in html
    assert (
        '<span class="badge not-independently-verified">No verificada de forma independiente</span>' in html
    )
    assert '<span class="badge minor-revision">Revisión menor</span>' in html
    assert "Confianza: <strong>Alta</strong>" in html
    assert (
        '<span class="badge mismatch">no coincide</span>' in html
        and '<span class="badge failed">fallido</span>' in html
    )
    assert "coincide con los métodos: no." in html and "Coherente con el texto: incierto" in html
    assert "&lt;b&gt;{x}&lt;/b&gt;" in html and "<b>{x}</b>" not in html


def test_spanish_dossier_has_no_english_labels() -> None:
    # AC-4, EC-2: neither a full nor a failed Spanish dossier keeps an English label
    deny = _english_fragments(("html.dossier.", "html.none_noted", "html.title"))
    deny |= {"linked supplement", "corrections/retractions search"}  # CR-2
    deny |= (
        set(SECTIONS)
        | {title.split(". ", 1)[1] for title in SECTIONS}
        | {"Supported", "Partially supported", "Minor revision", "High", "not run"}
    )
    assert {"Main claims", "External sources", "Data checks (computed by code)", "Missing information",
            "Suggested corrections", "Confidence", "No claims extracted",
            "Questions for the authors"} <= deny  # fmt: skip
    failed = _dossier(language="es", title="Artículo A", status="failed", error="boom", failed_stage="ingest")
    for html in (_body(dossier_html(_full_spanish_dossier())), _body(dossier_html(failed))):
        left = sorted(word for word in deny if word in html)
        assert left == [], left
    assert _h2(dossier_html(failed)) == list(sections("es"))
    assert "La revisión falló en la etapa “ingest”:" in dossier_html(failed)


def test_spanish_index_labels_and_lang() -> None:
    # AC-3, AC-4
    summary = CollectionSummary(compared_papers=[], conflicts=[], shared_data=[], further_evidence=[])
    run = RUN.model_copy(update={"language": "es", "web_all_failed": True, "external_all_failed": True})
    dossiers = [_full_spanish_dossier(), _dossier(paper_id="02_B", title="B", status="failed", language="es")]
    html = _body(index_html(summary, dossiers, run))
    assert '<html lang="es">' in html
    for header in (
        "<h1>Collection review</h1>",
        "<h2>Papers</h2>",
        "<th>Recommendation</th>",
        "<h2>Run</h2>",
    ):
        assert header not in html
    assert "<h2>Artículos</h2>" in html and "<h2>Ejecución</h2>" in html
    assert '<span class="badge supported">Respaldada: 1</span>' in html
    assert (
        '<span class="badge not-independently-verified">No verificada de forma independiente: 1</span>'
        in html
    )
    assert '<span class="badge failed">fallido</span>' in html
    left = sorted(word for word in _english_fragments(("html.index.", "html.none_noted")) if word in html)
    assert left == [], left


def test_english_dossier_unchanged() -> None:
    # AC-8: English stays the default and keeps today's text
    html = dossier_html(_external_dossier())
    assert '<html lang="en">' in html and _h2(html) == list(SECTIONS)
    assert "<h3>External sources</h3>" in html and "Searches: <code>" in html
    summary = CollectionSummary(compared_papers=[], conflicts=[], shared_data=[], further_evidence=[])
    assert '<html lang="en">' in index_html(summary, [], RUN)


def test_spanish_json_keeps_english_enums(tmp_path: Path) -> None:
    # AC-7
    write_dossier(_full_spanish_dossier(), tmp_path)
    saved = json.loads((tmp_path / "01_A" / "dossier.json").read_text(encoding="utf-8"))
    assert saved["language"] == "es" and saved["verdicts"][0]["verdict"] == "Supported"
    assert saved["recommendation"] == "Minor revision" and saved["confidence"] == "High"
