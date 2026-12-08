# Prime Report: per-stage-providers

**Generated**: 2026-12-08 (during /plan-feature; derived from `ai-tasks/paper-review/prime-report.md` and re-verified)
**Repository**: D:\Dev\Investigator — branch `feature/investigator` @ `8830a84` + uncommitted `paper-review` feature (validation: PASS WITH DEVIATIONS, VD-2/17/18 open)
**Commit**: 8830a84
**Skills**: python

## Project overview
- Python 3.12 package `investigator` (uv, `src/` layout): CLI `investigator review <papers> --out <dir>` that reviews a folder of papers with a LangGraph pipeline and writes HTML dossiers.
- LLM layer `src/investigator/llm/`: `AnthropicLLM`, `OpenAILLM` (Responses API `responses.parse`), `GeminiLLM`, `ClaudeCliClient` (headless `claude -p`); `LimitedLLM` semaphore wrapper; one provider per run picked by `factory.resolve_choice`.
- Pinned SDKs: openai 3.62.2, anthropic 2.16.0, google-genai 3.7.0; pydantic-settings for config.

## Commands
| Purpose | Command | Verified |
|---|---|---|
| Lint / format / types | `uv run ruff check . ; uv run ruff format --check . ; uv run mypy` | 2026-12-07 23:2x, exit 0 |
| Unit tests | `uv run pytest -q` | 2026-12-08, 278 passed, 5 deselected |
| Integration | `uv run pytest -m integration tests/integration -q` | needs `claude` login, Firecrawl + SearXNG |

## Config supply
`INVESTIGATOR_*` env vars or `.env` (gitignored, edits blocked by the guard hook) read by `pydantic-settings` (`config.py`); defaults documented in `.env.example` and README "Configuration". Example key: `INVESTIGATOR_CLAUDE_CLI_MODEL=opus`.

## Runtime dependencies
- Firecrawl + SearXNG: `docker compose -f D:\firecrawl\docker-compose.yaml -f D:\firecrawl\docker-compose.searxng.yaml up -d`.
- Local LLM server (user's): `http://127.0.0.1:1919/v1`, OpenAI-compatible, serves `gpt-oss-20b` (131k context, text only). `/v1/models` OK; `/v1/responses` accepts `text_format` but does not enforce it; `/v1/chat/completions` with `response_format` → `400 … not supported (no constrained decoding)` (probed 2026-12-08).
- Claude Code logged in (subscription).

## Current state
- No `main` branch locally. `Papers/` holds only `01_Meigs_2008_Type_2_Diabetes`.
