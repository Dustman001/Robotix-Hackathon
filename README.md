# Investigator

An AI system that reviews a collection of scientific papers. For each paper it reads the PDF,
its published corrections and supplements, its data files and any supplied code; checks figures
with a vision model; recomputes reported numbers from the data with Python; assesses each main
claim against independent external evidence; and writes an HTML **review dossier** in which every finding links back to its exact
source (PDF page, figure, data file + sheet + cell range, or code file + lines). A collection
`index.html` summarises conflicts, shared data and further evidence needed across papers.

- Orchestration: LangGraph. PDFs: pypdfium2. Data: pandas (CSV, XLSX, XLS) and pyreadr (R data,
  read without R). Web: self-hosted Firecrawl with SearXNG, for context and for independent
  verification of each claim.
- Models: headless Claude Code (`claude -p`) with its logged-in session by default; Anthropic,
  OpenAI or Google when a key and model are configured. Each review stage can use its own
  provider, including any OpenAI-compatible endpoint: a local server (llama.cpp, LM Studio,
  Ollama, vLLM) or OpenRouter.
- Supplied code is **never executed**: it is read and compared with the methods.

## Setup

### 1. Prerequisites

| What | Needed for | Install |
|---|---|---|
| [uv](https://docs.astral.sh/uv/getting-started/installation/) | always | Windows: `powershell -c "irm https://astral.sh/uv/install.ps1 \| iex"` · macOS/Linux: `curl -LsSf https://astral.sh/uv/install.sh \| sh` |
| Python 3.12+ | always | `uv` installs it on first `uv sync` if missing |
| Git | always | [git-scm.com](https://git-scm.com/downloads) |
| One LLM (see step 3) | always | Claude Code, an API key, OpenRouter, or a local server |
| [Docker Desktop](https://docs.docker.com/get-docker/) | web search (step 4) | start it before Firecrawl; without web search, run with `--no-web` |

### 2. Install Investigator

```bash
git clone https://github.com/Dustman001/Robotix-Hackathon.git
cd Robotix-Hackathon
uv sync
cp .env.example .env          # Windows PowerShell: Copy-Item .env.example .env
```

All settings are `INVESTIGATOR_*` environment variables or lines in `.env` (gitignored; read
from the folder you run the command in). `.env.example` lists every key with its default.
Never commit `.env` or a key file.

### 3. Choose an LLM

| Option | Cost | Set up | Figures stage (needs vision) |
|---|---|---|---|
| **A. Headless Claude Code** (default) | your Claude subscription | install Claude Code, log in once | yes |
| **B. Anthropic / OpenAI / Google API key** | pay per token | key + model in `.env` | yes |
| **C. OpenRouter** | free models available, or pay per token | key in `.env` or a key file | yes, with a model that takes images |
| **D. Local OpenAI-compatible server** | free, runs on your machine | start the server, set its URL and model | only if the model reads images |

You can mix them: each stage can use its own provider (see [How to run](#how-to-run)).

**A. Headless Claude Code.** No key needed; Investigator runs `claude -p` with your logged-in
session.

```bash
npm install -g @anthropic-ai/claude-code   # or the native installer from docs.claude.com
claude                                     # then type /login once and exit
```

`INVESTIGATOR_CLAUDE_CLI_MODEL` picks the model (`opus` by default; `sonnet` is faster and uses
less of the subscription allowance). A full run on `opus` can hit the subscription usage limit.

**B. API keys.** Set a key and a model for one or more providers in `.env`:

```bash
INVESTIGATOR_ANTHROPIC_API_KEY=sk-ant-...
INVESTIGATOR_ANTHROPIC_MODEL=claude-sonnet-5-5
```

The first provider in `INVESTIGATOR_PROVIDER_PRIORITY` (`anthropic,openai,google`) with both a
key and a model becomes the default; with none, headless Claude Code is the default.

**C. OpenRouter.** Create a key at [openrouter.ai/keys](https://openrouter.ai/keys). Investigator
talks to OpenRouter through its OpenAI-compatible provider, `local`. Put the key in `.env` as
`INVESTIGATOR_LOCAL_API_KEY`, or keep it in a file named `OpenRouter.Key` in the repository root
(`*.Key` files are gitignored) and pass it per run, as in the examples below. Pick a model id
from [openrouter.ai/models](https://openrouter.ai/models): `openrouter/free` routes to a free
model and accepts images; free models are rate-limited per minute and per day.

**D. Local server.** Any server that speaks the OpenAI Chat Completions API works. Its base URL
ends in `/v1`:

| Server | Default base URL |
|---|---|
| LM Studio (Developer → Start server) | `http://127.0.0.1:1234/v1` |
| Ollama | `http://127.0.0.1:11434/v1` |
| llama.cpp `llama-server` | `http://127.0.0.1:8080/v1` |
| vLLM `vllm serve` | `http://127.0.0.1:8000/v1` |

The model name is the id the server lists at `<base URL>/models`.

### 4. Web search: Firecrawl + SearXNG

Investigator searches the web for independent evidence through a **self-hosted Firecrawl**.
Firecrawl needs a search backend: without one it falls back to scraping DuckDuckGo, which blocks
it, and every search silently returns nothing. **SearXNG** is that backend. Skip this step only
if you will always run with `--no-web` (then only documents in each paper's `external/` folder
can verify claims).

1. Get Firecrawl (tested with commit `7666c1f9a`, December 2026) next to this repository:

   ```bash
   git clone https://github.com/firecrawl/firecrawl.git
   cd firecrawl
   ```

2. Create `firecrawl/.env` (Firecrawl's own settings, from its `SELF_HOST.md`):

   ```bash
   PORT=3002
   HOST=0.0.0.0
   USE_DB_AUTHENTICATION=false
   ```

3. Create `firecrawl/searxng/settings.yml`. Replace the secret with your own random value, for
   example from `python -c "import secrets; print(secrets.token_hex(32))"`:

   ```yaml
   use_default_settings: true
   general:
     instance_name: "firecrawl-searxng"
   server:
     secret_key: "<your random hex string>"
     limiter: false          # Firecrawl is the only client; the bot limiter would block it
     image_proxy: false
     public_instance: false
   search:
     safe_search: 0
     formats:
       - html
       - json                # Firecrawl reads SearXNG's JSON output
   ```

4. Create `firecrawl/docker-compose.searxng.yaml`, which adds SearXNG and points Firecrawl at it:

   ```yaml
   services:
     searxng:
       image: searxng/searxng:2026.12.6-410179429
       restart: unless-stopped
       networks:
         - backend
       volumes:
         - ./searxng/settings.yml:/etc/searxng/settings.yml:ro
       environment:
         SEARXNG_BASE_URL: http://searxng:8080/
       ports:
         - "127.0.0.1:8899:8080"   # host port for manual checks only
     api:
       environment:
         SEARXNG_ENDPOINT: http://searxng:8080
       depends_on:
         searxng:
           condition: service_started
   ```

5. Build and start both, from the `firecrawl` folder (the first build takes several minutes):

   ```bash
   docker compose -f docker-compose.yaml -f docker-compose.searxng.yaml build
   docker compose -f docker-compose.yaml -f docker-compose.searxng.yaml up -d
   ```

   On a cold start, run the `up -d` line a second time if a container exits: RabbitMQ is slow to
   pass its healthcheck. Use the same two `-f` files every time you start Firecrawl; starting it
   with `docker-compose.yaml` alone drops SearXNG.

6. Check both answer (each should print results, not an empty list):

   ```bash
   curl "http://127.0.0.1:8899/search?q=APOE4&format=json"
   curl -X POST http://localhost:3002/v1/search -H "Content-Type: application/json" \
        -d '{"query":"APOE4 Alzheimer risk","limit":2}'
   ```

   In PowerShell:

   ```powershell
   (Invoke-RestMethod "http://127.0.0.1:8899/search?q=APOE4&format=json").results.Count
   Invoke-RestMethod -Method Post -Uri http://localhost:3002/v1/search -ContentType "application/json" `
       -Body '{"query":"APOE4 Alzheimer risk","limit":2}'
   ```

If Firecrawl runs elsewhere, set `INVESTIGATOR_FIRECRAWL_URL` (default `http://localhost:3002`).
To stop it: `docker compose -f docker-compose.yaml -f docker-compose.searxng.yaml down`.

### 5. Add the papers

Put the papers in a folder (for example `Papers/`, gitignored) with this layout:

```
Papers/
├── sources.csv                 # file, material_type, source_url, description, sha256
└── <paper-id>/                 # the folder name is the paper ID used in citations
    ├── paper.pdf               # required
    ├── README.md               # optional: title (# heading), DOI and links
    ├── data/                   # CSV / XLSX / XLS / RDA; documentation sub-folders allowed
    ├── supplements/            # supplementary PDFs and published corrections
    ├── external/               # optional: independent documents (PDF, TXT, MD) to verify claims against
    └── (code files anywhere)   # .py .R .m .ipynb .sh .jl … — read, never run
```

`material_type` in `sources.csv` decides how data is treated: "Extract from publication" files
are only used to recompute the paper's own numbers; author tables, workbooks and processed study
data count as independent evidence; "Correction PDF" files are read before the paper.

## How to run

Run from the repository root (that's where `.env` is read):

```bash
uv run investigator review Papers --out review-output
```

| Option | Meaning |
|---|---|
| `Papers` | folder with one sub-folder per paper |
| `--out DIR` | where the dossiers and `index.html` go (required) |
| `--paper ID` | review only this paper; repeat for several |
| `--no-web` | skip Firecrawl: no web search, only `external/` documents verify claims |
| `--language en\|es` | dossier language (default: `INVESTIGATOR_DOSSIER_LANGUAGE`, else `en`) |

Then open `review-output/index.html`. Exit code 0 = all papers reviewed, 1 = at least one paper
failed (its dossier explains why; the others are complete), 2 = usage or provider error (bad
setting, unreachable local server, model not served). `index.html` shows which provider served
each stage, with calls and tokens per provider.

**Setting a variable for one run.** Settings can live in `.env`, or be set just for one command:

```bash
# bash / zsh
INVESTIGATOR_CLAUDE_CLI_MODEL=sonnet uv run investigator review Papers --out review-output
```

```powershell
# PowerShell (the variable stays set until you close the window)
$env:INVESTIGATOR_CLAUDE_CLI_MODEL = "sonnet"
uv run investigator review Papers --out review-output
```

The examples below use `.env` lines; any of them can be set this way instead.

### Example 1: headless Claude Code (no keys)

Nothing to configure beyond step 3A. Start with one paper and no web to check the setup in a few
minutes, then run the whole collection:

```bash
uv run investigator review Papers --out review-output --paper 03_Strittmatter_1993_APOE_Alzheimers --no-web
uv run investigator review Papers --out review-output
```

To use the faster model, add to `.env`:

```bash
INVESTIGATOR_CLAUDE_CLI_MODEL=sonnet
```

A full run of five papers makes roughly 105–135 LLM calls and 30–60 web searches; with `opus`
expect 30–60 minutes.

### Example 2: OpenRouter for every stage

Map all eight stages to the OpenAI-compatible provider and point it at OpenRouter. Claude Code is
then not used at all. `openrouter/free` accepts images, so the figures stage can use it too:

```bash
INVESTIGATOR_LOCAL_BASE_URL=https://openrouter.ai/api/v1
INVESTIGATOR_LOCAL_MODEL=openrouter/free
INVESTIGATOR_LOCAL_API_KEY=sk-or-...
INVESTIGATOR_LOCAL_SUPPORTS_IMAGES=true
INVESTIGATOR_LOCAL_CONCURRENCY=2
INVESTIGATOR_LLM_TIMEOUT_S=300
INVESTIGATOR_STAGE_PROVIDERS=claims=local,figures=local,data=local,code=local,queries=local,assess=local,synthesis=local,collection=local
```

```bash
uv run investigator review Papers --out review-output-openrouter
```

To keep the key out of `.env`, leave `INVESTIGATOR_LOCAL_API_KEY` empty there and pass it from
the `OpenRouter.Key` file for each run:

```bash
# bash
INVESTIGATOR_LOCAL_API_KEY=$(tr -d '\r\n ' < OpenRouter.Key) uv run investigator review Papers --out review-output-openrouter
```

```powershell
# PowerShell
$env:INVESTIGATOR_LOCAL_API_KEY = (Get-Content OpenRouter.Key -Raw).Trim()
uv run investigator review Papers --out review-output-openrouter
```

- A stage can use a different OpenRouter model with `stage=local:<model id>`, for example
  `assess=local:google/gemma-4-31b-it:free`. The figures stage needs a model whose input
  includes images (shown on its OpenRouter page).
- Free models are slower and rate-limited; a full five-paper run may exceed a free account's
  daily allowance. Keep `INVESTIGATOR_LOCAL_CONCURRENCY` low, or use paid models.
- Paper text, data profiles and code are sent to OpenRouter and the model provider it routes to.

### Example 3: OpenRouter or a local model for the cheap stages, Claude for the judgement

The mechanical stages (`claims`, `queries`, `data`) go to the OpenAI-compatible endpoint; every
unmapped stage (`figures`, `code`, `assess`, `synthesis`, `collection`) stays on the default
provider, here headless Claude Code:

```bash
INVESTIGATOR_LOCAL_BASE_URL=https://openrouter.ai/api/v1
INVESTIGATOR_LOCAL_MODEL=openrouter/free
INVESTIGATOR_LOCAL_API_KEY=sk-or-...
INVESTIGATOR_STAGE_PROVIDERS=claims=local,queries=local,data=local
INVESTIGATOR_LLM_TIMEOUT_S=600
```

```bash
uv run investigator review Papers --out review-output-split
```

For a local server instead of OpenRouter, change only the first three lines (see Example 4). A
stage can also target another provider and model, for example
`assess=claude-cli:opus,synthesis=anthropic:claude-opus-5-5`.

### Example 4: a local model (LM Studio, Ollama, llama.cpp, vLLM)

Start the server and load a model first. With Ollama, for example:

```bash
ollama pull gpt-oss:20b
ollama serve                  # if it isn't already running as a service
```

Then in `.env` (no key needed for a local server):

```bash
INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:11434/v1
INVESTIGATOR_LOCAL_MODEL=gpt-oss:20b
INVESTIGATOR_STAGE_PROVIDERS=claims=local,queries=local,data=local
INVESTIGATOR_LLM_TIMEOUT_S=900
INVESTIGATOR_LOCAL_CONCURRENCY=1
```

```bash
uv run investigator review Papers --out review-output-local --paper 03_Strittmatter_1993_APOE_Alzheimers
```

- Check the server first: `curl http://127.0.0.1:11434/v1/models` must list the model.
  Investigator checks this too, before reading any paper, and stops with exit code 2 if the
  server doesn't answer or doesn't serve the model.
- To run **everything** locally, map all eight stages as in Example 2. A text-only model can't
  serve `figures`: keep that stage on a vision model, or set
  `INVESTIGATOR_LOCAL_SUPPORTS_IMAGES=true` only if the local model reads images.
- Local models are slow; one paper's claim extraction on a 20B model can take several minutes.
  Raise `INVESTIGATOR_LLM_TIMEOUT_S` if calls time out.

### Example 5: a Spanish dossier

```bash
uv run investigator review Papers --out review-output-es --language es
```

Any of the examples above takes `--language es`, or set `INVESTIGATOR_DOSSIER_LANGUAGE=es` in
`.env`. The model writes the summary, claims, rationales, problems and questions in Spanish, and
the HTML labels and warnings are Spanish too. Some things stay as they are:

- Quotes stay in the paper's own language, copied as printed, because each one is verified
  against the PDF page.
- Search queries stay in English: most of the literature they search is in English.
- `dossier.json` and `collection.json` keep the English values for verdicts, recommendation and
  confidence, and record the language in `language`.
- Technical notes (data-check reasons, source notes, provider error text) stay in English.

## Output

```
review-output/
├── index.html, collection.json          # collection summary, run time, providers, LLM calls and tokens
└── <paper-id>/
    ├── dossier.html, dossier.json       # the 7 dossier sections
    └── figures/page-NNN.png             # pages sent to the vision model
```

Each dossier: 1 Summary (≤ 150 words) · 2 Main claims (3–7) · 3 Evidence check (verdict per claim
with verified citations) · 4 Data and code check · 5 Reporting gaps (problems vs. missing
information) · 6 Questions for the authors · 7 Recommendation with confidence.

A citation is kept only if the program confirms it: a quote must appear word for word on the
cited PDF page (or in the retrieved text of an external source), a data check must have been
executed, a code range must exist.

**Verification rule.** The paper's own material (text, figures, "Extract from publication" data,
the authors' data and code) shows what the paper says, not that it is true. For each claim the
program searches the web (Firecrawl + SearXNG) for independent evidence, and also reads any
documents in the paper's `external/` folder. Results that are the paper itself or its authors'
material (its DOI, a link in its README or `sources.csv`, the same title) are listed as
*excluded* and never count. The code enforces the verdicts:

| Verdict | Needs at least one verified citation that is… |
|---|---|
| Supported / Partially supported | an independent external source that supports the claim |
| Not supported | evidence that contradicts it (a data check that did not match, or an external source) |
| Not independently verified | from the paper's own material (consistent, but nothing independent confirms it) |
| Cannot be assessed | — |

A verdict without the evidence it needs is changed (to "Not independently verified" if the paper's
material supports it, else "Cannot be assessed") and the dossier says why. When a data check does
not match, the program also searches for the true value; if an independent source states it, the
dossier offers it to the authors as a **suggested correction** (section 6). With `--no-web`, only
`external/` documents can verify claims.

## Configuration

All keys and defaults are in `.env.example`. The most relevant:

| Variable | Default | Meaning |
|---|---|---|
| `INVESTIGATOR_ANTHROPIC_API_KEY` / `_MODEL` (also `OPENAI`, `GOOGLE`) | — | Use that provider when both are set |
| `INVESTIGATOR_PROVIDER_PRIORITY` | `anthropic,openai,google` | Order in which configured providers are tried |
| `INVESTIGATOR_CLAUDE_CLI_MODEL` | `opus` | Model for headless Claude Code (no key configured) |
| `INVESTIGATOR_LLM_TIMEOUT_S` | 180 | Seconds per LLM call |
| `INVESTIGATOR_LLM_CONCURRENCY` / `_PAPER_CONCURRENCY` | 4 / 2 | Parallel LLM calls per (provider, model) — each mapped stage provider gets its own limit; local models share `INVESTIGATOR_LOCAL_CONCURRENCY` / parallel papers |
| `INVESTIGATOR_MAX_FIGURE_PAGES` | 12 | Figure pages sent to the vision model per paper |
| `INVESTIGATOR_MAX_DATA_CHECKS` | 15 | Data checks per paper |
| `INVESTIGATOR_FIRECRAWL_URL` | `http://localhost:3002` | Firecrawl API |
| `INVESTIGATOR_MAX_EXTERNAL_QUERIES_PER_CLAIM` | 2 | Independent-evidence searches per claim (0 = none) |
| `INVESTIGATOR_EXTERNAL_RESULTS_PER_QUERY` | 3 | Results read per search |
| `INVESTIGATOR_MAX_EXTERNAL_SOURCES_PER_PAPER` | 30 | Usable external sources per paper |
| `INVESTIGATOR_MAX_MISMATCH_SEARCHES` | 3 | Searches for the true value of mismatched data checks |
| `INVESTIGATOR_EXTERNAL_PROMPT_CHARS` | 6000 | Characters of each external source sent to the model |
| `INVESTIGATOR_STAGE_PROVIDERS` | — | Per-stage providers, `stage=provider[:model]`, comma-separated |
| `INVESTIGATOR_LOCAL_BASE_URL` / `_MODEL` / `_API_KEY` | — | OpenAI-compatible endpoint (local server or OpenRouter) for provider `local` |
| `INVESTIGATOR_LOCAL_CONCURRENCY` | 1 | Parallel calls to that endpoint |
| `INVESTIGATOR_LOCAL_SUPPORTS_IMAGES` | `false` | Allow the figures stage on that endpoint |
| `INVESTIGATOR_LOCAL_STRUCTURED_OUTPUT` | `auto` | `schema`, `prompt`, or `auto` (schema, falling back to prompt) |
| `INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS` / `_REPAIR_ATTEMPTS` | — / 1 | Output limit / JSON repair turns |
| `INVESTIGATOR_DOSSIER_LANGUAGE` | `en` | Dossier language, `en` or `es`; `--language` overrides it |
| `INVESTIGATOR_LOG_LEVEL` | `INFO` | `DEBUG` for more detail |

### Per-stage providers

The LLM stages are `claims`, `figures`, `data`, `code`, `queries`, `assess`, `synthesis` and
`collection`. `INVESTIGATOR_STAGE_PROVIDERS` maps any of them to `anthropic`, `openai`, `google`,
`claude-cli` or `local`, with an optional model (`assess=claude-cli:opus`). Unmapped stages use
the default provider. Keep `figures` on a vision model, and `assess`, `synthesis` and
`collection` on a strong one.

Notes on the `local` provider (a local server or OpenRouter):

- The endpoint is checked before any paper is read: if it doesn't answer or doesn't serve the
  model, the run stops with exit code 2. The base URL must be `http(s)://host[:port]/path`, with
  no credentials, query or fragment; the key goes in `INVESTIGATOR_LOCAL_API_KEY`.
- Many local servers can't constrain output to a JSON schema. In `auto` mode the run switches to
  JSON-in-the-prompt, validated here, when the server rejects the schema request, answers with
  text that isn't JSON, or ignores the schema twice in a row. An invalid reply gets
  `INVESTIGATOR_LOCAL_REPAIR_ATTEMPTS` follow-up turns.
- A text-only model can't serve `figures`; the run refuses that mapping unless
  `INVESTIGATOR_LOCAL_SUPPORTS_IMAGES=true`.
- A broken or unexpected reply fails only that stage of that paper (its dossier lists a warning);
  the other papers continue.
- Paper text, data profiles and code are sent to `INVESTIGATOR_LOCAL_BASE_URL`; point it only at
  a server you trust.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| Web search finds nothing; dossiers have no external sources | Firecrawl was started without `docker-compose.searxng.yaml`. Restart with both `-f` files; `docker logs firecrawl-api-1` should mention searxng |
| Dossier warnings "búsqueda no disponible (Firecrawl no responde)" | Docker Desktop or Firecrawl isn't running: start them (step 4), or run with `--no-web` |
| A Firecrawl container exits on first start | RabbitMQ was slow; run the `up -d` command again |
| Exit code 2, "the local LLM server is not reachable" / "does not serve model" | The server is down or the base URL is wrong, or `INVESTIGATOR_LOCAL_MODEL` isn't in `<base URL>/models` |
| Exit code 2, "stage figures needs a model that reads images" | Map `figures` to a vision model, or set `INVESTIGATOR_LOCAL_SUPPORTS_IMAGES=true` for one |
| "claude no está instalado o no está en el PATH", or "Not logged in" | Install Claude Code and run `claude` then `/login` once (step 3A); or set `INVESTIGATOR_CLAUDE_CLI_PATH` |
| Calls time out on a local or free model | Raise `INVESTIGATOR_LLM_TIMEOUT_S` (600–900) and keep `INVESTIGATOR_LOCAL_CONCURRENCY` at 1–2 |
| A port is already in use (Windows) | Some ports are reserved by Windows (`netsh int ipv4 show excludedportrange protocol=tcp`); change the host side of the port mapping |

## Tests

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest                                   # unit tests
uv run pytest -m integration tests/integration  # needs a logged-in `claude` (and Papers/, Firecrawl)
# the local-model test runs only when INVESTIGATOR_LOCAL_BASE_URL and _MODEL are set and the server answers
```
