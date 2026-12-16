from pathlib import Path

import pytest
from pdf_builder import write_pdf
from review_fixtures import make_paper, spec

from investigator.checks import CheckResult
from investigator.citations import (
    CitationContext,
    enforce_verdict,
    href_for_url,
    verify,
    verify_all,
    verify_suggestion,
)
from investigator.collection import discover
from investigator.pdf_text import extract_pages
from investigator.review_models import (
    Citation,
    ExternalSource,
    FigureObservation,
    FigureResult,
    LLMCitation,
    SuggestedCorrectionItem,
    WebSource,
)

EXT_QUOTE = "An independent cohort of 5,000 adults confirmed the modest gain in the C statistic."
EXT_TEXT = "Introduction text. " * 10 + EXT_QUOTE + " More text."


@pytest.fixture
def ctx(tmp_path: Path) -> CitationContext:
    folder = make_paper(tmp_path / "papers", with_code=True)
    write_pdf(
        folder / "external" / "replication.pdf",
        ["Replication intro.", "The score added little in our cohort too."],
    )
    paper = discover(tmp_path / "papers")[0]
    rep_pages = extract_pages(folder / "external" / "replication.pdf").pages
    pages = extract_pages(folder / "paper.pdf")
    obs = FigureObservation(
        figure_label="Figure 1",
        shows="Incidence rises with score",
        values=[],
        consistent_with_text="yes",
        issue="",
        claim_ids=["C1"],
    )
    executed = CheckResult(
        spec=spec("c1", op="cell", cell="D2", has_reported_value=True, reported_value=41, reported_text="41"),
        status="match",
        computed=41.0,
        reason="",
        file_rel="data/figure_1b_counts.csv",
        sheet="",
        range_ref="D2",
        data_kind="extract",
    )
    invalid = executed.model_copy(update={"status": "invalid", "computed": None})
    mismatch = executed.model_copy(update={"status": "mismatch", "computed": 40.0})
    approximate = executed.model_copy(update={"status": "approximate", "computed": 40.6})
    return CitationContext(
        paper=paper,
        pdfs={"paper.pdf": pages},
        figures={
            "FIG-p2-1": FigureResult(id="FIG-p2-1", page=2, labels=["Figure 1"], image="", observation=obs)
        },
        checks={"c1": executed, "bad": invalid, "m1": mismatch, "a1": approximate},
        code_lines={"code/analysis.py": 3},
        web=[
            WebSource(id="W1", url="https://example.org/a", title="t", purpose="p", status="ok"),
            WebSource(id="W2", url="javascript:alert(1)", title="t", purpose="p", status="ok"),
        ],
        external=[
            ExternalSource(id="X1", origin="web", url="https://journal.example.org/rep", title="Replication",
                           kind="page", status="ok", text=EXT_TEXT),
            ExternalSource(id="X2", origin="web", url="https://pubmed.example.org/1", title="Paper copy",
                           kind="page", status="excluded", note="same publication"),
            ExternalSource(id="X3", origin="local", rel="external/replication.pdf", title="replication.pdf",
                           kind="document", status="ok", pages=rep_pages),
            ExternalSource(id="X4", origin="web", url="https://paywalled.example.org/a", title="Paywalled",
                           kind="snippet", status="ok", text=EXT_TEXT),
        ],
    )  # fmt: skip


def cite(kind: str, ref: str = "", page: int = -1, quote: str = "", stance: str = "neutral") -> LLMCitation:
    return LLMCitation(kind=kind, ref=ref, page=page, quote=quote, stance=stance)  # type: ignore[arg-type]


def test_paper_quote_on_page_verified(ctx: CitationContext) -> None:
    c = verify(cite("paper", "paper.pdf", 2, "The C statistic was 0.581 with the score"), ctx)
    assert c is not None and c.kind == "paper"
    assert c.href.endswith("paper.pdf#page=2") and c.href.startswith("file:///")
    assert "p. 2" in c.label and "0.581" in c.quote


