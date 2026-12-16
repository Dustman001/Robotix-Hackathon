# Feature: dossier-language

**Plan version**: 1 — 2026-12-09
**Status**: READY
**Repository**: D:\Dev\Investigator — base feature/investigator @ 34fbca5
**Language skills**: python

> Before implementing: re-check the PATTERN references and the plan's assumptions against the
> code. If the plan is wrong in a way that changes the outcome, stop and ask.

## Feature Description

The reviewer writes every dossier in English today. Several prompts hard-code "Write in English.",
and every label in the HTML is English, as are the warnings the code adds. This feature adds one
run-level choice of dossier language, English (default) or Spanish, through
`INVESTIGATOR_DOSSIER_LANGUAGE=en|es` or `--language en|es` on the CLI.

In a Spanish run:
- The model writes its prose in Spanish: summary, claim sentences, rationales, figure and code
  notes, problems, questions and the collection summary.
- Quotes stay character-for-character in the source language, because citation verification
  matches them against the PDF page.
- Search queries stay English.
- Verdict, recommendation and confidence values stay English in the JSON and are translated only
  when the HTML is rendered.
- The HTML labels, the warnings and notes the code writes, and `<html lang>` come from a
  two-language string catalog.

## User Story

As a Spanish-speaking reviewer
I want to get the dossiers and the collection index in Spanish
So that I can read and share the review without translating it, while every citation still
points to the paper's own words

## Problem Statement

Language is hard-coded in three places:
- the prompts: "Write in English." at `review_prompts.py:32`, `:112` and `:121`;
- about 80 label strings in `report_templates/*.html` and `render.py:20-35`;
- about 30 sentences the code writes into the dossier (`review_graph.py`,
  `external_evidence.py`, `citations.py`).

A user who wants a Spanish dossier has no switch. A naive "translate everything" would also
translate quotes, which `citations.verify` would then drop: a translated quote is not on the
page.

## Solution Statement

- **One setting:** `Settings.dossier_language: Literal["en", "es"] = "en"`. The CLI flag
  `--language` overrides it for one run.
- **The language goes where the text is produced:**
  1. **Prompts.** A `language_rule(lang)` is appended to every system prompt whose output reaches
     the dossier as prose. In Spanish it says: write free text in Spanish; never translate
     `quote` or other copied fields; keep the enum values in English.
     The external-query prompt keeps its "Queries: English" rule and gets no language rule.
  2. **Code-written sentences.** A new `i18n.py` catalog holds them: warnings, verdict-change
     notes, data-file status notes and collection notes. Callers use `t(lang, key, **params)`.
  3. **Render.** Templates get `tr` (catalog lookup) and `lbl` (enum value → display label)
     bound to the dossier's language. CSS classes still use the English enum values.
- **Stored language:** `Dossier.language` and `RunInfo.language` record the language, so the
  JSON says which language the prose is in and the renderer needs no other input. Both default to
  `"en"`, so older JSON files still load.

## Feature Metadata

**Feature Type**: Enhancement
**Estimated Complexity**: Medium (wide but shallow: many strings, no new I/O)
**Primary Systems Affected**: `config.py`, `cli.py`, `review_prompts.py`, `review_graph.py`, `external_evidence.py`, `citations.py`, `review_models.py`, `render.py`, `report_templates/*.html`, new `i18n.py`
**Dependencies**: none new. Uses the jinja2 and pydantic / pydantic-settings already pinned in `uv.lock`.

## Scope

### In scope
- Config key `INVESTIGATOR_DOSSIER_LANGUAGE` (`en` | `es`, default `en`, case-insensitive) and CLI flag `--language {en,es}` (overrides the key).
- Language rule in the prose-producing system prompts:
  - Spanish: prose in Spanish, verbatim quotes, English enum values.
  - English: "Write in English.", as today.
- Catalog `i18n.py`:
  - code-written dossier sentences: warnings, verdict-change notes, data-file status notes,
    figure "no figure found" error, "The assessment failed", collection notes;
  - all HTML labels, the seven section titles and the data-kind labels;
  - display labels for the enum values (verdict, recommendation, confidence, yes/no/unclear,
    stance, status values, citation kind, file role).
- `<html lang>` set to the run language in `dossier.html` and `index.html`.
- `Dossier.language` and `RunInfo.language` fields (additive, default `"en"`).
- `language=` in the "review started" log line.
- README (Configuration table, How to run example) and `.env.example`.

### Out of scope (do not implement)
- Languages other than English and Spanish (user decision, 2026-12-09).
- Translating quotes, `reported_text`, `paper_value`, file paths, ids, titles, or search queries. Quotes must match the page, and queries work best in English.
- Translating enum values in `dossier.json` / `collection.json`. They stay English: the JSON is a stable contract.
- Per-item technical diagnostics stay in English. They are shown as muted detail text:
  - data-check `reason` strings and `CheckInvalid` messages (`checks.py`);
  - web and external source notes (`web_context.py`, `external_evidence.py:160-167`, `:299`);
  - code-location fallbacks.
- `LLMError.user_message` text embedded in a warning stays as the provider wrote it. It is already mixed Spanish/English across providers; normalising it is a separate change.
- CLI stdout/stderr messages, log messages, the README's own language.
- Changing `MAX_SUMMARY_WORDS` (150 works for Spanish; the prompt asks for ≤140).
- Auto-detecting the paper's language.

## Assumptions and Open Questions

| # | Assumption / question | Status | Source |
|---|---|---|---|
| Q-1 | Only English and Spanish; English is the default | CONFIRMED by user | "I just want it in english or spanish" (2026-12-09) |
| Q-2 | Quotes stay verbatim in the source language (otherwise `citations.verify` drops them) | CONFIRMED in code (`citations.py:77-99` `_paper` matches the quote on the page) | code |
| Q-3 | Search queries stay English (they search mostly English literature) | CONFIRMED by user (design agreed 2026-12-09) | conversation |
| Q-4 | Enum values stay English internally and are translated at render | CONFIRMED by user (design agreed 2026-12-09) | conversation |
| Q-5 | No resume path reads an old `dossier.json` back into the pipeline, so `Dossier.language` only needs a default for external readers | CONFIRMED in code (no `model_validate_json` in `review_graph.py` / `cli.py`) | grep |
| Q-6 | The models used (Claude, OpenRouter free, gpt-oss) follow "write in Spanish, keep quotes verbatim" reliably enough. Measured in Level 4 by comparing verified claim quotes in en and es runs. | UNCONFIRMED — Level 4 measures it | assumption |
| Q-7 | Technical per-item diagnostics staying English is acceptable for a Spanish dossier | UNCONFIRMED — recommended boundary; easy to extend later | planner |

