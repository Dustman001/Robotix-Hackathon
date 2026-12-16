# Validation Report: dossier-language

**Generated**: 2026-12-15T23:05-04:00
**Validated against**: `ai-tasks/dossier-language/plan.md` (version 1)
**Base**: feature/investigator @ 34fbca5 → HEAD 34fbca5 + uncommitted changes
(`base-ref.sh` returns `origin/main`, merge-base `1403f9b`. That range also holds the already-validated per-stage-providers
commits, so the plan's stated base `34fbca5`, which is also the baseline's sha, is used.)
**Baseline**: `baseline.txt` @ 34fbca5 (unit/lint/type). Integration: worktree at 34fbca5 (`PYTHONPATH` = worktree `src`).
**Overall Status**: PASS

## Summary

| Category | Pass | Partial / Untested | Fail / Missing | Not run | Total |
|---|---|---|---|---|---|
| Tasks | 10 | 0 | 0 | 0 | 10 |
| Acceptance criteria | 10 | 0 | 0 | 0 | 10 |
| Edge cases | 8 | 0 | 0 | 0 | 8 |
| Validation commands | 4 (L1, L2, L3 vs baseline, L4 language checks) | 1 (L4 step 6: NEEDS HUMAN) | 0 | 1 (L5: none planned) | 6 |

Deviations: 0 CRITICAL, 0 MAJOR, 3 MINOR, 3 JUSTIFIED

## File reconciliation

| File | Bucket | Plan task | Note |
|---|---|---|---|
| `src/investigator/i18n.py` | planned & changed (new) | 1 | |
| `tests/unit/test_i18n.py` | planned & changed (new) | 1 | |
| `src/investigator/config.py`, `tests/unit/test_config.py` | planned & changed | 2 | |
| `src/investigator/review_models.py`, `tests/unit/test_review_models.py` | planned & changed | 3 | |
| `src/investigator/review_prompts.py`, `tests/unit/test_review_prompts.py` | planned & changed | 4 | |
| `src/investigator/citations.py`, `tests/unit/test_citations.py` | planned & changed | 5 | |
| `src/investigator/external_evidence.py`, `tests/unit/test_external_evidence.py` | planned & changed | 6 | |
| `src/investigator/review_graph.py`, `tests/review_fakes.py`, `tests/unit/test_review_graph.py` | planned & changed | 7 | |
| `src/investigator/render.py`, `report_templates/_base.html`, `dossier.html`, `index.html`, `tests/unit/test_render.py` | planned & changed | 8 | |
| `src/investigator/cli.py`, `tests/unit/test_cli.py` | planned & changed | 9 | |
| `README.md`, `.env.example` | planned & changed | 10 | |
| `ai-tasks/dossier-language/{baseline.txt,execution-report.md}` | workflow artefacts | — | |
| `.vs/`, `Card.jpg`, `SUBMISSION.md`, `docs/video-script.md` | untracked, not part of this feature | — | present before `/execute` (pre-change `git status`); not touched |

No planned file is missing. No unplanned code file. The execution report's file list matches git.

## Task compliance

### Task 1: CREATE src/investigator/i18n.py
- **Status**: PASS
- **Expected**: `Language`, `LANGUAGES`, `_TEXT`, `t`, `_LABELS`, `label`, `sections`, `kind_labels`; given Spanish verdict, recommendation and confidence labels; no project imports; doubled braces; typographic quotes.
- **Actual**:
  - `i18n.py:16-17`; `t` `:520`, `label` `:525`, `sections` `:530`, `kind_labels` `:535`.
  - Imports are only `__future__` and `typing`.
  - The Spanish labels match the plan word for word (`test_spanish_verdict_labels`).
  - English labels are the value with "_" as a space, as the plan asks.
- **Task VALIDATE**: `uv run pytest tests/unit/test_i18n.py -q ; uv run mypy` → 13 passed; mypy: no issues (28 files).

