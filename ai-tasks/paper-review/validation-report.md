# Validation Report: paper-review

**Generated**: 2026-12-08 (re-run 8, after fix round 7; previous: re-run 7)
**Validated against**: `ai-tasks/paper-review/plan.md` (version 5)
**Base**: feature/investigator @ 8830a84 (no `main`/`develop`/`master` ref; same base as the previous reports) → HEAD 3d3e202 (fix rounds 4–6, committed after APPROVED review) + uncommitted changes (fix round 7)
**Baseline**: `baseline.txt` @ 8830a84 — ruff, format, mypy exit 0; pytest 170 passed, 0 failed; no warnings
**Overall Status**: PASS

## Summary

| Category | Pass | Partial / Untested | Fail / Missing | Not run | Total |
|---|---|---|---|---|---|
| Tasks | 28 | 0 | 0 | 0 | 28 |
| Acceptance criteria (24 active; AC-4, AC-14 retired) | 24 | 0 | 0 | 0 | 24 |
| Edge cases | 29 | 0 | 0 | 0 | 29 |
| Validation commands (L1, L2, L3, L4 steps 1–9) | 10 | 0 | 0 | 2 (L4 steps 5, 9 NEEDS HUMAN) | 12 |

Deviations: 0 CRITICAL, 0 MAJOR, 1 MINOR (VD-9), 11 JUSTIFIED (VD-4–VD-7, VD-10–VD-16, VD-21). Fixed since the last run: VD-22 (plan v5 now covers it).

## What changed since the previous validation

- Commit 3d3e202 holds everything validated in re-run 7 (fix rounds 4–6). It was pushed to `feature/investigator` and `main`.
- Fix round 7 (CR-37, `execution-report.md` "Fix round 7") changes only `src/investigator/checks.py` and `tests/unit/test_checks.py`:
  - `_printed_numbers` now also reports a trailing "%" (`checks.py:278`).
  - A percent-printed zero is read as a proportion, unit × 0.01 (`checks.py:298`).
  - This is Task 8 / AC-13 (default tolerance from the printed precision). The plan is unchanged (v5).
- Levels 3 and 4 ran in fix round 7 on this exact tree; no file changed after them except `execution-report.md`.

## File reconciliation

| File | Bucket | Plan task | Note |
|---|---|---|---|
| `src/investigator/checks.py`, `tests/unit/test_checks.py` | planned & changed | 8 | CR-37; lines cited in "Fix round 7" (`checks.py:278,298`, `test_checks.py:183`) checked |
| `ai-tasks/paper-review/execution-report.md` | workflow report | — | Fix round 7 appended |
| Claimed, not changed | none | | |

Earlier rounds (committed in 3d3e202), reconciled in re-run 7:


| File | Bucket | Plan task | Note |
|---|---|---|---|
| `checks.py`, `test_checks.py` | planned & changed | 8 | CR-1 (round 4), CR-26 (round 5) |
| `firecrawl.py`, `test_firecrawl.py`, `test_web_context.py` | planned & changed | 9, 12 | CR-2 |
| `citations.py`, `review_models.py`, `test_citations.py` | planned & changed | 6, 14 | CR-24, CR-26 (citation stance, `Citation.snippet`) |
| `external_evidence.py`, `test_external_evidence.py` | planned & changed | 21 | CR-23, CR-24 snippet warning, CR-27 |
| `review_graph.py`, `report_templates/index.html`, `report_templates/_base.html`, `test_review_graph.py` | planned & changed | 13, 15, 16 | index flag/banner, `approximate` badge and data-file note |
| `test_pdf_text.py` | planned & changed | 4 | CR-25 |
| round 6: `firecrawl.py`, `checks.py`, `citations.py`, `review_graph.py`, `index.html`, `test_firecrawl.py`, `test_checks.py`, `test_review_graph.py` | planned & changed | 8, 9/12, 13/16, 6 | CR-30, CR-28, CR-31, CR-32, CR-34, CR-35; every line cited in "Fix round 6" checked |
| `ai-tasks/paper-review/*.md` | workflow reports | — | plan v5, reports |
| Claimed, not changed | none | | every line cited in "Fix round 5" checked: `checks.py:39,334`, `firecrawl.py:69`, `citations.py:47,212,237,280`, `review_models.py:165`, `external_evidence.py:366,392,417`, `review_graph.py:408,757`, `_base.html:22`, and the listed tests |

