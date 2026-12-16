# Execution Report: dossier-language

**Generated**: 2026-12-15T22:45-04:00
**Mode**: Full
**Branch**: feature/investigator — base feature/investigator @ 34fbca5 → HEAD 34fbca5 + uncommitted changes
**Status**: COMPLETE

Prime report used: `ai-tasks/dossier-language/prime-report.md`.

## Baseline (before changes)
- Lint/type: `uv run ruff check .` → exit 0; `uv run ruff format --check .` → 1 file would be reformatted
  (`ai-tasks/dossier-language/plan.md`, a markdown code block; pre-existing, in `baseline.txt`);
  `uv run mypy` → exit 0, 27 source files.
- Tests: `uv run pytest -q` → 475 passed / 0 failed / 7 deselected (integration marker); pre-existing failures: none.
- Environment gaps: none.
- Tracked files changed by builds and restored: none (tree-guard snapshot/restore around every run).
- Working tree before: untracked `.vs/`, `Card.jpg`, `SUBMISSION.md`, `docs/`, `ai-tasks/dossier-language/`
  (unrelated non-code files, left untouched).

## Tasks

| # | Task | Status | Evidence | Task VALIDATE |
|---|---|---|---|---|
| 1 | CREATE `src/investigator/i18n.py` | PASS | `Language`/`LANGUAGES` `i18n.py:16-17`; `t` `:520`, `label` `:525`, `sections` `:530`, `kind_labels` `:535`; no project imports (GOTCHA, module header); English strings copied verbatim incl. “ ” | `uv run pytest tests/unit/test_i18n.py -q ; uv run mypy` → 13 passed, mypy 0 |
| 2 | UPDATE `src/investigator/config.py` | PASS | `dossier_language` `config.py:88`; before-validator `_normalise_language` `:130-133` | `uv run pytest tests/unit/test_config.py -q` → pass (with Task 3: 44 passed) |
| 3 | UPDATE `src/investigator/review_models.py` | PASS | `Dossier.language` `review_models.py:283-284`; `RunInfo.language` `:326-327`, both default `"en"` | `uv run pytest tests/unit/test_review_models.py -q ; uv run mypy` → pass, mypy 0 |
| 4 | UPDATE `src/investigator/review_prompts.py` | PASS | "Write in English." removed from 3 constants; `language_rule` `:138`, `for_language` `:143`; D-5 comment above `EXTERNAL_QUERY_SYSTEM` `:148`; DATA_RULE stays inside each constant (rule appended after) | `uv run pytest tests/unit/test_review_prompts.py -q` → 8 passed |
| 5 | UPDATE `src/investigator/citations.py` | PASS | `enforce_verdict(..., language="en")` `citations.py:262`; notes via `t()` `:282`, `:297`; verdict names via `label()`; returned verdict stays English | `uv run pytest tests/unit/test_citations.py -q` → 27 passed |
| 6 | UPDATE `src/investigator/external_evidence.py` | PASS | `lang = settings.dossier_language` `:342`; `_search_warnings(..., language)` `:381-386`, caller `:360`; source notes untouched (D-10) | `uv run pytest tests/unit/test_external_evidence.py -q` → 36 passed |
| 7 | UPDATE `src/investigator/review_graph.py` (+ `tests/review_fakes.py`) | PASS | `for_language` on claims `:267`, figures `:353`, data `:421`, code `:458`, assess `:492`, synthesis `:550`, collection `:727`; `enforce_verdict(..., lang)` `:525`; `Dossier(language=…)` `:599`; `RunInfo(language=…)` `:872`; log `language=%s` `:829`; query stage not wrapped (GOTCHA, planned in `external_evidence.plan_queries`); "(CR-26)" dropped only in es (`i18n.py` `note.checks_approximate`); `err.user_message` passed untranslated; fake records `systems` | `uv run pytest tests/unit/test_review_graph.py -q` → 43 passed |
| 8 | UPDATE `src/investigator/render.py` and `report_templates/{_base,dossier,index}.html` | PASS | `SECTIONS`/`KIND_LABELS` aliases `render.py`; `_language_vars` `:47-49` returns plain `partial(t)`/`partial(label)` (no `Markup`, GOTCHA); `<html lang="{{ lang }}">` `_base.html:2`; every label → `tr()`, every enum → `lbl()`; CSS classes still from English values | `uv run pytest tests/unit/test_render.py -q` → 17 passed |
| 9 | UPDATE `src/investigator/cli.py` | PASS | `--language` with `choices=LANGUAGES` `cli.py:58`; `model_copy` override `:158` (cached settings untouched) | `uv run pytest tests/unit/test_cli.py -q` → 21 passed |
| 10 | UPDATE `README.md` and `.env.example` | PASS | README options row `:224`, "Example 5: a Spanish dossier" `:359-373`, Configuration row `:439`; `.env.example:69-70` | `grep -n "DOSSIER_LANGUAGE" README.md .env.example ; grep -n -- "--language" README.md` → 3 + 1 hits, 3 hits |

