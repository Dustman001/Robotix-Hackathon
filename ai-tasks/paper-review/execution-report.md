# Execution Report: paper-review

**Generated**: 2026-12-07
**Mode**: Full
**Branch**: feature/investigator — HEAD 8830a84 + uncommitted changes (no local `main` ref: `git merge-base HEAD main` → "Not a valid object name main"; the working tree also carries the uncommitted, APPROVED fix round 5 of the earlier `investigator` feature, recorded in `before-status.txt`)
**Status**: COMPLETE (Task 16 removal done after the user confirmed Q-6; Level 4 partly run — usage limit)

## Baseline (before changes)
- Build/lint: `uv run ruff check . && uv run ruff format --check . && uv run mypy` → exit 0 (`baseline.txt`)
- Tests: `uv run pytest -q` → 170 passed / 0 failed / 5 deselected (integration); pre-existing failures: none
- Environment gaps: Firecrawl was down at planning; started for Level 3/4 with `docker compose -f D:\firecrawl\docker-compose.yaml up -d` (Docker Desktop had to be launched first). Firecrawl's built-in search (DuckDuckGo) is blocked by anti-bot measures on this machine; SearXNG is not configured (see Level 3).
- Tracked files changed by builds and restored: `tests/unit/test_app.py`, `tests/unit/test_security.py` (line endings only, rewritten by a bulk `sed -i` that removed `# fmt: skip` markers; restored with `git checkout --`, content diff was empty).

## Tasks

| # | Task | Status | Evidence | Task VALIDATE |
|---|---|---|---|---|
| 1 | UPDATE `pyproject.toml`, `.gitignore` | PASS | deps pinned (openpyxl 3.1.5, pandas 3.1.2, pillow 13.0.0, pypdfium2 5.15.2, pyreadr 0.5.9, xlrd 2.0.2, pandas-stubs); script `investigator = "investigator.cli:entry"`; mypy overrides for pyreadr/xlrd/pypdfium2; `.gitignore` has `Papers/`, `review-output/` | `uv sync` → exit 0 |
| 2 | UPDATE `config.py`, `.env.example` | PASS | new fields + `api_key()`/`model_for()`; `provider_priority` NoDecode comma list with duplicate check; keys `SecretStr` | `uv run pytest tests/unit/test_config.py -q` → pass |
| 3 | UPDATE `domain.py`, `llm/factory.py`; REMOVE `provider_settings.py` | PASS | `factory.resolve_choice`, `factory.api_key_for`; `domain.py` reduced to `ProviderName`/`PROVIDERS`/`CLI_PROVIDER`/`LLMOutput`/`Source`/`ProviderChoice` | `uv run pytest tests/unit/test_factory.py -q` → 4 passed |
| 4 | UPDATE `llm/base.py` + 4 adapters (images, usage) | PASS | `ImageInput`, `Usage`, `LimitedLLM` forwards images (`llm/base.py:95`); CLI stream-json (`claude_cli.py` `build_args(stream=True)`) | `uv run pytest tests/unit/test_claude_cli.py tests/unit/test_api_adapters.py -q` → pass |
| 5 | CREATE `collection.py` | PASS | `discover`, `_classify`, `read_sources` | `test_collection.py` → 8 passed |
| 6 | CREATE `pdf_text.py`, `tests/pdf_builder.py` | PASS | normalisation, captions, render; GOTCHA (soft hyphen/CRLF) at `normalise_page_text`; PDFium lock `pdf_text.py:26` (added after Level 3, see Deviations) | `test_pdf_text.py` → 9 passed |
| 7 | CREATE `datafiles.py` | PASS | A1 helpers, `load_tables` size cap, `PaperData` cache | `test_datafiles.py` → 9 passed |
| 8 | CREATE `checks.py` | PASS | DSL; `safe_eval` (`checks.py:89`, `ast` whitelist); path confinement `checks.py:133` | `test_checks.py` → 22 passed |
| 9 | CREATE `review_models.py` | PASS | LLM schemas strict (no anyOf, all required); app models | `test_review_models.py` → 8 passed |
| 10 | CREATE `citations.py` | PASS | `verify_all` `citations.py:166`, `enforce_verdict` `:182`, `href_for_url` `:48` (http/https only) | `test_citations.py` → 12 passed |
| 11 | UPDATE `firecrawl.py`; CREATE `web_context.py` | PASS | `FirecrawlClient.scrape` checks `url_allowed` (`firecrawl.py:180`) | `test_firecrawl.py`, `test_web_context.py` → pass |
| 12 | CREATE `review_prompts.py` | PASS | system/user prompts, `<paper>`/`<data>`/`<code>` tags + DATA_RULE | `test_review_prompts.py` → 3 passed |
| 13 | CREATE `review_graph.py` | PASS | stages + LangGraph `Send` fan-out (`review_graph.py:696`); paper boundary `:591`; provider errors propagate `:589` | `test_review_graph.py` → 20 passed |
| 14 | CREATE `render.py`, `report_templates/` | PASS | Jinja2 autoescape `render.py:39`; atomic writes `render.py:47-51` | `test_render.py` → 7 passed |
| 15 | CREATE `cli.py` | PASS | exit codes `cli.py:29-31`; out-inside-papers `cli.py:60`; index write failure `cli.py:122` | `test_cli.py` → 9 passed |
| 16 | REMOVE web app + old pipeline; UPDATE `README.md` | PASS | see "Task 16 completion" below | `uv run ruff check . && uv run mypy && uv run pytest -q` → exit 0, 226 passed |
| 17 | CREATE `tests/integration/test_review_live.py` | PASS | real CLI on paper 03; independent quote re-check | Level 3 → passed |