def test_paper_quote_on_other_page_fixes_page(ctx: CitationContext) -> None:
    c = verify(cite("paper", "paper.pdf", 1, "The C statistic was 0.581 with the score"), ctx)
    assert c is not None and c.href.endswith("#page=2")


def test_paper_quote_absent_dropped(ctx: CitationContext) -> None:
    assert verify(cite("paper", "paper.pdf", 2, "The C statistic was 0.999 in every cohort"), ctx) is None
    assert verify(cite("paper", "data/figure_1b_counts.csv", 1, "The C statistic was 0.581"), ctx) is None


def test_paraphrased_quote_dropped(ctx: CitationContext) -> None:
    quote = "The score added not little to clinical risk factors for prediction."
    assert verify(cite("paper", "paper.pdf", 3, quote), ctx) is None


def test_data_check_citation_requires_executed_check(ctx: CitationContext) -> None:
    c = verify(cite("data_check", "c1"), ctx)
    assert (
        c is not None
        and "data/figure_1b_counts.csv · D2" in c.label
        and c.href.endswith("figure_1b_counts.csv")
    )
    assert "computed 41" in c.quote


def test_invalid_check_citation_dropped(ctx: CitationContext) -> None:
    assert verify(cite("data_check", "bad"), ctx) is None
    assert verify(cite("data_check", "nope"), ctx) is None


def test_figure_citation(ctx: CitationContext) -> None:
    c = verify(cite("figure", "FIG-p2-1"), ctx)
    assert c is not None and c.href.endswith("#page=2") and "Figure 1" in c.label
    assert verify(cite("figure", "FIG-p9-1"), ctx) is None


def test_code_line_range_checked(ctx: CitationContext) -> None:
    assert verify(cite("code", "code/analysis.py:2-3"), ctx) is not None
    assert verify(cite("code", "code/analysis.py:2-9"), ctx) is None
    assert verify(cite("code", "code/other.py:1"), ctx) is None


def test_web_only_verdict_downgraded(ctx: CitationContext) -> None:
    # plan v2 D-13: context web pages never count, even when the model says they support the claim
    kept, dropped = verify_all(
        [cite("web", "W1", stance="supports"), cite("web", "https://unknown.org")], ctx
    )
    assert len(kept) == 1 and dropped == 1 and kept[0].stance == "neutral"
    verdict, note = enforce_verdict("Supported", kept)
    assert verdict == "Cannot be assessed" and "no verified independent external source" in note


def test_supported_without_external_becomes_niv(ctx: CitationContext) -> None:
    # plan v2 (Q-13/Q-14, replaces test_supported_with_paper_citation_kept): the paper alone is not enough
    kept, _ = verify_all(
        [cite("paper", "paper.pdf", 2, "The C statistic was 0.581 with the score", "supports"),
         cite("data_check", "c1", stance="supports")],
        ctx,
    )  # fmt: skip
    verdict, note = enforce_verdict("Supported", kept)
    assert verdict == "Not independently verified" and "Supported" in note
    assert enforce_verdict("Partially supported", kept)[0] == "Not independently verified"
    assert enforce_verdict("Cannot be assessed", []) == ("Cannot be assessed", "")


def test_supported_with_external_supports_kept(ctx: CitationContext) -> None:
    kept, _ = verify_all([cite("external", "X1", quote=EXT_QUOTE, stance="supports")], ctx)
    assert [(c.kind, c.stance) for c in kept] == [("external", "supports")]
    assert kept[0].href == "https://journal.example.org/rep" and kept[0].label == "X1 · journal.example.org"
    assert enforce_verdict("Supported", kept) == ("Supported", "")


def test_external_quote_verified_in_text(ctx: CitationContext) -> None:
    c = verify(cite("external", "X4", quote=EXT_QUOTE, stance="supports"), ctx)
    assert c is not None and c.label.endswith("search snippet")


