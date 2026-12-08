from pathlib import Path

import pytest

from investigator.collection import discover

SOURCES = (
    "file,material_type,source_url,description,sha256\n"
    "01_A/paper.pdf,Article PDF,https://x.org/a.pdf,Paper,abc\n"
    "01_A/supplements/correction.pdf,Correction PDF,https://x.org/c.pdf,Correction,abc\n"
    "01_A/supplements/methods.pdf,Supplement PDF,https://x.org/s.pdf,Methods,abc\n"
    "01_A/data/table_1.csv,Extract from publication,https://x.org,Table 1 extract,abc\n"
    "01_A/data/workbook.xlsx,Author workbook,https://x.org,Author data,abc\n"
    "01_A/data/docs/DESCRIPTION,Data documentation,https://x.org,Docs,abc\n"
)


def _touch(path: Path, text: str = "x") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


@pytest.fixture
def papers(tmp_path: Path) -> Path:
    root = tmp_path / "papers"
    a = root / "01_A"
    _touch(a / "paper.pdf")
    _touch(
        a / "README.md",
        "# Paper A title\n\n[Appendix](https://pmc.example.org/supp.pdf) · [DOI](https://doi.org/10.1/x)\n",
    )
    _touch(a / "supplements" / "correction.pdf")
    _touch(a / "supplements" / "methods.pdf")
    _touch(a / "data" / "table_1.csv", "a,b\n1,2\n")
    _touch(a / "data" / "workbook.xlsx")
    _touch(a / "data" / "docs" / "DESCRIPTION")
    _touch(a / "code" / "analysis.R", "x <- 1\n")
    _touch(root / "02_B" / "README.md", "# B\n")
    _touch(root / "sources.csv", SOURCES)
    return root


def test_discovers_papers_sorted(papers: Path) -> None:
    found = discover(papers)
    assert [p.paper_id for p in found] == ["01_A", "02_B"]


def test_classifies_by_material_type(papers: Path) -> None:
    a = discover(papers)[0]
    roles = {f.rel: (f.role, f.kind) for f in a.files}
    assert roles["paper.pdf"] == ("paper", "unknown")
    assert roles["supplements/correction.pdf"][0] == "correction"
    assert roles["supplements/methods.pdf"][0] == "supplement"
    assert roles["data/table_1.csv"] == ("data", "extract")
    assert roles["data/workbook.xlsx"] == ("data", "author")
    assert roles["data/docs/DESCRIPTION"] == ("documentation", "documentation")
    assert roles["README.md"][0] == "readme"


def test_missing_sources_csv_gives_unknown_kind(papers: Path) -> None:
    (papers / "sources.csv").unlink()
    a = discover(papers)[0]
    assert a.sources_csv_found is False
    assert a.file("data/table_1.csv") is not None
    assert a.file("data/table_1.csv").kind == "unknown"  # type: ignore[union-attr]
    assert a.file("supplements/correction.pdf").role == "correction"  # type: ignore[union-attr]  # by name


def test_folder_without_pdf_is_still_listed(papers: Path) -> None:
    b = discover(papers)[1]
    assert b.paper_id == "02_B" and b.pdf is None


def test_code_files_detected(papers: Path) -> None:
    a = discover(papers)[0]
    assert [f.rel for f in a.by_role("code")] == ["code/analysis.R"]


def test_readme_title_and_links(papers: Path) -> None:
    a = discover(papers)[0]
    assert a.title == "Paper A title"
    assert ("Appendix", "https://pmc.example.org/supp.pdf") in a.links
    assert ("DOI", "https://doi.org/10.1/x") in a.links


def test_only_filter_and_unknown_id_raises(papers: Path) -> None:
    assert [p.paper_id for p in discover(papers, ["02_B"])] == ["02_B"]
    with pytest.raises(ValueError, match="unknown paper id"):
        discover(papers, ["99_Z"])


def test_empty_folder_returns_empty(tmp_path: Path) -> None:
    assert discover(tmp_path) == []


def test_external_folder_files_classified(papers: Path) -> None:
    folder = papers / "01_A"
    _touch(folder / "external" / "replication.pdf")
    _touch(folder / "external" / "notes.md", "# notes")
    _touch(folder / "external" / "script.py", "print(1)")
    paper = discover(papers, ["01_A"])[0]
    assert {f.rel for f in paper.by_role("external")} == {"external/replication.pdf", "external/notes.md"}
    assert paper.file("external/script.py").role == "other"  # never treated as code to read


def test_doi_and_self_refs_from_readme_and_sources(papers: Path) -> None:
    _touch(
        papers / "01_A" / "README.md",
        "# Paper A title\n\nDOI: 10.1056/NEJMoa0804742.\nData: [Synapse](https://doi.org/10.7303/syn18485175)\n",
    )
    paper = discover(papers, ["01_A"])[0]
    assert paper.doi == "10.1056/nejmoa0804742"
    assert "10.7303/syn18485175" in paper.self_refs
    assert "https://doi.org/10.7303/syn18485175" in paper.self_refs
    assert "https://x.org/a.pdf" in paper.self_refs  # sources.csv source_url
    assert discover(papers, ["02_B"])[0].doi == ""