---

## CONTEXT REFERENCES

### Relevant Codebase Files — READ THESE BEFORE IMPLEMENTING

- `src/investigator/review_prompts.py` (lines 15-136) — Why: every system prompt; "Write in English." at `:32`, `:112`, `:121`; "Queries: English" at `:133`.
- `src/investigator/review_graph.py`:
  - lines 96-110 (`ReviewDeps`, `settings`);
  - 215-230, 296-305, 330-338, 375-385, 420-440, 452-458, 505-525 (warnings, notes, assess);
  - 535-545 (synth call);
  - 580-660 (`review_paper` builds the `Dossier`);
  - 700-740 (collection notes);
  - 812-860 (`run_review`, `RunInfo`, start log).
- `src/investigator/external_evidence.py` (lines 330-425) — Why: warnings in `gather_external` and `_search_warnings`.
- `src/investigator/citations.py` (lines 261-296) — Why: `enforce_verdict` builds the "Model verdict … changed to …" note.
- `src/investigator/render.py` (lines 20-102) — Why: `SECTIONS`, `KIND_LABELS`, `_verdict_class`, template render calls.
- `src/investigator/report_templates/_base.html`, `dossier.html`, `index.html` — Why: every visible label; `lang="en"` at `_base.html:2`.
- `src/investigator/config.py` (lines 1-30, 80-130) — Why: `Settings`, `field_validator` pattern, `log_level`.
- `src/investigator/cli.py` (lines 40-55, 95-100, 140-172) — Why: argparse, `get_settings()`, `_run(...)` call.
- `src/investigator/review_models.py` (lines 19-28, 254-331) — Why: enum Literals; `Dossier`, `RunInfo`.
- `tests/review_fakes.py` (lines 175-200) — Why: `ReviewFakeLLM` records calls (no system prompt yet).
- `tests/unit/test_render.py`, `test_review_prompts.py`, `test_config.py`, `test_cli.py`, `test_citations.py`, `test_review_graph.py`, `test_external_evidence.py` — Why: patterns for the new tests.

### New Files to Create

- `src/investigator/i18n.py` — the language type, the two-language string catalog, enum display labels, `t()`, `label()`, `sections()`, `kind_labels()`.
- `tests/unit/test_i18n.py` — catalog parity and coverage tests.

### Relevant Documentation — READ THESE BEFORE IMPLEMENTING