def test_external_quote_not_in_text_dropped(ctx: CitationContext) -> None:
    kept, dropped = verify_all(
        [cite("external", "X1", quote="An independent cohort refuted the gain in the C statistic."),
         cite("external", "X2", quote=EXT_QUOTE, stance="supports"),
         cite("external", "X9", quote=EXT_QUOTE, stance="supports")],
        ctx,
    )  # fmt: skip
    assert kept == [] and dropped == 3  # altered quote, excluded source, unknown id


def test_external_pdf_page_corrected(ctx: CitationContext) -> None:
    c = verify(cite("external", "X3", 1, "The score added little in our cohort too", "supports"), ctx)
    assert c is not None and c.page == 2 and c.href.endswith("replication.pdf#page=2")
    assert c.label == "X3 · external/replication.pdf p. 2"


def test_external_contradicts_only_not_support(ctx: CitationContext) -> None:
    kept, _ = verify_all(
        [cite("paper", "paper.pdf", 2, "The C statistic was 0.581 with the score", "supports"),
         cite("external", "X1", quote=EXT_QUOTE, stance="contradicts")],
        ctx,
    )  # fmt: skip
    assert enforce_verdict("Supported", kept)[0] == "Not independently verified"
    assert enforce_verdict("Not supported", kept) == ("Not supported", "")


def test_not_supported_by_mismatch_kept(ctx: CitationContext) -> None:
    kept, _ = verify_all([cite("data_check", "m1", stance="contradicts")], ctx)
    assert kept[0].stance == "contradicts"
    assert enforce_verdict("Not supported", kept) == ("Not supported", "")


def test_not_supported_by_matching_check_rejected(ctx: CitationContext) -> None:
    kept, _ = verify_all([cite("data_check", "c1", stance="contradicts")], ctx)
    assert kept[0].stance == "neutral"  # the check matched: it cannot contradict
    verdict, note = enforce_verdict("Not supported", kept)
    assert verdict == "Not independently verified" and "contradicts" in note


def test_niv_without_internal_becomes_cannot(ctx: CitationContext) -> None:
    assert enforce_verdict("Not independently verified", [])[0] == "Cannot be assessed"
    kept, _ = verify_all([cite("paper", "paper.pdf", 2, "The C statistic was 0.581 with the score")], ctx)
    assert enforce_verdict("Not independently verified", kept) == ("Not independently verified", "")


def test_suggestion_needs_external_citation(ctx: CitationContext) -> None:
    item = SuggestedCorrectionItem(
        check_id="m1", paper_value="41", suggested_value="40", explanation="Registry count is 40.",
        citations=[cite("data_check", "m1", stance="contradicts")],
    )  # fmt: skip
    assert verify_suggestion(item, ctx) is None
    backed = item.model_copy(
        update={"citations": [cite("external", "X1", quote=EXT_QUOTE, stance="supports")]}
    )
    suggestion = verify_suggestion(backed, ctx)
    assert (
        suggestion is not None
        and suggestion.suggested_value == "40"
        and suggestion.citations[0].kind == "external"
    )


def test_href_is_file_uri_with_page(ctx: CitationContext) -> None:
    c = verify(cite("paper", "paper.pdf", 3, "The score added little to clinical risk factors"), ctx)
    assert isinstance(c, Citation) and c.href.startswith("file:///") and c.href.endswith("#page=3")


def test_javascript_url_not_linked(ctx: CitationContext) -> None:
    assert href_for_url("javascript:alert(1)") == ""
    assert href_for_url("https://ok.org/x") == "https://ok.org/x"
    c = verify(cite("web", "W2"), ctx)
    assert c is not None and c.href == ""


def test_snippet_only_support_caps_supported_at_partial(ctx: CitationContext) -> None:
    # plan v5 D-13 / CR-24 (user decision 2026-12-08): a search snippet alone can't make "Supported"
    kept, _ = verify_all([cite("external", "X4", quote=EXT_QUOTE, stance="supports")], ctx)
    assert kept[0].snippet is True
    verdict, note = enforce_verdict("Supported", kept)
    assert verdict == "Partially supported" and "only search snippets" in note
    assert enforce_verdict("Partially supported", kept) == ("Partially supported", "")


