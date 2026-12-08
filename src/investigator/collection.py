"""Discover the papers in a collection folder and classify each paper's files.

Layout (spec.md → Examples): ``<papers>/sources.csv`` and one sub-folder per paper, whose name is
the paper ID. Inside: ``paper.pdf``, optional ``README.md``, ``data/``, ``supplements/`` and code
files, plus an optional ``external/`` folder of independent documents used to verify claims
(plan v2, Q-17). ``sources.csv``'s ``material_type`` tells author data from extracts of the
publication.
"""

from __future__ import annotations

import csv
import logging
import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Literal

logger = logging.getLogger(__name__)

DataKind = Literal["extract", "author", "documentation", "unknown"]
FileRole = Literal[
    "paper", "supplement", "correction", "data", "documentation", "code", "readme", "external", "other"
]

CODE_EXTENSIONS = frozenset(
    {
        ".py",
        ".r",
        ".m",
        ".ipynb",
        ".sh",
        ".jl",
        ".do",
        ".sas",
        ".sql",
        ".js",
        ".ts",
        ".java",
        ".c",
        ".cpp",
        ".rmd",
    }
)
DATA_EXTENSIONS = frozenset({".csv", ".tsv", ".xlsx", ".xls", ".rda", ".rdata", ".rds"})
EXTERNAL_EXTENSIONS = frozenset({".pdf", ".txt", ".md"})

_EXTRACT_TYPES = frozenset({"extract from publication"})
_AUTHOR_TYPES = frozenset({"author supplementary table", "author workbook", "processed study data"})
_DOC_TYPES = frozenset({"data documentation"})
_CORRECTION_TYPES = frozenset({"correction pdf"})

_LINK_RE = re.compile(r"\[([^\]]+)\]\((https?://[^)\s]+)\)")
_TITLE_RE = re.compile(r"^#\s+(.+?)\s*$", re.MULTILINE)
_DOI_RE = re.compile(r"10\.\d{4,9}/[^\s)\]>\"']+")


@dataclass
class SourceRow:
    material_type: str
    description: str
    source_url: str


@dataclass
class PaperFile:
    path: Path
    rel: str  # relative to the paper folder, with "/" separators
    role: FileRole
    kind: DataKind
    material_type: str
    description: str


@dataclass
class PaperInput:
    paper_id: str
    folder: Path
    pdf: Path | None
    readme: str
    title: str
    links: list[tuple[str, str]] = field(default_factory=list)
    files: list[PaperFile] = field(default_factory=list)
    sources_csv_found: bool = True
    doi: str = ""  # first DOI in the README: the paper's own
    # DOIs and URLs of the paper and of its authors' material (README links, sources.csv rows):
    # a search result matching any of them is not independent evidence (plan D-15).
    self_refs: list[str] = field(default_factory=list)

    def by_role(self, *roles: FileRole) -> list[PaperFile]:
        return [f for f in self.files if f.role in roles]

    def file(self, rel: str) -> PaperFile | None:
        wanted = rel.replace("\\", "/").removeprefix("./")
        return next((f for f in self.files if f.rel == wanted), None)


def read_sources(papers_dir: Path) -> dict[str, SourceRow] | None:
    """``sources.csv`` keyed by its ``file`` column (``<paper_id>/<rel path>``); None if missing."""
    path = papers_dir / "sources.csv"
    if not path.is_file():
        return None
    rows: dict[str, SourceRow] = {}
    with path.open(encoding="utf-8-sig", newline="") as fh:
        for row in csv.DictReader(fh):
            key = str(PurePosixPath((row.get("file") or "").replace("\\", "/")))
            if key and key != ".":
                rows[key] = SourceRow(
                    material_type=(row.get("material_type") or "").strip(),
                    description=(row.get("description") or "").strip(),
                    source_url=(row.get("source_url") or "").strip(),
                )
    return rows


def _data_kind(material_type: str, rel: str) -> DataKind:
    mt = material_type.lower()
    if mt in _EXTRACT_TYPES:
        return "extract"
    if mt in _AUTHOR_TYPES:
        return "author"
    if mt in _DOC_TYPES or "documentation" in rel.lower():
        return "documentation"
    return "unknown"


