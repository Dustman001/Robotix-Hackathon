# Prime Report: paper-review

**Generated**: 2026-12-07 (during /plan-feature; the repo-level `ai-tasks/prime/prime-report.md` predates the code and git repo)
**Repository**: D:\Dev\Investigator — branch `feature/investigator` @ `8830a84` (+ uncommitted APPROVED fix round 5, spec.md rewrite)
**Skills**: python

## Project overview
- Python 3.12 package `investigator` (uv, `src/` layout). Today: FastAPI web app that extracts findings from a pasted article and checks them against Firecrawl web search via LangGraph. The rewritten `spec.md` turns it into a CLI batch reviewer of a papers folder (plan: `ai-tasks/paper-review/plan.md`).
- LLM layer `src/investigator/llm/`: Anthropic, OpenAI, Google adapters + headless Claude Code (`claude -p` with isolation flags); `LimitedLLM` semaphore wrapper.
- `quotes.py`: strict verbatim quote verification (`evidence_span`); `firecrawl.py`: search with SSRF guard.

## Commands
| Purpose | Command | Verified |
|---|---|---|
| Lint / format | `uv run ruff check . ; uv run ruff format --check .` | 2026-12-07, exit 0 |
| Type check | `uv run mypy` (strict, package `investigator`) | 2026-12-07, exit 0 |
| Unit tests | `uv run pytest -q` (integration deselected by default) | 2026-12-07, 170 passed |
| Integration | `uv run pytest -m integration tests/integration -q` | needs `claude` login + Firecrawl |

## Config supply
`INVESTIGATOR_*` env vars or `.env` (gitignored) read by `pydantic-settings` (`config.py`); defaults documented in `.env.example`. Example key: `INVESTIGATOR_CLAUDE_CLI_MODEL=opus`.

## Runtime dependencies
- Firecrawl: `docker compose -f D:\firecrawl\docker-compose.yaml up -d` (twice on a cold start); API `http://localhost:3002`, no auth. **Down** at 2026-12-07 planning time.
- Claude Code 2.1.337, logged in (subscription). Image input works with `--input-format stream-json --output-format stream-json --verbose` (verified 2026-12-07).

## Data (Papers/, gitignored)
5 papers; all PDFs have text layers; pypdfium2 text has `\x02` soft hyphens and CRLF. Data: small CSV extracts (01, 03, 04), author workbooks (02: 11 sheets; 05: 8 files, table 02 = 24 MB, 13 s to read), `ParsonsGBM08.rda` (4 objects, up to 372k rows). Corrections in 01 and 05. No code files supplied.

## Current state
- No `main` branch locally (only `feature/investigator`).
- Concerns: Firecrawl must be started for web context; a full run costs ~100–130 LLM calls.