## Files
- Created: `src/investigator/i18n.py`, `tests/unit/test_i18n.py`, `ai-tasks/dossier-language/baseline.txt`, `ai-tasks/dossier-language/execution-report.md`
- Modified: `.env.example`, `README.md`, `src/investigator/citations.py`, `src/investigator/cli.py`, `src/investigator/config.py`, `src/investigator/external_evidence.py`, `src/investigator/render.py`, `src/investigator/report_templates/_base.html`, `src/investigator/report_templates/dossier.html`, `src/investigator/report_templates/index.html`, `src/investigator/review_graph.py`, `src/investigator/review_models.py`, `src/investigator/review_prompts.py`, `tests/review_fakes.py`, `tests/unit/test_citations.py`, `tests/unit/test_cli.py`, `tests/unit/test_config.py`, `tests/unit/test_external_evidence.py`, `tests/unit/test_render.py`, `tests/unit/test_review_graph.py`, `tests/unit/test_review_models.py`, `tests/unit/test_review_prompts.py`
- Unplanned but necessary (JUSTIFIED): none (every file is in the plan's task list).

## Design rows implemented
| Plan row | Implemented at | Note |
|---|---|---|
| Failure: bad config value → exit 2 via existing `ValidationError` path | `config.py:88` Literal + `:130-133`; existing `cli.py` handler | `test_invalid_language_env_exit_2` |
| Failure: bad flag value → argparse usage error exit 2 | `cli.py:58` `choices=LANGUAGES` | `test_invalid_language_flag_is_usage_error` |
| Threat: language is a closed set validated at entry | `config.py:88`, `cli.py:58` | — |
| Threat: params substituted via `str.format`, not re-parsed | `i18n.py:520-522` | `test_t_formats_and_does_not_reparse_values` |
| Threat: output stays autoescaped; `tr`/`lbl` return plain `str` | `render.py:47-49` | `test_spanish_dossier_labels_and_lang` (`<b>{x}</b>` escaped), existing `test_script_in_text_is_escaped` |
| Expected volumes: ~110-130 catalog entries, ~450 extra prompt chars | `i18n.py` (catalog); `review_prompts.py:_SPANISH_RULE` | each wrapped prompt < 8000 chars (EC-6 test) |
| Operability: config key supplied | `.env.example:69-70`, README `:439` | local `.env` unset = English |
| Operability: failure logging | existing `invalid configuration: dossier_language: …` path | — |
| Operability: visibility | `review_graph.py:829` `language=%s`; `<html lang>`; `dossier.json.language`, `collection.json.run.language` | seen in Level 4 log: `… web=True language=es` |

## Tests added
| Test | Covers | Result |
|---|---|---|
| `test_i18n.py::test_every_key_has_both_languages` | AC-3, AC-4 (parity) | PASS |
| `test_i18n.py::test_placeholders_match_across_languages` | EC-3 | PASS |
| `test_i18n.py::test_every_enum_value_has_a_spanish_label` (6 enums; same-in-Spanish exceptions `no`, `neutral`, `web`) | EC-5 | PASS |
| `test_i18n.py::test_english_labels_are_todays_text`, `test_spanish_verdict_labels`, `test_unknown_label_falls_back_to_value`, `test_sections_have_seven_entries_in_both_languages`, `test_t_formats_and_does_not_reparse_values` | AC-8, EC-5, EC-4 | PASS |
| `test_config.py::test_dossier_language_defaults_to_english`, `test_dossier_language_from_env` (×3), `test_dossier_language_rejects_other_values` | AC-1, EC-1 | PASS |
| `test_review_models.py::test_old_dossier_and_run_json_without_language_load_as_english` | AC-7, EC-7 | PASS |
| `test_review_prompts.py` extended `test_system_prompts_short_and_include_data_rule`; `test_spanish_rule_keeps_quotes_and_enums`; `test_english_rule_is_write_in_english`; `test_query_prompt_has_no_language_rule` | AC-3, AC-5, AC-6, EC-6 | PASS |
| `test_citations.py::test_enforce_verdict_note_in_spanish`, `test_enforce_verdict_english_note_unchanged` | AC-4, AC-8 | PASS |
| `test_external_evidence.py::test_search_warnings_in_spanish`, `test_no_web_no_external_warning_in_spanish` | AC-4 | PASS |
| `test_review_graph.py::test_spanish_run_prompts_and_dossier`, `test_english_run_prompts_say_write_in_english`, `test_spanish_warnings`, `test_collection_language_and_note_in_spanish` | AC-3, AC-4, AC-5, AC-6, AC-7, AC-9, EC-8 | PASS |
| `test_render.py::test_spanish_dossier_labels_and_lang`, `test_spanish_dossier_has_no_english_labels`, `test_spanish_index_labels_and_lang`, `test_english_dossier_unchanged`, `test_spanish_json_keeps_english_enums` | AC-3, AC-4, AC-7, AC-8, EC-2, EC-4 | PASS |
| `test_cli.py::test_language_flag_overrides_env`, `test_language_from_env_when_no_flag`, `test_language_defaults_to_english`, `test_invalid_language_flag_is_usage_error`, `test_invalid_language_env_exit_2` | AC-1, AC-2, EC-1 | PASS |

The deny-list in `test_spanish_dossier_has_no_english_labels` / `test_spanish_index_labels_and_lang` is built from the catalog itself
(every English `html.*` fragment ≥ 4 chars that differs in Spanish: 65 dossier, 33 index) plus the plan's explicit list, so a
label added later in English only is caught.

Existing tests changed: only the extension of `test_system_prompts_short_and_include_data_rule` (Task 4 TESTS asks for it; assertions
added, none removed). No existing assertion was changed, loosened, skipped or deleted.

## Validation commands
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ruff check .` | 0 | PASS | All checks passed |
| 1 | `uv run ruff format --check .` | 1 | PASS vs baseline | only `ai-tasks/dossier-language/plan.md` (baseline `lint|format|…plan.md`); 78 code files formatted |
| 1 | `uv run mypy` | 0 | PASS | 28 source files |
| 2 | `uv run pytest -q` | 0 | 515 / 0 / 0 (7 deselected) | 475 baseline + 40 new |
| 3 | `uv run pytest -m integration tests/integration -q` | 1 | 4 passed / 1 failed / 2 skipped | Firecrawl + SearXNG in Docker, claude CLI. Failure `test_review_one_real_paper` (`assert any(f["observation"] …)`: the model found no figure on pages 6–7 of `04_Parsons_2008_Glioblastoma`). **Pre-existing**: rerun against HEAD code (worktree at 34fbca5, `PYTHONPATH` = HEAD `src`, confirmed by import path and missing `language` field) fails the same assertion with the same two figure errors. Not caused by this change. |
| 4 | Real OpenRouter runs, `04_Parsons_2008_Glioblastoma`, `--language en` and `--language es` (README Example 2, key from `OpenRouter.Key`) | 1 / 1 | PASS for the language checks; NEEDS HUMAN for synthesis sections | see Level 4 detail |
| 5 | — | — | NOT RUN | plan lists none |

### Level 4 detail
Output: `C:\Users\IvanPadron\AppData\Local\Temp\claude\s\839862758825\scratchpad\l4\` (outside the repo: `out/` is not gitignored).
`Papers/` holds only `04_Parsons_2008_Glioblastoma`, so that paper replaced the plan's `01_Meigs_2008_Type_2_Diabetes` (deviation 3).

- **Both runs failed at synthesis** with `the local model's answer was cut off; raise INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS` (the
  `openrouter/free` output limit). English: synthesis only. Spanish: synthesis plus one assessment (C3). Exit 1 means
  "a paper failed". Claims, figures, external evidence and assessment completed, so steps 3–5 could be checked.
