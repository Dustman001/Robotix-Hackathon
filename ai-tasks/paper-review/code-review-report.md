# Code Review Report: paper-review

**Generated**: 2026-12-08 (re-run after fix round 6)
**Reviewer**: AI Code Review (one independent subagent on Phases 4–8, focused on round 6; findings verified in the main session)
**Mode**: Full. The previous review covered uncommitted changes. The reviewer got the rounds 4–6 diff with round 6 marked, and the previous findings to re-check. The round-6 change is 8 files and under 400 lines, so one reviewer was enough.
**Base**: no `main`/`develop`/`master` ref; base = commit 8830a84
**Reviewed**: HEAD 746a489 + uncommitted changes (fix rounds 4–6; same tree as `validation-report.md` re-run 7)
**Overall Status**: APPROVED

## Gates

| Gate | Command | Exit | Result (vs base) |
|---|---|---|---|
| Build | `uv run python -m compileall -q src` | 0 | PASS — 0 new warnings |
| Tests | `uv run pytest -q` | 0 | 360 / 0 / 0 (5 deselected) in 4 runs, plus 2 by the reviewer. The first run had 1 intermittent failure whose name wasn't captured, and it did not recur in 6 runs. The likely cause is the pre-existing wall-clock test `test_quotes.py::test_large_text_is_fast` (CR-20, deferred); this is not proven |
| Integration | `uv run pytest -m integration -q -rs` (fix round 6, same tree) | 0 | 5 passed, 0 skipped (real Claude Code, Firecrawl + SearXNG) |
| Live review | `uv run investigator review Papers --out review-output` (same tree) | 0 | 1 paper ok; 18/18 citations; 0 rule violations |
| Changed-line coverage | — | — | not measured (no pytest-cov) |
| Lint / format | `uv run ruff check . ; uv run ruff format --check .` | 0 / 0 | 0 new errors |
| Type check | `uv run mypy` (strict) | 0 | 0 errors |
| Vulnerable packages | — | — | not run: no manifest change since the 14:20 run (0 known) |
| Performance tests | validation report | — | NOT REQUIRED (Load profile: CLI batch tool) |

Baseline: reused from `baseline.txt` @ 8830a84. Environment gaps: none. Tracked files changed by gates: none.

## Acceptance criteria trace

Reused from `validation-report.md` re-run 7 (same tree): 24/24 active ACs MET, 29/29 ECs covered. The reviewer confirmed the new CR-28, CR-30 and CR-32 tests fail against the previous logic.

## Findings

### CR-36. [MEDIUM] IDNA2003 vs UTS46 deviation characters: the guard checks one hostname, Firecrawl fetches another — PLAUSIBLE
- **File**: `src/investigator/firecrawl.py:64-79`
- **Failure scenario**: a README link `http://evilß.de/x`. Python resolves `evilss.de`, which is public, so the guard allows it. Firecrawl (WHATWG UTS46 non-transitional) fetches `xn--evil-…de`, which the attacker points at 127.0.0.1. This needs the attacker to control DNS for both names: the same reach as the accepted DNS-rebinding residual (CR-18), but deterministic.
- **Evidence**: main session: `'straße.de'.encode('idna')` → `strasse.de`, but `idna.encode(..., uts46=True, transitional=False)` → `xn--strae-oqa.de`. Reviewer: Node `new URL` gives `xn--strae-oqa.de`; also `faß.de` and `σς.gr`.
- **Fix**: reject a host whose UTS46 non-transitional encoding differs from `host.encode("idna")` (or resolve the UTS46 form). Add `http://straße.de/` to the reject cases.

### CR-37. [MEDIUM] Round-6 regression: a zero printed as a percentage gets a tolerance 100× too loose — CONFIRMED
- **File**: `src/investigator/checks.py:297-302`
- **Failure scenario**: a paper prints "0%" for a proportion column. The tolerance is 0.5, so a computed 0.3 (30 %) is `match` and counts as internal support.
- **Evidence**: main session: `_tolerance` for "0%" → 0.5 and "0.0%" → 0.05 (round 5 gave 0.005 for "0%"); "35%" → 0.005 is unchanged.
- **Fix**: for value 0 with the printed zero followed by `%`, use the ×0.01 scale. Add ("0%", 0, 0.005).

### CR-33. [MEDIUM] "approximate" cut-off — STILL OPEN (plan wording; user decision)
Unchanged: it follows the user-approved plan v5 wording "> 10× the printed precision".

### LOW
- **CR-38** (new): `test_one_paper_with_web_hits_clears_the_banner` (`test_review_graph.py:206`) doesn't give paper B `external/` documents, so it would also pass against the round-5 regression. The regression is still caught by `…_banner_names_them`. Fix: add `external/notes.txt` to B.
- **CR-39** (new): `foo.local。` (ideographic dot) skips the `_BLOCKED_SUFFIXES` check. DNS plus `_is_public_ip` still block private answers, so this is defence in depth only.
- **CR-29** (STILL OPEN): duplicated host helpers.

### DEFERRED by the user (2026-12-08, decision 3a: follow-ups)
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

- Consumers checked: `url_allowed` (callers `scrape`, `_to_source`, `web_context`); `_external_all_failed` → `index.html`; `_last_place` → `_tolerance`/`_result`.
- Consumers needing changes: none.
- Deploy order: no ordering constraint (local CLI); rollback = revert.

## Changes since previous review

| Id | Previous finding | Status | Evidence |
|---|---|---|---|
| CR-30 | Backslash/userinfo SSRF bypass (HIGH) | FIXED | `firecrawl.py:53,60`; 10 new guard cases plus `test_scrape_backslash_url_never_reaches_firecrawl`, 9 of which fail with HEAD's guard. Reviewer: a 72-URL Python-vs-Node comparison shows no form with the guard True and WHATWG private, except the IDNA-deviation class (CR-36) |
| CR-31 | Mixed-paper banner | FIXED | `review_graph.py:754`, `index.html:8`; `…_banner_names_them`, `test_one_paper_with_web_hits_clears_the_banner` (test gap → CR-38) |
| CR-28 | Zero-value precision | FIXED for decimal zeros ("0.00", "0", "r = 0.0", −0.00); percent zero → CR-37 | `checks.py:297`; tolerance table cases |
| CR-32 | Round-5 test gaps | FIXED | `test_checks.py:101,286`, `test_review_graph.py:489` |
| CR-34 | Log injection | FIXED | `firecrawl.py:156,199` (`%r`) |
| CR-35 | Docstring | FIXED | `citations.py:8-9` |
| CR-33 | approximate cut-off | STILL OPEN (MEDIUM, plan decision) | unchanged |
| CR-29 | Host helpers | STILL OPEN (LOW) | unchanged |
| CR-5 – CR-22 | MEDIUM/LOW | DEFERRED by the user, 2026-12-08 (decision 3a) | unchanged |
| CR-1 – CR-4, CR-23 – CR-27 | — | FIXED (previous rounds) | — |

## Verdict

**Status**: APPROVED

**Blocking / required**: none.

**Recommended follow-ups (non-blocking)**:
- **CR-37**: percent-printed zero tolerance (a round-6 regression; one-line fix plus a test).
- **CR-36**: IDNA deviation characters in the SSRF guard.
- **CR-33**: the approximate cut-off (plan decision).
- **CR-38, CR-39, CR-29**: LOW.
- **CR-5 – CR-22**: deferred by the user.

### Next steps
- Ready to commit. Suggested message:
  ```
  fix(investigator): harden URL guard and evidence rules after review (CR-2, CR-24, CR-26–CR-32)
  ```
