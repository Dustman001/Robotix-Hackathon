import time

from investigator.quotes import locate, locate_exact, normalize, verify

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
