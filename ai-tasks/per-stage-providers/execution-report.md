# Execution Report: per-stage-providers

**Generated**: 2026-12-08 22:55
**Mode**: Full
**Branch**: feature/investigator — base main @ 1403f9b → HEAD 1403f9b + uncommitted changes
**Status**: COMPLETE WITH BLOCKERS. The code and the unit-level evidence are complete; Level 3 step 1 and Level 4 steps 2–4 need the user's local LLM server, which was not running (see Blocked).

## Baseline (before changes)
- Lint/format/types: `ruff check .` exit 0, `ruff format --check .` exit 0, `mypy` "no issues in 26 source files" (`baseline.txt`)
- Tests: `pytest -q`: 363 passed, 0 failed, 5 deselected; pre-existing failures: none
- Environment gaps: none
- Tracked files changed by builds and restored: none

## Tasks

| # | Task | Status | Evidence | Task VALIDATE |
|---|---|---|---|---|
| 1 | UPDATE `src/investigator/domain.py` | PASS | `Stage`, `STAGES`, `LOCAL_PROVIDER`, `ChoiceProvider`; `ProviderChoice` frozen, `local` label. GOTCHA: `ProviderName` unchanged, so `local` is not in the priority list | `uv run mypy` → Success |
| 2 | UPDATE `src/investigator/config.py` | PASS | `StageTarget`; `stage_providers` `config.py:54`; `_parse_stages` `:98`; `local_*` fields; `_check_base_url` `:129`. GOTCHA: split on the first `:` only (`partition`) | `pytest tests/unit/test_config.py` → 23 passed |
| 3 | CREATE `src/investigator/llm/local_client.py` | PASS | `max_retries=0` `:88`; `preflight` `:91` (10 s, `:37`); auto→prompt switch `:141-151`; repair `:201` (2,000-char echo); `length` `:217`; connection → retryable `:262` | `pytest tests/unit/test_local_client.py` → 21 passed |
| 4 | UPDATE `src/investigator/llm/factory.py` | PASS | `StagePlan` `:19`, `distinct` `:32`, `resolve_stages` `:59` (figures/images check `:86`), `build_clients` `:134`, local branch in `build_client` | `pytest tests/unit/test_factory.py` → 12 passed |
| 5 | UPDATE `src/investigator/review_models.py` | PASS | `StageProvider`, `ProviderUsage`; `RunInfo.stages`/`providers` default to empty lists, so old `collection.json` still loads | covered by Task 6/8 tests |
| 6 | UPDATE `src/investigator/review_graph.py` | PASS | `ReviewDeps.stage_llms` + `llm_for` `:104`; 8 call sites `:263,349,416,448,481,539,630,714`; `_Tally` `:123` + `_counting` `:152` (each distinct client wrapped once); `run_review(…, plan)`; log `stages=` `:817`, `calls_by_provider=` `:862` | `pytest tests/unit/test_review_graph.py` → 39 passed |
| 7 | UPDATE `src/investigator/cli.py` | PASS | `LLMSetup`/`build_llms` `:83`; pre-flight `:105`; per-client semaphore `:110`; `_close_all` `:89` (one failing close doesn't skip the rest); `ValidationError` → exit 2 `:143` | `pytest tests/unit/test_cli.py` → 15 passed |
| 8 | UPDATE `report_templates/index.html` | PASS | "Default provider" row (label only, no `opus · opus`), "Stages" row (only stages that differ from the default), "Calls by provider" row when more than one provider; autoescape unchanged | `pytest tests/unit/test_render.py` → 12 passed |
| 9 | UPDATE `.env.example`, `README.md` | PASS | per-stage and local blocks; README table rows, the "Using a local model" section, the vision line fixed (README :21) | grep VALIDATE → matches in both files |
| 10 | CREATE `tests/integration/test_local_llm_live.py` | PASS (written); NOT RUN live | skips unless base URL and model are set and `/models` answers within 5 s; timeout 600 s; prints `llm._mode` | server down, see Blocked |

## Files
- Created: `src/investigator/llm/local_client.py`, `tests/unit/test_local_client.py`, `tests/integration/test_local_llm_live.py`, `ai-tasks/per-stage-providers/baseline.txt`, this report
- Modified: `.env.example`, `README.md`, `src/investigator/{cli,config,domain,review_graph,review_models}.py`, `src/investigator/llm/factory.py`, `src/investigator/report_templates/index.html`, `tests/unit/test_{cli,config,factory,render,review_graph}.py`
- Unplanned but necessary (JUSTIFIED): none

## Design rows implemented
| Plan row | Implemented at | Note |
|---|---|---|
| Local pre-flight: 10 s; unreachable/not served → `LLMConfigError` exit 2; 404 → warn and continue | `local_client.py:91-122`, `cli.py:105` | verified live against the stopped server: exit 2 and an empty output folder (Level 4) |
| Local chat completion: `llm_timeout_s`; error mapping; no SDK retries | `local_client.py:226-266`, `:88` | 401→Auth, 404→Config, 429→RateLimit, other 400→`LLMError`, 5xx→retryable, connection→retryable, timeout→`LLMTimeoutError` |
| Prompt-mode repair: bounded by `local_repair_attempts`; `length` → no repair | `local_client.py:169-214`, `:217` | |
| Stage clients of other providers: unchanged; provider-level errors abort | `review_graph.py` (PROVIDER_LEVEL_ERRORS re-raised), test EC-17 | |
| Usage counters: single event loop, no await inside the increment | `review_graph.py:123-150` (`_Tally`), `Usage.add` | |
| Concurrency (D-5): one semaphore per distinct client | `cli.py:106-113` | `test_semaphore_per_client` |
| Threat: paper text goes to `LOCAL_BASE_URL` (user-configured, trusted); key `SecretStr`, never logged | `config.py` `local_api_key: SecretStr`, README caveat | `test_local_api_key_is_secret`; the logs print `base_url` but never the key |
| Operability: keys in `.env.example`/README; log lines `stages=`, `calls_by_provider=`, `local LLM not reachable`, `invalid JSON … attempt=` | listed above | the stage error messages name the env var to fix |

## Tests added
| Test | Covers | Result |
|---|---|---|
| `test_config.py`: `test_stage_providers_default_empty`, `_parsed_with_models`, `_unknown_stage_rejected`, `_unknown_provider_rejected`, `_duplicate_rejected`, `_missing_equals_rejected`, `test_local_base_url_must_be_http`, `test_local_defaults`, `test_local_api_key_is_secret`, `test_blank_local_values_from_env_example_parse` | EC-1–4, EC-18, AC-3 | pass |
| `test_local_client.py` (21 tests) | AC-4, AC-5, EC-7–13, EC-15, EC-16 | pass |
| `test_factory.py`: `test_resolve_stages_empty_maps_nothing`, `_model_override_and_default_model`, `test_stage_on_unconfigured_api_provider_is_config_error`, `test_stage_on_local_without_base_url_is_config_error`, `test_figures_on_local_without_images_is_config_error`, `test_first_error_in_stage_order_is_reported`, `test_distinct_dedupes_same_provider_and_model`, `test_build_client_local` | AC-1, AC-3, AC-4, EC-5, EC-6, EC-14 | pass |
| `test_review_graph.py`: `test_stage_routing_sends_each_stage_to_its_client`, `test_unmapped_stages_use_default_llm`, `test_dossier_llm_calls_counts_all_stage_clients`, `test_run_info_lists_stages_and_provider_usage`, `test_provider_level_error_in_stage_client_aborts` | AC-1, AC-2, AC-8, EC-17 | pass |
| `test_cli.py`: `test_invalid_stage_config_exit_2`, `test_stage_on_unconfigured_provider_exit_2`, `test_figures_on_text_only_local_exit_2`, `test_local_server_unreachable_exit_2`, `test_semaphore_per_client`, `test_all_clients_closed_on_failure` | AC-6, AC-7, EC-2, EC-5–7 | pass |
| `test_render.py`: `test_index_shows_stage_providers_and_usage`, `test_index_single_provider_shows_default_only` | AC-8 | pass |
| `tests/integration/test_local_llm_live.py`: `test_preflight_ok`, `test_small_schema_in_auto_mode` | AC-5, AC-10 | NOT RUN (server down) |

Existing tests changed:
- `test_review_graph.py`: 9 calls pass `PLAN = StagePlan.single(CHOICE)` instead of `CHOICE`, as the plan says (Task 6: "update the 4 test calls to `StagePlan.single(CHOICE)`"; the file actually has 9 call sites).
- `test_cli.py`: the fixture and `test_auth_error_exit_2` monkeypatch `build_llms` returning an `LLMSetup` (Task 7 GOTCHA). The assertions are unchanged.

## Validation commands
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy` | 0 · 0 · 0 | PASS | mypy: 27 source files, no issues |
| 2 | `uv run pytest -q` | 1 | 414 passed / 1 failed / 7 deselected | the failure is `test_quotes.py::test_large_text_is_fast` (0.80 s against a 0.5 s limit). It also fails with this change stashed (`git stash` → same failure), so it's machine timing in code this change doesn't touch: the known flaky test CR-20. It passed at baseline earlier today |
| 3.1 | `INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:1919/v1 INVESTIGATOR_LOCAL_MODEL=gpt-oss-20b uv run pytest -m integration tests/integration/test_local_llm_live.py -q -s` | — | NOT RUN | `curl http://127.0.0.1:1919/v1/models` → connection refused (curl exit 7) |
| 3.2 | `uv run pytest -m integration tests/integration -q` | see below | see below | existing live tests (Claude Code, Firecrawl) |
| 4.1 | misconfiguration via the real CLI | 2 / 2 / 2 | PASS | `bogus=local` → "invalid configuration: stage_providers: … unknown stage 'bogus' … stages: claims, …"; `figures=local` (text-only) → "stage figures needs a model that reads images …"; `queries=local` with the server down → "the local LLM server is not reachable at http://127.0.0.1:1919/v1", output folder empty |
| 4.2 | split run `queries=local` (AC-10) | — | NOT RUN | needs the local server |
| 4.3 | measurement run `claims,queries,data=local` | — | NOT RUN | needs the local server |
| 4.4 | index rows check | — | NEEDS HUMAN | after 4.2: open `review-output-stages/index.html` and check the Default provider, Stages and Calls by provider rows |

## Deviations from the plan
| # | Planned | Actual | Reason | Recommendation |
|---|---|---|---|---|
| 1 | Task 6 says "4 test calls" | 9 `run_review` calls updated | the file has 9 call sites; all needed the new signature | ACCEPTABLE |
| 2 | 19 tests in `test_local_client.py` | 21 | added `test_client_built_with_base_url_and_no_retries` (AC-4) and `test_parse_failure_in_schema_mode_goes_to_repair` (a server that accepts `response_format` but doesn't enforce it) | ACCEPTABLE |
| 3 | `local_max_output_tokens: int \| None` | plus a `mode="before"` validator mapping a blank value to `None` (`config.py:123`) | a `.env` copied from `.env.example` (blank key) otherwise failed with `int_parsing`. Found by a direct check and covered by `test_blank_local_values_from_env_example_parse` | ACCEPTABLE |
| 4 | the `cli.py` test list | added `test_figures_on_text_only_local_exit_2` | the EC-6 exit-2 path through the CLI | ACCEPTABLE |

## Blocked
| Task / command | Error | Tried | Needed to unblock |
|---|---|---|---|
| Level 3.1, Level 4.2–4.4 (AC-10, the live check of AC-5) | `127.0.0.1:1919` refuses connections | probed twice with curl (exit 7) | start the local server (`gpt-oss-20b` on port 1919), then run Level 3.1 and Level 4.2–4.4 (the commands are in the plan) |

## Skills applied
- python: specific exception types with `raise … from err`; `logging` with lazy `%s` args (no key or model text in logs); every network call has a timeout (10 s pre-flight, `llm_timeout_s`); bounded fan-out (a semaphore per client); clients closed in `finally`; no mutable defaults; pytest with fixtures and `monkeypatch`, mocking at the HTTP boundary (a real `AsyncOpenAI` over `MockTransport`).

## Next step
Start the local server and run Level 3.1 and Level 4.2–4.4, then `/validate per-stage-providers`. (Do not commit before `/validate` and `/review-code` pass.)

## Fix round 1

**Generated**: 2026-12-09
**Mode**: Fix (round 1), from `validation-report.md` (FAIL, 2026-12-09)
**Status**: COMPLETE WITH BLOCKERS. VD-3 is fixed; VD-1 needs the user's local server or their acceptance.

| Item | Change | Evidence |
|---|---|---|
| VD-3 (CRITICAL): a truncated or content-filtered reply in schema mode escaped as an unmapped `openai.LengthFinishReasonError` / `ContentFilterFinishReasonError` | `LocalLLM._call` maps `LengthFinishReasonError` → `LLMResponseError(_TRUNCATED)`, counting the call's usage from `err.completion`, logging "output truncated", no repair (`src/investigator/llm/local_client.py:237-240`). `ContentFilterFinishReasonError` → `LLMRefusalError`, call counted (`:241-243`). The truncation message is shared with `_check_finish` (`_TRUNCATED`, `:46`), and the usage recording is factored into `_add_usage` (`:278`) | New tests `test_length_finish_reason_in_schema_mode_is_response_error[auto]` and `[schema]` (1 request, no repair, usage 1 call / 11 input tokens) and `test_content_filter_in_schema_mode_is_refusal`. Before the fix the validation probe showed `openai.LengthFinishReasonError` in both modes; after, `LLMResponseError` in both |
| VD-1 (MAJOR): live AC-10 run on the user's server | not fixable in code | `curl http://127.0.0.1:1919/v1/models` → exit 7 (still down). Needs the server started for Level 4.2–4.3, or the user accepts Level 4.2b (the OpenRouter split run, PASS) |
| VD-4 (MINOR, ACCEPTABLE) | not changed | not FIX REQUIRED |

Files changed in this round: `src/investigator/llm/local_client.py`, `tests/unit/test_local_client.py` (both already in the file list).

| Level | Command | Exit | Result |
|---|---|---|---|
| 1 | `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy` | 0 · 0 · 0 | PASS (27 source files) |
| 2 | `uv run pytest -q` | 0 | 418 passed / 0 failed / 7 deselected (+3 new tests) |
| 3.1 | local live tests against `127.0.0.1:1919` | — | NOT RUN (server down) |
| 3.1b | the same tests against OpenRouter (`openrouter/free`) | 0 | 2 passed (auto mode, `Answer(answer='five', number=5)`, 1 call) |
| 3.2, 4.1, 4.2b | — | — | not re-run: this round changes only `local_client.py` error mapping, which they don't reach (they passed on 2026-12-09 in `/validate`) |

### Next step
Run `/validate per-stage-providers`. (Do not commit before `/validate` and `/review-code` pass.)

## Fix round 2

**Generated**: 2026-12-09
**Mode**: Fix (round 2), from `code-review-report.md` (APPROVED; the user asked to fix the MEDIUM follow-ups)
**Status**: COMPLETE

| Item | Change | Evidence |
|---|---|---|
| CR-1 (MEDIUM): `auto` never left schema mode when the server accepted `response_format` but ignored it | In `auto`, a schema reply that fails validation, or has no parsed output, now switches to prompt mode for the rest of the run and doesn't count against the repair budget, so at least one prompt-mode attempt always follows. `schema` mode keeps repairing with the error (`local_client.py` `generate`, `_switch_to_prompt`) | `test_auto_switches_when_server_ignores_response_format[0]`/`[1]`: 2 generates → requests `[response_format, prompt, prompt]`, mode `prompt`, schema in the system prompt. The existing `test_parse_failure_in_schema_mode_goes_to_repair` still passes |
| CR-2 (MEDIUM): credentials in `INVESTIGATOR_LOCAL_BASE_URL` leaked into errors, logs and output | `_check_base_url` rejects a URL with userinfo and points to `INVESTIGATOR_LOCAL_API_KEY`; the error text doesn't echo the value (`config.py` `_check_base_url`, `urlsplit`) | `test_local_base_url_with_credentials_rejected` (2 URLs). Real CLI with `http://bob:hunter2@…` → exit 2, "local_base_url must not contain credentials", password not printed |
| CR-3 (MEDIUM): pre-flight traceback when `/models` answers 200 with non-API content | The id extraction moved into the `try`. `openai.APIError`/`AttributeError`/`TypeError`/`ValueError` → `LLMConfigError` "did not answer /models like an OpenAI-compatible API; … usually ends in /v1", plus an error log (`local_client.py` `preflight`) | `test_preflight_non_openai_answer_is_config_error` (HTML, unexpected JSON) and `test_preflight_malformed_model_list_is_config_error`. The review probe now gets `LLMConfigError` (was `AttributeError`) |
| CR-4 (MEDIUM): `LOCAL_CONCURRENCY` capped each local model, not the server | All `provider == "local"` choices share one `Semaphore(local_concurrency)`; other clients keep their own `llm_concurrency` semaphore (`cli.py` `_run`). This now matches the README/.env.example wording ("parallel calls to the local server") | `test_local_models_share_one_semaphore` (two local models: the same semaphore object, value 1; the default client has its own, value 5). `test_semaphore_per_client` still passes |
| CR-8 (LOW, same code as CR-1): the mode-switch warning was logged once per in-flight call | `_switch_to_prompt` logs only on the `auto → prompt` transition | `test_mode_switch_warns_once` (3 concurrent first calls → 1 warning, 3 correct results) |
| CR-5, CR-6 (= VD-4), CR-7, CR-9–CR-12 (LOW) | not changed | left as non-blocking follow-ups; not requested |

Files changed in this round (all already in the file list): `src/investigator/llm/local_client.py`, `src/investigator/config.py`, `src/investigator/cli.py`, `tests/unit/test_local_client.py`, `tests/unit/test_config.py`, `tests/unit/test_cli.py`.

| Level | Command | Exit | Result |
|---|---|---|---|
| 1 | `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy` | 0 · 0 · 0 | PASS (73 files formatted; 27 source files) |
| 2 | `uv run pytest -q` | 0 | 427 passed / 0 failed / 7 deselected (+9 tests) |
| 3.1b | `INVESTIGATOR_LOCAL_BASE_URL=https://openrouter.ai/api/v1 INVESTIGATOR_LOCAL_MODEL=openrouter/free INVESTIGATOR_LOCAL_API_KEY=… uv run pytest -m integration tests/integration/test_local_llm_live.py -q` | 0 | 2 passed |
| 4.1 (CR-2) | the CLI with a credentialed base URL | 2 | PASS (message above) |
| 3.2, 4.2b, 4.3b | — | — | not re-run this round. The changes touch error paths, the start-up validator and the local semaphore; the success path they exercised is unchanged |

Deviations from the plan in this round:
- CR-4 changes D-5 from "one semaphore per client" to "per client, but one shared by all local models". This is consistent with the plan's own scope (one local endpoint per run) and its docs. **PLAN UPDATE NEEDED** (D-5 wording).
- CR-1 refines D-6: besides the 400, `auto` now also switches on a 200 whose schema output fails validation. **PLAN UPDATE NEEDED** (D-6 wording).

### Next step
Run `/validate per-stage-providers`, then `/review-code per-stage-providers` (Delta). (Do not commit before both pass.)

## Fix round 3

**Generated**: 2026-12-09
**Mode**: Fix (round 3), from `code-review-report.md` (APPROVED re-review). This round covers the follow-ups the user chose to fix: CR-13 (MEDIUM) and CR-14 to CR-17 (LOW).
**Status**: COMPLETE

| Item | Change | Evidence |
|---|---|---|
| CR-13 (MEDIUM): the schema-mode repair path was untested; a test name was misleading | `test_parse_failure_in_schema_mode_goes_to_repair` renamed to `test_wrong_shape_json_in_auto_mode_repairs_and_keeps_schema_mode`, which now asserts a repair turn and that `auto` keeps `response_format` on the next call. New tests: `test_schema_mode_invalid_reply_goes_to_repair[wrong-shape / free text / empty]` (one `response_format` request, then a repair turn; mode stays `schema`), `test_schema_mode_invalid_reply_without_repairs_fails`, and `test_empty_reply_in_auto_mode_repairs_and_keeps_schema_mode` (`parsed is None`) | all pass |
| CR-14 (LOW): one wrong-shape reply in `auto` turned off constrained decoding for the run | `auto` switches to prompt mode only when the reply is not JSON at all: a `json_invalid` validation error, or free text with `parsed is None`. JSON of the wrong shape, or an empty reply, is repaired and constrained decoding is kept (`local_client.py` `generate`, `_is_json_invalid`, `_is_json_object`). CR-1 still holds | `test_wrong_shape_json_in_auto_mode_repairs_and_keeps_schema_mode`, `test_empty_reply_…`, `test_auto_switches_when_server_ignores_response_format[0/1]` (free text → switch). Review probe: mode after wrong-type JSON is `auto` (was `prompt`) |
| CR-15 (LOW): `content_filter` in prompt mode spent repair attempts | `_check_finish` raises `LLMRefusalError` on `finish_reason == "content_filter"` | `test_content_filter_in_prompt_mode_is_refusal_without_repair` (1 request with `repair_attempts=3`). Review probe → `LLMRefusalError` |
| CR-16 (LOW): a base URL with a query string or fragment was accepted | `_check_base_url` also rejects `query` and `fragment`; the message says "scheme://host[:port]/path with no credentials, query or fragment; put the key in INVESTIGATOR_LOCAL_API_KEY" and doesn't echo the value (`config.py`) | `test_local_base_url_with_credentials_rejected` now has 4 cases (userinfo ×2, `?api_key=`, `#tok=`) and asserts no secret appears in the message. Real CLI with `?api_key=SECRET` → exit 2, secret not printed |
| CR-17 (LOW): the docs described `LLM_CONCURRENCY` as a global limit | README row: "Parallel LLM calls per (provider, model): each mapped stage provider gets its own limit; local models share `INVESTIGATOR_LOCAL_CONCURRENCY`". `.env.example` gets a comment line above `INVESTIGATOR_LLM_CONCURRENCY` | `README.md:108`, `.env.example:17` |
| CR-5, CR-6 (= VD-4), CR-7, CR-9 to CR-12, CR-18 (LOW) | not changed | not requested |

Files changed in this round (all already in the file list): `src/investigator/llm/local_client.py`, `src/investigator/config.py`, `README.md`, `.env.example`, `tests/unit/test_local_client.py`, `tests/unit/test_config.py`.

Existing test changed: `test_parse_failure_in_schema_mode_goes_to_repair` was renamed and strengthened, with more assertions and none removed. The review (CR-13) found its name didn't match the path it exercises.

| Level | Command | Exit | Result |
|---|---|---|---|
| 1 | `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy` | 0 · 0 · 0 | PASS |
| 2 | `uv run pytest -q` | 0 | 435 passed / 0 failed / 7 deselected (+8) |
| 3.1b | local live tests against OpenRouter `openrouter/free` | 0 | 2 passed (auto mode, `Answer(answer='five', number=5)`, 1 call) |
| 4.1 (CR-16) | CLI with `INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:9/v1?api_key=SECRET` | 2 | PASS: config message, secret not printed |
| 3.2, 4.2b, 4.3b | — | — | not re-run: this round changes error and repair branches, the URL validator and docs, not the success path (4.2b passed after Fix round 2) |

Deviations: CR-14 narrows VD-6. `auto` switches to prompt mode on a reply that isn't JSON, not on any validation failure. It still needs the D-6 plan update recorded under VD-6.

### Next step
`/validate per-stage-providers`, then `/review-code per-stage-providers`. (Do not commit before both pass.)

## Fix round 4

**Generated**: 2026-12-09
**Mode**: Fix (round 4), from `code-review-report.md` (APPROVED re-review). This round covers its recommended follow-ups CR-19 and CR-20 (MEDIUM).
**Status**: COMPLETE

| Item | Change | Evidence |
|---|---|---|
| CR-19 (MEDIUM): a malformed 200 escaped as `IndexError`/`TypeError`/`AttributeError`; in `summarize` it crashed the run | `_call` now maps `openai.APIResponseValidationError`, `TypeError` and `AttributeError` from the SDK call to `LLMResponseError("the local LLM server returned a reply without a completion")`. It also checks a successful reply for a non-empty `choices` with a `message`. It logs a warning (exception type only) and counts the call (`local_client.py` `_call`, `_NO_COMPLETION`) | `test_malformed_200_is_response_error[empty-choices / error-body / html × auto / schema / prompt]` (9 cases, 1 call counted each). Review probe: all four cases → `LLMResponseError` (was `ESCAPES IndexError/TypeError`) |
| CR-20 (MEDIUM): `auto` never fell back on a server that forces plain JSON mode | In `auto`, wrong-shape JSON replies are counted (`_schema_miss`). The 2nd in a row (`SCHEMA_MISSES_BEFORE_SWITCH = 2`) with no schema-path success between switches to prompt mode, and that request is redone in prompt mode without charging the repair budget. A parsed success resets the count. The first miss is still repaired (CR-14 kept). Empty replies are repaired and not counted. `schema` mode never switches | `test_auto_switches_after_repeated_wrong_shape_json[0/1]`: requests 2–4 succeed, `response_format` sent only twice. With 0 repairs only the first request fails (was every request). `test_one_wrong_shape_slip_between_successes_never_switches`, `test_schema_mode_never_switches_on_repeated_wrong_shape`. Review probe: mode `prompt`, `rf-calls 2` (was `auto`, every call) |
| CR-25 (LOW, in part) | The module docstring now describes all three switch triggers | `local_client.py:3-9` |
| CR-5, CR-6, CR-7, CR-9 to CR-12, CR-18, CR-21 to CR-24, rest of CR-25 (LOW) | not changed | not in this round's scope |

Files changed in this round (all already in the file list): `src/investigator/llm/local_client.py`, `tests/unit/test_local_client.py`.

Existing tests changed: none. Each new test asserts the behaviour the finding asks for, not what the implementation happens to output.

| Level | Command | Exit | Result |
|---|---|---|---|
| 1 | `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy` | 0 · 0 · 0 | PASS |
| 2 | `uv run pytest -q` | 0 | 448 passed / 0 failed / 7 deselected (+13) |
| 3.1b | local live tests against OpenRouter `openrouter/free` | 0 | 2 passed (auto, `Answer(answer='odd', number=5)`, 1 call) |
| 3.2, 4.x | — | — | not re-run: the success path is unchanged; the change touches error mapping and the auto-mode miss counter only |

Deviations: CR-20 adds a third auto-switch trigger ("JSON that ignores the schema twice in a row") to the VD-6 departure from D-6. It is part of the same pending D-6 plan update.

### Next step
`/validate per-stage-providers`, then `/review-code per-stage-providers`. (Do not commit before both pass.)

## Fix round 5

**Generated**: 2026-12-09
**Mode**: Fix (round 5). The user ran `/execute` after the APPROVED review recommended one more round for CR-19 (rest) and CR-26. Nothing was blocking; the other LOW findings stay open as follow-ups.
**Branch**: feature/investigator, base main @ 1403f9b → HEAD 1403f9b + uncommitted changes
**Status**: COMPLETE

| Item | Change | Evidence |
|---|---|---|
| CR-19 (rest): a 200 whose body isn't JSON escaped as `JSONDecodeError` and switched `auto` to prompt mode | `_call`'s `except ValueError` counts the call, then `_is_malformed` (`local_client.py:76`) maps a `JSONDecodeError`, or a root-level pydantic `json_type` error (content that isn't text), to `LLMResponseError(_NO_COMPLETION)` (`:326`). Schema failures still go to `generate()`. `_is_json_invalid` no longer treats `JSONDecodeError` as json-invalid (`:73`), because one can't reach it now. | `test_malformed_200_is_response_error[truncated-json-*]` and `[content-int-*]`: 6 failed before the fix, pass after. Each case also asserts that the mode is unchanged. Probe `p9f.py`: all three modes now give `LLMResponseError` (it escaped before). |
| CR-19 (rest): a non-list `choices`, a string `message` or an integer `content` escaped as `KeyError` / `AttributeError` | `_has_completion` (`:102`) requires a non-empty list of choices whose first has a message with `str` or `None` content; `_call` checks it after every success (`:377`) | `[choices-not-list-prompt]`, `[message-str-prompt]` and `[content-int-prompt]` failed before the fix and pass after |
| CR-26: requests in flight when the switch fires were charged a repair | `_schema_miss` returns True once the mode is `prompt` (`:247`), so the reply retries fresh in prompt mode | `test_requests_in_flight_at_the_switch_are_not_charged_a_repair[0]` (before: 3 failures, expected 1) and `[1]` (before: 3 prompt-mode requests carried repair turns, expected 1). Both pass after. Probe `probe_b.py` at concurrency 4 with 0 repairs: `fails=3` before, `fails=1` after. |

Not addressed (LOW, left as follow-ups per the review): CR-27, CR-28, CR-25, CR-5, CR-6, CR-7, CR-9, CR-10, CR-11, CR-12, CR-18, CR-21, CR-22, CR-23, CR-24. CR-27's broad `TypeError`/`AttributeError` catch is unchanged: `parse()` trips on error bodies inside the SDK, so it is still needed.

Files: `src/investigator/llm/local_client.py` and `tests/unit/test_local_client.py`, both already in the file list. No new files.

Tests changed: `test_malformed_200_is_response_error` gained 4 response shapes (12 cases), a mode-unchanged assertion, and a `filterwarnings` for pydantic's serializer warning on the deliberate integer-content input. No case was removed or loosened.

### Validation commands
| Level | Command | Exit | Result |
|---|---|---|---|
| 1 | `uv run python -m compileall -q src` · `uv run ruff check src tests` · `uv run ruff format --check src tests` · `uv run mypy src` | 0 · 0 · 0 · 0 | PASS |
| 2 | `uv run pytest -q` | 0 | 462 passed, 0 failed, 7 deselected (integration) |
| 3 | `INVESTIGATOR_LOCAL_BASE_URL=https://openrouter.ai/api/v1 INVESTIGATOR_LOCAL_MODEL=openrouter/free INVESTIGATOR_LOCAL_API_KEY=… uv run pytest -m integration tests/integration/test_local_llm_live.py -q` | 0 | 2 passed. OpenRouter stands in for the user's server, which is still down (`127.0.0.1:1919` → curl 000). |

### Next step
`/validate per-stage-providers`, then `/review-code per-stage-providers`. (Do not commit before both pass.)

## Fix round 6

**Generated**: 2026-12-09
**Mode**: Fix (round 6). The user ran `/execute` after the APPROVED review offered the CR-19 UTF-8 fix or a catch-all at the `generate()` boundary. This round does both, plus the three small LOW findings of the same kind (CR-26 remainder, CR-29, CR-30) and CR-5, which the reviewers re-proved.
**Branch**: feature/investigator, base main @ 1403f9b → HEAD 1403f9b + uncommitted changes
**Status**: COMPLETE

| Item | Change | Evidence |
|---|---|---|
| CR-19 (MEDIUM): a body that isn't valid UTF-8 escaped as `UnicodeDecodeError` | `_is_malformed` (`local_client.py:76`) is inverted: any `ValueError` that isn't a pydantic `ValidationError` is a broken reply, because `parse()` reports schema failures only as `ValidationError` | `test_malformed_200_is_response_error[truncated-utf8-*]` failed before the fix and passes after. Probes `rb_probe.py` `bad-utf8` and `rA6b.py` `cut-mid-utf8` → `LLMResponseError`, 1 call, mode unchanged (before: escaped after a repair call) |
| CR-29 (LOW): deep nesting escaped as `RecursionError`, uncounted | `RecursionError` added to the malformed-reply tuple (`:365`) | `[deep-nesting-*]` failed before and passes after; probe: `LLMResponseError`, calls=1 |
| CR-30 (LOW): a non-numeric `usage` escaped as `TypeError` | `_tokens` (`:102`) keeps only real `int` counts; `_add_usage` uses it | `test_non_numeric_usage_is_ignored[auto/schema/prompt]` failed before and passes after: the answer is returned, `calls=1`, no tokens recorded |
| CR-5 (LOW): `_NoConstrainedDecoding` escaped from a prompt-mode 400 | Raised only when the request sent `response_format` (`:386`); otherwise the normal 400 `LLMError` | `test_400_naming_json_schema_in_prompt_mode_is_llm_error[auto/prompt]` failed before and passes after; probe: `LLMError (400)` in auto and prompt; schema still `LLMConfigError` |
| CR-26 remainder (LOW): a blank in-flight reply after a switch was charged a repair | `_generate` checks `_switched_meanwhile()` (`:261`) before the blank test and redoes the request fresh in prompt mode. The check is a method because mypy narrows `_mode` across the `await` | `test_blank_reply_in_flight_at_the_switch_is_not_charged_a_repair` failed before and passes after; probe `blank-after-switch repairs=0` → `['Answer', 'Answer']` (before: `LLMResponseError`) |
| Safety net (review suggestion; addresses CR-27's visibility concern) | `generate` (`:189`) wraps `_generate`. `LLMError` passes through; any other exception is logged at ERROR with its type (traceback at DEBUG, since messages can quote the reply) and raised as `LLMResponseError("unexpected error in the local LLM client (<type>)")` | `test_unexpected_error_becomes_response_error_and_is_logged` failed before and passes after |

Not addressed (LOW follow-ups): CR-27's broad `TypeError`/`AttributeError` catch in `_call` is unchanged, because the SDK still trips on error bodies inside `parse()`. The safety net now logs anything that escapes at ERROR. Also not addressed: CR-28 (README), CR-25, CR-6, CR-7, CR-9, CR-10, CR-11, CR-12, CR-18, CR-21, CR-22, CR-23, CR-24.

Files: `src/investigator/llm/local_client.py` and `tests/unit/test_local_client.py`, both already in the file list. No new files.

Tests changed: `test_malformed_200_is_response_error` gained 2 response shapes (6 cases). The other 7 test cases are new. One `filterwarnings` silences pydantic's serializer warning on the deliberate non-numeric usage. No case was removed or loosened.

### Validation commands
| Level | Command | Exit | Result |
|---|---|---|---|
| 1 | `uv run python -m compileall -q src` · `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy` | 0 · 0 · 0 · 0 | PASS. The first run had 1 ruff SIM117 and 1 mypy comparison-overlap, both fixed |
| 2 | `uv run pytest -q` | 0 | 475 passed, 0 failed, 7 deselected (integration) |
| 3 | `INVESTIGATOR_LOCAL_BASE_URL=https://openrouter.ai/api/v1 INVESTIGATOR_LOCAL_MODEL=openrouter/free INVESTIGATOR_LOCAL_API_KEY=… uv run pytest -m integration tests/integration/test_local_llm_live.py -q` | 0 | 2 passed. OpenRouter stands in for the user's server, which is still down |

### Next step
`/validate per-stage-providers`, then `/review-code per-stage-providers`. (Do not commit before both pass.)