- [Jinja2 — Autoescaping](https://jinja.palletsprojects.com/en/stable/api/#autoescaping) — for jinja2 as pinned — Why: a plain `str` returned from a global function is escaped by autoescape; a `Markup` would not be (never return `Markup` from `tr`/`lbl`).
- [Python `str.format` — Format String Syntax](https://docs.python.org/3.12/library/string.html#formatstrings) — Why: catalog strings use `{name}` placeholders; literal braces must be doubled; substituted values are not re-parsed (model text with braces is safe).
- [argparse — choices](https://docs.python.org/3.12/library/argparse.html#choices) — Why: `--language` validated by `choices=("en","es")`; invalid → usage error exit 2.

### Patterns to Follow

**Naming**: module-level constants in UPPER_CASE (`render.py:20` `SECTIONS`, `:30` `KIND_LABELS`); small pure helpers as functions (`review_prompts.py:139` `external_query_system(per_claim)`, `:161` `claims_system()`).

**Config fields and validators** (`config.py:86`, `:111-115`):
```python
    log_level: str = "INFO"
    ...
    @field_validator("local_max_output_tokens", mode="before")
    @classmethod
    def _empty_is_none(cls, value: Any) -> Any:
        return None if isinstance(value, str) and not value.strip() else value
```

**CLI flags** (`cli.py:55`): `review.add_argument("--no-web", action="store_true", help="skip Firecrawl web context")`.

**Error handling**: config errors surface as `investigator: invalid configuration: {field}: {msg}` with exit 2 (`cli.py:144-148`). Nothing new to catch: this feature adds no I/O.

**Logging** (`review_graph.py:815-822`):
```python
    logger.info(
        "review started papers=%d provider=%s model=%s stages=%s web=%s",
        len(papers), choice.provider, choice.model, _stage_text(plan), deps.web is not None,
    )
```

**Code-written warning** (`review_graph.py:424`): `work.warnings.append(f"Data checks could not be planned: {err.user_message}")` → becomes `work.warnings.append(t(lang, "warn.data_plan_failed", error=err.user_message))`.

**Template render** (`render.py:54-57`):
```python
    return _env.get_template("dossier.html").render(
        d=dossier, sections=SECTIONS, kind_labels=KIND_LABELS, verdict_class=_verdict_class
    )
```

**Testing**:
- Plain pytest functions and `parametrize`.
- Settings built with `Settings(_env_file=None, **kw)` (`tests/unit/test_review_graph.py:45`).
- CLI driven through `cli.main([...])` (`tests/unit/test_cli.py:59`).
- HTML asserted with regexes (`test_render.py:46-52`, `_h2`).

---

## APPROACH AND DESIGN DECISIONS

**Flow:**
1. **CLI and settings.** `cli.main` reads the settings; if `--language` is given, it replaces
   them with `settings.model_copy(update={"dossier_language": args.language})`. From then on
   `deps.settings.dossier_language` is the run language.
2. **Paper pipeline.** `review_graph` calls `prompts.for_language(SYSTEM, lang)` for each prose
   stage. It writes warnings and notes via `t(lang, ...)` and sets `Dossier.language`.
3. **External evidence.** It writes its warnings via `t(settings.dossier_language, ...)`.
4. **Verdict enforcement.** `citations.enforce_verdict(verdict, kept, language)` builds its note
   with translated verdict names.
5. **Collection.** The collection stage does the same and sets `RunInfo.language`.
6. **Render.** `render.py` binds `tr`/`lbl` to `dossier.language` / `run.language`. The templates
   use `tr("key")`, `lbl(value)` and `lang`.

| Decision | Chosen | Rejected alternatives and why |
|---|---|---|
| D-1 Where the catalog lives | One Python module `i18n.py` with dicts `{key: {"en": ..., "es": ...}}` | gettext `.po/.mo` files — build step, tooling and a runtime dependency for two languages; separate JSON files — loses type checking and import-time parity test simplicity |
| D-2 Enum values | Stay English in models and JSON; `lbl()` translates at render; CSS class still from the English value | Translate the Literal values — breaks `collection.json` consumers, CSS classes, `enforce_verdict` logic and every test; per-language Literals — doubles the model |
| D-3 Model prose language | Append `language_rule(lang)` to prose-stage system prompts | Translate model output afterwards with a second LLM call — doubles cost, and risks translating quotes; ask in user message — system prompt is where every other rule lives |
| D-4 Quotes | Rule states "never translate `quote`, `reported_text`, `paper_value`; copy them as printed"; verification unchanged | Allow translated quotes and verify against a translation — breaks the verbatim-evidence guarantee |
| D-5 Search queries | Stay English: external-query prompt gets no language rule | Queries in Spanish — worse recall on mostly-English literature |
| D-6 Where code-written text is translated | At creation (`t(lang, key, **params)`) | Store keys + params in the dossier and translate at render — changes `warnings: list[str]` contract and every producer for no gain (one language per run) |
| D-7 Language carried in data | `Dossier.language`, `RunInfo.language` (default `"en"`) | Pass language to `render.*` as a separate argument — the JSON would not say which language the prose is in, and re-rendering could mismatch |
| D-8 CLI override mechanism | `settings.model_copy(update=...)` after `get_settings()`; argparse `choices` validates | Set `os.environ` before `get_settings()` — mutates process env and fights the `lru_cache` |
| D-9 English output | Unchanged text for every existing English string (keys' `en` values copied verbatim) | Rewording while moving — would break existing tests and churn output |
| D-10 Boundary of translation | Sentences and labels the reader sees as dossier text; per-item technical diagnostics stay English (Out of scope) | Translate all ~70 code strings incl. `CheckInvalid` and check reasons — these also feed prompts and tests as English; large churn for muted detail text (Q-7) |

**Risks**:
- **The model translates a quote.** `citations.verify` drops it, and the claim shows "Quote could
  not be located".
  - Mitigation: an explicit rule in the prompt, plus Level 4, which compares verified claim quotes
    in the en and es runs (AC-6).
  - Behaviour on failure is safe: an unverifiable quote is dropped, never shown as evidence.
- **The model translates an enum value** (e.g. `"Respaldada"`). Pydantic validation fails, which
  costs a repair or retry, or fails the stage.
  - Mitigation: the rule says "keep the fixed values exactly as listed, in English". Schema-mode
    providers enforce the enum anyway. Level 4 watches for stage failures.
- **An English string is left behind in the Spanish HTML.**
  - Mitigation: a render test runs a Spanish dossier and a Spanish index through a deny-list of
    the English labels (EC-4).
  - The catalog parity test catches keys missing in one language.
- **A placeholder mismatch between en and es** (e.g. `{n}` vs `{count}`) raises `KeyError` at
  runtime. Mitigation: the parity test compares placeholder sets per key (EC-3).
- **System prompt length** on Windows argv (claude CLI ~32k): the rule adds ~450 chars. The
  existing `< 8000` test is extended to the Spanish variants (EC-6).

### Expected volumes

| Dimension | Expected | Peak / worst case | Source |
|---|---|---|---|
| Languages | 2 | 2 | user decision |
| Catalog entries | ~110 (labels + sentences) | ~130 | template + code count |
| Extra prompt chars per call | ~450 | ~450 | rule length |
| Papers per run | 1–10 | ~50 | existing usage |

Small fixed volumes: catalog lookups are dict reads; no new I/O, calls or concurrency.

### Load profile

**Required**: T1 no · T2 no · T3 no · T4 no — CLI batch tool; no endpoint, SQL, shared write or message handler; the feature adds string lookups only.

### Failure and concurrency design

No new external calls, handlers or shared writes. The only new failure modes are:
- a bad config value, rejected at startup with exit 2 through the existing `ValidationError`
  path (`cli.py:144`);
- a bad flag value, rejected by argparse with exit 2.

### Threat considerations

No new trust boundaries:
- The language is a closed set validated at entry (Literal / argparse `choices`).
- Catalog strings are static code.
- Model and paper text substituted into catalog strings goes through `str.format`, which does not
  re-parse the values.
- The rendered output stays autoescaped. `tr` and `lbl` return plain `str`, never `Markup`
  (Task 8 GOTCHA).

---

## DATA, CONTRACT, AND DEPLOYMENT IMPACT

### Database changes
No database changes.

### Contract changes
- **Config key** `INVESTIGATOR_DOSSIER_LANGUAGE`: new, optional, defaults to `en`, so the change
  is backward compatible. Defined in `config.py`; supplied through `.env.example` and the README.
- **CLI** `--language {en,es}`: new and optional, so backward compatible.
- **`dossier.json`**: new field `language`. Additive with a default, so older files validate.
  Enum values are unchanged.
- **`collection.json`**: `run.language` is new and additive. Enum values are unchanged.
- **Function signatures:**
  - `citations.enforce_verdict(verdict, kept, language="en")`: the parameter is optional, so the
    only caller (`review_graph.py:515`) and existing tests keep working.
  - `external_evidence._search_warnings(..., language)`: private; its one caller is updated.
- **Consumers.** No other repo reads these files. Grep shows the consumers are `render.py`, the
  tests and the README only.

### Deploy order and rollback
No ordering constraint; rollback = revert. Dossiers already written in Spanish remain readable.

### Operability
- **Config supplied:** `INVESTIGATOR_DOSSIER_LANGUAGE` is documented in `.env.example`
  (commented, default `en`) and in the README Configuration table (Task 10). The local value is
  unset, which means English.
- **Failure logging:** an invalid value goes through the existing
  `investigator: invalid configuration: dossier_language: …` path (`cli.py:144-148`), exit 2.
  An invalid flag is handled by argparse's usage error. No new error paths.
- **Visibility:** `language=%s` is added to the existing `review started …` INFO log line
  (Task 7). The HTML `lang` attribute and `dossier.json.language` show the language of the output.

---

## STEP-BY-STEP TASKS

### Task 1: CREATE src/investigator/i18n.py

- **IMPLEMENT**:
  - `Language = Literal["en", "es"]`; `LANGUAGES: tuple[Language, ...] = ("en", "es")`.
  - `_TEXT: dict[str, dict[Language, str]]` for keys used by later tasks (each later task adds
    its keys to both languages).
  - `t(language: Language, key: str, **params: object) -> str`: returns
    `_TEXT[key][language].format(**params)`. An unknown key raises `KeyError`, which is a
    programming error caught by the tests.
  - `_LABELS: dict[Language, dict[str, str]]` with display labels for every value of:
    - `Verdict`, `Recommendation`, `Confidence`;
    - `YesNo` ("yes" / "no" / "unclear");
    - `Stance`, `CitationKind`;
    - the `Dossier.status` values ("ok", "failed");
    - `FileStatus.status` and role values;
    - `CheckResult.status` values;
    - `ExternalSource.status` / `origin` values;
    - `WebSource.status` values.

    The `en` labels equal today's displayed text. For values shown with `replace("_", " ")`,
    use that spaced form (e.g. "not run").
  - `label(language, value) -> str`: returns `_LABELS[language].get(value, value)`, so an unknown
    value falls back to itself.
  - `sections(language) -> tuple[str, ...]`: the seven titles. `en` is identical to
    `render.SECTIONS` today; `es`: "1. Resumen", "2. Afirmaciones principales",
    "3. Verificación de la evidencia", "4. Verificación de datos y código",
    "5. Carencias de la publicación", "6. Preguntas para los autores", "7. Recomendación".
  - `kind_labels(language) -> dict[str, str]`: today's `render.KIND_LABELS` for `en`, plus a
    Spanish equivalent.
  - Spanish verdict labels:
    - Supported → "Respaldada"; Partially supported → "Parcialmente respaldada";
    - Not supported → "No respaldada";
    - Not independently verified → "No verificada de forma independiente";
    - Cannot be assessed → "No evaluable".
  - Spanish recommendation labels: Accept → "Aceptar", Minor revision → "Revisión menor",
    Major revision → "Revisión mayor", Reject → "Rechazar".
  - Spanish confidence labels: High / Medium / Low → "Alta" / "Media" / "Baja".
- **PATTERN**: module constants as in `render.py:20-35`; small pure helpers as in `review_prompts.py:139-166`.
- **IMPORTS**: `typing.Literal`, `string.Formatter` (tests only use it; module may not need it). Import the Literal enum types from `review_models` only inside tests, to avoid a cycle (`review_models` must not import `i18n` except for `Language`; keep `i18n` free of project imports).
- **GOTCHA**:
  - `i18n.py` imports nothing from the project, so config, models, prompts and render can all
    import it without a cycle.
  - Catalog strings with literal `{` `}` must double them.
  - Use typographic quotes “ ” exactly as the current English text does (e.g.
    `citations.py:281`), so the English output is byte-identical (D-9).
- **COVERS**: AC-3, AC-4, EC-3, EC-5
- **TESTS** (`tests/unit/test_i18n.py`):
  - `test_every_key_has_both_languages`: every `_TEXT` entry has exactly `{"en", "es"}` with
    non-empty values.
  - `test_placeholders_match_across_languages`: for each key, the `string.Formatter().parse`
    field names are equal in en and es.
  - `test_every_enum_value_has_a_spanish_label`: for each value of `get_args(Verdict)`,
    `Recommendation`, `Confidence`, `YesNo`, `Stance` and `CitationKind`, `label("es", v) != v`.
    Exception: values that are identical in Spanish; list them explicitly in the test if any.
  - `test_english_labels_are_todays_text`: `label("en", "Supported") == "Supported"`;
    `sections("en")` equals the literal tuple of today's seven titles.
  - `test_unknown_label_falls_back_to_value`.
  - `test_sections_have_seven_entries_in_both_languages`.
- **VALIDATE**: `uv run pytest tests/unit/test_i18n.py -q ; uv run mypy`

### Task 2: UPDATE src/investigator/config.py

- **IMPLEMENT**:
  - Add `dossier_language: Language = "en"`, placed near `log_level`, with a one-line comment
    ("dossier-language: en | es").
  - Add a `field_validator("dossier_language", mode="before")` that strips and lower-cases a
    string, so `" ES "` becomes `"es"`.
  - Pydantic's Literal check then rejects any other value. Its message lists the permitted
    literals `'en' or 'es'`.
- **PATTERN**: `config.py:122-126` (`_empty_is_none` before-validator).
- **IMPORTS**: `from investigator.i18n import Language`.
- **GOTCHA**: `env_prefix="INVESTIGATOR_"` → env var `INVESTIGATOR_DOSSIER_LANGUAGE`. `.env` is never edited (hook-enforced); tests use `monkeypatch.setenv` and `Settings(_env_file=None)`.
- **COVERS**: AC-1, AC-2, EC-1
- **TESTS** (`tests/unit/test_config.py`):
  - `test_dossier_language_defaults_to_english`.
  - `test_dossier_language_from_env` (parametrize `"es"`, `" ES "` → `"es"`).
  - `test_dossier_language_rejects_other_values`: `"fr"` raises `ValidationError`, and the
    message mentions `'en'` and `'es'`.
- **VALIDATE**: `uv run pytest tests/unit/test_config.py -q`

### Task 3: UPDATE src/investigator/review_models.py

- **IMPLEMENT**:
  - Add `language: Language = "en"` to `Dossier`, after `warnings`.
  - Add `language: Language = "en"` to `RunInfo`, after `providers`, with a comment like the
    per-stage-providers one at `:320`: defaults keep older files valid.
- **PATTERN**: `review_models.py:320-322` (additive fields with defaults).
- **IMPORTS**: `from investigator.i18n import Language`.
- **GOTCHA**: defaults are required so `dossier.json` / `collection.json` written before this change still validate (contract).
- **COVERS**: AC-7, EC-7
- **TESTS** (`tests/unit/test_review_models.py`): `test_old_dossier_and_run_json_without_language_load_as_english`: `Dossier.model_validate` / `RunInfo.model_validate` on dicts without `language` give `"en"`.
- **VALIDATE**: `uv run pytest tests/unit/test_review_models.py -q ; uv run mypy`

### Task 4: UPDATE src/investigator/review_prompts.py

- **IMPLEMENT**:
  - Remove `"Write in English. "` from `CLAIMS_SYSTEM`, `SYNTH_SYSTEM` and `COLLECTION_SYSTEM`.
  - Add `language_rule(language: Language) -> str`:
    - `en` → `"Write in English."`;
    - `es` → `"Write every free-text field (summaries, claim sentences, rationales, descriptions, notes, problems, questions, explanations, reasons) in Spanish. Never translate text copied from a source: keep 'quote', 'reported_text' and 'paper_value' character-for-character as printed, in the source's language, and keep file paths, ids and figure labels as given. Keep every fixed value exactly as listed above, in English (verdicts, recommendation, confidence, stances, 'yes'/'no'/'unclear', kinds, ops)."`
  - Add `for_language(system: str, language: Language) -> str`, which returns
    `f"{system} {language_rule(language)}"`.
  - Add a comment above `EXTERNAL_QUERY_SYSTEM`: the external-query prompt
    deliberately gets no language rule (queries stay English, D-5).
- **PATTERN**: `review_prompts.py:139-166` (small system-prompt helper functions).
- **IMPORTS**: `from investigator.i18n import Language`.
- **GOTCHA**:
  - The English result must still contain "Write in English." for the three prompts that had it,
    and now the others too. This is harmless and keeps one rule.
  - Keep `DATA_RULE` inside each constant; the new rule is appended after it.
  - Keep each prompt < 8000 chars: the claude CLI passes the system prompt in argv (module
    docstring `:3`).
- **COVERS**: AC-3, AC-5, EC-6
- **TESTS** (`tests/unit/test_review_prompts.py`):
  - Extend `test_system_prompts_short_and_include_data_rule`: every prose system, wrapped with
    `for_language(..., "es")`, is < 8000 chars and still contains `DATA_RULE`.
  - `test_spanish_rule_keeps_quotes_and_enums`: the `es` rule contains "Spanish",
    "character-for-character" and "in English".
  - `test_english_rule_is_write_in_english`.
  - `test_query_prompt_has_no_language_rule`: `external_query_system(2)` contains
    "Queries: English" and not "Spanish".
- **VALIDATE**: `uv run pytest tests/unit/test_review_prompts.py -q`

### Task 5: UPDATE src/investigator/citations.py

- **IMPLEMENT**:
  - `enforce_verdict(verdict, kept, language: Language = "en")`: build the notes with `t()`.
  - Keys:
    - `verdict.snippet_only` ("Model verdict “Supported” changed to “Partially supported”: only
      search snippets support it (the pages could not be read).");
    - `verdict.changed` with `{model}`, `{changed}` and `{reason}`;
    - reasons `verdict.reason.no_external`, `verdict.reason.no_contradiction` and
      `verdict.reason.no_citation`.
  - Verdict names inside the note use `label(language, v)`.
- **PATTERN**: `citations.py:276-296`.
- **IMPORTS**: `from investigator.i18n import Language, label, t`.
- **GOTCHA**:
  - The `en` output must be byte-identical. Existing asserts depend on it:
    `test_render.py:165` and `test_review_graph.py:116` check
    "changed to “Cannot be assessed”".
  - The returned `Verdict` stays the English Literal.
- **COVERS**: AC-4, AC-8
- **TESTS** (`tests/unit/test_citations.py`):
  - `test_enforce_verdict_note_in_spanish`: a "Supported" verdict without external backing gives
    a note containing "“Respaldada”" and "“No verificada de forma independiente”" (or
    "“No evaluable”"), and the returned verdict is the English Literal.
  - `test_enforce_verdict_english_note_unchanged`: the exact current English string.
- **VALIDATE**: `uv run pytest tests/unit/test_citations.py -q`

### Task 6: UPDATE src/investigator/external_evidence.py

- **IMPLEMENT**:
  - Replace the warning sentences at `:343-346`, `:356`, `:368-371`, `:408-424` (and the
    rate-limit outcome sentence just above `:404`) with `t(settings.dossier_language, key, ...)`.
  - Pass `language` into `_search_warnings` as a new parameter from its caller at `:359`.
  - Keys `warn.external.*`.
  - Source `note` strings (`:160-167`, `:299`) stay English (Out of scope, D-10).
- **PATTERN**: `external_evidence.py:343-371`.
- **IMPORTS**: `from investigator.i18n import Language, t`.
- **GOTCHA**: the English text must stay identical (D-9). Run the existing `test_external_evidence.py` assertions unchanged.
- **COVERS**: AC-4
- **TESTS** (`tests/unit/test_external_evidence.py`):
  - `test_search_warnings_in_spanish`: empty searches and an uncovered claim, with
    `language="es"`, give Spanish sentences that contain the counts and claim ids.
  - `test_no_web_no_external_warning_in_spanish`: `gather_external` with `web=None`, no local
    sources and `dossier_language="es"` gives the Spanish warning.
- **VALIDATE**: `uv run pytest tests/unit/test_external_evidence.py -q`

### Task 7: UPDATE src/investigator/review_graph.py (+ tests/review_fakes.py)

- **IMPLEMENT**:
  - **Language variable.** `lang = deps.settings.dossier_language` where needed.
  - **Prose system prompts.** Wrap each one with `prompts.for_language(..., lang)`:
    - `claims_system()` (`:264`), `FIGURE_SYSTEM` (`:350`), `data_system(...)` (`:417`);
    - `CODE_SYSTEM` (`:449`), `ASSESS_SYSTEM` (`:482`), `SYNTH_SYSTEM` (`:540`);
    - `COLLECTION_SYSTEM` (`:715`).
  - **Code-written text → `t(lang, …)`:**
    - warnings `:222`, `:225`, `:227`, `:301`, `:304`, `:335-337`, `:424`, `:456`;
    - figure error `:382`;
    - file notes `:432-439`;
    - assessment error `:512`;
    - collection notes `:708`, `:730`, `:739`.
  - **`enforce_verdict`.** Pass `lang` at `:515`.
  - **Language fields.** Set `Dossier(language=lang, ...)` in `review_paper` (`:584`) and
    `RunInfo(language=deps.settings.dossier_language, ...)` (`:841`).
  - **Start log.** Add `language=%s` to the `review started` log (`:815`).
  - **Fake LLM.** In `tests/review_fakes.py`, `ReviewFakeLLM.generate` also records
    `(schema.__name__, system)` in a new `self.systems` list. This is a test-only change.
- **PATTERN**: `review_graph.py:424` (warning append), `:815-822` (start log).
- **IMPORTS**: `from investigator.i18n import t`.
- **GOTCHA**:
  - The `external_query` stage is planned in `external_evidence.plan_queries`
    (`external_evidence.py:217`) and must NOT be wrapped (D-5).
  - The figure note `"(CR-26)"` at `:437` is an internal id: drop it from the Spanish text only,
    and keep the English text identical.
  - `err.user_message` is passed as a parameter, untranslated (Out of scope).
- **COVERS**: AC-3, AC-4, AC-5, AC-7, AC-9
- **TESTS** (`tests/unit/test_review_graph.py`):
  - `test_spanish_run_prompts_and_dossier`: `_deps(..., dossier_language="es")` with
    `ReviewFakeLLM`. Asserts:
    - every recorded system for the claims, figures, data, code, assess and synthesis schemas
      contains the Spanish rule;
    - the query-plan system does not contain it;
    - `d.language == "es"`;
    - verdicts are English Literals;
    - claim citations are still verified (`c.citation is not None`), because the quotes stayed
      verbatim.
  - `test_spanish_warnings`: with too few claims (the pattern at `:430-435`), the warning is in
    Spanish ("Se identificaron menos de 3 afirmaciones principales" or the catalog's text).
  - `test_collection_language_and_note_in_spanish`: one paper through `run_review` → the
    Spanish "nothing to compare" note, `run.language == "es"`, and the `review started` log line
    has `language=es` (caplog).
  - Existing English tests stay unchanged and must pass (AC-8).
- **VALIDATE**: `uv run pytest tests/unit/test_review_graph.py -q`

### Task 8: UPDATE src/investigator/render.py and report_templates/{_base,dossier,index}.html

- **IMPLEMENT**:
  - **`render.py`.**
    - Keep `SECTIONS = sections("en")` and `KIND_LABELS = kind_labels("en")` as aliases; tests
      import `SECTIONS`.
    - `dossier_html` renders with `lang=dossier.language`,
      `sections=sections(dossier.language)`, `kind_labels=kind_labels(dossier.language)`,
      `tr=partial(t, dossier.language)`, `lbl=partial(label, dossier.language)`.
    - `index_html` does the same with `run.language`.
  - **`_base.html`.** `<html lang="{{ lang }}">`; the default `<title>` uses `tr("title.review")`.
  - **`dossier.html` and `index.html`.** Every literal label, heading, table header, sentence
    and "—"-style fallback text becomes `tr("…")`. Every displayed enum value
    (`v.verdict`, `d.recommendation`, `d.confidence`, `c.stance`, `c.kind`, `x.status`,
    `x.origin`, `f.status`, `f.role`, `r.status`, `row.d.status`, `k` in verdict counts,
    `matches_methods`, `consistent_with_text`, `w.status`) is shown via `lbl(value)`.
    `badge` CSS classes keep `verdict_class(english_value)` / `{{ x.status }}`.
  - **Catalog keys.** Add the label keys `html.*` to `i18n._TEXT`. The `en` values are copied
    character-for-character from the current templates (D-9).
- **PATTERN**: `render.py:54-57`, `:72-79`.
- **IMPORTS**: `functools.partial`; `from investigator.i18n import kind_labels, label, sections, t`.
- **GOTCHA**:
  - Autoescape stays on. `tr`/`lbl` return plain `str`; never wrap them in `Markup` or use
    `|safe`, because catalog params may carry model text (Threat considerations).
  - CSS classes must come from the English value. Otherwise badges lose their colour in Spanish.
  - `StrictUndefined` is on, so every template variable must be passed.
  - The "p." page abbreviation is the same in both languages; it can stay literal.
- **COVERS**: AC-3, AC-4, AC-8, EC-2, EC-4
- **TESTS** (`tests/unit/test_render.py`):
  - `test_spanish_dossier_labels_and_lang`:
    - `_dossier(language="es", verdicts=[... "Supported" ...], recommendation="Minor revision", confidence="High")`
      gives `<html lang="es">`;
    - `_h2(html) == list(sections("es"))`;
    - the badge has class `supported` and text "Respaldada";
    - "Revisión menor" and "Alta" appear.
  - `test_spanish_dossier_has_no_english_labels`: a deny-list (e.g. "Main claims",
    "Evidence check", "External sources", "Data checks (computed by code)", "Missing
    information", "Suggested corrections", "Confidence:", "No claims extracted",
    "Questions for the authors") is absent from a fully populated es dossier and from
    `dossier_html` of a failed es dossier.
  - `test_spanish_index_labels_and_lang`: the es `RunInfo` gives `lang="es"`; none of
    "Collection review", "Papers", "Recommendation", "Run", "Tokens" appears as a header; the
    verdict counts use Spanish labels.
  - `test_english_dossier_unchanged`: the existing tests pass unchanged and `lang="en"` is
    present.
  - `test_spanish_json_keeps_english_enums`: `write_dossier` of an es dossier gives
    `dossier.json` with `"verdict": "Supported"` and `"language": "es"`.
- **VALIDATE**: `uv run pytest tests/unit/test_render.py -q`

### Task 9: UPDATE src/investigator/cli.py

- **IMPLEMENT**:
  - `review.add_argument("--language", choices=LANGUAGES, default=None, help="dossier language: en or es (default: INVESTIGATOR_DOSSIER_LANGUAGE, else en)")`.
  - In `main`, after `get_settings()`: `if args.language: settings = settings.model_copy(update={"dossier_language": args.language})`.
- **PATTERN**: `cli.py:55` (flag), `cli.py:140-149` (settings load).
- **IMPORTS**: `from investigator.i18n import LANGUAGES`.
- **GOTCHA**:
  - `get_settings()` is `lru_cache`d. `model_copy` returns a new object, so the cached settings
    are not mutated.
  - `model_copy` skips validation, so it is safe only because argparse `choices` already
    restricts the value.
- **COVERS**: AC-1, AC-2, EC-1
- **TESTS** (`tests/unit/test_cli.py`):
  - `test_language_flag_overrides_env`: `INVESTIGATOR_DOSSIER_LANGUAGE=en`, then
    `--language es`, with fakes as in `test_review_with_fakes_exit_0_and_writes_index`, writes
    `index.html` containing `lang="es"`.
  - `test_language_from_env_when_no_flag`: the env value `es` alone gives `lang="es"`.
  - `test_invalid_language_flag_is_usage_error`: `--language fr` raises `SystemExit` with
    code 2.
  - `test_invalid_language_env_exit_2`: env `fr` → `main` returns 2 and stderr contains
    "invalid configuration: dossier_language".
- **VALIDATE**: `uv run pytest tests/unit/test_cli.py -q`

### Task 10: UPDATE README.md and .env.example

- **IMPLEMENT**:
  - **README.** Add to the options table: `--language en|es`. Add
    `INVESTIGATOR_DOSSIER_LANGUAGE` (default `en`) to the Configuration table.
  - **README, How to run.** Add a short "Spanish dossier" example:
    `uv run investigator review Papers --out out --language es`.
  - **README, note.** Quotes stay in the paper's language, queries stay English, and the JSON
    keeps English enum values.
  - **`.env.example`.** Add a commented `# INVESTIGATOR_DOSSIER_LANGUAGE=en  # en | es`.
- **PATTERN**: README "Configuration" table rows (e.g. `LOG_LEVEL`); `.env.example` commented-default style.
- **IMPORTS**: none.
- **GOTCHA**: only `.env.example` may be edited, never `.env` (hook-enforced).
- **COVERS**: AC-10
- **TESTS**: none (docs).
- **VALIDATE**: `grep -n "DOSSIER_LANGUAGE" README.md .env.example ; grep -n -- "--language" README.md`

---

## TESTING STRATEGY

### Unit Tests
- pytest + pytest-asyncio (auto), under `tests/unit/`.
- Mocks are at the LLM boundary (`tests/review_fakes.py` `ReviewFakeLLM`, `FakeWeb`); no network.
- New: `tests/unit/test_i18n.py`.
- Extended: `test_config.py`, `test_review_models.py`, `test_review_prompts.py`,
  `test_citations.py`, `test_external_evidence.py`, `test_review_graph.py`, `test_render.py`,
  `test_cli.py`.

### Integration Tests
- No new integration tests: the language does not change any I/O path.
- The real-model behaviour (Spanish prose, verbatim quotes) is checked in Level 4 against a real
  provider (OpenRouter, per the user's earlier choice) and Firecrawl + SearXNG.

### Edge Cases

| # | Edge case | Expected behavior | Test |
|---|---|---|---|
| EC-1 | Invalid language from env (`fr`) or flag (`--language fr`) | env: exit 2 with "invalid configuration: dossier_language"; flag: argparse usage error, exit 2 | `test_invalid_language_env_exit_2`, `test_invalid_language_flag_is_usage_error` (Task 9), `test_dossier_language_rejects_other_values` (Task 2) |
| EC-2 | Spanish dossier for a failed paper (no claims, no recommendation) | Renders with Spanish fallbacks, 7 Spanish section headers, no English labels | `test_spanish_dossier_has_no_english_labels` (Task 8) |
| EC-3 | Catalog key whose es/en placeholders differ | Caught by test, never at runtime | `test_placeholders_match_across_languages` (Task 1) |
| EC-4 | Model/paper text containing `<script>` or `{x}` inside a translated sentence | Escaped in HTML; braces not re-parsed | `test_script_in_text_is_escaped` (existing) + `test_spanish_dossier_labels_and_lang` with a warning carrying `<b>{x}</b>` (Task 8) |
| EC-5 | Enum value with no Spanish label (future Literal value) | Falls back to the English value, no crash | `test_unknown_label_falls_back_to_value` (Task 1); `test_every_enum_value_has_a_spanish_label` flags it |
| EC-6 | Spanish system prompts on the claude CLI argv limit | Each wrapped prompt < 8000 chars | extended `test_system_prompts_short_and_include_data_rule` (Task 4) |
| EC-7 | Older `dossier.json` / `collection.json` without `language` | Validates as `"en"` | `test_old_dossier_and_run_json_without_language_load_as_english` (Task 3) |
| EC-8 | `--language` absent and env unset | English, output identical to today | all existing tests pass unchanged (Tasks 4–8) |

---

## VALIDATION COMMANDS

All commands are non-interactive and were checked at planning time (see "Verified at planning").

### Level 1: Syntax & Style
`uv run ruff check . ; uv run ruff format --check . ; uv run mypy`

### Level 2: Unit Tests
`uv run pytest -q`

### Level 3: Integration Tests
`uv run pytest -m integration tests/integration -q`. This has no new integration tests; run it
for regressions.

Requires:
- `claude` logged in;
- Firecrawl + SearXNG:
  `docker compose -f D:\firecrawl\docker-compose.yaml -f D:\firecrawl\docker-compose.searxng.yaml up -d`.

### Level 4: Manual Validation
Real runs on `Papers/01_Meigs_2008_Type_2_Diabetes` with OpenRouter for every stage. The setup
is README → How to run → Example 2. The key is taken only from `OpenRouter.Key` via
`$(tr -d '\r\n ' < OpenRouter.Key)` and is never printed. Firecrawl + SearXNG must be up.

1. **English run** (bash):
   ```bash
   INVESTIGATOR_LOCAL_API_KEY=$(tr -d '\r\n ' < OpenRouter.Key) <Example 2 env> uv run investigator review Papers --out out/lang-en --language en
   ```
2. **Spanish run:** the same command with `--out out/lang-es --language es`.
3. **Check structure and enums** (expected: `es en`, then English verdicts only):
   ```bash
   grep -o '<html lang="[a-z]*"' out/lang-es/01_Meigs_2008_Type_2_Diabetes/dossier.html out/lang-en/01_Meigs_2008_Type_2_Diabetes/dossier.html
   uv run python -c "import json;d=json.load(open('out/lang-es/01_Meigs_2008_Type_2_Diabetes/dossier.json',encoding='utf-8'));print(d['language'],{v['verdict'] for v in d['verdicts']})"
   ```
4. **Verbatim quotes (AC-6):**
   ```bash
   uv run python -c "import json,sys;[print(p, sum(c['citation'] is not None for c in json.load(open(p,encoding='utf-8'))['claims']), len(json.load(open(p,encoding='utf-8'))['claims'])) for p in sys.argv[1:]]" out/lang-en/01_Meigs_2008_Type_2_Diabetes/dossier.json out/lang-es/01_Meigs_2008_Type_2_Diabetes/dossier.json
   ```
   Expected: the es run has ≥ 80% of claims with a verified quote, and no fewer than the en run
   minus 1.
5. **Queries stay English:** `external_queries` in the es `dossier.json` are English. Eyeball the
   list printed by `uv run python -c "import json;print(json.load(open('out/lang-es/01_Meigs_2008_Type_2_Diabetes/dossier.json',encoding='utf-8'))['external_queries'])"`.
6. **NEEDS HUMAN:** open `out/lang-es/index.html` and the dossier. Check that:
   - the summary, claims, rationales, problems and questions are in Spanish;
   - the quotes in blockquotes are in the paper's English;
   - the badges are coloured and labelled in Spanish;
   - no English UI label is left, apart from the out-of-scope technical notes.

### Level 5: Additional Validation (optional)
none

### Verified at planning
| Command | Exit | Result |
|---|---|---|
| `uv run ruff check .` | 0 | All checks passed |
| `uv run ruff format --check .` | 0 | 73 files already formatted |
| `uv run mypy` | 0 | no issues in 27 source files |
| `uv run pytest -q` | 0 | 475 passed / 0 failed / 7 deselected (integration marker) |

Environment gaps: none. Integration and Level 4 need Firecrawl + SearXNG and the OpenRouter key
(present, gitignored). Not run at planning.
Tracked files changed by the build and restored: none.

---

## ACCEPTANCE CRITERIA

| # | Criterion (Given / When / Then, or a measurable statement) | Tasks | Verified by |
|---|---|---|---|
| AC-1 | Given `INVESTIGATOR_DOSSIER_LANGUAGE=es` (any case/whitespace), when the CLI runs without `--language`, then the run language is Spanish; unset → English | 2, 9 | `test_dossier_language_from_env`, `test_language_from_env_when_no_flag`, `test_dossier_language_defaults_to_english` |
| AC-2 | `--language en\|es` overrides the env value; any other value is rejected with exit 2 | 9 | `test_language_flag_overrides_env`, `test_invalid_language_flag_is_usage_error`, `test_invalid_language_env_exit_2` |
| AC-3 | In a Spanish run, the prose stages get the Spanish rule and the HTML has `lang="es"`, Spanish section titles and Spanish labels: claims, figures, data, code, assess, synthesis and collection | 1, 4, 7, 8 | `test_spanish_run_prompts_and_dossier`, `test_spanish_dossier_labels_and_lang`, `test_spanish_index_labels_and_lang` |
| AC-4 | In a Spanish run, the code-written warnings, verdict-change notes, data-file notes and collection notes are Spanish, and no English UI label from the deny-list remains in the dossier or index HTML | 1, 5, 6, 7, 8 | `test_spanish_warnings`, `test_enforce_verdict_note_in_spanish`, `test_search_warnings_in_spanish`, `test_spanish_dossier_has_no_english_labels` |
| AC-5 | Search queries stay English: the external-query prompt carries no Spanish rule | 4, 7 | `test_query_prompt_has_no_language_rule`, `test_spanish_run_prompts_and_dossier`; Level 4 step 5 |
| AC-6 | Quotes stay verbatim: the Spanish rule forbids translating `quote`/`reported_text`/`paper_value`, and in a real Spanish run ≥ 80% of claims keep a verified quote (≥ English run − 1) | 4, 7 | `test_spanish_rule_keeps_quotes_and_enums`, `test_spanish_run_prompts_and_dossier`; Level 4 step 4 |
| AC-7 | `dossier.json` and `collection.json` keep English enum values and record `language`; files without `language` still load as English | 3, 7, 8 | `test_spanish_json_keeps_english_enums`, `test_old_dossier_and_run_json_without_language_load_as_english`, `test_collection_language_and_note_in_spanish` |
| AC-8 | With the default language, every English string in the dossier, index and notes is unchanged | 4–8 | the existing suite passes unchanged (475 tests), `test_enforce_verdict_english_note_unchanged`, `test_english_dossier_unchanged` |
| AC-9 | The `review started` log line includes `language=` | 7 | `test_collection_language_and_note_in_spanish` (runs `run_review`) asserts with `caplog` |
| AC-10 | README and `.env.example` document `INVESTIGATOR_DOSSIER_LANGUAGE` and `--language` | 10 | Task 10 VALIDATE grep |

---

## PLAN CHANGE LOG

| Version | Date | Change | Reason / source |
|---|---|---|---|
| 1 | 2026-12-09 | Initial plan | — |

## NOTES

- **Spanish wording.** Use neutral Spanish, with "afirmación" for claim, "dictamen" or
  "veredicto" for verdict (pick one and use it consistently) and "fuente independiente".
  Keep accents and the typographic quotes “ ”. All files are UTF-8, and `write_atomic` already
  writes UTF-8.
- **Existing English tests.** These assert English text and must keep passing unchanged:
  - `test_review_graph.py:435` ("Fewer than 3 main claims");
  - `test_render.py:165` and `:183`;
  - `test_review_graph.py:116`.
- **Adjacent issue (not in scope).** `LLMError.user_message` is Spanish for some providers
  (`firecrawl.py`, claude CLI) and English for others (`local_client.py`), so an English dossier
  can already contain Spanish error text. Making it consistent is a separate change.
