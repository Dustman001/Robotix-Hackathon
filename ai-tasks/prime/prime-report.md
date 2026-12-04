# Prime Report: prime

**Generated**: 2026-12-02 21:16 (-04:00)
**Repository**: D:\Dev\Investigator — **not a git repository**, no commit
**Scope**: repo-level (greenfield: the folder holds only `spec.md`)
**Skills**: python

## Project overview
- Greenfield. The only file is `spec.md` (Spanish): build an AI system that reviews scientific
  articles and traces each finding back to its evidence.
- Requested deliverable: a small web page where a user pastes an article; agents split it into
  findings/claims and search the web for evidence that supports (or refutes) each one.
- Required stack (spec.md:6-7): Python + LangGraph to orchestrate agents; web search through the
  local self-hosted Firecrawl in Docker.

## Structure
```
D:\Dev\Investigator
└── spec.md        # the whole requirement, 7 lines
```
No source, tests, config, CLAUDE.md/AGENTS.md, README, or `.gitignore`.

## Projects
None yet. Every project/framework/version choice is open for `/plan-feature`.

## Toolchain on this machine (verified)
| Tool | Version | Notes |
|---|---|---|
| Python (default `python`) | 3.12.8 | `py` launcher also has 3.14, 3.11, 3.9 |
| uv | 0.12.15 | Use for venv + `pyproject.toml` + lockfile (`uv init`, `uv add`, `uv run`) |
| Node | 26.8.1 | Only if the plan chooses a JS front end; a server-rendered page or static HTML from FastAPI avoids it |
| git | 2.53.0 | Folder is not yet a repo; `git init` before `/review-code` / commit |
| Docker | 28.0.1 | |

## Commands
| Purpose | Command | Source | Verified |
|---|---|---|---|
| Build | n/a | — | NOT RUN — no code |
| Unit tests | `uv run pytest` (proposed) | stack default | NOT RUN — no code |
| Lint / format | `uv run ruff check . ; uv run ruff format --check .` (proposed) | stack default | NOT RUN — no code |
| Type check | `uv run mypy` or `pyright` (proposed) | stack default | NOT RUN — no code |
| Run locally | `uv run uvicorn <app>:app --port <port>` (proposed) | stack default | NOT RUN — no code |

Environment gaps: none for the LLM. No API keys exist (`ANTHROPIC_API_KEY`/`OPENAI_API_KEY`
unset; Firecrawl's `OPENAI_API_KEY` empty), and **by user decision (2026-12-02) the agents call
the Claude Code CLI headless (`claude -p`) instead of an API key** — see *LLM access* below.

## LLM access — headless Claude Code (user decision, verified 2026-12-02, local)
`claude` 2.1.335 at `C:\Users\IvanPadron\.local\bin\claude.exe`, logged in with the user's
subscription (keychain auth).

Invocation that works (each LangGraph node = one subprocess call):
```
claude -p --setting-sources "" --strict-mcp-config --tools "" \
  --system-prompt "<node instructions>" --model <haiku|sonnet|opus> \
  --no-session-persistence --output-format json --json-schema '<JSON Schema>'
# prompt (article text, evidence) on stdin
```
| Check | Result |
|---|---|
| Default call (no isolation flags) | works, but ~41k context tokens (global CLAUDE.md, skills) and 13.7s; also runs the user's hooks (the Stop hook commits/pushes `~/.claude`) — **don't use** |
| `--bare` | **fails**: "Not logged in" — `--bare` skips keychain reads, so it only works with an API key |
| Isolated call above, haiku | `is_error:false`, ~1.2k input tokens, 4.1s wall (1.3s API) |
| Structured output | `--json-schema` → parsed object in the result's `structured_output` field (`result` holds the same JSON as a string) |
| Long input via stdin | 66k-char prompt piped on stdin accepted (22k tokens). Command-line args are capped at ~32k chars on Windows, so **article text must go on stdin**, never in argv |
| Errors | still exit with JSON: check `is_error`, `api_error`, `result` (e.g. `"Not logged in · Please run /login"`) |

Implementation implications (python skill §3a):
- Call via `asyncio.create_subprocess_exec` with an arg list (no shell), stdin pipe, and a
  timeout (`asyncio.wait_for`) that kills the process on expiry.
- Bound concurrency with an `asyncio.Semaphore` (each call is a process, ~4s+; subscription rate
  limits apply).
- Validate `structured_output` with Pydantic; treat `is_error:true` as a failure, and retry only
  transient errors (overloaded / rate limit).
- Web search stays in Firecrawl. Keep `--tools ""` so the model can't search on its own (its
  WebSearch/WebFetch tools would bypass the evidence pipeline and the audit trail).
