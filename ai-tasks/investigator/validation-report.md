# Validation Report: investigator

**Generated**: 2026-12-04 01:00 (-04:00) — re-run after `/execute` Fix round 5 (code-review CR-28, CR-29, CR-30, user-selected follow-ups); previous runs 2026-12-03 23:40 (Fix round 4), 21:50, 20:40, 2026-12-02 23:45
**Validated against**: `ai-tasks/investigator/plan.md` (version 3)
**Base**: none — no `develop`/`main`/`master` (`base-ref.sh` exit 2), compared against an empty tree as in earlier runs; branch `feature/investigator`, HEAD `8830a84` (Fix round 4, committed after review APPROVED) + uncommitted Fix round 5 changes
**Baseline**: `baseline.txt` — greenfield, no pre-existing warnings, failures or environment gaps
**Overall Status**: PASS

Skills applied: python, claude-api (plan's Language skills line).

## Summary

| Category | Pass | Partial / Untested | Fail / Missing | Not run | Total |
|---|---|---|---|---|---|
| Tasks | 15 | 0 | 0 | 0 | 15 |
| Acceptance criteria | 12 (3 with a NEEDS HUMAN visual/real-key part) | 0 | 0 | 0 | 12 |
| Edge cases | 18 | 0 | 0 | 0 | 18 |
| Validation commands | 6 (L1, L2, L4 steps 1–7, L5 k6 carried over) | 1 (L3: 4/5 — `test_live_search_returns_sources` failed on the DuckDuckGo environment gap; E2E passed) | 0 | 2 (L4 steps 8–9, NEEDS HUMAN) | 9 |

Deviations open: 0 CRITICAL, 0 MAJOR, 3 MINOR (VD-6, VD-12, VD-14), 15 JUSTIFIED (new this run: VD-20; VD-15 and VD-17 extended again) · VD-10 STILL REGRESSED as an environment gap (not counted)

## File reconciliation

All files are untracked (no commits). Every file below is in `git ls-files --others --exclude-standard`; nothing the execution report claims is missing from disk.

| File | Bucket | Plan task | Note |
|---|---|---|---|
| `pyproject.toml`, `uv.lock`, `.gitignore`, `.env.example` | planned & changed | 1 | Fix round 2: explicit `httpx2==2.17.0` pin (VD-16) |
| `.python-version` | changed, not planned | — | VD-9 JUSTIFIED (written by `uv init`, pins 3.12) |
| `src/investigator/__init__.py`, `llm/__init__.py` | planned & changed | 1/5 | package markers |
| `src/investigator/config.py`, `logging_setup.py` | planned & changed | 2 | |
| `src/investigator/domain.py` | planned & changed | 3 | + `FindingResult.sources` (VD-1) |
| `src/investigator/quotes.py` | planned & changed | 4 | Fix round 2: `locate_exact` (`quotes.py:117`) for evidence (CR-1, VD-15) |
| `src/investigator/llm/base.py`, `llm/claude_cli.py` | planned & changed | 5 | |
| `src/investigator/llm/{anthropic_client,openai_client,gemini_client,factory}.py` | planned & changed | 6 | Fix round 3: unparseable-output mapping in all three adapters (`anthropic_client.py:69`, `openai_client.py:54`, `gemini_client.py:71,74,81,84`, CR-17, VD-17). Fix round 2: Gemini `httpx2` timeout/transport mapping (`llm/gemini_client.py:76-80`, CR-2, VD-16) |
| `src/investigator/provider_settings.py` | planned & changed | 7 | |
| `src/investigator/firecrawl.py` | planned & changed | 8 | |
| `src/investigator/prompts.py`, `graph.py` | planned & changed | 9 | Fix round 1: `SEARCH_EMPTY_WARNING` (`graph.py:39`), `finalize` warning (`graph.py:269-292`). Fix round 2: `filter_evidence` exact match + source-slice quote (`graph.py:83-111`) |
| `src/investigator/analyses.py` | planned & changed | 10 | |
| `src/investigator/security.py` | planned & changed | 11 | |
| `src/investigator/app.py` | planned & changed | 12 | |
| `src/investigator/templates/*.html`, `static/*` | planned & changed | 13 | Fix round 1: warning shown in final status (`static/app.js:272-274`) |
| `tests/unit/test_*.py` (11 files), `tests/fakes.py`, `tests/fake_claude.py` | planned & changed | 2–12 | |
| `tests/conftest.py` | changed, not planned | — | VD-9 JUSTIFIED (puts `tests/` on `sys.path` for `fakes`) |
| `tests/integration/*.py`, `tests/fixtures/sample_article.md` | planned & changed | 14 | Fix round 2: `test_e2e_live.py:118` asserts each evidence quote is a literal substring of its source |
| `tests/load/smoke.js`, `README.md` | planned & changed | 15 | Fix round 1: README note on DuckDuckGo blocking / SearXNG |
| `spec.md`, `ai-tasks/**` | not product code | — | spec input and pipeline artifacts; `ai-tasks/investigator/load/*` are validation artifacts (linted by `ruff check .`, clean) |

Out-of-scope check: nothing in the diff implements an Out-of-scope item (no auth/multi-user, no PDF/URL input, no persistence of analyses, no provider failover — `provider_settings.py:130` `resolve` picks one provider; `analyses.py` keeps analyses in memory only).

## Task compliance

Fix round 5 (this run) changed Task 4 and Task 6 files plus the live E2E test: `git status --porcelain` = `ai-tasks/investigator/execution-report.md`, `src/investigator/{graph,quotes}.py`, `src/investigator/llm/gemini_client.py`, `tests/integration/test_e2e_live.py`, `tests/unit/test_{api_adapters,quotes}.py`; no untracked files — exactly the execution report's Fix round 5 list. Their tests ran within Level 2 (170 passed) and Level 3. Earlier: Fix round 4 changed Tasks 4, 6 and 9 files: `git diff --name-status HEAD` = `README.md`, `ai-tasks/investigator/execution-report.md`, `src/investigator/{graph,quotes}.py`, `src/investigator/llm/{anthropic,gemini}_client.py`, `tests/unit/test_{api_adapters,graph,quotes}.py` — exactly the execution report's Fix round 4 list (nothing claimed but unchanged; nothing changed but unclaimed).

| # | Task | Status | Evidence (GOTCHA line) | Task VALIDATE → result |
|---|---|---|---|---|
| 1 | CREATE scaffold | PASS | pinned deps; `data/`, `.env` in `.gitignore` | `uv sync && uv run python -c "import langgraph, fastapi, anthropic, openai, google.genai, sse_starlette"` → exit 0 |
| 2 | CREATE config, logging | PASS | no key fields in `Settings` (`config.py:18-45`) | `pytest tests/unit/test_config.py` → 3 passed |
| 3 | CREATE domain | PASS | `extra="forbid"` LLM schemas (`domain.py:27`) | `test_domain.py` → 4 passed |
| 4 | CREATE quotes | PASS | 12-char minimum + bounded anchors (`quotes.py:15-17`) | `test_quotes.py` → 13 passed (4 new `test_exact_locate_*`) |
| 5 | CREATE llm/base, claude_cli | PASS | isolation flags, no `--bare` (`llm/claude_cli.py:47`); stdin (`:113`); kill (`:116`); retry only 429/529 (`:90`) | `test_claude_cli.py` → 10 passed |
| 6 | CREATE API adapters + factory | PASS | `max_retries=2` (`llm/anthropic_client.py:37`); refusal (`:70`); Gemini timeout (`llm/gemini_client.py:36`) + httpx2 transport mapping (`:76-80`); unparseable output → `LLMResponseError` (`anthropic_client.py:69`, `openai_client.py:54`, `gemini_client.py:84`); 15 s list (`llm/factory.py:16`) | `test_api_adapters.py` → 25 passed (Fix round 2: 4 Gemini transport cases; Fix round 3: 6 parse/408/redirect cases + 1 graph test) |
| 7 | CREATE provider_settings | PASS | lock (`provider_settings.py:52`), atomic replace (`:78`) | `test_provider_settings.py` → 12 passed |
| 8 | CREATE firecrawl | PASS | SSRF guard (`firecrawl.py:48`); 1 transient retry (`:149`); semaphore (`:110`) | `test_firecrawl.py` → 19 passed |
| 9 | CREATE prompts, graph | PASS | `enforce_verdict`, `filter_evidence`, provider errors re-raised (line numbers shifted +5 by `SEARCH_EMPTY_WARNING`); EC-18 warning `graph.py:269-292`; evidence exact-match + source slice `graph.py:83-111` | `test_graph.py` → 18 passed |
| 10 | CREATE analyses | PASS | sync cap (`analyses.py:106`); bounded subscriber queue (`:222`) | `test_analyses.py` → 11 passed |
| 11 | CREATE security | PASS | Host check (`security.py:41`), Origin/Sec-Fetch-Site (`:52`) | `test_security.py` → 7 passed |
| 12 | CREATE app | PASS | length check (`app.py:179`), SSE ping (`:215`), `workers=1` (`:326`) | `test_app.py` → 19 passed |
| 13 | CREATE templates/static | PASS | textContent-only DOM, `safeUrl` (`static/app.js`) | `test_index_renders_spanish_ui`, `test_static_js_has_no_innerhtml_with_data` → pass |
| 14 | CREATE integration tests + fixture | PASS | files exist and are marked `integration` | `uv run pytest -m integration tests/integration` → 5 passed (66.3 s) |
| 15 | CREATE smoke.js, README | PASS | stages 1→5→10→20, thresholds, LS-3 tagged as expected 429 | `docker run --rm -i grafana/k6 inspect - < tests/load/smoke.js` → exit 0 |

No stubs or placeholders: `grep -rn "TODO\|NotImplemented" src` → none.

**Design rows** — all present; file:line references as recorded in the execution report's "Design rows implemented" table were spot-checked against the source in this run:

| Row | Implemented at | Status |
|---|---|---|
| Firecrawl 90 s timeout, 1 transient retry | `app.py:96`, `firecrawl.py:149` | PASS |
| Anthropic / OpenAI SDK timeouts + `max_retries=2`, refusal | `llm/anthropic_client.py:37,70`, `llm/openai_client.py:30` | PASS |
| Gemini timeout + 1 retry | `llm/gemini_client.py:36,47`; transport timeouts/connection errors mapped to retryable `LLMError` `:74-78` | PASS — real SDK vs a hanging socket and a closed port → `LLMTimeoutError` (cause `httpx2.ReadTimeout` / `ConnectTimeout`), retried once (execution-report Fix round 2) |
| CLI 180 s, kill on timeout, 1 retry on 429/529 | `llm/claude_cli.py:90,113,116` | PASS |
| `models.list` 15 s | `llm/factory.py:16` | PASS |
| CLI status cache 60 s | `app.py:40` | PASS |
| Settings write lock + atomic replace | `provider_settings.py:52,78` | PASS (T3 HTTP, 3/3) |
| Registry cap atomic | `analyses.py:106` | PASS (T3 HTTP, 3/3) |
| Background task failures / shutdown | `analyses.py:174,131` | PASS |
| SSE ping 15 s, bounded queue 1000 | `app.py:215`, `analyses.py:222` | PASS |
| Volumes (max chars/findings/queries/results/source chars/active/stored) | `config.py:32-45`, enforced `app.py:179`, `graph.py`, `firecrawl.py`, `analyses.py` | PASS |
| LLM / Firecrawl semaphores = 4 | `llm/base.py` `LimitedLLM`, `firecrawl.py:110` | PASS |
| Host allow-list / Origin check | `security.py:41,52` | PASS (L4 steps 4, 4b, 5) |
| Input validation | `app.py:51-80,179`, `provider_settings.py` | PASS |
| SSRF guard | `firecrawl.py:48` | PASS |
| Key masking / no logging | `provider_settings.py:137`, `app.py:55` | PASS (L4 step 7: 0 occurrences in API, page and log) |
| Prompt-injection guards | `llm/claude_cli.py:47`, `graph.py:71,83` | PASS |
| XSS | `static/app.js`, `static/config.js` | PASS |
| Operability: `INVESTIGATOR_*` keys in `.env.example`; startup + summary log lines | `config.py`, `.env.example`, `app.py:121`, `analyses.py:195` | PASS (lines observed in this run's logs) |

## Pattern compliance

| Area | Status | Findings |
|---|---|---|
| Naming | PASS | snake_case modules/functions, `PascalCase` models, `LLM*Error` family as planned (plan "Patterns to Follow"); test names match the plan's TESTS fields (51/51 found) |
| Structure | PASS | src layout, async adapters behind the `LLMClient` Protocol, LangGraph `Send` fan-out, pure-ASGI middleware as the plan describes. Greenfield: no in-repo examples to compare; the plan's patterns are external docs + skills, checked against python skill rules (timeouts, bounded fan-out, no fire-and-forget, `to_thread` file I/O) and claude-api rules (`beta.messages.parse`, `fallbacks="default"`, refusal check) |
| Example compliance | PASS | n/a beyond the above (no existing codebase files) |

## Acceptance criteria

| # | Criterion | Implemented at | Proven by | Status |
|---|---|---|---|---|
| AC-1 | Findings with claim/section/verbatim quote, offsets, `quote_located` | `graph.py` extract node, `quotes.py` | `test_happy_path_events_in_order`, `test_unlocated_quote_flagged`; E2E `test_e2e_live` (spans re-verified against the article) | MET — on-screen highlight: NEEDS HUMAN (L4 step 8) |
| AC-2 | Firecrawl-only search; evidence fields incl. kind/truncation | `firecrawl.py`, `llm/claude_cli.py:47` (`--tools ""`) | `test_search_returns_page_sources_with_markdown`, `test_blocked_page_falls_back_to_snippet`; E2E | MET |
| AC-3 | Evidence quotes verified; verdict guard | `graph.py:71` (`enforce_verdict`), `graph.py:83-111` (`filter_evidence` → `quotes.evidence_display`, `quotes.py:298`: ≥ 4 words or ≥ 12 unspaced-script characters (`_long_enough`, `:275`), exact whole-word match after normalisation (`:170-189`), displayed as the whole source sentence — paragraph breaks, abbreviations and lower-case continuations handled (`:199-272`) — with `…` where the 300-char cap cut it) | `test_evidence_with_unverifiable_quote_discarded`, `test_negated_near_copy_evidence_discarded`, `test_evidence_quote_length_and_word_boundaries[4]`, `test_truncated_quote_is_shown_with_its_whole_sentence`, `test_evidence_display_keeps_the_whole_sentence[6]`, `test_evidence_display_marks_capped_context`, `test_evidence_in_unspaced_scripts_counts_characters[3]`, `test_evidence_display_ends_at_fullwidth_stop`; E2E asserts every evidence quote (minus `…` markers) is a literal substring of its source (passed this run) | MET (CR-1, CR-18, CR-28, CR-29 fixed) |
| AC-4 | SSE live + `Last-Event-ID` resume | `analyses.py` `subscribe`, `app.py:215` | `test_events_stream_full_run`, `test_events_resume_with_last_event_id`, `test_subscribe_replays_after_last_seq_without_gaps_or_duplicates`; E2E | MET |
| AC-5 | Save/replace/delete keys, never returned or logged | `provider_settings.py:137`, `app.py` config routes | `test_public_view_masks_keys`, `test_config_put_then_get_masks_key`; L4 step 7 (this run) | MET |
| AC-6 | "Probar" lists models (15 s), marks valid / error | `llm/factory.py:16`, `app.py` `/test` | `test_config_test_success_marks_valid_and_returns_models`, `test_config_test_invalid_key_returns_error_not_valid` (SDK-shaped fakes) | MET — real keys: NEEDS HUMAN (L4 step 9) |
| AC-7 | Priority resolution, CLI fallback, provider shown | `provider_settings.py:130` | `test_resolve_falls_back_to_cli_when_no_keys`, `test_resolve_uses_first_in_priority…`; L4 step 7 (active switches openai ↔ claude-cli); E2E asserts `provider == "claude-cli"` | MET |
| AC-8 | Headless isolation flags, no `--bare`, stdin | `llm/claude_cli.py:47,113` | `test_args_include_isolation_flags_and_no_bare`, `test_prompt_sent_via_stdin_not_argv`, live `test_live_large_stdin`, `test_live_empty_setting_sources_arg_accepted` | MET |
| AC-9 | Provider-level failure fails analysis; per-finding failure isolated | `graph.py:180`, `analyses.py:174`, `llm/base.py:50` (`LLMResponseError` not provider-level), adapters `anthropic_client.py:69`, `openai_client.py:54`, `gemini_client.py:71-88` | `test_unparseable_output_on_one_call_is_finding_error`, `test_anthropic_unparseable_output_is_response_error[truncated,prose]`, `test_openai_truncated_output_is_response_error`, `test_gemini_non_json_200_is_response_error`, `test_gemini_transport_timeout_twice_raises_timeout_error`, `test_gemini_connection_error_mapped_retryable`, `test_auth_error_propagates`, `test_provider_auth_error_marks_failed_with_message`, `test_search_error_marks_only_that_finding`; stub run: `analysis failed … error=LLMResponseError` logged | MET (was PARTIAL in code review: CR-17, fixed in Fix round 3) |
| AC-10 | 422 empty / over limit; 429 third analysis | `app.py:179`, `analyses.py:106` | `test_empty_text_422`, `test_too_long_text_422_mentions_limit`, `test_third_analysis_429`; L4 steps 6/6b; T3 HTTP 3/3; T1 LS-3 73/73 got 429 | MET |
| AC-11 | 127.0.0.1 only; Host 400; Origin/Sec-Fetch-Site 403 | `config.py`, `security.py:41,52` | `test_foreign_host_rejected_400`, `test_cross_origin_post_rejected_403`; L4: bound `127.0.0.1:8765`, 400, 403, 403 | MET |
| AC-12 | Spanish UI, text-only rendering | templates, `static/*.js` | `test_index_renders_spanish_ui`, `test_static_js_has_no_innerhtml_with_data` | MET — visual check: NEEDS HUMAN (L4 step 8) |

## Edge cases

All covering tests named in the plan exist and pass (Level 2 run, 141 passed).

| Edge case | Covering test | Status |
|---|---|---|
| EC-1 no findings | `test_no_findings_completes_with_zero` | MET |
| EC-2 cap findings | `test_findings_capped_at_max_and_flagged` | MET |
| EC-3 quote not in article | `test_unlocated_quote_flagged`, `test_paraphrase_rejected` | MET |
| EC-4 evidence quote not in source | `test_evidence_with_unverifiable_quote_discarded`, `test_negated_near_copy_evidence_discarded`, `test_exact_locate_rejects_negated_near_copy`, `test_exact_locate_rejects_typo`, `test_exact_locate_requires_word_boundaries`, `test_evidence_span_requires_min_words`, `test_evidence_quote_length_and_word_boundaries`, `test_evidence_in_unspaced_scripts_counts_characters[chinese-too-short]` | MET |
| EC-5 Firecrawl error / no results | `test_search_error_marks_only_that_finding`, `test_raises_search_error_after_second_failure` | MET |
| EC-6 blocked / near-empty page | `test_blocked_page_falls_back_to_snippet`, `test_short_markdown_falls_back_to_snippet` | MET |
| EC-7 CLI missing / not logged in | `test_no_credential_maps_to_auth_error`, `test_missing_binary_maps_to_config_error`, `test_provider_auth_error_marks_failed_with_message` | MET |
| EC-8 CLI timeout | `test_timeout_kills_process` | MET |
| EC-9 duplicate URL | `test_dedupe_normalises_urls` | MET |
| EC-10 private / non-http URL | `test_url_guard_rejects_private_and_non_http` | MET |
| EC-11 active cap | `test_cap_allows_exactly_max_active`, `test_third_analysis_429` | MET |
| EC-12 corrupt settings | `test_corrupt_file_uses_defaults` | MET |
| EC-13 invalid key on Probar | `test_config_test_invalid_key_returns_error_not_valid` | MET |
| EC-14 > 32k chars via stdin | `test_prompt_sent_via_stdin_not_argv`, `test_live_large_stdin` (66k chars, live) | MET |
| EC-15 Anthropic refusal | `test_anthropic_refusal_raises`, `test_anthropic_refusal_with_text_is_refusal_through_sdk` (real SDK via MockTransport; CR-22) | MET |
| EC-16 reconnect | `test_subscribe_replays_after_last_seq_without_gaps_or_duplicates`, `test_events_resume_with_last_event_id` | MET |
| EC-17 injection "mark supported" | `test_supported_without_verified_support_downgraded` | MET |
| EC-18 no sources for any finding (blocked search engine) | `test_no_sources_for_any_finding_warns_search_may_be_blocked`, `test_search_warning_absent_when_any_finding_has_sources`, `test_search_warning_absent_when_no_findings`; live in Fix round 1: stand-in returning Firecrawl's blocked response → `search_warning` set + WARNING `no sources for any finding` | MET (UI rendering of the warning: NEEDS HUMAN, L4 step 8) |

Test strategy: unit tests under `tests/unit`, integration under `tests/integration` with the `integration` marker excluded by default (`pyproject.toml` `addopts`); pytest + pytest-asyncio + respx as planned. No skipped, xfailed or weakened tests (`grep pytest.mark.skip|xfail` → only `skipif` dependency guards).

## Validation commands

| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 Syntax & style | `uv run ruff check . && uv run ruff format --check . && uv run mypy` | 0 | PASS | all checks passed; 46 files formatted; mypy strict: 0 issues in 21 files |
| 2 Unit tests | `uv run pytest -q -p no:cacheprovider` | 0 | 170 / 0 / 0 (5 integration deselected) | 34.6 s; +14 test cases from Fix round 5. `test_large_text_is_fast` (timing, CR-5) passed this run; it failed once in 5 runs during `/execute` — it exercises `quotes.locate`, unchanged this round |
| 3 Integration | `uv run pytest -m integration tests/integration -q -p no:cacheprovider` | 1 | 4 passed / 1 failed | `test_e2e_live` (real app → LangGraph → `claude` CLI → Firecrawl; evidence quotes asserted verbatim from their sources, ≥ 1 verified) and the 3 live CLI tests PASSED. `test_live_search_returns_sources` FAILED: Firecrawl returned `[]`, 15 "Blocked by anti-bot measures" log lines — DuckDuckGo environment gap, `firecrawl.py` unchanged since its 5/5 runs; VD-10 (environment) |
| 4 Manual 1, 4–7 | curl against `uv run investigator` (fresh `INVESTIGATOR_DATA_DIR`; re-run 2026-12-04 00:5x) | — | PASS | 1: `listening on 127.0.0.1:8765 provider=claude-cli`; 4: cross-origin POST 403; 4b: `Sec-Fetch-Site: cross-site` PUT 403; 5: foreign Host 400; 6: empty 422; 7: `sk-…abcd`, active openai; full key 0× in API/page/log; DELETE → active claude-cli. 6b (oversize 422) not repeated this run — unchanged code, passed 23:3x |
| 4 Manual 2–3 | POST sample article + SSE stream | — | PASS (via L3 E2E this run) | not repeated by curl: the E2E in this run drives the same flow over HTTP/SSE and asserted event order, verdicts and quote verification. Fix round 1 curl run (23:25, current code, real Firecrawl): 2 findings, `analysis_done` with `search_warning: null` |
| 4 Manual 8 | Browser UI | — | NEEDS HUMAN | `uv run investigator` → open http://127.0.0.1:8765, paste `tests/fixtures/sample_article.md`, Analizar: cards appear live, located quotes highlighted in the article, click a card scrolls to its highlight, Spanish labels, "solo fragmento" on snippet evidence, reload mid-run resumes without duplicate cards. Also check the final status line shows the yellow search warning when no finding gets a source (EC-18) |
| 4 Manual 9 | Real API keys | — | NEEDS HUMAN | Configuración → per provider: paste key → Probar (models listed) → choose model → Guardar → run an analysis (label shows provider · model); a wrong key → "clave inválida" |
| 5 Additional | k6 `tests/load/smoke.js` (T1) | 0 | PASS (carried over from 2026-12-02 23:4x) | see Performance tests |
| 5 Additional | `uv run --with pip-audit pip-audit` | 0 | PASS | No known vulnerabilities (after the explicit `httpx2` pin) |

Pre-existing failures (in the baseline): none (greenfield)
Environment gaps: Firecrawl's search backend is DuckDuckGo, which blocks intermittently (seen 2026-12-02 23:07, 2026-12-03 ~19:00, ~21:30, ~22:15 and in this run's Level 3). No API keys on this machine (adapters verified with SDK-level mocks; L4 step 9 NEEDS HUMAN — it should also confirm CR-22's `create` + `output_config` call against the real Anthropic API and Google's real bad-key response for CR-23)
Tracked files changed by builds and restored: none

## Performance tests

**Carried over** (user's choice, asked again for Fix round 5 on 2026-12-04: "Carry over"): Fix round 5 changed evidence matching/display and Gemini error mapping — none of the routes, SSE, registry cap, settings store or semaphores T1/T3 measure. Fix rounds 2–4 were also carried over. Results below are from 2026-12-02 23:4x.

**Build**: Python (no Release/Debug distinction); uvicorn single worker · **Artifacts**: `ai-tasks/investigator/load/` (`smoke.js` copy, `t1-summary.json`, `t1-proc.txt`, `t3_concurrency.py`, `stub_claude.py/.cmd`) · **Baseline**: not baselined — greenfield, no base build exists

LLM simulated in both tests (user-selected option): `INVESTIGATOR_CLAUDE_CLI_PATH` points at `stub_claude.cmd`, which reads stdin, sleeps, and prints nothing (analysis then fails with `LLMResponseError`). The HTTP layer, registry, settings store and middleware are real.

| Test | Required? (why) | Status | Result | Base | Severity |
|---|---|---|---|---|---|
| T1 Ramp | yes — HTTP endpoints (plan Load profile) | PASS (re-run 23:4x) | 377 req, p95 3.64 ms, max 50.4 ms, 0% errors (normal), all LS-3 checks 429; RSS flat 163 MB; 0 new log warnings/errors (first run: p95 3.61 ms, max 9.06 ms) | not baselined (greenfield) | — |
| T2 Production-sized data | no — no SQL | not required | — | — | — |
| T3 Concurrency correctness | yes — settings file + active cap | PASS (3/3 runs) | see below | n/a | — |
| T4 Message backlog | no — no handler | not required | — | — | — |
| T5 Soak / T6 Spike / T7 Slow dependency | optional | not selected | — | — | — |

### T1 Ramp
Run: `docker run --rm -v <load>:/load -e BASE_URL=http://host.docker.internal:8765 -e ANALYSIS_ID=61aef385-… grafana/k6 run --summary-export=/load/t1-summary.json /load/smoke.js`, with 2 analyses held running (cap full; 3rd POST confirmed 429 before the run).

| Step (VUs) | req/s | p50 | p95 | p99 | Errors | Base p95 | Thresholds | Bottleneck signal |
|---|---|---|---|---|---|---|---|---|
| 1 → 5 → 10 → 20 (one staged run, 120 s) | 3.18 avg | 2.34 ms | 3.64 ms | — (max 50.4 ms) | 0 normal failures; every LS-3 = expected 429 (checks 377/377) | n/a | p95 < 200 ms ✓; error rate < 1% ✓ | none: CPU +0.5 s over the run, RSS 163 MB constant |

Per-step breakdown not separated (single staged k6 run, as the plan's script defines); the run-wide max (50.4 ms, a single outlier) is below the 200 ms threshold, so every step passes. (VD-13)

**Saturation point**: not reached — thresholds met at the plan's top step (20 VUs).
**Production target** (1 local user, ≤ 5 tabs, 2 analyses): met with a large margin on this machine. No estimate needed beyond that.

Note: from Docker on this machine `--network host` does not reach a Windows process bound to 127.0.0.1; `BASE_URL=http://host.docker.internal:8765` works (the script's `Host: 127.0.0.1:8765` header passes the allow-list). The header comment in `tests/load/smoke.js` recommends `--network host` first (VD-12).

### T3 Concurrency correctness
`uv run python ai-tasks/investigator/load/t3_concurrency.py http://127.0.0.1:8765 <data_dir> <run>` × 3 against the running app; re-run 23:4x with identical results.

| Operation | Parallel calls × runs | Invariant checked | Expected | Actual |
|---|---|---|---|---|
| `PUT /api/config/providers/openai {model}` | 50 × 3 | `settings.json` parses; final model ∈ the 50 values; no `.tmp` files | all 200, valid file, model in set, 0 tmp | all 200; `m-1-49`, `m-2-49`, `m-3-49` (in set); 0 tmp — 3/3 |
| `POST /analyses` | 10 × 3 | accepted count = `MAX_ACTIVE_ANALYSES` | 2 × 202, 8 × 429 | 2 × 202, 8 × 429 — 3/3 |

## Deviations

### VD-1. `FindingResult.sources` added
- **Severity**: JUSTIFIED
- **Planned**: Task 3 `FindingResult` fields without sources
- **Actual**: `domain.py` `FindingResult.sources: list[Source]`; snapshot excludes `content` (`analyses.py` `snapshot`)
- **Reason**: the E2E must re-verify each displayed evidence quote against its source text (AC-3); keeping sources on the result avoids a second store
- **Impact**: memory per stored analysis grows by ≤ 25 findings × sources × 15k chars, bounded by `MAX_STORED_ANALYSES=20`
- **Recommendation**: PLAN UPDATE NEEDED (record the field)

### VD-2. `graph.run_with_results` added
- **Severity**: JUSTIFIED
- **Planned**: `graph.run` with `stream_mode="custom"`
- **Actual**: `graph.py` `run_with_results` (`stream_mode=["custom","updates"]`); `run` kept
- **Reason**: the registry needs each finding's `FindingResult`, which custom events don't carry
- **Impact**: none on the contract
- **Recommendation**: ACCEPTABLE

### VD-3. `POST /api/config/providers/{p}/test` response shape
- **Severity**: JUSTIFIED
- **Planned**: `{models}`
- **Actual**: `{ok, models, view}` / `{ok:false, error, view}` (`app.py:246-263`)
- **Reason**: the config page re-renders from `view` after a test; errors return 200 with `ok:false` so the page shows the Spanish message
- **Impact**: only consumer is `static/config.js`
- **Recommendation**: PLAN UPDATE NEEDED (Contract changes table)

### VD-4. Test models differ from the app default
- **Severity**: JUSTIFIED
- **Planned**: default CLI model `opus` (Q-7)
- **Actual**: app default unchanged; live CLI tests use `haiku`, E2E uses `sonnet` with `max_findings=5` (`INVESTIGATOR_E2E_MODEL` override)
- **Reason**: limit subscription usage; the tests check transport and the pipeline, not answer quality
- **Impact**: the `opus` path is not exercised live
- **Recommendation**: ACCEPTABLE

### VD-5. `authors` removed from `pyproject.toml`
- **Severity**: JUSTIFIED
- **Planned**: `uv init` output
- **Actual**: no `authors` entry
- **Reason**: it contained the git email; personal data kept out of a committed file
- **Impact**: none
- **Recommendation**: ACCEPTABLE

### VD-6. Fixture shorter than planned
- **Severity**: MINOR
- **Planned**: ~1,500-word sample article
- **Actual**: `tests/fixtures/sample_article.md` 624 words, 6 checkable claims + 1 false (vitamin C). The execution report says "~800 words" — an estimate, no behavioral effect
- **Reason**: enough findings for the E2E at lower cost
- **Impact**: none on coverage (E2E needs ≥ 3 findings; got 3–5)
- **Recommendation**: ACCEPTABLE

### VD-7. `factory.list_models` maps SDK errors
- **Severity**: JUSTIFIED
- **Planned**: 15 s timeout
- **Actual**: also maps 400/401/403 → `LLMAuthError("clave inválida")`, others → `LLMError` (`llm/factory.py`)
- **Reason**: `/test` must not leak SDK exception types; needed for EC-13
- **Impact**: positive
- **Recommendation**: ACCEPTABLE

### VD-8. DNS lookup moved to `resolve_host`
- **Severity**: JUSTIFIED
- **Planned**: lookup inside `url_allowed`
- **Actual**: `firecrawl.py` `resolve_host()` called by `url_allowed` (`:48`)
- **Reason**: tests replace the resolver instead of patching asyncio's loop class
- **Impact**: none on behavior
- **Recommendation**: ACCEPTABLE

### VD-9. Unplanned files `.python-version`, `tests/conftest.py`
- **Severity**: JUSTIFIED
- **Planned**: not listed
- **Actual**: `.python-version` (from `uv init`, pins 3.12); `tests/conftest.py` (adds `tests/` to `sys.path` so unit and integration tests import `fakes`)
- **Reason**: necessary consequences of the toolchain and test layout
- **Impact**: none
- **Recommendation**: ACCEPTABLE

### VD-12. `smoke.js` header recommends `--network host`, which doesn't reach the app on Docker Desktop for Windows
- **Severity**: MINOR
- **Planned**: plan Level 5 command uses `--network host` with `BASE_URL=http://127.0.0.1:8765`
- **Actual**: that run produced 100% connection failures here; `BASE_URL=http://host.docker.internal:8765` works (the script already sends `Host: 127.0.0.1:8765`)
- **Reason**: Docker Desktop's host network is the VM's, not Windows loopback
- **Impact**: documentation only
- **Recommendation**: PLAN UPDATE NEEDED (Level 5 command) and swap the order of the two options in the `tests/load/smoke.js` header

### VD-13. T1 run setup differs from the plan
- **Severity**: JUSTIFIED
- **Planned**: hold the cap with 2 real-CLI analyses; per-step numbers
- **Actual**: cap held by a stub `claude` (LLM simulated); one staged k6 run, aggregate numbers
- **Reason**: the user chose the stub option (no subscription spend; Firecrawl search was also blocked); the plan's own script defines a single staged run
- **Impact**: LLM/Firecrawl latency not part of T1 — irrelevant to the routes under test, which don't call them
- **Recommendation**: ACCEPTABLE

### VD-14. Plan contract line for `analysis_done` is out of date
- **Severity**: MINOR
- **Planned**: Contract changes (`plan.md:396`) lists `analysis_done {counts}`
- **Actual**: payload is `{counts, errors, findings, search_warning}` (`graph.py:276-287`); EC-18 (plan v3) documents `search_warning`, but the contract line was not updated
- **Impact**: documentation only; the only consumer is `static/app.js`, which reads all four fields
- **Recommendation**: PLAN UPDATE NEEDED (one line)

### VD-15. Evidence quotes matched exactly, not with the plan's 90 % fallback
- **Severity**: JUSTIFIED
- **Planned**: Quote matching row (`plan.md:274`) and Task 4 (`plan.md:513-521`): normalise, then exact substring, with a ≥ 0.90 `SequenceMatcher` fallback, used for both article quotes and evidence
- **Actual**: evidence uses `quotes.evidence_span` (`quotes.py:184`) in `filter_evidence` (`graph.py:97`): exact match after normalisation on word boundaries (`quotes.py:123-150`), at least 4 words, displayed as the whole source sentence (`sentence_bounds`, `quotes.py:153`, ≤ 300 chars context each side); the fuzzy `locate` remains for article highlighting (`graph.py:122`). Fix round 4 added the word-boundary, minimum-length and sentence-display rules (code-review CR-18); Fix round 5 made sentence detection skip hard wraps, abbreviations and lower-case continuations, marks capped context with `…`, and counts characters for unspaced scripts (`quotes.py:170-305`; CR-28, CR-29)
- **Reason**: code-review CR-18 proved a bare substring match let truncated ("associated with an increase" from "was not associated …"), sub-word ("significant" in "insignificant") and one-word quotes count as verified; code-review CR-1 proved the 0.90 fallback accepts a negated near-copy ("… was not associated …") as verified evidence and displayed the model's wording, contradicting AC-3/EC-4
- **Impact**: stricter — a model quote with a typo is now discarded as evidence instead of accepted; the E2E still produced ≥ 1 verified evidence item
- **Recommendation**: PLAN UPDATE NEEDED (Quote matching row + Task 4 + AC-3: "evidence: exact whole-word match after normalisation, ≥ 4 words (≥ 12 characters for unspaced scripts); display the whole source sentence, `…` where capped; fuzzy only for highlighting")

### VD-16. Gemini transport errors mapped; `httpx2` pinned directly
- **Severity**: JUSTIFIED
- **Planned**: google-genai row (`plan.md:362`) maps `ClientError`/`ServerError` only; Task 1 dependency list has no `httpx2`
- **Actual**: `httpx2.TimeoutException` → `LLMTimeoutError`, other `httpx2.TransportError` → `LLMError(retryable=True)` (`llm/gemini_client.py:76-80`); `pyproject.toml` declares `httpx2==2.17.0` (same version already locked as a transitive dependency of google-genai/anthropic)
- **Reason**: code-review CR-2 proved google-genai raises `httpx2` timeouts that escaped the mapping and failed the whole analysis; importing `httpx2` directly requires declaring it
- **Impact**: one Gemini timeout now fails only its finding after one retry; no new package installed
- **Recommendation**: PLAN UPDATE NEEDED (google-genai Failure and concurrency row + Task 1 dependency list)

### VD-17. Unparseable structured output mapped to `LLMResponseError` in every SDK adapter; Gemini 408/APIError/HTTPError retryable
- **Severity**: JUSTIFIED
- **Planned**: Failure and concurrency rows (`plan.md:360-362`) list the SDK error classes to map (Gemini: 401/403 → auth) (auth, rate limit, timeout, status, connection; Gemini `ClientError`/`ServerError`); nothing for a 200 response whose content fails schema validation
- **Actual**: `except ValueError` → `LLMResponseError` after the SDK handlers (`llm/anthropic_client.py:69`, `llm/openai_client.py:54`, `llm/gemini_client.py:84`); Gemini 408 retryable, other `APIError` and `httpx2.HTTPError` → retryable `LLMError`; Fix round 4: Gemini 400 `API_KEY_INVALID` (Fix round 5: structured `error.details[].reason` only — CR-30, `test_gemini_other_400_is_not_auth_error[reason-only-in-message]`) / `UNAUTHENTICATED` (`test_gemini_unauthenticated_is_auth_error`) → `LLMAuthError` (`_is_invalid_key`, `llm/gemini_client.py:29,68`; code-review CR-23; `test_gemini_invalid_key_400_is_auth_error`, `test_gemini_other_400_is_not_auth_error`). The Anthropic `ValueError` handler was replaced by VD-18's explicit validation
- **Reason**: code-review CR-17 proved `parse()` raises pydantic `ValidationError` (and Gemini `JSONDecodeError` on a non-JSON 200) inside the SDK, bypassing the planned mapping and failing the whole analysis, against AC-9
- **Impact**: a truncated/malformed response now fails only its finding (`test_unparseable_output_on_one_call_is_finding_error`)
- **Recommendation**: PLAN UPDATE NEEDED (add "unparseable structured output → `LLMResponseError`" to the three SDK rows; Gemini 408/other `APIError` retryable)

### VD-18. Anthropic adapter uses `beta.messages.create` + `output_config.format` instead of `beta.messages.parse`
- **Severity**: JUSTIFIED
- **Planned**: Task 6 / design decision: Anthropic via `beta.messages.parse(output_format=schema)`
- **Actual**: `beta.messages.create(..., output_config={"format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)}})` (`llm/anthropic_client.py:47`); `stop_reason` checked first (refusal `:78`, `max_tokens` `:82`), then `schema.model_validate_json` on the first `BetaTextBlock` (`:88`)
- **Reason**: code-review CR-22 — `parse` validates inside the SDK, so a refusal or truncation that carries text surfaced as a schema error before `stop_reason` could be read. The `create` + `output_config.format` form is the one the claude-api skill documents
- **Impact**: same wire request (captured body: `output_config.format` with the JSON schema, `fallbacks`, beta header; no `output_format`); refusal-with-text → `LLMRefusalError` (`test_anthropic_refusal_with_text_is_refusal_through_sdk`). Not yet exercised against the real API (no key)
- **Recommendation**: PLAN UPDATE NEEDED (Task 6 IMPLEMENT and the Anthropic Failure and concurrency row)

### VD-19. Existing tests updated for Fix round 4
- **Severity**: JUSTIFIED
- **Planned**: tests unchanged unless the plan changes the behaviour
- **Actual**: `test_api_adapters.py` `_anthropic_with` fake and 3 tests (`test_anthropic_returns_parsed_output`, `test_anthropic_passes_fallbacks_default`, `test_anthropic_refusal_raises`) now stub `beta.messages.create` with `BetaTextBlock` content; the schema assertion compares `output_config.format` to `transform_schema(Answer)`; model/system/no temperature/fallbacks/betas/refusal/auth assertions kept. `test_graph.py::test_displayed_evidence_quote_is_source_text` now expects `"Bleeding was more common."` (the whole sentence) instead of `"Bleeding was more common"`
- **Reason**: VD-18 (different SDK method) and VD-15/CR-18 (sentence display) — behaviour changes from review findings the user selected; no assertion was loosened (each still checks the same requirement)
- **Impact**: none on coverage of the requirements
- **Recommendation**: ACCEPTABLE

### VD-20. Existing tests updated for Fix round 5
- **Severity**: JUSTIFIED
- **Planned**: tests unchanged unless the plan changes the behaviour
- **Actual**: `test_quotes.py::test_sentence_bounds_ignores_decimal_points_and_caps_context` unpacks the new `(lo, hi, cut_left, cut_right)` tuple and additionally asserts the cut flags (stronger); `test_api_adapters.py::test_gemini_other_400_is_not_auth_error` parametrised to 3 bodies (original kept as `plain`); `tests/integration/test_e2e_live.py:118-120` strips the `…` cap markers before asserting the shown quote is a substring of the source
- **Reason**: CR-28 changed `sentence_bounds`'s return shape and added the `…` marker; CR-30 needed the message-only case
- **Impact**: none on coverage of the requirements; no assertion loosened beyond removing the marker the change adds
- **Recommendation**: ACCEPTABLE

## Changes since previous validation

| Id | Previous deviation | Status | Evidence |
|---|---|---|---|
| VD-1–VD-9 | JUSTIFIED / MINOR items | STILL OPEN (unchanged, non-blocking) | as above |
| VD-10 | Level 3 Firecrawl live test failing (DuckDuckGo anti-bot) | STILL REGRESSED — environment, not code | failed again this run (15 block lines); `firecrawl.py` unchanged since its 5/5 runs. Not counted as a code deviation; permanent fix: SearXNG for Firecrawl + skip-on-block in the test (code-review CR-16)
| VD-11 | Blocked search engine reported as "no sources found" | FIXED | `graph.py:39`, `graph.py:266-285`, `static/app.js:272-274`; tests `test_no_sources_for_any_finding_warns_search_may_be_blocked`, `test_search_warning_absent_when_any_finding_has_sources`, `test_search_warning_absent_when_no_findings`; plan v3 EC-18; live check in execution-report Fix round 1 |
| VD-12, VD-13 | k6 network note; T1 setup | STILL OPEN (MINOR / JUSTIFIED) | as above |
| VD-14 | Plan contract line for `analysis_done` | STILL OPEN (MINOR) | as above |
| VD-15, VD-16 | Evidence exact match; Gemini transport mapping (Fix round 2) | STILL OPEN (JUSTIFIED, plan update pending) | as above |
| VD-15, VD-17 | Evidence matching; adapter error mapping | STILL OPEN (JUSTIFIED), extended by Fix round 4 (CR-18, CR-23) | above |
| VD-18, VD-19 | Anthropic `create`; Fix round 4 test updates | STILL OPEN (JUSTIFIED) | unchanged this round |
| VD-15, VD-17 | Evidence matching; adapter error mapping | STILL OPEN (JUSTIFIED), extended by Fix round 5 (CR-28, CR-29, CR-30) | above |
| VD-20 | — | NEW (JUSTIFIED) | above |

## Conclusion

**Validation Result**: PASS
**Required before /review-code**: none. Optional plan touch-ups (PLAN UPDATE NEEDED, non-blocking): VD-1, VD-3, VD-12, VD-14, VD-15, VD-16, VD-17, VD-18
**Accepted by the user**: none
**Needs human**: Level 4 step 8 (browser UI) and step 9 (real API keys) — exact steps in the Validation commands table
