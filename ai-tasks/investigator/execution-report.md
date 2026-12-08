# Execution Report: investigator

**Generated**: 2026-12-02 23:05 (-04:00)
**Mode**: Full
**Branch**: feature/investigator — base main (new repository: `git init -b main` in Task 1, no commits yet; merge-base n/a) → HEAD: no commits, all changes uncommitted
**Status**: COMPLETE

Inputs: `ai-tasks/investigator/plan.md` v2 (READY), repo-level `ai-tasks/prime/prime-report.md`. Skills: python, claude-api.

## Baseline (before changes)
- Build: none — greenfield folder (only `spec.md`); recorded in `ai-tasks/investigator/baseline.txt`.
- Tests: none existed; pre-existing failures: none.
- Environment gaps: no LLM API keys on this machine → the three API adapters are verified with SDK-shaped fakes only (by design, plan Testing Strategy).
- Tracked files changed by builds and restored: none.

## Tasks

| # | Task | Status | Evidence | Task VALIDATE |
|---|---|---|---|---|
| 1 | CREATE scaffold (`git init`, `pyproject.toml`, `.gitignore`, `.env.example`, `uv.lock`) | PASS | pinned deps in `pyproject.toml`; pytest/ruff/mypy config; `data/` and `.env` gitignored (`.gitignore`) | `uv sync && uv run python -c "import langgraph, fastapi, anthropic, openai, google.genai, sse_starlette"` → exit 0, `ok` |
| 2 | CREATE `config.py`, `logging_setup.py` | PASS | `config.py:18` Settings, range-checked fields; GOTCHA (no secrets in env) — no key fields | `uv run pytest tests/unit/test_config.py` → 3 passed |
| 3 | CREATE `domain.py` | PASS | LLM schemas `domain.py:33-62`, app models below; GOTCHA (schemas without anyOf / with additionalProperties false) asserted in `test_domain.py` | `uv run pytest tests/unit/test_domain.py` → 4 passed |
| 4 | CREATE `quotes.py` | PASS | `locate` with offset map + anchored ≥ 0.90 fuzzy fallback; GOTCHA bounded anchors `MAX_ANCHORS=200`, 12-char exact minimum (`quotes.py:15-17`) | `uv run pytest tests/unit/test_quotes.py` → 9 passed (200k-char case < 0.5 s) |
| 5 | CREATE `llm/base.py`, `llm/claude_cli.py` | PASS | isolation flags `llm/claude_cli.py:47`; stdin `:113`; kill on timeout `:116`; 1 retry only for 429/529 `:90`; no `--bare` | `uv run pytest tests/unit/test_claude_cli.py` → 10 passed |
| 6 | CREATE `anthropic_client.py`, `openai_client.py`, `gemini_client.py`, `factory.py` | PASS | Anthropic `beta.messages.parse` + `fallbacks="default"` (`llm/anthropic_client.py:48`), refusal check `:70`; OpenAI `responses.parse`; Gemini `response_schema` + 1 retry on 429/5xx; `factory.list_models` 15 s (`llm/factory.py:16`) | `uv run pytest tests/unit/test_api_adapters.py` → 14 passed |
| 7 | CREATE `provider_settings.py` | PASS | lock `provider_settings.py:52`, atomic replace `:78`, `resolve` `:130`, masked `public_view` `:137` | `uv run pytest tests/unit/test_provider_settings.py` → 12 passed |
| 8 | CREATE `firecrawl.py` | PASS | search+scrapeOptions, snippet fallback, truncation flag; URL guard `firecrawl.py:48`; 1 transient retry `:149`; semaphore `:110` | `uv run pytest tests/unit/test_firecrawl.py` → 19 passed |
| 9 | CREATE `prompts.py`, `graph.py` | PASS | `Send` fan-out, custom events; `enforce_verdict` `graph.py:66`; `filter_evidence` (quote verification) `:78`; provider-level errors re-raised `:170` | `uv run pytest tests/unit/test_graph.py` → 13 passed |
| 10 | CREATE `analyses.py` | PASS | sync `start` with cap `analyses.py:106`; replay+live `subscribe`; slow-subscriber drop `:222`; shutdown `:131`; summary log `:195` | `uv run pytest tests/unit/test_analyses.py` → 11 passed |
| 11 | CREATE `security.py` | PASS | pure-ASGI Host check `security.py:41`, Origin/Sec-Fetch-Site check `:52` | `uv run pytest tests/unit/test_security.py` → 7 passed |
| 12 | CREATE `app.py` | PASS | routes per Contract changes; length/empty validation `app.py:179`; SSE ping `:215`; single worker `:326`; startup log `:121` | `uv run pytest tests/unit/test_app.py` → 19 passed |
| 13 | CREATE templates + static | PASS | `templates/{base,index,config}.html`, `static/{app,config}.js`, `static/styles.css`; textContent-only DOM, http(s) link check (`safeUrl` in `app.js`) | `test_index_renders_spanish_ui`, `test_config_page_renders_no_full_key`, `test_static_js_has_no_innerhtml_with_data` → pass |
| 14 | CREATE integration tests + E2E + fixture | PASS | `tests/integration/test_{firecrawl_live,claude_cli_live,e2e_live}.py`, `tests/fixtures/sample_article.md` | `uv run pytest -m integration tests/integration` → 5 passed (4 in 12.6 s + E2E in 63.7 s) |
| 15 | CREATE `tests/load/smoke.js`, `README.md` | PASS | k6 script with stages 1→5→10→20, thresholds; Spanish README with run/test/limits | `docker run --rm -i grafana/k6 inspect - < tests/load/smoke.js` → exit 0 |

