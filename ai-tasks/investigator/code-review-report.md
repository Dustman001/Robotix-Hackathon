# Code Review Report: investigator

**Generated**: 2026-12-03 22:20 (-04:00)
**Reviewer**: AI Code Review (two independent subagents, Sonnet — A: Phases 4–6, B: Phases 7–8)
**Mode**: Full (re-run) — still no commit to diff from; reviewers focused on Fix round 3 (CR-17) and re-checked every open finding
**Base**: none — new repository, no commits (`base-ref.sh` exit 2); reviewed against an empty tree
**Reviewed**: unborn HEAD on `feature/investigator` + uncommitted changes (all files untracked)
**Overall Status**: APPROVED

## Gates

| Gate | Command | Exit | Result (vs base) |
|---|---|---|---|
| Build | `uv run python -m compileall -q src/investigator` | 0 | PASS — 0 warnings |
| Tests (unit) | `uv run pytest -q -p no:cacheprovider` | 0 | 141 passed / 0 failed / 0 skipped (5 integration deselected by marker) |
| Tests (integration) | `uv run pytest -m integration tests/integration -q -p no:cacheprovider` | 1 | 4 passed / 1 failed — `test_live_search_returns_sources`: Firecrawl returned `[]`, 8 "Blocked by anti-bot measures" lines in its log during the run. Environmental (recorded environment gap in validation-report.md: DuckDuckGo blocks intermittently), not a code failure: the same code passed 5/5 in `/validate` at 21:4x, and this test's code path (`firecrawl.py`) is unchanged since. Tracked by CR-16. `test_e2e_live` (real CLI + Firecrawl) passed |
| Changed-line coverage | `uv run --with pytest-cov pytest --cov=investigator --cov-report=term -q -p no:cacheprovider` | 1 | 91% total (= changed-line; all lines new). Adapters: anthropic 78%, openai 79%, gemini 83%. Exit 1 = `test_large_text_is_fast` fails under coverage tracing (confirmed by rerunning `tests/unit` under coverage; CR-5) |
| Lint / format | `uv run ruff check .`; `uv run ruff format --check .` | 0 / 0 | 0 errors; 46 files formatted |
| Type check | `uv run mypy` (strict) | 0 | 0 errors in 21 files |
| Vulnerable packages | `uv run --with pip-audit pip-audit --progress-spinner off` | 0 | No known vulnerabilities |
| Performance tests (from /validate) | see validation-report.md | — | T1 ramp: PASS up to 20 VUs (p95 3.64 ms, 0% errors; saturation not reached) · T2: NOT REQUIRED · T3: PASS 3/3 · T4: NOT REQUIRED · T5–T7 not selected. Carried over (user's choice, 2026-12-03) — Fix rounds 2–3 didn't touch what T1/T3 measure. LLM stubbed |

Baseline: greenfield (`baseline.txt`: nothing pre-existing).
Pre-existing (not introduced by this change): none.
Not executed: none.
Environment gaps: Firecrawl's DuckDuckGo search backend blocks intermittently (recorded in validation-report.md). Permanent fix: configure SearXNG in `D:\firecrawl\.env` (`SEARXNG_ENDPOINT`) and make the live test skip with a reason on a detected block (CR-16).
Test projects outside the solution: n/a (single pytest project).
Tracked files changed by gates and restored: none (no tracked files). `.coverage` written by the coverage gate was deleted.

## Acceptance criteria trace

Reused from `validation-report.md` (2026-12-03 21:50, current code). Reviewer A spot-checked AC-9 (the criterion Fix round 3 touched):

| # | Criterion | Implemented at | Proven by test | Status |
|---|---|---|---|---|
| AC-1–AC-8, AC-10–AC-12 | as in validation report | as in validation report | as in validation report | MET (carried over; AC-1/6/12 visual or real-key parts NEEDS HUMAN). AC-3 caveat: CR-18 |
| AC-9 | Provider-level failure fails the analysis; per-finding failures isolated | `graph.py:180`, `llm/base.py:50`, adapters `anthropic_client.py:69`, `openai_client.py:54`, `gemini_client.py:71-88` | `test_unparseable_output_on_one_call_is_finding_error`, `test_anthropic_unparseable_output_is_response_error[truncated,prose]`, `test_openai_truncated_output_is_response_error`, `test_gemini_non_json_200_is_response_error`; reviewer A's probe: 14 malformed-response shapes across the 3 SDKs all mapped | MET (was PARTIAL: CR-17). Message accuracy caveats: CR-22, CR-23 |

## Findings

No CRITICAL or HIGH findings. MEDIUM findings are recommended follow-ups.

### CR-22. [MEDIUM] An Anthropic refusal that includes text is reported as a schema error, not a refusal — CONFIRMED
- **File**: `src/investigator/llm/anthropic_client.py:69-75` (`except ValueError`) vs the refusal check after it
- **Category**: correctness / failure handling (residue of CR-17)
- **Failure scenario**: Anthropic returns `stop_reason: "refusal"` with a text block ("I can't help with that."). `beta.messages.parse` fails validation inside the SDK, so the new handler raises `LLMResponseError` "datos que no cumplen el esquema (posiblemente truncados)" before `stop_reason` is read; the refusal branch and its category log are dead code whenever the refusal carries text. On extraction the analysis fails with a misleading message.
- **Evidence**: `httpx2.MockTransport` probe (run by me): `refusal+text -> LLMResponseError | Anthropic devolvió datos que no cumplen el esquema (posiblemente truncados)`; reviewer A: refusal with empty content → `LLMRefusalError`.
- **Fix**: call `beta.messages.create` with the output format, check `stop_reason`/`stop_details` first (refusal, then `max_tokens`), then `schema.model_validate_json` the text block; test refusal-with-text through the SDK.

### CR-23. [MEDIUM] An invalid Gemini key surfaces as "Error de Google (400)" instead of an auth error — CONFIRMED (mock; live response shape not verified)
- **File**: `src/investigator/llm/gemini_client.py:60-71` (only 401/403 → `LLMAuthError`)
- **Category**: failure handling / operability
- **Failure scenario**: Google answers a bad API key with HTTP 400 `INVALID_ARGUMENT` / reason `API_KEY_INVALID` (documented behaviour), not 401. The extraction call raises a plain `LLMError`, so the analysis fails with "Error de Google (400)" and the user never sees "clave rechazada; revísela en Configuración". Probar (via `list_models`) does say the key is invalid, so the two paths disagree.
- **Evidence**: reviewer B mocked `generate_content` raising `ClientError(400, {…"reason": "API_KEY_INVALID"…})` → `LLMError retryable=False "Error de Google (400)"`; the code never inspects `err.status`/`err.details` (read by me at `gemini_client.py:60-71`).
- **Fix**: map 400 with `API_KEY_INVALID` in `err.details`/`err.message` (or `status == "UNAUTHENTICATED"`) to `LLMAuthError`; add a test. Confirm the details shape with a real bad key during the Level 4 step 9 check.

### CR-3. [MEDIUM] CPU-heavy quote matching blocks the event loop — CONFIRMED (measured)
- **File**: `src/investigator/graph.py:121-122` (`extract_findings` loop), `graph.py:92`, `quotes.py:106-146`
- **Category**: performance / resources
- **Failure scenario**: a 200k-char article with 25 findings whose quotes need the fuzzy path. `locate` re-normalises the whole article on each call and runs up to 200 `SequenceMatcher` passes, all on the event loop. Measured: 25 locates → 2.7 s max loop lag (A); 1,500-char quote → 2.9 s per call (B); an 800-char quote over repetitive text → 42 s (A). Meanwhile every request, SSE stream and the other analysis freeze.
- **Rule**: python skill §3 (no blocking work in a coroutine; CPU-bound work to an executor).
- **Fix**: normalise the article once per analysis; run the locate loop and `filter_evidence` in `asyncio.to_thread`; cap quote length for the fuzzy path (e.g. 600 chars) and lower `MAX_ANCHORS`.

### CR-4. [MEDIUM] Highlights misaligned when the article contains astral characters — CONFIRMED
- **File**: `src/investigator/quotes.py:93` / `graph.py:122` (Python code-point offsets) → `static/app.js:111-131` (UTF-16 `slice`)
- **Category**: correctness (UI)
- **Failure scenario**: an article pasted from a PDF with math italics (𝑝, 𝜇) or emoji before a quote; each character shifts the highlight by one and can split a surrogate pair. Reviewer B: server span (41,84), JS slice gives `". Mortality fell by 20% in the treated grou"`; the true UTF-16 span is 42–86.
- **Fix**: emit UTF-16 offsets from the server (`len(text[:i].encode("utf-16-le")) // 2`) or convert with `Array.from` on the client; add a test with a non-BMP character.

### CR-5. [MEDIUM] `test_large_text_is_fast` is flaky — CONFIRMED
- **File**: `tests/unit/test_quotes.py:62-68`
- **Category**: test-quality
- **Failure scenario**: a 0.5 s wall-clock budget against ~0.27 s idle time; it failed 1 of 3 standalone runs and under coverage. A red CI or gate on an unchanged tree.
- **Fix**: assert something structural (normalise once per text; bounded fuzzy work), or raise the budget well above noise (≥ 5 s) and pair it with CR-3's fix.

### CR-6. [MEDIUM] Refusal-fallback beta sent for every Anthropic model — PLAUSIBLE
- **File**: `src/investigator/llm/anthropic_client.py:41-49` (docstring line 5 says "Opus/Sonnet 5.x only")
- **Category**: correctness / contract
- **Failure scenario**: the user picks a model from `models.list()` that doesn't support `fallbacks="default"` (e.g. `claude-haiku-4-5`); if the API rejects it, every call returns 400 and every analysis fails "Error de Anthropic (400)".
- **Rule**: claude-api skill — the default fallback applies to Fable 5.x, Opus 5.5/5 and Sonnet 5.5.
- **Fix**: send the beta and `fallbacks` only for supported model ids; test both branches.

### CR-7. [MEDIUM] SSRF guard runs after Firecrawl already fetched the page — PLAUSIBLE
- **File**: `src/investigator/firecrawl.py:121` (search with `scrapeOptions` makes Firecrawl fetch every result) and `:161` (`url_allowed` on `item["url"]` only)
- **Category**: security (design)
- **Failure scenario**: a public result redirects to a private address; Firecrawl fetches it, and if the reported `url` is the original public one, the internal content passes the guard and goes to the LLM and the UI. Blind GETs to internal services can't be blocked by the app. The plan's threat row overstates the control.
- **Fix**: also check the final URL (`metadata.sourceURL`) and drop on mismatch; document that Firecrawl's egress restrictions are the real control (or search without scraping and scrape only allowed URLs). Verify Firecrawl's redirect reporting first.

### CR-18. [MEDIUM] Evidence verification accepts any substring — truncated, sub-word or one-word quotes count as verified — CONFIRMED
- **File**: `src/investigator/quotes.py:117-127` (`locate_exact`), used at `graph.py:96`
- **Category**: correctness / security (prompt-injection guard; residue of CR-1)
- **Failure scenario**: source "The drug was not associated with an increase in mortality."; the model (or an injected page steering it) returns stance `supports`, quote "associated with an increase" — it matches exactly, the page shows it as verified evidence, and `enforce_verdict` keeps "supported". Sub-word matches also pass ("significant" inside "insignificant", "men" inside "women"), and there is no minimum length (`quote: "a"` verifies).
- **Evidence**: `uv run python -c "...quotes.locate_exact(q, t)..."` → `'significant' -> 'significant'`, `'associated with an increase' -> 'associated with an increase'`, `'men' -> 'men'` (run by me); reviewer B: `locate_exact("a", src) -> (1, 2)`.
- **Rule**: plan AC-3 / EC-4 / EC-17 (verified evidence is the guard against injected verdicts).
- **Fix**: require the match to start and end on word boundaries in the normalised text, and a minimum evidence length (e.g. ≥ 4 words / 25 chars); preferably display the whole containing sentence so a dropped "not" is visible. Tests: one-word, mid-word and truncated-negation quotes are discarded.

### CR-19. [MEDIUM] Stacked retries with no overall deadline let a provider outage hold the 4 LLM slots for very long — CONFIRMED by code
- **File**: `src/investigator/llm/base.py:70` (`LimitedLLM` holds the semaphore across the whole `generate`), `anthropic_client.py:36` / `openai_client.py:29` (`max_retries=2`, `timeout=180`), `gemini_client.py:39-47`
- **Category**: resources / operability (widens CR-15)
- **Failure scenario**: the API hangs. Anthropic/OpenAI: up to 3 × 180 s + backoff ≈ 9 min per call holding a slot; Gemini: 2 × 180 s + 5–7 s. With 25 findings × 2 calls on 4 slots, both active analyses show no progress for an hour or more before every finding has failed; no analysis deadline or fail-fast.
- **Fix**: retry in the adapter outside the semaphore (SDK `max_retries` 0–1), release the slot before sleeping, and fail the analysis as provider-level after N consecutive `LLMTimeoutError`s (or cap analysis wall time).

### CR-16. [MEDIUM] The live Firecrawl test fails whenever DuckDuckGo rate-limits, which the E2E test itself triggers — CONFIRMED
- **File**: `tests/integration/test_firecrawl_live.py`
- **Category**: test-quality
- **Failure scenario**: running the integration suite in its default order: the E2E's ~10 searches set off DuckDuckGo's anti-bot block, and the Firecrawl test that runs next gets `success:true, data:[]` and fails. It happened in 2 of 3 suite runs today.
- **Fix**: when Firecrawl returns zero results, check its log or response for the block and `pytest.skip` with the reason (or run the Firecrawl test first and space the searches); recommend SearXNG in Firecrawl for reliable runs.

### LOW findings
- **CR-8** (CONFIRMED) — `security.py:45` only checks Origin/Sec-Fetch-Site on unsafe methods, so any web page can `<img src="http://127.0.0.1:8765/api/config/cli-status">` and spend a real `claude -p` probe per minute (`app.py:282`, `claude_cli.py:163`). Fix: reject `Sec-Fetch-Site: cross-site` on non-navigation GETs, or make the probe a POST.
- **CR-9** (CONFIRMED by trace) — Probar race: `app.py:249-262` compares against the key read before the 15 s `list_models` await; saving a new key meanwhile marks it valid with the old key's models. Fix: compare with the current key inside the store lock.
- **CR-11** — CLI stderr discarded (`claude_cli.py:112,130`); failures log only the exit code. Fix: log a truncated stderr tail.
- **CR-15** — the CLI's rate-limit retry sleeps 10–13 s while holding one of the 4 shared LLM slots (`claude_cli.py` retry inside `LimitedLLM`); since Fix round 2 the Gemini retry does the same (`gemini_client.py:39-47` inside `LimitedLLM`, `llm/base.py:70`) — see CR-19 for the wider effect; also the stale docstring in `anthropic_client.py:5` (CR-6).
- **CR-20** (CONFIRMED, new) — the displayed evidence slice can start or end inside markdown and include a link URL: quote "study shows" on `see [study](http://a.com/x) shows` displays `study](http://a.com/x) shows` (`quotes.py:94-98` `_to_original`, shown via `graph.py:106`). Text-only rendering, so no XSS. Fix: extend the span to balanced markdown or strip markdown from the displayed slice.
- **CR-21** (PLAUSIBLE, new) — `prompts.py:62` interpolates source `url` and `content` raw into `<source id=… url=…>…</source>`; a hostile page can close the tag and forge another source block. Evidence is still checked against the real content by id, so the impact is limited to steering the model's stance/verdict text. Fix: escape `<`/`>` in content and `"` in URLs.
- **CR-24** (CONFIRMED message / PLAUSIBLE swallowing, new) — `except ValueError` (`anthropic_client.py:69`, `openai_client.py:54`, `gemini_client.py:84`) is broader than schema failures: a `ValueError` from request building (e.g. `UnicodeEncodeError` on a lone surrogate in a pasted article) would become ~50 per-finding "datos no cumplen el esquema" errors instead of a traceback; the Anthropic message says "posiblemente truncados" even for `end_turn` prose, and logs omit `stop_reason`/`request_id`. Fix: catch `pydantic.ValidationError`/`json.JSONDecodeError` (+ Gemini `UnknownApiResponseError`) explicitly; log `stop_reason`/`request_id`; say "truncated" only for `max_tokens`.
- **CR-25** (CONFIRMED, new) — CR-17 test gaps: no test that an `LLMResponseError` during extraction fails the analysis (`analysis_failed`, no `findings_extracted`); no refusal-through-the-real-SDK test (CR-22); the adapter tests assert only the exception type.
- **CR-26** (PLAUSIBLE, new) — a model id that exists but can't produce the schema makes every query/assess call raise `LLMResponseError`; the analysis ends "done" with every finding errored (`errors=N` shown) after ~50 calls. Fix: fail fast after K consecutive identical `LLMResponseError`s (same cure as CR-19).
- **CR-27** (PLAUSIBLE, new) — `MAX_TOKENS=16_000` (`anthropic_client.py:30`) with extraction asking for up to 25 findings with quotes: a dense article can truncate the extraction, which is non-retryable and fails the analysis. Consistent with the plan; consider a larger cap for extraction or a retry asking for fewer findings.
- Not shown (LOW, still open, unchanged — see the previous report text): CR-10 (`.cmd` CLI orphan processes on kill), CR-12 (source content kept in memory), CR-13 (settings write `OSError` → bare 500), CR-14 (`.coverage` not gitignored).

## Impact and deploy order

- Consumers checked: `LLMResponseError` handling in `graph.investigate` (per finding) and `analyses._run` (extraction → analysis failed); `factory.list_models` (Probar) catches all exceptions → no new escape; SSE/`user_message` carry only fixed Spanish strings (reviewer B probe: key and article text absent from logs at DEBUG).
- Consumers needing changes: none outside this repo.
- Deploy order: no ordering constraint (single local app).

## Changes since previous review

| Id | Previous finding | Status | Evidence |
|---|---|---|---|
| CR-17 | Malformed/truncated structured output escaped the SDK adapters | FIXED | `anthropic_client.py:69`, `openai_client.py:54`, `gemini_client.py:71,74,81,84`; 7 new test cases; reviewer A: 14 malformed shapes across 3 SDKs → mapped; residues tracked as CR-22, CR-24, CR-25 |
| CR-1, CR-2 | (fixed in Fix round 2) | FIXED | unchanged since the previous review |
| CR-3 – CR-16, CR-18 – CR-21 | (see Findings) | STILL OPEN | both reviewers re-checked the code — unchanged |
| CR-22 – CR-27 | — | NEW | above |

## Verdict

**Status**: APPROVED
**Blocking / required**: none.
**Recommended follow-ups (non-blocking)**:
- MEDIUM: CR-18 (evidence word-boundary + minimum length — the remaining gap in the quote guard), CR-22 (Anthropic refusal-with-text misreported), CR-23 (invalid Gemini key not shown as auth error), CR-19 (retries/deadline holding LLM slots), CR-3 (event-loop blocking), CR-4 (UTF-16 offsets), CR-5 (flaky timing test), CR-6 (fallbacks per model), CR-7 (SSRF guard after fetch), CR-16 (live Firecrawl test vs rate limit).
- LOW: CR-8–CR-15, CR-20, CR-21, CR-24–CR-27.

Still NEEDS HUMAN before relying on it (from validation): browser UI check (Level 4 step 8) and real API keys (step 9, which also confirms CR-23's response shape).

### Next steps
Ready to commit. Suggested message:
```
feat(investigator): local article fact-checker with LangGraph, Firecrawl and multi-provider LLMs
```
The follow-ups above can go into a later `/execute investigator` Fix round (name the `CR-n` ids to include).
