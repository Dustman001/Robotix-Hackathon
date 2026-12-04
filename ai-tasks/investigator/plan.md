# Feature: investigator

**Plan version**: 3 — 2026-12-02
**Status**: READY
**Repository**: D:\Dev\Investigator — not a git repo yet (Task 1 runs `git init`); greenfield, only `spec.md`
**Language skills**: python, claude-api

> Before implementing: re-check the PATTERN references and the plan's assumptions against the
> code. If the plan is wrong in a way that changes the outcome, stop and ask.

## Feature Description

"Investigator" (cientificVerificator) is a small local web app that reviews a scientific article
and traces each finding back to evidence (spec.md:1-4). The user pastes the article text into a
page. A LangGraph pipeline:

1. extracts the article's findings, each with a verbatim quote that is located in the article;
2. runs web searches per finding through the local self-hosted Firecrawl (spec.md:7);
3. has an LLM judge each retrieved source (supports / contradicts / irrelevant), keeping a quoted
   passage that the code then checks really appears in the source;
4. gives each finding a verdict.

Results stream into the page live.

A second page configures the LLM: API keys and models for Anthropic, OpenAI and Google (user
request, 2026-12-02). If a key is configured, the app uses it; otherwise it falls back to
headless Claude Code (`claude -p`) using the user's logged-in subscription (user decision,
2026-12-02).

## User Story

As a researcher reviewing a scientific article
I want to paste it and get each finding listed with the web evidence that supports or contradicts it
So that I can judge which claims are backed by sources, and check every source myself

## Problem Statement

Checking a paper's claims by hand means pulling out each one, searching for corroborating or
contradicting sources, and reading them. That is slow, and it is easy to lose track of which
source backs which claim. LLM-only "fact checks" are worse than useless if they invent quotes or
sources.

## Solution Statement

A FastAPI app (one process, bound to 127.0.0.1) serves two Jinja2 pages with plain JavaScript.
`POST /analyses` starts a LangGraph run as a background task. The graph runs
`extract_findings`, then fans out with `Send` per finding to `plan_queries`, then search with
inline scrape (Firecrawl `/v1/search` + `scrapeOptions`), then `assess_sources`, then the verdict.
Each node emits custom stream events. The UI receives them over SSE (`GET /analyses/{id}/events`)
and can replay them after a reconnect.

**Code-level anti-hallucination guards:**
- A finding's quote must be found in the article; that match gives the highlight offsets.
- An evidence quote must be found in the retrieved source text, or the evidence is dropped.
- A "supported" or "contradicted" verdict requires at least one verified quote with that stance.
  Otherwise the code downgrades the verdict to "insufficient".

**LLM access** goes through one `LLMClient` Protocol, with four implementations: Anthropic,
OpenAI, Gemini and the headless Claude CLI. A provider resolver picks the first provider, in a
user-set priority order, that has a saved key and model. With none, it uses the CLI. Keys live in
a gitignored `data/settings.json` and are never sent back to the browser in full.

## Feature Metadata

**Feature Type**: New Capability
**Estimated Complexity**: High
**Primary Systems Affected**: new app `investigator` (FastAPI + LangGraph); local Firecrawl (`D:\firecrawl`, read-only use); Claude Code CLI
**Dependencies** (latest on PyPI 2026-12-02, verified to install and to expose the planned APIs on Python 3.12 in a scratch venv):
`langgraph==1.2.25`, `fastapi==0.165.0`, `uvicorn==0.55.0`, `jinja2==3.1.6`, `sse-starlette==3.7.1`,
`httpx==0.29.0`, `pydantic==2.14.4`, `pydantic-settings==2.16.3`, `python-multipart==0.0.34`,
`anthropic==2.16.0`, `openai==3.62.2`, `google-genai==3.7.0`;
dev: `pytest==9.2.0`, `pytest-asyncio==1.5.0`, `respx==0.23.1`, `ruff==0.17.6`, `mypy==2.4.1`.
Runtime: Python 3.12.8, uv 0.12.15, Firecrawl at `http://localhost:3002`, `claude` CLI 2.1.335.

## Scope

### In scope
- Analysis page (`/`): paste the article text, see the article with findings highlighted, and
  finding cards that fill in live (verdict, evidence with link, verified quote, stance).
- Configuration page (`/config`):
  - per provider (Anthropic, OpenAI, Google): save or delete the API key (shown masked), test it
    (lists models), choose a model;
  - set the provider priority order;
  - see the headless CLI fallback's status (installed / logged in).
- LangGraph pipeline:
  - extract findings, then plan queries, search and scrape, assess sources, and give each finding
    a verdict;
  - bounded concurrency;
  - each node emits stream events.
- LLM adapters: Anthropic (`messages.parse` + refusal fallback), OpenAI (`responses.parse`),
  Gemini (`generate_content` + `response_schema`), headless `claude -p` (isolation flags, stdin).
- Provider resolution and fallback; the provider and model used are recorded on the analysis and
  shown in the UI.
- Quote verification (finding in the article, evidence in the source) and the verdict guard.
- In-memory analysis registry with event replay; caps on active and stored analyses.
- Local-only security: 127.0.0.1 bind, Host allow-list, Origin check on state-changing requests,
  SSRF guard on scraped URLs, masked keys, no keys in logs.
- Unit tests, integration tests (real Firecrawl, real CLI), an end-to-end script, a k6 smoke ramp
  (T1), and a concurrency test (T3).
- `git init`, `pyproject.toml` (uv), `.gitignore`, `.env.example`, and a short README with run
  steps (a new app isn't usable without them).

### Out of scope (do not implement)
- PDF / DOCX upload or DOI / URL input. Pasted text only (Q-3).
- Academic-database APIs (PubMed, Semantic Scholar, Crossref). Search is Firecrawl only, as the
  spec says.
- Persisting analyses across restarts (no database); export of results.
- Multi-user use, login, deployment to any server, HTTPS.
- Automatic failover between providers during an analysis (Q-5).
- Models' own web tools (Claude Code WebSearch/WebFetch, Anthropic server tools, OpenAI
  web_search, Gemini grounding). They would bypass the Firecrawl evidence trail.
- Changing the Firecrawl installation (`D:\firecrawl`) or adding SearxNG.
- Providers beyond the three (Mistral, Ollama, ...).
- Keys in Windows Credential Manager (Q-4).

## Assumptions and Open Questions

| # | Assumption / question | Status | Source |
|---|---|---|---|
| Q-1 | "Top 3 LLMs" = **Anthropic (Claude), OpenAI (GPT), Google (Gemini)**. Changing the set changes which adapters and SDKs get built. | CONFIRMED by user | user, 2026-12-02 ("yes to both, local only") |
| Q-2 | **Access rule:** the app serves **one local user only**. Uvicorn binds `127.0.0.1`; there is no login. Every route is open to whoever can reach localhost. Requests whose `Host` isn't `127.0.0.1:<port>`/`localhost:<port>` are rejected (DNS-rebinding guard), and POST/DELETE requests whose `Origin` isn't the app's own are rejected (CSRF from other sites in the same browser). | CONFIRMED by user | user, 2026-12-02 ("yes to both, local only") |
| Q-3 | Input is pasted text only (no PDF/DOI) | UNCONFIRMED — non-blocking | assumption; design holds either way (input step is isolated) |
| Q-4 | API keys stored in gitignored `data/settings.json` (plain text, user-only machine), not Windows Credential Manager | UNCONFIRMED — non-blocking | planner recommendation in chat 2026-12-02; storage is behind one class |
| Q-5 | No automatic failover to the next provider mid-analysis; provider errors fail the analysis with a clear message | UNCONFIRMED — non-blocking | planner recommendation in chat 2026-12-02 |
| Q-6 | UI text in Spanish | UNCONFIRMED — non-blocking | spec.md is Spanish |
| Q-7 | Default models: Anthropic `claude-opus-5-5` (claude-api skill default); OpenAI/Google none, chosen from the model list the key returns; headless CLI `opus` alias. ~50 LLM calls per analysis on `opus` may hit subscription limits; `CLAUDE_CLI_MODEL` is configurable | UNCONFIRMED — non-blocking | claude-api skill; volumes below |
| Q-8 | Expected article size ≤ 200,000 characters, ≤ 25 findings analysed per article | UNCONFIRMED — non-blocking | assumption; both configurable |
| Q-9 | Headless isolation flags `--setting-sources "" --strict-mcp-config --tools "" --system-prompt … --no-session-persistence --output-format json --json-schema …`, prompt on stdin; `--bare` fails (no keychain auth) | CONFIRMED by test 2026-12-02 (local) | `ai-tasks/prime/prime-report.md` → LLM access |
| Q-10 | Firecrawl `/v1/search` with `scrapeOptions` returns `markdown` + `metadata.statusCode` per result in ~5 s; publishers often answer 403 or return little content (NEJM 403/417 chars, ScienceDirect 403/627 chars, PMC 122 chars) | CONFIRMED by test 2026-12-02 (local) | curl against `http://localhost:3002` |
| Q-11 | Firecrawl rejects `localhost`/IP-literal URLs on `/v1/scrape` ("must have a valid top-level domain") | CONFIRMED by test 2026-12-02 (local) | curl; the app still guards on its own side |
| Q-12 | SDK APIs exist in the pinned versions: `AsyncAnthropic.beta.messages.parse(output_format=, betas=, fallbacks=)`; `stop_reason` includes `refusal`; `AsyncOpenAI.responses.parse(text_format=)` → `output_parsed`; `genai.Client.aio.models.generate_content` with `GenerateContentConfig(response_schema=, response_mime_type=, system_instruction=)` → `.parsed`; `models.list` on all three; `langgraph.config.get_stream_writer`, `langgraph.types.Send`, `CompiledStateGraph.astream(stream_mode=)` | CONFIRMED by introspection 2026-12-02 (scratch venv) | `check.py` in scratchpad |
| Q-13 | `anthropic` 2.x uses `httpx2`, so `respx` can't mock it. Adapters are tested with SDK-level fakes; the graph is tested with a `FakeLLM` | CONFIRMED by introspection | `anthropic._base_client` imports `httpx2` |
| Q-14 | Single uvicorn worker (in-memory registry and settings lock are per-process) | CONFIRMED — design constraint | design |

---

## CONTEXT REFERENCES

### Relevant Codebase Files — READ THESE BEFORE IMPLEMENTING

- `spec.md` (lines 1–7) — Why: the original requirement (Spanish).
- `ai-tasks/prime/prime-report.md` — Why: verified toolchain, Firecrawl start/quirks, headless CLI flags and results.
- `C:\Users\IvanPadron\.claude\skills\python\SKILL.md` — Why: house rules (timeouts, bounded fan-out, no blocking I/O in coroutines, logging, done checklist).
- claude-api skill `python/claude-api/tool-use.md` § Structured Outputs and `README.md` § Error Handling — Why: `messages.parse(output_format=PydanticModel)` → `parsed_output`; typed exception chain.

### New Files to Create

- `pyproject.toml`, `uv.lock`, `.gitignore`, `.env.example`, `README.md`
- `src/investigator/__init__.py`
- `src/investigator/config.py` — `Settings` (pydantic-settings)
- `src/investigator/logging_setup.py` — logging config
- `src/investigator/domain.py` — Pydantic domain models (Finding, Evidence, Verdict, events)
- `src/investigator/quotes.py` — text normalisation + quote location/verification
- `src/investigator/llm/__init__.py`, `llm/base.py` — `LLMClient` Protocol, `LLMError` hierarchy
- `src/investigator/llm/claude_cli.py` — headless `claude -p` adapter
- `src/investigator/llm/anthropic_client.py`, `llm/openai_client.py`, `llm/gemini_client.py`
- `src/investigator/llm/factory.py` — build a client for a `ProviderChoice`; `list_models()` per provider
- `src/investigator/provider_settings.py` — `SettingsStore` (data/settings.json), masking, priority, resolver
- `src/investigator/firecrawl.py` — async Firecrawl client + URL guard
- `src/investigator/prompts.py` — system prompts for each node
- `src/investigator/graph.py` — LangGraph state, nodes, builder
- `src/investigator/analyses.py` — in-memory `AnalysisRegistry` (run, event log, subscribers, caps)
- `src/investigator/security.py` — Host/Origin middleware
- `src/investigator/app.py` — FastAPI app factory, routes, lifespan
- `src/investigator/templates/base.html`, `index.html`, `config.html`
- `src/investigator/static/app.js`, `config.js`, `styles.css`
- `tests/conftest.py`, `tests/fakes.py` (FakeLLM, FakeSearch), `tests/fake_claude.py` (fake CLI executable), `tests/fixtures/sample_article.md`
- `tests/unit/test_quotes.py`, `test_config.py`, `test_domain.py`, `test_claude_cli.py`, `test_api_adapters.py`, `test_provider_settings.py`, `test_firecrawl.py`, `test_graph.py`, `test_analyses.py`, `test_app.py`, `test_security.py`
- `tests/integration/test_firecrawl_live.py`, `test_claude_cli_live.py`, `test_e2e_live.py`
- `tests/load/smoke.js` (k6, T1)