## Files
- Created:
  `.env.example`, `.gitignore`, `.python-version`, `README.md`, `pyproject.toml`, `uv.lock`,
  `src/investigator/{__init__,config,logging_setup,domain,quotes,prompts,graph,analyses,security,app,firecrawl,provider_settings}.py`,
  `src/investigator/llm/{__init__,base,claude_cli,anthropic_client,openai_client,gemini_client,factory}.py`,
  `src/investigator/templates/{base,index,config}.html`, `src/investigator/static/{app.js,config.js,styles.css}`,
  `tests/conftest.py`, `tests/fakes.py`, `tests/fake_claude.py`, `tests/fixtures/sample_article.md`,
  `tests/unit/test_{config,domain,quotes,claude_cli,api_adapters,provider_settings,firecrawl,graph,analyses,security,app}.py`,
  `tests/integration/test_{firecrawl_live,claude_cli_live,e2e_live}.py`, `tests/load/smoke.js`,
  `ai-tasks/investigator/{baseline.txt,execution-report.md}`
- Modified: none (greenfield). `spec.md` and earlier `ai-tasks/` files untouched.
- Unplanned but necessary (JUSTIFIED):
  - `.python-version` — created by `uv init` (pins 3.12 for uv).
  - `tests/conftest.py` — puts `tests/` on `sys.path` so `fakes.py` imports from unit and integration tests.

## Design rows implemented
| Plan row | Implemented at | Note |
|---|---|---|
| Failure: Firecrawl search — 90 s timeout, 1 transient retry (connect/timeout/5xx/429) | `app.py:96` (client timeout), `firecrawl.py:149` | 4xx not retried (`test_client_error_not_retried`) |
| Failure: Anthropic SDK — 180 s, SDK `max_retries=2`, error mapping, refusal | `llm/anthropic_client.py:37`, `:48`, `:70` | no own retry loop |
| Failure: OpenAI SDK — same | `llm/openai_client.py:30` | refusal detected from output content |
| Failure: google-genai — `HttpOptions(timeout)`, 1 retry on 429/5xx | `llm/gemini_client.py:35`, `:44` | auth errors not retried (`test_gemini_auth_error_not_retried`) |
| Failure: headless CLI — 180 s `wait_for`, kill on timeout, 1 retry on 429/529, error mapping | `llm/claude_cli.py:113`, `:116`, `:90` | also kills the process on cancellation |
| Failure: `models.list` 15 s, errors → "clave inválida" / message | `llm/factory.py:16` and `list_models` mapping | |
| Failure: CLI status probe 60 s, cached 60 s | `app.py:40` (`CLI_STATUS_TTL_S`), `_check_cli` | |
| Failure: settings write — `asyncio.Lock` + temp file + `os.replace` | `provider_settings.py:52`, `:78` | T3 test `test_concurrent_saves_leave_valid_json` |
| Failure: registry start — sync cap check + insert | `analyses.py:106` | T3 test `test_cap_allows_exactly_max_active` |
| Failure: background task — failures → `analysis_failed`, task refs held, cancelled on shutdown | `analyses.py:174`, `:131` | |
| Failure: SSE subscriber — ping 15 s, bounded queue 1000, drop + replay | `app.py:215`, `analyses.py:222` | `test_slow_subscriber_is_dropped_and_can_replay` |
| Volumes: `MAX_ARTICLE_CHARS`, `MAX_FINDINGS`, `QUERIES_PER_FINDING`, `RESULTS_PER_QUERY`, `MAX_SOURCE_CHARS`, `MAX_ACTIVE_ANALYSES`, `MAX_STORED_ANALYSES` | `config.py:32-45`; enforced `app.py:179`, `graph.py` (cap + `capped`), `firecrawl.py` (truncate), `analyses.py:106` / `_evict` | |
| Volumes: LLM / Firecrawl concurrency 4 (process-wide semaphores) | `LimitedLLM` (`llm/base.py`), `firecrawl.py:110` | `test_llm_concurrency_never_exceeds_limit` (max in flight = 4 for 25 findings) |
| Threat: Host allow-list (DNS rebinding) | `security.py:41` | Level 4 step 5 → 400 |
| Threat: Origin / Sec-Fetch-Site on POST/PUT/PATCH/DELETE | `security.py:52` | Level 4 step 4 → 403 |
| Threat: input validation (text length, `extra="forbid"`, provider path Literal, key 10–300 chars no whitespace, model ≤ 100, priority permutation) | `app.py:51-80`, `provider_settings.py` | |
| Threat: SSRF guard on evidence URLs | `firecrawl.py:48` (+ `resolve_host`) | `test_url_guard_rejects_private_and_non_http` |
| Threat: keys masked, never returned or logged; `SecretStr` in request models | `provider_settings.py:137`, `app.py:55` | `test_config_put_then_get_masks_key`; Level 4 step 7 |
| Threat: prompt injection — no tools, schema output, quote verification, verdict guard | `llm/claude_cli.py:47` (`--tools ""`), `graph.py:66`, `:78`, `prompts.py` data rule | `test_supported_without_verified_support_downgraded` |
| Threat: XSS — textContent only, http(s) links with `rel="noopener noreferrer"` | `static/app.js` (`el`, `safeUrl`), `static/config.js` | `test_static_js_has_no_innerhtml_with_data` |
| Operability: config keys via `INVESTIGATOR_*` / `.env.example` | `config.py`, `.env.example` | |
| Operability: failure logging (LLM/search WARNING with ids; crash ERROR with traceback; security rejections WARNING) | `graph.py` (search/finding failures), `analyses.py:174`, `security.py:41`, `:52` | no keys, prompts or article text logged |
| Operability: visibility — startup line, per-analysis summary line | `app.py:121`, `analyses.py:195` | observed: `analysis finished … findings=3 supported=3 … llm_calls=7 search_calls=6 duration_s=29.7` |

