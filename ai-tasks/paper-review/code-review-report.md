# Code Review Report: paper-review

**Generated**: 2026-12-08 11:05
**Reviewer**: AI Code Review (two independent subagents: A on Phases 4–6, B on Phases 7–8; findings verified in the main session)
**Mode**: Full. The previous review (02:10) covered uncommitted changes, so it has no reviewed sha to diff from. The reviewers were given CR-1–CR-22 to re-check.
**Base**: no `main`/`develop`/`master` ref (`base-ref.sh` exit 2); base = commit 8830a84 (HEAD), as in the previous reports. The uncommitted, already-APPROVED `investigator` fix round 5 files are outside the scope, as before.
**Reviewed**: HEAD 8830a84 + uncommitted changes (Fix round 3; same tree as `validation-report.md` of 2026-12-08 10:35)
**Overall Status**: CHANGES REQUESTED

## Gates

| Gate | Command | Exit | Result (vs base) |
|---|---|---|---|
| Build | `uv run python -m compileall -q src/investigator` | 0 | PASS — 0 new warnings |
| Tests | `uv run pytest -v` | 0 | 310 / 0 / 0 (5 integration deselected); 0 new failures (baseline 170 passed) |
| Integration | from `/validate` 10:35, same tree: `uv run pytest -m integration -q -rs` | 0 | 5 passed, 0 skipped (real Claude Code, Firecrawl + SearXNG) |
| Changed-line coverage | — | — | not measured (no pytest-cov / diff-cover in the project) |
| Lint / format | `uv run ruff check <45 changed .py>`; `uv run ruff format --check <same>` | 0 / 0 | 0 new errors; 45 files formatted |
| Type check | `uv run mypy` (strict) | 0 | 0 errors, 26 source files |
| Vulnerable packages | `uvx pip-audit -r <uv export --frozen --no-dev, editable line removed> --disable-pip --no-deps` | 0 | No known vulnerabilities found. `uv run pip-audit` isn't installed in the venv, and a first `uvx` run without `--disable-pip` failed to resolve the editable project |
| Performance tests (from /validate) | validation report | — | NOT REQUIRED (Load profile: CLI batch tool) |

Baseline: reused from `baseline.txt` @ 8830a84 (ruff/format/mypy exit 0; 170 passed; no warnings).
Pre-existing (not introduced by this change): `test_quotes.py::test_large_text_is_fast` wall-clock flakiness (CR-20); passed in this run.
Not executed: none.
Environment gaps: none.
Tracked files changed by gates and restored: none (`tree-guard.sh snapshot` / `restore`).

## Acceptance criteria trace

Reused from `validation-report.md` (2026-12-08 10:35, same tree): 24/24 active ACs MET, 29/29 ECs covered. The AC-13 entry (reported vs computed within tolerance) is MET only for the formats tested; CR-1 shows two formats where the default tolerance is still too loose. Reviewer A spot-checked the trace and found no other gap.

| # | Criterion | Implemented at | Proven by test | Status |
|---|---|---|---|---|
| AC-13 | check result: reported vs computed, match/mismatch within tolerance | `checks.py:279` | `test_default_tolerance_from_printed_precision` (no percent case, no extra-number case) | PARTIAL — see CR-1 |
| others (23 active) | see validation report | see validation report | see validation report | MET (carried over; spot-checked) |

## Findings

### CR-1. [HIGH] Default tolerance still ±0.5 when the printed text is a percent of a fraction, or starts with another number — CONFIRMED (STILL OPEN, partly fixed)
- **File**: `src/investigator/checks.py:262-287` (`_NUMBER`, `_last_place`, `_tolerance`); prompt `review_prompts.py:59`
- **Category**: correctness
- **Failure scenario**:
  - The data prompt's own example for `reported_text` is `'35%'`, and a `proportion` check computes a fraction (`checks.py:227`). The model sets `reported_value=0.35` and `reported_text="35%"`.
  - The tolerance becomes 0.5, so any computed proportion from about -0.15 to 0.85 is a **match** and can be cited as support.
  - The same thing happens when the text's first number isn't the reported value, e.g. `"Table 2: 0.52"`, `"95% CI 1.2–3.4"` or `"12 (SD 3.4)"`.
