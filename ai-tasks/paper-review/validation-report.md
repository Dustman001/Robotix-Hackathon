# Validation Report: paper-review

**Generated**: 2026-12-08 10:35 (re-run 4; previous 2026-12-08 01:35)
**Validated against**: `ai-tasks/paper-review/plan.md` (version 4)
**Base**: feature/investigator @ 8830a84 (no `main`/`develop`/`master` ref; `base-ref.sh` exit 2, same base as the previous reports) → HEAD 8830a84 + uncommitted changes
**Baseline**: `baseline.txt` @ 8830a84 — ruff, format, mypy exit 0; pytest 170 passed, 0 failed; no warnings
**Overall Status**: PASS

## Summary

| Category | Pass | Partial / Untested | Fail / Missing | Not run | Total |
|---|---|---|---|---|---|
| Tasks | 28 | 0 | 0 | 0 | 28 |
| Acceptance criteria (24 active; AC-4, AC-14 retired) | 24 | 0 | 0 | 0 | 24 |
| Edge cases | 29 | 0 | 0 | 0 | 29 |
| Validation commands (L1, L2, L3, L4 steps 1–9) | 10 | 0 | 0 | 2 (L4 steps 5, 9 NEEDS HUMAN) | 12 |

Deviations: 0 CRITICAL, 0 MAJOR, 2 MINOR (VD-9, VD-20), 11 JUSTIFIED (VD-4–VD-7, VD-10–VD-16, VD-21 new).

## What changed since the previous validation

- Code: `execution-report.md` "Fix round 3" (code-review findings CR-1–CR-4). The files are `src/investigator/checks.py`, `firecrawl.py`, `pdf_text.py` and `tests/unit/test_checks.py`, `test_firecrawl.py`, `test_pdf_text.py`, `test_review_graph.py`. No other source file changed. The plan is unchanged (v4).

## File reconciliation

| File | Bucket | Plan task | Note |
|---|---|---|---|
| `src/investigator/checks.py`, `tests/unit/test_checks.py` | planned & changed | 8 | CR-1 default tolerance, CR-3 evaluator limits |
| `src/investigator/firecrawl.py`, `tests/unit/test_firecrawl.py` | planned & changed | 9 (`url_allowed` reused for scrape/search) | CR-2 malformed port |
| `src/investigator/pdf_text.py`, `tests/unit/test_pdf_text.py` | planned & changed | 4 | CR-4 render errors → `PdfError` |
| `tests/unit/test_review_graph.py` | planned & changed | 13 | CR-4 graph-level test |
| `review-output-local/`, `review-output-local2/` | changed, not planned | — | still present → VD-20 |
| Claimed, not changed | none | | every file and line cited in "Fix round 3" checked: `checks.py:90,95,99,262,263,266,279,286,352`, `firecrawl.py:52,67`, `pdf_text.py:108,132`, `test_checks.py:182,189,201,207,212`, `test_firecrawl.py:138,160,170`, `test_pdf_text.py:52`, `test_review_graph.py:329` |

## Task compliance

All 28 tasks are **PASS**. Their VALIDATE commands are subsets of the full suite (Level 2: 310 passed). The tasks touched by fix round 3, re-checked:

### Task 8: CREATE `checks.py` (CR-1, CR-3)
- **Status**: PASS
- **Expected**: compare `abs(c − r) <= tol` (relative when asked); the DATA prompt's tolerance guidance is the rounding of the reported value; never raises for a bad spec; division by zero → `error`.
- **Actual**:
  - The default tolerance is half a unit of the last printed place of the reported text, now including exponents, superscripts, Unicode minus and units (`_last_place`, `checks.py:266`; `_tolerance` `:279`). With no number in the text, the value's own digits are used (`:286`). This is the plan's "rounding of the reported value", applied to every typesetting.
  - Explicit and relative tolerances are unchanged.
  - Expressions longer than 500 characters are rejected (`:90`, `:95`) → VD-21. An `ast` recursion error is invalid (`:99`); overflow and recursion during evaluation are `error` (`:352`). `execute` still never raises.
- **Task VALIDATE**: `uv run pytest tests/unit/test_checks.py` → part of the full suite, exit 0. It includes `test_default_tolerance_from_printed_precision` (11 cases), `test_exponent_reported_value_mismatch_not_hidden`, `test_deep_expression_rejected_not_raised`, `test_overflowing_constant_is_error_not_raised` and `test_recursion_within_length_limit_is_contained`. The planned tests (`test_mismatch_outside_tolerance`, `test_relative_tolerance`, …) are unchanged and pass.