## Tests added
| Test | Covers (criterion / edge case) | Result |
|---|---|---|
| `test_quotes.py` (9) | AC-1, AC-3, EC-3, EC-4 | pass |
| `test_config.py` (3), `test_domain.py` (4) | AC-11 (defaults), enabling | pass |
| `test_claude_cli.py` (10) | AC-8, EC-7, EC-8, EC-14 | pass |
| `test_api_adapters.py` (14) | AC-7, AC-9, EC-13, EC-15 | pass |
| `test_provider_settings.py` (12) | AC-5, AC-7, EC-12, T3 | pass |
| `test_firecrawl.py` (19) | AC-2, EC-5, EC-6, EC-9, EC-10 | pass |
| `test_graph.py` (13) | AC-1, AC-2, AC-3, AC-9, EC-1, EC-2, EC-3, EC-4, EC-5, EC-17 | pass |
| `test_analyses.py` (11) | AC-4, AC-7, AC-9, EC-11, EC-16, T3 | pass |
| `test_security.py` (7) | AC-11 | pass |
| `test_app.py` (19) | AC-4, AC-5, AC-6, AC-7, AC-10, AC-12, EC-11, EC-13, EC-16 | pass |
| `test_firecrawl_live.py` (1), `test_claude_cli_live.py` (3), `test_e2e_live.py` (1) | AC-1–AC-4, AC-8, EC-14 (live) | pass |

Existing tests changed: none (greenfield).

## Validation commands
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ruff check . && uv run ruff format --check . && uv run mypy` | 0 | PASS | ruff: all checks passed; 41 files formatted; mypy strict: no issues in 21 source files |
| 2 | `uv run pytest -q` | 0 | 121 passed / 0 failed / 0 skipped (5 integration deselected) | 27.4 s |
| 3 | `uv run pytest -m integration tests/integration -q` | 0 | 5 passed | Firecrawl `http://localhost:3002` (running, 200); `claude` 2.1.335 logged in. E2E: real uvicorn app → LangGraph → headless CLI (`sonnet`) → Firecrawl, 63.7 s |
| 4 | Steps 1, 4, 5, 6, 7 (curl against `uv run investigator`) | — | PASS | step 1: log `listening on 127.0.0.1:8765 provider=claude-cli firecrawl=http://localhost:3002`; step 4: 403; step 5: 400; step 6: 422 "El texto del artículo está vacío."; step 7: `key_masked "sk-…abcd"`, active `openai`, 0 occurrences of `1234567890` in `GET /api/config`, after DELETE active `claude-cli`; `cli-status`: installed 2.1.335, logged_in true |
| 4 | Steps 2–3 (POST sample article + `curl -N` events), run with `INVESTIGATOR_MAX_FINDINGS=3`, CLI model `sonnet` | — | PASS | 202 + id; events `analysis_started (claude-cli · sonnet)` → `findings_extracted` (3, all quotes located) → per finding queries/sources/evidence/done → `analysis_done {supported: 3}`; 7 evidence items kept, 0 discarded; 29.7 s |
| 4 | Step 8 (browser UI: live cards, highlights, click-to-scroll, Spanish labels, resume on reload) | — | NEEDS HUMAN | open `http://127.0.0.1:8765`, paste `tests/fixtures/sample_article.md`, Analizar; check items listed in plan Level 4 step 8 |
| 4 | Step 9 (real API key per provider: Probar → models, Guardar, run with that provider; wrong key → "clave inválida") | — | NEEDS HUMAN | needs the user's Anthropic / OpenAI / Google keys |
| 5 | k6 T1 ramp (`tests/load/smoke.js`) | — | NOT RUN | needs two real analyses running during a 2-minute ramp (subscription usage); script validated with `k6 inspect`. The 429 cap path is covered by `test_third_analysis_429` / `test_cap_allows_exactly_max_active` |

## Deviations from the plan
| # | Planned | Actual | Reason | Recommendation |
|---|---|---|---|---|
| 1 | `FindingResult` fields per Task 3 | added `sources: list[Source]` (`domain.py`, FindingResult); HTTP snapshot excludes source `content` (`analyses.py` `snapshot`) | E2E must re-verify each evidence quote against its source; keeping sources on the result avoids a second store | PLAN UPDATE NEEDED (record the field) |
| 2 | `graph.run` with `stream_mode="custom"` | added `run_with_results` (`stream_mode=["custom","updates"]`) in `graph.py`; `run` kept for custom events only | the registry needs each finding's `FindingResult`, which custom events don't carry | ACCEPTABLE |
| 3 | `POST …/test` returns `{models}` | returns `{ok, models, view}` / `{ok:false, error, view}` | the page re-renders from `view` after a test | ACCEPTABLE |
| 4 | Default CLI model `opus` (Q-7) | unchanged in app; integration tests use `haiku` (transport tests) and the E2E uses `sonnet` with `max_findings=5` (override `INVESTIGATOR_E2E_MODEL`) | limit subscription usage in tests | ACCEPTABLE |
| 5 | `uv init` output as-is | removed the generated `authors` entry (contained the git email) from `pyproject.toml` | keep personal data out of a file that will be committed | ACCEPTABLE |
| 6 | `tests/fixtures/sample_article.md` ~1,500 words | ~800 words, 6 checkable claims + 1 false (vitamin C) | enough findings for the E2E at lower cost | ACCEPTABLE |
| 7 | `factory.list_models` with 15 s timeout | also maps provider SDK errors by status code to `LLMAuthError` / `LLMError` (`llm/factory.py`) | `/test` must not leak SDK exception types; needed for EC-13 | ACCEPTABLE |
| 8 | DNS lookup inside `url_allowed` | moved to `resolve_host()` (`firecrawl.py`) | tests replace the resolver instead of patching asyncio's loop class | ACCEPTABLE |

## Blocked
None.

