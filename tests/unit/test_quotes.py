import time

from investigator.quotes import evidence_span, locate, locate_exact, normalize, sentence_bounds, verify

ARTICLE = (
    "Introduction\n\nAspirin has been studied for decades.\n\n"
    "## Results\n\nIn the trial, low-dose aspirin   reduced the  risk of\nmyocardial infarction by 44% "
    "among male physicians. **Bleeding** events were more frequent in the aspirin group.\n"
)


def _norm_slice(text: str, span: tuple[int, int]) -> str:
    return normalize(text[span[0] : span[1]])[0]


def test_exact_match_offsets() -> None:
    quote = "low-dose aspirin reduced the risk of myocardial infarction by 44%"
    span = locate(quote, ARTICLE)
    assert span is not None
    assert _norm_slice(ARTICLE, span) == normalize(quote)[0]
    assert ARTICLE[span[0] : span[0] + 8] == "low-dose"


def test_whitespace_and_markdown_differences_match() -> None:
    quote = "Bleeding events were more frequent in the aspirin group."
    span = locate(quote, ARTICLE)
    assert span is not None
    assert "Bleeding" in ARTICLE[span[0] : span[1]]


def test_curly_quotes_and_dashes_match() -> None:
    text = 'The authors called it "the definitive trial" - a large one.'
    assert verify("“the definitive trial” — a large one", text)


def test_minor_typo_matches_at_90pct() -> None:
    quote = "low-dose aspirin reduced the risk of myocardial infraction by 44% among male physicians"
    assert verify(quote, ARTICLE)


def test_paraphrase_rejected() -> None:
    quote = "aspirin at low doses cut heart attack risk by nearly half in male doctors"
    assert not verify(quote, ARTICLE)


def test_short_quote_requires_exact() -> None:
    assert verify("aspirin group", ARTICLE)
    assert not verify("aspirin grp", ARTICLE)


def test_empty_quote_not_located() -> None:
    assert locate("   ", ARTICLE) is None


def test_markdown_link_text_matches() -> None:
    text = "See [the PMC review](https://pmc.example/x) for details on statin therapy outcomes."
    span = locate("See the PMC review for details on statin therapy", text)
    assert span is not None
    assert text[span[0] : span[1]].startswith("See [the PMC review]")


def test_large_text_is_fast() -> None:
    filler = "This sentence is filler text about cardiovascular outcomes in trials. " * 3000
    text = filler + " The final sentence contains the unique target claim about statins."
    start = time.perf_counter()
    assert verify("the unique target claim about statins", text)
    assert not verify("a completely different claim about vaccines and outcomes in trials", text)
    assert time.perf_counter() - start < 0.5


def test_exact_locate_tolerates_normalisation_differences() -> None:
    span = locate_exact("Bleeding events were MORE frequent in the aspirin group.", ARTICLE)
    assert span is not None
    assert ARTICLE[span[0] : span[1]].startswith("Bleeding")
    assert ARTICLE[span[0] : span[1]].endswith("aspirin group.")


def test_exact_locate_rejects_negated_near_copy() -> None:
    # CR-1: inserting "not" keeps fuzzy similarity above 90 %, so evidence must match exactly.
    negated = "In the trial, low-dose aspirin did not reduce the risk of myocardial infarction by 44%"
    assert locate_exact(negated, ARTICLE) is None


def test_exact_locate_rejects_typo() -> None:
    quote = "low-dose aspirin reduced the risk of myocardial infraction by 44% among male physicians"
    assert locate_exact(quote, ARTICLE) is None


def test_exact_locate_empty_quote() -> None:
    assert locate_exact("  ", ARTICLE) is None


def test_exact_locate_requires_word_boundaries() -> None:
    # CR-18
    assert locate_exact("significant", "The effect was insignificant in adults.") is None
    assert locate_exact("men", "women and children") is None
    assert locate_exact("insignificant", "The effect was insignificant in adults.") is not None


def test_exact_locate_finds_later_whole_word_occurrence() -> None:
    text = "Insignificant at first; later the result was significant overall."
    span = locate_exact("significant", text)
    assert span is not None and text[span[0] : span[1]] == "significant"


def test_evidence_span_shows_the_negated_sentence() -> None:
    src = "The drug was not associated with an increase in mortality. Another sentence."
    span = evidence_span("associated with an increase in", src)
    assert span is not None
    assert src[span[0] : span[1]] == "The drug was not associated with an increase in mortality."


def test_evidence_span_requires_min_words() -> None:
    src = "The drug was not associated with an increase in mortality."
    assert evidence_span("associated with", src) is None
    assert evidence_span("not associated with an", src) is not None


def test_sentence_bounds_ignores_decimal_points_and_caps_context() -> None:
    text = "Rates fell 0.5 points in group A. Next one."
    span = locate_exact("fell 0.5 points", text)
    assert span is not None
    lo, hi = sentence_bounds(text, *span)
    assert text[lo:hi] == "Rates fell 0.5 points in group A."
    long_text = "w " * 500 + "target phrase here now " + "z " * 500
    s = locate_exact("target phrase here now", long_text)
    assert s is not None
    lo, hi = sentence_bounds(long_text, *s)
    assert hi - lo <= 2 * 300 + len("target phrase here now")
    assert "target phrase here now" in long_text[lo:hi]
