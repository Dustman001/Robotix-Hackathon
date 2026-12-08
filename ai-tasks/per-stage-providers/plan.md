# Feature: per-stage-providers

**Plan version**: 1 — 2026-12-08
**Status**: READY
**Repository**: D:\Dev\Investigator — base feature/investigator @ 8830a84 (+ uncommitted `paper-review` feature)
**Language skills**: python

> Before implementing: re-check the PATTERN references and the plan's assumptions against the
> code. If the plan is wrong in a way that changes the outcome, stop and ask.

## Feature Description

Today one LLM provider serves every call of a review run (`factory.resolve_choice`: the first API provider with a key and a model, else headless Claude Code). This feature lets each review stage — claims, figures, data checks, code, external query planning, assessment, synthesis, collection synthesis — use its own provider and model. It also adds a `local` provider for any OpenAI-compatible server (llama.cpp, vLLM, LM Studio, Ollama, FreeToken) at a configurable base URL.

The local provider must work with servers **without constrained decoding**. The user's server (`http://127.0.0.1:1919/v1`, `gpt-oss-20b`) rejects `response_format` with 400 "no constrained decoding", and its Responses endpoint accepts `text_format` without enforcing it. That is why the earlier claims call failed with `ValidationError` after 616 s. The local client therefore falls back to prompt-mode JSON (schema in the prompt, validate, bounded repair round).

## User Story

As a researcher running the reviewer
I want to send the cheap, many-call stages to a local model and keep a strong model for assessment and synthesis
So that a review costs less subscription/API usage without losing quality where it matters

## Problem Statement

The provider choice is global, so using a local model means using it for every stage, including vision (figures) and the judgement-heavy stages where small models are weak. There is also no way to point the run at a local OpenAI-compatible server other than the undocumented `OPENAI_BASE_URL` SDK variable, and the OpenAI adapter relies on server-side structured output that local servers often lack.

## Solution Statement

- A new setting `INVESTIGATOR_STAGE_PROVIDERS` maps stages to `provider[:model]`, e.g. `claims=local,queries=local,figures=claude-cli:sonnet`. Unmapped stages use today's default choice, so the run is unchanged when the setting is empty.
- `factory.resolve_stages` turns the settings into a `StagePlan` and validates it before any paper is read.
- The CLI builds one client per distinct (provider, model), each with its own semaphore, and pre-flights local servers (`GET /models`).
- `ReviewDeps.llm_for(stage)` routes each graph call.
- A new `LocalLLM` adapter speaks Chat Completions. In `auto` mode it tries `response_format` (JSON schema) first; on a "not supported" 400 it switches to prompt-mode JSON for the rest of the run, with N repair attempts on invalid output.
- `RunInfo` and `index.html` show which provider served each stage and the calls/tokens per provider.

## Feature Metadata

**Feature Type**: Enhancement
**Estimated Complexity**: Medium
**Primary Systems Affected**: `config.py`, `domain.py`, `llm/factory.py`, new `llm/local_client.py`, `review_graph.py`, `cli.py`, `review_models.py`, `report_templates/index.html`, `.env.example`, `README.md`
**Dependencies**: openai 3.62.2 (already pinned; `AsyncOpenAI(base_url=…)`, `chat.completions.create/parse`, `models.list`), pydantic 2 / pydantic-settings (pinned). No new packages.

## Scope

### In scope
- Stage → provider[:model] mapping for the 8 LLM stages, with validation and today's behaviour as the default.
- `local` provider (OpenAI-compatible base URL, model, optional key, concurrency, image support flag, structured-output mode, max output tokens, repair attempts).
- Start-up pre-flight of local servers; clear exit-2 messages for misconfiguration.
- One client and semaphore per distinct (provider, model); all clients closed at the end.
- Run info: per-stage provider and per-provider usage in `RunInfo`, `collection.json` and `index.html`; dossier `llm_calls` counts every stage's calls.
- `.env.example` and README documentation, with a recommended split.
- Unit tests, a skip-if-absent live test for the local server, Level 4 runs on Meigs.

### Out of scope (do not implement)
- Fallback chains (try local, then cloud, when a stage fails). A failed stage degrades exactly as today.
- Prompt-mode JSON or repair rounds for the existing Anthropic/OpenAI/Gemini/Claude CLI adapters (their servers enforce schemas).
- Changing prompts or schemas to suit small models (prompt-mode adds only a JSON-format instruction).
- Per-stage timeouts or per-stage concurrency (concurrency is per client).
- Several local servers at once (one `local` endpoint per run).
- Model quality evaluation or benchmarking beyond Level 4's recorded outcome.
- The open `paper-review` deviations (VD-2, VD-17, VD-18); they go through `/execute paper-review`.

## Assumptions and Open Questions

| # | Assumption / question | Status | Source |
|---|---|---|---|
| Q-1 | Stage names are `claims, figures, data, code, queries, assess, synthesis, collection` — the 7 the user listed plus the collection synthesis call, which is also an LLM stage | CONFIRMED in code (`review_graph.py:236,322,389,418,451,509,684`; `external_evidence.py:181`) | code |
| Q-2 | Configuration is a single comma list `INVESTIGATOR_STAGE_PROVIDERS` rather than one env var per stage | UNCONFIRMED (design choice D-1) | planner |
| Q-3 | Unmapped stages use today's default choice (`resolve_choice`) | UNCONFIRMED (keeps existing runs unchanged) | planner |
| Q-4 | The user's local server has no constrained decoding; Chat Completions with `response_format` → 400 | CONFIRMED by probe 2026-12-08: `openai.BadRequestError: 400 - response_format json_object/json_schema is not supported (no constrained decoding)` | probe |
| Q-5 | `gpt-oss-20b` cannot take images, so mapping `figures` to it must be refused unless `INVESTIGATOR_LOCAL_SUPPORTS_IMAGES=true` | CONFIRMED (`/v1/models` lists no vision capability; model is text-only) | probe + model card |
| Q-6 | New `LocalLLM` user messages are English (the CLI and dossiers are English); the existing adapters keep their Spanish messages | UNCONFIRMED (paper-review plan NOTES kept adapters Spanish as existing behaviour) | planner |
| Q-7 | Whether prompt-mode + repair makes `gpt-oss-20b` succeed on the claims stage is unknown; the plan proves the mechanism with tests and records the real outcome in Level 4 (not a pass/fail criterion) | OPEN — non-blocking (design holds either way) | earlier failed run, 616 s |
| Q-8 | This feature is built on top of the uncommitted `paper-review` work; ideally `paper-review` is fixed, reviewed and committed first so the two diffs stay separable | OPEN — non-blocking (affects commit hygiene, not design) | git status |
| Q-9 | Total LLM parallelism becomes the sum over clients (e.g. 4 cloud + 1 local) instead of one global 4 | UNCONFIRMED (D-5) | planner |

---

## CONTEXT REFERENCES

### Relevant Codebase Files — READ THESE BEFORE IMPLEMENTING