### Task 2: UPDATE src/investigator/config.py
- **Status**: PASS
- **Actual**:
  - `dossier_language: Language = "en"` at `config.py:88`, next to `log_level`.
  - Before-validator that strips and lower-cases the value: `:130-133`, mirroring `_empty_is_none` (`:122-126`).
- **Task VALIDATE**: `uv run pytest tests/unit/test_config.py -q` → 32 passed.

### Task 3: UPDATE src/investigator/review_models.py
- **Status**: PASS
- **Actual**:
  - `Dossier.language` at `review_models.py:283-284`, after `warnings`.
  - `RunInfo.language` at `:326-327`, after `providers`, with the defaults comment.
- **Task VALIDATE**: `uv run pytest tests/unit/test_review_models.py -q ; uv run mypy` → 12 passed; mypy 0.

### Task 4: UPDATE src/investigator/review_prompts.py
- **Status**: PASS
- **Actual**:
  - No "Write in English." left in any constant (grep).
  - `language_rule` at `:138` uses the plan's Spanish text word for word; `for_language` at `:143`.
  - D-5 comment at `:148`.
  - DATA_RULE stays inside each constant, and the rule is appended after it.
- **Task VALIDATE**: `uv run pytest tests/unit/test_review_prompts.py -q` → 8 passed (includes es-wrapped < 8000 chars).

### Task 5: UPDATE src/investigator/citations.py
- **Status**: PASS
- **Actual**:
  - `enforce_verdict(..., language: Language = "en")` at `citations.py:262`.
  - Keys `verdict.snippet_only`, `verdict.changed` and `verdict.reason.*`, with verdict names from `label()`.
  - The returned verdict is the English Literal.
- **GOTCHA**: English is byte-identical: `test_enforce_verdict_english_note_unchanged`, plus the unchanged `test_render.py`/`test_review_graph.py` asserts.
- **Task VALIDATE**: `uv run pytest tests/unit/test_citations.py -q` → 27 passed.

### Task 6: UPDATE src/investigator/external_evidence.py
- **Status**: PASS
- **Actual**:
  - All 9 warning sentences now use `t(lang, "warn.external.*")`.
  - `_search_warnings` takes `language` (`:381-386`); its caller is at `:360`.
  - Source notes are unchanged (D-10).
- **GOTCHA**: the existing English assertions are unchanged and pass.
- **Task VALIDATE**: `uv run pytest tests/unit/test_external_evidence.py -q` → 36 passed.

### Task 7: UPDATE src/investigator/review_graph.py (+ tests/review_fakes.py)
- **Status**: PASS
- **Actual**:
  - All 7 prose system prompts are wrapped: claims `:267`, figures `:353`, data `:421`, code `:458`, assess `:492`, synthesis `:550`, collection `:727`.
  - Every listed warning or note uses `t()`.
  - `enforce_verdict(..., lang)` at `:525`.
  - Language fields: `Dossier.language` `:599`, `RunInfo.language` `:872`.
  - Log line `language=%s` at `:829`.
  - The fake records `systems`.
- **GOTCHA**:
  - The query stage is not wrapped: `test_spanish_run_prompts_and_dossier` asserts that `ExternalQueryPlan`'s system lacks the rule.
  - "(CR-26)" appears only in English (`note.checks_approximate`).
  - `err.user_message` is passed through untranslated.
- **Task VALIDATE**: `uv run pytest tests/unit/test_review_graph.py -q` → 43 passed.

### Task 8: UPDATE render.py and report_templates
- **Status**: PASS
- **Actual**:
  - `SECTIONS`/`KIND_LABELS` aliases.
  - `_language_vars` at `render.py:47-49` binds `lang`, `tr` and `lbl` for both pages.
  - `<html lang="{{ lang }}">` at `_base.html:2`.
  - A scan of the templates outside tags and expressions finds only the literal `paper.pdf` (plus `p.`, which the plan allows).
  - Every displayed enum goes through `lbl()`; badge classes still use the English value.