## Task compliance

### Round 7 change
- **Task 8 (`checks.py`, CR-37)** — PASS. For a reported value of 0, a printed zero followed by "%" uses unit × 0.01 (`checks.py:298`), detected by `_printed_numbers` (`:278`); "0%" → ±0.005. `test_default_tolerance_from_printed_precision` cases ("0%", "0.0 %", "0% (95% CI …)") at `test_checks.py:183-185`; fix round 7 showed they fail with the previous `checks.py`. VALIDATE: `uv run pytest tests/unit/test_checks.py -q` → 0 (56 passed).

### Round 5 changes
- **Task 8 (`checks.py`, CR-26)** — PASS. `APPROXIMATE_FACTOR = 10.0` (`checks.py:39`); `match` becomes `approximate` when the tolerance is more than 10× half the printed unit and the difference exceeds the printed precision (`:334`), with a reason. `EXECUTED` includes it. `test_loose_model_tolerance_is_approximate_not_match` reproduces the live c11 case. `test_relative_tolerance` changed to expect `approximate` for 1562 vs 1600 ±5 % — the plan v5 behaviour change, with a tight-tolerance `match` case added.
- **Task 6/14 (`citations.py`, D-13 v5)** — PASS. `PARTIAL` (`:47`); `Citation.snippet` set for web snippets only (`:212`); approximate checks cited as neutral (`:237`); "Supported" backed only by snippets → "Partially supported" with a note (`:280`). Tests `test_citations.py:250-279`.
- **Task 9/12 (`firecrawl.py`, CR-2)** — PASS. `url_allowed` catches `ValueError` (IDNA `UnicodeError`) at `:69`. The test fake DNS now IDNA-encodes like `getaddrinfo`; with `firecrawl.py` stashed, 9 tests fail (observed in round 5).
- **Task 21 (`external_evidence.py`, CR-24/CR-27)** — PASS. Snippet-share warning (`:366`); local-documents wording for failed/empty searches (`:392`) and for claims without a web source (`:417`).
- **Task 13/16 (`review_graph.py`)** — PASS. Data-file note for approximate checks (`:408`); `_external_all_failed` skips papers with usable `external/` documents (`:757`), proven by `test_every_search_empty_with_local_documents_no_banner`.

### Earlier rounds (unchanged)

All 28 tasks are **PASS**. Their VALIDATE commands are subsets of the full suite (Level 2: 330 passed). The tasks touched by fix round 4, re-checked:

### Task 8: `checks.py` (CR-1)
- **Status**: PASS
- **Expected**: compare within tolerance; the default follows the rounding of the reported value (DATA prompt).
- **Actual**:
  - The default unit comes from the printed number in `reported_text` that equals `reported_value` within its own rounding: as printed, ×0.01 (a fraction printed as a percent) or ×100 (`_last_place`, `checks.py:279`). When several numbers match, the most precise one wins (`:295`).
  - With no match, the value's own digits are used.
  - An explicit tolerance is unchanged (`:300`).
- **Task VALIDATE**: full suite exit 0. It includes `test_default_tolerance_from_printed_precision` (20 cases) and `test_percent_printed_proportion_mismatch_not_hidden`.

### Task 9/12: `firecrawl.py` with `web_context` (CR-2)
- **Status**: PASS
- **Expected**: (Failure row) a bad link or result loses only that source.
- **Actual**: both log lines after the guard use `_host` (`firecrawl.py:79`), which never raises (`:148`, `:191`).
- **Task VALIDATE**: full suite exit 0. It includes `test_scrape_malformed_url_returns_none` (3 cases), `test_result_with_unclosed_bracket_dropped_not_raised` and `test_malformed_readme_link_skipped_with_real_client`.