- `src/investigator/llm/factory.py` (1–42) — Why: `resolve_choice`, `build_client`, `_api_client` to extend.
- `src/investigator/llm/openai_client.py` (34–97) — Why: error mapping and usage pattern to mirror in `LocalLLM`.
- `src/investigator/llm/base.py` (15–121) — Why: error hierarchy, `PROVIDER_LEVEL_ERRORS`, `Usage`, `LLMClient` protocol, `LimitedLLM`.
- `src/investigator/config.py` (20–80) — Why: settings, `NoDecode` comma-list parsing (`_parse_priority`), `api_key`/`model_for`.
- `src/investigator/domain.py` (13–51) — Why: `ProviderName`, `PROVIDERS`, `CLI_PROVIDER`, `ProviderChoice.label`.
- `src/investigator/review_graph.py` (93–135, 231–245, 315–330, 382–395, 412–425, 444–462, 503–515, 550–560, 596–602, 627, 680–690, 761–805) — Why: `ReviewDeps`, `_CountingLLM`, every `deps.llm.generate` call site, `run_review`, `RunInfo` construction.
- `src/investigator/cli.py` (71–128) — Why: `build_llm`, `_run`, client closing, exit codes.
- `src/investigator/review_models.py` (286–302) — Why: `RunInfo`.
- `src/investigator/report_templates/index.html` (40–46) — Why: run-info rows.
- `tests/unit/test_factory.py`, `tests/unit/test_config.py`, `tests/unit/test_api_adapters.py` (36–110, 255–263), `tests/unit/test_cli.py` (1–20), `tests/unit/test_review_graph.py` (38–58, 300–410), `tests/unit/test_render.py` (15–30, 87–96), `tests/review_fakes.py` (171–236) — Why: test patterns and fixtures to extend.

### New Files to Create

- `src/investigator/llm/local_client.py` — `LocalLLM`: OpenAI-compatible Chat Completions client with schema/prompt structured output, repair rounds and pre-flight.
- `tests/unit/test_local_client.py` — unit tests for `LocalLLM`.
- `tests/integration/test_local_llm_live.py` — live test against `INVESTIGATOR_LOCAL_BASE_URL`, skipped when unset or unreachable.

### Relevant Documentation — READ THESE BEFORE IMPLEMENTING

