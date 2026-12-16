from investigator import review_prompts as p
from investigator.pdf_text import paper_text_for_prompt

PROSE_SYSTEMS = [
    p.claims_system(),
    p.FIGURE_SYSTEM,
    p.data_system(15),
    p.CODE_SYSTEM,
    p.ASSESS_SYSTEM,
    p.SYNTH_SYSTEM,
    p.COLLECTION_SYSTEM,
]


def test_system_prompts_short_and_include_data_rule() -> None:
    systems = [
        p.claims_system(),
        p.FIGURE_SYSTEM,
        p.data_system(15),
        p.CODE_SYSTEM,
        p.ASSESS_SYSTEM,
        p.SYNTH_SYSTEM,
        p.COLLECTION_SYSTEM,
        p.external_query_system(2),
    ]
    # EC-6: the Spanish rule still fits the claude CLI argv limit
    systems += [p.for_language(system, language) for system in PROSE_SYSTEMS for language in ("en", "es")]
    for system in systems:
        assert len(system) < 8000
        assert p.DATA_RULE in system
    assert "3 to 7 main claims" in p.claims_system()
    assert "at most 15 checks" in p.data_system(15)


def test_pages_tagged_with_numbers() -> None:
    text, _ = paper_text_for_prompt(["first", "second"], 10_000)
    user = p.claims_user(
        paper_id="01_X",
        title="T",
        readme="",
        corrections=[("supplements/c.pdf", "fix")],
        paper_text=text,
        truncated=False,
    )
    assert '<page n="2">\nsecond\n</page>' in user
    assert user.index("<correction") < user.index("<paper")


def test_code_has_line_numbers() -> None:
    user = p.code_user(claims=[], methods_text="m", code=[("code/a.R", "x <- 1\ny <- 2")])
    assert "    1  x <- 1" in user and "    2  y <- 2" in user


def test_assess_user_includes_only_linked_external_sources() -> None:
    from investigator.review_models import Claim, ExternalSource

    claim = Claim(id="C1", text="t", section="Results", page=1, quote_verified=True, citation=None)
    linked = ExternalSource(
        id="X1",
        origin="web",
        url="https://a.org",
        title="A",
        kind="page",
        status="ok",
        text="alpha",
        claim_ids=["C1"],
    )
    excluded = ExternalSource(
        id="X2",
        origin="web",
        url="https://b.org",
        title="B",
        kind="page",
        status="excluded",
        claim_ids=["C1"],
    )
    user = p.assess_user(
        claim=claim, paper_text="", figures=[], checks=[], code_notes=[], web=[], corrections=[],
        external=[linked, excluded],
    )  # fmt: skip
    assert '<external id="X1"' in user and "alpha" in user and 'id="X2"' not in user
    assert "never evidence" in p.ASSESS_SYSTEM and "Not independently" in p.ASSESS_SYSTEM
    empty = p.assess_user(
        claim=claim, paper_text="", figures=[], checks=[], code_notes=[], web=[], corrections=[]
    )
    assert "no independent external sources were found" in empty


def test_external_query_user_lists_claims_and_mismatches() -> None:
    from review_fixtures import spec

    from investigator.checks import CheckResult
    from investigator.review_models import Claim

    claims = [
        Claim(id="C1", text="Score adds little", section="R", page=2, quote_verified=True, citation=None)
    ]
    mismatch = CheckResult(
        spec=spec("m1", description="cases", has_reported_value=True, reported_value=41, reported_text="41"),
        status="mismatch", computed=40.0, reason="", file_rel="d.csv", sheet="", range_ref="D2",
        data_kind="extract",
    )  # fmt: skip
    user = p.external_query_user(title="T", doi="10.1/x", claims=claims, mismatches=[mismatch], per_claim=2)
    assert "C1: Score adds little" in user and "(DOI 10.1/x)" in user
    assert "m1: cases; the paper reports 41, the data gives 40" in user
    assert "up to 2 queries" in p.external_query_system(2) and p.DATA_RULE in p.external_query_system(2)


def test_spanish_rule_keeps_quotes_and_enums() -> None:
    rule = p.language_rule("es")
    assert "Spanish" in rule and "character-for-character" in rule and "in English" in rule
    assert "'quote'" in rule and "'reported_text'" in rule and "'paper_value'" in rule
    for system in PROSE_SYSTEMS:
        wrapped = p.for_language(system, "es")
        assert wrapped.startswith(system) and wrapped.endswith(rule)


def test_english_rule_is_write_in_english() -> None:
    assert p.language_rule("en") == "Write in English."
    assert all(p.for_language(s, "en").endswith(" Write in English.") for s in PROSE_SYSTEMS)


def test_query_prompt_has_no_language_rule() -> None:
    # AC-5 / D-5: queries stay English
    system = p.external_query_system(2)
    assert "Queries: English" in system and "Spanish" not in system