### Task 21 / 13 / 16: empty searches (CR-23)
- **Status**: PASS
- **Expected**: (Operability) a degraded external search is visible in the dossier and the index (EC-27).
- **Actual**:
  - `search_all` returns `(sources, empty)` (`external_evidence.py:228,262`).
  - `_search_warnings` (`:378`) warns when every search was empty, when some were, and for each claim left with no source.
  - `_external_all_failed` (`review_graph.py:747`) is now true when searches ran and found nothing, empty results included; the banner text is updated (`index.html:8`).
- **Task VALIDATE**: full suite exit 0. It includes `test_all_searches_empty_warns_not_failed`, `test_some_searches_empty_names_claims_without_sources`, `test_every_search_empty_flags_index` and `test_search_with_results_does_not_flag_index`. The planned EC-27 tests (`test_external_search_failure_degrades`, `test_index_warns_when_external_search_failed`) still pass.
- **Live**: this run's dossier warns "5 of 14 external searches returned no results (the search engine may be rate-limited)" and "No independent source was found for claim(s) C6, C7". The log line shows `empty=5`.

### Design rows

| Row | Implemented at | Status |
|---|---|---|
| Failure: one link/result/item degrades only itself | `firecrawl.py:52,79,148,191`; `checks.py:352`; `pdf_text.py:108,132` | OK |
| Operability: degraded web evidence visible | `external_evidence.py:378`; `review_graph.py:747`; `index.html:8` | OK (extended by CR-23 → VD-22) |
| Threat/D-15 copies excluded; ≤ 30 sources round-robin | `external_evidence.py` | OK. Live: NEJM DOI page and PubMed copy excluded, no copy among the 19 `ok` sources |
| All other rows | as in the previous reports | OK, code unchanged; full suite green |

## Pattern compliance

| Area | Status | Findings |
|---|---|---|
| Naming | OK | `_printed_numbers`, `_host`, `_search_warnings`, `empty_searches` follow the modules' private-helper and field style; VD-9 unchanged |
| Structure | OK | warnings are built in the evidence module and carried on `ExternalEvidence` as before; `_host` mirrors `web_context._host` (`web_context.py:35`) |
| Example compliance | OK | the new tests use the existing fakes (`SearchWeb`, `FakeWeb(results=[])`, `run`, `respx` client fixture) |

## Acceptance criteria

Unchanged from the 13:45 report except where re-traced:

| # | Criterion | Implemented at | Proven by | Status |
|---|---|---|---|---|
| AC-1 | a dossier per paper + linked index | `cli.py`, `review_graph.run_review`, `render.write_index` | round-6 Level 4 step 2 exit 0 | MET |
| AC-3 | ≤ 150 words, 3–7 claims | `review_graph._claims` | round-6 Level 4: 134 words, 6 claims | MET |
| AC-11 | page + normalised quote | `citations._paper` | round-6 Level 4 step 4: 18/18 | MET |
| AC-13 | reported vs computed within tolerance (incl. printed zeros, CR-28/CR-37); (v5) loose model tolerance → `approximate` | `checks.py:279-340` | `test_default_tolerance_from_printed_precision`, `test_relative_tolerance`, `test_loose_model_tolerance_is_approximate_not_match`; `test_default_tolerance_from_printed_precision` zero and percent-zero cases (CR-28, CR-37), `test_approximate_boundary_is_strictly_more_than_ten_times`, `test_approximate_check_file_status_not_verified`; round-6 Level 4: 7 checks `match` | MET |
| AC-16 | corrections listed | `collection`, `_claims` | round-6 Level 4 step 6: 1 correction | MET |
| AC-19 | Supported only with a verified external `supports` citation; (v5) not from snippets alone | `citations.enforce_verdict` (`:270-285`) | `test_snippet_only_support_caps_supported_at_partial`, `test_page_support_keeps_supported_alongside_snippet`, `test_local_document_support_is_not_a_snippet`; round-6 Level 4 step 8: 0 violations; C6 "Partially supported" from a read page | MET |
| AC-20 | paper copies excluded | `external_evidence.same_publication_reason` | unit tests; round-6 Level 4: 4 copies excluded, none among 21 `ok` | MET |