- Tests: put the `claude` call behind one adapter (Protocol) so unit tests use a fake; the E2E
  run uses the real CLI.

## Runtime dependencies
**Firecrawl (self-hosted)** — compose project at `D:\firecrawl\docker-compose.yaml`.
- Start: `docker compose -f D:\firecrawl\docker-compose.yaml up -d`. On a cold start RabbitMQ is
  slow to pass its healthcheck and the first `up` fails with "rabbitmq is unhealthy"; run `up -d`
  a second time.
- API: `http://localhost:3002`, **no auth** (`USE_DB_AUTHENTICATION=false`).
- Verified 2026-12-02 (local):
  - `POST /v1/search {"query":"CRISPR off-target effects study","limit":3}` → `success:true`,
    3 results (ScienceDirect, PMC) with `url`/`title`/`description`.
  - `POST /v1/scrape {"url":"https://example.com","formats":["markdown"]}` → `success:true`
    with markdown.
- `firecrawl-foundationdb-init-1` exits with code 1 on start; the API still works (inferred:
  the database was already initialized).
- `SEARXNG_ENDPOINT` is empty, so search uses Firecrawl's built-in search backend. A `searxng`
  container exists (port 8888, stopped) if that backend gets rate-limited.
- No `formats:["json"]`/LLM extraction from Firecrawl: it has no LLM key. Do extraction in the
  app's own agents.
- **Left running** after priming (stop with `docker compose -f D:\firecrawl\docker-compose.yaml stop`).

Port notes: 3002 is taken by Firecrawl; 8888 by searxng when running; avoid 8080/10000/50000-50059
(WinNAT excluded range per global CLAUDE.md).

## Config supply
None yet. Proposed: `.env` (gitignored) + `.env.example` for `FIRECRAWL_URL=http://localhost:3002`,
`CLAUDE_CLI_PATH` (default `claude`), per-node model aliases, CLI timeout, and max concurrency;
read through a settings object (pydantic-settings). No secrets needed (CLI uses the logged-in
subscription).

## Database
None. Evidence/report persistence (if any) is a planning decision.

## Conventions
None in the repo. The `python` skill's rules apply: type hints, Pydantic models for structured
data, `logging.getLogger(__name__)`, explicit `timeout=` on every HTTP call (Firecrawl scrapes can
take tens of seconds), bounded fan-out (`asyncio.Semaphore`) when searching evidence for many
findings in parallel, one shared `httpx.AsyncClient`, pytest with `respx` to mock Firecrawl.

## Project rules
- Global: use uv + venv, never global `pip install`; never commit `.env`; `/review-code` before any
  commit; E2E verification must run against the real Firecrawl container, with any stubbed LLM
  called out.

## Current state
- Recent commits: none (not a git repo).
- Uncommitted changes: n/a.
- Concerns:
  - LLM via headless `claude -p` (no API key): verified working with the isolation flags. The
    tradeoff is ~3s of process overhead per call and subscription rate limits; the deployment
    needs a logged-in Claude Code on the host.
  - Not a git repo — `git init` needed before the review/commit steps.
  - Spec is broad: input format (pasted text vs PDF upload vs URL/DOI), output shape (verdict per
    finding: supported / contradicted / insufficient), and evidence sources (open web vs
    PubMed/Semantic Scholar/Crossref) are open questions for `/plan-feature`.