- Step 3: `<html lang="es">` in the es dossier and es `index.html`, `<html lang="en">` in en. es `dossier.json`: `language: es`,
  verdicts `{Cannot be assessed, Not independently verified, Partially supported}`, all English values; `collection.json`
  `run.language: es`. No enum-validation failure in the es log.
- Step 4 (AC-6): verified claim quotes en **7/7**, es **5/5** (100% both; the es model extracted 5 claims). Quotes are the
  paper's English text, e.g. "Most notably, we found recurrent mutations in the active site of isocitrate dehydrogenase…".
- Step 5 (AC-5): es `external_queries` are English, e.g. "IDH1 R132 mutation prevalence glioblastoma multiforme cohort".
- Spanish prose observed: summary ("El artículo presenta un análisis genómico integrado…"), claims, rationales, a figure
  `shows`, enforcement notes ("Veredicto del modelo “Respaldada” cambiado a “Parcialmente respaldada”…"), warnings ("Hay poco
  texto extraíble…", "17 de 24 fuentes web externas…"), figure error and collection note ("No hay dossieres completos que comparar.").
- Model quirk seen: C5's Spanish rationale quotes the paper in English inline and leaks a `<paper file="paper.pdf"` fragment.
  Rendered escaped. That is model output, not code.
- **NEEDS HUMAN**:
  1. Rerun with `INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS` raised, or a paid model, so synthesis completes.
  2. Then open the es `index.html` and dossier and check that problems, questions, recommendation and confidence are in
     Spanish and badges are coloured.
- Also seen in both runs: `asyncio … _call_connection_lost` / `ConnectionResetError` at shutdown (Windows Proactor, 20 lines
  in the en log). Pre-existing noise, unrelated to the language.

## Deviations from the plan
| # | Planned | Actual | Reason | Recommendation |
|---|---|---|---|---|
| 1 | D-9: English output byte-identical | Identical text; the three English sentences containing `'` ("authors' data", "paper's own numbers", "each paper's external/") are now emitted as `&#39;` | They moved from literal template text into `tr()`, and autoescape (required by the Threat row) escapes `'`. Renders identically; verified by a normalized diff of full English dossiers and index at HEAD vs now (only differences: these entities and the additive `language` JSON field) | ACCEPTABLE |
| 2 | Task 7 lists data-file notes `:432-439` only | Followed as planned; the other file notes in `_ingest` ("read only; supplied code is never executed", "documentation; not checked", "paper README", "{n} pages", …) stay English in a Spanish dossier (seen in Level 4 Files table) | Not in plan scope; not listed in Out of scope either | PLAN UPDATE NEEDED: decide whether `_ingest` file notes join the catalog (cheap: `_ingest` already has `settings`) |
| 3 | Level 4 on `01_Meigs_2008_Type_2_Diabetes`, outputs in `out/lang-*` | `04_Parsons_2008_Glioblastoma` (the only paper in `Papers/`); outputs in the scratchpad | The planned paper is absent; `out/` is not gitignored | ACCEPTABLE |
| 4 | `_search_warnings(..., language)` new parameter | Added with default `"en"` (`external_evidence.py:386`) | Keeps the private helper's direct callers simple; the one caller passes it | ACCEPTABLE |

## Blocked
None.

## Skills applied
- python: type hints on every new public function (`i18n.t/label/sections/kind_labels`, `language_rule`, `for_language`,
  `_language_vars`); `Literal` for the closed language set; no mutable defaults; no new dependencies; no new I/O, network calls
  or shared state (catalog dicts are read-only module constants; `kind_labels` returns a copy); pytest + `parametrize` + `monkeypatch`;
  ruff and mypy clean.

## Next step
Run `/validate dossier-language`. (Do not commit before `/validate` and `/review-code` pass.)

## Fix round 1

**Generated**: 2026-12-15 · **Mode**: Fix · **Source**: `validation-report.md` (PASS) — VD-2, user decision 2026-12-15: "translate the ingest notes too".

| Item | Change | Evidence |
|---|---|---|
| VD-2 Files-table notes stay English | Catalog keys `file.pages`, `file.role_pages`, `file.code_limit`, `file.code_not_run`, `file.documentation`, `file.readme`, `file.unrecognised` (`i18n.py`); `_ingest` writes them with `t(lang, ...)`, the role via `label()` (`review_graph.py:232-255`) | `test_spanish_run_prompts_and_dossier` (new asserts: `paper.pdf` note ends " páginas", code note Spanish); English text unchanged: `test_code_never_executed` passes |
| VD-2 "· search snippet" label suffix | `citation.snippet_suffix` key; `CitationContext.language` (default `"en"`), set from `settings.dossier_language` at `review_graph.py:609`; used at `citations.py:206` | `test_snippet_label_suffix_in_spanish` (new); `test_external_quote_verified_in_text` (English) passes |

Not changed (still English, as README says): PDF error text in the `not_read` note (`str(err)`).

**Plan**: PLAN UPDATE NEEDED — AC-4 should list file notes and the snippet suffix (approved by the user).

| Level | Command | Exit | Result |
|---|---|---|---|
| 1 | `uv run ruff check src tests && uv run ruff format --check src tests && uv run mypy src` | 0 | PASS |
| 2 | `uv run pytest tests/unit -q` | 0 | 516 passed (515 + 1 new) |

Levels 3–4 not re-run: the change touches only label strings, covered by unit tests; English text is byte-identical (same catalog values).

## Fix round 2

**Generated**: 2026-12-16 · **Mode**: Fix · **Source**: `code-review-report.md` (APPROVED) — CR-1, CR-2, CR-3 (MEDIUM), user request 2026-12-16: "fix CR-1 to CR-3 then commit".

| Item | Change | Evidence |
|---|---|---|
| CR-1 unreadable data-file note English | `file.unreadable` key (`i18n.py`); `_data` uses `t(lang, "file.unreadable", reason=err.reason)` (`review_graph.py`); `err.reason` stays English (technical) | `test_unreadable_data_file_note_in_spanish` (new) |
| CR-2 web purposes English | `i18n.web_purpose(language, purpose)` translates at display only (`WebSource.purpose` stays English: prompts use it); exposed as `purpose` in `render._language_vars`; used in `dossier.html` (2 places) and `index.html` | `test_web_purpose_display` (new); `test_spanish_dossier_has_no_english_labels` now renders real purposes and denies the English ones |
| CR-3 "check" / "sheet" in data-check labels | `citation.check`, `citation.sheet` keys; `_data_check` uses `t(ctx.language, ...)` (`citations.py`) | `test_data_check_labels_follow_language[en]` / `[es]` (new) |

Not changed: CR-4…CR-7 (LOW, not requested).

| Level | Command | Exit | Result |
|---|---|---|---|
| 1 | `uv run ruff check src tests && uv run ruff format --check src tests && uv run mypy src` | 0 | PASS |
| 2 | `uv run pytest -q` | 0 | 520 passed (516 + 4 new) |

Level 3 not re-run: the Claude CLI was at its usage limit on 2026-12-16; the change touches only display strings, covered by unit tests.