def _classify(rel: str, material_type: str) -> tuple[FileRole, DataKind]:
    parts = PurePosixPath(rel).parts
    name = parts[-1].lower()
    suffix = PurePosixPath(name).suffix
    mt = material_type.lower()
    if rel == "paper.pdf":
        return "paper", "unknown"
    if name == "readme.md" and len(parts) == 1:
        return "readme", "unknown"
    if parts[0] == "external" and len(parts) > 1:
        return ("external" if suffix in EXTERNAL_EXTENSIONS else "other"), "unknown"
    if parts[0] == "supplements" and suffix == ".pdf":
        if mt in _CORRECTION_TYPES or "correction" in name or "erratum" in name:
            return "correction", "unknown"
        return "supplement", "unknown"
    if suffix in CODE_EXTENSIONS:
        return "code", "unknown"
    if parts[0] == "data":
        kind = _data_kind(material_type, rel)
        if kind == "documentation" or suffix not in DATA_EXTENSIONS:
            return "documentation", "documentation"
        return "data", kind
    if suffix in DATA_EXTENSIONS:
        return "data", _data_kind(material_type, rel)
    return "other", "unknown"


def _readme(folder: Path) -> tuple[str, str, list[tuple[str, str]]]:
    path = folder / "README.md"
    if not path.is_file():
        return "", folder.name, []
    text = path.read_text(encoding="utf-8-sig", errors="replace")
    match = _TITLE_RE.search(text)
    title = match.group(1).strip() if match else folder.name
    links = [(m.group(1).strip(), m.group(2).strip()) for m in _LINK_RE.finditer(text)]
    return text, title, links


def find_dois(text: str) -> list[str]:
    """DOIs in ``text`` in order, lower-cased, trailing punctuation removed, without duplicates."""
    found: list[str] = []
    for match in _DOI_RE.finditer(text):
        doi = match.group(0).rstrip(".,;:").lower()
        if doi not in found:
            found.append(doi)
    return found


def _self_refs(
    folder: Path, readme: str, links: list[tuple[str, str]], sources: dict[str, SourceRow] | None
) -> list[str]:
    refs = find_dois(readme) + [url for _, url in links]
    prefix = f"{folder.name}/"
    refs += [
        row.source_url for key, row in (sources or {}).items() if key.startswith(prefix) and row.source_url
    ]
    out: list[str] = []
    for ref in refs:
        if ref and ref.lower() not in out:
            out.append(ref.lower())
    return out


def _paper(folder: Path, sources: dict[str, SourceRow] | None) -> PaperInput:
    readme, title, links = _readme(folder)
    files: list[PaperFile] = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        rel = path.relative_to(folder).as_posix()
        if any(part.startswith(".") for part in PurePosixPath(rel).parts):
            continue
        row = (sources or {}).get(f"{folder.name}/{rel}")
        material_type = row.material_type if row else ""
        role, kind = _classify(rel, material_type)
        files.append(
            PaperFile(
                path=path,
                rel=rel,
                role=role,
                kind=kind,
                material_type=material_type,
                description=row.description if row else "",
            )
        )
    pdf = folder / "paper.pdf"
    return PaperInput(
        paper_id=folder.name,
        folder=folder,
        pdf=pdf if pdf.is_file() else None,
        readme=readme,
        title=title,
        links=links,
        files=files,
        sources_csv_found=sources is not None,
        doi=next(iter(find_dois(readme)), ""),
        self_refs=_self_refs(folder, readme, links, sources),
    )


def discover(papers_dir: Path, only: Sequence[str] = ()) -> list[PaperInput]:
    """One ``PaperInput`` per sub-folder, sorted by name. ``only`` restricts to those paper IDs."""
    sources = read_sources(papers_dir)
    if sources is None:
        logger.warning("sources.csv not found in %s; data files will be of unknown kind", papers_dir)
    folders = sorted(p for p in papers_dir.iterdir() if p.is_dir() and not p.name.startswith((".", "_")))
    if only:
        names = {p.name for p in folders}
        unknown = [o for o in only if o not in names]
        if unknown:
            raise ValueError(
                f"unknown paper id(s): {', '.join(unknown)}; available: {', '.join(sorted(names)) or 'none'}"
            )
        folders = [p for p in folders if p.name in set(only)]
    return [_paper(folder, sources) for folder in folders]