## Edge cases

The previous mapping holds; every named test exists and passes. Added coverage:
- EC-27 (search down / empty, plan v5): `test_empty_searches_with_local_documents_say_so`, `test_claims_without_web_source_named_even_with_local_documents`, `test_every_search_empty_with_local_documents_no_banner`, plus the round-4 tests.
- README-link / malformed URL: `test_malformed_readme_link_skipped_with_real_client[https://a..b.com/x]`; guard cases for IDNA failures in `test_url_guard_rejects_private_and_non_http`.
- EC-10 (README link to a private host): now also covers parser-differential forms (backslash before `@`, userinfo, control characters) in `test_url_guard_rejects_private_and_non_http` and `test_scrape_backslash_url_never_reaches_firecrawl` (CR-30).
- EC-27 for mixed papers: `test_one_paper_with_web_hits_clears_the_banner` (CR-31).

## Validation commands

| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 Syntax & style | `uv run ruff check . ; uv run ruff format --check . ; uv run mypy` | 0 / 0 / 0 | PASS | 67 files formatted; 26 source files |
| 2 Unit tests | `uv run pytest -q` | 0 | 363 / 0 / 0 (5 deselected) | |
| 3 Integration | `uv run pytest -m integration -q -rs` | 0 | PASS — 5 passed, 0 skipped (214 s) | real Claude Code, Firecrawl + SearXNG; run in fix round 7 on this exact source tree |
| 4 step 2 | `uv run investigator review Papers --out review-output` | 0 | PASS | 1 paper ok (fix round 7, same tree) |
| 4 steps 3, 4, 6, 8 | scratchpad `l4check.py` | 0 | PASS | 7 claims, 131 words; 19/19 paper citations; 1 correction; 0 violations; 10 checks: 9 `match`, "2.60" `approximate`. 12 of 14 searches were empty (SearXNG logged 22 rate-limit suspensions) and the dossier warns about it; all verdicts "Not independently verified". That comes from the engine, not from this change |
| 4 step 7 | no code executed | — | PASS (unit) | `test_code_never_executed` |
| 4 step 5 | browser: click a paper citation | — | PASS (human) | user, 2026-12-08: "clicking the paper citation opens the pdf at the page cited" |
| 4 step 9 | browser: external citation quote on its page | — | NEEDS HUMAN | this run has no Supported/Partially supported claim |
| 5 Additional | — | — | NOT RUN | none defined |

Pre-existing failures (in the baseline): none.
Environment gaps: none in this run.
Tracked files changed by builds and restored: none.

## Performance tests

Performance tests: none required (plan Load profile: CLI batch tool, no endpoint, handler, SQL or queue).

## Deviations

### VD-21 (JUSTIFIED), VD-9 (MINOR), VD-4 – VD-7, VD-10 – VD-16 (JUSTIFIED)
Unchanged: same reasons and recommendations (ACCEPTABLE).

## Changes since previous validation

| Id | Previous deviation | Status | Evidence |
|---|---|---|---|
| VD-22 | Empty-search warnings and index flag beyond the plan's wording | FIXED | plan v5 change-log row 5 covers it (CR-27), approved by the user 2026-12-08 |
| VD-21 | Expression length cap | STILL OPEN (JUSTIFIED) | unchanged |
| VD-9 | Test name differs | STILL OPEN (MINOR) | unchanged |
| VD-4–VD-7, VD-10–VD-16 | JUSTIFIED items | STILL OPEN (JUSTIFIED) | unchanged |
| VD-1–VD-3, VD-8, VD-17–VD-20 | — | FIXED (previous runs) | — |

## Conclusion

**Validation Result**: PASS
**Required before /review-code**: none
**Accepted by the user**: none
**Needs human**:
- Level 4 step 9: on a run with a Supported/Partially supported claim, click its external citation and confirm the quote is on that page. (Step 5 confirmed by the user on 2026-12-08.)
