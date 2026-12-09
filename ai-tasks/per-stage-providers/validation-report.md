# Validation Report: per-stage-providers

**Generated**: 2026-12-09, re-run after `/execute` Fix round 6 (CR-19 UTF-8, CR-5, CR-26 remainder, CR-29, CR-30, a `generate()` safety net). Changed since the last run: `local_client.py` and `test_local_client.py` (both already in the file list; no new files; git shows the same 22 paths). Levels 1–3 were re-run; every other trace is carried over
**Validated against**: `ai-tasks/per-stage-providers/plan.md` (version 1)
**Base**: origin/main @ 1403f9b → HEAD 1403f9b + uncommitted changes
**Baseline**: `baseline.txt` @ 1403f9b (matches the merge-base)
**Overall Status**: PASS

## Summary

| Category | Pass | Partial / Untested | Fail / Missing | Not run | Total |
|---|---|---|---|---|---|
| Tasks | 10 | 0 | 0 | 0 | 10 |
| Acceptance criteria | 10 (AC-10 on a substitute endpoint) | 0 | 0 | 0 | 10 |
| Edge cases | 18 | 0 | 0 | 0 | 18 |
| Validation commands | 8 (1, 2, 3.1b and 3.2 re-run after Fix round 6; 4.1 from Fix round 3; 4.2b, 4.3b, 4.4 text carried over) | 0 | 0 | 1 (L3.1/L4.2/L4.3 on the user's own server; replaced by OpenRouter at the user's direction) | 9 |

