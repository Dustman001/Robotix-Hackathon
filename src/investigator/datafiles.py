"""Load and profile a paper's data files (CSV/TSV, XLSX, XLS, R data).

Every table is held with ``header=None`` semantics so that DataFrame row ``i`` is sheet row
``i + 1`` and column ``j`` is the spreadsheet letter ``col_letter(j)``: citations use A1 references
(``B4:B20``) that a reader can find in the file. For CSV, row ``i`` is line ``i + 1``. R objects
get their column names inserted as row 1 so the same convention holds.

Blocking: call through ``asyncio.to_thread``. ``read_excel`` returns cached cell values; formulas
are never evaluated.
"""

from __future__ import annotations

import logging
import re
from pathlib import Path

import pandas as pd
import pyreadr

logger = logging.getLogger(__name__)

_A1_RE = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d{1,7})$")


class DataFileError(Exception):
    """A data file could not be loaded; ``reason`` is shown in the dossier."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


def col_letter(index: int) -> str:
    """0 → A, 25 → Z, 26 → AA."""
    letters = ""
    n = index + 1
    while n:
        n, rem = divmod(n - 1, 26)
        letters = chr(65 + rem) + letters
    return letters


def col_index(letters: str) -> int:
    n = 0
    for ch in letters.upper():
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def parse_a1(ref: str) -> tuple[int, int]:
    """``"B4"`` → ``(3, 1)`` (0-based row, column)."""
    match = _A1_RE.match(ref.strip())
    if match is None:
        raise ValueError(f"not an A1 cell reference: {ref!r}")
    return int(match.group(2)) - 1, col_index(match.group(1))


def parse_range(ref: str) -> tuple[tuple[int, int], tuple[int, int]]:
    """``"B4:C20"`` → ``((3, 1), (19, 2))``; a single cell is a 1×1 range."""
    parts = ref.split(":")
    if len(parts) == 1:
        cell = parse_a1(parts[0])
        return cell, cell
    if len(parts) != 2:
        raise ValueError(f"not an A1 range: {ref!r}")
    (r1, c1), (r2, c2) = parse_a1(parts[0]), parse_a1(parts[1])
    return (min(r1, r2), min(c1, c2)), (max(r1, r2), max(c1, c2))


def a1(row: int, col: int) -> str:
    return f"{col_letter(col)}{row + 1}"


def _with_header_row(df: pd.DataFrame) -> pd.DataFrame:
    header = pd.DataFrame([list(df.columns)], columns=range(len(df.columns)))
    body = df.copy()
    body.columns = pd.RangeIndex(len(df.columns))
    return pd.concat([header, body], ignore_index=True)


def load_tables(path: Path, max_mb: int) -> dict[str, pd.DataFrame]:
    """Table name → DataFrame (CSV: a single table named ``""``)."""
    try:
        size_mb = path.stat().st_size / (1024 * 1024)
    except OSError as err:
        raise DataFileError("file not found") from err
    if size_mb > max_mb:
        raise DataFileError(f"too large ({size_mb:.0f} MB > {max_mb} MB limit)")
    suffix = path.suffix.lower()
    try:
        if suffix in (".csv", ".tsv"):
            sep = "\t" if suffix == ".tsv" else ","
            df = pd.read_csv(path, header=None, dtype=str, keep_default_na=False, sep=sep)
            return {"": df}
        if suffix == ".xlsx":
            sheets = pd.read_excel(path, sheet_name=None, header=None, engine="openpyxl")
            return {str(k): v for k, v in sheets.items()}
        if suffix == ".xls":
            sheets = pd.read_excel(path, sheet_name=None, header=None, engine="xlrd")
            return {str(k): v for k, v in sheets.items()}
        if suffix in (".rda", ".rdata", ".rds"):
            objects = pyreadr.read_r(str(path))
            return {str(name): _with_header_row(df) for name, df in objects.items()}
    except DataFileError:
        raise
    except Exception as err:  # parser errors differ per library; all mean "unreadable"
        logger.info("data file unreadable file=%s error=%s", path.name, type(err).__name__)
        raise DataFileError(f"could not be read ({type(err).__name__})") from err
    raise DataFileError(f"unsupported format {suffix or '(none)'}")


def _cell_text(value: object, limit: int = 40) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).replace("\n", " ").strip()
    return text if len(text) <= limit else text[: limit - 1] + "…"


def profile_tables(
    tables: dict[str, pd.DataFrame],
    rel: str,
    kind: str,
    *,
    max_rows: int = 8,
    max_cols: int = 30,
    max_sheets: int = 20,
) -> str:
    """A compact text view of each table for the LLM: name, shape and the first rows as A1 cells."""
    is_r = rel.lower().endswith((".rda", ".rdata", ".rds"))
    label = "sheet" if not is_r else "R object"
    lines = [f'<data file="{rel}" kind="{kind}">']
    for i, (name, df) in enumerate(tables.items()):
        if i >= max_sheets:
            lines.append(f"... {len(tables) - max_sheets} more {label}s not shown")
            break
        rows, cols = df.shape
        heading = f"{label} {name!r}: " if name else ""
        lines.append(f"{heading}{rows} rows × {cols} columns (A1 = first row, first column)")
        shown_cols = min(cols, max_cols)
        for r in range(min(rows, max_rows)):
            cells = [f"{a1(r, c)}={_cell_text(df.iat[r, c])}" for c in range(shown_cols)]
            lines.append("  " + " | ".join(cells))
        if cols > max_cols:
            lines.append(f"  ... {cols - max_cols} more columns")
    lines.append("</data>")
    return "\n".join(lines)


class PaperData:
    """Loads each data file of one paper at most once (per-paper cache; released with the paper)."""

    def __init__(self, folder: Path, max_mb: int) -> None:
        self._folder = folder
        self._max_mb = max_mb
        self._cache: dict[str, dict[str, pd.DataFrame] | DataFileError] = {}

    def get(self, rel: str) -> dict[str, pd.DataFrame]:
        cached = self._cache.get(rel)
        if cached is None:
            try:
                cached = load_tables(self._folder / rel, self._max_mb)
            except DataFileError as err:
                cached = err
            self._cache[rel] = cached
        if isinstance(cached, DataFileError):
            raise cached
        return cached