- **GOTCHA**:
  - No `Markup` and no `|safe` (grep).
  - `StrictUndefined` is satisfied: every page renders in the tests.
  - Badge colours are kept: the asserts check class `supported` together with the Spanish text.
- **Task VALIDATE**: `uv run pytest tests/unit/test_render.py -q` → 17 passed.

### Task 9: UPDATE src/investigator/cli.py
- **Status**: PASS
- **Actual**:
  - `--language` with `choices=LANGUAGES` at `cli.py:58`.
  - `settings.model_copy(update=...)` after `get_settings()` at `:158`.
- **Task VALIDATE**: `uv run pytest tests/unit/test_cli.py -q` → 21 passed.

### Task 10: UPDATE README.md and .env.example
- **Status**: PASS
- **Actual**:
  - README options row at `:224`, "Example 5: a Spanish dossier" with the note under How to run at `:359-373`, and the Configuration row at `:439`.
  - `.env.example:69-70` has the commented default. `.env` was not touched.
- **Task VALIDATE**: `grep -n "DOSSIER_LANGUAGE" README.md .env.example ; grep -n -- "--language" README.md` → 4 hits and 3 hits.

### Design rows
| Row | Implemented at | Status |
|---|---|---|
| Failure: bad config value → exit 2 via existing path | `config.py:88` + `:130-133`; `cli.py` ValidationError handler | PASS (`test_invalid_language_env_exit_2`) |
| Failure: bad flag → argparse exit 2 | `cli.py:58` | PASS (`test_invalid_language_flag_is_usage_error`) |
| Threat: closed set validated at entry | `config.py:88`, `cli.py:58` | PASS |
| Threat: `str.format` params not re-parsed | `i18n.py:520-522` | PASS (`test_t_formats_and_does_not_reparse_values`) |
| Threat: autoescape kept; `tr`/`lbl` plain `str` | `render.py:47-49` | PASS (`<b>{x}</b>` escaped in `test_spanish_dossier_labels_and_lang`) |
| Volumes: ~110–130 entries, ~450 extra prompt chars | `i18n.py`; `_SPANISH_RULE` | PASS (prompts < 8000, EC-6) |
| Operability: key supplied | `.env.example:70`, README `:439` | PASS |
| Operability: failure logging | existing `invalid configuration: dossier_language: …` | PASS (stderr asserted) |
| Operability: visibility | `review_graph.py:829`; `<html lang>`; JSON `language` | PASS (caplog test; seen in Level 4 log `… language=es`) |

## Pattern compliance

| Area | Status | Findings |
|---|---|---|
| Naming | PASS | UPPER_CASE module constants and small pure helpers as in `render.py:20` / `review_prompts.py:139`. Catalog key for the default title is `html.title`, not the plan's `title.review` (VD-3) |
| Structure | PASS | Validator mirrors `config.py:122-126`. Flag mirrors `cli.py:55`. Log line mirrors `review_graph.py:815-822`. Render calls keep the `render.py:54-57` shape |
| Example compliance | PASS | Tests use `Settings(_env_file=None, **kw)`, `cli.main([...])` and `_h2` regexes as the plan's examples do. `parametrize` is used in `test_config`/`test_i18n` |

## Acceptance criteria