## Skills applied
- python: uv + lockfile; strict typing (mypy strict clean); Pydantic for structured data; `logging.getLogger(__name__)` with lazy args and no secrets; explicit timeouts on every network call and subprocess; bounded retries with jitter for transient errors only; bounded fan-out via semaphores; no fire-and-forget (task refs held, awaited on shutdown); `asyncio.to_thread` for file I/O; subprocess with an args list, no shell.
- claude-api: Anthropic via the official SDK `beta.messages.parse(output_format=…)`; default model `claude-opus-5-5`; no `thinking`/`temperature` parameters (400 on Opus 5.5 / removed in SDK 2.x); server-side refusal fallback `fallbacks="default"` with `server-side-fallback-2026-07-01`; `stop_reason == "refusal"` checked before reading output; typed exception chain most-specific first; SDK built-in retries (`max_retries=2`) instead of an own loop.

## Next step
Run `/validate investigator`. (Do not commit before `/validate` and `/review-code` pass.)

Notes:
- Firecrawl is still running (`docker compose -f D:\firecrawl\docker-compose.yaml stop` to stop it).
- `git init` created the repository on `main`; this branch has no commits yet, so `/validate` and `/review-code` should compare against an empty tree (everything is new).

## Fix round 1

**Generated**: 2026-12-02 23:30 (-04:00) · **Mode**: Fix · **Source**: `validation-report.md` (PASS WITH DEVIATIONS)

| Item | Change | Evidence | Status |
|---|---|---|---|
| VD-11 — a blocked search engine looks like "no sources found" | `graph.py:39` `SEARCH_EMPTY_WARNING`; `finalize` sets `analysis_done.search_warning` and logs WARNING `no sources for any finding` when the analysis has ≥ 1 finding result and none has a source (`graph.py:266-285`); UI appends the warning to the final status (`static/app.js:272-274`); README "Límites" note on DuckDuckGo blocking and SearXNG | unit: `test_no_sources_for_any_finding_warns_search_may_be_blocked`, `test_search_warning_absent_when_any_finding_has_sources`, `test_search_warning_absent_when_no_findings` (`tests/unit/test_graph.py`); live (real app + headless CLI `sonnet`): against a local stand-in that returns Firecrawl's blocked response `200 {"success":true,"data":[]}` → `analysis_done.search_warning` = the Spanish warning and log `WARNING investigator.graph no sources for any finding analysis_id=78caf0a4-… findings=1`; against real Firecrawl (search partly working) → sources found, `search_warning: null` | FIXED |
| VD-10 — Level 3 Firecrawl test fails (DuckDuckGo anti-bot) | not changed: environment, user decision pending | — | NOT FIXED (left for user) |

Plan change (approved by the user, "fix VD-11"): plan v3 adds EC-18 and a Plan Change Log row.

Also changed: `ai-tasks/investigator/load/t3_concurrency.py` and `stub_claude.py` (validation artifacts) reformatted so `ruff check .` / `ruff format --check .` stay clean.

### Validation (full Phase 4 rerun)
| Level | Command | Exit | Result |
|---|---|---|---|
| 1 | `uv run ruff check . && uv run ruff format --check . && uv run mypy` | 0 | PASS (45 files formatted; mypy 0 issues in 21 files) |
| 2 | `uv run pytest -q` | 0 | 124 passed / 0 failed / 0 skipped (5 integration deselected) |
| 3 | `uv run pytest -m integration tests/integration` | — | NOT RERUN — no change to integration-covered code paths except `finalize`, which the live runs above exercised; the Firecrawl live test still depends on VD-10 |
| 4 | live runs above | — | PASS |

### Next step
Run `/validate investigator` (re-run; VD-11 should show FIXED). VD-10 still needs your decision.

## Fix round 2

**Generated**: 2026-12-03T19:08-04:00
**Mode**: Fix (round 2) — source: `code-review-report.md` (CHANGES REQUESTED)
**Status**: COMPLETE
**Open items addressed**: CR-1, CR-2 (the blocking HIGH findings). MEDIUM/LOW follow-ups (CR-3–CR-16) were not in scope for this round; they remain open in the review report.

### CR-1 — evidence verification accepted altered quotes — FIXED
- **Change**: new `quotes.locate_exact` (`src/investigator/quotes.py:117`) matches only after normalisation (case, whitespace, quotes/dashes, markdown), with no fuzzy fallback. `filter_evidence` uses it (`src/investigator/graph.py:96`) and stores the matching **source slice** as the displayed quote (`graph.py:106`), never the model's wording. The fuzzy `locate` is still used for highlighting the model's quotes in the article (`graph.py:122`), where a near-miss only affects the highlight. The module docstring explains why.
- **Evidence**:
  - Before/after probe on `fakes.SOURCE_TEXT` with "not" inserted: `fuzzy verify (old rule): True | exact (new rule): None`.
  - New tests (all pass):
    - `test_graph.py::test_negated_near_copy_evidence_discarded`: the evidence is discarded and the verdict is `insufficient`.
    - `test_graph.py::test_displayed_evidence_quote_is_source_text`: the model wrote "BLEEDING   was more common"; the page shows "Bleeding was more common", which is a substring of the source.
    - `test_quotes.py::test_exact_locate_*`: four cases.
  - The live E2E (`tests/integration/test_e2e_live.py:118`) now asserts `ev.quote in source.content`. It passed against the real `claude` CLI and Firecrawl with at least one evidence item.
- **Behaviour change, accepted by design**: a model quote with a typo is now discarded as evidence; before, the fuzzy rule accepted it. This is stricter, which suits AC-3/EC-4 ("evidence quote not in source text → dropped").

### CR-2 — Gemini transport timeouts/connection errors escaped — FIXED
- **Change**: `src/investigator/llm/gemini_client.py:74-78`.
  - `httpx2.TimeoutException` (which also covers `ConnectTimeout`) maps to `LLMTimeoutError`, which is retryable.
  - Any other `httpx2.TransportError` maps to `LLMError(retryable=True)`.
  - Both go through the existing single retry with jitter.
