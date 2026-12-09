from pathlib import Path
from typing import Any

import pandas as pd
import pytest
from review_fixtures import make_paper, spec

from investigator.checks import CheckFilter, CheckInvalid, CheckSpec, execute, safe_eval
from investigator.collection import PaperInput, discover
from investigator.datafiles import PaperData


@pytest.fixture
def paper(tmp_path: Path) -> PaperInput:
    folder = make_paper(tmp_path / "papers")
    with pd.ExcelWriter(folder / "data" / "author.xlsx", engine="openpyxl") as writer:
        pd.DataFrame({"gene": ["TP53", "EGFR", "PTEN"], "mutated": [37, 15, 27]}).to_excel(
            writer, sheet_name="Table S2", index=False
        )
    (folder / "secret.txt").write_text("x", encoding="utf-8")
    return discover(tmp_path / "papers")[0]


def run(paper: PaperInput, *specs: CheckSpec, max_checks: int = 15) -> list[Any]:
    return execute(list(specs), paper, PaperData(paper.folder, 50), max_checks)


def test_cell_value_match(paper: PaperInput) -> None:
    [r] = run(
        paper, spec(op="cell", cell="D2", has_reported_value=True, reported_value=41, reported_text="41")
    )
    assert r.status == "match" and r.computed == 41 and r.range_ref == "D2" and r.data_kind == "extract"


def test_sum_with_filter_and_header_row(paper: PaperInput) -> None:
    s = spec(
        op="sum",
        column="incident_diabetes_cases",
        filters=[CheckFilter(column="genotype_score_min", op=">=", value="16")],
        has_reported_value=True,
        reported_value=214,
        reported_text="214",
    )
    [r] = run(paper, s)
    assert r.status == "match" and r.computed == 214 and r.range_ref == "D2:D4"


def test_sum_by_column_letter_without_header(paper: PaperInput) -> None:
    [r] = run(paper, spec(op="sum", header_row=-1, column="C"))
    assert r.status == "computed" and r.computed == 605 + 1562 + 267
    assert "1 non-numeric cells ignored" in r.reason  # the header text in C1


def test_proportion(paper: PaperInput) -> None:
    s = spec(op="proportion", filters=[CheckFilter(column="incident_diabetes_cases", op=">", value="44")])
    [r] = run(paper, s)
    assert r.computed == pytest.approx(2 / 3)


def test_expression_over_prior_checks(paper: PaperInput) -> None:
    cases = spec("cases", op="cell", cell="D2")
    at_risk = spec("at_risk", op="cell", cell="C2")
    pct = spec(
        "pct",
        op="expression",
        expression="cases / at_risk * 100",
        has_reported_value=True,
        reported_value=6.8,
        reported_text="6.8",
    )
    results = run(paper, cases, at_risk, pct)
    assert results[2].computed == pytest.approx(41 / 605 * 100)
    assert results[2].status == "match"  # 6.777 vs 6.8 within half of 0.1


def test_mismatch_outside_tolerance(paper: PaperInput) -> None:
    [r] = run(
        paper, spec(op="cell", cell="D2", has_reported_value=True, reported_value=45, reported_text="45")
    )
    assert r.status == "mismatch"


def test_relative_tolerance(paper: PaperInput) -> None:
    ok = spec(
        op="cell",
        cell="C3",
        has_reported_value=True,
        reported_value=1600,
        tolerance=0.05,
        relative_tolerance=True,
    )
    bad = spec(
        "C2",
        op="cell",
        cell="C3",
        has_reported_value=True,
        reported_value=1700,
        tolerance=0.05,
        relative_tolerance=True,
    )
    tight = spec(
        "C4",
        op="cell",
        cell="C3",
        has_reported_value=True,
        reported_value=1562.3,
        reported_text="1562.3",  # printed precision ±0.05; ±0.31 is within 10× of it
        tolerance=0.0002,  # relative: ±0.31; computed 1562 is 0.3 away, outside the printed rounding
        relative_tolerance=True,
    )
    # 1562 is within 5 % of 1600 but 38 away from it: plan v5 / CR-26 (user decision 2026-12-08)
    # makes agreement that holds only under a tolerance > 10× the printed precision "approximate"
    assert [r.status for r in run(paper, ok, bad, tight)] == ["approximate", "mismatch", "match"]