def test_page_support_keeps_supported_alongside_snippet(ctx: CitationContext) -> None:
    kept, _ = verify_all(
        [cite("external", "X4", quote=EXT_QUOTE, stance="supports"),
         cite("external", "X1", quote=EXT_QUOTE, stance="supports")],
        ctx,
    )  # fmt: skip
    assert [c.snippet for c in kept] == [True, False]
    assert enforce_verdict("Supported", kept) == ("Supported", "")


def test_local_document_support_is_not_a_snippet(ctx: CitationContext) -> None:
    c = verify(cite("external", "X3", 1, "The score added little in our cohort too", "supports"), ctx)
    assert c is not None and c.snippet is False
    assert enforce_verdict("Supported", [c]) == ("Supported", "")


def test_approximate_check_cannot_support(ctx: CitationContext) -> None:
    # CR-26: agreement only within a loose model-set tolerance is cited as neutral, never support
    kept, _ = verify_all([cite("data_check", "a1", stance="supports")], ctx)
    assert kept[0].stance == "neutral" and "(approximate)" in kept[0].quote


def test_enforce_verdict_note_in_spanish(ctx: CitationContext) -> None:
    # AC-4: the note is Spanish, the verdict stays the English Literal
    kept, _ = verify_all(
        [cite("paper", "paper.pdf", 2, "The C statistic was 0.581 with the score", "supports")], ctx
    )
    verdict, note = enforce_verdict("Supported", kept, "es")
    assert verdict == "Not independently verified"
    assert note == (
        "Veredicto del modelo “Respaldada” cambiado a “No verificada de forma independiente”: "
        "ninguna fuente independiente externa verificada la respalda."
    )
    verdict, note = enforce_verdict("Not supported", [], "es")
    assert verdict == "Cannot be assessed" and "“No evaluable”" in note


def test_enforce_verdict_english_note_unchanged(ctx: CitationContext) -> None:
    # AC-8 / D-9: byte-identical English
    kept, _ = verify_all(
        [cite("paper", "paper.pdf", 2, "The C statistic was 0.581 with the score", "supports")], ctx
    )
    assert enforce_verdict("Supported", kept) == (
        "Not independently verified",
        "Model verdict “Supported” changed to “Not independently verified”: "
        "no verified independent external source supports it.",
    )
    assert enforce_verdict("Not independently verified", []) == (
        "Cannot be assessed",
        "Model verdict “Not independently verified” changed to “Cannot be assessed”: no verified citation.",
    )


def test_snippet_label_suffix_in_spanish(ctx: CitationContext) -> None:
    # VD-2: the code-written "search snippet" suffix follows the dossier language
    ctx.language = "es"
    c = verify(cite("external", "X4", quote=EXT_QUOTE, stance="supports"), ctx)
    assert c is not None and c.label.endswith(" · fragmento de búsqueda")
    assert "search snippet" not in c.label


@pytest.mark.parametrize(
    ("language", "check_word", "sheet_word"), [("en", "check", "sheet"), ("es", "verificación", "hoja")]
)
def test_data_check_labels_follow_language(
    ctx: CitationContext, language: str, check_word: str, sheet_word: str
) -> None:
    # CR-3: the "check" and "sheet" words in data-check citation labels follow the dossier language
    ctx.language = language  # type: ignore[assignment]
    base = ctx.checks["c1"]
    ctx.checks["e1"] = base.model_copy(update={"spec": spec("e1", op="expression", expression="a / b")})
    ctx.checks["s1"] = base.model_copy(update={"spec": spec("s1", op="cell", cell="D2"), "sheet": "Tabla 1"})
    expr = verify(cite("data_check", "e1", stance="supports"), ctx)
    sheet = verify(cite("data_check", "s1", stance="supports"), ctx)
    assert expr is not None and f" · {check_word} e1 = a / b" in expr.label
    assert sheet is not None and f" · {sheet_word} Tabla 1 · D2" in sheet.label