Deviations open: 0 CRITICAL, 0 MAJOR, 1 MINOR (VD-4), 4 JUSTIFIED (VD-2, VD-5, VD-6, VD-7; VD-5 and VD-6 need a plan update). VD-3 and VD-1 are FIXED. Fix round 3 narrowed VD-6 and added one JUSTIFIED departure (VD-7). Fix round 4 added a third auto-switch trigger to VD-6 (CR-20) and the malformed-reply mapping (CR-19, within Task 3's error mapping). Fix round 5 extended that mapping to undecodable bodies and odd shapes (CR-19) and stopped charging in-flight requests a repair after the switch (CR-26, within VD-6); no new deviation. Fix round 6 closed the remaining escape routes (invalid UTF-8, deep nesting, non-numeric usage, a prompt-mode 400 naming `json_schema`) and added a `generate()` boundary that turns any non-`LLMError` into `LLMResponseError` with an ERROR log, recorded under VD-7.

## File reconciliation

| File | Bucket | Plan task | Note |
|---|---|---|---|
| `src/investigator/domain.py` | planned & changed | 1 | |
| `src/investigator/config.py` | planned & changed | 2 | |
| `src/investigator/llm/local_client.py` (new) | planned & changed | 3 | |
| `src/investigator/llm/factory.py` | planned & changed | 4 | |
| `src/investigator/review_models.py` | planned & changed | 5 | |
| `src/investigator/review_graph.py` | planned & changed | 6 | |
| `src/investigator/cli.py` | planned & changed | 7 | |
| `src/investigator/report_templates/index.html` | planned & changed | 8 | |
| `.env.example`, `README.md` | planned & changed | 9 | |
| `tests/integration/test_local_llm_live.py` (new) | planned & changed | 10 | |
| `tests/unit/test_{config,local_client,factory,review_graph,cli,render}.py` | planned & changed | 2, 3, 4, 6, 7, 8 | |
| `ai-tasks/per-stage-providers/*` | workflow artifacts | — | |
| `.gitignore` | changed, not planned | — | JUSTIFIED: the user added `*.Key` so that `OpenRouter.Key` (their API key file) is ignored (`git check-ignore -v` → `.gitignore:12:*.Key`) |

The execution report's file list matches git. Nothing was claimed that git doesn't show.

## Task compliance

| # | Task | Status | Evidence |
|---|---|---|---|
| 1 | UPDATE `domain.py` | PASS | `Stage`/`STAGES` in plan order, `LOCAL_PROVIDER`, `ChoiceProvider`; `ProviderChoice` frozen with the "Local (OpenAI-compatible)" label. GOTCHA: `ProviderName` is unchanged. VALIDATE: `uv run mypy` → exit 0 |
| 2 | UPDATE `config.py` | PASS | All 9 fields with the planned bounds. `StageTarget` frozen. `_parse_stages` splits on `,`, the first `=` and the first `:` (`partition`). Its errors cover an unknown stage or provider, a duplicate, and a missing `=`. `_check_base_url` requires http(s) and strips the trailing `/`. GOTCHA: `NoDecode` is used; `cli.main` catches `ValidationError` |
| 3 | CREATE `local_client.py` | PASS | Constructor (`max_retries=0`, key placeholder `"local"`), pre-flight (10 s; 404 → warn; unreachable, model missing or status error → `LLMConfigError`), auto→prompt switch only on a 400 naming `response_format`/`json_schema`, prompt mode with the schema in the system prompt, `_extract_json`, repair bounded by `repair_attempts` with a 2,000-char error echo, usage counted on every call, and the error mapping as planned. Truncation and content-filter replies in schema mode are mapped (`local_client.py:237-243`; VD-3 fixed). The repair turn after an SDK parse failure sends an empty assistant message (VD-4) |
| 4 | UPDATE `factory.py` | PASS | `StagePlan` (`single`, `choice_for`, `distinct`), `resolve_stages` validating in `STAGES` order (local base URL or model missing, figures on a text-only model, API key or model missing), the local branch in `build_client`, `build_clients` |
| 5 | UPDATE `review_models.py` | PASS | `StageProvider`, `ProviderUsage`; `RunInfo.stages`/`providers` default to `[]` |
| 6 | UPDATE `review_graph.py` | PASS | `ReviewDeps.stage_llms` + `llm_for`; all 8 call sites routed; `_Tally` shared and each distinct client wrapped once (`_counting`); `run_review(…, plan)`; the log has `stages=` and `calls_by_provider=`; `PROVIDER_LEVEL_ERRORS` still re-raised |
| 7 | UPDATE `cli.py` | PASS | `LLMSetup`/`build_llms`; pre-flight before the graph; a `LimitedLLM` semaphore per client (`local_concurrency` for local); `_close_all` in `finally` (one failing close doesn't skip the rest); `ValidationError` → exit 2 |
| 8 | UPDATE `index.html` | PASS | "Default provider" shows the label only; "Stages" lists the stages that differ from the default; "Calls by provider" appears when there is more than one provider; autoescape unchanged |
| 9 | UPDATE `.env.example`, `README.md` | PASS | The Task 9 VALIDATE grep matches in both files |
| 10 | CREATE `test_local_llm_live.py` | PASS | Skips unless configured and answering; 600 s timeout; prints `llm._mode`. Ran live against OpenRouter (Level 3.1b) |

**Design rows**: the pre-flight, chat-completion, repair, other-provider, usage-counter, concurrency (D-5), threat (`SecretStr` key, never logged) and operability rows (keys in `.env.example`/README; the log lines `stages=`, `calls_by_provider=`, "not reachable", "invalid JSON … attempt=", "output truncated", the mode-switch warning) are all implemented. One exception: the "Local chat completion" row's truncation handling, which the schema path breaks (VD-3).

## Pattern compliance

| Area | Status | Findings |
|---|---|---|
| Naming | PASS | `LocalLLM` with `name`/`model`/`usage`/`generate`/`aclose`, as in `openai_client.py`; settings keys snake_case with the `INVESTIGATOR_` prefix |
| Structure | PASS | Error mapping mirrors `openai_client.py:60-82` (`raise … from err`); the comma list mirrors `_parse_priority`; logging is lazy `%s` `key=value` with no prompt text or key |
| Example compliance | PASS | Tests use the planned patterns: `Settings(_env_file=None)`, a real `AsyncOpenAI` over `MockTransport`, `ReviewFakeLLM`, and a monkeypatched `cli.build_llms` |

## Acceptance criteria

| # | Criterion | Implemented at | Proven by | Status |
|---|---|---|---|---|
| AC-1 | No mapping → behaviour unchanged | `factory.resolve_stages`, `ReviewDeps.llm_for` | `test_resolve_stages_empty_maps_nothing`, `test_unmapped_stages_use_default_llm`, Level 2: 415 passed | MET |
| AC-2 | Each of the 8 stages goes only to its client | `review_graph.py` 8 call sites | `test_stage_routing_sends_each_stage_to_its_client` (8 fakes, each sees only its schema; the default sees none) | MET |
| AC-3 | `provider[:model]` override, else the configured model | `config._parse_stages`, `factory.resolve_stages` | `test_stage_providers_parsed_with_models`, `test_resolve_stages_model_override_and_default_model` | MET |
| AC-4 | Local: base URL, model, no SDK retries, optional key | `LocalLLM.__init__`, `factory.build_client` | `test_client_built_with_base_url_and_no_retries`, `test_build_client_local`, Level 3.1b live (OpenRouter) | MET |
| AC-5 | Auto mode → prompt-mode JSON, validation, bounded repairs | `LocalLLM.generate`/`_prompt_mode` (`local_client.py:183`, `:197`) | `test_auto_switches_…_and_stays`, `test_auto_switches_when_server_ignores_response_format[0/1]`, `test_schema_mode_invalid_reply_goes_to_repair[3 cases]`, `test_schema_mode_invalid_reply_without_repairs_fails`, `test_wrong_shape_json_in_auto_mode_repairs_and_keeps_schema_mode`, `test_empty_reply_in_auto_mode_repairs_and_keeps_schema_mode`, `test_auto_switches_after_repeated_wrong_shape_json[0/1]`, `test_one_wrong_shape_slip_between_successes_never_switches`, `test_schema_mode_never_switches_on_repeated_wrong_shape`, `test_repair_round_fixes_invalid_json`, `test_repair_exhausted_raises_response_error`; live prompt mode against OpenRouter (`answer='five' number=5`, 1 call) | MET. The live auto→prompt **switch** wasn't exercised, because OpenRouter accepts `response_format`; the switch is unit-tested against the user server's exact 400 body |
| AC-6 | Misconfiguration → exit 2 before any paper | `config` validators (`config.py:137` also rejects credentials, query and fragment in the base URL), `resolve_stages`, `preflight`, `cli.main` | `test_local_base_url_with_credentials_rejected[4 cases]`, `test_invalid_stage_config_exit_2`, `test_stage_on_unconfigured_provider_exit_2`, `test_figures_on_text_only_local_exit_2`, `test_local_server_unreachable_exit_2`, `test_local_base_url_must_be_http`, `test_preflight_model_not_served_lists_available`, Level 4.1 (3 × exit 2) | MET |
| AC-7 | Per-client concurrency | `cli._run` | `test_semaphore_per_client` (5 and 2), `test_local_models_share_one_semaphore` | MET (README/.env.example now say "per (provider, model)") |
| AC-8 | Run info per stage and per provider; dossier counts all; model not printed twice | `run_review`, `_counting`, `index.html` | `test_run_info_lists_stages_and_provider_usage`, `test_dossier_llm_calls_counts_all_stage_clients`, `test_index_shows_stage_providers_and_usage`, `test_index_single_provider_shows_default_only` | MET (visual check: Level 4.4 NEEDS HUMAN) |
| AC-9 | Docs for every key, the syntax, the split and the caveats | `.env.example`, README | Task 9 grep | MET |
| AC-10 | The user's server with `queries=local` → Meigs exits 0, has external queries, local calls ≥ 1 | — | Level 4.2 | **MET on a substitute endpoint**. Level 4.2b passed every check the criterion asks for (exit 0, 15 external queries, local provider with 1 call), with OpenRouter as the `local` endpoint. It was not run on the user's own server, which is down (VD-1) |

## Edge cases

| Edge case | Covering test | Status |
|---|---|---|
| EC-1 empty mapping | `test_stage_providers_default_empty`, `test_resolve_stages_empty_maps_nothing`, `test_unmapped_stages_use_default_llm` | MET |
| EC-2 unknown stage | `test_stage_providers_unknown_stage_rejected`, `test_invalid_stage_config_exit_2`, L4.1 | MET |
| EC-3 unknown provider | `test_stage_providers_unknown_provider_rejected` | MET |
| EC-4 model with colons | `test_stage_providers_parsed_with_models` (`local:qwen3:30b`) | MET |
| EC-5 unconfigured provider | `test_stage_on_unconfigured_api_provider_is_config_error`, `test_stage_on_local_without_base_url_is_config_error`, `test_stage_on_unconfigured_provider_exit_2` | MET |
| EC-6 figures on text-only local | `test_figures_on_local_without_images_is_config_error`, `test_figures_on_text_only_local_exit_2`, L4.1 | MET |
| EC-7 server down | `test_preflight_unreachable_is_config_error`, `test_local_server_unreachable_exit_2`, L4.1 | MET |
| EC-8 model not served | `test_preflight_model_not_served_lists_available` | MET |
| EC-9 `response_format` rejected | `test_auto_switches_…`, `test_schema_mode_unsupported_is_config_error` | MET |
| EC-10 fence/prose | `test_prompt_mode_extracts_json_from_fence_and_prose` | MET |
| EC-11 repair succeeds | `test_repair_round_fixes_invalid_json` | MET |
| EC-12 repairs exhausted | `test_repair_exhausted_raises_response_error`, `test_schema_mode_invalid_reply_without_repairs_fails` | MET |
| EC-13 `finish_reason == "length"` | `test_length_finish_reason_raises_truncated_without_repair` (prompt), `test_length_finish_reason_in_schema_mode_is_response_error[auto/schema]` | MET |
| EC-14 dedupe | `test_distinct_dedupes_same_provider_and_model` | MET |
| EC-15 server down mid-run | `test_connection_error_is_retryable_llm_error`; a malformed 200 (incl. a cut-off body, non-list `choices`, string `message`, integer `content`, invalid UTF-8, deep nesting) → `test_malformed_200_is_response_error[27]`; anything else → `test_unexpected_error_becomes_response_error_and_is_logged` | MET |
| EC-16 no `/models` | `test_preflight_models_404_continues` | MET |
| EC-17 provider-level error in a stage client | `test_provider_level_error_in_stage_client_aborts` | MET |
| EC-18 base URL without a scheme | `test_local_base_url_must_be_http` | MET |

## Validation commands

| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ruff check .` · `uv run ruff format --check .` · `uv run mypy` · `uv run python -m compileall -q src` | 0 · 0 · 0 · 0 | PASS | 73 files formatted; mypy: 27 source files, no issues |
| 2 | `uv run pytest -q` | 0 | 475 passed / 0 failed / 7 deselected | Re-run after Fix round 6; +13 tests for CR-19/CR-5/CR-26/CR-29/CR-30 and the safety net (each failed before the fix, per the execution report) |
| 3.1 | `INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:1919/v1 … pytest -m integration tests/integration/test_local_llm_live.py` | 0 | 2 skipped | The user's server is down (curl exit 7) |
| 3.1b | (re-run after Fix round 6: 2 passed in 4.2 s; after Fix round 5: 2 passed; after Fix round 4: 2 passed, auto mode, `Answer(answer='sum', number=5)`, 1 call) the same tests with `INVESTIGATOR_LOCAL_BASE_URL=https://openrouter.ai/api/v1`, `INVESTIGATOR_LOCAL_MODEL=openrouter/free`, `INVESTIGATOR_LOCAL_API_KEY` from `OpenRouter.Key` (at the user's request) | 0 | 2 passed | Pre-flight OK (`openrouter/free` is listed among 436 models). Auto mode stayed on `response_format` (OpenRouter supports it) and returned `Answer(answer='odd', number=5)` in 1 call. A forced `mode="prompt"` probe returned `answer='five' number=5`, 1 call, tokens reported |
| 3.2 | `uv run pytest -m integration tests/integration -q` | 0 | 5 passed / 2 skipped | Re-run after Fix round 6 (163 s). Firecrawl up (200); the skips are the two local-server tests (`127.0.0.1:1919` → curl 000) |
| 4.1 | `STAGE_PROVIDERS=claim=local` · `figures=local` (text-only) · `claims=local` with base URL `127.0.0.1:9` · `claims=local` with base URL `http://bob:hunter2@127.0.0.1:9/v1` (CR-2) · with `http://127.0.0.1:9/v1?api_key=SECRET` (CR-16) | 2 · 2 · 2 · 2 · 2 | PASS (cases 3–5 re-run after Fix round 3) | Cases 4–5: "local_base_url must be scheme://host[:port]/path with no credentials, query or fragment; put the key in INVESTIGATOR_LOCAL_API_KEY"; neither the password nor SECRET is printed. | "unknown stage 'claim' … stages: claims, …"; "stage figures needs a model that reads images …"; "not reachable at http://127.0.0.1:9/v1". Output folder empty. 23 s for all three, including uv start-up |
| 4.2 | split run `queries=local` against `127.0.0.1:1919` (AC-10) | — | NOT RUN | the user's server is down |
| 4.2b | (re-run after Fix round 2, because the shared local semaphore is on the success path: exit 0, 183 s, `calls_by_provider=claude-cli/opus:12,local/openrouter/free:1`, dossier ok, 14 external queries, run llm_calls 13) `INVESTIGATOR_LOCAL_BASE_URL=https://openrouter.ai/api/v1 INVESTIGATOR_LOCAL_MODEL=openrouter/free INVESTIGATOR_LOCAL_API_KEY=… INVESTIGATOR_STAGE_PROVIDERS=queries=local INVESTIGATOR_LLM_TIMEOUT_S=900 uv run investigator review Papers --out review-output-stages` | 0 | PASS | 154 s. Start log: `stages=queries:local/openrouter/free`. End log: `calls_by_provider=claude-cli/opus:12,local/openrouter/free:1`. Meigs dossier `status=ok`, 15 external queries. `run.stages` queries → `Local (OpenAI-compatible) · openrouter/free`. `run.providers`: Claude Code 12 calls (259,489 in / 20,762 out), local 1 call (813 in / 2,544 out). `run.llm_calls` = 13 = the sum |
| 4.3b | measurement run `INVESTIGATOR_STAGE_PROVIDERS=claims=local,queries=local,data=local` with OpenRouter `openrouter/free` as `local` (user's direction) | 0 | RECORDED (Q-7, not pass/fail) | 556 s, `calls_by_provider=claude-cli/opus:9,local/openrouter/free:3`, no repair warnings. The claims stage succeeded on the free model: Meigs dossier ok with 6 claims / 6 verdicts / 12 external queries, against 7 / 7 / 14 for the opus-only run in `review-output/` (153 s). The log has one asyncio `ConnectionResetError` (WinError 10054) from a socket closing during external evidence; harmless, and the evidence step reported `failed=0` |
| 4.4 | index rows (text checked from the 4.2b HTML) | — | PASS (text) / NEEDS HUMAN (visual) | "Default provider: Claude Code (headless) · opus" (the model appears once); "Stages: queries → Local (OpenAI-compatible) · openrouter/free; every other stage: default"; "Calls by provider" has both lines with calls and tokens. Only the look in a browser is left: open `review-output-stages/index.html`. Nit: it prints "1 calls" |
| 5 | — | — | NOT RUN | none planned |

Pre-existing failures (in the baseline): none. Environment gaps: the local LLM server is down. Tracked files changed by the runs and restored: none.

## Performance tests

None required (Load profile: T1–T4 "no", because this is a CLI batch tool).

## Deviations

### VD-4. The repair turn after an SDK parse failure quotes an empty reply
- **Severity**: MINOR
- **Planned**: Task 3: repair "using the raw `message.content`".
- **Actual**: `local_client.py:240` passes `invalid=("", err)`. Repair still works (`test_schema_mode_invalid_reply_goes_to_repair`, `test_wrong_shape_json_in_auto_mode_repairs_and_keeps_schema_mode`). The same issue is CR-6 in the code review.
- **Recommendation**: ACCEPTABLE.

### VD-5. All local models share one concurrency limit (CR-4 fix)
- **Severity**: JUSTIFIED. **PLAN UPDATE NEEDED** (D-5)
- **Planned**: D-5: one semaphore per client.
- **Actual**: `cli.py` `_run`: one `Semaphore(local_concurrency)` shared by every `provider == "local"` choice; other clients keep their own. Proven by `test_local_models_share_one_semaphore` and `test_semaphore_per_client`.
- **Reason**: all local models run on the one local endpoint (Scope: "one `local` endpoint per run"), and the README/.env.example already promise "parallel calls to the local server". One semaphore per model let one server get N × the limit.
- **Recommendation**: ACCEPTABLE; update the D-5 wording.

### VD-6. `auto` also switches on a non-JSON reply, or on JSON that ignores the schema twice in a row (CR-1, CR-14, CR-20)
- **Severity**: JUSTIFIED. **PLAN UPDATE NEEDED** (D-6)
- **Planned**: D-6: switch to prompt mode on a 400 that names `response_format`.
- **Actual**: `local_client.py:236`, `:253` / `_switch_to_prompt`: in `auto`, a reply that is not JSON at all (a `json_invalid` parse error, or free text with no parsed output) also switches (logged once) and doesn't use up the repair budget. Since Fix round 3, JSON of the wrong shape or an empty reply is repaired instead, keeping constrained decoding (CR-14). Since Fix round 4, two wrong-shape replies in a row with no schema-path success between (`SCHEMA_MISSES_BEFORE_SWITCH = 2`, `local_client.py:43`, `_schema_miss` `:265`, reset `:246`) also switch, so a server that maps `response_format` to plain JSON mode still falls back (CR-20). Since Fix round 5, a wrong-shape reply to a request sent before a concurrent switch retries in prompt mode without a repair turn (`_schema_miss`, and since Fix round 6 `_switched_meanwhile` `:261` for a blank reply, CR-26; `test_blank_reply_in_flight_at_the_switch_is_not_charged_a_repair`, `test_requests_in_flight_at_the_switch_are_not_charged_a_repair[0/1]`), and a malformed reply never switches (`test_malformed_200_is_response_error` asserts the mode is unchanged). `schema` mode is unchanged. Proven by `test_auto_switches_after_repeated_wrong_shape_json[0/1]`, `test_one_wrong_shape_slip_between_successes_never_switches`, `test_schema_mode_never_switches_on_repeated_wrong_shape`, `test_auto_switches_when_server_ignores_response_format[0|1]`, `test_mode_switch_warns_once`, `test_wrong_shape_json_in_auto_mode_repairs_and_keeps_schema_mode`, `test_empty_reply_in_auto_mode_repairs_and_keeps_schema_mode`.
- **Reason**: a server that accepts `response_format` without enforcing it made every call pay twice, and with `REPAIR_ATTEMPTS=0` every call failed (code review CR-1, proven).
- **Recommendation**: ACCEPTABLE; update the D-6 wording.

### VD-7. Base URL validation, `content_filter` handling and a `generate()` error boundary go beyond the plan (CR-15, CR-16, Fix round 6)
- **Severity**: JUSTIFIED
- **Planned**: EC-18: the base URL must be http(s); Task 3 maps refusals from `message.refusal` and the SDK's `ContentFilterFinishReasonError`.
- **Actual**: `config.py:137` also rejects userinfo, query and fragment; `local_client.py:339` treats `finish_reason == "content_filter"` as `LLMRefusalError` in prompt mode too.
- **Reason**: the plan's Threat considerations keep secrets out of logs and output; a key in the URL was echoed (CR-2, CR-16). A prompt-mode `content_filter` spent repair calls on a refusal, unlike the schema path (CR-15). Proven by `test_local_base_url_with_credentials_rejected[4]`, `test_content_filter_in_prompt_mode_is_refusal_without_repair`, Level 4.1 cases 4–5.
- **Fix round 6**: `generate()` (`local_client.py:189`) wraps `_generate`: `LLMError` passes through; any other exception is logged at ERROR with its type (traceback at DEBUG) and raised as `LLMResponseError`. Reason: the plan's Failure design says a local-call failure degrades the stage, and stage handlers and `summarize` catch only `LLMError`; six review rounds kept finding server replies that escaped. Proven by `test_unexpected_error_becomes_response_error_and_is_logged`.
- **Recommendation**: ACCEPTABLE.

### VD-2. Execution deviations 1–4
- **Severity**: JUSTIFIED. The reasons are in `execution-report.md`; all are additive.

## Changes since previous validation

| Id | Previous deviation | Status | Evidence |
|---|---|---|---|
| VD-3 | A truncated reply in schema mode escapes as `openai.LengthFinishReasonError` | FIXED | `local_client.py:358-361`. Tests `test_length_finish_reason_in_schema_mode_is_response_error[auto]`, `[schema]` and `test_content_filter_in_schema_mode_is_refusal` pass; the earlier probe now gets `LLMResponseError` in both modes |
| VD-1 | Live AC-10 / Level 4 runs on the user's server not run | FIXED (substitute endpoint) | The user directed on 2026-12-09: "for VD-1 use openRouter instead of my local llm". With OpenRouter `openrouter/free` as `local`: Level 3.1b 2 passed, Level 4.2b PASS (AC-10 checks), Level 4.3b recorded. Still not exercised live: the auto→prompt switch, which needs a server without constrained decoding; it is unit-tested with the user server's exact 400 body |
| VD-2 | Execution deviations 1–4 | JUSTIFIED | unchanged |
| VD-4 | Empty assistant turn in repair | STILL OPEN (MINOR, ACCEPTABLE) | unchanged; reached by `schema` mode and, since CR-14, by a wrong-shape JSON reply in `auto` |
| VD-5 | Shared local semaphore | JUSTIFIED, PLAN UPDATE NEEDED | unchanged; docs now describe the per-(provider, model) limit (CR-17) |
| VD-6 | `auto` switches on unenforced schema output | JUSTIFIED, PLAN UPDATE NEEDED | Fix round 3: non-JSON replies only; Fix round 4: also 2 wrong-shape replies in a row; Fix round 5: in-flight requests at the switch go to prompt mode without a repair, malformed replies never switch; see Deviations |
| VD-7 | Beyond-plan hardening | JUSTIFIED | extended in Fix round 6: the `generate()` boundary (see Deviations) |

## Conclusion

**Validation Result**: PASS
**Required before /review-code**: none. Plan updates for D-5/D-6 (VD-5, VD-6) via `/plan-feature per-stage-providers` (Revise) are recommended, not blocking
**Accepted by the user**: none. VD-1 is FIXED, using the endpoint the user chose.
**Needs human**: the visual look of `review-output-stages/index.html` (the row text is verified)