- **Evidence**:
  - Real google-genai client pointed at a local socket (scratchpad `cr2_probe.py`):
    - a socket that accepts and never answers gives `LLMTimeoutError retryable=True cause=httpx2 ReadTimeout`;
    - a closed port gives `LLMTimeoutError … cause=httpx2 ConnectTimeout`.
    - Each was retried once (two "gemini transient error; retrying" log lines).
  - New tests (all pass):
    - `test_api_adapters.py::test_gemini_transport_timeout_mapped_and_retried`: `ReadTimeout` and `ConnectTimeout`, parametrised.
    - `::test_gemini_transport_timeout_twice_raises_timeout_error`.
    - `::test_gemini_connection_error_mapped_retryable`.

### Files (this round)
- Modified:
  - `src/investigator/quotes.py`
  - `src/investigator/graph.py`
  - `src/investigator/llm/gemini_client.py`
  - `pyproject.toml`
  - `uv.lock`
  - `tests/unit/test_quotes.py`
  - `tests/unit/test_graph.py`
  - `tests/unit/test_api_adapters.py`
  - `tests/integration/test_e2e_live.py`
- Unplanned but necessary (JUSTIFIED): `pyproject.toml`/`uv.lock` now declare `httpx2==2.17.0` explicitly.
  - The adapter now imports it directly; before, it was only a transitive dependency of google-genai and anthropic.
  - The pin matches the version already locked, so no new package was installed.

### Validation commands (full re-run)
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run python -m compileall -q src` | 0 | PASS | |
| 1 | `uv run ruff check src tests` / `uv run ruff format --check src tests` | 0 / 0 | PASS | |
| 1 | `uv run mypy src` | 0 | PASS | 19 files, no issues |
| 2 | `uv run pytest tests/unit -q` | 0 | 134/0/0 | was 124; +10 new tests |
| 3 | `uv run pytest tests/integration -v -m integration` | 1 | 4 passed / 1 failed | Real Firecrawl (Docker) and real `claude` CLI. The failure is `test_live_search_returns_sources`: Firecrawl returned `[]`, and its log has 15 "Blocked by anti-bot measures" lines in the last 3 min. This is the DuckDuckGo environment issue (CR-16 / VD-10), not this change. `test_e2e_live` PASSED. |
| 4 | Browser UI check; real API keys | — | NEEDS HUMAN | Unchanged from earlier rounds. CR-2 was exercised with the real SDK against local sockets, not a real Google key. |
| 5 | `uv run --with pip-audit pip-audit` | 0 | PASS | No known vulnerabilities |

### Not run / simulated
- No real Google API call: a key is needed (Level 4 step 9). The transport failures were reproduced against local sockets with the real google-genai/httpx2 stack.
- Performance tests T1/T3 were not re-run. Neither fix touches request handling or concurrency. `locate_exact` does less work than `verify`, since it has no fuzzy pass.

### Next step
Run `/validate investigator`, then `/review-code investigator` (Delta mode). Do not commit before both pass.

## Fix round 3

**Generated**: 2026-12-03 21:30 (-04:00)
**Mode**: Fix (round 3) — source: `code-review-report.md` (CHANGES REQUESTED, 2026-12-03 21:05)
**Status**: COMPLETE
**Open items addressed**: CR-17, the only blocking finding. The non-blocking findings CR-3–CR-16 and CR-18–CR-21 were not in scope and remain open in the review report. CR-18, the evidence word-boundary and minimum-length gap, was recommended for this round but not requested.

### CR-17 — malformed or truncated structured output escaped the SDK adapters — FIXED
- **Changes**:
  - **Anthropic** (`src/investigator/llm/anthropic_client.py:69`): `except ValueError` after the SDK handlers maps to `LLMResponseError`, with a WARNING log giving the model and the exception type only, no content. This covers pydantic `ValidationError`, which `beta.messages.parse` raises before `stop_reason` is visible.
  - **OpenAI** (`src/investigator/llm/openai_client.py:54`): the same mapping for `responses.parse`.
  - **Gemini** (`src/investigator/llm/gemini_client.py`):
    - `ClientError` 408 is now retryable (`:71`).
    - Any other `genai_errors.APIError` becomes a retryable `LLMError` (`:74`).
    - `httpx2.HTTPError` (redirect loops, undecodable bodies; not a `TransportError`) becomes a retryable `LLMError` (`:81`).
    - `ValueError` (`JSONDecodeError` from a non-JSON 200, `UnknownApiResponseError`) becomes `LLMResponseError` (`:84`).
  - `LLMResponseError` is not in `PROVIDER_LEVEL_ERRORS` (`llm/base.py:50`), so `graph.investigate` turns it into a `finding_error` for that finding only (AC-9).
- **Evidence**:
  - Reviewer B's `httpx2.MockTransport` probe (`%TEMP%\rvb\t1.py`): before the fix all three cases raised `pydantic_core.ValidationError`. After the fix:
    - `anthropic` (max_tokens, truncated JSON) → `LLMResponseError`
    - `anthropic prose` → `LLMResponseError`
    - `openai` (incomplete) → `LLMResponseError`
  - Gemini against a real local HTTP server returning `200 text/html`: before, `json.decoder.JSONDecodeError`; after, `LLMResponseError` "Google devolvió una respuesta que no se pudo interpretar", with the WARNING `gemini unparseable response model=gemini-x error=JSONDecodeError`.
- **New tests** (all pass):

  | Test | Covers |
  |---|---|
  | `test_api_adapters.py::test_anthropic_unparseable_output_is_response_error[truncated,prose]` | real Anthropic SDK through `httpx2.MockTransport` |
  | `::test_openai_truncated_output_is_response_error` | real OpenAI SDK, `status: incomplete` |
  | `::test_gemini_non_json_200_is_response_error` | real google-genai client with a mock `httpx_async_client`. If the mock were bypassed, the call would reach Google with key `k` and fail as `ClientError`, not `LLMResponseError`, so the test fails if the transport isn't the mock |
  | `::test_gemini_408_is_retried` | 408 retried once |
  | `::test_gemini_redirect_loop_mapped_retryable` | `TooManyRedirects` → retryable `LLMError` |
  | `test_graph.py::test_unparseable_output_on_one_call_is_finding_error` | `LLMResponseError` → `finding_error` per finding, and the analysis completes with `errors == 2` |

### Files (this round)
- Modified:
  - `src/investigator/llm/anthropic_client.py`
  - `src/investigator/llm/openai_client.py`
  - `src/investigator/llm/gemini_client.py`
  - `tests/unit/test_api_adapters.py`
  - `tests/unit/test_graph.py`
- No new dependencies. `openai` and `google.genai` were already dependencies; the tests import them directly.

### Validation commands (full re-run)
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run python -m compileall -q src` | 0 | PASS | |
| 1 | `uv run ruff check . && uv run ruff format --check . && uv run mypy` | 0 | PASS | 46 files formatted; mypy strict 0 issues in 21 files |
| 2 | `uv run pytest -q -p no:cacheprovider` | 0 | 141/0/0 | was 134; +7 test cases |
| 3 | `uv run pytest -m integration tests/integration -q -p no:cacheprovider` | 1 | 4 passed / 1 failed | `test_e2e_live` and the 3 live CLI tests passed. `test_live_search_returns_sources` failed because Firecrawl returned `[]`, with 10 "Blocked by anti-bot measures" lines in its log over 3 min. This is the DuckDuckGo environment issue (CR-16), not this change, which touches no Firecrawl or graph search code |
| 4 | Browser UI; real API keys | — | NEEDS HUMAN | Unchanged. The CR-17 paths were exercised with the real SDKs against mock or local transports, not real provider keys |
| 5 | k6 T1 / T3 | — | NOT RUN | Error mapping inside the adapters only; no change to routes, SSE, cap, settings or semaphores |