## Files
- Created: `src/investigator/{checks,citations,cli,collection,datafiles,pdf_text,render,review_graph,review_models,review_prompts,web_context}.py`, `src/investigator/report_templates/{_base,dossier,index}.html`, `tests/{pdf_builder,review_fakes,review_fixtures}.py`, `tests/unit/test_{checks,citations,cli,collection,datafiles,factory,pdf_text,render,review_graph,review_models,review_prompts,web_context}.py`, `tests/integration/test_review_live.py`, `ai-tasks/paper-review/*`
- Modified: `.env.example`, `.gitignore`, `README.md`, `pyproject.toml`, `uv.lock`, `spec.md`, `src/investigator/{config,domain,firecrawl}.py`, `src/investigator/llm/{base,factory,claude_cli,anthropic_client,openai_client,gemini_client}.py`, `tests/{fake_claude,fakes}.py`, `tests/unit/test_{api_adapters,claude_cli,config,firecrawl}.py`
- Already modified before this feature (fix round 5 of `investigator`, untouched here except by `ruff format`): `src/investigator/{graph,quotes}.py`, `tests/integration/test_e2e_live.py`, `tests/unit/test_quotes.py`, `ai-tasks/investigator/*`
- Unplanned but necessary (JUSTIFIED): `tests/review_fakes.py` (new fakes; legacy tests still use `tests/fakes.py`), `tests/review_fixtures.py` (shared fixtures/`spec` helper), `tests/fakes.py` (`images` kwarg added so legacy tests satisfy the new protocol), `domain.py` `LLMOutput` alias.

## Design rows implemented
| Plan row | Implemented at | Note |
|---|---|---|
| LLM text call: provider errors abort, others fail paper / degrade item | `review_graph.py:261,325,389,418,458,589,591`; `cli.py:118` | per-claim assess failure → "Cannot be assessed" with error (deviation 4) |
| LLM vision call (CLI stream-json) | `review_graph.py:323`; `claude_cli.py` stream mode | |
| Firecrawl search/scrape → "unavailable", run continues; web warning in index | `web_context.py`; `review_graph.py:755` (`web_all_failed`) | |
| PDF parse: paper.pdf → paper fails; supplement → "could not be read" | `review_graph.py` `_ingest` | |
| Data file load in thread, size cap, "could not be read: <reason>" | `review_graph.py` `_data`; `datafiles.py` `load_tables` | |
| Write `out/<paper_id>/*` atomic; OSError → paper failure | `render.py:47-51`; `review_graph.py` `review_paper` write block | |
| Write index/collection atomic; OSError → exit 1 + message | `render.py:47-51`; `cli.py:122` | test `test_index_write_failure_exit_1` |
| Bound: `paper_concurrency` semaphore | `review_graph.py:698` | `test_paper_concurrency_bounded` |
| Bound: `llm_concurrency` via `LimitedLLM` | `llm/base.py:95`; `cli.py` `_run` | |
| Bound: figure pages, data checks, code chars, paper chars, data MB, web scrapes | `review_graph.py:300,199-215`; `checks.py:309`; `pdf_text.paper_text_for_prompt`; `datafiles.load_tables`; `web_context.gather_paper` | |
| Threat: `--out` not inside papers | `cli.py:60` | `test_out_inside_papers_exit_2` |
| Threat: CheckSpec path confinement, `ast` whitelist | `checks.py:133`, `checks.py:89` | EC-6, EC-7 tests |
| Threat: SSRF via README links | `firecrawl.py:180` (`url_allowed`) | `test_localhost_link_skipped` |
| Threat: XSS / `javascript:` | `render.py:39`; `citations.py:48` | `test_script_in_text_is_escaped` |
| Threat: keys never logged/rendered | `config.py` SecretStr; `RunInfo` has provider + model only | `test_api_key_is_secret` |
| Operability: start/per-paper/end log lines | `review_graph.py:731,611,760` | |
| Operability: failure logging | `review_graph.py` `logger.warning("paper failed …")`; `cli.py` `logger.error` | |

## Tests added
303 unit tests pass in total (baseline 170). New files: `test_checks` (22), `test_citations` (12), `test_cli` (9), `test_collection` (8), `test_datafiles` (9), `test_factory` (5), `test_pdf_text` (9), `test_render` (7), `test_review_graph` (20), `test_review_models` (8), `test_review_prompts` (3), `test_web_context` (7); plus image/usage tests in `test_claude_cli`/`test_api_adapters` and scrape tests in `test_firecrawl`. Every test the plan names exists (checked by grep; `test_only_filter_unknown_id_raises` is named `test_only_filter_and_unknown_id_raises`). Every EC-1..EC-20 test named in the plan exists; EC-18 is a Level 4 item.