def test_xlsx_sheet_and_header(paper: PaperInput) -> None:
    s = spec(file="data/author.xlsx", sheet="Table S2", op="max", column="mutated")
    [r] = run(paper, s)
    assert r.computed == 37 and r.sheet == "Table S2" and r.data_kind == "unknown"


@pytest.mark.parametrize("path", ["../../outside.csv", "../01_Test_Paper/../x.csv", "C:/Windows/win.ini"])
def test_path_traversal_invalid(paper: PaperInput, path: str) -> None:
    [r] = run(paper, spec(file=path, cell="A1"))
    assert r.status == "invalid"


def test_non_data_file_invalid(paper: PaperInput) -> None:
    [r] = run(paper, spec(file="secret.txt", cell="A1"))
    assert r.status == "invalid" and "not one of the paper's data files" in r.reason


@pytest.mark.parametrize(
    "expr", ["__import__('os').system('x')", "cases.real", "cases ** 2", "open('x')", "[1][0]"]
)
def test_expression_rejects_calls_and_attributes(paper: PaperInput, expr: str) -> None:
    results = run(paper, spec("cases", op="cell", cell="D2"), spec("bad", op="expression", expression=expr))
    assert results[1].status == "invalid"


def test_safe_eval_direct() -> None:
    assert safe_eval("-(a + 2) / 4", {"a": 2}) == -1
    with pytest.raises(CheckInvalid):
        safe_eval("b + 1", {})


def test_unknown_sheet_or_column_invalid(paper: PaperInput) -> None:
    results = run(
        paper,
        spec("a", file="data/author.xlsx", sheet="Nope", op="max", column="mutated"),
        spec("b", op="sum", column="no_such_column"),
        spec("c", op="cell", cell="Z99"),
    )
    assert [r.status for r in results] == ["invalid", "invalid", "invalid"]


def test_division_by_zero_error(paper: PaperInput) -> None:
    results = run(
        paper,
        spec("z", op="count_rows", filters=[CheckFilter(column="genotype_score_min", op=">", value="99")]),
        spec("d", op="expression", expression="1 / z"),
    )
    assert results[1].status == "error" and results[1].reason == "division by zero"


def test_max_checks_cap(paper: PaperInput) -> None:
    results = run(paper, *[spec(f"c{i}", cell="D2") for i in range(5)], max_checks=3)
    assert len(results) == 3


def test_duplicate_id_invalid(paper: PaperInput) -> None:
    results = run(paper, spec("x", cell="D2"), spec("x", cell="D3"))
    assert [r.status for r in results] == ["computed", "invalid"]


@pytest.mark.parametrize(
    ("text", "value", "expected"),
    [
        # CR-1: half a unit of the last printed place, whatever the typesetting
        ("0.00", 0, 0.005),  # CR-28: a printed zero keeps its own precision
        ("0", 0, 0.5),
        ("r = 0.0", 0, 0.05),
        ("0%", 0, 0.005),  # CR-37: a printed zero percent, read as a proportion like "35%"
        ("0.0 %", 0, 0.0005),
        ("0% (95% CI -1% to 1%)", 0, 0.005),
        ("4.6×10−5", 4.6e-5, 5e-7),
        ("4.6x10^-5", 4.6e-5, 5e-7),
        ("4.6e-5", 4.6e-5, 5e-7),
        ("4.6×10⁻⁵", 4.6e-5, 5e-7),
        ("45.2 %", 45.2, 0.05),
        ("0.52 mg", 0.52, 0.005),
        ("1,234", 1234, 0.5),
        ("0.52", 0.52, 0.005),
        # no printed text: the reported value's own digits
        ("", 0.52, 0.005),
        ("", 4.6e-5, 5e-7),
        ("", 41.0, 0.5),
        # CR-1 (round 4): a fraction printed as a percent, and texts with other numbers in them
        ("35%", 0.35, 0.005),
        ("35%", 35, 0.5),
        ("45.2 %", 0.452, 0.0005),
        ("Table 2: 0.52", 0.52, 0.005),
        ("Table 0.5: 0.52", 0.52, 0.005),
        ("95% CI 1.2–3.4", 1.2, 0.05),
        ("12 (SD 3.4)", 12, 0.5),
        ("−0.5", -0.5, 0.05),
        ("n/a", 0.35, 0.005),
    ],
)
def test_default_tolerance_from_printed_precision(text: str, value: float, expected: float) -> None:
    from investigator.checks import _tolerance

    got = _tolerance(spec(has_reported_value=True, reported_value=value, reported_text=text))
    assert got == pytest.approx(expected)