- **Evidence**: `_tolerance(spec(has_reported_value=True, …))` (run in this session):

  | `reported_text` | value | tolerance |
  |---|---|---|
  | `'35%'` | 0.35 | 0.5 |
  | `'45.2 %'` | 0.452 | 0.05 |
  | `'Table 2: 0.52'` | 0.52 | 0.5 |
  | `'95% CI 1.2–3.4'` | 1.2 | 0.5 |
  | `'12 (SD 3.4)'` | 12 | 0.5 |

  Fixed since the last review: exponents (`4.6×10−5` → 5e-7), units (`0.52 mg` → 0.005) and empty text.
- **Fix**:
  - Take the precision from the number in the text that equals `reported_value`, its ×100 or its /100 (within its own rounding).
  - When the text number is the value ×100 (percent of a fraction), scale the unit by 0.01.
  - If no number in the text matches, use `reported_value`'s own digits.
  - Add tests for `'35%'`/0.35 and `'Table 2: 0.52'`/0.52, plus an `execute` test where a proportion of 0.25 against "35%" is a mismatch.

### CR-2. [HIGH] A URL with an unclosed `[` still fails the whole paper (the log call after the guard raises) — CONFIRMED (STILL OPEN, partly fixed)
- **File**: `src/investigator/firecrawl.py` `scrape` (`logger.info("scrape skipped: disallowed url host=%s", urlsplit(url).hostname)`) and `_to_source` (`logger.info("dropping disallowed evidence url host=%s", urlsplit(url).hostname)`)
- **Category**: correctness / failure handling
- **Failure scenario**:
  - The README has `[Supplementary data](http://[::1/x)`. `_LINK_RE` (`collection.py:54`) captures `http://[::1/x`, and the link text matches `_SUPPLEMENT_RE`.
  - `url_allowed` returns False (fixed). The log line then calls `urlsplit(url).hostname`, which raises `ValueError: Invalid IPv6 URL`.
  - `gather_paper` catches only `SearchError` (`web_context.py:60,125`), so the paper fails at evidence gathering.
  - A search result with such a URL does the same through `_to_source` → `search_all`.
- **Evidence** (run in this session):
  - `_LINK_RE.findall('[Supplementary data](http://[::1/x)')` → `[('Supplementary data', 'http://[::1/x')]`, and `_SUPPLEMENT_RE` matches.
  - `url_allowed('http://[::1/x')` → False.
  - `FirecrawlClient.scrape('http://[::1/x')` → raised `ValueError Invalid IPv6 URL`.
  - Reviewer B reproduced the same with `_to_source({"url": "http://[abc/", …})`.
- **Fix**: log the host through a helper that catches `ValueError` (`web_context._host` already does), or log without the host. Add tests with `http://[::1/x` through `scrape`, `search` and `gather_paper`.

### CR-5. [MEDIUM] No pixel cap on PDF page renders — CONFIRMED (measured by reviewer B)
- **File**: `src/investigator/pdf_text.py:120`
- **Category**: resources
- **Failure scenario**: a page with a 14400 pt MediaBox and a "Figure 1" caption renders at 150 dpi to 30000×30000 px (~2.7 GB RGB, plus PIL and PNG copies) while holding the process-wide PDFium lock. The result is `MemoryError` or a native crash, which kills the whole run.
- **Fix**: clamp the scale so `w×h ≤ ~25 MP` (longest side ≤ ~8000 px); raise `PdfError` beyond that.

