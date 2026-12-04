# Code Review Report: investigator

**Generated**: 2026-12-03 23:55 (-04:00)
**Reviewer**: AI Code Review (one independent subagent, Sonnet — Phases 4–8; change is 3 small fixes, no auth/handlers/schema)
**Mode**: Delta (since `dee995e`) — reviewer got `git diff HEAD` (Fix round 4: CR-18, CR-22, CR-23) and re-checked CR-6, CR-20, CR-24, CR-25
**Base**: none — no `develop`/`main`/`master` (`base-ref.sh` exit 2); `dee995e` is the root commit, previously reviewed APPROVED
**Reviewed**: HEAD `dee995e` on `feature/investigator` + uncommitted changes (8 files + 2 reports)
**Overall Status**: APPROVED

## Gates

| Gate | Command | Exit | Result (vs base) |
|---|---|---|---|
| Build | `uv run python -m compileall -q src/investigator` | 0 | PASS — 0 warnings |
| Tests (unit) | `uv run pytest -q -p no:cacheprovider` | 0 | 156 passed / 0 failed / 0 skipped (5 integration deselected by marker); was 141 at `dee995e` — 0 new failures |
| Tests (integration) | `uv run pytest -m integration tests/integration -q -p no:cacheprovider` (run in `/validate` 23:3x, same code) | 1 | 4 passed / 1 failed — `test_live_search_returns_sources`: Firecrawl returned `[]` with 13 + 15 "Blocked by anti-bot measures" log lines (re-run alone also failed). Environment gap (DuckDuckGo), `firecrawl.py` unchanged since the 5/5 runs; tracked by CR-16. `test_e2e_live` (real CLI + Firecrawl) passed under the stricter CR-18 evidence rule |
| Changed-line coverage | `uv run --with pytest-cov pytest --cov=investigator --cov-report=term-missing -q -p no:cacheprovider tests/unit -k "not test_large_text_is_fast"` | 0 | changed lines uncovered: `anthropic_client.py:86` (no text block), `gemini_client.py:32` (`UNAUTHENTICATED`), `quotes.py:149` (newline sentence end) — all other changed lines covered; totals: quotes 97%, graph 99%, anthropic 71% (uncovered = untouched error-mapping branches 62-76), gemini 82%. The plain coverage run exits 1 because `test_large_text_is_fast` fails under tracing (CR-5, pre-existing) |
| Lint / format | `uv run ruff check .`; `uv run ruff format --check .` | 0 / 0 | 0 errors; 46 files formatted |
| Type check | `uv run mypy` (strict) | 0 | 0 errors in 21 files |
| Vulnerable packages | `uv run --with pip-audit pip-audit --progress-spinner off` | 0 | No known vulnerabilities (no manifest change) |
| Performance tests (from /validate) | see validation-report.md | — | T1 ramp: PASS up to 20 VUs (p95 3.64 ms, 0% errors) · T2: NOT REQUIRED · T3: PASS 3/3 · T4: NOT REQUIRED. Carried over (user's choice, 2026-12-03) — Fix round 4 didn't touch routes, SSE, cap, settings store or semaphores. LLM stubbed |

Baseline: `dee995e` state from the previous review (141 passed; CR-5 coverage-only failure pre-existing).
Pre-existing (not introduced by this change): `test_large_text_is_fast` under coverage tracing (CR-5).
Not executed: none (browser UI and real API keys are /validate NEEDS HUMAN items).
Environment gaps: DuckDuckGo blocks Firecrawl searches intermittently — open. Permanent fix: `SEARXNG_ENDPOINT` in `D:\firecrawl\.env` and a skip-on-block in the live test (CR-16). The failing test doesn't cover the changed code (`firecrawl.py` unchanged); the E2E test that does ran and passed.
Test projects outside the solution: n/a (single pytest project).
Tracked files changed by gates and restored: none (`.coverage` deleted).

## Acceptance criteria trace

Reused from `validation-report.md` (2026-12-03 23:40, current code). Re-traced only the criteria Fix round 4 touched:

| # | Criterion | Implemented at | Proven by test | Status |
|---|---|---|---|---|
| AC-1, AC-2, AC-4–AC-8, AC-10–AC-12 | as in validation report | as in validation report | as in validation report | MET (carried over; AC-1/6/12 visual or real-key parts NEEDS HUMAN) |
| AC-3 | Evidence quotes verified; verdict guard | `quotes.py:184` (`evidence_span`: ≥ 4 words, whole-word exact match `:123-144`, whole-sentence display `:153`), `graph.py:97` | `test_evidence_quote_length_and_word_boundaries[4]`, `test_truncated_quote_is_shown_with_its_whole_sentence`, `test_exact_locate_requires_word_boundaries`, `test_evidence_span_*`, E2E | MET — residual display gap at line breaks/abbreviations: CR-28 |
| AC-9 | Provider-level failure fails the analysis; per-finding isolated | `anthropic_client.py:78-96`, `gemini_client.py:29-33,68` | `test_anthropic_refusal_with_text_is_refusal_through_sdk`, `test_anthropic_truncated_output_says_truncated`, `test_anthropic_prose_is_schema_error_not_truncation`, `test_gemini_invalid_key_400_is_auth_error`, `test_gemini_other_400_is_not_auth_error` | MET (CR-22, CR-23 closed) |

## Findings

No CRITICAL or HIGH findings. MEDIUM findings are recommended follow-ups.

### CR-28. [MEDIUM] The whole-sentence display still drops an earlier negation at a line break or abbreviation — CONFIRMED
- **File**: `src/investigator/quotes.py:147-181` (`_is_sentence_end`, `sentence_bounds`)
- **Category**: correctness (CR-18 residual)
- **Failure scenario**: a single `\n` and any `.` + space ("et al.", "Fig.", "Dr.") end a sentence, and the left context is capped at 300 chars. Source "The drug was not\nassociated with an increase in mortality." with quote "associated with an increase in" displays `associated with an increase in mortality.` — the "not" is gone, which is what CR-18 set out to prevent. Same for "Treatment was not effective, as reported by Smith et al. in adults with diabetes." → `in adults with diabetes.`
- **Evidence**: reviewer probe (`%TEMP%\rv\t1.py`, `t5.py`) and re-run here: both inputs above print exactly those strings. Reachable: Firecrawl markdown from PDFs and many pages is hard-wrapped, and "et al." is routine in scientific prose; the model must pick a quote starting after the split, which is plausible.
- **Fix**: treat only a blank line (or list/heading start) as a break, not a single `\n`; don't end a sentence after common abbreviations ("et al.", "e.g.", "i.e.", "vs.", "Fig.", "Dr.", "approx.") or require an uppercase letter after the space; prefix "…" when the cap cut the left side. Add parametrised tests for these cases (the current tests miss them).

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
- **CR-29** (CONFIRMED, new) — `evidence_span` counts words with `split()` (`quotes.py:191`): Chinese, Japanese or Thai sources have no spaces, so every quote counts as one word and is rejected (reviewer probe: both CJK quotes → `None`). Fails safe (claim downgraded to insufficient evidence) but silently drops evidence from such pages. Fix: a character floor (e.g. 12) when the quote has no whitespace-separated words.
- **CR-30** (CONFIRMED, new) — `_is_invalid_key` (`gemini_client.py:33`) matches `"API_KEY_INVALID"` anywhere in the stringified error, including the message: a 400 whose message mentions that literal returns True (probe: `ClientError(400, {message: 'field API_KEY_INVALID not allowed', status: INVALID_ARGUMENT})` → True), so a non-key 400 would be shown as a rejected key. Unlikely in practice. Fix: check `details[].reason == "API_KEY_INVALID"` only.
- **CR-8** (CONFIRMED) — `security.py:45` only checks Origin/Sec-Fetch-Site on unsafe methods, so any web page can `<img src="http://127.0.0.1:8765/api/config/cli-status">` and spend a real `claude -p` probe per minute (`app.py:282`, `claude_cli.py:163`). Fix: reject `Sec-Fetch-Site: cross-site` on non-navigation GETs, or make the probe a POST.
- **CR-9** (CONFIRMED by trace) — Probar race: `app.py:249-262` compares against the key read before the 15 s `list_models` await; saving a new key meanwhile marks it valid with the old key's models. Fix: compare with the current key inside the store lock.
- **CR-11** — CLI stderr discarded (`claude_cli.py:112,130`); failures log only the exit code. Fix: log a truncated stderr tail.
- **CR-15** — the CLI's rate-limit retry sleeps 10–13 s while holding one of the 4 shared LLM slots (`claude_cli.py` retry inside `LimitedLLM`); since Fix round 2 the Gemini retry does the same (`gemini_client.py:39-47` inside `LimitedLLM`, `llm/base.py:70`) — see CR-19 for the wider effect; also the stale docstring in `anthropic_client.py:5` (CR-6).
- **CR-20** (CONFIRMED, narrowed) — the displayed evidence is now a whole sentence (CR-18), so a slice no longer starts inside a link in the common case; it still can when the left side is capped or split at an abbreviation (reviewer probe: `'y) The drug was not shown; …'`). Text-only rendering, no XSS. Fix: snap span edges outside balanced markdown.
- **CR-21** (PLAUSIBLE, new) — `prompts.py:62` interpolates source `url` and `content` raw into `<source id=… url=…>…</source>`; a hostile page can close the tag and forge another source block. Evidence is still checked against the real content by id, so the impact is limited to steering the model's stance/verdict text. Fix: escape `<`/`>` in content and `"` in URLs.
- **CR-24** (narrowed) — Anthropic now catches only `pydantic.ValidationError` and logs `stop_reason`/`request_id` (`anthropic_client.py:89-95`); `openai_client.py:54` and `gemini_client.py:91,106` still catch broad `ValueError`, and OpenAI still says "posiblemente truncados" for any schema failure. Fix: same narrowing in those two adapters.
- **CR-25** (narrowed) — refusal through the real SDK, truncation vs prose and Gemini 400 key cases are now tested; still untested: an Anthropic reply with no text block (`anthropic_client.py:86`), Gemini `UNAUTHENTICATED` (`gemini_client.py:32`), and the newline sentence-end branch (`quotes.py:149`; see CR-28).
- **CR-26** (PLAUSIBLE, new) — a model id that exists but can't produce the schema makes every query/assess call raise `LLMResponseError`; the analysis ends "done" with every finding errored (`errors=N` shown) after ~50 calls. Fix: fail fast after K consecutive identical `LLMResponseError`s (same cure as CR-19).
- **CR-27** (PLAUSIBLE, new) — `MAX_TOKENS=16_000` (`anthropic_client.py:30`) with extraction asking for up to 25 findings with quotes: a dense article can truncate the extraction, which is non-retryable and fails the analysis. Consistent with the plan; consider a larger cap for extraction or a retry asking for fewer findings.
- Not shown (LOW, still open, unchanged — see the previous report text): CR-10 (`.cmd` CLI orphan processes on kill), CR-12 (source content kept in memory), CR-13 (settings write `OSError` → bare 500), CR-14 (`.coverage` not gitignored).

## Impact and deploy order

- Consumers checked: `quotes.evidence_span` is called only by `graph.filter_evidence` (`graph.py:97`); `locate_exact` also only there (fuzzy `locate` for article highlighting unchanged); the displayed `Evidence.quote` is rendered as text (`static/app.js:193`, `el(..., { text })`; no `innerHTML` in the static files). `AnthropicLLM.generate` / `GeminiLLM` signatures unchanged; `LLMAuthError` from Gemini is already a `PROVIDER_LEVEL_ERRORS` member (`llm/base.py:50`), so `analyses._run` fails the analysis as it does for 401/403.
- Consumers needing changes: none outside this repo.
- Deploy order: no ordering constraint (single local app).

## Changes since previous review

| Id | Previous finding | Status | Evidence |
|---|---|---|---|
| CR-18 | Evidence verification accepted any substring | FIXED | `quotes.py:123-144,184-196`, `graph.py:97`; `test_evidence_quote_length_and_word_boundaries` (one-word, short, mid-word rejected; 4 whole words kept), `test_exact_locate_requires_word_boundaries`; reviewer: ligatures, accents, empty sources, text edges OK. Display residue at line breaks/abbreviations tracked as new CR-28 |
| CR-22 | Anthropic refusal with text reported as schema error | FIXED | `anthropic_client.py:47-96`; `test_anthropic_refusal_with_text_is_refusal_through_sdk` (real SDK via MockTransport); reviewer: thinking/fallback blocks before text, empty content, `transform_schema` on all 3 schemas OK |
| CR-23 | Invalid Gemini key shown as "Error de Google (400)" | FIXED | `gemini_client.py:29-33,68`; `test_gemini_invalid_key_400_is_auth_error`, `test_gemini_other_400_is_not_auth_error`. Live Google body not verified (no key). Over-broad match tracked as new CR-30 |
| CR-20, CR-24, CR-25 | (see LOW findings) | STILL OPEN (narrowed) | partly addressed by Fix round 4 — remaining parts described above |
| CR-17, CR-1, CR-2 | (fixed earlier) | FIXED | unchanged |
| CR-3 – CR-16, CR-19, CR-21, CR-26, CR-27 | (see Findings) | STILL OPEN | code unchanged by Fix round 4 (CR-6: `fallbacks="default"` still sent for every model) |
| CR-28 – CR-30 | — | NEW | above |

## Verdict

**Status**: APPROVED
**Blocking / required**: none.
**Recommended follow-ups (non-blocking)**:
- MEDIUM: CR-28 (sentence display at line breaks/abbreviations — the remaining gap in the quote guard), CR-19 (retries/deadline holding LLM slots), CR-3 (event-loop blocking), CR-4 (UTF-16 offsets), CR-5 (flaky timing test), CR-6 (fallbacks per model), CR-7 (SSRF guard after fetch), CR-16 (live Firecrawl test vs DuckDuckGo blocks).
- LOW: CR-8–CR-15, CR-20, CR-21, CR-24–CR-27, CR-29, CR-30.

Still NEEDS HUMAN before relying on it (from validation): browser UI check (Level 4 step 8) and real API keys (step 9 — also confirms CR-22's `create` + `output_config` call against the live API and Google's real bad-key body for CR-23).

### Next steps
Ready to commit. Suggested message:
```
fix(investigator): stricter evidence quotes, Anthropic refusal detection, Gemini bad-key auth error
```
The follow-ups above can go into a later `/execute investigator` Fix round (name the `CR-n` ids to include).
