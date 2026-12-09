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
- Models: Anthropic, OpenAI or Google when a key and model are configured; otherwise headless
  Claude Code (`claude -p`) with its logged-in session. Each review stage can use its own
  provider, including a local OpenAI-compatible server (see Using a local model).
- Supplied code is **never executed**: it is read and compared with the methods.

## Requirements

- [uv](https://docs.astral.sh/uv/) and Python 3.12.
- An LLM: Claude Code installed and logged in (`claude`, then `/login`), or an API key (see
  Configuration). Figures need a vision-capable model: the cloud providers and Claude Code are;
  a local model usually is not, so keep the figures stage off it unless it reads images.
- Optional, for web context: Firecrawl in Docker at `http://localhost:3002`:
  `docker compose -f D:\firecrawl\docker-compose.yaml -f D:\firecrawl\docker-compose.searxng.yaml up -d`
  (on a cold start run it twice: RabbitMQ is slow to pass its healthcheck). Without it, use
  `--no-web`. The second file adds a SearXNG container as Firecrawl's search backend; without
  it, self-hosted Firecrawl falls back to scraping DuckDuckGo, which blocks it, and every web
  search returns nothing.

## Usage

```bash
uv sync
uv run investigator review Papers --out review-output
uv run investigator review Papers --out review-output --paper 03_Strittmatter_1993_APOE_Alzheimers --no-web
```

Then open `review-output/index.html`. Exit code 0 = all papers reviewed, 1 = at least one paper
failed (its dossier explains why; the others are complete), 2 = usage or provider error.

### Input layout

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

### Output

```
review-output/
├── index.html, collection.json          # collection summary, run time, LLM calls and tokens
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

`INVESTIGATOR_*` environment variables or a `.env` file (gitignored); all keys and defaults are
in `.env.example`. The most relevant:

| Variable | Default | Meaning |
|---|---|---|
| `INVESTIGATOR_ANTHROPIC_API_KEY` / `_MODEL` (also `OPENAI`, `GOOGLE`) | — | Use that provider when both are set |
| `INVESTIGATOR_PROVIDER_PRIORITY` | `anthropic,openai,google` | Order in which configured providers are tried |
| `INVESTIGATOR_CLAUDE_CLI_MODEL` | `opus` | Model for headless Claude Code (no key configured) |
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
| `INVESTIGATOR_LOCAL_BASE_URL` / `_MODEL` / `_API_KEY` | — | Local OpenAI-compatible server for provider `local` |
| `INVESTIGATOR_LOCAL_CONCURRENCY` | 1 | Parallel calls to the local server |
| `INVESTIGATOR_LOCAL_SUPPORTS_IMAGES` | `false` | Allow the figures stage on the local model |
| `INVESTIGATOR_LOCAL_STRUCTURED_OUTPUT` | `auto` | `schema`, `prompt`, or `auto` (schema, falling back to prompt) |
| `INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS` / `_REPAIR_ATTEMPTS` | — / 1 | Output limit / JSON repair turns |

A full run of five papers makes roughly 105–135 LLM calls and 30–60 web searches; with `opus` through Claude Code expect
30–60 minutes. `INVESTIGATOR_CLAUDE_CLI_MODEL=sonnet` is faster and cheaper.

### Using a local model

Each LLM stage (`claims`, `figures`, `data`, `code`, `queries`, `assess`, `synthesis`,
`collection`) can use its own provider. A local OpenAI-compatible server can take the cheap,
mechanical stages while a strong model keeps the judgement stages:

```bash
INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:1919/v1
INVESTIGATOR_LOCAL_MODEL=gpt-oss-20b
INVESTIGATOR_STAGE_PROVIDERS=claims=local,queries=local,data=local
INVESTIGATOR_LLM_TIMEOUT_S=600
```

- The server is checked before any paper is read: if it doesn't answer or doesn't serve the
  model, the run stops with exit code 2.
- Local models are slow: raise `INVESTIGATOR_LLM_TIMEOUT_S`; `INVESTIGATOR_LOCAL_CONCURRENCY`
  (default 1) bounds parallel calls to the server.
- Many local servers can't constrain output to a JSON schema. In `auto` mode the first such
  refusal switches the run to JSON-in-the-prompt, validated here, with
  `INVESTIGATOR_LOCAL_REPAIR_ATTEMPTS` follow-up turns for an invalid reply.
- A text-only model can't serve `figures`; the run refuses that mapping unless
  `INVESTIGATOR_LOCAL_SUPPORTS_IMAGES=true`.
- Paper text, data profiles and code are sent to `INVESTIGATOR_LOCAL_BASE_URL`; point it only at
  a server you trust.
- `index.html` lists each stage's provider and the calls and tokens per provider.

## Tests

```bash
uv run ruff check . && uv run ruff format --check . && uv run mypy
uv run pytest                                   # unit tests
uv run pytest -m integration tests/integration  # needs a logged-in `claude` (and Papers/, Firecrawl)
# the local-model test runs only when INVESTIGATOR_LOCAL_BASE_URL and _MODEL are set and the server answers
```