| # | Criterion | Implemented at | Proven by | Status |
|---|---|---|---|---|
| AC-1 | env `es` (any case/space) → Spanish; unset → English | `config.py:88,130-133` | `test_dossier_language_from_env` (×3), `test_language_from_env_when_no_flag`, `test_dossier_language_defaults_to_english`, `test_language_defaults_to_english` | MET |
| AC-2 | `--language` overrides env; other values exit 2 | `cli.py:58,158` | `test_language_flag_overrides_env`, `test_invalid_language_flag_is_usage_error`, `test_invalid_language_env_exit_2` | MET |
| AC-3 | Prose stages get the Spanish rule; `lang="es"`, Spanish titles and labels | `review_graph.py:267…727`; `render.py:47-59`; templates | `test_spanish_run_prompts_and_dossier`, `test_spanish_dossier_labels_and_lang`, `test_spanish_index_labels_and_lang`; Level 4: `<html lang="es">` in the real es dossier and index | MET |
| AC-4 | Code-written warnings, notes and collection notes in Spanish; no deny-list English label | `i18n.py` catalog; `citations.py:282-297`; `external_evidence.py`; `review_graph.py` | `test_spanish_warnings`, `test_enforce_verdict_note_in_spanish`, `test_search_warnings_in_spanish`, `test_spanish_dossier_has_no_english_labels` (deny-list derived from the catalog: 65 + 33 fragments); Level 4 es warnings and notes in Spanish | MET (see VD-2 for English text outside the plan's list) |
| AC-5 | Queries stay English | `review_prompts.py:148` (no rule); `external_evidence.plan_queries` not wrapped | `test_query_prompt_has_no_language_rule`, `test_spanish_run_prompts_and_dossier`; Level 4 step 5: es queries English ("IDH1 R132 mutation prevalence glioblastoma multiforme cohort") | MET |
| AC-6 | Rule forbids translating copied fields; real es run ≥ 80% verified quotes (≥ en − 1) | `review_prompts.py:_SPANISH_RULE` | `test_spanish_rule_keeps_quotes_and_enums`, `test_spanish_run_prompts_and_dossier`; Level 4 step 4: es **5/5** (100%), en **7/7** (100%) | MET (see VD-5 on the "− 1" wording) |
| AC-7 | JSON keeps English enums and records `language`; old files load as English | `review_models.py:283-284,326-327`; `review_graph.py:599,872` | `test_spanish_json_keeps_english_enums`, `test_old_dossier_and_run_json_without_language_load_as_english`, `test_collection_language_and_note_in_spanish`; Level 4 step 3 (es `dossier.json` verdicts English, `language: es`, `collection.json` `run.language: es`) | MET |
| AC-8 | Default English unchanged | all `en` catalog values copied | Full suite 515/0 with every pre-existing assertion unchanged; `test_enforce_verdict_english_note_unchanged`, `test_english_dossier_unchanged`; normalized diff of full English dossiers and index at HEAD vs now (only `'`→`&#39;`, VD-1, and the additive JSON field) | MET |
| AC-9 | `review started` log has `language=` | `review_graph.py:829` | `test_collection_language_and_note_in_spanish` (caplog); Level 4 log line | MET |
| AC-10 | README and `.env.example` document key and flag | README `:224,359-373,439`; `.env.example:69-70` | Task 10 grep | MET |

## Edge cases

| Edge case | Covering test | Status |
|---|---|---|
| EC-1 invalid env / flag | `test_invalid_language_env_exit_2`, `test_invalid_language_flag_is_usage_error`, `test_dossier_language_rejects_other_values` | MET |
| EC-2 failed Spanish dossier | `test_spanish_dossier_has_no_english_labels` (failed dossier: 7 Spanish headers, no deny-list label) | MET |
| EC-3 placeholder mismatch | `test_placeholders_match_across_languages` | MET |
| EC-4 `<script>` / `{x}` in text | `test_script_in_text_is_escaped`, `test_spanish_dossier_labels_and_lang`, `test_t_formats_and_does_not_reparse_values` | MET |
| EC-5 enum without Spanish label | `test_unknown_label_falls_back_to_value`, `test_every_enum_value_has_a_spanish_label` | MET |
| EC-6 Spanish prompts < 8000 chars | extended `test_system_prompts_short_and_include_data_rule` | MET |
| EC-7 old JSON without `language` | `test_old_dossier_and_run_json_without_language_load_as_english` | MET |
| EC-8 default run unchanged | full suite unchanged + `test_english_run_prompts_say_write_in_english` | MET |

## Validation commands

| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 Syntax & style | `uv run ruff check .` | 0 | PASS | All checks passed |
| 1 Syntax & style | `uv run ruff format --check .` | 1 | PASS (baseline only) | only `ai-tasks/dossier-language/plan.md` = baseline `lint\|format\|…plan.md` |
| 1 Syntax & style | `uv run mypy` | 0 | PASS | 28 source files |
| 2 Unit tests | `uv run pytest -q` | 0 | 515 / 0 / 0 (7 deselected) | baseline 475; 40 new; none removed or skipped |
| 3 Integration | `uv run pytest -m integration tests/integration -q` | 1 | 4 passed / 1 failed / 2 skipped | Firecrawl + SearXNG (Docker) and claude CLI up. Failure `test_review_one_real_paper` at `assert any(f["observation"] …)`: the model reported no figure on pages 6–7. **Pre-existing**: the same test on HEAD code (worktree at 34fbca5) fails the same assert with the same two figure errors. Run twice on the branch, same result both times |
| 4 Manual | README Example 2 (OpenRouter `openrouter/free`, every stage), `04_Parsons_2008_Glioblastoma`, `--language en` / `es`; steps 3–5 | 1 / 1 | PASS for steps 3–5 | Both runs failed at **synthesis**: the free model's output was cut off (`raise INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS`). Spanish also lost one assessment (C3). See the Level 4 note below |
| 4 Manual | step 6 (visual check of synthesis sections) | — | NEEDS HUMAN | see Conclusion |
| 5 Additional | — | — | NOT RUN — none planned | |

Level 4 note: English and Spanish failed at the same stage for the same reason, so the language did not cause the failure.
Spanish output is longer, though, and the Spanish run hit the limit once more (C3), so the extra length may push a small
free model over its output limit sooner. Real-run English UI text found in the Spanish dossier is under VD-2.

Pre-existing failures: `tests/integration/test_review_live.py::test_review_one_real_paper` (worktree-baselined at 34fbca5).
Environment gaps: none.
Tracked files changed by builds and restored: none.

## Performance tests

Performance tests: none required (Load profile: T1–T4 "no" — CLI batch tool, string lookups only).

## Deviations

### VD-1. English sentences with an apostrophe are now emitted as `&#39;`
- **Severity**: JUSTIFIED
- **Planned**: D-9 byte-identical English output.
- **Actual**: "authors' data", "paper's own numbers" and "each paper's external/" moved from literal template text into `tr()`, and autoescape turns `'` into `&#39;`.
- **Reason**: The Threat row requires autoescape, and returning `Markup` to avoid it is forbidden (Task 8 GOTCHA). The browser shows the same text. A normalized diff of full English output at HEAD vs now finds no other change.
- **Impact**: none visible. Only a byte-level comparison of the HTML would notice.
- **Recommendation**: ACCEPTABLE

### VD-2. Some code-written English stays visible in a Spanish dossier (outside the plan's list)
- **Severity**: MINOR
- **Planned**:
  - The catalog covers the data-file status notes (`review_graph.py:432-439`) and the other listed sentences.
  - Out of scope lists check reasons, web/external source notes, code-location fallbacks and `LLMError` text.
- **Actual**: the real es run shows English in two places that are neither in the catalog nor in the out-of-scope list:
  - the `_ingest` file notes `"{n} pages"`, `"documentation; not checked"`, `"paper README"`, `"read only; supplied code is never executed"` and `"not a recognised paper file"` (`review_graph.py:234-254`);
  - the citation-label suffix `" · search snippet"` (`citations.py:205`).
- **Reason**: the plan didn't list them. The implementation follows the plan.
- **Impact**: short English fragments in the Files table and in snippet citation labels of a Spanish dossier. Q-7 is still UNCONFIRMED.
- **Recommendation**: PLAN UPDATE NEEDED. Either add them to the catalog (cheap: `_ingest` has `settings`; `citations` already takes `language` in `enforce_verdict`), or move them to Out of scope explicitly.

### VD-3. Catalog key for the default page title
- **Severity**: MINOR
- **Planned**: `tr("title.review")` in `_base.html`.
- **Actual**: `tr("html.title")` (`_base.html:6`, `i18n.py` `html.title`). It follows the catalog's `html.*` naming that Task 8 asks for.
- **Impact**: none.
- **Recommendation**: ACCEPTABLE

### VD-4. Level 4 ran on a different paper and wrote outside `out/`
- **Severity**: JUSTIFIED
- **Planned**: `Papers/01_Meigs_2008_Type_2_Diabetes`, outputs in `out/lang-*`.
- **Actual**: `04_Parsons_2008_Glioblastoma`, outputs in the session scratchpad.
- **Reason**: `Papers/` holds only `04_Parsons_2008_Glioblastoma`, and `out/` is not gitignored.
- **Recommendation**: ACCEPTABLE. PLAN UPDATE NEEDED for the paper name.

### VD-5. AC-6 "≥ English run − 1" read as a proportion
- **Severity**: MINOR
- **Planned**: es run has ≥ 80% claims with a verified quote "and no fewer than the en run minus 1".
- **Actual**: es 5/5 (100%), en 7/7 (100%). In absolute counts 5 < 7 − 1, but that is because the model extracted 5 claims in the
  es run and 7 in the en run, not because quotes failed. Every Spanish quote verified.
- **Impact**: none on quote fidelity. Read literally, the clause depends on how many claims the model returns.
- **Recommendation**: PLAN UPDATE NEEDED: phrase it as a proportion ("verified share ≥ 80% and ≥ the English share − one claim's worth").

### VD-6. `_search_warnings` language parameter has a default
- **Severity**: JUSTIFIED
- **Planned**: a new parameter `language` (no default stated).
- **Actual**: `language: Language = "en"` (`external_evidence.py:386`). The one caller passes it (`:360`).
- **Reason**: it is a private helper; the default keeps direct test calls short and does not change behaviour.
- **Recommendation**: ACCEPTABLE

## Conclusion

**Validation Result**: PASS
**Required before /review-code**: none. VD-2 and VD-5 are plan wording and scope questions for the user. VD-2 decides whether a Spanish dossier may keep five short file notes and the "search snippet" suffix in English.
**Accepted by the user**: none
**Needs human**:
1. Rerun Level 4 Spanish with a larger output limit so synthesis completes, for example `INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS=16000` (or a paid model) added to README Example 2, plus `--language es`.
2. Open the es `index.html` and dossier. Check that problems, missing information, questions, recommendation and confidence are in Spanish, that badges are coloured with Spanish labels, and that the quotes in blockquotes are the paper's English.

## Re-validation after Fix rounds 1–2 (2026-12-16)

**Base**: 34fbca5 + uncommitted changes · **Overall Status**: PASS

Fix round 1 (VD-2, approved by the user 2026-12-15) and Fix round 2 (CR-1, CR-2, CR-3 from `code-review-report.md`, requested by the user 2026-12-16) only add catalog keys and route display text through them. Tasks, AC and EC traces above still hold; AC-4 now also covers file notes, web purposes and data-check / snippet citation labels.

| Level | Command | Exit | Result |
|---|---|---|---|
| 1 | `uv run ruff check src tests && uv run ruff format --check src tests && uv run mypy src` | 0 | PASS |
| 2 | `uv run pytest -q` | 0 | 520 passed / 0 failed / 7 deselected |
| 3 | `uv run pytest -m integration -q` | 1 | 4 passed / 1 failed / 2 skipped; the failure is `test_review_one_real_paper` at `assert any(f["observation"] …)`, the same pre-existing failure as above (proven on the base in a worktree) |

| Id | Previous deviation | Status | Evidence |
|---|---|---|---|
| VD-2 | Files-table notes and snippet suffix stayed English | FIXED | `test_spanish_run_prompts_and_dossier`, `test_snippet_label_suffix_in_spanish`, `test_unreadable_data_file_note_in_spanish` |
| VD-1, VD-3, VD-4, VD-6 | JUSTIFIED / MINOR | STILL OPEN (no action needed) | — |
| VD-5 | AC-6 wording | STILL OPEN (MINOR, PLAN UPDATE NEEDED) | — |

**Validation Result**: PASS