### Task 9 (SSRF guard reuse): `firecrawl.url_allowed` (CR-2)
- **Status**: PASS
- **Expected**: (Threat row) outbound URLs from README and search results pass the SSRF guard; a web failure loses only that source.
- **Actual**: the port is parsed inside the `try` (`firecrawl.py:52`), so an invalid port means the URL is not allowed and nothing raises. The parsed port is reused for DNS (`:67`).
- **Task VALIDATE**: full suite, exit 0. It includes `test_url_guard_rejects_private_and_non_http` (2 new cases), `test_result_with_malformed_port_dropped_not_raised` and `test_scrape_malformed_port_returns_none`.

### Task 4 / Task 13: page rendering and figure degradation (CR-4)
- **Status**: PASS
- **Expected**: a figure stage failure degrades that figure, and the paper stays `ok` (EC: stage error degrades).
- **Actual**: `PdfiumError`, `ValueError` and `OSError` from page access and rendering become `PdfError` (`pdf_text.py:132`), and so do PNG encoding errors (`:108`). The graph already degrades on `PdfError` (`review_graph.py:332`).
- **Task VALIDATE**: full suite, exit 0. It includes `test_render_failure_becomes_pdf_error` and `test_unrenderable_figure_page_degrades_not_fails` (paper `ok`, figure error "could not render page 2", verdicts present).

### Design rows

| Row | Implemented at | Status |
|---|---|---|
| Threat: SSRF guard on input-derived URLs | `firecrawl.py:48-75` | OK. A malformed port is now rejected instead of raised (CR-2) |
| Failure: one item's failure degrades the item, not the paper | `checks.py:352`, `pdf_text.py:108,132`, `review_graph.py:332` | OK (CR-3, CR-4) |
| Threat/D-15 copies excluded; Volumes ≤ 30 sources round-robin; `external/` ≤ 20 files | `external_evidence.py` | OK, unchanged. Live: 2 NEJM DOI copies excluded, none among the 24 `ok` sources (listed) |
| All other rows | as in the previous reports | OK, code unchanged; full suite green |

## Pattern compliance

| Area | Status | Findings |
|---|---|---|
| Naming | OK | `_last_place`, `_NUMBER`, `_SUPERSCRIPTS`, `MAX_EXPRESSION_CHARS` follow the module's private-helper and constant style (`checks.py:82` `_BINOPS`); VD-9 unchanged |
| Structure | OK | the fixes stay inside the existing functions; `PdfError` is the module's existing error type (`pdf_text.py:35`); `CheckInvalid` / `_failed` are reused for the new failure modes |
| Example compliance | OK | the new tests follow the existing fixtures (`run`, `spec`, `respx`, `_review`) |

## Acceptance criteria

The trace is unchanged from the 2026-12-08 01:35 report. Criteria touched by fix round 3, re-traced:

| # | Criterion | Implemented at | Proven by | Status |
|---|---|---|---|---|
| AC-1 | a dossier per paper in `Papers/` + linked index | `cli.py`, `review_graph.run_review`, `render.write_index` | Level 4 step 2 exit 0, step 3; Level 3 live test | MET |
| AC-3 | ≤ 150 words, 3–7 claims | `review_graph._claims` | Level 4: 138 words, 7 claims | MET |
| AC-11 | page + normalised quote | `citations._paper` | Level 4 step 4: 18/18 | MET |
| AC-13 | reported vs computed, match/mismatch within tolerance | `checks.py:279,352` | `test_mismatch_outside_tolerance`, `test_relative_tolerance`, `test_default_tolerance_from_printed_precision`, `test_exponent_reported_value_mismatch_not_hidden`; Level 4: 9 match, 6 computed | MET |
| AC-16 | corrections listed | `collection`, `_claims` | Level 4 step 6: 1 correction | MET |
| AC-19 | Supported only with a verified external `supports` citation | `citations.enforce_verdict` | Level 4 step 8: 0 violations | MET |
| AC-20 | paper copies excluded | `external_evidence.same_publication_reason` | unit tests as before; Level 4: 2 copies excluded, none among 24 `ok` | MET |

## Edge cases

The previous mapping holds; every named test exists and passes. Added coverage: EC-7 (unsafe expression) also covers over-long and too-deep expressions (`test_deep_expression_rejected_not_raised`). The stage-error EC also covers unrenderable pages (`test_unrenderable_figure_page_degrades_not_fails`).

## Validation commands

| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 Syntax & style | `uv run ruff check . ; uv run ruff format --check . ; uv run mypy` | 0 / 0 / 0 | PASS | 67 files formatted; 26 source files; no warnings vs baseline |
| 2 Unit tests | `uv run pytest -q` | 0 | 310 / 0 / 0 (5 deselected) | 41 s; `test_large_text_is_fast` passed this time |
| 3 Integration | `uv run pytest -m integration -q -rs` | 0 | PASS — 5 passed, 0 skipped, 195 s | Firecrawl + SearXNG up; real Claude Code (opus); live test on `01_Meigs…` |
| 4 step 1 | services up | — | PASS | containers up |
| 4 step 2 | `uv run investigator review Papers --out review-output` | 0 | PASS | 1 paper ok, `index.html` written |
| 4 step 3 | structure check (paper count from `Papers/`) | 0 | PASS | Meigs ok, 7 claims, 138 words, Minor revision, Medium |
| 4 step 4 | citation re-check (scratchpad `l4check.py`) | 0 | PASS | 18/18 paper citations on their page |
| 4 step 6 | corrections | 0 | PASS | 1 correction (Table 2 footnote) |
| 4 step 7 | no code executed | — | PASS (unit) | `test_code_never_executed` |
| 4 step 8 | external verification | 0 | PASS | 0 violations; 10 queries / 24 ok / 2 excluded; sources per claim 2–6; verdicts 4 Partially supported, 3 Not independently verified |
| 4 steps 5, 9 | browser checks | — | NEEDS HUMAN | see Conclusion |
| 5 Additional | — | — | NOT RUN | none defined |

Pre-existing failures (in the baseline): none.
Environment gaps: none.
Tracked files changed by builds and restored: none.

## Performance tests

Performance tests: none required (plan Load profile: CLI batch tool, no endpoint, handler, SQL or queue).

## Deviations

### VD-21. Expression length cap not in the plan (new)
- **Severity**: JUSTIFIED
- **Planned**: Task 8 `safe_eval` allows a fixed set of `ast` nodes; it gives no length bound.
- **Actual**: expressions longer than `MAX_EXPRESSION_CHARS = 500` are `invalid` (`checks.py:90,95`).
- **Reason**: code-review CR-3. A model-written expression nested thousands deep raised `RecursionError` out of `execute` and failed the paper. Real checks are short (Meigs' longest is `C1 / C2 * 100`).
- **Impact**: none for real checks; bounds the parser's work.
- **Recommendation**: ACCEPTABLE.

### VD-20. Local-model run outputs are untracked and not ignored
- **Severity**: MINOR
- **Planned**: Task 1, `.gitignore` has `review-output/`.
- **Actual**: `review-output-local/` and `review-output-local2/` are still present and untracked; `.gitignore:11` covers only `review-output/`.
- **Impact**: none on behaviour; a `git add .` would commit run output containing the paper's quoted text.
- **Recommendation**: ACCEPTABLE. Before committing, delete both folders or add `review-output*/` to `.gitignore`.

### VD-9 (MINOR), VD-4 – VD-7, VD-10 – VD-16 (JUSTIFIED)
Unchanged since the 2026-12-07 reports: same reasons and recommendations (ACCEPTABLE).

## Changes since previous validation

| Id | Previous deviation | Status | Evidence |
|---|---|---|---|
| VD-20 | Local-model outputs not ignored | STILL OPEN (MINOR) | both folders still present |
| VD-9 | Test name differs | STILL OPEN (MINOR) | unchanged |
| VD-4–VD-7, VD-10–VD-16 | JUSTIFIED items | STILL OPEN (JUSTIFIED) | unchanged |
| VD-1, VD-2, VD-3, VD-8, VD-17, VD-18, VD-19 | — | FIXED (previous runs) | — |

## Conclusion

**Validation Result**: PASS
**Required before /review-code**: none
**Accepted by the user**: none
**Needs human**:
- Level 4 step 5: open `review-output/index.html` → the Meigs dossier. Click a paper citation (the PDF should open at that page) and a data citation. Check the 7 sections and the figure thumbnail.
- Level 4 step 9: open the external citations of the "Partially supported" claims in `review-output/01_Meigs_2008_Type_2_Diabetes/dossier.html`. Confirm the quoted sentence is on the page and the source is not the paper.

Observations for `/review-code` (not plan deviations):
- In this run, 17 of the 24 `ok` external sources are "search snippet only (the page could not be scraped)", mostly `pmc.ncbi.nlm.nih.gov`. I didn't compare this with earlier runs. A snippet can't carry a verified quote, which probably explains why no claim reached "Supported". If it's PMC refusing the scraper, it isn't caused by this change: fix round 3 doesn't touch scraping, and a malformed port is the only new rejection.
- Empty search results aren't counted as failures. In the fix-round-3 run, claims C6 and C7 got 0 sources without a warning while SearXNG's Google engine was rate-limited (execution report, Fix round 3).
- `test_quotes.py::test_large_text_is_fast` asserts wall-clock time (< 0.5 s) and fails under CPU load (pre-existing; CR-20).
