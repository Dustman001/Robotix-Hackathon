# Code Review Report: per-stage-providers

**Generated**: 2026-12-09 (re-review after Fix round 6)
**Reviewer**: AI Code Review: two independent subagents (A: Phases 4–6, B: Phases 7–8). Every finding was re-proved in Phase 9 by rerunning the reviewers' probes.
**Mode**: Full. The previous review covered uncommitted changes, so there is no reviewed sha to diff from. Both reviewers got the whole branch, the open CR list, and a focus on Fix round 6 (inverted `_is_malformed`, `RecursionError`, `_tokens`, the CR-5 guard, `_switched_meanwhile`, the `generate()` boundary).
**Base**: origin/main @ 1403f9b
**Reviewed**: HEAD 1403f9b + uncommitted changes
**Overall Status**: APPROVED

## Gates

| Gate | Command | Exit | Result (vs base) |
|---|---|---|---|
| Build | `uv run python -m compileall -q src/investigator` | 0 | PASS: 0 new warnings |
| Tests | `uv run pytest -q` | 0 | 475 passed / 0 failed / 7 deselected (integration); 0 new failures (base: 363 passed) |
| Integration | from `/validate` on the same tree | 0 | Local-provider live tests: 2 passed against OpenRouter (the user's chosen substitute). Integration suite: 5 passed / 2 skipped (the skips need the user's server at `127.0.0.1:1919`, which is down) |
| Changed-line coverage | `COVERAGE_FILE=<scratchpad> uv run --with pytest-cov pytest --cov=investigator --cov-report=json`, joined with `git diff -U0 1403f9b -- src` and all of `local_client.py` | 1 | **96.6%** (401/415). Uncovered, all in `local_client.py`: `_is_json_invalid`'s non-ValidationError return, `_is_json_object`, the pre-flight auth/status branches, the unreachable free-text switch (CR-25), and the rate-limit/5xx/timeout mappings (CR-10). Exit 1 is `test_quotes.py::test_large_text_is_fast`, a 0.5 s timing test this branch doesn't touch; it fails only under coverage instrumentation, and the plain run above passed it |
| Lint / format | `uv run ruff check .` · `uv run ruff format --check .` | 0 · 0 | 0 new errors |
| Type check | `uv run mypy` | 0 | 0 errors (27 source files) |
| Vulnerable packages | — | — | not run: no dependency manifest changed |
| Performance tests (from /validate) | validation report | — | NOT REQUIRED (Load profile: CLI batch tool) |

- **Baseline**: reused from `baseline.txt` @ 1403f9b.
- **Pre-existing**: none.
- **Not executed**: the tests and runs against the user's own `gpt-oss-20b` server, which is down. At the user's direction ("for VD-1 use openRouter instead of my local llm", 2026-12-09) they ran against OpenRouter `openrouter/free`.
- **Environment gaps**: none.
- **Tracked files changed by gates and restored**: none (`git status --porcelain` identical before and after).

## Acceptance criteria trace

Reused from `validation-report.md` (PASS, re-run after Fix round 6 on this tree) and spot-checked by both reviewers.

