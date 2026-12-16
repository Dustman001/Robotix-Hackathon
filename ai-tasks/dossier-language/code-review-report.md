# Code Review Report: dossier-language

**Generated**: 2026-12-16 (re-run after Fix rounds 1–2)
**Reviewer**: AI Code Review (one independent subagent; the full diff was reviewed by two subagents on 2026-12-15, and this run re-checked the fix rounds in depth and skimmed the rest)
**Mode**: Full diff, fix-round focus
**Base**: feature/investigator @ 34fbca5
**Reviewed**: HEAD 34fbca5 + uncommitted changes (Fix rounds 1–2)
**Overall Status**: APPROVED

## Gates (2026-12-16)

| Gate | Command | Exit | Result |
|---|---|---|---|
| Build | `uv run python -m compileall -q src/investigator` | 0 | PASS |
| Tests (unit) | `uv run pytest -q` | 0 | 520 passed / 0 failed / 7 deselected |
| Tests (integration) | `uv run pytest -m integration -q` | 1 | 4 passed / 1 failed / 2 skipped; the failure is the pre-existing `test_review_one_real_paper` (same assert fails on base) |
| Lint / format | `uv run ruff check src tests`; `ruff format --check src tests` | 0 | 0 errors |
| Type check | `uv run mypy src` | 0 | 0 errors |
| Vulnerable packages | — | — | not run: pip-audit not installed; no manifest changed |

## New findings

### CR-8. [MEDIUM] Code citation labels say "line"/"lines" in Spanish dossiers — CONFIRMED
- **File**: `src/investigator/citations.py:153`
- **Failure scenario**: every code citation in a Spanish run reads `… code/analysis.py line 2` (seen in an end-to-end Spanish run with the test fakes).
- **Fix**: `citation.line` / `citation.lines` keys with `ctx.language`.

### CR-9. [MEDIUM] Data-check citation quote is English and shows the raw status — CONFIRMED
- **File**: `src/investigator/citations.py:138`
- **Failure scenario**: a Spanish dossier shows `d: computed 41 vs reported 41 (match)` next to a badge reading "coincide".
- **Fix**: a `citation.data_quote` key; pass `status=label(lang, result.status)`, renaming the local `label` first (CR-6).

### CR-10. [LOW] An unreadable supplement/correction PDF gets an English Files-table note — CONFIRMED
- **File**: `src/investigator/review_graph.py:240` (`str(err)`)
- **Fix**: `t(lang, "file.unreadable", reason=str(err))`.

### CR-11. [LOW] `web_purpose` is missing from `i18n.__all__` — CONFIRMED
- **Fix**: add it.

## Changes since previous review

| Id | Previous finding | Status | Evidence |
|---|---|---|---|
| CR-1 | Unreadable data-file note English | FIXED | `review_graph.py:415`; `test_unreadable_data_file_note_in_spanish` |
| CR-2 | Web purposes English | FIXED | `i18n.web_purpose`, `dossier.html:127,133`, `index.html:37`; `test_web_purpose_display`, Spanish deny-list in `test_render.py` |
| CR-3 | "check"/"sheet" in data-check labels | FIXED | `citations.py:122,127`; `test_data_check_labels_follow_language[en/es]` |
| CR-4 | Failure messages / stage names English | STILL OPEN (LOW) | `review_graph.py:213,219` |
| CR-5 | No end-to-end Spanish deny test | STILL OPEN (LOW) | it would have caught CR-8..CR-10 |
| CR-6 | Local `label` shadows imported `label()` | STILL OPEN (LOW) | `citations.py` `_data_check`, `_external` |
| CR-7 | CLI override skips validation | STILL OPEN (LOW, unreachable) | `cli.py:158` |

English output stays byte-identical: every new `en` catalog value matches the HEAD literal, and `web_purpose("en", x) == x`.

## Verdict

**Status**: APPROVED (only MEDIUM and LOW findings)
**Blocking / required**: none
**Recommended follow-ups (non-blocking)**: CR-8, CR-9 (remaining English citation text in Spanish runs); CR-4, CR-5, CR-6, CR-7, CR-10, CR-11 (LOW).

---

# Previous review (2026-12-15)


**Generated**: 2026-12-15
**Reviewer**: AI Code Review (two independent subagents: A on Phases 4–6, B on Phases 7–8)
**Mode**: Full
**Base**: feature/investigator @ 34fbca5 (origin/main is unrelated; see baseline.txt)
**Reviewed**: HEAD 34fbca5 + uncommitted changes (incl. execution Fix round 1, VD-2)
**Overall Status**: APPROVED

## Gates