Existing tests changed:
- `tests/unit/test_config.py` rewritten — plan Task 2 (settings change).
- `test_factory_builds_api_client_with_key`, `test_factory_builds_cli_when_choice_is_cli` → merged into `test_factory.py::test_build_client_cli_and_api` with the same assertions — plan Task 3 ("move the two factory tests").
- `test_list_models_maps_auth_failure` → moved unchanged to `test_factory.py` (the plan said delete it; kept because `list_models` is still used by the retained legacy app — deviation 2).
- No test weakened, skipped or deleted (checked: every `test_*` defined at HEAD still exists or was merged as above).

## Validation commands
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ruff check . && uv run ruff format --check . && uv run mypy` | 0 | PASS | 33 source files, no issues |
| 2 | `uv run pytest -q` | 0 | 303 / 0 / 6 deselected | ~41 s |
| 3 | `uv run pytest -m integration tests/integration -q` | 1 | 5 passed / 1 failed | `test_review_live.py::test_review_one_real_paper` PASS (real Claude Code, Firecrawl up). FAIL: pre-existing `test_firecrawl_live.py::test_live_search_returns_sources` — environment: Firecrawl's DuckDuckGo backend "Blocked by anti-bot measures" (container log), `POST /v1/search` returns `data: []`. Needs SearXNG (`SEARXNG_ENDPOINT`) in Firecrawl's `.env`. |
| 4 | `uv run investigator review Papers --out review-output` | 1 | PARTIAL | 3 ok / 2 failed — Claude subscription usage limit hit mid-run (see below) |
| 5 | none | — | — | plan: none |

### Level 4
Step 1 PASS: Firecrawl `GET /` → 200. Step 2: exit 1 after 397 s, 89 LLM calls; output in `review-output/`.
- 01_Meigs ok (7 claims, 15 checks, 1 figure page, 7 Supported, 119 s); 02_Cohen ok (7, 14, 5, 7 Supported, 151 s); 03_Strittmatter ok (7, 15, 4, 5 Supported + 2 Partially, 114 s).
- 04_Parsons and 05_Mathys FAILED at stage "synthesis": `claude-cli api_error=usage_limit_reached status=429` from 01:37:50 on (the account's usage limit, not a code fault). Failure dossiers were written and the run continued, as AC-7 requires.
- **Finding for /validate**: `usage_limit_reached` is mapped to `LLMRateLimitError` (retryable, per item), so every remaining call was tried and degraded claim by claim. A usage limit should probably be provider-level (abort the run, exit 2) — PLAN UPDATE NEEDED.
- Steps 3–4 (structure check, independent citation re-check), 6 (corrections in 01/05): NOT RUN — usage limit reached; rerun after the limit resets with `uv run investigator review Papers --out review-output`.
- Step 5: NEEDS HUMAN (browser check of `review-output/index.html`).

## Deviations from the plan
| # | Planned | Actual | Reason | Recommendation |
|---|---|---|---|---|
| 1 | ~~Task 16: remove the web app, old pipeline, `provider_settings.py`, their tests and deps (Q-6 UNCONFIRMED) | Kept; `investigator-web` script + FastAPI deps + legacy Settings fields restored; README documents it as legacy | The auto-mode safety classifier denied deleting the tracked files while the user was away; Q-6 was never confirmed | RESOLVED — removed after the user confirmed Q-6 (see Task 16 completion) |
| 2 | Delete `test_list_models_maps_auth_failure` | Deleted together with `factory.list_models` and the adapters' `list_models` (only the web app's config page used them) | — | RESOLVED — as planned |
| 3 | Rewrite `tests/fakes.py` | New `tests/review_fakes.py`; `tests/fakes.py` only gains `images` kwarg | Legacy tests still use `tests/fakes.py` | ACCEPTABLE |
| 4 | LLM error in assessment → paper fails | A failed per-claim assessment → that claim "Cannot be assessed" with the error; paper stays ok | One bad claim response should not discard the other claims' verdicts | PLAN UPDATE NEEDED (record in Failure design) |
| 5 | Collection index written by a graph node | Written by `run_review` after the graph (`review_graph.py:728`) | Needs `RunInfo` (duration, usage) known only after the graph finishes | ACCEPTABLE |
| 6 | Documentation files status "not run" | status "read", note "documentation; not checked" | They are read, not code | ACCEPTABLE |
| 7 | Code review after figures/data | Code review runs in parallel with figures/data/web | Independent of them; shorter wall time | ACCEPTABLE |
| 8 | `pdf_text`: one document per call is thread-safe | Process-wide `_PDFIUM_LOCK` around all PDFium calls (`pdf_text.py:26`) + regression test `test_concurrent_renders_and_extracts_are_safe` | Level 3 run crashed natively (`OSError: Windows Error 0xc000001d` in `FPDF_ClosePage`) when figure pages rendered in parallel threads; pypdfium2 documents PDFium as not thread-safe | PLAN UPDATE NEEDED (record in Failure design / D-row) |
| 9 | Per-paper `llm_calls` | Counted by a per-paper wrapper `_CountingLLM` (`review_graph.py:111`) | A global before/after delta mixes papers running concurrently | ACCEPTABLE |
| 10 | — | `ruff format` reformatted files of the prior uncommitted `investigator` fix round (e.g. `graph.py`, `quotes.py`) | repo-wide format check is Level 1 | ACCEPTABLE — formatting only |

## Blocked
| Task / command | Error | Tried | Needed to unblock |
|---|---|---|---|
| — | none (Task 16 unblocked when the user confirmed Q-6) | | |

## Task 16 completion (after the user confirmed Q-6, 2026-12-07)
- Deleted (`git rm`): `src/investigator/{app,analyses,security,graph,prompts,provider_settings}.py`, `src/investigator/static/*`, `src/investigator/templates/*`, `tests/unit/test_{app,analyses,security,graph,provider_settings,domain}.py`, `tests/integration/test_e2e_live.py`, `tests/load/smoke.js`, `tests/fixtures/sample_article.md`, `tests/fakes.py`. `graph.py` and `test_e2e_live.py` carried uncommitted edits from the earlier `investigator` fix round 5; they were removed with `-f` since the files themselves are deleted.
- `domain.py` reduced to the types the pipeline uses; legacy schemas (`Finding`, `Assessment`, …) removed.
- `factory.list_models`, `_Lister`, `LIST_MODELS_TIMEOUT_S` and the adapters' `list_models` removed (no caller left); `test_list_models_maps_auth_failure` deleted as the plan's Task 3 specifies.
- `config.py`: legacy fields `host`, `port`, `max_article_chars`, `max_findings`, `queries_per_finding`, `results_per_query`, `max_active_analyses`, `max_stored_analyses`, `data_dir` and properties `app_origin`, `allowed_origins`, `allowed_hosts`, `settings_file` removed; `test_legacy_web_defaults_kept` deleted (it tested the removed keys — plan "Contract changes: Config keys removed"); legacy section removed from `.env.example`.
- `pyproject.toml`: `fastapi`, `uvicorn`, `sse-starlette`, `python-multipart` removed (`uv remove`, `uv.lock` updated); `investigator-web` script removed; description in English. README "Legacy web app" section removed.
- Error messages in the four LLM adapters pointed to the deleted "Configuración" page; they now name the env vars (`INVESTIGATOR_<PROVIDER>_API_KEY`). Messages are still in Spanish (pre-existing; not in this plan's scope).
- GOTCHA check: `grep -rnE "investigator\.app|analyses|provider_settings|investigator\.graph|investigator\.prompts" src tests pyproject.toml` → no hits. `uv run investigator --help` works; `investigator-web` no longer exists.
- Level 1 → exit 0 (25 source files); Level 2 → 226 passed, 5 deselected (the drop from 303 is the deleted legacy suites).
- Level 3 not re-run after the removal: the remaining integration tests (`test_review_live`, `test_claude_cli_live`, `test_firecrawl_live`) don't touch the removed modules, and the earlier run hit the Claude usage limit.

## Firecrawl search backend (2026-12-07, user request)
- Cause of the Level 3 failure in `test_firecrawl_live.py::test_live_search_returns_sources`: no search backend configured in self-hosted Firecrawl (`SEARXNG_ENDPOINT` unset), so it fell back to scraping DuckDuckGo, which answered with an anti-bot challenge (`DuckDuckGo: Blocked by anti-bot measures` in the `firecrawl-api-1` log).
- Fix, outside this repo (`D:\firecrawl`, upstream files untouched, `.env` untouched): `docker-compose.searxng.yaml` (SearXNG `2026.12.6-410179429` on the `backend` network, host port `127.0.0.1:8899` for checks; sets `SEARXNG_ENDPOINT=http://searxng:8080` on `api`) and `searxng/settings.yml` (JSON format on, limiter off, local secret key).
- Evidence: SearXNG `/healthz` → 200; direct SearXNG query → 10 results (PubMed, PNAS); Firecrawl `POST /v1/search` → 5 results, API log `Using searxng search`; `uv run pytest -m integration tests/integration/test_firecrawl_live.py -q` → 1 passed.
- Start command updated in `README.md` and the plan's Level 3/4 steps.

## Skills applied
- python: type hints/mypy strict; `pathlib`; specific exceptions with `from err`; `logging.getLogger(__name__)` lazy args; no `print` in library code (only `cli.py`); blocking work via `asyncio.to_thread`; bounded fan-out (semaphores, caps before `gather`); every network call has a timeout (Firecrawl httpx client, LLM timeouts); pytest fixtures, `tmp_path`, `monkeypatch`; deps pinned in `pyproject.toml` + `uv.lock`.

## Next step
Run `/validate paper-review`. (Do not commit before `/validate` and `/review-code` pass.)


## Plan v2 execution (Tasks 18–28, 2026-12-07)

**Mode**: Full for the v2 tasks (plan version 2, user request: "the paper data alone is not enough to say that a claim is valid").
**Branch**: feature/investigator — HEAD 8830a84 + uncommitted changes (same base as above).
**Status**: COMPLETE WITH BLOCKERS — every task PASS; Level 4 stopped after 2 of 5 papers on the Claude Code usage limit (environment, not code).

### Tasks

| # | Task | Status | Evidence | Task VALIDATE |
|---|---|---|---|---|
| 18 | UPDATE `config.py`, `.env.example` | PASS | five settings with bounds; `.env.example` entries | `uv run pytest tests/unit/test_config.py -q` → 13 passed |
| 19 | UPDATE `collection.py` | PASS | `external` role, `find_dois`, `_self_refs`, `PaperInput.doi/self_refs` | `test_collection.py` → 10 passed |
| 20 | UPDATE `review_models.py` | PASS | verdict "Not independently verified", kind `external`, `Stance`, `ExternalQueryPlan`, `ExternalSource`, `SuggestedCorrection`, dossier/run fields | `test_review_models.py` → 11 passed |
| 21 | CREATE `external_evidence.py` | PASS | `same_publication_reason` `external_evidence.py:66`; `load_local` `:92`; `cap_queries` `:114`; `search_all` `:165`; `gather_external` `:233`; GOTCHA (failures never fail the paper) `:173`, `:255-262`, `:104` | `test_external_evidence.py` → 15 passed |
| 22 | UPDATE `citations.py` | PASS | `_external` `citations.py:172`; stance rules in `verify` (web → neutral `:230`, data check contradicts only on mismatch); `enforce_verdict` `:250`; `verify_suggestion` `:280` | `test_citations.py` → 21 passed |
| 23 | UPDATE `review_prompts.py` | PASS | `EXTERNAL_QUERY_SYSTEM`, `external_query_user`, `ASSESS_SYSTEM` rewritten, `_external_block` `review_prompts.py:256`, `DATA_RULE` includes `<external>` | `test_review_prompts.py` → 5 passed |
| 24 | UPDATE `review_graph.py` | PASS | stage "external evidence" `review_graph.py:598`; linked sources per claim `:461`; enforcement note `:494`; suggestions `:536`; `_external_all_failed` `:747`; log `external=%d enforced=%d` `:636` | `test_review_graph.py` → 28 passed |
| 25 | UPDATE `render.py`, templates | PASS | NIV badge (`_base.html`), "External evidence" / "Paper and data" groups, External sources table, "Suggested corrections" in section 6, index warnings | `test_render.py` → 10 passed |
| 26 | UPDATE `spec.md`, `README.md` | PASS | spec layout + section 3 + Technology bullet; README verification rule, `external/`, settings | `grep -n "Not independently verified" spec.md README.md` → spec.md:40, README.md:87, :90 |
| 27 | UPDATE `test_review_live.py` | PASS | external assertions (supports-stance citation, source ok, not the paper's DOI; none Supported without web) | `uv run pytest -m integration -q` → 5 passed (186 s, Firecrawl + SearXNG up) |
| 28 | UPDATE `claude_cli.py` | PASS | `usage_limit_reached` → `LLMUsageLimitError` `claude_cli.py:175`, in `PROVIDER_LEVEL_ERRORS` `llm/base.py:56` | `test_claude_cli.py` → 16 passed (incl. `test_usage_limit_is_provider_level_and_not_retried`) |

### Files (v2)
- Created: `src/investigator/external_evidence.py`, `tests/unit/test_external_evidence.py`.
- Modified: `src/investigator/{config,collection,review_models,citations,review_prompts,review_graph,render}.py`, `src/investigator/llm/{base,claude_cli}.py`, `src/investigator/report_templates/{_base,dossier,index}.html`, `.env.example`, `spec.md`, `README.md`, `tests/review_fakes.py`, `tests/fake_claude.py`, `tests/unit/test_{config,collection,review_models,citations,review_prompts,review_graph,render,claude_cli}.py`, `tests/integration/test_review_live.py`.

### Design rows implemented (v2)
| Plan row | Implemented at | Note |
|---|---|---|
| External query plan (LLM) — provider errors abort, others degrade | `external_evidence.py:255-262` | `test_plan_llm_error_degrades`, `test_external_query_plan_failure_degrades` |
| External search — `SearchError` per query → "unavailable", others continue | `external_evidence.py:173` | timeout is the existing `firecrawl_timeout_s`; `test_search_failure_marks_query_unavailable` |
| Local `external/` read — `PdfError`/`OSError` → "not_read" | `external_evidence.py:104` | text read with `errors="replace"`, so `UnicodeDecodeError` cannot occur |
| Queries ≤ 2/claim, ≤ 3 mismatch, ≤ 200 chars | `external_evidence.py:114`, `:245` | `test_query_caps_and_unknown_ids_dropped` |
| Results per query 3; sources per paper 30 | `external_evidence.py:172`, `:223` | `test_source_limit` |
| External text per prompt 6,000 chars | `review_prompts.py:256` | per source |
| Local `external/` ≤ 20 files, each ≤ `max_paper_chars` | `external_evidence.py:103` (TXT/MD capped) | **NOT IMPLEMENTED**: no file-count cap, PDF text not capped (see deviation 6) |
| Threat: external text is data | `review_prompts.py` (`<external>` tags + `DATA_RULE`); links only via `href_for_url`/`href_for_file` | |
| Operability: settings in `.env.example`; log lines | `.env.example:34-38`; `external_evidence.py:273`, `review_graph.py:636` | |

### Validation commands (v2)
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ruff check src tests && uv run ruff format --check src tests && uv run mypy` | 0 | PASS | 51 files formatted; mypy 26 files, no issues |
| 2 | `uv run pytest -q` | 0 | 274 passed / 0 failed / 5 deselected | baseline was 170 (v1 start) / 226 (v2 planning) |
| 3 | `uv run pytest -m integration -q` | 0 | 5 passed | Firecrawl + SearXNG containers up; real Claude Code |
| 4 step 1 | `curl localhost:3002/` | — | PASS | 200; SearXNG `:8899` 200 |
| 4 step 2 | `uv run investigator review Papers --out review-output` | 2 | PARTIAL | 01 and 02 ok (10:36); at 10:37:57 `usage_limit_reached` → `LLMUsageLimitError` → clean abort, exit 2, no retry (Task 28 verified live). 03–05 not reviewed; no `index.html` |
| 4 step 3 | structure check | — | NOT RUN | needs 5 dossiers (usage limit) |
| 4 step 4 | citation re-check (scratchpad `level4_checks.py`) | 0 | PASS (2 of 5 papers) | 44 paper citations re-verified on their pages |
| 4 step 6 | corrections | — | PARTIAL | Meigs lists 1 correction; Mathys not reviewed |
| 4 step 8 | external verification check | 0 | PASS (2 of 5 papers) | no Supported/Partially supported without a verified `supports` external citation; Meigs 14 queries / 28 ok / 3 excluded (NEJM DOI ×2, README PMC link); Cohen 14 / 30 / 7 (DOI page, README PMC link, 5 over the source limit) |
| 4 steps 5, 9 | browser checks | — | NEEDS HUMAN | open `review-output/<paper>/dossier.html`; click a PDF citation and two external citations |

### Deviations (v2)
| # | Planned | Actual | Reason | Recommendation |
|---|---|---|---|---|
| 1 | `gather_external(paper, claims, checks, deps)` | keyword args `llm`, `web`, `settings` (`external_evidence.py:233`) | `ReviewDeps` lives in `review_graph`, which imports `external_evidence`: passing deps would be a circular import | ACCEPTABLE |
| 2 | `enforce_verdict(verdict, kept, ctx.checks)` | `enforce_verdict(verdict, kept)`; the mismatch rule is applied in `verify` (a data-check citation keeps stance `contradicts` only when the check mismatched) | the check status is known when the citation is verified; one place for the rule | ACCEPTABLE |
| 3 | not planned | `Dossier.external_searches` (`review_models.py:272`) | `RunInfo.external_searches` must be summed over dossiers | ACCEPTABLE |
| 4 | "section 6 Suggested corrections" | a "Suggested corrections" subsection inside section 6 "Questions for the authors" | the dossier must keep exactly the 7 spec sections (AC-2) | ACCEPTABLE |
| 5 | Task 10 test `test_supported_with_paper_citation_kept` | replaced by `test_supported_without_external_becomes_niv` (`test_citations.py:150`) | its assertion (paper citation → Supported) is the behaviour Q-13/Q-14 removed; Task 22 lists the replacement but not the removal | PLAN UPDATE NEEDED (record the replacement) |
| 6 | local `external/` ≤ 20 files, each ≤ `max_paper_chars` | no file cap; PDF pages not capped | missed | FIX — add the caps |
| 7 | — (observed in Level 4) | the per-paper source limit (30) is filled in query order, so the last claim can get none (Cohen C7: 0 sources of 42 results) | design gap: the limit is per paper, not shared fairly across claims | PLAN UPDATE NEEDED |

### Observations from the real run
- The model applies the independence rule itself: Meigs C1 rationale: "X1 is a follow-up from the same cohort, so it is not independent". Result: Meigs 7/7 and Cohen 6/7 "Not independently verified", Cohen C6 "Partially supported" with a verified `supports` citation.
- 48 of 58 usable sources were search snippets (Firecrawl could not read the page); quotes then come from the snippet only.

### Next step
`/validate paper-review`.

## Fix round 1 (2026-12-07 14:49, recorded 2026-12-08 — VD-18)

Source: `validation-report.md` of 2026-12-07 14:43 (VD-1, VD-3, VD-8). This round was implemented at 14:49–14:50 but not written up at the time; the facts below come from the files and from the 23:30 re-validation, which re-ran every command.

| Item | Change | Evidence it's fixed |
|---|---|---|
| VD-1 local `external/` not bounded | `MAX_LOCAL_FILES = 20` (`external_evidence.py:37`); files beyond it are listed `not_read` "limit of 20 external/ files reached"; PDF text capped by `_cap_pages` (`:127`), keeping page boundaries; TXT/MD capped at `max_paper_chars` | `test_local_files_and_pdf_text_capped` (`test_external_evidence.py:338`), `test_pdf_pages_capped_keep_boundaries` (`:352`) |
| VD-3 source limit starved later claims | plan v3 (user: "Fair share across claims"); `_fair_share` (`external_evidence.py:295`) fills the per-paper limit round-robin across claim and mismatch-check queues; used at `:284` | `test_source_limit_shared_fairly_across_claims` (`:303`), `test_shared_source_counts_once_in_fair_share` (`:325`); live 2026-12-07 23:12: every Meigs claim got 3–5 sources |
| VD-8 replaced v1 test not in the plan | plan v3, Task 22 TESTS (`plan.md:577`) | plan text |

Validation then: Level 1 exit 0; Level 2 278 passed; see `validation-report.md` (2026-12-07 23:30).

## Fix round 2 (2026-12-08)

**Mode**: Fix (round 2) · **Branch**: feature/investigator — HEAD 8830a84 + uncommitted changes (no `main` ref) · **Status**: COMPLETE
Source: `validation-report.md` 2026-12-07 23:30 — open: VD-17 (FIX REQUIRED), VD-18 (FIX REQUIRED), VD-2 (user decision), VD-19 (PLAN UPDATE NEEDED).
User decisions (AskUserQuestion, 2026-12-08): VD-2 → "1-paper corpus" (plan update: Level 4 = every paper in `Papers/`, live test on the first paper); VD-19 → "Yes, update it".

| Item | Change | Evidence |
|---|---|---|
| VD-17 paper copies with engine-altered titles / sibling hosts kept as independent | `same_publication_reason` compares several forms of the result title (`_result_titles`, `external_evidence.py:63`): as given; without a leading `PDF`/`[PDF]` tag (`_PDF_TAG`, `:43`) and a short ` - Site`/` \| Site` suffix (`_SITE_SUFFIX`, `:42`); and also without a short `Site: ` prefix (`_SITE_PREFIX`, `:45`). Containment now requires the **shorter** title to be ≥ 30 chars (`:114`). Previously `theirs in mine` matched however short `theirs` was. A README/sources.csv URL also matches the same path on a host of the same site (`_same_site_and_path`, `:81`, used at `:107`) | `test_truncated_and_decorated_titles_excluded` (5 live titles, `test_external_evidence.py:139`), `test_independent_titles_not_excluded` (`:153`), `test_self_ref_on_sibling_host_excluded` (`:157`). Live (Level 4 below): PubMed 19020323, `www.stanford.edu` and `web.stanford.edu` copies are now `excluded`. The Scholars@Duke copy (`Site: ` prefix) appeared in this run and was fixed after it; it is verified by unit test only |
| VD-18 execution report missed fix round 1 | "Fix round 1" section above | this file |
| VD-2 corpus is 1 paper | plan v4: AC-1, Task 17, Level 4 steps 3, 6, 7 count the papers present (`plan.md` change log row 4); `tests/integration/test_review_live.py` reviews the first paper with a `paper.pdf` (`_first_paper`, `:28`), uses its README DOI (`:73`) and asserts data/extract checks when the paper supplies them (`:99`) | Level 3: 5 passed, 0 skipped (the live test ran on Meigs); Level 4 below |
| VD-19 Task 21 text said "first come" | plan v4 Task 21 IMPLEMENT now says round-robin | plan text |

Existing tests changed: `tests/integration/test_review_live.py` was re-targeted from paper 03 (removed from `Papers/`) to the first paper present. This is justified by plan v4 Task 17 (user decision on VD-2). The paper-03-specific assertions were generalised and none dropped: the DOI comes from the README, the data-check assertion holds when data files exist, and the extract assertion holds when extract files exist.

### Validation commands (round 2)
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ruff check . && uv run ruff format --check . && uv run mypy` | 0 | PASS | 66 files formatted; mypy 26 files, no issues; no new warnings vs `baseline.txt` |
| 2 | `uv run pytest -q` | 0 | 288 passed / 0 failed / 5 deselected | +10 vs the 278 of round 1 (parametrised VD-17 cases) |
| 3 | `uv run pytest -m integration -q -rs` | 0 | 5 passed, 0 skipped (206 s) | Firecrawl + SearXNG up; real Claude Code (opus); live test on `01_Meigs…`. Ran before the `Site: ` prefix change (unit-covered) |
| 4 step 2 | `uv run investigator review Papers --out review-output` | 0 | PASS | 1 paper, 179 s, 13 LLM calls, `index.html` written |
| 4 step 3 | structure check (paper count from `Papers/`) | 0 | PASS | Meigs ok, 7 claims, 144 words, Minor revision, Medium |
| 4 step 4 | citation re-check (scratchpad `l4check.py`) | 0 | PASS | 18/18 paper citations verified on their page |
| 4 step 6 | corrections | 0 | PASS | Meigs: 1 correction (`supplements/correction.pdf` p.1) |
| 4 step 8 | external verification | 0 | PASS | 0 violations; 14 queries / 22 ok / 4 excluded (PubMed same title, NEJM DOI, `www.` and `web.stanford.edu` README copies); claims got 3–5 sources each |
| 4 steps 5, 9 | browser checks | — | NEEDS HUMAN | open `review-output/01_Meigs_2008_Type_2_Diabetes/dossier.html`; click a paper citation, a data citation, and the external citations of the Supported / Partially supported claims |

### Deviations (round 2)
| # | Planned | Actual | Reason | Recommendation |
|---|---|---|---|---|
| 1 | VD-17 recommendation: match truncated titles as prefixes | truncated titles match through the (tightened) containment rule, with no separate prefix branch | a prefix is a substring; one rule is simpler | ACCEPTABLE |
| 2 | — | `Site: ` prefix stripping added after the Level 4 run found a Scholars@Duke copy | same gap as VD-17; the ≥ 30-char containment threshold keeps it from excluding independent titles (`test_independent_titles_not_excluded` covers a `Type 2 diabetes: …` title) | ACCEPTABLE |

### Next step
`/validate paper-review`.

## Fix round 3 (2026-12-08)

**Mode**: Fix (round 3) · **Branch**: feature/investigator — HEAD 8830a84 + uncommitted changes · **Status**: COMPLETE
Source: `code-review-report.md` 2026-12-08 02:10 (CHANGES REQUESTED). Scope: the blocking **CR-1** and **CR-2**, plus **CR-3** and **CR-4**, which the review recommended for the same round (same "one bad item fails the paper" class as CR-2). CR-5–CR-22 are not addressed in this round; they remain open as recommended follow-ups (MEDIUM/LOW, non-blocking).

| Item | Change | Evidence it's fixed |
|---|---|---|
| CR-1 default tolerance ±0.5 for exponent/unit text | `_tolerance` (`checks.py:279`) now uses `_last_place` (`:266`): the first printed number with its exponent (`×10−5`, `x10^-5`, `e-5`, superscripts, Unicode minus; `_NUMBER` `:262`, `_SUPERSCRIPTS` `:263`), its decimals and thousands separators → half a unit of the last printed place. With no number in the text it uses the reported value's own digits (`:286`) | `test_default_tolerance_from_printed_precision` (11 cases, `test_checks.py:182`): `4.6×10−5` → 5e-7 (was 0.5), `45.2 %` → 0.05, `0.52 mg` → 0.005, `''`/0.52 → 0.005; `test_exponent_reported_value_mismatch_not_hidden` (`:189`): computed 0.041 vs printed 4.6×10−5 → mismatch. Real Meigs run: the 10 plain-decimal checks keep the same tolerance and still match |
| CR-2 malformed URL port fails the paper | `url_allowed` reads `parts.port` inside the `try` (`firecrawl.py:52`) and reuses it (`:67`); invalid ports → not allowed | `test_url_guard_rejects_private_and_non_http[http://example.com:99999/x]`, `[https://example.com:abc/]` (`test_firecrawl.py:138`); `test_result_with_malformed_port_dropped_not_raised` (`:160`); `test_scrape_malformed_port_returns_none` (`:170`) |
| CR-3 RecursionError / OverflowError escape `execute` | expressions capped at `MAX_EXPRESSION_CHARS = 500` (`checks.py:90`, check at `:95`); `ast.parse` `RecursionError` → `CheckInvalid` (`:99`); `ArithmeticError`/`RecursionError` during evaluation → check `error` (`:352`) | `test_deep_expression_rejected_not_raised` (2 cases, `test_checks.py:201`), `test_overflowing_constant_is_error_not_raised` (`:207`), `test_recursion_within_length_limit_is_contained` (`:212`) |
| CR-4 render errors fail the paper | `_render_page` turns `PdfiumError`/`ValueError`/`OSError` from page access and rendering into `PdfError` (`pdf_text.py:132`); PNG encoding errors likewise (`:108`). The figure stage already degrades on `PdfError` (`review_graph.py:332`) | `test_render_failure_becomes_pdf_error` (`test_pdf_text.py:52`); `test_unrenderable_figure_page_degrades_not_fails` (`test_review_graph.py:329`): paper `ok`, figure error "could not render page 2", verdicts present |

Not done in this round (from CR-4's suggested fix): cancelling the sibling stage tasks when one raises. With CR-2–CR-4 fixed, the known per-item failures no longer escape the stages, so this is left with the other follow-ups.

Files changed in this round: `src/investigator/checks.py`, `src/investigator/firecrawl.py`, `src/investigator/pdf_text.py`, `tests/unit/test_checks.py`, `tests/unit/test_firecrawl.py`, `tests/unit/test_pdf_text.py`, `tests/unit/test_review_graph.py`. `firecrawl.py` and `test_firecrawl.py` are tracked files already modified by this feature. Existing tests changed: none (only additions; the `url_allowed` parametrisation gained two cases).

### Validation commands (round 3)
| Level | Command | Exit | Result | Notes |
|---|---|---|---|---|
| 1 | `uv run ruff check . ; uv run ruff format --check . ; uv run mypy` | 0 / 0 / 0 | PASS | 67 files formatted; mypy 26 files, no issues |
| 2 | `uv run pytest -q` | 0 | 310 passed / 0 failed / 5 deselected | +22 vs round 2 (288) |
| 3 | `uv run pytest -m integration -q -rs` | 0 | 5 passed, 0 skipped (160 s) | Firecrawl + SearXNG up; real Claude Code (opus); live test on `01_Meigs…` |
| 4 step 2 | `uv run investigator review Papers --out review-output` | 0 | PASS | 1 paper ok, `index.html` written |
| 4 steps 3, 4, 6, 8 | scratchpad `l4check.py` + plan step 3 | 0 | PASS | 7 claims, 138 words; 17/17 paper citations on their page; 1 correction; 0 verdict violations; 4 paper copies excluded (PubMed, both Stanford hosts, NEJM DOI); all 10 data checks `match` |
| 4 steps 5, 9 | browser checks | — | NEEDS HUMAN | as before |

### Observation from the Level 4 run (not caused by this round)
Claims C6 and C7 got 0 external sources: their 4 queries returned no results at the time (14 queries, `failed=0`). Re-running two of them directly through `FirecrawlClient.search` afterwards returned 3 results each, so the URL guard is not dropping them. SearXNG's log for the run shows `google cse: … unusual traffic … (suspended_time=180)`: an engine rate limit. Empty results are not counted as failed searches, so no dossier warning was raised, and C6/C7 became "Not independently verified" silently. Candidate follow-up for `/review-code`: count empty results and warn when several queries return nothing.

### Next step
`/validate paper-review`, then `/review-code paper-review` (Delta mode).
