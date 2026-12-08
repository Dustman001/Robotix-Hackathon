"""Build small paper collections on disk for the review-pipeline tests."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from pdf_builder import write_pdf

from investigator.checks import CheckSpec

CSV = "data/figure_1b_counts.csv"

PAPER_PAGES = [
    "Genotype Score and Diabetes\nAbstract\nWe followed 2377 participants for 28 years.\n"
    "The genotype score was associated with an increased risk of diabetes in this cohort.",
    "Results\nThe C statistic was 0.581 with the score and 0.534 without it.\n"
    "Figure 1. Incidence of diabetes by genotype score.\nThe incidence rose in the highest score group.",
    "Discussion\nThe score added little to clinical risk factors for prediction.",
]

EXTRACT_CSV = (
    "genotype_score_min,genotype_score_max,participants_at_risk,incident_diabetes_cases\n"
    "7,15,605,41\n16,20,1562,169\n21,27,267,45\n"
)

CORRECTION_TEXT = "Correction\nIn Table 2, the hazard ratio should read 1.12, not 1.21."


def make_paper(
    root: Path,
    paper_id: str = "01_Test_Paper",
    *,
    pages: list[str] | None = None,
    with_pdf: bool = True,
    with_data: bool = True,
    with_code: bool = False,
    with_correction: bool = False,
    readme_links: list[tuple[str, str]] | None = None,
) -> Path:
    folder = root / paper_id
    folder.mkdir(parents=True, exist_ok=True)
    if with_pdf:
        write_pdf(folder / "paper.pdf", pages if pages is not None else PAPER_PAGES)
    links = " · ".join(f"[{t}]({u})" for t, u in (readme_links or []))
    (folder / "README.md").write_text(f"# Genotype Score and Diabetes\n\n{links}\n", encoding="utf-8")
    rows = []
    if with_data:
        (folder / "data").mkdir(exist_ok=True)
        (folder / "data" / "figure_1b_counts.csv").write_text(EXTRACT_CSV, encoding="utf-8")
        rows.append(f"{paper_id}/data/figure_1b_counts.csv,Extract from publication,https://x.org,Counts,abc")
    if with_code:
        (folder / "code").mkdir(exist_ok=True)
        (folder / "code" / "analysis.py").write_text(
            "import os\nos.system('echo executed > executed.txt')\nprint('score')\n", encoding="utf-8"
        )
    if with_correction:
        write_pdf(folder / "supplements" / "correction.pdf", [CORRECTION_TEXT])
        rows.append(f"{paper_id}/supplements/correction.pdf,Correction PDF,https://x.org,Correction,abc")
    sources = root / "sources.csv"
    header = "file,material_type,source_url,description,sha256\n"
    existing = sources.read_text(encoding="utf-8") if sources.exists() else header
    sources.write_text(existing + "".join(r + "\n" for r in rows), encoding="utf-8")
    return folder


def spec(id: str = "C1", **kw: Any) -> CheckSpec:
    base: dict[str, Any] = {
        "id": id,
        "claim_ids": ["C1"],
        "description": "d",
        "file": CSV,
        "sheet": "",
        "header_row": 1,
        "op": "cell",
        "column": "",
        "cell": "",
        "filters": [],
        "expression": "",
        "has_reported_value": False,
        "reported_value": 0.0,
        "reported_text": "",
        "reported_page": -1,
        "tolerance": 0.0,
        "relative_tolerance": False,
    }
    base.update(kw)
    return CheckSpec(**base)