| Gate | Command | Exit | Result (vs base) |
|---|---|---|---|
| Build | `uv run python -m compileall -q src/investigator` | 0 | PASS |
| Tests (unit) | `uv run pytest -q` | 0 | 516 passed / 0 failed / 7 deselected (base 475) |
| Tests (integration) | `uv run pytest -m integration -q` | 1 | 4 passed / 1 failed / 2 skipped. Failure `test_review_one_real_paper` is pre-existing (same test fails at base, proven in a worktree during /validate); this run it also hit `claude-cli usage_limit_reached 429`. A rerun on 2026-12-16 aborted at once with `LLMUsageLimitError` (exit 2), so it is **not executed** on this branch; the review relies on the /validate run, where it failed the same way as the base |
| Changed-line coverage | — | — | not measured |
| Lint / format | `uv run ruff check <19 changed .py>`; `ruff format --check` | 0 / 0 | 0 new errors |
| Type check | `uv run mypy src` | 0 | 0 errors |
| Vulnerable packages | `uv run pip-audit` | — | not run: pip-audit not installed; no dependency manifest changed |
| Performance tests | validation report | — | none required (Load profile) |

Tracked files changed by gates and restored: none.

## Acceptance criteria trace

Reused from `validation-report.md` (AC-1…AC-10 MET, EC-1…EC-8). Reviewer A spot-checked every named test and implementing line, and they hold. VD-2 (file notes and snippet suffix) was fixed in Fix round 1: `test_snippet_label_suffix_in_spanish` and new asserts in `test_spanish_run_prompts_and_dossier`.

## Findings

### CR-1. [MEDIUM] English note for an unreadable data file in a Spanish run (CONFIRMED)
- **File**: `src/investigator/review_graph.py:415`
- **Category**: correctness (plan drift; Fix round 1 incomplete)
- **Failure scenario**: in a Spanish run, a data file that raises `DataFileError` shows the note `could not be read: …` in the Files table.
- **Fix**: add a `file.unreadable` key (`could not be read: {reason}` / `no se pudo leer: {reason}`) and call `t(lang, ...)`.

### CR-2. [MEDIUM] Web source purposes render in English (CONFIRMED)
- **File**: `src/investigator/web_context.py:99,116,131,143,152,163`; `dossier.html:127,133`; `index.html:37`
- **Category**: correctness
- **Failure scenario**: every Spanish run with web on shows `(corrections/retractions search)`, and links show `code repository` / `linked supplement`.
- **Fix**: translate at display time only, because `purpose` also feeds prompts. Either add the fixed purposes to `_ES_LABELS` and render `lbl(w.purpose)`, or declare them out of scope.

### CR-3. [MEDIUM] Data-check citation label "· check …" stays English (CONFIRMED)
- **File**: `src/investigator/citations.py:122` (also `· sheet` at :126)
- **Category**: correctness
- **Failure scenario**: every data-check citation in a Spanish dossier reads `<paper> · check m1 = …`.
- **Fix**: add a `citation.check` / `citation.sheet` key and use `ctx.language`.

### CR-4. [LOW] Failure messages and stage names stay English in a failed Spanish dossier (CONFIRMED)
- **File**: `review_graph.py:213,219,676`
- **Fix**: catalog them, or list them as out of scope.

### CR-5. [LOW] The deny-list test can't catch English written by the code (CONFIRMED)
- **File**: `tests/unit/test_render.py` (`test_spanish_dossier_has_no_english_labels`)
- **Failure scenario**: it is built from `html.*` keys with synthetic inputs, so it missed CR-1…CR-3.
- **Fix**: add an end-to-end Spanish `review_paper` render with web on, and check for English fragments.

### CR-6. [LOW] Imported `label` is shadowed by a local `label` (CONFIRMED)
- **File**: `src/investigator/citations.py:33` vs `:122,:127,:203,:207`
- **Failure scenario**: a future `label(...)` call inside `_data_check` / `_external` would raise `UnboundLocalError`. Fixing CR-3 with `label()` would hit this.
- **Fix**: rename the local variables, or import the function as `enum_label`.

### CR-7. [LOW] The CLI override skips validation (CONFIRMED, not reachable)
- **File**: `src/investigator/cli.py:157`
- **Failure scenario**: none today. `model_copy` does not validate, but argparse `choices` guards the input. A future free-form source would fail with `KeyError` mid-run.
- **Fix**: optional; re-validate with `Settings.model_validate`.

## Impact and deploy order

- **Consumers checked**:
  - `enforce_verdict` (1 caller), `_search_warnings` (1 caller), `CitationContext` (1 constructor), `get_settings` (cli only).
  - `Dossier`/`RunInfo` JSON: nothing reads them back, and the fields are additive.
- **Consumers needing changes**: none.
- **Deploy order**: no ordering constraint.

## Verdict

**Status**: APPROVED (only MEDIUM and LOW findings)
**Blocking / required**: none
**Recommended follow-ups**:
- CR-1…CR-3: remaining English UI text in Spanish runs. CR-1 is inside the scope the user approved for VD-2.
- CR-4…CR-7: LOW items.
- VD-2 PLAN UPDATE NEEDED: AC-4 wording in `plan.md`.

### Next steps
- Ready to commit. Fixing CR-1…CR-3 first via `/execute dossier-language` (Fix mode) is recommended. Suggested message:
  ```
  feat(investigator): Spanish dossier language (--language / INVESTIGATOR_DOSSIER_LANGUAGE)
  ```