### Not run / simulated
- No real provider produced a truncated response. The SDK responses were mocked at the HTTP layer, so each SDK's own parse and validation code ran.

### Next step
Run `/validate investigator`, then `/review-code investigator`. Do not commit before both pass.

## Fix round 4

**Generated**: 2026-12-03 23:10 (-04:00)
**Mode**: Fix (round 4), on optional follow-ups. The review was APPROVED with nothing blocking; the user chose the scope **CR-18, CR-22, CR-23** when asked at the start of this run.
**Branch**: `feature/investigator` @ `dee995e` + uncommitted changes
**Status**: COMPLETE
**Not in scope (still open)**: CR-3–CR-16, CR-19–CR-21, CR-24–CR-27. CR-24 is partly addressed for Anthropic only: its broad `except ValueError` was removed, and validation now catches `pydantic.ValidationError` and logs `stop_reason` and `request_id`. OpenAI and Gemini are unchanged.

### CR-18 — evidence accepted any substring (sub-word, truncated, one-word quotes) — FIXED
- **Change**: `src/investigator/quotes.py`
  - `locate_exact` (`:129`) now accepts only matches that start and end on word boundaries in the normalised text (`_on_word_boundaries`, `:123`). It scans later occurrences, so a whole-word match after a sub-word one is still found.
  - New `evidence_span` (`:184`) requires at least `MIN_EVIDENCE_WORDS = 4` normalised words (`:24`) and widens the match with `sentence_bounds` (`:153`). That function extends to the containing sentence: `.`, `!` or `?` followed by whitespace, or a newline, so decimals are unaffected. It is capped at 300 characters on each side.
  - `filter_evidence` uses `evidence_span` (`src/investigator/graph.py:97`). The displayed quote is the full source sentence, so a quote cut short of "not" shows the "not".
- **Evidence**: probe (scratchpad `ev_probe.py`):

  | Quote | Result |
  |---|---|
  | `'associated with an increase in'` | `'The drug was not associated with an increase in mortality.'` |
  | `'significant'` | `None` |
  | `'effect was significant in'` against "insignificant" | `None` |
  | 800-word filler run | context capped |

- **Tests** (all pass):
  - `test_quotes.py::test_exact_locate_requires_word_boundaries`
  - `::test_exact_locate_finds_later_whole_word_occurrence`
  - `::test_evidence_span_shows_the_negated_sentence`
  - `::test_evidence_span_requires_min_words`
  - `::test_sentence_bounds_ignores_decimal_points_and_caps_context`
  - `test_graph.py::test_evidence_quote_length_and_word_boundaries[one-word,short,starts-mid-word,four-whole-words-kept]`. The mid-word case "eduction in the risk" is a substring of the source after normalisation, but it is rejected.
  - `test_graph.py::test_truncated_quote_is_shown_with_its_whole_sentence`
- **Live**: `test_e2e_live` (real `claude` CLI + Firecrawl) PASSED under the stricter rule. It asserts at least one verified evidence item, and each displayed quote is a substring of its source.

### CR-22 — Anthropic refusal with text reported as a schema error — FIXED
- **Change**: `src/investigator/llm/anthropic_client.py`
  - It now calls `beta.messages.create` (`:47`) with `output_config={"format": {"type": "json_schema", "schema": anthropic.transform_schema(schema)}}`. This is the claude-api skill's documented raw-schema form, replacing `beta.messages.parse`.
  - It checks `stop_reason` first: refusal → `LLMRefusalError` (`:78`), `max_tokens` → `LLMResponseError` "quedó truncada" (`:82`).
  - It then validates the first `BetaTextBlock` with `schema.model_validate_json` (`:88`). A `pydantic.ValidationError` maps to `LLMResponseError` "no cumplen el esquema", with a WARNING log of `stop_reason` and `request_id`.
  - Fix round 3's `except ValueError` was removed from this adapter.
- **Evidence**:
  - `MockTransport` probe through the real SDK: a refusal carrying text → `LLMRefusalError` (before: `LLMResponseError` "…esquema (posiblemente truncados)").
  - The captured request body has keys `fallbacks, max_tokens, messages, model, output_config, system`; `output_config.format` holds the JSON schema; the `anthropic-beta: server-side-fallback-2026-07-01` header is present; there is no `output_format` key. This is the same wire shape `parse()` sent.
