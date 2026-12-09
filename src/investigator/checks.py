"""Data checks: the LLM proposes them as a declarative DSL; this module executes them.

The model never writes code. A ``CheckSpec`` names a data file of the paper, a sheet (or R
object), a cell or a column with optional row filters, and an operation; ``expression`` checks
combine earlier results with ``+ - * /`` only. Every reference is validated before anything is
read; a spec that fails validation becomes an ``invalid`` result with the reason (plan: Threat
considerations, "LLM-proposed CheckSpecs").

Blocking (pandas): call ``execute`` through ``asyncio.to_thread``.
"""

from __future__ import annotations

import ast
import logging
import math
import operator
import re
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal

import pandas as pd
from pydantic import BaseModel

from investigator.collection import DataKind, PaperInput
from investigator.datafiles import DataFileError, PaperData, a1, col_index, parse_a1, parse_range
from investigator.domain import LLMOutput

logger = logging.getLogger(__name__)

CheckOp = Literal[
    "cell", "count_rows", "count", "sum", "mean", "median", "min", "max", "proportion", "expression"
]
CheckStatus = Literal["match", "approximate", "mismatch", "computed", "invalid", "error"]
EXECUTED: frozenset[str] = frozenset({"match", "approximate", "mismatch", "computed"})
# A model-set tolerance this many times wider than the printed precision only shows approximate
# agreement (CR-26): such a result is "approximate", never "match".
APPROXIMATE_FACTOR = 10.0


class CheckFilter(LLMOutput):
    column: str
    op: Literal["==", "!=", "<", "<=", ">", ">=", "contains"]
    value: str


class CheckSpec(LLMOutput):
    id: str
    claim_ids: list[str]
    description: str
    file: str
    sheet: str
    header_row: int
    op: CheckOp
    column: str
    cell: str
    filters: list[CheckFilter]
    expression: str
    has_reported_value: bool
    reported_value: float
    reported_text: str
    reported_page: int
    tolerance: float
    relative_tolerance: bool


class CheckResult(BaseModel):
    spec: CheckSpec
    status: CheckStatus
    computed: float | None
    reason: str
    file_rel: str
    sheet: str
    range_ref: str
    data_kind: DataKind


class CheckInvalid(Exception):
    """The spec references something that doesn't exist or isn't allowed."""


# --- safe arithmetic -------------------------------------------------------------------------

_BINOPS: dict[type[ast.operator], Callable[[float, float], float]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
}


MAX_EXPRESSION_CHARS = 500  # CR-3: bounds parse/recursion depth of model-written expressions


def safe_eval(expression: str, values: dict[str, float]) -> float:
    """Evaluate ``+ - * /`` over numbers and names of earlier checks; anything else is rejected."""
    if len(expression) > MAX_EXPRESSION_CHARS:
        raise CheckInvalid(f"expression is longer than {MAX_EXPRESSION_CHARS} characters")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except (SyntaxError, RecursionError) as err:
        raise CheckInvalid(f"expression is not valid arithmetic: {expression[:80]!r}") from err

    def walk(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if (
            isinstance(node, ast.Constant)
            and isinstance(node.value, int | float)
            and not isinstance(node.value, bool)
        ):
            return float(node.value)
        if isinstance(node, ast.Name):
            if node.id not in values:
                raise CheckInvalid(f"expression refers to unknown or failed check {node.id!r}")
            return values[node.id]
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            return _BINOPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub | ast.UAdd):
            value = walk(node.operand)
            return -value if isinstance(node.op, ast.USub) else value
        raise CheckInvalid(f"expression uses a disallowed construct: {type(node).__name__}")

    return walk(tree)


# --- table access ----------------------------------------------------------------------------


@dataclass
class _Target:
    rel: str
    kind: DataKind
    sheet: str
    df: pd.DataFrame