- [openai-python README — "Configuring the HTTP client", "Retries", "Timeouts"](https://github.com/openai/openai-python#retries) — for openai 3.62.2 — Why: `base_url`, `max_retries=0`, `timeout` on `AsyncOpenAI`.
- [openai-python helpers — Structured Outputs parsing (`chat.completions.parse`)](https://github.com/openai/openai-python/blob/main/helpers.md#structured-outputs-parsing-helpers) — Why: `response_format=<PydanticModel>` and `message.parsed`.
- [OpenAI API — Chat Completions `response_format`, `max_completion_tokens`, `finish_reason`](https://platform.openai.com/docs/api-reference/chat/create) — Why: request fields local servers mirror; `finish_reason == "length"` means truncated.
- [pydantic-settings — Parsing environment variable values / `NoDecode`](https://docs.pydantic.dev/latest/concepts/pydantic_settings/#parsing-environment-variable-values) — Why: the comma-list `stage_providers` field, the same mechanism as `provider_priority`.

### Patterns to Follow

**Naming**: provider adapters `<Name>LLM` with `name = PROVIDER`, `model`, `usage`, `generate`, `aclose` — `openai_client.py:34-40`. Settings keys are snake_case with `INVESTIGATOR_` prefix — `config.py:20`.

**Error handling** (map SDK errors to the `LLMError` hierarchy; provider-level ones abort the run) — `openai_client.py:60-82`:
```python
except (openai.AuthenticationError, openai.PermissionDeniedError) as err:
    raise LLMAuthError(PROVIDER, "La clave de OpenAI fue rechazada; …") from err
except openai.NotFoundError as err:
    raise LLMConfigError(PROVIDER, f"OpenAI no reconoce el modelo {self.model}") from err
...
except openai.APIConnectionError as err:
    raise LLMError(PROVIDER, "No se pudo conectar con OpenAI", retryable=True) from err
except ValueError as err:
    logger.warning("openai unparseable output model=%s error=%s", self.model, type(err).__name__)
    raise LLMResponseError(PROVIDER, "…") from err
```
CLI abort on provider-level errors — `cli.py:118-121`.

**Comma-list setting** — `config.py:59-66` (`_parse_priority`, `mode="before"`, `NoDecode`).

**Logging**: `logger = logging.getLogger(__name__)`, lazy `%s`, `key=value` pairs, no secrets — `review_graph.py:764-770`, `external_evidence.py` "external evidence paper_id=%s …".

**Data access**: none (no DB).

**Testing**: pytest + pytest-asyncio auto mode. Settings built with `Settings(_env_file=None, **kw)` and the env cleaned by an autouse fixture — `test_factory.py:12-21`. SDK clients faked by swapping `_client` with a `SimpleNamespace` of `_Recorder`s — `test_api_adapters.py:36-50,101-104`. A real SDK client over a mocked transport — `test_api_adapters.py:255-262` (`_mock_http`). The graph is faked with `ReviewFakeLLM`, which answers by schema name — `review_fakes.py:171-236`. CLI tests monkeypatch `cli.build_llm` — `test_cli.py:14-20`.

---

## APPROACH AND DESIGN DECISIONS

Flow:
1. `get_settings()` parses `stage_providers`; unknown stages or providers fail validation.
2. `cli._run` → `factory.resolve_stages(settings)` → `StagePlan(default: ProviderChoice, stages: dict[Stage, ProviderChoice])`. It raises `LLMConfigError` for a stage whose provider is not configured, and for `figures` on a non-vision local model.
3. `factory.build_clients(plan, settings)` → one client per distinct `ProviderChoice`.
4. `await client.preflight()` for `LocalLLM` instances.
5. Each client is wrapped in `LimitedLLM` with its own semaphore.
6. `ReviewDeps(llm=default, stage_llms={stage: client})`, and each graph call uses `deps.llm_for("<stage>")`.
7. `run_review(papers, deps, plan)` fills `RunInfo.stages` and `RunInfo.providers`.
8. All clients are closed in `finally`.

| Decision | Chosen | Rejected alternatives and why |
|---|---|---|
| D-1 Mapping format | One setting `INVESTIGATOR_STAGE_PROVIDERS="stage=provider[:model],…"` | One env var per stage (`INVESTIGATOR_STAGE_CLAIMS`) — the settings use `extra="ignore"`, so a typo such as `STAGE_CLAIM` would be silently ignored; one list can be validated as a whole |
| D-2 Default for unmapped stages | Today's `resolve_choice` result | Requiring every stage to be mapped — breaks existing `.env` files and the zero-config Claude Code default |
| D-3 Model override | `provider:model`, split on the first `:` only; empty model → the provider's configured model | Separate `…_MODEL` per stage — doubles the keys. Splitting on the first colon keeps Ollama-style `qwen3:30b` intact |
| D-4 Local endpoint | New provider `local` (`LOCAL_BASE_URL/MODEL/API_KEY`) with its own adapter | A base URL on the `openai` provider — can't use real OpenAI and a local server in the same run, and OpenAI's Responses API is the wrong target (local servers implement Chat Completions most widely) |
| D-5 Concurrency | One semaphore per client: `local_concurrency` (default 1) for local, `llm_concurrency` for the others | One global semaphore — a slow local stage would hold slots the cloud stages need. Per-stage semaphores — stages sharing one server would overload it |
| D-6 Structured output on local servers | `local_structured_output = auto` (default): try `response_format` once; on a 400 that mentions `response_format`, switch to prompt mode for the rest of the run. `schema` / `prompt` force a mode | Always prompt mode — wastes constrained decoding where llama.cpp/vLLM provide it. Always schema — fails on the user's server (Q-4) |
| D-7 Invalid prompt-mode JSON | Up to `local_repair_attempts` (default 1, max 3) follow-up turns with the validation error, then `LLMResponseError` | No repair — small models often miss one field; unbounded repair — cost and latency (one call took 616 s) |
| D-8 Truncated output (`finish_reason == "length"`) | `LLMResponseError` naming `INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS`, no repair | Repair — would be truncated again |
| D-9 Server reachability | Pre-flight `GET {base_url}/models` (10 s) before any paper: unreachable or model not served → `LLMConfigError` → exit 2; 404 on `/models` → warning, continue | No check — every call would wait for its own timeout (up to 900 s) before the run notices |
| D-10 SDK retries for local | `max_retries=0` | SDK default 2 — triples a 900 s timeout on a server that is just slow |
| D-11 Images on local | Refused at start-up when `figures` maps to local and `local_supports_images=false` (default); when true, images go as `image_url` data-URL parts | Sending and letting it fail — every figure page would fail after a full call |
| D-12 Routing in the graph | `ReviewDeps.stage_llms` + `llm_for(stage)`, falling back to `llm` | Passing a dict everywhere / changing `ReviewDeps.llm` to a dict — would break the 2 constructors and every fake-based test |
| D-13 `run_review` signature | Takes a `StagePlan`; `StagePlan.single(choice)` for tests | Union `ProviderChoice \| StagePlan` — two code paths for one concept |
| D-14 Index provider row | Per-stage table + per-provider usage. The existing "Provider · model" row shows `label`, which already contains the model (today renders "… · opus · opus") | Keep the row as is — it duplicates the model |
| D-15 Local user messages | English (Q-6) | Spanish like the older adapters — the CLI prints them next to English text |

**Risks**:
- A local model still fails the claims schema after repair. The paper fails as it does today and the dossier records it. The mechanism is tested; the real outcome is recorded in Level 4 (Q-7).
- Long prompts on a slow local server hit `llm_timeout_s`. That is the timeout path; README advises raising `INVESTIGATOR_LLM_TIMEOUT_S` for local models.
- The `base_url` points at a remote server, so paper text leaves the machine. This is operator config; README states it.
- `auto` mode misreads an unrelated 400 as "no constrained decoding". It switches only when the error body mentions `response_format` or `json_schema`; any other 400 maps to `LLMError` as usual.
- Two papers × several stages share one local server. `local_concurrency=1` serialises calls; a larger value is the operator's choice.

### Expected volumes

| Dimension | Expected | Peak / worst case | Source |
|---|---|---|---|
| Stages mapped | 0–8 | 8 | design |
| Distinct clients per run | 1–2 | 5 (anthropic, openai, google, claude-cli, local) | design |
| LLM calls per paper | ~13 (Meigs run 2026-12-07) | ~30 (7 claims, 12 figure pages, code) | Level 4 logs |
| Extra calls from repair | 0 | `local_repair_attempts` (≤ 3) × local calls | D-7 |
| Prompt size per call | ~20k tokens (267k input / 13 calls) | ~70k tokens (250k-char paper) | Level 4 run info |
| Concurrent LLM calls | `llm_concurrency` (4) + `local_concurrency` (1) | 16 × number of clients (setting caps) | config |

Bounds: a semaphore per client (D-5). Repair attempts are capped at 3 (setting bound). The prompt-mode schema text is the model's JSON schema (a few KB). The validation error echoed in a repair turn is cut to 2,000 characters. Pre-flight `/models` response: read once, ids only.

### Load profile

**Required**: T1 no · T2 no · T3 no · T4 no — CLI batch tool: no HTTP endpoint, handler, SQL or queue; per-client concurrency is covered by unit tests (`test_semaphore_per_client`).

### Failure and concurrency design

| Operation | Timeout | On failure | Retry (what, how many, backoff) | Idempotency / redelivery | Concurrent writers |
|---|---|---|---|---|---|
| Local pre-flight `GET {base_url}/models` | 10 s | connection error / timeout / model not listed → `LLMConfigError` → exit 2 before any paper; 404 → warning, continue | none | read-only | n/a |
| Local chat completion (`LocalLLM.generate`) | `llm_timeout_s` | 401/403 → `LLMAuthError`; 404 model → `LLMConfigError`; 429 → `LLMRateLimitError`; timeout → `LLMTimeoutError`; connection → `LLMError(retryable=True)`; 5xx → `LLMError(retryable=True)`; 400 response_format in `auto` → switch to prompt mode and redo the same call; 400 response_format in `schema` → `LLMConfigError` (abort); other 400 → `LLMError`. The stage then degrades by the existing graph rules | SDK `max_retries=0` (D-10); no extra in-process retry | read-only call; repeating it is safe | mode switch is a single attribute write under asyncio (no await between check and set); `_mode` only ever moves `auto → prompt` |
| Prompt-mode repair round | `llm_timeout_s` per call | invalid JSON after `local_repair_attempts` → `LLMResponseError` (stage degrades); `finish_reason == "length"` → `LLMResponseError` at once | ≤ `local_repair_attempts` (0–3), immediate (no backoff: not transient) | safe | n/a |
| Stage clients of other providers | unchanged | unchanged (provider-level errors abort with exit 2, `cli.py:118`) | unchanged | unchanged | per-client semaphore |
| Usage counters (`Usage.add`, `_CountingLLM.calls`) | — | — | — | — | single event loop, no await inside the increment — same as today |

### Threat considerations

No new trust boundaries. This is a local CLI. The new inputs are operator-set environment variables (`LOCAL_BASE_URL`, `STAGE_PROVIDERS`), validated by pydantic: the URL must be http(s), stage and provider names must come from fixed sets. The only new secret is `INVESTIGATOR_LOCAL_API_KEY`, stored as `SecretStr` and never logged; log lines carry `base_url` and model, never the key. Paper text goes to whichever endpoint the operator configures; README states this for `LOCAL_BASE_URL`. Model output keeps passing through the existing quote/citation verification, so a weaker model cannot add unverified citations.

---

## DATA, CONTRACT, AND DEPLOYMENT IMPACT

### Database changes
No database changes.

### Contract changes
- New config keys (all optional, defaults in parentheses): `INVESTIGATOR_STAGE_PROVIDERS` (empty), `INVESTIGATOR_LOCAL_BASE_URL` (empty = local not configured), `INVESTIGATOR_LOCAL_MODEL` (empty), `INVESTIGATOR_LOCAL_API_KEY` (none; the SDK gets the placeholder `"local"`), `INVESTIGATOR_LOCAL_CONCURRENCY` (1), `INVESTIGATOR_LOCAL_SUPPORTS_IMAGES` (false), `INVESTIGATOR_LOCAL_STRUCTURED_OUTPUT` (`auto`), `INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS` (unset), `INVESTIGATOR_LOCAL_REPAIR_ATTEMPTS` (1). Backward compatible: with none set, the behaviour is unchanged.
- `collection.json` `run` gains `stages` (list of `{stage, provider}`) and `providers` (list of `{provider, calls, input_tokens, output_tokens, tokens_reported}`); existing fields keep their meaning (`provider`/`model` = default choice, `llm_calls`/tokens = totals over all clients). Consumers: `index.html` only (Grep: `collection.json` is read by no code in the repo).
- `ProviderChoice.provider` gains `"local"`; `run_review` takes a `StagePlan` (internal; callers `cli.py:99` and 4 test calls).

### Deploy order and rollback
No ordering constraint; rollback = revert. Ideally commit `paper-review` first (Q-8).

### Operability
- **Config supplied**: `.env.example` (new "Per-stage providers" and "Local OpenAI-compatible server" blocks) and README Configuration table (Task 9). Locally: env vars or `.env`. Example for the user: `INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:1919/v1`, `INVESTIGATOR_LOCAL_MODEL=gpt-oss-20b`, `INVESTIGATOR_STAGE_PROVIDERS=claims=local,queries=local,data=local`.
- **Failure logging**:
  - Start-up config errors: `logger.error("review aborted provider=%s error=%s")` (existing, `cli.py:119`) + stderr message naming the stage and the missing key.
  - Pre-flight: `logger.error("local LLM not reachable base_url=%s error=%s")` or `"local LLM model not served model=%s available=%s"`, then exit 2.
  - Mode switch: `logger.warning("local LLM has no constrained decoding base_url=%s; using prompt-mode JSON")`, once per client.
  - Repair: `logger.warning("local LLM invalid JSON model=%s attempt=%d/%d error=%s")` (error = exception type + first error location, no model text).
  - Truncation: `logger.warning("local LLM output truncated model=%s")`.
  - None log prompt/paper text or the key.
- **Visibility**: the start log line gains `stages=` (e.g. `claims:local/gpt-oss-20b,assess:claude-cli/opus`). The end log line gains per-provider calls. `index.html` shows the stage table and per-provider usage (Tasks 6, 8).

---

## STEP-BY-STEP TASKS

### Task 1: UPDATE `src/investigator/domain.py`

- **IMPLEMENT**:
  - `Stage = Literal["claims","figures","data","code","queries","assess","synthesis","collection"]` and `STAGES: tuple[Stage, ...]` in that order.
  - `LOCAL_PROVIDER = "local"`.
  - `ProviderChoice.provider` literal gains `"local"`; `label` names it `"Local (OpenAI-compatible)"`.
  - `ProviderChoice` must stay hashable (it is used as a dict key in Task 4): add `model_config = ConfigDict(frozen=True)`.
- **PATTERN**: `domain.py:13-15`, `:39-51`.
- **IMPORTS**: `pydantic.ConfigDict`.
- **GOTCHA**: `ProviderName` (API providers with keys) must **not** gain `local`. `config.api_key`/`provider_priority` iterate it, and `local` has no place in the priority order.
- **COVERS**: enabling
- **TESTS**: none (covered by Tasks 2, 4).
- **VALIDATE**: `uv run mypy`

### Task 2: UPDATE `src/investigator/config.py`

- **IMPLEMENT**:
  - Fields:
    - `local_base_url: str = ""`
    - `local_model: str = ""`
    - `local_api_key: SecretStr | None = None`
    - `local_concurrency: int = Field(1, ge=1, le=16)`
    - `local_supports_images: bool = False`
    - `local_structured_output: Literal["auto","schema","prompt"] = "auto"`
    - `local_max_output_tokens: int | None = Field(None, ge=256, le=200_000)`
    - `local_repair_attempts: int = Field(1, ge=0, le=3)`
    - `stage_providers: Annotated[dict[Stage, StageTarget], NoDecode] = Field(default_factory=dict)`
  - `StageTarget` is a small frozen `BaseModel(provider: Literal["anthropic","openai","google","claude-cli","local"], model: str = "")`.
  - Validator `_parse_stages` (`mode="before"`) turns `"claims=local, assess=claude-cli:opus"` into the dict:
    - split on `,`, then on the first `=`, then the target on the first `:`; strip spaces;
    - an empty string gives `{}`;
    - errors: unknown stage, unknown provider, duplicate stage, missing `=`; each message names the bad item and the allowed values.
  - Validator for `local_base_url`: empty, or starts with `http://`/`https://`; strip a trailing `/`.
- **PATTERN**: `config.py:59-66` (`_parse_priority`), `:32-37` (SecretStr keys).
- **IMPORTS**: `Literal`, `Stage`, `STAGES` from `investigator.domain`.
- **GOTCHA**: `NoDecode` is required or pydantic-settings tries to JSON-decode the dict field. Settings errors surface in `get_settings()` before logging is configured; `cli.main` must catch `pydantic.ValidationError` from `get_settings()` and exit 2 with the message (today an invalid setting raises a traceback — check `cli.py:108`; add the catch in Task 7).
- **COVERS**: AC-3, AC-6, EC-1, EC-2, EC-3, EC-4, EC-18
- **TESTS**: `tests/unit/test_config.py`:
  - `test_stage_providers_default_empty` (EC-1)
  - `test_stage_providers_parsed_with_models` (`"claims=local, assess=claude-cli:opus,queries=local:qwen3:30b"` → 3 entries; queries model `qwen3:30b`) (AC-3, EC-4)
  - `test_stage_providers_unknown_stage_rejected` (EC-2)
  - `test_stage_providers_unknown_provider_rejected` (EC-3)
  - `test_stage_providers_duplicate_rejected`
  - `test_local_base_url_must_be_http` (EC-18)
  - `test_local_defaults` (concurrency 1, images false, mode auto, repair 1)
  - `test_local_api_key_is_secret`
- **VALIDATE**: `uv run pytest tests/unit/test_config.py -q`

### Task 3: CREATE `src/investigator/llm/local_client.py`

- **IMPLEMENT**: `class LocalLLM` with `name = "local"`, `model`, `usage: Usage`.
  - **Constructor**: `__init__(base_url, api_key, model, timeout_s, *, mode="auto", max_output_tokens=None, repair_attempts=1, supports_images=False)` builds `openai.AsyncOpenAI(base_url=…, api_key=api_key or "local", timeout=timeout_s, max_retries=0)`.
  - **`async generate(*, system, user, schema, images=())`**:
    - Messages: `system`, then `user`; with images the user content is `[{"type":"image_url","image_url":{"url":data_url}}…, {"type":"text","text":user}]`. Raise `LLMConfigError` if images are passed and `supports_images` is false (defensive; Task 4 prevents it).
    - **Schema mode** (`mode` in `auto`, `schema`): `await self._client.chat.completions.parse(model=…, messages=…, response_format=schema, **max_tokens)`.
      - On `openai.BadRequestError` whose `str(err)` lower-cased contains `response_format` or `json_schema`: in `auto`, log the mode-switch warning, set `self._mode = "prompt"` and fall through to prompt mode for this call; in `schema`, raise `LLMConfigError("the local server does not support structured output; set INVESTIGATOR_LOCAL_STRUCTURED_OUTPUT=prompt")`.
      - `message.refusal` → `LLMRefusalError`.
      - `message.parsed is None` or a pydantic `ValidationError`/`ValueError` from the SDK → handle like a prompt-mode invalid reply: the repair loop below, using the raw `message.content`.
    - **Prompt mode**: the system prompt is extended with `"\n\nReply with exactly one JSON object and nothing else. It must validate against this JSON Schema:\n" + json.dumps(schema.model_json_schema())`; call `chat.completions.create(...)`; take `choices[0]`.
      - If `finish_reason == "length"` → warn and raise `LLMResponseError("the local model's answer was cut off; raise INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS or use a model with a longer output")`.
      - `text = message.content or ""`; extract JSON with `_extract_json`: strip a leading/trailing ```` ```json ```` fence, then take from the first `{` to the matching last `}`.
      - `schema.model_validate_json(extracted)`.
      - On `ValidationError`/`ValueError` with attempts left: append `{"role":"assistant","content":text}` and `{"role":"user","content":"Your reply was not valid: <error, ≤2000 chars>. Reply again with only the corrected JSON object."}`, log the repair warning and call again.
      - After the last attempt → `LLMResponseError("the local model did not return valid JSON for <schema.__name__> after N attempts")`.
    - `max_tokens`: pass `max_completion_tokens=self._max_output_tokens` only when set.
    - Usage: `self.usage.add(usage.prompt_tokens, usage.completion_tokens)` for **every** HTTP call (repairs included).
    - Error mapping per the Failure design row (mirror `openai_client.py:60-82`, English messages naming `INVESTIGATOR_LOCAL_*`).
  - **`async preflight()`**: `await self._client.with_options(timeout=10).models.list()`.
    - `APIConnectionError`/`APITimeoutError` → `LLMConfigError(f"the local LLM server is not reachable at {base_url}")`.
    - `NotFoundError` → log a warning and return.
    - Model id not in the returned ids → `LLMConfigError(f"the local server does not serve model {model}; available: {ids[:10]}")`.
  - **`aclose()`** → `await self._client.close()`.
- **PATTERN**: `openai_client.py:34-97` (structure, errors, usage, `_data_url`); `base.py:15-56`.
- **IMPORTS**: `json`, `logging`, `openai`, `pydantic.ValidationError`; `investigator.llm.base` errors, `ImageInput`, `Usage`, `T`; reuse `openai_client._data_url` (import it; rename to public `data_url` only if mypy/ruff complains about private import — then update both).
- **GOTCHA**: Failure design rows "Local pre-flight", "Local chat completion", "Prompt-mode repair round".
  - `max_retries=0` (D-10).
  - The mode switch must happen only on a 400 that names `response_format`/`json_schema`; other 400s map to `LLMError`.
  - Never log message content or the key.
  - `chat.completions.parse` raises pydantic errors itself on malformed JSON (same behaviour as `responses.parse`, see the CR-17 comment `openai_client.py:76-78`), so catch `ValueError` there too.
  - `gpt-oss` returns reasoning separately from `content`; use `content` only.
- **COVERS**: AC-4, AC-5, EC-7, EC-8, EC-9, EC-10, EC-11, EC-12, EC-13, EC-15, EC-16
- **TESTS**: `tests/unit/test_local_client.py`. Fake `_client` via `SimpleNamespace` + `_Recorder` (copy the small class from `test_api_adapters.py:36-50` into the module, or import it if made shared). Use a real `AsyncOpenAI` over `httpx.MockTransport` for the 400 path and pre-flight.
  - `test_schema_mode_returns_parsed`
  - `test_auto_switches_to_prompt_mode_on_response_format_400_and_stays` (2 generate calls → the second sends no `response_format`) (EC-9)
  - `test_schema_mode_unsupported_is_config_error` (EC-9)
  - `test_other_400_is_llm_error_and_no_switch`
  - `test_prompt_mode_puts_schema_in_system_prompt`
  - `test_prompt_mode_extracts_json_from_fence_and_prose` (EC-10)
  - `test_repair_round_fixes_invalid_json` (2 calls, usage.calls == 2, the second call's messages hold the error) (EC-11)
  - `test_repair_exhausted_raises_response_error` (EC-12)
  - `test_zero_repair_attempts_fails_first_invalid`
  - `test_length_finish_reason_raises_truncated_without_repair` (EC-13)
  - `test_images_sent_as_image_url_parts`
  - `test_images_refused_when_not_supported`
  - `test_max_output_tokens_passed_only_when_set`
  - `test_connection_error_is_retryable_llm_error` (EC-15)
  - `test_auth_error_maps_to_llm_auth_error`
  - `test_preflight_unreachable_is_config_error` (EC-7)
  - `test_preflight_model_not_served_lists_available` (EC-8)
  - `test_preflight_models_404_continues` (EC-16)
  - `test_client_built_with_base_url_and_no_retries`
- **VALIDATE**: `uv run pytest tests/unit/test_local_client.py -q`

### Task 4: UPDATE `src/investigator/llm/factory.py`

- **IMPLEMENT**:
  - `@dataclass(frozen=True) class StagePlan: default: ProviderChoice; stages: Mapping[Stage, ProviderChoice]` with `choice_for(stage) -> ProviderChoice` (mapped or default), `distinct() -> list[ProviderChoice]` (default first, then mapped in `STAGES` order, deduped) and `@classmethod single(choice)`.
  - `resolve_stages(settings) -> StagePlan`: `default = resolve_choice(settings)`; for each `(stage, target)` in `settings.stage_providers`, the model is `target.model` or the provider's configured model:
    - `claude-cli` → `claude_cli_model`
    - `local` → `local_model`
    - API → `model_for`.
  - Validation, each raising `LLMConfigError(provider, message naming the stage and the missing env var)`:
    - API provider without key or model
    - `local` without `local_base_url` or model
    - `figures` → `local` while `not settings.local_supports_images`.
  - `build_client` handles `"local"` → `LocalLLM(settings.local_base_url, key, model, settings.llm_timeout_s, mode=…, max_output_tokens=…, repair_attempts=…, supports_images=…)`.
  - `api_key_for` returns the local key (or None) for `local`.
  - `build_clients(plan, settings) -> dict[ProviderChoice, LLMClient]` = `{c: build_client(c, api_key_for(settings, c.provider), settings) for c in plan.distinct()}`.
- **PATTERN**: `factory.py:22-42`.
- **IMPORTS**: `dataclasses`, `collections.abc.Mapping`, `Stage`, `STAGES`, `LocalLLM`.
- **GOTCHA**: The default choice is resolved even when every stage is mapped; it is the `ReviewDeps.llm` fallback and the `RunInfo.provider`. When every stage is mapped and no default is configured it is `claude-cli`, which is built but never called (the CLI client is lazy: no process until `generate`). Validate all stages and report the **first** error in `STAGES` order (deterministic).
- **COVERS**: AC-2, AC-3, AC-6, EC-5, EC-6, EC-14
- **TESTS**: `tests/unit/test_factory.py`:
  - `test_resolve_stages_empty_maps_nothing` (EC-1, AC-1)
  - `test_resolve_stages_model_override_and_default_model` (AC-3)
  - `test_stage_on_unconfigured_api_provider_is_config_error` (EC-5)
  - `test_stage_on_local_without_base_url_is_config_error` (EC-5)
  - `test_figures_on_local_without_images_is_config_error` (EC-6)
  - `test_distinct_dedupes_same_provider_and_model` (EC-14)
  - `test_build_client_local` (instance of `LocalLLM`, model, base URL)
  - existing tests unchanged
- **VALIDATE**: `uv run pytest tests/unit/test_factory.py -q`

### Task 5: UPDATE `src/investigator/review_models.py`

- **IMPLEMENT**:
  - `class StageProvider(BaseModel): stage: str; provider: str`
  - `class ProviderUsage(BaseModel): provider: str; calls: int; input_tokens: int; output_tokens: int; tokens_reported: bool`
  - `RunInfo` gains `stages: list[StageProvider] = Field(default_factory=list)`, `providers: list[ProviderUsage] = Field(default_factory=list)`.
- **PATTERN**: `review_models.py:286-302` (defaults keep old `collection.json` loading valid).
- **IMPORTS**: none new.
- **GOTCHA**: Defaults are required: `tests/unit/test_render.py:15` builds `RunInfo` without them.
- **COVERS**: AC-8
- **TESTS**: none (covered by Tasks 6, 8).
- **VALIDATE**: `uv run mypy`

### Task 6: UPDATE `src/investigator/review_graph.py`

- **IMPLEMENT**:
  - **Routing**: `ReviewDeps` gains `stage_llms: dict[Stage, LLMClient] = field(default_factory=dict)` and `def llm_for(self, stage: Stage) -> LLMClient: return self.stage_llms.get(stage, self.llm)`. Replace each call site:
    - `_claims` → `"claims"` (`:236`)
    - `_figures` → `"figures"` (`:322`)
    - `_data` → `"data"` (`:389`)
    - `_code` → `"code"` (`:418`)
    - `gather_external(..., llm=deps.llm_for("queries"))` (`:600`)
    - `_assess` → `"assess"` (`:451`)
    - `_synthesis` → `"synthesis"` (`:509`)
    - collection synthesis → `"collection"` (`:684`).
  - **Counting**: `_CountingLLM` takes a shared `_Tally` (`calls: int`). `review_paper` wraps `deps.llm` and every `stage_llms` value with the same tally, so `dossier.llm_calls = tally.calls` counts all stages.
  - **`run_review(papers, deps, plan: StagePlan)`**:
    - The start log adds `stages=<stage:provider/model,…>` for mapped stages (or `stages=default`).
    - Distinct clients for usage are `{id(c): c for c in [deps.llm, *deps.stage_llms.values()]}`.
    - `RunInfo.provider = plan.default.label`, `model = plan.default.model`.
    - `stages = [StageProvider(stage=s, provider=plan.choice_for(s).label) for s in STAGES]`.
    - `providers` = one `ProviderUsage` per distinct client (label from its `name`/`model` via the plan's choice with that client).
    - `llm_calls`/tokens = sums; `tokens_reported` = all clients that made calls reported.
    - The end log adds `calls_by_provider=`.
- **PATTERN**: `review_graph.py:93-135` (`ReviewDeps`, `_CountingLLM`), `:761-805` (`run_review`).
- **IMPORTS**: `Stage`, `STAGES` from `investigator.domain`; `StagePlan` from `investigator.llm.factory` (check no import cycle: `factory` imports no graph module — confirmed `factory.py:5-11`); `StageProvider`, `ProviderUsage`.
- **GOTCHA**:
  - Keep `ReviewDeps.llm` as the fallback so the existing tests' `_deps(...)` keep working.
  - Wrap each distinct client once per paper, not once per stage, so `usage` isn't double counted (usage comes from the inner client; the tally counts calls).
  - Failure design row "Stage clients of other providers": `PROVIDER_LEVEL_ERRORS` from any stage client still propagate and abort the run (`review_graph.py:11-13`) — don't catch them per stage.
  - Update the 4 `run_review(..., CHOICE)` test calls to `StagePlan.single(CHOICE)`.
- **COVERS**: AC-1, AC-2, AC-8, EC-17
- **TESTS**: `tests/unit/test_review_graph.py`:
  - `test_stage_routing_sends_each_stage_to_its_client`: 8 `ReviewFakeLLM`s, one per stage; a paper with figures, data, code and the web on; assert each fake only received its stage's schema names (`ClaimsExtraction`, `FigureReading`, `DataCheckPlan`, `CodeReview`, `ExternalQueryPlan`, `ClaimAssessment`, `DossierSynthesis`, `CollectionSynthesis`) (AC-2)
  - `test_unmapped_stages_use_default_llm` (AC-1)
  - `test_dossier_llm_calls_counts_all_stage_clients` (AC-8)
  - `test_run_info_lists_stages_and_provider_usage` (AC-8)
  - `test_provider_level_error_in_stage_client_aborts` (EC-17)
  - existing tests updated for `StagePlan.single`
- **VALIDATE**: `uv run pytest tests/unit/test_review_graph.py -q`

### Task 7: UPDATE `src/investigator/cli.py`

- **IMPLEMENT**:
  - Replace `build_llm` with `build_llms(settings) -> LLMSetup` (`@dataclass LLMSetup: plan: StagePlan; clients: dict[ProviderChoice, LLMClient]`) = `resolve_stages` + `build_clients`.
  - `_run`:
    - `setup = build_llms(settings)`;
    - in `try`: `for c in setup.clients.values(): if isinstance(c, LocalLLM): await c.preflight()`;
    - `limited = {choice: LimitedLLM(client, asyncio.Semaphore(settings.local_concurrency if choice.provider == "local" else settings.llm_concurrency)) for choice, client in setup.clients.items()}`;
    - `deps = ReviewDeps(llm=limited[setup.plan.default], stage_llms={s: limited[c] for s, c in setup.plan.stages.items()}, …)`;
    - `run_review(papers, deps, setup.plan)`;
    - `finally`: `aclose` every client (each in its own try/except-log so one failure doesn't skip the rest).
  - `main`: wrap `get_settings()` in `try/except pydantic.ValidationError as err` → print `investigator: invalid configuration: <first error msg>` → exit 2.
  - `LLMConfigError` from `build_llms` is already in `PROVIDER_LEVEL_ERRORS`. Move the `build_llms` call inside the existing `asyncio.run(_run(...))` path so the existing `except PROVIDER_LEVEL_ERRORS` handles it (it already is, via `_run`).
- **PATTERN**: `cli.py:71-128`.
- **IMPORTS**: `pydantic.ValidationError`, `LocalLLM`, `StagePlan`, `ProviderChoice`.
- **GOTCHA**:
  - Failure design row "Local pre-flight": the pre-flight runs before the graph, so a dead server exits 2 with nothing written but the output folder.
  - Close clients even when the pre-flight fails.
  - The test fixture `test_cli.py:14-20` monkeypatches `build_llm`; update it to `build_llms` returning an `LLMSetup` with `StagePlan.single(...)`.
- **COVERS**: AC-6, AC-7, EC-2, EC-5, EC-6, EC-7
- **TESTS**: `tests/unit/test_cli.py`:
  - `test_invalid_stage_config_exit_2` (env `INVESTIGATOR_STAGE_PROVIDERS=bogus=local` → exit 2, stderr names `bogus`) (EC-2)
  - `test_stage_on_unconfigured_provider_exit_2` (EC-5)
  - `test_local_server_unreachable_exit_2` (local base URL `http://127.0.0.1:9` + `claims=local`; pre-flight fails fast) (EC-7)
  - `test_semaphore_per_client` (`build_llms` with default claude-cli + local: the `LimitedLLM`s get semaphores with values `llm_concurrency` and `local_concurrency`) (AC-7)
  - `test_all_clients_closed_on_failure`
  - existing tests use the new fixture
- **VALIDATE**: `uv run pytest tests/unit/test_cli.py -q`

### Task 8: UPDATE `src/investigator/report_templates/index.html`

- **IMPLEMENT**:
  - Change the "Provider · model" row to "Default provider" showing `{{ run.provider }}` only (the label already contains the model, D-14).
  - Add a "Stages" row: a compact list `stage → provider`, shown only when any stage differs from the default (else "all stages: default").
  - Add a "Calls by provider" row: `provider: calls · tokens` per entry of `run.providers` when there is more than one.
- **PATTERN**: `index.html:40-46` (autoescaped Jinja rows).
- **IMPORTS**: none.
- **GOTCHA**: Autoescape stays on (labels come from config). Keep the existing `test_index_links_every_dossier_and_shows_run_info` assertions true (`"42"`, `"1000 input · 200 output"`).
- **COVERS**: AC-8
- **TESTS**: `tests/unit/test_render.py`:
  - `test_index_shows_stage_providers_and_usage` (AC-8)
  - `test_index_single_provider_shows_default_only` (no duplicated model text: `"opus · opus"` absent)
- **VALIDATE**: `uv run pytest tests/unit/test_render.py -q`

### Task 9: UPDATE `.env.example`, `README.md`

- **IMPLEMENT**:
  - `.env.example`: a "Per-stage providers" block with `INVESTIGATOR_STAGE_PROVIDERS=` and a comment listing the stages, the `provider[:model]` syntax and the recommended split (`claims=local,queries=local,data=local`; keep `figures` on a vision model and `assess`, `synthesis`, `collection` on a strong model). A "Local OpenAI-compatible server" block with all `INVESTIGATOR_LOCAL_*` keys and defaults.
  - README Configuration: table rows for the new keys, a short "Using a local model" subsection covering:
    - the example values for `http://127.0.0.1:1919/v1` / `gpt-oss-20b`;
    - raise `INVESTIGATOR_LLM_TIMEOUT_S`;
    - prompt-mode JSON when the server has no constrained decoding;
    - text-only models can't serve `figures`;
    - paper text is sent to `LOCAL_BASE_URL`.
  - Fix README line 21 ("all supported providers are" vision-capable): the local provider may not be.
- **PATTERN**: `.env.example` (existing blocks), README `:98-117`.
- **IMPORTS**: none.
- **GOTCHA**: `.env` itself is guard-blocked; only `.env.example`. No real keys.
- **COVERS**: AC-9
- **TESTS**: none
- **VALIDATE**: `grep -n "INVESTIGATOR_STAGE_PROVIDERS\|INVESTIGATOR_LOCAL_BASE_URL" .env.example README.md`

### Task 10: CREATE `tests/integration/test_local_llm_live.py`

- **IMPLEMENT**: `pytestmark = pytest.mark.integration`; skip unless `INVESTIGATOR_LOCAL_BASE_URL` and `INVESTIGATOR_LOCAL_MODEL` are set and `GET {base}/models` answers within 5 s.
  - `test_preflight_ok` — passes.
  - `test_small_schema_in_auto_mode` — a 2-field Pydantic model (`answer: str`, `number: int`) through `LocalLLM(mode="auto", repair_attempts=1)` returns a valid instance; record which mode was used (`llm._mode`) in the test output.
- **PATTERN**: `tests/integration/test_review_live.py:1-40` (skip conditions, `_firecrawl_up`).
- **IMPORTS**: `httpx`, `pytest`, `LocalLLM`.
- **GOTCHA**: The live call can take minutes on a local model; set `llm_timeout_s` 600 in the test.
- **COVERS**: AC-5, AC-10
- **TESTS**: the two above
- **VALIDATE**: `INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:1919/v1 INVESTIGATOR_LOCAL_MODEL=gpt-oss-20b uv run pytest -m integration tests/integration/test_local_llm_live.py -q -s`

---

## TESTING STRATEGY

### Unit Tests
pytest 9.2 + pytest-asyncio (auto) in `tests/unit/`, one file per module. Boundaries are faked:
- the OpenAI SDK through `_Recorder` namespaces or a real `AsyncOpenAI` over `httpx.MockTransport`;
- the graph through `ReviewFakeLLM` (one per stage for routing);
- settings through `Settings(_env_file=None, …)` with the env cleaned.

No test needs the local server except Task 10.

### Integration Tests
`tests/integration/test_local_llm_live.py` against the user's server (no Docker; skipped when not configured or down). The existing integration tests are unchanged and need Firecrawl + SearXNG: `docker compose -f D:\firecrawl\docker-compose.yaml -f D:\firecrawl\docker-compose.searxng.yaml up -d`.

### Edge Cases

| # | Edge case | Expected behavior | Test |
|---|---|---|---|
| EC-1 | `STAGE_PROVIDERS` unset/empty | every stage uses the default choice; run identical to today | `test_stage_providers_default_empty` (T2), `test_resolve_stages_empty_maps_nothing` (T4), `test_unmapped_stages_use_default_llm` (T6) |
| EC-2 | unknown stage name (`claim=local`) | exit 2, message names the item and lists the stages | `test_stage_providers_unknown_stage_rejected` (T2), `test_invalid_stage_config_exit_2` (T7) |
| EC-3 | unknown provider (`claims=ollama`) | exit 2, message lists the providers | `test_stage_providers_unknown_provider_rejected` (T2) |
| EC-4 | model containing colons (`local:qwen3:30b`) | provider `local`, model `qwen3:30b` | `test_stage_providers_parsed_with_models` (T2) |
| EC-5 | stage mapped to a provider without key/model or local without base URL | exit 2 before any paper; message names stage and env var | `test_stage_on_unconfigured_api_provider_is_config_error`, `test_stage_on_local_without_base_url_is_config_error` (T4), `test_stage_on_unconfigured_provider_exit_2` (T7) |
| EC-6 | `figures=local` with `LOCAL_SUPPORTS_IMAGES=false` | exit 2 | `test_figures_on_local_without_images_is_config_error` (T4) |
| EC-7 | local server down at start | exit 2 "not reachable at …" within ~10 s | `test_preflight_unreachable_is_config_error` (T3), `test_local_server_unreachable_exit_2` (T7) |
| EC-8 | model not served | exit 2 listing available models | `test_preflight_model_not_served_lists_available` (T3) |
| EC-9 | server rejects `response_format` | `auto`: prompt mode for this and later calls; `schema`: config error (abort) | `test_auto_switches_to_prompt_mode_on_response_format_400_and_stays`, `test_schema_mode_unsupported_is_config_error` (T3) |
| EC-10 | prompt-mode reply wrapped in a fence or prose | JSON extracted and validated | `test_prompt_mode_extracts_json_from_fence_and_prose` (T3) |
| EC-11 | invalid JSON, valid after one repair | success; 2 calls counted | `test_repair_round_fixes_invalid_json` (T3) |
| EC-12 | invalid after all repairs | `LLMResponseError`; the stage degrades by existing rules | `test_repair_exhausted_raises_response_error` (T3) |
| EC-13 | `finish_reason == "length"` | `LLMResponseError` naming `LOCAL_MAX_OUTPUT_TOKENS`, no repair | `test_length_finish_reason_raises_truncated_without_repair` (T3) |
| EC-14 | same provider+model on several stages | one client, one semaphore | `test_distinct_dedupes_same_provider_and_model` (T4) |
| EC-15 | local server goes down mid-run | `LLMError(retryable)` → stage degrades, run continues | `test_connection_error_is_retryable_llm_error` (T3) |
| EC-16 | server has no `/models` (404) | warning, run continues | `test_preflight_models_404_continues` (T3) |
| EC-17 | provider-level error from one stage's client (bad key) | run aborts, exit 2 (as today) | `test_provider_level_error_in_stage_client_aborts` (T6) |
| EC-18 | `LOCAL_BASE_URL` without http(s) scheme | exit 2 config error | `test_local_base_url_must_be_http` (T2) |

---

## VALIDATION COMMANDS

All commands are non-interactive.

### Level 1: Syntax & Style
`uv run ruff check . && uv run ruff format --check . && uv run mypy`

### Level 2: Unit Tests
`uv run pytest -q`

### Level 3: Integration Tests
1. `INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:1919/v1 INVESTIGATOR_LOCAL_MODEL=gpt-oss-20b uv run pytest -m integration tests/integration/test_local_llm_live.py -q -s` — requires the user's local server running (`curl -s http://127.0.0.1:1919/v1/models` lists `gpt-oss-20b`).
2. `uv run pytest -m integration tests/integration -q` — the existing live tests (Claude Code logged in; Firecrawl + SearXNG: `docker compose -f D:\firecrawl\docker-compose.yaml -f D:\firecrawl\docker-compose.searxng.yaml up -d`).

### Level 4: Manual Validation
Shell: Git Bash from the repo root; Firecrawl + SearXNG up; local server up.
1. Misconfiguration (AC-6): `INVESTIGATOR_STAGE_PROVIDERS=claim=local uv run investigator review Papers --out review-output-stages; echo $?` → `2`, stderr names `claim`. Then `INVESTIGATOR_STAGE_PROVIDERS=claims=local INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:9/v1 INVESTIGATOR_LOCAL_MODEL=x uv run investigator review Papers --out review-output-stages; echo $?` → `2`, "not reachable", within ~15 s.
2. Split run (AC-10): `INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:1919/v1 INVESTIGATOR_LOCAL_MODEL=gpt-oss-20b INVESTIGATOR_STAGE_PROVIDERS=queries=local INVESTIGATOR_LLM_TIMEOUT_S=900 uv run investigator review Papers --out review-output-stages` → exit 0. The log start line shows `stages=queries:local/gpt-oss-20b`. Then `uv run python -c "import json,pathlib; o=pathlib.Path('review-output-stages'); d=json.loads(next(o.glob('*/dossier.json')).read_text(encoding='utf-8')); r=json.loads((o/'collection.json').read_text(encoding='utf-8'))['run']; print(len(d['external_queries']), [s for s in r['stages'] if s['stage']=='queries'], r['providers'])"` → external queries > 0; queries stage provider `Local (OpenAI-compatible) · gpt-oss-20b`; two provider usage entries, the local one with calls ≥ 1.
3. Measurement (Q-7, recorded, not pass/fail): the same command with `INVESTIGATOR_STAGE_PROVIDERS=claims=local,queries=local,data=local` → record the exit code, whether claims succeeded, the repair warnings in the log, duration and calls per provider. Compare claims count/summary with the opus dossier in `review-output/`.
4. NEEDS HUMAN: open `review-output-stages/index.html`; check the "Default provider", "Stages" and "Calls by provider" rows read correctly and the model isn't printed twice.

### Level 5: Additional Validation (optional)
none.

### Verified at planning
| Command | Exit | Result |
|---|---|---|
| `uv run ruff check . ; uv run ruff format --check . ; uv run mypy` | 0 / 0 / 0 | clean; 64 files formatted; 26 source files (run 2026-12-07 23:2x, same tree) |
| `uv run pytest -q` | 0 | 278 passed / 0 failed / 5 deselected (2026-12-08) |
| `curl http://127.0.0.1:1919/v1/models` | 0 | `gpt-oss-20b`, context 131072 |
| `AsyncOpenAI(base_url=…).chat.completions.parse(response_format=…)` | 1 | `400 response_format json_object/json_schema is not supported (no constrained decoding)` — D-6 |
| `OpenAILLM` via `OPENAI_BASE_URL` (Responses API, 2-field schema) | 0 | parsed in 25.2 s; the full claims call failed with `ValidationError` after 616 s (format not enforced) |
| `inspect.signature(openai.AsyncOpenAI)` has `base_url` | 0 | True (openai 3.62.2) |

Environment gaps: none for Levels 1–2. Level 3 step 1 and Level 4 need the user's local server running.
Tracked files changed by the build and restored: none.

---

## ACCEPTANCE CRITERIA

| # | Criterion | Tasks | Verified by |
|---|---|---|---|
| AC-1 | Given no `INVESTIGATOR_STAGE_PROVIDERS`, when a review runs, then every LLM call goes to the default choice exactly as today and all existing tests pass unchanged except the `run_review`/`build_llm` signature updates | 4, 6 | `test_resolve_stages_empty_maps_nothing`, `test_unmapped_stages_use_default_llm`, Level 2 |
| AC-2 | Given stages mapped to different clients, when a paper is reviewed, then each of the 8 stages' calls goes only to its mapped client | 4, 6 | `test_stage_routing_sends_each_stage_to_its_client` |
| AC-3 | A stage value `provider[:model]` selects that provider; the model is the override when given, else the provider's configured model | 2, 4 | `test_stage_providers_parsed_with_models`, `test_resolve_stages_model_override_and_default_model` |
| AC-4 | Given `INVESTIGATOR_LOCAL_BASE_URL/MODEL`, the `local` provider sends Chat Completions to that base URL with that model, no SDK retries, optional key | 3, 4 | `test_client_built_with_base_url_and_no_retries`, `test_build_client_local` |
| AC-5 | Given a server without constrained decoding, when a local call is made in `auto` mode, then the client switches to prompt-mode JSON, validates the reply against the schema and makes at most `LOCAL_REPAIR_ATTEMPTS` repair calls before failing with `LLMResponseError` | 3, 10 | `test_auto_switches_to_prompt_mode_on_response_format_400_and_stays`, `test_repair_round_fixes_invalid_json`, `test_repair_exhausted_raises_response_error`, Level 3 step 1 |
| AC-6 | Misconfiguration (unknown stage/provider, unconfigured provider, figures on a text-only local model, bad base URL, local server unreachable or model not served) stops the run with exit 2 and a message naming the cause, before any paper is reviewed | 2, 3, 4, 7 | `test_invalid_stage_config_exit_2`, `test_stage_on_unconfigured_provider_exit_2`, `test_local_server_unreachable_exit_2`, `test_figures_on_local_without_images_is_config_error`, Level 4 step 1 |
| AC-7 | Each distinct client has its own concurrency limit: `LOCAL_CONCURRENCY` for local, `LLM_CONCURRENCY` for others | 7 | `test_semaphore_per_client` |
| AC-8 | `collection.json` and `index.html` show the provider of each stage and calls/tokens per provider; a dossier's `llm_calls` counts calls from all stage clients; the model is not printed twice | 5, 6, 8 | `test_run_info_lists_stages_and_provider_usage`, `test_dossier_llm_calls_counts_all_stage_clients`, `test_index_shows_stage_providers_and_usage`, `test_index_single_provider_shows_default_only` |
| AC-9 | `.env.example` and README document every new key, the stage names, the syntax, a recommended split and the local-model caveats | 9 | Task 9 VALIDATE grep |
| AC-10 | Given the user's server (`127.0.0.1:1919`, `gpt-oss-20b`), when `queries=local` is set, then the Meigs review exits 0, its dossier has external queries, and run info shows the local provider with ≥ 1 call | 3, 4, 6, 7, 10 | Level 4 step 2, Level 3 step 1 |

---

## PLAN CHANGE LOG

| Version | Date | Change | Reason / source |
|---|---|---|---|
| 1 | 2026-12-08 | Initial plan | User: "plan the per-stage provider feature"; local server probe (Q-4) |

## NOTES

- Built on the uncommitted `paper-review` feature (Q-8). `/execute` will baseline the current working tree; keep the two features' changes reviewable by finishing `paper-review` (VD-17, VD-18, VD-2 decision) first if possible.
- `claude-cli` as a stage target is useful too (e.g. `claims=claude-cli:sonnet`, `assess=claude-cli:opus`). The same mechanism covers it at no extra cost.
- Whether `gpt-oss-20b` succeeds on the claims stage is measured in Level 4 step 3, not promised (Q-7).