- **Tests**:
  - `test_api_adapters.py::test_anthropic_refusal_with_text_is_refusal_through_sdk`
  - `::test_anthropic_truncated_output_says_truncated`
  - `::test_anthropic_prose_is_schema_error_not_truncation`
  - The existing CR-17 tests `test_anthropic_unparseable_output_is_response_error[truncated,prose]` still pass.
- **Not verified live**: no Anthropic API key on this machine (Level 4 step 9).

### CR-23 — invalid Gemini key shown as "Error de Google (400)" — FIXED
- **Change**: `src/investigator/llm/gemini_client.py`
  - `_is_invalid_key` (`:29`) recognises `status == "UNAUTHENTICATED"`, or a 400 whose details contain `API_KEY_INVALID`.
  - The `ClientError` branch maps it to `LLMAuthError` (`:68`), so the analysis fails with "La clave de Google fue rechazada; revísela en Configuración". That is a provider-level error with no retry.
- **Tests**:
  - `test_api_adapters.py::test_gemini_invalid_key_400_is_auth_error`, using the documented error body; it asserts one attempt.
  - `::test_gemini_other_400_is_not_auth_error`
- **Not verified live**: Google's actual error body for a bad key. Check it during Level 4 step 9.

### Existing tests changed
- `test_api_adapters.py`:
  - `test_anthropic_returns_parsed_output`
  - `test_anthropic_passes_fallbacks_default`
  - `test_anthropic_refusal_raises`
  - `test_anthropic_auth_error_mapped` (via the `_anthropic_with` helper)

  The fake moved from `beta.messages.parse` to `beta.messages.create`, because the adapter calls a different SDK method (CR-22). The assertions are kept and translated:
  - the schema check now compares `output_config.format.schema` with `transform_schema(Answer)` instead of `output_format is Answer`;
  - model, system, no `temperature`/`thinking`, `fallbacks`, betas, refusal and auth are unchanged.
- `test_graph.py::test_displayed_evidence_quote_is_source_text`: the expected display changed from `"Bleeding was more common"` to `"Bleeding was more common."`, the whole source sentence. This is the intended CR-18 behaviour, and the requirement still holds: the displayed text is the source's words and a substring of the source.

### Files (this round)
- Modified:
  - `src/investigator/quotes.py`
  - `src/investigator/graph.py`
  - `src/investigator/llm/anthropic_client.py`
  - `src/investigator/llm/gemini_client.py`
  - `tests/unit/test_api_adapters.py`
  - `tests/unit/test_graph.py`
  - `tests/unit/test_quotes.py`
  - `README.md` (intro now says evidence quotes must be whole words, at least four, and are shown in their full sentence)
- No new dependencies. `pydantic` and `anthropic` are already direct dependencies.

### Deviations (this round)
| # | Planned | Actual | Reason | Recommendation |
|---|---|---|---|---|
| 1 | Plan Task 6: Anthropic via `beta.messages.parse(output_format=…)` | `beta.messages.create(output_config.format=…)` + `model_validate_json` (`anthropic_client.py:47,88`) | CR-22: `parse` validates inside the SDK and hides `stop_reason` | PLAN UPDATE NEEDED |
| 2 | Plan quote-matching row / AC-3: evidence quote verified in the source | Whole-word exact match, ≥ 4 words, displayed as the full sentence (`quotes.py:184`) | CR-18 | PLAN UPDATE NEEDED (extends VD-15) |
| 3 | google-genai row: 401/403 → auth | also 400 `API_KEY_INVALID` / `UNAUTHENTICATED` → auth (`gemini_client.py:29,68`) | CR-23 | PLAN UPDATE NEEDED (extends VD-16/VD-17) |