def _resolve_target(spec: CheckSpec, paper: PaperInput, data: PaperData) -> _Target:
    rel = spec.file.replace("\\", "/").strip()
    candidate = (paper.folder / rel).resolve()
    if not candidate.is_relative_to(paper.folder.resolve()):
        raise CheckInvalid(f"file {spec.file!r} is outside the paper folder")
    paper_file = next((f for f in paper.by_role("data") if f.path.resolve() == candidate), None)
    if paper_file is None:
        raise CheckInvalid(f"file {spec.file!r} is not one of the paper's data files")
    try:
        tables = data.get(paper_file.rel)
    except DataFileError as err:
        raise CheckInvalid(f"{paper_file.rel} {err.reason}") from err
    if "" in tables and len(tables) == 1:
        sheet = ""
    elif spec.sheet in tables:
        sheet = spec.sheet
    else:
        raise CheckInvalid(f"sheet/object {spec.sheet!r} not in {paper_file.rel} (has: {', '.join(tables)})")
    return _Target(rel=paper_file.rel, kind=paper_file.kind, sheet=sheet, df=tables[sheet])


def _column(target: _Target, spec: CheckSpec, name: str) -> int:
    df = target.df
    if spec.header_row > 0:
        if spec.header_row > len(df):
            raise CheckInvalid(f"header_row {spec.header_row} is beyond the last row ({len(df)})")
        header = [str(v).strip() for v in df.iloc[spec.header_row - 1]]
        if name.strip() in header:
            return header.index(name.strip())
    if name.strip().isalpha() and len(name.strip()) <= 3:
        idx = col_index(name.strip())
        if idx < df.shape[1]:
            return idx
    raise CheckInvalid(f"column {name!r} not found")


def _numeric(series: pd.Series) -> pd.Series:
    return pd.to_numeric(series, errors="coerce")


def _filter_mask(target: _Target, spec: CheckSpec, body: pd.DataFrame) -> pd.Series:
    mask = pd.Series(True, index=body.index)
    for f in spec.filters:
        col = body.iloc[:, _column(target, spec, f.column)]
        if f.op == "contains":
            mask &= col.astype(str).str.contains(f.value, case=False, regex=False)
            continue
        number = pd.to_numeric(pd.Series([f.value]), errors="coerce").iloc[0]
        lhs: pd.Series = _numeric(col) if not pd.isna(number) else col.astype(str).str.strip()
        rhs: float | str = float(number) if not pd.isna(number) else f.value.strip()
        ops: dict[str, Callable[[pd.Series, float | str], pd.Series]] = {
            "==": operator.eq,
            "!=": operator.ne,
            "<": operator.lt,
            "<=": operator.le,
            ">": operator.gt,
            ">=": operator.ge,
        }
        if isinstance(rhs, str) and f.op not in ("==", "!="):
            raise CheckInvalid(f"filter {f.column} {f.op} needs a number, got {f.value!r}")
        mask &= ops[f.op](lhs, rhs).fillna(False).astype(bool)
    return mask