| # | Criterion | Implemented at | Proven by | Status |
|---|---|---|---|---|
| AC-1 | No mapping → unchanged | `factory.resolve_stages`, `ReviewDeps.llm_for` | `test_resolve_stages_empty_maps_nothing`, `test_unmapped_stages_use_default_llm`, full suite | MET |
| AC-2 | 8 stages routed | `review_graph.py` (8 `llm_for` calls) | `test_stage_routing_sends_each_stage_to_its_client` | MET |
| AC-3 | `provider[:model]` | `config._parse_stages`, `resolve_stages` | `test_stage_providers_parsed_with_models`, `test_resolve_stages_model_override_and_default_model` | MET |
| AC-4 | Local client config | `LocalLLM.__init__`, `build_client` | `test_client_built_with_base_url_and_no_retries`, `test_build_client_local`, live (OpenRouter) | MET |
| AC-5 | Auto → prompt JSON, bounded repair | `LocalLLM.generate/_prompt_mode/_schema_miss/_switch_to_prompt` | `test_auto_switches_…`, `test_auto_switches_after_repeated_wrong_shape_json[0/1]`, `test_one_wrong_shape_slip_between_successes_never_switches`, `test_schema_mode_…`, repair tests, live prompt mode | MET, including requests in flight at the switch (`test_requests_in_flight_at_the_switch_are_not_charged_a_repair[0/1]`). Blank in-flight replies too since Fix round 6 (`test_blank_reply_in_flight_at_the_switch_is_not_charged_a_repair`) |
| AC-6 | Misconfiguration → exit 2 | validators, `resolve_stages`, `preflight`, `cli.main` | 4 CLI tests, config tests, pre-flight tests, Level 4.1 (5 × exit 2) | MET. A malformed port gives exit 1 (CR-21) |
| AC-7 | Per-client concurrency | `cli._run` | `test_semaphore_per_client`, `test_local_models_share_one_semaphore` | MET (local models share one limit, per VD-5) |
| AC-8 | Run info per stage and provider | `run_review`, `_counting`, `index.html` | 4 tests + Level 4.2b | MET |
| AC-9 | Docs | `.env.example`, README | grep | MET. The README names only one auto-switch trigger (CR-28) |
| AC-10 | Split run, `queries` local | all | Level 4.2b (OpenRouter as `local`) | MET (substitute endpoint, user's direction) |

## Findings

No MEDIUM or higher findings. Reviewer B tried about 40 hostile reply shapes and none got a non-`LLMError` out of `LocalLLM.generate`:
- top-level lists, numbers and strings;
- odd `choices`, `message`, `finish_reason`, `refusal` and `usage` types;
- content-type and gzip mismatches;
- a 30 MB content string and deep nesting.

Cancellation and `KeyboardInterrupt` still propagate. Provider-level errors still abort the run. Reviewer A found no genuine model reply that `parse()` reports as anything other than a pydantic `ValidationError`, so real schema slips still get their repair.

### CR-31. [LOW] A `tool_calls` entry without `function` reaches the `generate()` boundary as `KeyError`: uncounted, and logged as a client bug (CONFIRMED)
- **File**: `src/investigator/llm/local_client.py:365` (malformed-reply tuple lacks `KeyError`)
- **Category**: operability
- **Failure scenario**: a buggy server or proxy answers 200 with `message.tool_calls: [{"type":"function","id":"t"}]` in auto/schema mode. The SDK's `parse()` raises `KeyError('function')`. The stage still degrades correctly, but `usage.calls` stays 0 and an ERROR line blames the client.
- **Evidence**: reviewer B probe, rerun: `tool-no-func auto/schema → LLMResponseError(KeyError) UNEXPECTED calls=0 errlog=1`; prompt mode OK.
- **Fix**: add `LookupError` to the tuple at `:365`, with a `tool-call-no-function` case in `test_malformed_200_is_response_error`.

### CR-32. [LOW] A 200 with `Content-Encoding: gzip` over a plain body is reported as "could not connect", retryable, uncounted (CONFIRMED)
- **File**: `local_client.py:401-404` (`APIConnectionError` handler)
- **Failure scenario**: a reverse proxy adds a gzip header without compressing. httpx raises `DecodingError`, and the SDK wraps it as `APIConnectionError`. Every paper then degrades with a message that points at the network instead of the proxy.
- **Evidence**: reviewer B probe, rerun: `gzip-mismatch {auto,schema,prompt} → LLMError(APIConnectionError) calls=0`.
- **Fix (optional)**: if `err.__cause__` is an httpx `DecodingError`, count the call and raise `LLMResponseError(_NO_COMPLETION)`.

### CR-33. [LOW] A request-side `ValueError` is reported as "server returned no completion" and counted; a prompt-mode repair that echoes a lone surrogate is lost (CONFIRMED)
- **File**: `local_client.py:350-354` (`_call` `except ValueError` → `_is_malformed` is True for any non-ValidationError), `:320-321` (the repair echoes the raw text)
- **Failure scenario**: in prompt mode, the reply's JSON body holds a lone surrogate (`"\ud83d"`, a split emoji). Validation fails, so a repair is queued. The SDK then can't encode the repair request (`UnicodeEncodeError`, a `ValueError`), and `_call` reports it as a broken server reply.
  - The stage degrades with a misleading cause.
  - `usage.calls` is 2 although 1 request was sent.
  - The repair is lost.
  - Before round 6 this escaped as a raw exception, so round 6 turned a crash into a wrong label.
- **Evidence**: reviewer A probe `rA7d.py`, rerun: `prompt LLMResponseError … without a completion | requests sent: 1 | usage.calls: 2`, cause `UnicodeEncodeError … surrogates not allowed`. Auto and schema modes are unaffected (their first repair echoes `""`).
- **Fix**: sanitize the echoed text (`text.encode("utf-8", "replace").decode()`), or treat `UnicodeEncodeError` as request-side (no usage, accurate message).

### CR-27. [LOW] The broad `TypeError`/`AttributeError` catch in `_call` (`:365`) labels a client bug "no completion" at WARNING (still open, mitigated)
- The new `generate()` boundary logs at ERROR only what escapes `_call`; these two types never reach it.

### CR-28. [LOW] The README names one auto-switch trigger out of three (still open; `README.md:144-145`)

### CR-25. [LOW] The free-text switch at `:252` is unreachable; no auto-mode tests for fenced/prose/array replies (still open)

### CR-22. [LOW] A whitespace-only reply switches `auto` to prompt mode (still open; reviewer A probe)

### CR-24. [LOW] The live-test module makes an HTTP GET when it is collected (still open)

### CR-10. [LOW] No unit tests for the timeout/5xx/429/404 mappings of chat calls (still open)

### CR-9. [LOW] Clients already built aren't closed if `build_clients` fails partway (still open)

Other LOW findings still open: CR-6, CR-7, CR-11, CR-12, CR-18, CR-21, CR-23 (unchanged; see the previous reports' descriptions).

## Impact and deploy order

- **Consumers checked**:
  - `run_review`: `cli.py` and tests.
  - `ReviewDeps`: 2 constructors.
  - `ProviderChoice` (frozen): nothing mutates it.
  - `RunInfo.stages`/`providers`: defaulted; only `index.html` reads them.
  - `INVESTIGATOR_STAGE_PROVIDERS` / `INVESTIGATOR_LOCAL_*`: in `.env.example` and README.
  - `.gitignore` gains `*.Key` (the user's edit).
- **Consumers needing changes**: none.
- **Deploy order**: no ordering constraint (local CLI).

## Changes since previous review

| Id | Previous finding | Status | Evidence |
|---|---|---|---|
| CR-19 | Malformed 200 escaped as a non-`LLMError` | FIXED | inverted `_is_malformed` `:76`; `test_malformed_200_is_response_error[truncated-utf8-*]`; both reviewers: invalid UTF-8, bad gzip and int-digit-limit bodies → `LLMResponseError`, calls=1, mode unchanged |
| CR-26 | In-flight requests charged a repair after the switch | FIXED | `_switched_meanwhile` `:261`; `test_blank_reply_in_flight_at_the_switch_is_not_charged_a_repair`, `test_requests_in_flight_…[0/1]` |
| CR-29 | Deep nesting escaped as `RecursionError` | FIXED | tuple `:365`; `[deep-nesting-*]` asserts calls=1 |
| CR-30 | Non-numeric usage escaped as `TypeError` | FIXED | `_tokens` `:102`; `test_non_numeric_usage_is_ignored[*]`; reviewer B: list/str/float/NaN/1e300 usage all OK |
| CR-5 | `_NoConstrainedDecoding` escaped in prompt mode | FIXED | guard `:386`; `test_400_naming_json_schema_in_prompt_mode_is_llm_error[auto/prompt]` |
| CR-27 | Broad catch relabels client bugs | STILL OPEN (mitigated) | the `generate()` boundary logs anything else at ERROR |
| CR-6, CR-7, CR-9, CR-10, CR-11, CR-12, CR-18, CR-21, CR-22, CR-23, CR-24, CR-25, CR-28 | LOW | STILL OPEN | re-checked by the reviewers |
| CR-1 to CR-4, CR-8, CR-13 to CR-17, CR-20 | — | FIXED (earlier), still hold | — |
| — | new | CR-31, CR-32, CR-33 (LOW) | above |

## Verdict

**Status**: APPROVED. Only LOW findings are open, and no MEDIUM ones are left.
**Blocking / required**: none.
**Recommended follow-ups (non-blocking)**:
- CR-31, CR-33: error labelling and usage counting for two rare server misbehaviours; one line each.
- CR-32: an optional clearer message for a gzip-mismatching proxy.
- CR-27, CR-28 and the other LOW findings: as listed.
- Plan revise: update the D-5/D-6 wording (VD-5, VD-6).

### Next steps
- Ready to commit. Commit only when asked. Suggested message:
  ```
  feat(investigator): per-stage LLM providers and a local OpenAI-compatible provider
  ```
  `OpenRouter.Key` and the `review-output*/` run folders are git-ignored, so they stay out.
- The crash class (a server reply escaping as a non-`LLMError`) is closed: about 40 hostile shapes were probed this round with no escape. What's left are mislabels and counting edge cases, all LOW. I recommend committing now and tracking the LOW findings as follow-ups rather than running another fix round.