### CR-6. [MEDIUM] CSV row numbers in citations shift after blank lines — CONFIRMED
- **File**: `src/investigator/datafiles.py:94` (`pd.read_csv(..., header=None, dtype=str, keep_default_na=False)`; `skip_blank_lines` defaults to True)
- **Category**: correctness (citation location)
- **Failure scenario**: an author CSV with a blank line before the data. Every cell reference and range below it points one row too high in the cited file. The docstring promises "row i is line i+1".
- **Evidence**: reviewer A's script and this session (`read_csv` drops the blank line).
- **Fix**: `skip_blank_lines=False`; add a test with a blank line.

### CR-7. [MEDIUM] Numeric `!=` filters count blank / NA cells — CONFIRMED
- **File**: `src/investigator/checks.py:177-190` (`_filter_mask`)
- **Category**: correctness
- **Failure scenario**: filter `score != 0` on a column with blank or "NA" cells. `_numeric` gives NaN, and `NaN != 0` is True, so they are counted. The example (0, "", 5, "NA", 0) gives a count of 3 instead of 1, which can produce a false match or mismatch.
- **Fix**: for numeric comparisons, AND with `lhs.notna()`; add a test.

### CR-8. [MEDIUM] Duplicate check id: the `invalid` duplicate replaces the executed check in the citation context — CONFIRMED (by code)
- **File**: `src/investigator/review_graph.py:588` (`ctx.checks = {r.spec.id: r for r in checks}`), with `checks.execute:316`
- **Category**: correctness
- **Failure scenario**: the model reuses id `c1`. The second spec becomes `invalid` with the same id and overwrites the computed result, so a verdict citing `data_check c1` is dropped and the verdict silently downgraded.
- **Fix**: keep the first entry (`setdefault`) or give the duplicate a distinct id; add a citation-level test.

### CR-9. [MEDIUM] A paper whose every claim assessment failed is reported "ok" with no warning — CONFIRMED (by code)
- **File**: `src/investigator/review_graph.py:609-621`
- **Category**: operability
- **Failure scenario**: the provider rate-limits or returns schema-invalid output for all 7 assessments. Every verdict is "Cannot be assessed" with an error, but the paper shows `status=ok`, exit 0 and a green index. The degradation itself is planned (per-claim, plan v2 change log); its visibility is not.
- **Fix**: add a dossier and index warning when ≥ half of the verdicts carry an error (and likewise when every figure failed).

### CR-10. [MEDIUM] Paper copies aren't recognised when the README gives no title/DOI — PLAUSIBLE
- **File**: `src/investigator/collection.py:176-190`; `external_evidence.same_publication_reason`
- **Category**: correctness (independence guard)
- **Failure scenario**: a paper folder without a README title heading or DOI. Then `paper.title` is the folder name and `doi` is empty, so a mirror of the paper (ResearchGate, Semantic Scholar) passes as independent and can back "Supported". Today's corpus has both, so this is not reachable with the current data.
- **Fix**: also take the DOI and title from `paper.pdf` page 1; warn in the dossier when neither is known.

### CR-11. [MEDIUM] Symlinked files inside a paper folder are read and sent to the LLM — PLAUSIBLE
- **File**: `src/investigator/collection.py:194` (`rglob` + `is_file()` follow links)
- **Category**: security
- **Failure scenario**: an untrusted paper bundle with `data/a.csv` or `external/n.txt` symlinked to a file outside the folder. Its contents go into prompts and `dossier.json`. Not built on Windows; traced from the code.
- **Fix**: skip files whose `resolve()` is not inside the paper folder; list them "not read".

### CR-12. [MEDIUM] Code and `external/` text files are read whole before the character budget applies — CONFIRMED (by code)
- **File**: `src/investigator/review_graph.py:213`; `src/investigator/external_evidence.py:163`
- **Category**: resources
- **Failure scenario**: a 500 MB `.ipynb` or `external/x.txt` is read and decoded fully (× `paper_concurrency`) to keep ≤ 200k chars.
- **Fix**: check the budget first; `open(...).read(budget)`; skip files above a byte cap.