def test_exponent_reported_value_mismatch_not_hidden(paper: PaperInput) -> None:
    # CR-1: a p-value printed "4.6×10−5" must not "match" a computed 0.3
    results = run(
        paper,
        spec("a", op="cell", cell="D2"),
        spec("p", op="expression", expression="a / 1000", has_reported_value=True,
             reported_value=4.6e-5, reported_text="4.6×10−5"),
    )  # fmt: skip
    assert results[1].computed == pytest.approx(0.041) and results[1].status == "mismatch"


@pytest.mark.parametrize("expr", ["1+" * 3000 + "1", "-" * 3000 + "1"])
def test_deep_expression_rejected_not_raised(paper: PaperInput, expr: str) -> None:
    # CR-3: never raises out of execute; the paper continues
    [r] = run(paper, spec("deep", op="expression", expression=expr))
    assert r.status == "invalid"


def test_overflowing_constant_is_error_not_raised(paper: PaperInput) -> None:
    [r] = run(paper, spec("big", op="expression", expression="9" * 400))
    assert r.status == "error" and "OverflowError" in r.reason


def test_recursion_within_length_limit_is_contained(paper: PaperInput) -> None:
    # 249 nested unary minus signs fit in 500 chars; whatever Python does, execute must not raise
    [r] = run(paper, spec("neg", op="expression", expression="-" * 249 + "1"))
    assert r.status in {"computed", "invalid", "error"}


def test_percent_printed_proportion_mismatch_not_hidden(paper: PaperInput) -> None:
    # CR-1: the prompt's own example "35%" for a proportion. 1 of 3 genes (0.33) is not 0.35 ± 0.005
    # (the old ±0.5 made it match); 2 of 3 (0.667) is "67%" and still matches.
    results = run(
        paper,
        spec("p", file="data/author.xlsx", sheet="Table S2", op="proportion",
             filters=[CheckFilter(column="mutated", op=">", value="30")],
             has_reported_value=True, reported_value=0.35, reported_text="35%"),
        spec("q", file="data/author.xlsx", sheet="Table S2", op="proportion",
             filters=[CheckFilter(column="mutated", op=">", value="20")],
             has_reported_value=True, reported_value=0.67, reported_text="67%"),
    )  # fmt: skip
    assert results[0].computed == pytest.approx(1 / 3) and results[0].status == "mismatch"
    assert results[1].computed == pytest.approx(2 / 3) and results[1].status == "match"


def test_loose_model_tolerance_is_approximate_not_match(paper: PaperInput) -> None:
    # CR-26: the live case: reported "2.60" (±0.005), model tolerance 0.5, computed 2.4 is 0.2 away
    loose = spec(
        "o",
        op="expression",
        expression="2.4",
        has_reported_value=True,
        reported_value=2.6,
        reported_text="2.60",
        tolerance=0.5,
    )
    within_print = spec(
        "w",
        op="expression",
        expression="2.603",
        has_reported_value=True,
        reported_value=2.6,
        reported_text="2.60",
        tolerance=0.5,
    )
    narrow = spec("n", op="expression", expression="2.62", has_reported_value=True,
                  reported_value=2.6, reported_text="2.60", tolerance=0.03)  # fmt: skip
    results = run(paper, loose, within_print, narrow)
    assert [r.status for r in results] == ["approximate", "match", "match"]
    assert "not within the printed precision" in results[0].reason


def test_approximate_boundary_is_strictly_more_than_ten_times(paper: PaperInput) -> None:
    # CR-32: tolerance exactly 10× the printed precision (±0.005 × 10 = 0.05) still gives "match"
    at = spec(
        "b",
        op="expression",
        expression="2.64",
        has_reported_value=True,
        reported_value=2.6,
        reported_text="2.60",
        tolerance=0.05,
    )
    over = spec("o", op="expression", expression="2.64", has_reported_value=True,
                reported_value=2.6, reported_text="2.60", tolerance=0.051)  # fmt: skip
    assert [r.status for r in run(paper, at, over)] == ["match", "approximate"]