### Validation commands (full re-run)
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run python -m compileall -q src` | 0 | PASS | |
| 1 | `uv run ruff check . && uv run ruff format --check . && uv run mypy` | 0 | PASS | 46 files formatted; mypy strict 0 issues in 21 files |
| 2 | `uv run pytest -q -p no:cacheprovider` | 0 | 156/0/0 | was 141; +15 test cases |
| 3 | `uv run pytest -m integration tests/integration -q -p no:cacheprovider` | 1 | 4 passed / 1 failed | `test_e2e_live` and the 3 live CLI tests PASSED. `test_live_search_returns_sources` FAILED: Firecrawl returned `[]`, with 14 "Blocked by anti-bot measures" log lines in 3 min. This is the DuckDuckGo environment issue (CR-16), not a code change; `firecrawl.py` was not touched |
| 4 | Browser UI; real API keys | — | NEEDS HUMAN | Step 9 should also confirm the real Gemini bad-key body (CR-23) and one real Anthropic call through `create` + `output_config` (CR-22) |
| 5 | k6 T1 / T3 | — | NOT RUN | No change to routes, SSE, cap, settings or semaphores |

### Next step
Run `/validate investigator`, then `/review-code investigator`. Do not commit before both pass.

## Fix round 5

**Generated**: 2026-12-04 00:40 (-04:00)
**Mode**: Fix (round 5) — optional follow-ups from the APPROVED review; the user chose the scope **CR-28, CR-29, CR-30** when asked at the start of this run
**Branch**: `feature/investigator` @ `8830a84` + uncommitted changes
**Baseline**: `8830a84` — clean tree, 156 unit passed (from the review at that HEAD)
**Status**: COMPLETE
**Not in scope (still open)**: CR-3–CR-16, CR-19–CR-21, CR-24–CR-27

### CR-28 — the sentence display dropped an earlier negation at a line break or abbreviation — FIXED
- **Change** in `src/investigator/quotes.py`:
  - A newline ends a sentence only before a blank line or the start of a markdown block such as a list item, heading, quote or table (`_is_paragraph_break`, `:199`; `_BLOCK_START_RE`, `:73`). A single newline is treated as a hard wrap.
  - A `.` is not a sentence end:
    - after a known abbreviation: "et al.", "Fig.", "Dr.", "e.g.", "vs." and others (`_ABBREVIATIONS`, `:42`; `_word_before`, `:212`);
    - before a lower-case word (`_is_sentence_end`, `:219`).
  - `sentence_bounds` (`:238`) now also returns `cut_left` and `cut_right`.
  - New `evidence_display` (`:298`) prefixes or suffixes `…` where the 300-character cap cut the sentence.
  - `filter_evidence` uses it (`src/investigator/graph.py:97`).
- **Evidence**: reproduced the reviewer's inputs before fixing, then re-ran a probe after:

  | Input | Displayed after the fix |
  |---|---|
  | `"The drug was not\nassociated with …"` | the whole sentence, including "not" |
  | `"… by Smith et al. in adults with diabetes."` | the whole sentence |
  | `"Fig. 2"`, `"Dr. Smith"` | the sentence is not split |
  | negation 400 characters earlier | `"… very … associated with any increase in deaths."` |

- **Tests**:
  - `test_quotes.py::test_evidence_display_keeps_the_whole_sentence`, with cases hard-wrap, et-al, fig, dr, paragraph and list-item.
  - `test_quotes.py::test_evidence_display_marks_capped_context`.

### CR-29 — evidence from unspaced scripts (Chinese, Japanese, Thai) was always rejected — FIXED
- **Change** in `quotes.py`:
  - A quote counts as long enough with 4 or more whitespace-separated words, or with 12 or more characters of an unspaced script (`_long_enough`, `:275`; `MIN_UNSPACED_CHARS`, `:25`; `_UNSPACED_RE`, `:40`).
  - Characters of those scripts don't take part in word-boundary checks (`_is_word_char`, `:170`).
  - `。`, `！` and `？` end a sentence (`_FULLWIDTH_END`, `:29`).
- **Tests**:
  - `test_quotes.py::test_evidence_in_unspaced_scripts_counts_characters`, with cases chinese-12-chars (accepted), chinese-too-short (rejected) and thai (accepted).
  - `::test_evidence_display_ends_at_fullwidth_stop`.

### CR-30 — the Gemini bad-key check matched the reason code anywhere in the error text — FIXED
- **Change**: `_is_invalid_key` (`src/investigator/llm/gemini_client.py:29-42`) now reads only the structured `error.details[].reason == "API_KEY_INVALID"`. The `UNAUTHENTICATED` status check is unchanged.
- **Tests**:
  - `test_api_adapters.py::test_gemini_other_400_is_not_auth_error`, parametrised with cases plain, reason-only-in-message and other-reason.
  - New `::test_gemini_unauthenticated_is_auth_error`.
  - The existing `test_gemini_invalid_key_400_is_auth_error` still passes.

### Existing tests changed
- `test_quotes.py::test_sentence_bounds_ignores_decimal_points_and_caps_context`: unpacks the new 4-tuple. It now also asserts no cut flags for a whole sentence and both flags when the context is capped. That's stronger, not weaker.
- `test_api_adapters.py::test_gemini_other_400_is_not_auth_error`: the single case became 3 parametrised cases. The original body is kept as `plain`.
- `tests/integration/test_e2e_live.py`: the "evidence quote appears in its source" assertion now strips the `…` cap markers (CR-28) before checking it is a substring of the source. The check is otherwise unchanged.

### Files (this round)
- Modified:
  - `src/investigator/quotes.py`
  - `src/investigator/graph.py`
  - `src/investigator/llm/gemini_client.py`
  - `tests/unit/test_quotes.py`
  - `tests/unit/test_api_adapters.py`
  - `tests/integration/test_e2e_live.py`
- No new dependencies.
- No README change: its description, "palabras completas, al menos cuatro … la frase completa", still holds for spaced scripts. The character rule for unspaced scripts and the `…` marker are implementation detail.

### Deviations (this round)
| # | Planned | Actual | Reason | Recommendation |
|---|---|---|---|---|
| 1 | Quote-matching row / AC-3 (extended by VD-15) | Sentence detection with abbreviations and paragraph breaks; `…` marks capped context; character minimum for unspaced scripts (`quotes.py:199-305`) | CR-28, CR-29 | PLAN UPDATE NEEDED (extends VD-15) |
| 2 | Gemini auth mapping (extended by VD-17) | Structured reason only (`gemini_client.py:29-42`) | CR-30 | ACCEPTABLE |

### Validation commands (full re-run)
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run python -m compileall -q src/investigator`; `uv run ruff check .`; `uv run ruff format --check .`; `uv run mypy` | 0 | PASS | 46 files formatted; mypy strict reports 0 issues in 21 files |
| 2 | `uv run pytest -q -p no:cacheprovider` | 0 | 170 / 0 / 0 | Was 156; 14 new test cases. One of 5 runs had `test_large_text_is_fast` fail on timing. That test exercises `quotes.verify`/`locate`, which this round didn't change, and 5 isolated runs took 0.28–0.47 s against a 0.5 s budget. This is the known CR-5 flake, pre-existing |
| 3 | `uv run pytest -m integration tests/integration -q -p no:cacheprovider` | 1 | 4 passed / 1 failed | `test_live_search_returns_sources` failed. Firecrawl returned `[]`, with 12 "Blocked by anti-bot" log lines: the DuckDuckGo environment gap (CR-16); `firecrawl.py` was not changed. `test_e2e_live` passed, and passed again after its assertion change (40.9 s), with at least 1 verified evidence item |
| 4 | Browser UI; real API keys | — | NEEDS HUMAN | Unchanged |
| 5 | k6 T1 / T3 | — | NOT RUN | No change to routes, SSE, cap, settings or semaphores |

### Next step
Run `/validate investigator`.