### CR-23. [MEDIUM] Empty search results are silent; the only warning says "failed" — CONFIRMED (by code and the live run) — new
- **File**: `src/investigator/external_evidence.py` `search_all` (results counted only as ok or `SearchError`) and `gather_external` (the `queries and not any(...)` warning); `review_graph.py:747` (`_external_all_failed`)
- **Category**: operability
- **Failure scenario**:
  - SearXNG's Google engine is rate-limited and Firecrawl returns `success` with no data. The empty result isn't a `SearchError`, so nothing records it.
  - A claim whose queries all came back empty gets 0 sources and "Not independently verified", with no warning, as soon as any other claim got a source.
  - This happened in the Fix round 3 Level 4 run: C6 and C7 got 0 sources, and SearXNG logged "unusual traffic … suspended_time=180".
  - If every query is empty, the dossier says "Every external search failed", and the index shows no banner (`_external_all_failed` needs an `unavailable` source).
- **Fix**: count queries that returned nothing. Warn in the dossier with "N of M searches returned nothing" and name each claim left with no independent source. Treat all-empty like all-failed for the index. Add a test with a fake search that returns `[]`.

### CR-24. [MEDIUM] Snippet-only sources have no overall signal and can be the sole support for "Supported" — CONFIRMED (by code) — new
- **File**: `src/investigator/external_evidence.py` (snippet fallback note); `src/investigator/citations.py` `_external` (quote checked against the snippet text) and `enforce_verdict` (doesn't look at `kind`)
- **Category**: operability / correctness (independence guard)
- **Failure scenario**:
  - In the 10:35 run, 17 of the 24 accepted sources were "search snippet only (the page could not be scraped)", mostly PMC.
  - Each one is labelled individually, but the dossier gives no count.
  - A claim can reach "Supported" when its only external support is a ~200-character engine snippet that nothing scraped or confirmed.
- **Fix**: warn with the snippet share per paper. Decide (plan question) whether snippet-only support should cap the verdict at "Partially supported".

### CR-25. [LOW] The PNG-encode error branch of the CR-4 fix is untested — CONFIRMED — new
- **File**: `src/investigator/pdf_text.py:108`
- **Category**: test-quality
- **Failure scenario**: a regression in the encode branch (e.g. catching the wrong exception) would go unnoticed. The render branch is tested (`test_render_failure_becomes_pdf_error`).
- **Fix**: add a test that monkeypatches `Image.save` to raise `OSError` and asserts `PdfError`.

### LOW findings (carried over, STILL OPEN)
- **CR-13** `citations.verify_suggestion:280-292`: a `neutral` external citation backs a suggested correction, and the suggested value isn't required in the quote (D-18 says "backs it"). Fix: require `stance == "supports"`.
- **CR-14** `citations.enforce_verdict:276`: "Supported" with only a contradicting external citation and no internal one becomes "Cannot be assessed". EC-28 expects "Not independently verified", but D-13 (`test_niv_without_internal_becomes_cannot`) sends any verdict without internal support to "Cannot be assessed". Plan ambiguity: record the intended outcome.
- **CR-15** `external_evidence.load_local`: a copy of the paper placed in `external/` counts as independent. Fix: compare its text with the paper, or warn.
- **CR-16** `cli.py:115`: `args.out.mkdir` sits outside the `try`, so an unwritable `--out` gives a traceback instead of exit 2.
- **CR-18** SSRF residual: Firecrawl fetches search-result pages before our `url_allowed` filter, and there is a DNS-rebinding window in `scrape`. This depends on Firecrawl's own network placement; no change needed locally.
- **CR-19** `datafiles.load_tables` caps compressed size only, so an xlsx or `.rda` zip bomb under 50 MB can expand to GBs. Hostile input only.
- **CR-20** `tests/unit/test_quotes.py::test_large_text_is_fast` asserts wall-clock < 0.5 s and is flaky under load (pre-existing file). Fix: raise the margin or measure algorithmic work.
- **CR-21** The same PMC article on two hosts (`www.ncbi.nlm.nih.gov/pmc/articles/PMCx`, `pmc.ncbi.nlm.nih.gov/articles/PMCx`) uses two source slots. Fix: normalise PMC URLs in `_norm_url`.
- **CR-22** `external_evidence._cap_pages` reports `truncated` when only empty pages are dropped. Cosmetic note text.
- **CR-17** Prompt blocks don't neutralise closing tags in injected text. Reviewer B adds that the quoted attributes are injectable too: `<web … url="…">` (`review_prompts.py:249`) and `file="{rel}"` (`:185`, `:211`) take a URL or file name containing `"`. The impact is still bounded by quote verification, with no tools and no code execution (`--tools ""`).

## Impact and deploy order

- **Consumers checked**:
  - `firecrawl.url_allowed` / `scrape` / `_to_source`: `web_context.gather_paper`, `external_evidence.search_all`.
  - `checks._tolerance`: `checks.execute` → `review_graph._data` → citations.
  - `pdf_text.render_page_png`: `review_graph._figures` (catches `PdfError`).
- **Consumers needing changes**: none outside this feature.
- **Deploy order**: no ordering constraint (local CLI); rollback = revert.

## Changes since previous review

| Id | Previous finding | Status | Evidence |
|---|---|---|---|
| CR-1 | Default tolerance ±0.5 for non-plain text | STILL OPEN (partly fixed) | Exponents, units and empty text fixed (`checks.py:266-287`, `test_default_tolerance_from_printed_precision`). The percent-of-fraction and leading-number cases remain (above) |
| CR-2 | Malformed URL fails the paper | STILL OPEN (partly fixed) | `url_allowed` fixed (`firecrawl.py:52`, 3 tests); the log call after it still raises for an unclosed `[` |
| CR-3 | `RecursionError`/`OverflowError` escape `execute` | FIXED | `checks.py:90,95,99,352`; `test_deep_expression_rejected_not_raised`, `test_overflowing_constant_is_error_not_raised`; reviewer A's probes (499 chars, 400 digits, 300 unary minus, `1e308*10`) |
| CR-4 | Render errors fail the paper | FIXED | `pdf_text.py:108,132`; `test_render_failure_becomes_pdf_error`, `test_unrenderable_figure_page_degrades_not_fails`. Reviewer B found no other pdfium path that raises out of a stage. Sibling tasks are still not cancelled when one raises (left from the original suggestion) |
| CR-5 – CR-22 | MEDIUM/LOW items | STILL OPEN | unchanged code (both reviewers); CR-12 sharper: a vendored `node_modules/` reads every file whole before the budget check |

## Verdict

**Status**: CHANGES REQUESTED

**Blocking / required**:
- **CR-1**: a proportion reported as "35%" (the prompt's own example) gets a ±0.5 tolerance, so wrong values match.
- **CR-2**: a README or search-result URL with an unclosed `[` still fails the whole paper, through the log line after the guard.

**Recommended follow-ups (non-blocking)**:
- **CR-23, CR-24** (new): say when searches return nothing and how much of the evidence is snippets only; both affect how much the reader can trust "Not independently verified" and "Supported".
- **CR-5, CR-12**: bound render pixels and file reads.
- **CR-6, CR-7, CR-8**: data-check location and counting correctness.
- **CR-9**: warn when assessment failed for most claims.
- **CR-10, CR-11** (PLAUSIBLE): independence without README metadata; symlinks.
- **CR-13 – CR-22, CR-25**: LOW.

### Next steps
- Run `/execute paper-review` (Fix mode) for CR-1 and CR-2; CR-23 is a good candidate for the same round. Then `/validate paper-review` and `/review-code paper-review`.
- Before committing: delete or ignore `review-output-local/` and `review-output-local2/` (validation VD-20).