def _compute(spec: CheckSpec, paper: PaperInput, data: PaperData, values: dict[str, float]) -> CheckResult:
    if spec.op == "expression":
        computed = safe_eval(spec.expression, values)
        return _result(spec, computed, "", "", "", "unknown", "expression over " + spec.expression)

    target = _resolve_target(spec, paper, data)
    df = target.df
    if spec.op == "cell":
        try:
            (r1, c1), (r2, c2) = parse_range(spec.cell)
        except ValueError as err:
            raise CheckInvalid(str(err)) from err
        if (r1, c1) != (r2, c2):
            raise CheckInvalid("op 'cell' needs a single cell")
        if r1 >= df.shape[0] or c1 >= df.shape[1]:
            raise CheckInvalid(
                f"cell {spec.cell} is outside the table ({df.shape[0]} rows × {df.shape[1]} cols)"
            )
        value = pd.to_numeric(pd.Series([df.iat[r1, c1]]), errors="coerce").iloc[0]
        if pd.isna(value):
            raise CheckInvalid(f"cell {spec.cell} is not numeric ({df.iat[r1, c1]!r})")
        return _result(spec, float(value), target.rel, target.sheet, a1(r1, c1), target.kind, "")

    first = spec.header_row if spec.header_row > 0 else 0
    body = df.iloc[first:]
    mask = _filter_mask(target, spec, body)
    selected = body[mask]
    if spec.op in ("count_rows", "proportion"):
        rows = int(mask.sum())
        computed = float(rows) if spec.op == "count_rows" else (rows / len(body) if len(body) else math.nan)
        if math.isnan(computed):
            raise CheckInvalid("no data rows")
        col_span = f"A{first + 1}:{a1(len(df) - 1, df.shape[1] - 1)}" if len(df) else ""
        return _result(
            spec, computed, target.rel, target.sheet, col_span, target.kind, f"{rows} of {len(body)} rows"
        )

    col = _column(target, spec, spec.column)
    raw = selected.iloc[:, col]
    numbers = _numeric(raw)
    ignored = int(numbers.isna().sum() - raw.isna().sum())
    numbers = numbers.dropna()
    range_ref = f"{a1(first, col)}:{a1(len(df) - 1, col)}" if len(df) > first else ""
    if spec.op == "count":
        computed = float(len(numbers))
    elif numbers.empty:
        raise CheckInvalid(f"column {spec.column!r} has no numeric values in the selected rows")
    else:
        agg: dict[str, Callable[[pd.Series], float]] = {
            "sum": lambda s: float(s.sum()),
            "mean": lambda s: float(s.mean()),
            "median": lambda s: float(s.median()),
            "min": lambda s: float(s.min()),
            "max": lambda s: float(s.max()),
        }
        computed = agg[spec.op](numbers)
    note = f"{len(numbers)} numeric cells" + (f"; {ignored} non-numeric cells ignored" if ignored else "")
    return _result(spec, computed, target.rel, target.sheet, range_ref, target.kind, note)


# A printed number: mantissa, then an optional exponent as e-notation or "×10^-5" / "x10−5" / "·10⁻⁵"
# (minus signs and superscripts are normalised first).
_NUMBER = re.compile(r"(\d*\.?\d+)(?:\s*(?:[eE]|[x×·*]\s*10\s*\^?)\s*([+-]?\d+))?")
_SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")


def _printed_numbers(text: str) -> list[tuple[float, float, bool]]:
    """Every number printed in ``text`` as (value, one unit in its last printed place, followed by
    "%"): "0.52" → (0.52, 0.01, False), "4.6×10−5" → (4.6e-5, 1e-6, False), "5%" → (5, 1, True)."""
    text = text.translate(_SUPERSCRIPTS).replace("−", "-").replace("–", "-")
    text = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", text)  # thousands separators
    found = []
    for match in _NUMBER.finditer(text):
        mantissa, exponent = match.group(1), int(match.group(2) or 0)
        decimals = len(mantissa.split(".")[1]) if "." in mantissa else 0
        percent = text[match.end() :].lstrip().startswith("%")
        found.append((float(mantissa) * 10.0**exponent, 10.0 ** (exponent - decimals), percent))
    return found


def _last_place(spec: CheckSpec) -> float:
    """One unit in the last printed place of the reported number (CR-1).

    The printed number is the one in ``reported_text`` that equals ``reported_value`` within its own
    rounding, as printed or as a percentage of it ("35%" for 0.35: unit 1 × 0.01 = 0.01), so
    labels and other numbers in the text ("Table 2: 0.52", "95% CI 1.2–3.4") are not taken for it.
    With no such number, the value's own shortest representation is used (0.35 → 0.01, 41.0 → 1).
    """
    value = abs(spec.reported_value)
    units = [
        unit * scale
        for number, unit, _ in _printed_numbers(spec.reported_text)
        for scale in (1.0, 0.01, 100.0)
        if abs(number * scale - value) <= 0.5 * unit * scale * (1 + 1e-9)
    ]
    if value == 0:
        # CR-28: every scale "matches" 0, so take the printed one: "0.00" means ±0.005, not ±0.00005.
        # CR-37: a printed "0%" can't tell percent from proportion data; take the proportion
        # reading (±0.005), as "35%" for 0.35 does, rather than ±0.5, which would let 30 % match.
        units = [
            unit * (0.01 if percent else 1.0)
            for number, unit, percent in _printed_numbers(spec.reported_text)
            if abs(number) <= 0.5 * unit * (1 + 1e-9)
        ]
    if units:
        return min(units)  # the most precise printed match ("Table 0.5: 0.52" → 0.52, not 0.5)
    own = _printed_numbers(repr(value).removesuffix(".0"))
    return own[0][1] if own else 1.0