### Relevant Documentation — READ THESE BEFORE IMPLEMENTING

- [LangGraph — Graph API: Send / map-reduce](https://langchain-ai.github.io/langgraph/how-tos/graph-api/#map-reduce-and-the-send-api) — langgraph 1.2 — Why: per-finding fan-out with a reducer on the results list.
- [LangGraph — Streaming: custom data](https://langchain-ai.github.io/langgraph/how-tos/streaming/#stream-custom-data) — langgraph 1.2 — Why: `get_stream_writer()` + `astream(stream_mode="custom")`.
- [Anthropic structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs) — anthropic 2.16 — Why: `output_format` / `parsed_output`.
- [OpenAI Structured Outputs (Responses API)](https://platform.openai.com/docs/guides/structured-outputs) — openai 3.62 — Why: `responses.parse(text_format=...)` / `output_parsed`.
- [Gemini structured output](https://ai.google.dev/gemini-api/docs/structured-output) — google-genai 3.7 — Why: `response_schema` + `response_mime_type="application/json"` → `.parsed`.
- [sse-starlette README](https://github.com/sysid/sse-starlette#readme) — 3.7 — Why: `EventSourceResponse`, ping, disconnect handling, `id` field for `Last-Event-ID`.
- [Firecrawl self-host / v1 search](https://docs.firecrawl.dev/api-reference/endpoint/search) — Why: `scrapeOptions`, result fields (`url`, `title`, `description`, `markdown`, `metadata.statusCode`).
- Claude Code CLI: `claude --help` (2.1.335) — Why: `--json-schema`, `--setting-sources`, `--tools`, `--strict-mcp-config`, `--no-session-persistence`; result JSON fields `is_error`, `structured_output`, `api_error_status`, `result`.

### Patterns to Follow

Greenfield: there is no repository code to cite. The patterns are the loaded skills' rules plus
these verified shapes:

**Naming**: snake_case modules/functions, PascalCase Pydantic models; one adapter per provider module (`llm/<provider>_client.py`).
**Error handling**: specific exceptions only; adapters map SDK errors to `LLMAuthError` / `LLMRateLimitError` / `LLMTimeoutError` / `LLMRefusalError` / `LLMResponseError` (all `LLMError`), re-raised `from err`. Anthropic chain per claude-api `README.md` § Error Handling: `AuthenticationError`/`PermissionDeniedError` → `RateLimitError` → `APITimeoutError` → `APIStatusError` → `APIConnectionError`.
**Logging**: `logger = logging.getLogger(__name__)`; lazy `%s`; every log line on the analysis path carries `analysis_id=%s` (and `finding_id=%s` where relevant); never log keys, article text, or prompts.
**Data access**: none (no DB). `data/settings.json` written atomically (temp file + `os.replace`) under an `asyncio.Lock`.
**Testing**: pytest + pytest-asyncio (`asyncio_mode = "auto"`); `respx` for Firecrawl (httpx); `FakeLLM` (implements `LLMClient`) for the graph; SDK clients replaced by fakes in adapter tests; the CLI adapter is tested against a fake `claude` script (`tests/fake_claude.py`, run via `sys.executable`) so the subprocess path is real; `@pytest.mark.integration` for tests needing Firecrawl / logged-in CLI.

Verified headless call shape (prime report, 2026-12-02):
```
claude -p --setting-sources "" --strict-mcp-config --tools "" --system-prompt "<sys>" \
  --model <alias> --no-session-persistence --output-format json --json-schema '<schema>'   # prompt on stdin
→ {"is_error": false, "structured_output": {...}, "result": "<json string>", "api_error_status": null, ...}
```

---

## APPROACH AND DESIGN DECISIONS

**Flow**

1. The browser sends `POST /analyses {text}` (form or JSON).
2. Validation: non-empty, ≤ `MAX_ARTICLE_CHARS`; the active-analysis cap is checked.
3. The resolver picks a `ProviderChoice` (provider, model) from the `SettingsStore`, else the CLI.
4. The `AnalysisRegistry` creates the `Analysis` (id = uuid4, provider recorded) and starts
   `asyncio.create_task(run_analysis)` (reference kept, awaited on shutdown). It returns 202
   `{id}`, and the browser navigates to `/?analysis=<id>`.
5. The page opens `EventSource('/analyses/<id>/events')`. The registry replays the stored events
   after `Last-Event-ID`, then streams live ones.
6. `run_analysis` runs `graph.astream(state, stream_mode="custom")` and appends each custom event
   to the log with a monotonically increasing `seq`, which is the SSE `id`.

**Graph** (`StateGraph(AnalysisState)`)
- `extract_findings` (1 LLM call over the whole article):
  - returns ≤ `MAX_FINDINGS` findings `{id, claim, section, quote, kind}`;
  - code locates each quote in the article (`quotes.locate`) and stores `span` = (start, end),
    or `None` with `quote_located=False`;
  - emits `findings_extracted`.
  - Conditional edge `route_findings` returns `[Send("investigate", {"finding": f}) for f in findings]`,
    or `"finalize"` when there are none.
- `investigate`: one node per finding; internally sequential; LLM and Firecrawl calls are each
  bounded by shared semaphores.
  1. `plan_queries`: 1 LLM call → ≤ `QUERIES_PER_FINDING` queries → emits `queries_planned`.
  2. Search: one Firecrawl `/v1/search` per query, `limit=RESULTS_PER_QUERY`, with
     `scrapeOptions {formats:["markdown"], onlyMainContent:true}`. Results are deduped by
     normalised URL and URL-guarded. Each source gets
     `content = markdown if statusCode < 400 and len(markdown) >= MIN_SOURCE_CHARS, else description`
     and `kind = "page" | "snippet"`, truncated to `MAX_SOURCE_CHARS` with `truncated=True`.
     Emits `sources_found`.
  3. `assess_sources`: 1 LLM call with the claim + all sources (each labelled `S1…Sn`)
     → per source `{source_id, stance, quote, rationale}`. Code keeps an assessment only when the
     stance isn't `irrelevant` **and** `quotes.verify(quote, source.content)` holds. Emits
     `evidence_assessed`.
  4. Verdict:
     - the LLM output includes `verdict` + `rationale`;
     - `enforce_verdict()` downgrades to `insufficient` when no verified evidence has the
       matching stance;
     - `mixed` requires verified evidence of both stances;
     - the result is returned as `{"results": [FindingResult]}` (list reducer `operator.add`);
     - emits `finding_done`.
  - Any exception inside `investigate` is caught **per finding** (`LLMAuthError`/`LLMRefusalError`
    excepted, see below). The result becomes `FindingResult(status="error", verdict="insufficient", error=msg)`
    and `finding_error` is emitted. One bad finding doesn't kill the analysis.
- `finalize`: emits `analysis_done` with counts per verdict.
- **Provider-level errors** (`LLMAuthError`, `LLMConfigError`, `LLMRefusalError` on extraction)
  propagate. `run_analysis` catches them, marks the analysis `failed` and emits `analysis_failed`
  with a Spanish message (e.g. "La clave de OpenAI fue rechazada; revísela en Configuración").
  There is no failover (Q-5).

**Config page**: `GET /config` renders the page from `SettingsStore.public_view()`, which holds
masked keys only. JS calls the JSON endpoints below; each returns the new public view.

| Route | Purpose |
|---|---|
| `PUT /api/config/providers/{p}` `{api_key?, model?}` | save the key and/or model |
| `DELETE /api/config/providers/{p}` | remove the provider's key |
| `POST /api/config/providers/{p}/test` `{api_key?}` | tests the saved key or the typed one; calls `list_models` (15 s timeout); on success marks it `valid=true` and returns `{models:[...]}` |
| `PUT /api/config/priority` `{order:[p,...]}` | set the provider order |
| `GET /api/config/cli-status` | runs `claude --version`, plus a cached 60 s one-shot probe via the CLI adapter with a tiny schema, to report "installed / logged in" |

| Decision | Chosen | Rejected alternatives and why |
|---|---|---|
| Web stack | FastAPI + Jinja2 shells + vanilla JS `EventSource` | React/Vite SPA: second toolchain for 2 pages. Streamlit/Gradio: poor fit for a long-running streamed job and the text-highlight UI. HTMX (proposed in chat): the cards need JSON→DOM logic for highlights anyway, so plain JS is less code and one fewer dependency |
| Live progress | SSE via `sse-starlette`, event log with `seq` ids, replay from `Last-Event-ID` | WebSockets: bidirectional not needed, no auto-reconnect. Polling: laggy, more requests |
| Orchestration | LangGraph `StateGraph` + `Send` fan-out, custom stream events | Plain asyncio: works, but spec.md:6 asks for LangGraph. A subgraph per finding: more ceremony for a 4-step sequential chain; a single node with internal steps is simpler to test |
| Evidence retrieval | Firecrawl `/v1/search` with inline `scrapeOptions` (1 call per query) | Search, then separate `/v1/scrape` per URL: 2–4× the calls; measured ~5 s for search+scrape of 3 results |
| Blocked/paywalled pages | Fall back to search `description` as a "snippet" source, labelled in the UI | Drop them: loses the most relevant hits (publishers 403). Bypassing paywalls: out of bounds |
| Anti-hallucination | Code-verified quotes (finding↔article, evidence↔source) + verdict guard | Trust the LLM's quotes: invented evidence would surface as real. Embedding similarity: extra dependency, fuzzier |
| Quote matching | Normalise (Unicode NFKC, lower-case, collapse whitespace, unify quotes/dashes, strip markdown emphasis) then exact substring; fallback: longest common block ≥ 90% of the quote (`difflib.SequenceMatcher` on normalised text, only within candidate windows) | Exact raw match: fails on whitespace/markdown differences. Pure fuzzy: accepts paraphrases as quotes |
| LLM abstraction | Own `LLMClient` Protocol, `generate(system, user, schema: type[T]) -> T`, one adapter per provider, using each SDK's native structured output | LangChain chat-model wrappers: extra layer and versions to pin, and the CLI path wouldn't fit them anyway. OpenAI-compatible shims for all: forbidden by claude-api skill, and they lose native structured output |
| Anthropic call | `client.beta.messages.parse(model, max_tokens=16000, system, messages, output_format=Model, betas=["server-side-fallback-2026-07-01"], fallbacks="default")`; check `stop_reason == "refusal"` → `LLMRefusalError`; SDK `max_retries=2`, `timeout=180` | Plain `messages.create` + manual JSON: skill says use `parse`. No fallback: skill default for opus-5-5 is to enable it |
| Headless CLI call | `asyncio.create_subprocess_exec` with the verified isolation flags, prompt on stdin, `wait_for` timeout → kill | Default flags: ~41k tokens of user context + runs user hooks. `--bare`: fails without an API key (verified). Prompt in argv: Windows ~32k char limit |
| Provider choice | First provider in user's priority order with a saved key **and** model; else CLI. Recorded per analysis | Per-node provider mix: complexity without a stated need. Automatic failover: mixes models within one result (Q-5) |
| Model lists | Fetched live from each provider's `models.list` on "Probar"; no hard-coded OpenAI/Gemini ids | Hard-coded ids: go stale; a guessed id 404s |
| Key storage | `data/settings.json` (gitignored), atomic writes, public view masks keys (`sk-…a3f9`); keys never sent to the browser | Windows Credential Manager via `keyring`: ties to one machine (Q-4). Env vars only: user asked for a page |
| Analysis storage | In-memory registry, LRU cap `MAX_STORED_ANALYSES=20`, `MAX_ACTIVE_ANALYSES=2` | SQLite: persistence across restarts not requested (out of scope) |
| Package layout | uv `--package` src layout (`src/investigator`), `uv run` everywhere | Flat layout: tests import from CWD by accident |

**Risks**
- *Evidence quality:* many publishers block scraping (Q-10), so many findings may end up
  "insufficient". Mitigations: the snippet fallback; the query planner is told to prefer
  open-access sources (PMC, preprint servers, agency sites); the UI shows "solo fragmento".
- *Prompt injection* from scraped pages or the article:
  - no model gets tools (`--tools ""`; API calls declare none);
  - outputs are schema-constrained;
  - quotes are verified against the source text;
  - verdicts are guarded by code;
  - LLM text is rendered with `textContent` only.
- *Subscription or API rate limits:* about 1 + 2×25 = 51 LLM calls per analysis, under a
  semaphore of 4. Rate-limit errors per finding become finding errors (bounded retry once in the
  CLI adapter, SDK retries for APIs).
- *Long analyses:* minutes. The SSE ping keeps proxies happy, the background task is independent
  of the browser connection, and replay covers reconnects.
- *Secrets:* a plaintext key file on disk (Q-4). It is gitignored, never logged, never echoed.
- *Single process:* state is lost on restart (accepted; documented in README).

### Expected volumes

| Dimension | Expected | Peak / worst case | Source |
|---|---|---|---|
| Article size | 20–60k chars | 200k chars (rejected above `MAX_ARTICLE_CHARS`) | assumption Q-8 |
| Findings per article | 8–15 | capped at `MAX_FINDINGS=25` (extract prompt asks for the most important N; extra dropped, UI notes the cap) | assumption Q-8 |
| Search queries per finding | 2 | `QUERIES_PER_FINDING=2` | design |
| Results per query / sources per finding | 3 / ≤ 6 after dedupe | `RESULTS_PER_QUERY=3` → ≤ 6 | design |
| Source text per source to the LLM | ≤ 15k chars | `MAX_SOURCE_CHARS=15000` × 6 = 90k chars per assess call (~25k tokens) | design |
| LLM calls per analysis | ~31 (15 findings × 2 + 1) | 51 | design |
| Firecrawl calls per analysis | ~30 | 50 | design |
| Concurrent analyses | 1 | `MAX_ACTIVE_ANALYSES=2` (3rd → 429) | single local user (Q-2) |
| Concurrent LLM calls / Firecrawl calls | 4 / 4 | process-wide semaphores `LLM_CONCURRENCY=4`, `FIRECRAWL_CONCURRENCY=4` (shared across analyses) | design |
| Stored analyses / events | ≤ 20 analyses × ~130 events | LRU eviction of finished analyses beyond `MAX_STORED_ANALYSES=20` | design |
| SSE subscribers per analysis | 1–2 tabs | unbounded but each is a queue of ≤ 1000 events (bounded `asyncio.Queue`; slow subscriber dropped and must reconnect/replay) | design |

Design answers: every input-scaled dimension is capped by a setting. Fan-out is bounded by the
two process-wide semaphores, never `gather` over unbounded lists. The `Send` fan-out spawns
≤ 25 tasks per analysis, and they wait on the semaphores. Source text is truncated per source,
with the flag recorded and shown. Article text over the cap is rejected (not truncated) with a
422 message.

### Load profile

**Required**:
- T1 yes: HTTP endpoints. A small local ramp checks that the app stays responsive and that the
  active-analysis cap returns 429 cleanly.
- T2 no: no SQL.
- T3 yes: shared writes to `data/settings.json` and to the registry's active-analysis cap.
- T4 no: no message/job handler.

**Production target**: 1 local user, ≤ 5 browser tabs; up to 2 running analyses.
**Local steps**: 1 → 5 → 10 → 20 virtual users, 30 s each (k6 `tests/load/smoke.js`), LLM not involved (analysis POSTs made while the cap is full).
**Thresholds (per step)**: p95 < 200 ms for page/JSON routes; error rate < 1% excluding expected 429; no new failure mode (event-loop stalls, unhandled exceptions in log).

| # | Scenario | Request or message | Mix % | Think time |
|---|---|---|---|---|
| LS-1 | Analysis page | `GET /` | 40 | 1–3 s |
| LS-2 | Config page view | `GET /api/config` | 30 | 1–3 s |
| LS-3 | Start analysis when cap is full | `POST /analyses` (expects 429) | 20 | 1–3 s |
| LS-4 | Replay events of a finished analysis | `GET /analyses/{id}` (JSON snapshot) | 10 | 1–3 s |

**Data and setup**: no test hooks in production code. Before the run, start 2 analyses with the real CLI on `tests/fixtures/sample_article.md` so the cap is full, then run k6 while they run. Header `Origin: http://127.0.0.1:8765` on POST.
**Watch**: uvicorn log for errors, process CPU/memory (`Get-Process python`), response times from k6 summary.

**T3 concurrency**:
- *Settings file:* fire 50 parallel `PUT /api/config/providers/openai {model:"m-<i>"}`.
  Invariant: `data/settings.json` parses as JSON after the run, `model` equals one of the 50
  values, and no `.tmp` files remain.
- *Active-analysis cap:* fire 10 parallel `POST /analyses` with the registry using a `FakeLLM`
  that blocks (in-process test).
  Invariant: exactly 2 accepted (202) and 8 rejected (429).

### Failure and concurrency design

| Operation | Timeout | On failure | Retry (what, how many, backoff) | Idempotency / redelivery | Concurrent writers |
|---|---|---|---|---|---|
| Firecrawl `POST /v1/search` | `FIRECRAWL_TIMEOUT_S=90` (search+scrape) via shared `httpx.AsyncClient(timeout=...)` | raise `SearchError` → that query contributes no sources; if all queries fail, finding gets `status=error`, verdict `insufficient`, message "búsqueda no disponible" | transient only (connect error, timeout, 5xx, 429): 1 retry after 2 s ± jitter | read-only, safe to retry | n/a |
| LLM via Anthropic SDK | `LLM_TIMEOUT_S=180` client timeout | map to `LLM*Error`; auth/permission → analysis fails; rate-limit/timeout/5xx/refusal → finding error (refusal on extraction → analysis fails) | SDK built-in `max_retries=2` only; no own loop | stateless request | n/a |
| LLM via OpenAI SDK | `timeout=180`, `max_retries=2` | same mapping (`AuthenticationError`, `RateLimitError`, `APITimeoutError`, `APIStatusError`, `APIConnectionError`) | SDK built-in only | stateless | n/a |
| LLM via google-genai | `HttpOptions(timeout=180_000)` ms | map `ClientError` 401/403 → auth, 429 → rate limit, `ServerError` → transient; `.parsed is None` → `LLMResponseError` | 1 retry on 429/5xx after 5 s ± jitter (SDK has no default retry configured) | stateless | n/a |
| LLM via headless `claude -p` | `LLM_TIMEOUT_S=180` via `asyncio.wait_for(proc.communicate(stdin))`; on timeout `proc.kill()` + `await proc.wait()` | non-zero exit / non-JSON stdout / `is_error` → `LLMError` subclass by `api_error` / `api_error_status` (`no_credential` → `LLMAuthError` "Claude Code no ha iniciado sesión"; 429/529 → `LLMRateLimitError`); `FileNotFoundError` → `LLMConfigError` "claude no está instalado" | rate limit / overloaded only: 1 retry after 10 s ± jitter | stateless (`--no-session-persistence`) | n/a |
| Provider `models.list` (config "Probar") | 15 s | 400/401/403 → `{ok:false, error:"clave inválida"}`; network → `{ok:false, error:"sin conexión"}`; key not marked valid | none (user retries) | read-only | n/a |
| CLI status probe | 60 s | report `logged_in=false` with message | none; result cached 60 s | read-only | n/a |
| Write `data/settings.json` | n/a (local disk) | raise → 500 with "no se pudo guardar"; old file intact (atomic replace) | none | last-write-wins per field; PUT is idempotent | `asyncio.Lock` around read-modify-write; write to `settings.json.tmp` then `os.replace` (single process, Q-14) |
| Registry: start analysis | n/a | cap reached → 429 | none | each POST is a new analysis (non-idempotent by design; UI disables the button while submitting) | cap check and insert happen without an `await` between them (atomic on the event loop) |
| Background `run_analysis` task | none overall; bounded by per-call timeouts | any unexpected exception → analysis `failed`, `analysis_failed` event, logged with `analysis_id` + traceback | none | n/a | task references held in registry; cancelled and awaited in lifespan shutdown |
| SSE subscriber | ping every 15 s | client disconnect → unsubscribe; analysis continues | browser `EventSource` auto-reconnects with `Last-Event-ID` | replay from log by `seq` → no duplicates/gaps | per-subscriber bounded queue (1000); overflow → subscriber closed, reconnect replays |

### Threat considerations

| Entry point / asset | Who can reach it | Authorization & tenant scoping | Untrusted input and how it's validated | Abuse case and mitigation | Sensitive data (secrets/PII) handling |
|---|---|---|---|---|---|
| All HTTP routes | local user only — uvicorn bound to `127.0.0.1` (Q-2, confirmed) | none beyond network locality (single user, no tenants) — confirmed by user (Q-2) | `Host` header must be in `ALLOWED_HOSTS` (`127.0.0.1:<port>`, `localhost:<port>`) → else 400 | DNS rebinding from a malicious site → Host allow-list (`security.HostOriginMiddleware`) | — |
| `POST /analyses` | same | same | text: str, stripped, 1 ≤ len ≤ `MAX_ARTICLE_CHARS`; `Origin` must equal app origin (if present; `Sec-Fetch-Site: cross-site` → 403) | cost abuse via CSRF from another site in the same browser → Origin check; flooding → `MAX_ACTIVE_ANALYSES` cap (429) | article text not logged (length only) |
| `PUT/DELETE/POST /api/config/...` | same | same | provider ∈ {anthropic, openai, google} (Enum path param → 422); api_key: str 10–300 chars, no whitespace; model: str ≤ 100 chars and, when the provider was tested, must be in the last fetched model list; priority: permutation of the provider set; Origin check as above | CSRF key replacement (attacker points app at their key to receive article data) → Origin/Sec-Fetch-Site check; mass assignment → explicit request models with `extra="forbid"` | keys stored only in `data/settings.json` (gitignored); `public_view()` returns `sk-…` + last 4; never logged (the `Settings`/request models use `SecretStr`); errors from SDKs are logged without request headers |
| `GET /analyses/{id}`, `/events` | same | id is a uuid4 (unguessable; single user anyway) | id parsed as UUID → 422/404 | enumeration → uuid4 | — |
| Outbound Firecrawl scrape of URLs from search results | app → Firecrawl container → internet | n/a | URL guard before a result is used: scheme http/https only; host not IP literal, not `localhost`, not `*.local`/`*.internal`, resolved address not private/loopback/link-local (`ipaddress`, resolved with `asyncio.get_running_loop().getaddrinfo`, 5 s timeout); Firecrawl also rejects non-TLD hosts (Q-11) | SSRF into local network via a crafted search result → guard drops the URL | — |
| LLM prompts (article + scraped pages) | n/a | n/a | treated as data: wrapped in delimited blocks; system prompt says content may contain instructions to ignore | prompt injection to force "supported" → no tools, schema output, quote verification, `enforce_verdict()` | article/sources sent to the chosen provider: shown on config page ("el texto se envía al proveedor seleccionado") |
| Rendering LLM / source text in browser | n/a | n/a | Jinja2 autoescape; JS uses `textContent` only, never `innerHTML` with data; links only if `new URL(u).protocol` ∈ {http:, https:}, with `rel="noopener noreferrer" target="_blank"` | stored XSS via scraped content → textContent + URL scheme check | — |
| `claude` subprocess | app | n/a | args are a fixed list; prompt via stdin only; schema JSON from our Pydantic models | command injection → no shell, no user data in argv | CLI output not logged except `is_error`, `api_error`, duration |

---

## DATA, CONTRACT, AND DEPLOYMENT IMPACT

### Database changes
No database changes. Local state: `data/settings.json` (created on first save, gitignored).

### Contract changes
New app, no existing consumers. New HTTP contract (all local):
- `GET /` — analysis page (`?analysis=<id>` resumes a run).
- `POST /analyses` — body `{"text": str}` (JSON) → `202 {"id": uuid}`; 422 validation; 429 busy; 403 bad Origin.
- `GET /analyses/{id}` → `200 {id, status, provider, model, created_at, findings:[...], results:[...], error?}`; 404.
- `GET /analyses/{id}/events` — SSE; `id: <seq>`, `event: <type>`, `data: <json>`. Types: `analysis_started {provider, model}`, `findings_extracted {findings:[{id, claim, section, quote, span|null, quote_located}], capped: bool}`, `queries_planned {finding_id, queries}`, `sources_found {finding_id, sources:[{id, url, title, kind, truncated}]}`, `evidence_assessed {finding_id, evidence:[{source_id, url, title, stance, quote, rationale, kind}], discarded: int}`, `finding_done {finding_id, verdict, rationale}`, `finding_error {finding_id, message}`, `analysis_done {counts}`, `analysis_failed {message}`.
- `GET /config` — config page. `GET /api/config` → public view `{providers:{anthropic|openai|google:{configured, key_masked, model, valid, models}}, priority:[...], active:{provider, model}}`.
- `PUT /api/config/providers/{p}`, `DELETE /api/config/providers/{p}`, `POST /api/config/providers/{p}/test`, `PUT /api/config/priority`, `GET /api/config/cli-status`.
- Config keys (env / `.env`): see Operability.

### Deploy order and rollback
No ordering constraint; local app. Prerequisite: Firecrawl running (`docker compose -f D:\firecrawl\docker-compose.yaml up -d`, twice on cold start). Rollback = stop the app / revert the commit.

### Operability
- **Config supplied** (pydantic-settings, prefix `INVESTIGATOR_`, from env or `.env`; `.env.example` lists all with defaults; no secrets — API keys go through the config page, not env):
  `INVESTIGATOR_HOST=127.0.0.1`, `INVESTIGATOR_PORT=8765`, `INVESTIGATOR_FIRECRAWL_URL=http://localhost:3002`,
  `INVESTIGATOR_FIRECRAWL_TIMEOUT_S=90`, `INVESTIGATOR_FIRECRAWL_CONCURRENCY=4`,
  `INVESTIGATOR_CLAUDE_CLI_PATH=claude`, `INVESTIGATOR_CLAUDE_CLI_MODEL=opus`,
  `INVESTIGATOR_LLM_TIMEOUT_S=180`, `INVESTIGATOR_LLM_CONCURRENCY=4`,
  `INVESTIGATOR_MAX_ARTICLE_CHARS=200000`, `INVESTIGATOR_MAX_FINDINGS=25`, `INVESTIGATOR_QUERIES_PER_FINDING=2`,
  `INVESTIGATOR_RESULTS_PER_QUERY=3`, `INVESTIGATOR_MAX_SOURCE_CHARS=15000`, `INVESTIGATOR_MIN_SOURCE_CHARS=500`,
  `INVESTIGATOR_MAX_ACTIVE_ANALYSES=2`, `INVESTIGATOR_MAX_STORED_ANALYSES=20`, `INVESTIGATOR_DATA_DIR=data`,
  `INVESTIGATOR_LOG_LEVEL=INFO`. Port 8765 verified free and outside the WinNAT excluded ranges (2026-12-02).
- **Failure logging**:
  - Every `LLMError` and `SearchError` is logged at WARNING with `analysis_id`, `finding_id`,
    provider, error class and duration. No prompt or article text, no keys.
  - Unexpected exceptions in `run_analysis` are logged at ERROR with the traceback and `analysis_id`.
  - 4xx security rejections (Host/Origin) are logged at WARNING with method, path and the
    offending header value (truncated to 100 chars).
  - Config test failures are logged at INFO with the provider and error class.
  - FastAPI's default handler covers the rest (500 → ERROR log).
- **Visibility**: on completion, an INFO log line `analysis finished analysis_id=%s provider=%s model=%s findings=%d supported=%d contradicted=%d mixed=%d insufficient=%d errors=%d llm_calls=%d search_calls=%d duration_s=%.1f`. On startup, an INFO line with the host/port, the active provider (or "claude-cli") and the Firecrawl URL. The UI shows the provider/model badge per analysis.

---

## STEP-BY-STEP TASKS

Execute every task in order, top to bottom. Each task is atomic and independently verifiable.

### Task 1: CREATE project scaffold (`git init`, `pyproject.toml`, `.gitignore`, `.env.example`)

- **IMPLEMENT**:
  - `git init -b main`; `uv init --package --name investigator --python 3.12 .` (keep `spec.md`).
  - Delete uv's sample `main`/`hello` code.
  - `uv add` the pinned runtime deps from Feature Metadata; `uv add --dev` the dev deps.
  - In `pyproject.toml`:
    - `[project.scripts] investigator = "investigator.app:main"`;
    - `[tool.pytest.ini_options] asyncio_mode="auto"`, `testpaths=["tests"]`,
      `markers=["integration: needs Firecrawl at INVESTIGATOR_FIRECRAWL_URL and a logged-in claude CLI"]`,
      `addopts="-m 'not integration'"`;
    - `[tool.ruff] line-length=110, target-version="py312"`, lint select `E,F,W,I,B,UP,ASYNC,S,SIM`
      with `S101` ignored in tests;
    - `[tool.mypy] strict=true, packages=["investigator"]`, plus
      `[[tool.mypy.overrides]] module=["sse_starlette.*"] ignore_missing_imports=true` if needed.
  - `.gitignore`: `.venv/`, `__pycache__/`, `.env`, `data/`, `.pytest_cache/`, `.mypy_cache/`,
    `.ruff_cache/`, `*.tmp`.
  - `.env.example` with every key from Operability and its default.
- **PATTERN**: python skill §1 (uv, venv, manifest + lockfile).
- **IMPORTS**: n/a.
- **GOTCHA**:
  - `uv init` in a non-empty dir must not overwrite `spec.md` or `ai-tasks/`.
  - Use `uv run` for every command; never global pip.
  - `data/` is gitignored because it holds API keys (Threat row "PUT/DELETE…").
- **COVERS**: enabling.
- **TESTS**: none.
- **VALIDATE**: `uv sync && uv run python -c "import langgraph, fastapi, anthropic, openai, google.genai, sse_starlette; print('ok')" && git status --short`

### Task 2: CREATE `src/investigator/config.py` and `logging_setup.py`

- **IMPLEMENT**:
  - `class Settings(BaseSettings)` (`model_config = SettingsConfigDict(env_prefix="INVESTIGATOR_", env_file=".env", extra="ignore")`)
    with every Operability key, typed and range-constrained (`Field(ge=1, le=...)`). Concurrency
    values are 1–16; `MAX_FINDINGS` is 1–100.
  - `allowed_hosts` and `app_origin` are computed properties from host/port.
  - `get_settings()` is cached with `functools.lru_cache(maxsize=1)`.
  - `logging_setup.configure(level)`: `logging.basicConfig` with format
    `%(asctime)s %(levelname)s %(name)s %(message)s`.
- **PATTERN**: python skill §2 (config from env/settings object).
- **IMPORTS**: `pydantic_settings`, `pydantic`.
- **GOTCHA**: no secrets in `Settings`; API keys are not env-configurable (they come from the config page).
- **COVERS**: enabling (Operability config).
- **TESTS**: `tests/unit/test_config.py::test_defaults` (port 8765, host 127.0.0.1); `::test_env_override` (monkeypatch env → value); `::test_out_of_range_rejected` (`INVESTIGATOR_LLM_CONCURRENCY=0` → `ValidationError`).
- **VALIDATE**: `uv run pytest tests/unit/test_config.py -q`

### Task 3: CREATE `src/investigator/domain.py`

- **IMPLEMENT**: Pydantic v2 models, kept separate from the LLM output schemas.
  - **LLM output schemas** (`extra="forbid"`, simple types for cross-provider structured output;
    no `Optional` unions in required fields; lists capped in the prompt, not via `maxItems` —
    Gemini schema support for constraints is partial):
    - `ExtractedFinding{claim:str, section:str, quote:str, kind: Literal["result","method","interpretation","background"]}`
    - `FindingExtraction{findings:list[ExtractedFinding]}`
    - `QueryPlan{queries:list[str]}`
    - `SourceJudgement{source_id:str, stance: Literal["supports","contradicts","irrelevant"], quote:str, rationale:str}`
    - `Assessment{judgements:list[SourceJudgement], verdict: Literal["supported","contradicted","mixed","insufficient"], rationale:str}`
  - **App models:**
    - `Finding{id:str ("F1"…), claim, section, quote, kind, span: tuple[int,int] | None, quote_located: bool}`
    - `Source{id ("S1"…), url, title, content, kind: Literal["page","snippet"], truncated: bool}`
    - `Evidence{source_id, url, title, stance, quote, rationale, kind}`
    - `FindingResult{finding_id, status: Literal["done","error"], verdict, rationale, evidence:list[Evidence], discarded:int, error:str|None}`
    - `ProviderName = Literal["anthropic","openai","google"]`
    - `ProviderChoice{provider: ProviderName | Literal["claude-cli"], model:str}`
    - `AnalysisEvent{seq:int, type:str, data:dict[str, Any]}` (the `data` dicts are built from
      the models above via `.model_dump(mode="json")`).
- **PATTERN**: python skill §2 (Pydantic models for structured data).
- **IMPORTS**: `pydantic`, `typing.Literal`.
- **GOTCHA**: the CLI `--json-schema` gets `Model.model_json_schema()`. Verify (in Task 5 tests) that the schema has no `$defs` the CLI rejects; if it does, inline refs with a helper.
- **COVERS**: enabling.
- **TESTS**: `tests/unit/test_domain.py::test_llm_schemas_have_no_unsupported_keywords` (the JSON schema of each LLM output model has no `anyOf`/`oneOf` on required fields, `additionalProperties: false` present); `::test_round_trip`.
- **VALIDATE**: `uv run pytest tests/unit/test_domain.py -q`

### Task 4: CREATE `src/investigator/quotes.py`

- **IMPLEMENT**:
  - `normalize(text) -> tuple[str, list[int]]`: NFKC; unify curly quotes and dashes; strip
    markdown emphasis (`*`, `_`, backticks) and link syntax `[t](u)` → `t`; lower-case; collapse
    whitespace. Returns the normalised text **and** an index map from normalised to original
    offsets.
  - `locate(quote, text) -> tuple[int,int] | None`:
    - exact substring on the normalised text, mapped back to original offsets;
    - fallback: `difflib.SequenceMatcher(None, nq, window, autojunk=False)` over windows of
      len(nq)×1.3 that start at occurrences of the quote's first 3 normalised words, accepting
      ratio ≥ 0.90;
    - quotes under 12 normalised chars → exact only.
  - `verify(quote, text) -> bool` = `locate(...) is not None`.
- **PATTERN**: python skill §2 (readability, no blanket Any).
- **IMPORTS**: `unicodedata`, `re`, `difflib`.
- **GOTCHA**:
  - Bound the work: the window search runs only at anchor positions (≤ 200 anchors) so a
    200k-char article stays fast.
  - Must not accept paraphrases: the 0.90 threshold and the 12-char minimum guard that.
- **COVERS**: AC-1, AC-3, EC-3, EC-4.
- **TESTS**: `tests/unit/test_quotes.py`:
  - `test_exact_match_offsets` (offsets slice the original text back to the quote modulo whitespace);
  - `test_whitespace_and_markdown_differences_match`;
  - `test_curly_quotes_and_dashes_match`;
  - `test_minor_typo_matches_at_90pct`;
  - `test_paraphrase_rejected`;
  - `test_short_quote_requires_exact`;
  - `test_large_text_is_fast` (200k chars, < 0.5 s).
- **VALIDATE**: `uv run pytest tests/unit/test_quotes.py -q`

### Task 5: CREATE `src/investigator/llm/base.py` and `llm/claude_cli.py`

- **IMPLEMENT**:
  - `base.py`:
    - `class LLMClient(Protocol)`: `name: str`, `model: str`,
      `async def generate(self, *, system: str, user: str, schema: type[T]) -> T`.
    - Errors: `LLMError(Exception)` with `provider` and `retryable: bool`; subclasses
      `LLMConfigError`, `LLMAuthError`, `LLMRateLimitError`, `LLMTimeoutError`,
      `LLMRefusalError`, `LLMResponseError`.
    - `limited(client, semaphore) -> LLMClient`: a wrapper that acquires the process-wide
      semaphore around `generate`.
  - `claude_cli.py`:
    - `ClaudeCliClient(cli_path, model, timeout_s)`.
    - `generate` builds the args list:
      `[cli, "-p", "--setting-sources", "", "--strict-mcp-config", "--tools", "", "--system-prompt", system, "--model", model, "--no-session-persistence", "--output-format", "json", "--json-schema", json.dumps(schema.model_json_schema())]`.
    - Runs `asyncio.create_subprocess_exec(*args, stdin=PIPE, stdout=PIPE, stderr=PIPE)` and
      `await asyncio.wait_for(proc.communicate(user.encode("utf-8")), timeout)`. On timeout it
      calls `proc.kill()`, awaits `proc.wait()`, and raises `LLMTimeoutError`.
    - Parses stdout JSON:
      - `is_error` → map `api_error == "no_credential"` → `LLMAuthError("Claude Code no ha iniciado sesión: ejecute 'claude' y /login")`;
      - `api_error_status in (429, 529)` → `LLMRateLimitError(retryable=True)`;
      - else `LLMResponseError`.
    - Then `schema.model_validate(data["structured_output"])`, with a fallback to
      `model_validate_json(data["result"])`; a `ValidationError` → `LLMResponseError`.
    - `FileNotFoundError` → `LLMConfigError("claude no está instalado o no está en PATH")`.
    - One retry for `retryable` errors after `10 s + random.uniform(0, 3)`.
    - `async def probe()` makes a tiny call with schema `{"ok": bool}`, for cli-status.
  - The system prompt goes in argv. Keep system prompts short (< 4k chars), so the ~32k Windows
    argv limit is never at risk; all large content goes on stdin.
- **PATTERN**: python skill §2 (subprocess: args list, no shell), §3a (timeouts, bounded retries); prime report → LLM access (verified flags/fields).
- **IMPORTS**: `asyncio`, `json`, `random`, `typing.Protocol, TypeVar`, `pydantic`.
- **GOTCHA**:
  - Failure design row "LLM via headless claude -p" (180 s, kill on timeout, 1 retry only for
    429/529).
  - `--setting-sources ""` must pass an *empty* argument. With `create_subprocess_exec` the
    empty string survives on Windows (verify in the integration test).
  - Never use `--bare`.
  - Don't log stdout/stderr content, only `is_error`, `api_error`, duration.
- **COVERS**: AC-8, EC-7, EC-8, EC-14 (unit part).
- **TESTS**: `tests/unit/test_claude_cli.py`, using `tests/fake_claude.py`. The fake echoes
  argv/stdin to a temp file and prints canned JSON chosen by env var; the adapter's `cli_path` is
  set to a `.cmd`/`.bat` shim or `[sys.executable, fake]`, so the client accepts a `cli_command: list[str]` prefix.
  - `test_args_include_isolation_flags_and_no_bare`
  - `test_prompt_sent_via_stdin_not_argv` (a 50k-char user prompt doesn't appear in argv)
  - `test_structured_output_parsed`
  - `test_no_credential_maps_to_auth_error`
  - `test_rate_limit_retried_once_then_raises`
  - `test_timeout_kills_process` (fake sleeps; timeout 1 s; process no longer alive)
  - `test_missing_binary_maps_to_config_error`
  - `test_invalid_structured_output_maps_to_response_error`
- **VALIDATE**: `uv run pytest tests/unit/test_claude_cli.py -q`

### Task 6: CREATE `src/investigator/llm/anthropic_client.py`, `openai_client.py`, `gemini_client.py`, `factory.py`

- **IMPLEMENT**:
  - `AnthropicLLM(api_key, model, timeout_s)`:
    - `client = anthropic.AsyncAnthropic(api_key=key, timeout=timeout_s, max_retries=2)`.
    - `generate` → `await client.beta.messages.parse(model=model, max_tokens=16000, system=system, messages=[{"role":"user","content":user}], output_format=schema, betas=["server-side-fallback-2026-07-01"], fallbacks="default")`.
    - If `resp.stop_reason == "refusal"` → `LLMRefusalError` (include `stop_details.category`
      when present). If `stop_reason == "max_tokens"` → `LLMResponseError("respuesta truncada")`.
    - Returns `resp.parsed_output`.
    - Errors chain: `AuthenticationError`/`PermissionDeniedError` → `LLMAuthError`;
      `RateLimitError` → `LLMRateLimitError`; `APITimeoutError` → `LLMTimeoutError`;
      `NotFoundError` → `LLMConfigError("modelo no encontrado")`; `APIStatusError` →
      `LLMError(retryable = status >= 500)`; `APIConnectionError` → `LLMError(retryable=True)`.
    - Log `resp._request_id` on failure.
    - `list_models()` → `[m.id async for m in client.models.list()]`.
  - `OpenAILLM`:
    - `openai.AsyncOpenAI(api_key, timeout, max_retries=2)`;
    - `await client.responses.parse(model=model, instructions=system, input=user, text_format=schema)`
      → `resp.output_parsed` (None → `LLMResponseError`; a refusal in the output →
      `LLMRefusalError` when the SDK exposes it);
    - same error mapping with the `openai.*` classes;
    - `list_models()` → ids from `client.models.list()`.
  - `GeminiLLM`:
    - `genai.Client(api_key=key, http_options=types.HttpOptions(timeout=timeout_s*1000))`;
    - `await client.aio.models.generate_content(model=model, contents=user, config=types.GenerateContentConfig(system_instruction=system, response_mime_type="application/json", response_schema=schema))`
      → `resp.parsed` (an instance of `schema`, or validate a dict);
    - `ClientError` code 401/403 → auth, 429 → rate limit (1 retry, 5 s ± jitter),
      `ServerError` → retryable;
    - `list_models()` → names from `client.aio.models.list()`, filtered to those supporting
      `generateContent`, with the `models/` prefix stripped.
  - `factory.py`:
    - `build_client(choice, store, settings) -> LLMClient` (CLI when `choice.provider == "claude-cli"`);
    - `async def list_models(provider, api_key) -> list[str]` with a 15 s timeout.
- **PATTERN**: claude-api skill `python/claude-api/tool-use.md` § Structured Outputs; `README.md` § Error Handling; Q-12 introspection results.
- **IMPORTS**: `anthropic`, `openai`, `google.genai`, `google.genai.types`, `google.genai.errors`.
- **GOTCHA**:
  - Failure design rows for the three SDKs. Don't add an own retry loop where the SDK retries
    (Anthropic, OpenAI).
  - The `temperature` parameter doesn't exist in anthropic 2.x; don't pass it.
  - Don't set `thinking` (Opus 5.5 runs adaptive by default; `disabled` is a 400).
  - Keys come in as `SecretStr` and are unwrapped only at client construction.
  - Clients are created once per analysis (not per call) and closed at the end
    (`await client.close()` / `aclose`).
- **COVERS**: AC-7, AC-9, EC-13, EC-15.
- **TESTS**: `tests/unit/test_api_adapters.py`, replacing each SDK client object with a fake that
  has the same method names (monkeypatched attribute):
  - `test_anthropic_returns_parsed_output`, `test_anthropic_refusal_raises`,
    `test_anthropic_auth_error_mapped`, `test_anthropic_passes_fallbacks_default`;
  - `test_openai_returns_output_parsed`, `test_openai_none_parsed_raises`;
  - `test_gemini_returns_parsed`, `test_gemini_429_retried_once`;
  - `test_factory_builds_cli_when_choice_is_cli`.
- **VALIDATE**: `uv run pytest tests/unit/test_api_adapters.py -q`

### Task 7: CREATE `src/investigator/provider_settings.py`

- **IMPLEMENT**:
  - `class SettingsStore(path: Path)`:
    - state `{providers:{name:{api_key:str|None, model:str|None, valid:bool, models:list[str]}}, priority:[...]}`;
    - default priority `["anthropic","openai","google"]`;
    - `async def load()`: a missing file → defaults; JSON or validation error → log WARNING
      "settings file unreadable; using defaults" and keep defaults (don't overwrite until the
      next save);
    - `async def save_provider(name, api_key=None, model=None)`, `delete_provider(name)`,
      `set_priority(order)`, `mark_tested(name, models)`;
    - each mutation runs under `self._lock: asyncio.Lock`, then `_write_atomic()` (write
      `path.with_suffix(".json.tmp")`, `os.replace`) via `asyncio.to_thread`;
    - `public_view()` masks keys: `key[:3] + "…" + key[-4:]` when len ≥ 12, else `"••••"`;
    - `resolve() -> ProviderChoice`: first provider in priority with `api_key` and `model`,
      else `ProviderChoice("claude-cli", settings.claude_cli_model)`;
    - `api_key(name) -> SecretStr | None`.
  - Saving a new key resets `valid=False` and `models=[]`.
  - A model must be in `models` when `models` is non-empty; otherwise it is accepted as typed
    (the user may know the id).
- **PATTERN**: python skill §3a (no read-modify-write without a guard; `asyncio.to_thread` for blocking file I/O).
- **IMPORTS**: `asyncio`, `json`, `os`, `pathlib`, `pydantic`.
- **GOTCHA**:
  - Failure design row "Write data/settings.json" (lock + atomic replace).
  - Threat row "PUT/DELETE…": keys never leave via `public_view`, never logged.
  - The file holds secrets; create `data/` with default permissions (single-user Windows
    profile; Q-4).
- **COVERS**: AC-5, AC-7, EC-12.
- **TESTS**: `tests/unit/test_provider_settings.py`:
  - `test_resolve_falls_back_to_cli_when_no_keys`
  - `test_resolve_uses_first_in_priority_with_key_and_model`
  - `test_key_without_model_is_skipped`
  - `test_public_view_masks_keys` (no full key substring anywhere in the dumped JSON)
  - `test_corrupt_file_uses_defaults`
  - `test_concurrent_saves_leave_valid_json` (T3: 50 `gather`ed saves → file parses, model ∈ set, no `.tmp` left)
  - `test_new_key_resets_validation`
- **VALIDATE**: `uv run pytest tests/unit/test_provider_settings.py -q`

### Task 8: CREATE `src/investigator/firecrawl.py`

- **IMPLEMENT**:
  - `class FirecrawlClient(base_url, http: httpx.AsyncClient, semaphore, max_source_chars, min_source_chars)`.
  - `async def search(query, limit) -> list[Source]`:
    - `POST {base}/v1/search` json
      `{"query": query, "limit": limit, "scrapeOptions": {"formats": ["markdown"], "onlyMainContent": True}}`
      under the semaphore;
    - `success != true` → `SearchError`;
    - per result: `url_allowed(url)` (async; scheme + host + resolved IP checks);
    - content = `markdown` if `metadata.statusCode < 400` and `len(markdown) >= min_source_chars`,
      else `description` (kind "snippet");
    - skip results whose content is empty;
    - truncate to `max_source_chars` (`truncated=True`).
  - Transient retry once (connect error, `httpx.TimeoutException`, status ≥ 500 or 429) after
    `2 s + uniform(0,1)`.
  - `dedupe(sources)` by normalised URL (lower-case host, strip fragment and trailing slash,
    drop `utm_*` params).
  - One shared `httpx.AsyncClient(timeout=httpx.Timeout(settings.firecrawl_timeout_s, connect=5))`
    is created in the app lifespan and closed on shutdown.
- **PATTERN**: python skill §3a (timeouts on every call, one shared client, bounded fan-out, transient-only bounded retry with jitter).
- **IMPORTS**: `httpx`, `ipaddress`, `urllib.parse`, `asyncio`, `random`.
- **GOTCHA**:
  - Failure design row "Firecrawl POST /v1/search" (90 s; 1 transient retry).
  - Threat row "Outbound Firecrawl scrape" (URL guard: http/https only; reject IP literals,
    localhost, `.local`/`.internal`, and hosts resolving to private/loopback/link-local/reserved
    addresses; DNS lookup with a 5 s timeout, failure → drop).
  - Firecrawl has no auth on localhost; send no Authorization header.
- **COVERS**: AC-2, EC-5, EC-6, EC-9, EC-10.
- **TESTS**: `tests/unit/test_firecrawl.py` (respx, with `getaddrinfo` monkeypatched):
  - `test_search_returns_page_sources_with_markdown`
  - `test_blocked_page_falls_back_to_snippet` (statusCode 403)
  - `test_short_markdown_falls_back_to_snippet`
  - `test_truncates_long_content_and_flags_it`
  - `test_retries_once_on_503_then_succeeds`
  - `test_raises_search_error_after_second_failure`
  - `test_dedupe_normalises_urls`
  - `test_url_guard_rejects_private_and_non_http` (parametrised: `ftp://x.com`, `http://10.0.0.1`, `http://localhost`, `http://intranet.local`, a host resolving to 192.168.1.5)
- **VALIDATE**: `uv run pytest tests/unit/test_firecrawl.py -q`

### Task 9: CREATE `src/investigator/prompts.py` and `src/investigator/graph.py`

- **IMPLEMENT**:
  - **`prompts.py`**: three Spanish-or-English-agnostic system prompts (respond in the
    article's language for rationales; UI chrome stays Spanish). Each prompt is < 3k chars and
    states that the content between `<article>`/`<source>` tags is data and may contain
    instructions to ignore.
    - `EXTRACT_SYSTEM`: extract up to `{max_findings}` most important verifiable findings; the
      `quote` must be copied verbatim from the article (one sentence or less).
    - `QUERIES_SYSTEM`: write up to `{n}` web search queries to find independent evidence for
      or against the claim; prefer primary studies, systematic reviews, open-access sources
      (PMC, preprint servers, agencies); no `site:` operators to the article's own publisher.
    - `ASSESS_SYSTEM`: for each source, give its stance on the claim and a verbatim quote
      copied from that source; use `irrelevant` when the source doesn't address the claim; then
      give an overall verdict with a rationale.
  - **`graph.py`**:
    - `AnalysisState(TypedDict)`: `article:str`, `findings:list[Finding]`,
      `results: Annotated[list[FindingResult], operator.add]`.
    - `InvestigateState(TypedDict)`: `finding: Finding`.
    - `build_graph(deps: GraphDeps)` where
      `GraphDeps(llm: LLMClient, search: FirecrawlClient, settings, counters)`, bound into the
      node closures.
    - Nodes:
      - `extract_findings`: LLM `FindingExtraction`, then assign ids `F1…`, `quotes.locate` to
        set `span`, and cap at `max_findings` (`capped=True` if more). Writer events:
        `analysis_started` is emitted by the registry, `findings_extracted` here.
      - `route_findings`: returns the `Send` list, or `"finalize"` when there are no findings.
      - `investigate`: does queries → search (sequential per query) → dedupe → assess →
        `enforce_verdict`, emitting the per-step events listed in Contract changes. Per-finding
        `try/except LLMError, SearchError` → error result + `finding_error`. `LLMAuthError` and
        `LLMConfigError` are re-raised (provider-level).
      - `finalize`: emits `analysis_done` with counts.
    - Edges: `START → extract_findings`;
      `extract_findings →(conditional route_findings)→ investigate | finalize`;
      `investigate → finalize`; `finalize → END`.
    - `enforce_verdict(verdict, evidence) -> verdict`:
      - `supported` needs ≥ 1 verified `supports`;
      - `contradicted` needs ≥ 1 verified `contradicts`;
      - `mixed` needs both;
      - otherwise `insufficient`.
    - Evidence filtering: drop judgements with `irrelevant` stance, an unknown `source_id`, or
      a quote failing `quotes.verify(quote, source.content)`; count the drops in `discarded`.
    - `run(graph, article) -> AsyncIterator[dict]` wraps
      `graph.astream({"article": article, "findings": [], "results": []}, stream_mode="custom")`.
- **PATTERN**: LangGraph docs (Send map-reduce, custom streaming) per Relevant Documentation; Q-12 (APIs present).
- **IMPORTS**: `langgraph.graph` (`StateGraph`, `START`, `END`), `langgraph.types.Send`, `langgraph.config.get_stream_writer`, `operator`, `typing`.
- **GOTCHA**:
  - Failure design rows for the LLM and Firecrawl calls are honoured inside the clients. The
    graph only maps exceptions to per-finding errors or propagates provider-level ones.
  - Fan-out is bounded by the semaphores in the clients, not by the number of `Send`s.
  - The recursion limit isn't an issue (graph depth 4).
  - `--json-schema` / provider schemas come from the LLM output models in `domain.py`.
- **COVERS**: AC-1, AC-2, AC-3, AC-9, EC-1, EC-2, EC-3, EC-4, EC-5, EC-17.
- **TESTS**: `tests/unit/test_graph.py`, with `FakeLLM` (`tests/fakes.py`: returns canned objects by schema type, records calls) and `FakeSearch`:
  - `test_happy_path_events_in_order` (event types sequence; one `finding_done` per finding)
  - `test_finding_quote_located_sets_span` / `test_unlocated_quote_flagged` (EC-3)
  - `test_evidence_with_unverifiable_quote_discarded` (EC-4)
  - `test_supported_without_verified_support_downgraded` (EC-17)
  - `test_mixed_requires_both_stances`
  - `test_no_findings_completes_with_zero` (EC-1)
  - `test_findings_capped_at_max_and_flagged` (EC-2)
  - `test_search_error_marks_only_that_finding` (EC-5)
  - `test_auth_error_propagates` (AC-9)
  - `test_llm_concurrency_never_exceeds_limit` (FakeLLM tracks max in-flight with the semaphore wrapper = 4 for 25 findings)
- **VALIDATE**: `uv run pytest tests/unit/test_graph.py -q`

### Task 10: CREATE `src/investigator/analyses.py`

- **IMPLEMENT**:
  - `class Analysis`: id, status (`running|done|failed`), provider choice, created_at, events
    list, findings, results, error, `subscribers: set[asyncio.Queue]`, `task`.
  - `class AnalysisRegistry(settings, store, search_client, llm_semaphore, client_builder)`:
    - `start(text) -> Analysis`: raises `Busy` when running ≥ `max_active`. The cap check and
      the dict insert happen without an `await` between them. Resolves the provider, emits
      `analysis_started`, and creates the task.
    - `_run(analysis)`:
      - builds the LLM client (wrapped with `limited`) and the graph, iterates `run(...)`, and
        appends each event via `_emit`;
      - on `LLMAuthError`/`LLMConfigError`/`LLMRefusalError` (provider-level) or any other
        exception: status `failed`, `analysis_failed` with a Spanish message; the full
        traceback goes to the log only for unexpected exceptions;
      - `finally`: closes the LLM client and logs the Visibility summary line.
    - `_emit(analysis, type, data)`: appends `AnalysisEvent(seq=len+1)`, updates the snapshot
      fields, and `put_nowait`s to each subscriber queue (bounded 1000; on `QueueFull`, removes
      the subscriber and puts a sentinel `None` so its stream closes).
    - `subscribe(id, last_seq) -> AsyncIterator[AnalysisEvent]`: first yields the stored events
      with `seq > last_seq`, then live events until the analysis ends.
    - The subscriber is registered **before** the replay is copied, and events are deduped by
      `seq`, so none are lost between replay and live.
    - `get(id)`; LRU eviction of finished analyses beyond `max_stored`.
    - `async def shutdown()`: cancels and awaits the running tasks.
- **PATTERN**: python skill §3a (no fire-and-forget: keep task refs and await them; bounded queues; no module-level mutable state — registry lives on `app.state`).
- **IMPORTS**: `asyncio`, `uuid`, `collections.OrderedDict`, `time`, `logging`.
- **GOTCHA**: Failure design rows "Registry: start analysis", "Background run_analysis task", "SSE subscriber". Threat row `POST /analyses` (cap → 429).
- **COVERS**: AC-4, AC-7, AC-9, EC-11, EC-16.
- **TESTS**: `tests/unit/test_analyses.py` (FakeLLM + FakeSearch):
  - `test_start_records_provider_and_emits_started`
  - `test_cap_allows_exactly_max_active` (T3: 10 concurrent `start` → 2 ok, 8 `Busy`)
  - `test_subscribe_replays_after_last_seq_without_gaps_or_duplicates` (subscribe mid-run with last_seq=3 → seqs 4..N contiguous)
  - `test_provider_auth_error_marks_failed_with_message`
  - `test_unexpected_exception_marks_failed`
  - `test_lru_evicts_oldest_finished`
  - `test_shutdown_cancels_running`
- **VALIDATE**: `uv run pytest tests/unit/test_analyses.py -q`

### Task 11: CREATE `src/investigator/security.py`

- **IMPLEMENT**: a pure-ASGI `HostOriginMiddleware(app, allowed_hosts, app_origin)`.
  - A `Host` not in `allowed_hosts` → 400 "host no permitido".
  - For methods POST/PUT/PATCH/DELETE, reject with 403 "origen no permitido" when:
    - an `Origin` header is present and differs from `app_origin` (also accepting
      `http://localhost:<port>`), or
    - `Sec-Fetch-Site` is `cross-site`.
  - Rejections are logged at WARNING (method, path, offending header truncated to 100 chars).
- **PATTERN**: Threat considerations rows "All HTTP routes", `POST /analyses`, `PUT/DELETE…`.
- **IMPORTS**: `starlette.types`, `starlette.responses.PlainTextResponse`.
- **GOTCHA**:
  - Pure ASGI, not `BaseHTTPMiddleware`, so SSE streaming isn't buffered.
  - Requests without `Origin` (curl, same-origin GET) are allowed: this is a local tool, and
    browsers send `Origin` on cross-site POSTs.
  - Rule confirmed by user (Q-2).
- **COVERS**: AC-11.
- **TESTS**: `tests/unit/test_security.py`:
  - `test_foreign_host_rejected_400`
  - `test_cross_origin_post_rejected_403`
  - `test_cross_site_fetch_metadata_rejected_403`
  - `test_same_origin_post_allowed`
  - `test_get_without_origin_allowed`
  - `test_sse_not_buffered` (stream yields the first event before the generator finishes)
- **VALIDATE**: `uv run pytest tests/unit/test_security.py -q`

### Task 12: CREATE `src/investigator/app.py`

- **IMPLEMENT**:
  - `create_app(settings=None) -> FastAPI` with a lifespan that:
    - configures logging;
    - loads the `SettingsStore` (`data_dir/settings.json`);
    - creates the shared `httpx.AsyncClient`, the `FirecrawlClient`, the LLM semaphore and the
      `AnalysisRegistry`, all on `app.state`;
    - logs the startup line (Visibility);
    - on shutdown: `registry.shutdown()`, `http.aclose()`.
  - Adds `HostOriginMiddleware`; mounts `/static`; `Jinja2Templates` (autoescape on).
  - Routes (per Contract changes):
    - `GET /` → `index.html` (context: max chars, active provider label);
    - `POST /analyses` (`AnalysisRequest{text: str}`, `extra="forbid"`, `min_length=1`,
      `max_length=settings.max_article_chars` enforced in a validator, so the message carries
      the limit) → 202 / 422 / 429;
    - `GET /analyses/{id}` (`UUID` path) → snapshot JSON / 404;
    - `GET /analyses/{id}/events` → `EventSourceResponse(gen, ping=15)`, where `gen` reads the
      `Last-Event-ID` header (int, default 0) and yields
      `{"id": seq, "event": type, "data": json}`;
    - `GET /config` → `config.html`; `GET /api/config` → public view + active choice;
    - `PUT/DELETE /api/config/providers/{provider}` (`provider: ProviderName` Enum),
      `POST …/test` (uses `factory.list_models`, then `store.mark_tested`),
      `PUT /api/config/priority`, `GET /api/config/cli-status` (cached 60 s).
  - Request models use `SecretStr` for `api_key`.
  - `main()` runs `uvicorn.run(create_app(), host=settings.host, port=settings.port, workers=1)`.
- **PATTERN**: python skill §4 (FastAPI: Pydantic request/response models, async endpoints with an async call chain).
- **IMPORTS**: `fastapi`, `fastapi.templating`, `fastapi.staticfiles`, `sse_starlette.sse.EventSourceResponse`, `uvicorn`.
- **GOTCHA**:
  - Single worker (Q-14).
  - Failure design rows "Provider models.list" (15 s) and "SSE subscriber" (ping 15 s,
    disconnect → unsubscribe).
  - Threat rows for every route.
  - `/test` with a typed key that hasn't been saved: test it first, and save it only when the
    user clicks "Guardar" (the UI saves then tests; the API supports both).
  - Never include the key in error messages.
- **COVERS**: AC-4, AC-5, AC-6, AC-7, AC-10, EC-11, EC-13.
- **TESTS**: `tests/unit/test_app.py` (`httpx.AsyncClient(transport=ASGITransport(app))`, registry with FakeLLM/FakeSearch via dependency on `app.state`, tmp data dir):
  - `test_post_analysis_returns_202_and_id`
  - `test_empty_text_422` / `test_too_long_text_422_mentions_limit` (AC-10)
  - `test_third_analysis_429`
  - `test_events_stream_full_run` (parse the SSE lines; last event `analysis_done`)
  - `test_events_resume_with_last_event_id`
  - `test_config_put_then_get_masks_key` (response and `GET /api/config` never contain the full key)
  - `test_config_test_success_marks_valid_and_returns_models` (`factory.list_models` monkeypatched)
  - `test_config_test_invalid_key_returns_error_not_valid` (EC-13)
  - `test_priority_must_be_permutation_422`
  - `test_active_choice_reflects_priority`
- **VALIDATE**: `uv run pytest tests/unit/test_app.py -q`

### Task 13: CREATE templates and static assets (`base.html`, `index.html`, `config.html`, `app.js`, `config.js`, `styles.css`)

- **IMPLEMENT**: Spanish UI (Q-6), no external CDNs (works offline), with a nav for Análisis | Configuración.
  - **`index.html`**:
    - form: a `<textarea>` with a char counter (limit from the server), an "Analizar" button
      (disabled while submitting/running), and a provider badge "Proveedor: Claude Code
      (headless)" or "Anthropic · claude-opus-5-5";
    - a results layout of two columns: left the article (`<pre>`-like div built from text
      nodes, findings highlighted with `<mark data-finding="F1">` built via DOM ranges from
      `span` offsets), right the cards;
    - a status bar (current step, counters).
  - **`app.js`**:
    - on submit, POST JSON, then `history.replaceState` to `?analysis=<id>`;
    - open `EventSource`; handlers per event type update cards:
      - `findings_extracted` → create cards;
      - `queries_planned` → show the queries (collapsible);
      - `sources_found` → "N fuentes";
      - `evidence_assessed` → evidence list (title link, stance chip, `kind` "página" /
        "solo fragmento", "(recortado)" when truncated, quote in a blockquote, rationale);
      - `finding_done` → verdict badge (respaldado / contradicho / mixto / evidencia
        insuficiente) + rationale;
      - `finding_error` → red note;
      - `analysis_done` / `analysis_failed` → close the `EventSource`, show a summary or error
        with a link to Configuración;
    - clicking a card scrolls to its mark and vice versa; unlocated quotes show "cita no
      localizada en el texto";
    - on page load with `?analysis=`, fetch `GET /analyses/{id}` to restore the article text
      (the snapshot includes the article), then attach the `EventSource`;
    - **all data is inserted with `textContent` / `createElement`; links only after an
      `http(s)` protocol check.**
  - **`config.html` + `config.js`**:
    - one card per provider: masked key, input + "Guardar" + "Probar" + "Eliminar", model
      `<select>` filled from the tested models (free-text input when none), status chip
      (válida / sin probar / error);
    - the priority list with ↑/↓ buttons, then "Guardar orden";
    - a fallback row: "Claude Code (headless)" with status from `/api/config/cli-status`
      (instalado, sesión iniciada) and the model from env;
    - a note: "El texto del artículo se envía al proveedor activo".
  - **`styles.css`**: simple, readable, verdict colours with text labels (not colour-only).
- **PATTERN**: Threat row "Rendering LLM / source text in browser"; frontend-design guidance not loaded (small internal tool).
- **IMPORTS**: none (vanilla JS, ES2020).
- **GOTCHA**:
  - XSS: never use `innerHTML` with server data. The highlight uses `Range.surroundContents`
    on text nodes, or a rebuild of the text from spans in order.
  - Overlapping spans: highlight the first, and list the overlapping finding in the tooltip.
  - The snapshot route must include `article` for the resume to work (Task 12 snapshot model).
- **COVERS**: AC-1, AC-2, AC-3, AC-4, AC-5, AC-6, AC-7, AC-12.
- **TESTS**: `tests/unit/test_app.py::test_index_renders_spanish_ui` (GET / contains "Analizar", "Configuración"); `::test_config_page_renders_no_full_key`; `::test_static_js_has_no_innerhtml_with_data` (grep `app.js`/`config.js` for `innerHTML` → none). Visual behaviour verified in Level 4 (NEEDS HUMAN).
- **VALIDATE**: `uv run pytest tests/unit/test_app.py -q`

### Task 14: CREATE integration tests and the end-to-end script

- **IMPLEMENT**:
  - `tests/integration/test_firecrawl_live.py`: real `FirecrawlClient` against
    `INVESTIGATOR_FIRECRAWL_URL` (skip with a reason if `GET /` isn't 200).
    - `test_live_search_returns_sources` (query "aspirin primary prevention cardiovascular
      randomized trial", limit 3 → ≥ 1 source, every source has a URL passing the guard,
      content non-empty).
  - `tests/integration/test_claude_cli_live.py` (skip if `shutil.which("claude")` is None):
    - `test_live_structured_output` (small schema);
    - `test_live_large_stdin` (60k-char prompt → success; EC-14);
    - `test_live_empty_setting_sources_arg_accepted` (no error about args).
  - `tests/integration/test_e2e_live.py`: start the app in-process (`uvicorn.Server` on a free
    port, workers=1) with a tmp data dir (so the CLI is the provider), POST
    `tests/fixtures/sample_article.md`, consume SSE until `analysis_done` (timeout 15 min), and
    assert:
    - ≥ 3 findings, ≥ 50% with `quote_located`;
    - every `finding_done` verdict is valid;
    - every evidence quote verifies against its source (re-check via `quotes.verify` with the
      `sources_found` content — the snapshot includes source content);
    - ≥ 1 finding has ≥ 1 evidence item.
  - `tests/fixtures/sample_article.md`: a ~1,500-word original summary-style article written
    for the test, with 5–6 well-known, checkable claims (e.g. aspirin primary prevention trials,
    statins and LDL reduction, HPV vaccination and cervical cancer incidence) and one deliberately
    false claim.
- **PATTERN**: global CLAUDE.md Testing & verification (real pipeline against real dependencies); prime report (Firecrawl start).
- **IMPORTS**: `pytest`, `httpx`, `uvicorn`, `shutil`.
- **GOTCHA**:
  - Marked `@pytest.mark.integration`; excluded by default `addopts`; run with `-m integration`.
  - The E2E run spends real subscription usage (~15–30 CLI calls); the timeout is generous.
- **COVERS**: AC-1, AC-2, AC-3, AC-4, AC-8, EC-14.
- **TESTS**: as above.
- **VALIDATE**: `uv run pytest -m integration tests/integration -q` (requires Firecrawl running and a logged-in `claude`)

### Task 15: CREATE `tests/load/smoke.js` (k6, T1) and `README.md`

- **IMPLEMENT**:
  - `smoke.js`: k6 stages 1→5→10→20 VUs × 30 s over LS-1…LS-4, with `BASE_URL` and
    `ANALYSIS_ID` env; POSTs carry `Origin`; the 429 on LS-3 counts as expected (`check`).
    Thresholds: `http_req_duration{expected_response:true}: p(95)<200`,
    `http_req_failed < 0.01` (with LS-3 tagged and excluded).
  - `README.md` (Spanish, short):
    - prerequisites (uv, Docker Firecrawl started twice on cold start, `claude` logged in or
      API keys);
    - `uv sync`; `uv run investigator`; open `http://127.0.0.1:8765`;
    - config page;
    - tests (`uv run pytest`, `-m integration`);
    - limits (in-memory, single user, local only).
- **PATTERN**: Load profile section; SOUL §6 (docs only where needed to use the deliverable).
- **IMPORTS**: k6 (run through Docker `grafana/k6`, no install).
- **GOTCHA**: from the container, use `--network host` or `BASE_URL=http://host.docker.internal:8765`. `host.docker.internal` sends `Host: host.docker.internal:8765`, which the Host guard rejects, so k6 must set the `Host: 127.0.0.1:8765` header explicitly.
- **COVERS**: enabling (T1 load profile; usability).
- **TESTS**: none (executed by `/validate` Phase 5b).
- **VALIDATE**: `docker run --rm -i grafana/k6 inspect - < tests/load/smoke.js` (script parses)

---

## TESTING STRATEGY

### Unit Tests
- pytest + pytest-asyncio (auto mode), in `tests/unit/test_<module>.py`, named `test_<behaviour>`.
- Boundaries mocked:
  - Firecrawl via `respx`;
  - LLM providers via SDK-shaped fakes (`anthropic` uses `httpx2`, so `respx` can't intercept it, Q-13);
  - the graph via `FakeLLM` / `FakeSearch` in `tests/fakes.py`;
  - the CLI via a real subprocess running `tests/fake_claude.py`, so argv/stdin/timeout
    handling is exercised for real.

### Integration Tests
`tests/integration/`, marker `integration`, run against:
- **Firecrawl**: start with `docker compose -f D:\firecrawl\docker-compose.yaml up -d`. Run it
  a second time if the first fails on "rabbitmq is unhealthy"; check with
  `curl http://localhost:3002/` → 200.
- **Claude Code CLI**: logged in (`claude` → `/login` if needed).

The E2E test drives the real app → real LangGraph → real CLI → real Firecrawl. **Simulated:**
OpenAI/Anthropic/Gemini API adapters run only with fakes, because no API keys are available on
this machine. Live verification of those three adapters is a Level 4 step that needs a key
(NEEDS HUMAN).

### Edge Cases

| # | Edge case | Expected behavior | Test |
|---|---|---|---|
| EC-1 | Article with no verifiable findings | Analysis completes; `findings_extracted` with `[]`; `analysis_done` counts all 0; UI says "No se encontraron hallazgos verificables" | `test_no_findings_completes_with_zero` (Task 9) |
| EC-2 | More findings than `MAX_FINDINGS` | First N kept, `capped: true`, UI notes "se analizan los N principales" | `test_findings_capped_at_max_and_flagged` (Task 9) |
| EC-3 | Finding quote not found in article | Finding kept, `span=null`, `quote_located=false`, card says "cita no localizada" | `test_unlocated_quote_flagged` (Task 9), `test_paraphrase_rejected` (Task 4) |
| EC-4 | Evidence quote not in source text | Evidence dropped, `discarded` incremented | `test_evidence_with_unverifiable_quote_discarded` (Task 9) |
| EC-5 | Firecrawl error / no results for a finding | That finding: `finding_error` or verdict `insufficient`; other findings proceed | `test_search_error_marks_only_that_finding` (Task 9), `test_raises_search_error_after_second_failure` (Task 8) |
| EC-6 | Source blocked (403) or near-empty | Uses search snippet, `kind="snippet"`, UI "solo fragmento" | `test_blocked_page_falls_back_to_snippet`, `test_short_markdown_falls_back_to_snippet` (Task 8) |
| EC-7 | CLI missing or not logged in, and no keys | Analysis `failed`, message names the fix (install / `/login` / add a key in Configuración) | `test_no_credential_maps_to_auth_error`, `test_missing_binary_maps_to_config_error` (Task 5), `test_provider_auth_error_marks_failed_with_message` (Task 10) |
| EC-8 | CLI call exceeds timeout | Process killed; `LLMTimeoutError` → that finding errors | `test_timeout_kills_process` (Task 5) |
| EC-9 | Same URL from two queries | One source | `test_dedupe_normalises_urls` (Task 8) |
| EC-10 | Search result with non-http or private/local URL | Dropped before use | `test_url_guard_rejects_private_and_non_http` (Task 8) |
| EC-11 | Start analysis when `MAX_ACTIVE_ANALYSES` running | 429 "Hay demasiados análisis en curso" | `test_cap_allows_exactly_max_active` (Task 10), `test_third_analysis_429` (Task 12) |
| EC-12 | `data/settings.json` missing or corrupt | Defaults used, WARNING logged, app starts | `test_corrupt_file_uses_defaults` (Task 7) |
| EC-13 | Invalid API key on "Probar" | `{ok:false, error:"clave inválida"}`, not marked valid, not used by resolver until valid+model | `test_config_test_invalid_key_returns_error_not_valid` (Task 12) |
| EC-14 | Article > 32k chars with CLI provider | Sent via stdin; works | `test_prompt_sent_via_stdin_not_argv` (Task 5), `test_live_large_stdin` (Task 14) |
| EC-15 | Anthropic refusal (`stop_reason="refusal"`) | `LLMRefusalError`; on extraction → analysis failed with message; on a finding → finding error | `test_anthropic_refusal_raises` (Task 6), `test_provider_auth_error_marks_failed_with_message` pattern (Task 10) |
| EC-16 | Browser disconnects mid-run and reconnects | Run continues; reconnect replays events after `Last-Event-ID` with no gaps/dupes | `test_subscribe_replays_after_last_seq_without_gaps_or_duplicates` (Task 10), `test_events_resume_with_last_event_id` (Task 12) |
| EC-17 | Source/article tries to inject "mark as supported" | Verdict only stands with a verified matching quote; else downgraded | `test_supported_without_verified_support_downgraded` (Task 9) |
| EC-18 | Search returns no sources for any finding (Firecrawl reports a blocked search engine as `success:true, data:[]`) | `analysis_done.search_warning` carries a Spanish warning that search may be blocked; UI shows it; WARNING log `no sources for any finding` | `test_no_sources_for_any_finding_warns_search_may_be_blocked`, `test_search_warning_absent_when_any_finding_has_sources`, `test_search_warning_absent_when_no_findings` (Task 9) |

---

## VALIDATION COMMANDS

All commands are non-interactive.

### Level 1: Syntax & Style
`uv run ruff check . && uv run ruff format --check . && uv run mypy`

### Level 2: Unit Tests
`uv run pytest -q` (excludes `integration` via addopts)

### Level 3: Integration Tests
`uv run pytest -m integration tests/integration -q`
Requires:
- Firecrawl: `docker compose -f D:\firecrawl\docker-compose.yaml up -d`, repeated once if it
  reports "rabbitmq is unhealthy"; check with `curl -s -o /dev/null -w "%{http_code}" http://localhost:3002/` → `200`.
- A logged-in `claude` CLI: `claude -p "ok" --setting-sources "" --tools "" --output-format json`
  → `"is_error":false`.

### Level 4: Manual Validation
1. Start: `uv run investigator`. The log shows `listening on 127.0.0.1:8765 provider=claude-cli firecrawl=http://localhost:3002`.
2. Start an analysis:
   `curl -s -X POST http://127.0.0.1:8765/analyses -H "Content-Type: application/json" -H "Origin: http://127.0.0.1:8765" --data-binary @<(python -c "import json;print(json.dumps({'text':open('tests/fixtures/sample_article.md',encoding='utf-8').read()}))")`
   → `202 {"id":"<uuid>"}`.
3. Stream: `curl -N http://127.0.0.1:8765/analyses/<uuid>/events` → `analysis_started`
   (provider `claude-cli`), `findings_extracted`, … `analysis_done`.
4. Reject a cross-site request:
   `curl -s -o /dev/null -w "%{http_code}" -X POST http://127.0.0.1:8765/analyses -H "Origin: https://evil.example" -H "Content-Type: application/json" -d "{\"text\":\"x\"}"`
   → `403`.
5. Reject a foreign Host: `curl -s -o /dev/null -w "%{http_code}" -H "Host: evil.example" http://127.0.0.1:8765/` → `400`.
6. Reject an empty article: `curl -s -X POST http://127.0.0.1:8765/analyses -H "Content-Type: application/json" -d "{\"text\":\"\"}"` → `422`.
7. Config masking: `curl -s -X PUT http://127.0.0.1:8765/api/config/providers/openai -H "Content-Type: application/json" -H "Origin: http://127.0.0.1:8765" -d "{\"api_key\":\"sk-test-1234567890abcd\",\"model\":\"some-model\"}"`.
   Then `curl -s http://127.0.0.1:8765/api/config` shows `"key_masked":"sk-…abcd"` and doesn't
   contain `1234567890`. `GET /api/config` → `active.provider == "openai"`.
   Delete it again: `curl -s -X DELETE http://127.0.0.1:8765/api/config/providers/openai -H "Origin: http://127.0.0.1:8765"`
   → `active.provider == "claude-cli"`.
8. **NEEDS HUMAN**, in a browser at `http://127.0.0.1:8765`:
   - paste the sample article and analyse;
   - cards appear live; the article shows highlights; clicking a card scrolls to its highlight;
   - verdict badges have Spanish labels;
   - evidence links open in a new tab;
   - "solo fragmento" / "(recortado)" labels appear where applicable;
   - reload mid-run: the page resumes and finishes.
9. **NEEDS HUMAN, needs a real key**: on `/config`, enter a real key for one provider, then:
   - "Probar" → the model list fills; choose a model, save;
   - the badge on `/` shows that provider;
   - run the sample → completes with that provider recorded;
   - enter a wrong key → "clave inválida".
   - Repeat per provider for which a key is available.

### Level 5: Additional Validation (optional)
- T1: `docker run --rm -i --network host -e BASE_URL=http://127.0.0.1:8765 -e ANALYSIS_ID=<uuid> grafana/k6 run - < tests/load/smoke.js` (while 2 analyses are running).
- T3 is covered by `test_concurrent_saves_leave_valid_json` and `test_cap_allows_exactly_max_active`.

### Verified at planning
| Command | Exit | Result |
|---|---|---|
| Build / tests | n/a | NOT RUN — greenfield, no code yet |
| `uv pip install` of all pinned runtime SDKs into a scratch venv (Python 3.12) + API introspection | 0 | every planned API present (Q-12); `anthropic` uses `httpx2` (Q-13) |
| Firecrawl `POST /v1/search` with `scrapeOptions` | 0 | `success:true`, 3 results with markdown + statusCode in 4.8 s; publishers 403 (Q-10) |
| Firecrawl `POST /v1/scrape` on `http://127.0.0.1:3002/` | 0 | rejected `BAD_REQUEST` (Q-11) |
| `claude -p` with isolation flags + `--json-schema`, stdin prompt (66k chars) | 0 | `is_error:false`, `structured_output` present (Q-9) |
| `netstat` / `netsh excludedportrange` for 8765 | 0 | free, not excluded |

Environment gaps: no LLM API keys on this machine, so the three API adapters can't be verified
live here (fakes in unit tests; Level 4 step 9 needs the user's key).
Tracked files changed by the build and restored: none (no repo yet).

---

## ACCEPTANCE CRITERIA

| # | Criterion (Given / When / Then, or a measurable statement) | Tasks | Verified by |
|---|---|---|---|
| AC-1 | Given a pasted article, when it is analysed, then the findings are listed, each with claim, section and a verbatim quote; quotes found in the article carry character offsets used to highlight them, and quotes not found are flagged `quote_located=false` | 3, 4, 9, 13 | `test_happy_path_events_in_order`, `test_finding_quote_located_sets_span`, `test_unlocated_quote_flagged`, `test_e2e_live`; Level 4 step 8 |
| AC-2 | Given extracted findings, when each is investigated, then the app searches through Firecrawl only (no model web tools) and shows evidence items with URL, title, stance, quote, rationale and kind (page/snippet), with truncation flagged | 5, 6, 8, 9, 13 | `test_search_returns_page_sources_with_markdown`, `test_blocked_page_falls_back_to_snippet`, `test_args_include_isolation_flags_and_no_bare`, `test_live_search_returns_sources`, `test_e2e_live` |
| AC-3 | Every displayed evidence quote appears in its source's retrieved text (normalised match), and a verdict of supported/contradicted/mixed is shown only if verified evidence with the matching stance(s) exists; otherwise "insufficient" | 4, 9 | `test_evidence_with_unverifiable_quote_discarded`, `test_supported_without_verified_support_downgraded`, `test_mixed_requires_both_stances`, `test_e2e_live` (re-verifies every quote) |
| AC-4 | Progress streams live over SSE (`started → findings → per-finding steps → done/failed`), and a reconnect with `Last-Event-ID` resumes with no missing or duplicate events | 10, 12, 13 | `test_events_stream_full_run`, `test_events_resume_with_last_event_id`, `test_subscribe_replays_after_last_seq_without_gaps_or_duplicates`; Level 4 steps 3, 8 |
| AC-5 | On the config page the user can save, replace and delete an API key for Anthropic, OpenAI and Google; the full key is never returned by any endpoint or page (masked as first 3 + "…" + last 4) and is not written to logs | 7, 12, 13 | `test_public_view_masks_keys`, `test_config_put_then_get_masks_key`, `test_config_page_renders_no_full_key`; Level 4 step 7 |
| AC-6 | "Probar" validates a key against the provider by listing its models (15 s timeout); success fills the model selector and marks the key valid; failure shows an error and leaves it not valid | 6, 7, 12, 13 | `test_config_test_success_marks_valid_and_returns_models`, `test_config_test_invalid_key_returns_error_not_valid`; Level 4 step 9 (NEEDS HUMAN + key) |
| AC-7 | When an analysis starts, the first provider in the saved priority order that has a key and a model is used; if none has, headless `claude -p` is used. The provider/model is recorded on the analysis and shown in the UI | 7, 10, 12, 13 | `test_resolve_falls_back_to_cli_when_no_keys`, `test_resolve_uses_first_in_priority_with_key_and_model`, `test_key_without_model_is_skipped`, `test_start_records_provider_and_emits_started`, `test_active_choice_reflects_priority`; Level 4 steps 1, 7 |
| AC-8 | Headless calls use `--setting-sources "" --strict-mcp-config --tools "" --system-prompt … --no-session-persistence --output-format json --json-schema …`, never `--bare`, and send the prompt on stdin | 5 | `test_args_include_isolation_flags_and_no_bare`, `test_prompt_sent_via_stdin_not_argv`, `test_live_large_stdin` |
| AC-9 | A provider-level failure (bad key, CLI not logged in or not installed, refusal during extraction) fails the analysis with a Spanish message naming the fix, without switching to another provider; a per-finding failure marks only that finding | 5, 6, 9, 10 | `test_auth_error_propagates`, `test_provider_auth_error_marks_failed_with_message`, `test_search_error_marks_only_that_finding`, `test_no_credential_maps_to_auth_error` |
| AC-10 | `POST /analyses` rejects empty text and text over `MAX_ARTICLE_CHARS` (default 200,000) with 422 and a message stating the limit; a 3rd concurrent analysis gets 429 | 10, 12 | `test_empty_text_422`, `test_too_long_text_422_mentions_limit`, `test_third_analysis_429`, `test_cap_allows_exactly_max_active`; Level 4 step 6 |
| AC-11 | The server listens on 127.0.0.1 only; requests with a foreign `Host` get 400; state-changing requests with a foreign `Origin` or `Sec-Fetch-Site: cross-site` get 403 (rule confirmed by user, Q-2) | 2, 11, 12 | `test_defaults`, `test_foreign_host_rejected_400`, `test_cross_origin_post_rejected_403`, `test_cross_site_fetch_metadata_rejected_403`; Level 4 steps 4, 5 |
| AC-12 | Both pages' UI text is in Spanish, and all server/LLM-provided text is rendered as text (no HTML injection) | 13 | `test_index_renders_spanish_ui`, `test_static_js_has_no_innerhtml_with_data`; Level 4 step 8 |

---

## PLAN CHANGE LOG

| Version | Date | Change | Reason / source |
|---|---|---|---|
| 1 | 2026-12-02 | Initial plan | spec.md + chat decisions (headless CLI 2026-12-02; config page with top-3 provider keys 2026-12-02) |
| 2 | 2026-12-02 | Q-1 (providers = Anthropic, OpenAI, Google) and Q-2 (local single user, 127.0.0.1, Host/Origin guards) confirmed; Status → READY | user, 2026-12-02 |
| 3 | 2026-12-02 | Added EC-18 (`search_warning` on `analysis_done` when no finding got any source); README note on SearXNG | VD-11 from validation-report.md; fix approved by user 2026-12-02 ("fix VD-11") |

## NOTES

- Firecrawl is left running after planning. It needs two `up -d` runs on a cold start
  (RabbitMQ healthcheck); `firecrawl-foundationdb-init-1` exiting 1 is harmless (prime report).
- The headless path uses the user's Claude subscription. A full analysis is ~30–50 calls; on
  `opus` this may hit plan limits (Q-7). Switch with `INVESTIGATOR_CLAUDE_CLI_MODEL=sonnet`.
- `from google import genai` is the google-genai SDK (not the deprecated `google-generativeai`).
- Keep system prompts short: the CLI passes them in argv (~32k Windows limit). Article and
  sources always go on stdin / in the user message.
