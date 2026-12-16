# Prime Report: dossier-language

**Generated**: 2026-12-09 (during /plan-feature; derived from `ai-tasks/per-stage-providers/prime-report.md` and re-verified at HEAD)
**Repository**: D:\Dev\Investigator — branch `feature/investigator` @ `34fbca5` (clean, in sync with origin)
**Commit**: 34fbca5
**Skills**: python

## Project overview
- Python 3.12 package `investigator` (uv, `src/` layout). CLI `investigator review <papers> --out <dir> [--paper ID] [--no-web]` reviews a folder of papers with a LangGraph pipeline (`review_graph.py`) and writes one `dossier.html` + `dossier.json` per paper and a collection `index.html` + `collection.json` (`render.py`, Jinja templates in `report_templates/`).
- Prompts: `review_prompts.py` (system prompts as module constants, user messages built by functions). Output models: `review_models.py` (Pydantic; Literal enums for verdicts, recommendation, confidence).
- LLM layer `src/investigator/llm/`: Anthropic, OpenAI, Gemini, headless Claude CLI, local OpenAI-compatible (`local_client.py`); per-stage providers via `INVESTIGATOR_STAGE_PROVIDERS`.
- Citations are verified mechanically (`citations.py`, `quotes.py`): a quote must appear on the cited PDF page, otherwise it is dropped.
- Pinned: openai 3.62.2, anthropic 2.16.0, google-genai 3.7.0, jinja2, pydantic-settings.

## Commands
| Purpose | Command | Verified |
|---|---|---|
| Lint / format / types | `uv run ruff check . ; uv run ruff format --check . ; uv run mypy` | 2026-12-09, see plan "Verified at planning" |
| Unit tests | `uv run pytest -q` | 2026-12-09, see plan "Verified at planning" |
| Integration | `uv run pytest -m integration tests/integration -q` | needs `claude` login, Firecrawl + SearXNG |

## Config supply
`INVESTIGATOR_*` env vars or `.env` (gitignored, edits blocked by the guard hook) read by `pydantic-settings` (`config.py`); defaults documented in `.env.example` and README "Configuration". Example key: `INVESTIGATOR_CLAUDE_CLI_MODEL=opus`.

## Runtime dependencies
- Firecrawl + SearXNG: `docker compose -f D:\firecrawl\docker-compose.yaml -f D:\firecrawl\docker-compose.searxng.yaml up -d` (SearXNG on 127.0.0.1:8899, Firecrawl API on :3002).
- OpenRouter (user's choice for real runs): local provider with base URL `https://openrouter.ai/api/v1`, model `openrouter/free`, key in the gitignored `OpenRouter.Key`, passed only as `INVESTIGATOR_LOCAL_API_KEY=$(tr -d '\r\n ' < OpenRouter.Key)`; never printed.
- Claude Code logged in (subscription) for the headless provider.

## Current state
- `Papers/` holds `01_Meigs_2008_Type_2_Diabetes` plus `README.md` and `sources.csv`.
- Known flaky test: `tests/unit/test_quotes.py::test_large_text_is_fast` (0.5 s timing; fails under load or coverage, passes on an idle run).