def _tolerance(spec: CheckSpec) -> float:
    if spec.tolerance > 0:
        return spec.tolerance * abs(spec.reported_value) if spec.relative_tolerance else spec.tolerance
    # Default: half a unit of the last printed place ("0.52" → 0.005, "4.6×10−5" → 5e-7, "35%"
    # printed for a proportion of 0.35 → 0.005).
    return 0.5 * _last_place(spec)


def _result(
    spec: CheckSpec, computed: float, rel: str, sheet: str, range_ref: str, kind: DataKind, note: str
) -> CheckResult:
    if not math.isfinite(computed):
        return CheckResult(
            spec=spec,
            status="error",
            computed=None,
            reason="result is not a finite number",
            file_rel=rel,
            sheet=sheet,
            range_ref=range_ref,
            data_kind=kind,
        )
    status: CheckStatus = "computed"
    reason = note
    if spec.has_reported_value:
        tol = _tolerance(spec)
        printed = 0.5 * _last_place(spec)
        diff = abs(computed - spec.reported_value)
        status = "match" if diff <= tol + 1e-12 else "mismatch"
        reason = f"{note}; |computed − reported| = {diff:.6g} (tolerance {tol:.6g})".lstrip("; ")
        if status == "match" and tol > APPROXIMATE_FACTOR * printed and diff > printed + 1e-12:
            status = "approximate"
            reason += (
                f"; agrees only within the model-set tolerance, not within the printed precision "
                f"(±{printed:.6g})"
            )
    return CheckResult(
        spec=spec,
        status=status,
        computed=computed,
        reason=reason,
        file_rel=rel,
        sheet=sheet,
        range_ref=range_ref,
        data_kind=kind,
    )


def _failed(spec: CheckSpec, status: CheckStatus, reason: str) -> CheckResult:
    return CheckResult(
        spec=spec,
        status=status,
        computed=None,
        reason=reason,
        file_rel=spec.file,
        sheet=spec.sheet,
        range_ref="",
        data_kind="unknown",
    )


def execute(specs: list[CheckSpec], paper: PaperInput, data: PaperData, max_checks: int) -> list[CheckResult]:
    """Run specs in order (expressions may use earlier ids). Never raises for a bad spec."""
    results: list[CheckResult] = []
    values: dict[str, float] = {}
    seen: set[str] = set()
    for spec in specs[:max_checks]:
        if not spec.id.isidentifier() or spec.id in seen:
            results.append(_failed(spec, "invalid", f"check id {spec.id!r} is not a unique identifier"))
            continue
        seen.add(spec.id)
        try:
            result = _compute(spec, paper, data, values)
        except CheckInvalid as err:
            result = _failed(spec, "invalid", str(err))
        except ZeroDivisionError:
            result = _failed(spec, "error", "division by zero")
        except (ArithmeticError, RecursionError) as err:  # CR-3: overflow, too-deep expression
            result = _failed(spec, "error", f"could not compute ({type(err).__name__})")
        except (ValueError, TypeError, KeyError, IndexError) as err:
            logger.info(
                "check failed paper_id=%s check=%s error=%s", paper.paper_id, spec.id, type(err).__name__
            )
            result = _failed(spec, "error", f"could not compute ({type(err).__name__})")
        if result.status in EXECUTED and result.computed is not None:
            values[spec.id] = result.computed
        results.append(result)
    if len(specs) > max_checks:
        logger.info("checks capped paper_id=%s proposed=%d kept=%d", paper.paper_id, len(specs), max_checks)
    return results


def checks_dropped(specs: list[CheckSpec], max_checks: int) -> int:
    return max(0, len(specs) - max_checks)


__all__ = [
    "EXECUTED",
    "CheckFilter",
    "CheckResult",
    "CheckSpec",
    "checks_dropped",
    "execute",
    "parse_a1",
    "safe_eval",
]
