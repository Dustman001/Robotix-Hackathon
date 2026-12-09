# Feature: paper-review

**Plan version**: 5 — 2026-12-08
**Status**: READY
**Repository**: D:\Dev\Investigator — branch `feature/investigator` @ `8830a84` (plus the uncommitted, APPROVED fix round 5 and the `spec.md` rewrite in the working tree)
**Language skills**: python

> Before implementing: re-check the PATTERN references and the plan's assumptions against the
> code. If the plan is wrong in a way that changes the outcome, stop and ask.

## Feature Description

Replace the current "paste one article, search the web for evidence" web app with a command-line
batch reviewer that follows the rewritten `spec.md`. Given a folder of papers (one sub-folder per
paper with `paper.pdf`, optional `README.md`, `data/`, `supplements/`, code files, and a
collection-level `sources.csv`), `investigator review <papers> --out <folder>` reads each paper,
its corrections and supplements, its data files and its code; checks figures with a vision model,
recomputes reported numbers from the data with deterministic Python checks, assesses each main
claim, and writes one static HTML dossier per paper plus an `index.html` with the collection
summary. Every finding in a dossier carries a citation that the code has verified (the quote is on
that PDF page, the sheet and cell range exist, the line exists) and that links to its source.

The LLM layer (four providers incl. headless Claude Code), the Firecrawl client with its SSRF
guard, and the quote-matching module are reused. The FastAPI app, its SSE registry, the
configuration page and the old findings/web-search graph are removed (the spec asks for a CLI and
no web server).

## User Story

As a reviewer of a collection of scientific papers
I want to run one command that reviews every paper in a folder and writes traceable HTML dossiers
So that I can check each claim's evidence, data recomputations and figure readings without
re-doing the work, and follow every finding back to its exact source.

## Problem Statement

Peer reviewers rarely have time to re-run analyses or check every number; reviews seldom point to
where the evidence is. The current app reviews one pasted article against web search results,
which neither reads the paper's own data, figures and corrections nor produces per-paper
dossiers with verifiable citations.

## Solution Statement

A LangGraph pipeline driven by a CLI. A collection graph discovers the papers and fans out one
review per paper (bounded concurrency), then writes the collection summary and `index.html`.
Each paper review runs these stages: ingest (PDF text per page, corrections, supplements, data
profiles, code files, README links) → claims and summary (LLM, quotes verified against page
text) → in parallel: figure reading (vision LLM on rendered pages that carry figure captions),
data checks (LLM proposes checks in a declarative DSL; Python executes them), code reading (LLM,
static, never executed), web context (Firecrawl, context only) → per-claim assessment (LLM; the
code drops unverifiable citations and downgrades verdicts without verified non-web support) →
synthesis (reporting gaps, questions, recommendation) → render the dossier (Jinja2, autoescaped).

## Feature Metadata

**Feature Type**: New Capability (replaces the web app)
**Estimated Complexity**: High
**Primary Systems Affected**: `src/investigator` (new review pipeline, CLI, renderer; LLM adapters gain image input; config reworked; web app removed), tests
**Dependencies**: already pinned — `langgraph==1.2.25`, `pydantic==2.14.4`, `pydantic-settings==2.16.3`, `httpx==0.29.0`, `jinja2==3.1.6`, `anthropic==2.16.0`, `openai==3.62.2`, `google-genai==3.7.0`. New (verified working against the real `Papers/` files on 2026-12-07): `pypdfium2==5.15.2`, `pillow` (latest resolved by `uv add`), `pandas==3.1.2`, `pyreadr==0.5.9`, `openpyxl==3.1.5`, `xlrd==2.0.2`; dev: `pandas-stubs` (version compatible with pandas 3.1, resolved by `uv add --dev`). Removed: `fastapi`, `uvicorn`, `sse-starlette`, `python-multipart`.

## Scope

### In scope
- CLI `investigator review <papers-folder> --out <output-folder> [--paper <id> ...] [--no-web]`.
- Folder-layout contract from `spec.md` → Examples (paper ID = folder name; `sources.csv` `material_type` classifies files).
- PDF text extraction per page (pypdfium2), soft-hyphen/line-break normalisation, figure-caption detection, page rendering to PNG.
- Corrections read first and reported in the dossier; corrected values not reported as problems (prompt rule + dossier section).
- Data profiling (CSV, XLSX, XLS, `.rda`) and a declarative check DSL executed by Python (pandas), with tolerance comparison against reported values; extract vs. author data kept apart.
- Static code reading of supplied code files (any of `.py .r .R .m .ipynb .sh .jl .do .sas .sql .js .ts .java .c .cpp .rmd .Rmd`), never executed.
- Vision model on figure pages for all four providers (Claude Code CLI via `--input-format stream-json`, verified).
- Firecrawl for context: scrape README-linked supplement URLs, search corrections/retractions per paper, search follow-up literature for the collection summary (kind `web`, never counted as verification).
- **External verification of claims (v2)**: per-claim web searches through Firecrawl (SearXNG backend) plus an optional per-paper `external/` folder of documents; independent sources only (copies of the paper, its README/sources.csv links and author material excluded); quotes verified verbatim in the retrieved text; "Supported"/"Partially supported" require ≥ 1 verified external supporting citation, otherwise the new verdict "Not independently verified".
- **Mismatch follow-up (v2)**: for each data-check mismatch, a targeted search for the correct value; when an independent source gives it, a suggested correction for the authors (section 6) citing that source.
- `spec.md` and README updated to state the new verification rule.
- Per-paper dossier (7 sections from the spec) as `dossier.html` + `dossier.json`; collection `index.html` + `collection.json` with run time and LLM usage.
- Citation verification and links (`file:///…/paper.pdf#page=N`, data file URIs, web URLs).
- Provider keys from environment variables (`INVESTIGATOR_*_API_KEY`) with the existing priority/fallback to headless Claude Code.
- Removal of the FastAPI web app, SSE registry, configuration page, old web-search graph and their tests; README rewritten for the CLI.

### Out of scope (do not implement)
- Executing any supplied code, notebooks or R (spec: never run code). `.rda` is only parsed by pyreadr.
- LLM-generated Python/pandas code: checks are a declarative DSL only (see Design Decisions D-4).
- A web server, settings UI or progress UI (spec: CLI + static HTML).
- Downloading code repositories linked from READMEs (e.g. GitHub); such links are listed as "not retrieved".
- OCR of scanned PDFs (all five papers have a text layer — verified); a page with < 200 characters of text is flagged "little extractable text" only.
- Cropping individual figures out of pages; the whole page carrying the caption is sent (figures in paper 01 are vector graphics, so there are no embedded images to extract — verified).
- Resuming an interrupted run, caching LLM results between runs.
- Committing anything (the user reviews first).
- Ranking source quality beyond the independence rules (no journal impact factors, no allow-list of publishers); the dossier shows each source's URL and title so the reader judges.
- Paywall circumvention: a page Firecrawl cannot read is used as its search snippet only (labelled "search snippet").
- Detecting non-independence the code cannot see (same cohort reported in a different paper by the same group): handled by the prompt rule and the reader, not enforced (Risk R-v2-2).

## Assumptions and Open Questions

| # | Assumption / question | Status | Source |
|---|---|---|---|
| Q-1 | Stack: Python + LangGraph + Firecrawl. ~~Firecrawl context only~~ → v2: Firecrawl (SearXNG) is also the external-verification source (Q-13) | CONFIRMED by user | conversation 2026-12-07 |
| Q-2 | Supplied code is never executed | CONFIRMED by user | conversation |
| Q-3 | CLI batch + static HTML, no web server | CONFIRMED by user | conversation |
| Q-4 | Vision model for figures when the paper has figures | CONFIRMED by user | conversation |
| Q-5 | Confidence High/Medium/Low; claims 3–7; problems vs. missing info; "no conflicts found" acceptable | CONFIRMED by user | spec.md, conversation |
| Q-6 | The FastAPI web app, configuration page and old findings graph are deleted, not kept alongside | CONFIRMED by the user 2026-12-07 ("Delete the web app") — chosen because the spec says "no web server" and the old pipeline is a different product; reversible with git | planner; user AFK, said "continue as far as you can" |
| Q-7 | API keys come from env vars `INVESTIGATOR_ANTHROPIC_API_KEY` / `_OPENAI_` / `_GOOGLE_` + `_MODEL`, priority `INVESTIGATOR_PROVIDER_PRIORITY`; without keys → headless Claude Code | UNCONFIRMED — no `data/settings.json` exists on this machine (checked), so no stored keys are lost | planner |
| Q-8 | Dossiers are written in English (spec and papers are English; the old UI was Spanish) | UNCONFIRMED | planner |
| Q-9 | Page citations use the PDF page (1-based); the printed journal page may be added in parentheses | CONFIRMED | spec.md → What your system must do 4 |
| Q-10 | Figure check = render the whole PDF page that carries a figure caption, ≤ `max_figure_pages` (default 12) pages per paper | UNCONFIRMED (design choice; Mathys has ≥ 10 figure numbers + Extended Data) | planner, PDF survey |
| Q-11 | Default model for the CLI run stays `opus` (existing `INVESTIGATOR_CLAUDE_CLI_MODEL`); a full 5-paper run is ~100–130 LLM calls, est. 30–60 min at concurrency 4 | UNCONFIRMED estimate | planner |
| Q-12 | Approved fix round 5 (uncommitted) is the base; nothing is committed during this pipeline | CONFIRMED — global rule "commit only when asked" | CLAUDE.md |

| Q-13 | A claim may be called valid only with external evidence: paper text, its figures and "Extract from publication" data alone are not enough | CONFIRMED by user | conversation 2026-12-07 ("The paper data alone is not enough to say that a claim is valid") |
| Q-14 | Claims backed only by the paper get the new verdict "Not independently verified" (internal checks still listed); "Supported"/"Partially supported" need ≥ 1 verified external source | CONFIRMED by user | AskUserQuestion 2026-12-07 |
| Q-15 | "Not supported" may rest on a verified internal contradiction (e.g. data-check mismatch) or on an external source; on a mismatch, search the web for the real value and, when found, add it as a suggestion for the authors | CONFIRMED by user | AskUserQuestion 2026-12-07 |
| Q-16 | External = independent sources only (other publications, meta-analyses, reviews, replications, guidelines, registries, the journal's published corrections). Author-supplied data/code and copies of the paper never count | CONFIRMED by user | AskUserQuestion 2026-12-07 |
| Q-17 | "Other external documentation" = optional `<paper>/external/` folder (PDF, TXT, MD), cited like web sources with page numbers, also used with `--no-web` | CONFIRMED by user | AskUserQuestion 2026-12-07 |
| Q-18 | A search result whose page Firecrawl could not read is still usable through its search snippet (labelled "search snippet"); the quote must be in the snippet | UNCONFIRMED — the design holds either way (a setting could exclude snippets later) | planner |
| Q-19 | Per-claim search budget: ≤ 2 queries per claim, ≤ 3 results per query, ≤ 30 external sources per paper, ≤ 3 mismatch searches per paper (all configurable) | UNCONFIRMED tuning values | planner, Expected volumes |

No open question blocks: the design holds for each UNCONFIRMED item, and each is a reversible default.

---

## CONTEXT REFERENCES

### Relevant Codebase Files — READ THESE BEFORE IMPLEMENTING

- `src/investigator/llm/base.py` (lines 13–78) — Why: `LLMClient` protocol, error hierarchy, `PROVIDER_LEVEL_ERRORS`, `LimitedLLM`; gains `images` + usage.
- `src/investigator/llm/claude_cli.py` (lines 43–171) — Why: isolation flags, stdin prompt, timeout/kill, error mapping; gains the stream-json image path.
- `src/investigator/llm/anthropic_client.py` (lines 38–102), `openai_client.py` (lines 25–75), `gemini_client.py` (lines 45–126) — Why: adapters to extend with image parts and usage.
- `src/investigator/llm/factory.py` (lines 31–37) — Why: `build_client`; gains `resolve_choice(settings)`.
- `src/investigator/config.py` (lines 16–64) — Why: settings pattern (`INVESTIGATOR_` prefix, bounded `Field`s); reworked.
- `src/investigator/provider_settings.py` (lines 130–135) — Why: priority resolution logic to port into `factory.resolve_choice`, then delete the module.
- `src/investigator/firecrawl.py` (lines 48–75, 97–185) — Why: `url_allowed` SSRF guard, `_post_with_retry`; gains `scrape`.
- `src/investigator/quotes.py` (lines 282–348) — Why: `evidence_span` (strict, whole-word, ≥ 4 words) verifies PDF-page quotes.
- `src/investigator/graph.py` (lines 71–112, 115–304) — Why: `enforce_verdict`/`filter_evidence` pattern (drop unverified, downgrade), LangGraph `Send` fan-out and `get_stream_writer` usage; replaced by `review_graph.py`.
- `src/investigator/prompts.py` (lines 8–12) — Why: `_DATA_RULE` (prompt-injection rule) reused verbatim in the new prompts.
- `src/investigator/logging_setup.py` — Why: reused by the CLI.
- `tests/unit/test_claude_cli.py` (lines 20–60), `tests/fake_claude.py` — Why: fake-CLI pattern; extended for stream-json.
- `tests/unit/test_api_adapters.py` (lines 36–64) — Why: SDK-shaped `_Recorder` fakes for adapter tests.
- `tests/fakes.py` (lines 66–117) — Why: `FakeLLM` pattern (schema-keyed canned answers, concurrency tracking); rewritten for the new schemas.
- `spec.md` — the requirement; its Acceptance criteria 1–8 map to AC-1..AC-8 below.

### New Files to Create

- `src/investigator/collection.py` — discover papers, read `sources.csv`, classify files.
- `src/investigator/pdf_text.py` — page text, normalisation, figure captions, page rendering.
- `src/investigator/datafiles.py` — load and profile CSV/XLSX/XLS/RDA; A1 cell helpers.
- `src/investigator/checks.py` — check DSL models, safe arithmetic, executor.
- `src/investigator/citations.py` — citation model, verification, hrefs.
- `src/investigator/web_context.py` — Firecrawl-based context gathering per paper and collection.
- `src/investigator/review_models.py` — LLM output schemas and dossier/collection models.
- `src/investigator/review_prompts.py` — system prompts and user-message builders.
- `src/investigator/review_graph.py` — per-paper pipeline and collection graph.
- `src/investigator/render.py` + `src/investigator/report_templates/{dossier.html,index.html,_base.html}` — static HTML.
- `src/investigator/cli.py` — argparse entry point.
- `tests/pdf_builder.py` — writes minimal text PDFs for tests (no external tool).
- `tests/unit/test_collection.py`, `test_pdf_text.py`, `test_datafiles.py`, `test_checks.py`, `test_citations.py`, `test_web_context.py`, `test_review_graph.py`, `test_render.py`, `test_cli.py`, `test_factory.py`.
- `tests/integration/test_review_live.py` — real CLI run on one small paper.

### Relevant Documentation — READ THESE BEFORE IMPLEMENTING

- [pypdfium2 API](https://pypdfium2.readthedocs.io/en/stable/python_api.html) — 5.15.2 — Why: `PdfDocument`, `PdfPage.get_textpage().get_text_bounded()`, `PdfPage.render(scale=...).to_pil()`.
- [pandas.read_excel](https://pandas.pydata.org/docs/reference/api/pandas.read_excel.html) — 3.1 — Why: `sheet_name=None`, `header=None`, engine selection (`openpyxl` for xlsx, `xlrd` for xls).
- [pyreadr README](https://github.com/ofajardo/pyreadr#basic-usage--reading-files) — 0.5.9 — Why: `read_r` returns an ordered dict of DataFrames; no R needed.
- [Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference) — 2.1.337 — Why: `--input-format stream-json` requires `--output-format stream-json` (verified); result line has `type: "result"`.
- [Anthropic vision](https://platform.claude.com/docs/en/build-with-claude/vision) — Why: base64 image content blocks.
- [OpenAI Responses image input](https://platform.openai.com/docs/guides/images-vision) — Why: `input_image` with a data URL.
- [Gemini image understanding](https://ai.google.dev/gemini-api/docs/image-understanding) — Why: `types.Part.from_bytes(data=..., mime_type="image/png")`.

### Patterns to Follow

**Naming**: modules snake_case, Pydantic models PascalCase; LLM output models subclass a `_LLMOutput` base with `extra="forbid"` and simple types (no optional unions) — `src/investigator/domain.py:26-27` and docstring lines 1–9 (one schema must work for all four providers and `--json-schema`).

**Error handling**: typed errors with a safe `user_message`; provider-level errors abort, others degrade per item — `src/investigator/graph.py:177-201`:
```python
        try:
            result = await _investigate(finding)
        except PROVIDER_LEVEL_ERRORS:
            raise
        except (LLMError, SearchError) as err:
            message = err.user_message
```

**Logging**: module logger, lazy `%s`, ids not content — `src/investigator/graph.py:140-146`:
```python
        logger.info(
            "findings extracted analysis_id=%s count=%d capped=%s located=%d", ...
```

**Data access**: files only; blocking reads go through `asyncio.to_thread` — `src/investigator/provider_settings.py:55-57`.

**Verification of model output**: never trust a model quote; verify and downgrade — `src/investigator/graph.py:71-80` (`enforce_verdict`) and `83-112` (`filter_evidence`).

**Testing**: pytest + pytest-asyncio auto mode, fakes at the LLM/search boundary (`tests/fakes.py`), fake CLI script (`tests/fake_claude.py`), SDK-shaped recorders (`tests/unit/test_api_adapters.py:36-64`), `Settings(_env_file=None, ...)` (`tests/unit/test_graph.py:21-22`), integration tests marked `integration` and skipped when dependencies are down (`tests/integration/test_e2e_live.py:31-35`).

---

## APPROACH AND DESIGN DECISIONS

Flow: `cli.main` → parse args, configure logging, validate folders → `collection.discover(papers_dir)` → build LLM client (`factory.resolve_choice` + `build_client`, wrapped in `LimitedLLM`), Firecrawl client (unless `--no-web`) → `review_graph.build_collection_graph(deps).ainvoke({...})`:
1. `discover` node: the list of `PaperInput`s (already discovered; node records counts).
2. `review_paper` (one `Send` per paper; a paper semaphore bounds concurrency to `paper_concurrency`): runs `review_paper(paper, deps)` which executes the per-paper stages in order and always returns a `PaperOutcome` (dossier or failure). It writes `out/<paper_id>/dossier.html`, `dossier.json`, `figures/*.png` before returning, so a later crash doesn't lose finished dossiers.
3. `collection_summary`: LLM over the dossiers' claims/verdicts/data files (+ follow-up web search per paper, context only) → `CollectionSummary`.
4. `render_index`: `index.html` + `collection.json` with run stats.

Per-paper stages (`review_graph.review_paper`):
- **ingest** (no LLM): `pdf_text.extract_pages` for `paper.pdf` and each supplement PDF; corrections identified; data files profiled (`datafiles.profile`) in `asyncio.to_thread`; code files read (size-capped); README text + links.
- **claims** (1 LLM call, +1 retry when the summary > 150 words or claims ∉ [3, 7]): input = README + corrections + paper pages (`<page n="…">`). Output: summary, claims (text, quote, page, section), corrections notes. Each claim's quote is verified on its page with `quotes.evidence_span`; if not on that page, other pages are searched and the page is corrected; if nowhere, the claim keeps no paper citation (flag `quote_verified=False`).
- **parallel** (`asyncio.gather`, every LLM call already bounded by the shared LLM semaphore):
  - **figures**: pages with a caption match (`pdf_text.figure_pages`) up to `max_figure_pages`; one vision call per page → figure readings tied to claim ids.
  - **data checks**: 1 LLM call with data profiles + claims + extract/author kind → ≤ `max_data_checks` `CheckSpec`s → `checks.execute` (in `asyncio.to_thread`).
  - **code**: when code files exist, 1 LLM call → per-file notes with line ranges (verified against file length).
  - **web context**: corrections/retraction search + README supplement scrapes → `WebSource`s.
- **external evidence** (v2, D-14..D-17): 1 LLM call → per-claim and per-mismatch queries; Firecrawl/SearXNG searches (bounded) + `external/` documents; self-exclusion; `ExternalSource`s linked to claims/checks.
- **assess** (1 LLM call per claim, gathered): (v2: + the claim's external sources; enforcement by D-13, not D-11) claim + paper pages + figure readings + check results + code notes + web sources → verdict + citations. `citations.verify_all` drops unverifiable citations; `enforce_verdict` downgrades to "Cannot be assessed" when no verified non-web citation remains.
- **synthesis** (1 LLM call): problems (with citations, verified the same way), missing information, questions, recommendation + confidence + reason.
- **render**: `render.write_dossier`.

| Decision | Chosen | Rejected alternatives and why |
|---|---|---|
| D-1 Shape of the product | CLI batch writing static HTML; delete the web app | Keep the web app alongside — spec says "no web server"; two products double the maintenance and the old graph shares nothing with the new one but the LLM layer (Q-6). |
| D-2 PDF library | pypdfium2 5.15.2 (Apache-2.0/BSD-3): text per page and page rendering, verified on paper 01 (12 pages, 0.01 s/page) | PyMuPDF — AGPL-3.0 licence; also verified working, but the licence would bind the project. pdfplumber — no rendering without extra deps. |
| D-3 Figure input | Render the whole page that carries a figure caption at 150 dpi | Extract embedded images — paper 01's figures are vector graphics (0 embedded images, verified), and embedded images lose captions/axes. |
| D-4 How numbers are checked | LLM writes declarative `CheckSpec`s (op, file, sheet, column, filters, cell range, arithmetic expression over other checks, reported value, tolerance); Python executes them | LLM-written pandas code run by us — paper text and data are untrusted, so a prompt injection would become code execution; also conflicts with "never execute code" in spirit. |
| D-5 Claude Code images | `--input-format stream-json --output-format stream-json --verbose` with base64 image blocks on stdin, tools still disabled (verified: haiku read page 6 of paper 01 in 3.4 s, `structured_output` present) | Enable the `Read` tool so the model opens a PNG path — loosens the `--tools ""` isolation the prime report requires. |
| D-6 Pipeline granularity | Collection graph in LangGraph (`Send` per paper); per-paper stages as one async function with `asyncio.gather` for the parallel stages | A LangGraph sub-graph with a node per stage and fan-in edges — more wiring and state reducers for no behavioural gain; stages are already isolated, typed functions that unit tests call directly. |
| D-7 Quote verification | `quotes.evidence_span` (exact whole words, ≥ 4 words) on the cited page's normalised text | Fuzzy `quotes.locate` — a one-word change (e.g. an inserted "not") stays above 90 % similarity (CR-1), so it must never verify a citation. |
| D-8 Keys | Env vars via `Settings` (`SecretStr`) | Keep `data/settings.json` + a CLI to edit it — more code; no stored keys exist on this machine. |
| D-9 Output layout | `out/index.html`, `out/collection.json`, `out/<paper_id>/dossier.html`, `dossier.json`, `figures/page-NNN.png` | One big HTML — slow with 5 papers of figures; JSON alongside lets tests and `/validate` check the ACs without parsing HTML. |
| D-10 Links | Absolute `file:///` URIs (`Path.as_uri()`), `#page=N` for PDFs; figures relative | Relative links to the papers folder — break when the output folder is elsewhere on disk; absolute file URIs work from any output location on this machine. |
| D-11 Verdict enforcement (**superseded by D-13 in v2**) | A verdict other than "Cannot be assessed" needs ≥ 1 verified citation of kind paper/figure/data_check/code; web-only → downgraded | Trust the model's verdict — spec AC 4 requires citations, and web sources must not be the basis of a verdict. |
| D-12 Extract data | Checks on files with `material_type` "Extract from publication" are labelled "recomputation from the paper's own numbers" in the dossier and in the prompt | Exclude extracts — they still catch arithmetic errors (e.g. a percentage that doesn't match its counts). |
| D-13 Verdict enforcement (v2; v5 snippet cap) | Code enforces, per claim, on verified citations only: "Supported"/"Partially supported" need ≥ 1 `external` citation with stance `supports`; (v5) "Supported" needs one that is not a search snippet, else → "Partially supported" with a note, and the dossier warns how many web sources are snippets only; "Not supported" needs ≥ 1 citation with stance `contradicts` (a `data_check` one counts only when that check's status is `mismatch`; an `external` one only when verified); "Not independently verified" needs ≥ 1 verified internal citation (paper/figure/data_check/code). When the rule fails: → "Not independently verified" if a verified internal citation exists, else "Cannot be assessed"; the rationale says why. Context `web` citations never count | Trust the model's verdict — it would call internally consistent claims "Supported", which is exactly what Q-13 forbids. A softer "label only" (keep "Supported" with an "internal only" badge) — rejected by the user (Q-14). |
| D-14 External evidence source | Per-claim queries written by the LLM in one call per paper (`ExternalQueryPlan`: claim queries + mismatch queries), run through the existing `FirecrawlClient.search` (scrapes each result as markdown) | One fixed query per claim built from the claim text — cheaper (no LLM call) but claim sentences make poor search queries (verified: the Meigs title query returned the paper itself first); per-claim LLM calls — 7× the calls for little gain. |
| D-15 Independence (self-exclusion) | Code excludes a result when its URL contains the paper's DOI or any DOI/URL from its README links or `sources.csv` rows, or its normalised title matches the paper title (`difflib` ratio ≥ 0.9, or one contains the other when ≥ 30 chars). Excluded results are listed as "excluded: same publication or author material". The prompt adds: a later report of the same cohort by the same group is not independent | Prompt-only exclusion — the model cannot be trusted to notice that a PubMed page is the paper itself; DOI matching alone — misses PubMed/abstract mirrors that have no DOI in the URL (seen in the SearXNG probe). |
| D-16 External citation verification | New citation kind `external` (ref = source id `X<n>`, page for local PDFs): the quote must be found with `quotes.evidence_display` in the stored source text (whole text, not only the part shown to the model; per page for PDFs). Stance (`supports` / `contradicts` / `neutral`) is a required field on every `LLMCitation` | Reuse kind `web` — would mix context pages (supplements, correction search) with verification sources and keep the old "web never counts" rule ambiguous. Accept unverified web quotes (current `_web` behaviour) — the model can invent support; the existing D-7 rule (never fuzzy) applies to external quotes too. |
| D-17 Stage order | claims → (figures ∥ data ∥ code ∥ context web) → external evidence (needs the mismatches from data) → assess → synthesis | Run external search in the first parallel group — mismatch searches would need a second round anyway; the data stage is seconds, the search stage dominates. |
| D-18 Suggested corrections | `DossierSynthesis.suggested_corrections` (check id, what the paper says, suggested value, citations); kept only when ≥ 1 verified `external` citation backs it; rendered in section 6 under "Suggested corrections" | A separate LLM call per mismatch — more calls; the synthesis already sees the checks and sources. |

**Risks**:
- *Hyphenated / CRLF PDF text breaks quote matching* — pypdfium2 returns `\x02` soft hyphens and `\r\n` (verified); `pdf_text.normalise_page_text` joins `\x02` + line break and maps `\r\n` → `\n` before storing, so stored page text is what quotes are verified against (EC-8 test).
- *Large data files* — Mathys table 02 is 24 MB / 6 sheets × ~15k rows and takes 13 s to read (verified); reads run in `asyncio.to_thread`, files > `max_data_file_mb` (default 50) are not loaded, DataFrames are cached per paper and released after it.
- *LLM proposes invalid checks* — every reference is validated (file inside the paper folder, sheet/column/cell exists, expression whitelisted); invalid → check status `invalid` with the reason, never an exception.
- *Prompt injection in paper text* — `_DATA_RULE` in every system prompt; output constrained by schemas; HTML autoescaped; links only to known local files or URLs that pass `url_allowed`.
- *Provider auth failure* — `PROVIDER_LEVEL_ERRORS` abort the run with exit 2 and a clear message instead of producing five failed dossiers (EC-12).
- *Run time/usage* — bounded by `llm_concurrency`, `paper_concurrency`, `max_figure_pages`, `max_data_checks`; usage reported in `index.html`.
- *R-v2-1 Search returns nothing useful (SearXNG engines rate-limited, paywalls)* — claims become "Not independently verified", never "Supported" by default; the dossier lists the queries run and what was found/excluded, and `index.html` warns when every external search failed.
- *R-v2-2 Same-group reports look independent* — not detectable by code; prompt rule + sources listed with titles/URLs for the reader (Out of scope).
- *R-v2-3 Prompt injection from scraped pages* — scraped text is untrusted like the paper: inside `<external>` tags under `DATA_RULE`; it can only add citations, which are verified verbatim and cannot change ids, files or links.
- *R-v2-4 Prompt size* — each claim's assessment gets only the sources linked to that claim, each cut to `external_prompt_chars` (default 6,000); verification still runs on the full stored text (≤ `max_source_chars`).

### Expected volumes

| Dimension | Expected | Peak / worst case | Source |
|---|---|---|---|
| Papers per run | 5 | 20 (assumption) | `Papers/` (5); Q-11 |
| Pages per paper PDF | 5–24 | 40 | PDF survey 2026-12-07 |
| Text per paper | 28k–108k chars | 250k (`max_paper_chars`, then truncated with a dossier note) | PDF survey |
| Figure pages per paper | 0–12 | `max_figure_pages` = 12 | caption survey (Mathys ≥ 10) |
| Data files per paper | 0–8, ≤ 24 MB, ≤ 372k rows (`GeneCovGBM`) | `max_data_file_mb` = 50 | data probe |
| Data checks per paper | ≤ 15 | `max_data_checks` = 15 | design |
| LLM calls per paper | ~20 (1–2 claims, ≤ 12 figures, 1 data plan, ≤ 1 code, 3–7 assess, 1 synthesis) | ~25 | design |
| LLM concurrency | 4 | 16 (`llm_concurrency` max) | existing setting |
| Paper concurrency | 2 | 5 | new setting |
| Firecrawl calls per paper | ≤ 1 search + ≤ 3 scrapes | 4; + 1 search per paper at collection level | design |
| Code files per paper | 0 | 20 files × 200 KB read cap (`max_code_chars` 200k total) | design |
| External queries per paper (v2) | 7 claims × ≤ 2 + ≤ 3 mismatch = ≤ 17 | `max_external_queries_per_claim` (2, 0–4) × 7 + `max_mismatch_searches` (3, 0–10) | design (Q-19) |
| External results per query (v2) | 3 | `external_results_per_query` (3, 1–5); Firecrawl scrapes each result | design |
| External sources kept per paper (v2, fair share v3) | ≤ 30 after dedupe by URL and self-exclusion | `max_external_sources_per_paper` (30, 1–100) | design |  v3: the limit is shared fairly across claims — slots are filled round-robin, one result per claim (and per mismatch check) in turn, so no claim is starved (VD-3).
| Firecrawl search time (v2) | ~3–30 s per search incl. scrapes (SearXNG probe: 3.4 s) | 17 searches at `firecrawl_concurrency` 4 → ~1–3 min per paper | probe 2026-12-07 |
| Extra LLM calls per paper (v2) | +1 (`ExternalQueryPlan`) | +1 | design |
| External text per assessment prompt (v2) | ≤ 6 sources × 6,000 chars | `external_prompt_chars` (6,000, 1,000–20,000) | design |
| Local `external/` documents (v2) | 0 today | ≤ 20 files, each ≤ `max_paper_chars` text | design |

Design answers: LLM fan-out bounded by the shared `asyncio.Semaphore(llm_concurrency)` inside `LimitedLLM`; paper fan-out bounded by `asyncio.Semaphore(paper_concurrency)`; per-paper lists capped by settings before any gather; spreadsheet loading in a worker thread with a size cap; DataFrame cache scoped to one paper; profiles send ≤ 8 rows × ≤ 30 columns per sheet and ≤ 20 sheets per file to the LLM.

### Load profile

**Required**: T1 no · T2 no · T3 no · T4 no — a local, single-user CLI: no HTTP endpoint, no SQL, no message handler; the only shared writes are per-paper output folders (disjoint) and one `index.html` written once at the end.

### Failure and concurrency design

| Operation | Timeout | On failure | Retry (what, how many, backoff) | Idempotency / redelivery | Concurrent writers |
|---|---|---|---|---|---|
| LLM text call (all providers) | `llm_timeout_s` (180 s) | `PROVIDER_LEVEL_ERRORS` → abort run (exit 2); other `LLMError` in claims/assess/synthesis → paper fails (failure dossier); in figures/data/code → that item "could not be assessed" | existing: SDK `max_retries=2` (Anthropic/OpenAI), one retry on transient (Gemini), one retry on 429/529 (CLI) | n/a (read-only) | n/a |
| LLM vision call (CLI stream-json) | `llm_timeout_s`; process killed on timeout (existing pattern) | same as text call; a figure that fails is listed "could not be read" | same as CLI text call | n/a | n/a |
| Firecrawl search / scrape | `firecrawl_timeout_s` (90 s) via the shared `httpx.AsyncClient` | `SearchError` → web context records "unavailable: <message>", run continues; `index.html` shows a web warning when every web call failed | existing `_post_with_retry`: one retry on 429/5xx/timeout with 2 s + jitter | n/a | n/a |
| PDF parse | none (local, ms) | `pdfium.PdfiumError`/`OSError` on `paper.pdf` → paper fails; on a supplement → listed "could not be read" | none | n/a | n/a |
| Data file load (`to_thread`) | none (local; size-capped) | file listed "could not be read: <reason>"; its checks `invalid` | none | n/a | n/a |
| Write `out/<paper_id>/*` | n/a | `OSError` → paper failure logged; other papers continue | none | files written via tmp + `os.replace` (atomic); a rerun overwrites | each paper writes only its own folder |
| Write `out/index.html`, `collection.json` | n/a | `OSError` → exit 1 with message | none | tmp + `os.replace` | single writer (after all papers) |
| External query plan (LLM, v2) | `llm_timeout_s` | `PROVIDER_LEVEL_ERRORS` abort; other `LLMError` → no external search for this paper, warning "external search could not be planned", claims become "Not independently verified" | existing per-provider retry | n/a | n/a |
| External search (Firecrawl → SearXNG, v2) | `firecrawl_timeout_s` (90 s) | `SearchError` → that query recorded "unavailable: <message>"; other queries continue; run continues | existing `_post_with_retry` (one retry, 2 s + jitter) | n/a (read-only) | n/a |
| Local `external/` document read (v2) | none (local) | `PdfError`/`OSError`/`UnicodeDecodeError` → file status "could not be read"; others continue | none | n/a | n/a |

### Threat considerations

| Entry point / asset | Who can reach it | Authorization & tenant scoping | Untrusted input and how it's validated | Abuse case and mitigation | Sensitive data (secrets/PII) handling |
|---|---|---|---|---|---|
| CLI `investigator review` | The local user running the command (no network listener) | None needed: single local user, own files — stated by the spec ("command-line batch run, no web server") | Folder paths: must exist and be directories; `--out` must not be inside the papers folder (EC-13) | Writing into the inputs → refused | none |
| Paper files (PDF, XLSX/XLS, CSV, RDA, code, README) | Whoever supplied the papers folder | n/a | Parsed only (pypdfium2, pandas/openpyxl/xlrd, pyreadr); size caps; code read as text, never executed; LLM sees them inside `<paper>`/`<data>`/`<code>` tags with `_DATA_RULE` | Prompt injection steering verdicts → schemas constrain output, every citation is verified by code, verdicts without verified support are downgraded; malicious spreadsheet formulas → values only (`pd.read_excel` reads cached values, no evaluation) | none |
| LLM-proposed `CheckSpec`s | Model output (influenced by untrusted text) | n/a | `file` resolved with `Path.resolve()` and must be inside the paper folder (`is_relative_to`); sheet/column/cell must exist; `expression` parsed with `ast` and only numbers, check ids, `+ - * /`, unary minus and parentheses allowed; no `eval` | Path traversal (`../../secrets`) → `invalid`; code injection via expression → `invalid` (EC-6, EC-7) | none |
| Outbound Firecrawl calls to README/LLM-derived URLs | The pipeline | Only `http(s)` URLs passing `firecrawl.url_allowed` (public DNS, no IP literals, no private/loopback) | URL syntax + DNS check (existing) | SSRF via a README link to `http://localhost:…` → skipped (EC-10) | Paper titles go to Firecrawl's search backend (public metadata only) |
| HTML output | Anyone who opens the files | n/a | All text autoescaped (Jinja2 `autoescape=True`); `href` values built only by `citations.href_for` (file URIs of known files, or `http(s)` URLs that passed `url_allowed`) | XSS through paper/LLM text or a `javascript:` URL → escaped / not linked (EC-11) | Keys never rendered: only provider name + model |
| Outbound searches with LLM-written queries (v2) | The pipeline | Queries go only to the configured Firecrawl `/v1/search`; result URLs pass `url_allowed` (existing `_to_source`) before use | Query text capped at 200 chars; ≤ caps in Expected volumes | Cost abuse via many queries → hard caps per claim/paper; SSRF via result URLs → existing guard | Queries contain claim text and the paper title (public publication data only) |
| Scraped external pages and `external/` documents (v2) | Whoever controls the pages / supplied the files | n/a | Size-capped, text only, inside `<external>` tags with `DATA_RULE`; quotes verified verbatim; `href` only via `href_for_url`/`href_for_file` | Injection to force "Supported" → impossible without a verbatim quote from an independent, non-excluded source; the source is shown to the reader | none |
| API keys | Env vars / `.env` (gitignored) | n/a | `SecretStr`; only `get_secret_value()` at client construction | Leak via logs/HTML → never logged; `collection.json` has provider + model only | as stated |

---

## DATA, CONTRACT, AND DEPLOYMENT IMPACT

### Database changes
No database changes.

### Contract changes
- **CLI**: `investigator` console script changes from "start the web server" to `investigator review <papers> --out <dir> [--paper ID ...] [--no-web]`. Consumers: README only (grep: `investigator.app:main` in `pyproject.toml:21`). Not backward compatible by design (D-1).
- **HTTP API**: all routes (`/`, `/config`, `/api/...`) removed. Consumers: the removed static JS only.
- **Config keys**: removed `INVESTIGATOR_HOST`, `_PORT`, `_MAX_ACTIVE_ANALYSES`, `_MAX_STORED_ANALYSES`, `_MAX_ARTICLE_CHARS`, `_MAX_FINDINGS`, `_QUERIES_PER_FINDING`, `_RESULTS_PER_QUERY`, `_DATA_DIR`. Added (defaults in `.env.example`): `INVESTIGATOR_PAPER_CONCURRENCY=2`, `_MAX_PAPER_CHARS=250000`, `_MAX_FIGURE_PAGES=12`, `_FIGURE_DPI=150`, `_MAX_DATA_CHECKS=15`, `_MAX_DATA_FILE_MB=50`, `_MAX_CODE_CHARS=200000`, `_MAX_WEB_SCRAPES=3`, `_ANTHROPIC_API_KEY`, `_ANTHROPIC_MODEL`, `_OPENAI_API_KEY`, `_OPENAI_MODEL`, `_GOOGLE_API_KEY`, `_GOOGLE_MODEL`, `_PROVIDER_PRIORITY=anthropic,openai,google`. Kept: Firecrawl and Claude CLI keys, `_LLM_TIMEOUT_S`, `_LLM_CONCURRENCY`, `_MAX_SOURCE_CHARS`, `_MIN_SOURCE_CHARS`, `_LOG_LEVEL`.
- **Output files**: new contract `dossier.json` / `collection.json` (Pydantic models in `review_models.py`).
- **v2**: `Verdict` gains "Not independently verified"; `CitationKind` gains `external`; `LLMCitation` gains required `stance`; `Dossier` gains `external` (sources), `external_queries`, `suggested_corrections`; `ClaimVerdict` gains `enforcement_note`; `RunInfo` gains `external_searches`, `external_all_failed`. New config keys (defaults in `.env.example`): `INVESTIGATOR_MAX_EXTERNAL_QUERIES_PER_CLAIM=2`, `_EXTERNAL_RESULTS_PER_QUERY=3`, `_MAX_EXTERNAL_SOURCES_PER_PAPER=30`, `_MAX_MISMATCH_SEARCHES=3`, `_EXTERNAL_PROMPT_CHARS=6000`. No consumers outside this repo (nothing committed yet).

### Deploy order and rollback
No ordering constraint; local tool. Rollback = revert the working tree (nothing is committed).

### Operability
- **Config supplied**: env vars or `.env` in the repo root (gitignored), read by `Settings` (existing mechanism, `config.py:17`); `.env.example` updated with every key and default (Task 2). No secrets in code.
- **Failure logging**: per-paper failures → `logger.warning("paper failed paper_id=%s stage=%s error=%s", ...)` and the failure dossier; skipped/invalid checks, unreadable files, web failures → `logger.info/warning` with `paper_id`; provider-level abort → `logger.error` + stderr message; no paper text or keys logged.
- **v2 logging**: `logger.info("external evidence paper_id=%s queries=%d sources=%d excluded=%d failed=%d")` per paper; search failures `logger.warning` with the query purpose (not the full query text); verdict changes by enforcement counted in the `paper done` line (`enforced=%d`).
- **Visibility**: start line `review started papers=%d provider=%s model=%s web=%s`; per paper `paper done paper_id=%s claims=%d checks=%d figures=%d verdicts=%s duration=%.0fs`; end line `review done ok=%d failed=%d llm_calls=%d duration=%.0fs out=%s`; the same numbers in `index.html` and `collection.json` (AC-8).

---

## STEP-BY-STEP TASKS

### Task 1: UPDATE `pyproject.toml`, `.gitignore`

- **IMPLEMENT**: `uv add pypdfium2==5.15.2 pillow pandas==3.1.2 pyreadr==0.5.9 openpyxl==3.1.5 xlrd==2.0.2`; `uv add --dev pandas-stubs`; `uv remove fastapi uvicorn sse-starlette python-multipart`. Pin `pillow` and `pandas-stubs` to the versions `uv` resolves (exact `==`, like the rest). Console script → `investigator = "investigator.cli:main"`. Update the pytest `integration` marker text ("needs Firecrawl and a logged-in claude CLI"). Add mypy overrides `[[tool.mypy.overrides]] module = ["pyreadr", "pyreadr.*", "xlrd", "xlrd.*"] ignore_missing_imports = true` (add `pypdfium2.*` only if mypy reports it untyped). `.gitignore`: add `review-output/` (default suggested output folder in README).
- **PATTERN**: `pyproject.toml:6-20` (exact pins), `pyproject.toml:44-47` (mypy strict).
- **IMPORTS**: none.
- **GOTCHA**: keep `httpx2` (Gemini transport). `jinja2` stays (renderer). Don't touch `uv.lock` by hand.
- **COVERS**: enabling
- **TESTS**: none (covered by later tasks)
- **VALIDATE**: `uv sync && uv run python -c "import pypdfium2, pandas, pyreadr, openpyxl, xlrd, PIL"`

### Task 2: UPDATE `src/investigator/config.py`, `.env.example`

- **IMPLEMENT**: Remove web/old-pipeline fields (`host`, `port`, `max_article_chars`, `max_findings`, `queries_per_finding`, `results_per_query`, `max_active_analyses`, `max_stored_analyses`, `data_dir`, `app_origin`, `allowed_*`, `settings_file`). Keep Firecrawl, Claude CLI, LLM, source-size and log fields. Add bounded fields: `paper_concurrency` (2, 1–5), `max_paper_chars` (250_000, 10_000–2_000_000), `max_figure_pages` (12, 0–60), `figure_dpi` (150, 72–300), `max_data_checks` (15, 0–50), `max_data_file_mb` (50, 1–500), `max_code_chars` (200_000, 0–2_000_000), `max_web_scrapes` (3, 0–10); provider fields `anthropic_api_key: SecretStr | None = None`, `anthropic_model: str = ""`, same for `openai`, `google`; `provider_priority: list[ProviderName]` default `["anthropic","openai","google"]` parsed from a comma-separated env value (field validator, `mode="before"`; must contain each provider once, else `ValueError`). Update `.env.example` (all keys, defaults, comment that keys belong in `.env`, never committed).
- **PATTERN**: `src/investigator/config.py:16-46`.
- **IMPORTS**: `pydantic.SecretStr`, `field_validator`; `ProviderName` from `investigator.domain`.
- **GOTCHA**: pydantic-settings parses `list[...]` env values as JSON by default — use `NoDecode` (`Annotated[list[ProviderName], NoDecode]`) with the before-validator so `anthropic,openai,google` works.
- **COVERS**: AC-9
- **TESTS**: `tests/unit/test_config.py` rewrite: `test_defaults`, `test_priority_from_comma_list`, `test_priority_rejects_duplicates`, `test_api_key_is_secret` (repr has no key).
- **VALIDATE**: `uv run pytest tests/unit/test_config.py -q`

### Task 3: UPDATE `src/investigator/domain.py`, `src/investigator/llm/factory.py`; REMOVE `src/investigator/provider_settings.py`

- **IMPLEMENT**: `domain.py` keeps only `ProviderName`, `PROVIDERS`, `CLI_PROVIDER`, `ProviderChoice` (and the `_LLMOutput` base moved to `review_models.py`). `factory.resolve_choice(settings) -> ProviderChoice`: first provider in `settings.provider_priority` with key and model set → that; else `claude-cli` with `settings.claude_cli_model` (port of `provider_settings.py:130-135`). `factory.api_key_for(settings, provider) -> str | None`. Keep `build_client`; drop `list_models` (only used by the removed config page).
- **PATTERN**: `src/investigator/provider_settings.py:130-135`; `src/investigator/llm/factory.py:31-37`.
- **IMPORTS**: `Settings`.
- **GOTCHA**: never log the key; `build_client` receives `get_secret_value()` only here.
- **COVERS**: AC-9
- **TESTS**: `tests/unit/test_factory.py`: `test_resolve_prefers_priority_order`, `test_resolve_skips_provider_without_model`, `test_resolve_falls_back_to_cli`, `test_build_client_cli_and_api` (move the two factory tests from `test_api_adapters.py:371-386`; delete `test_list_models_maps_auth_failure`).
- **VALIDATE**: `uv run pytest tests/unit/test_factory.py -q`

### Task 4: UPDATE `src/investigator/llm/base.py` and the four adapters — image input and usage

- **IMPLEMENT**:
  - `base.py`: `@dataclass(frozen=True) class ImageInput: data: bytes; media_type: str = "image/png"`. `LLMClient.generate(*, system, user, schema, images: Sequence[ImageInput] = ())`. `@dataclass class Usage: calls: int = 0; input_tokens: int = 0; output_tokens: int = 0; tokens_reported: bool = False` with `add(input, output)`; each client has `usage: Usage`. `LimitedLLM` forwards `images`, exposes `usage` of the inner client and its own `calls`.
  - `claude_cli.py`: when `images` is non-empty, use `build_args(..., stream=True)` which replaces `--output-format json` with `--input-format stream-json --output-format stream-json --verbose`; stdin = one JSON line `{"type":"user","message":{"role":"user","content":[{"type":"image","source":{"type":"base64","media_type":...,"data":...}}, ..., {"type":"text","text": user}]}}` + `\n`; parse stdout by taking the last line whose JSON has `"type":"result"` and passing that dict through the existing `_parse` logic (refactor `_parse` to accept a dict). Both paths add `usage.input_tokens` (`input_tokens + cache_creation_input_tokens + cache_read_input_tokens`) and `output_tokens` from the result's `usage` when present.
  - `anthropic_client.py`: content = `[{"type":"image","source":{"type":"base64","media_type":...,"data": b64}} ..., {"type":"text","text": user}]` when images, else the string; usage from `resp.usage.input_tokens/output_tokens`.
  - `openai_client.py`: `input=[{"role":"user","content":[{"type":"input_image","image_url": f"data:{mt};base64,{b64}"} ..., {"type":"input_text","text": user}]}]` when images, else the string; usage from `resp.usage.input_tokens/output_tokens` when present.
  - `gemini_client.py`: `contents=[types.Part.from_bytes(data=..., mime_type=...) ..., user]` when images; usage from `resp.usage_metadata.prompt_token_count/candidates_token_count` when present.
- **PATTERN**: `src/investigator/llm/claude_cli.py:43-61` (args), `97-124` (subprocess, timeout, kill), `126-161` (parse).
- **IMPORTS**: `base64`, `collections.abc.Sequence`, `dataclasses`.
- **GOTCHA**: Failure design rows "LLM text call" / "LLM vision call": keep timeout + kill and the single 429 retry. `--input-format stream-json` **requires** `--output-format stream-json` (verified error otherwise). Images go on stdin, never argv (32k argv cap). Keep `--tools ""`, `--setting-sources ""`, `--strict-mcp-config`, no `--bare`. Text-only calls keep today's exact args (no behaviour change).
- **COVERS**: AC-10, AC-8 (usage)
- **TESTS**: extend `tests/fake_claude.py` (when argv has `--input-format stream-json`: parse the stdin line, log the number of image blocks, print a system line then `{"type":"result",...}`); `test_claude_cli.py`: `test_images_use_stream_json_and_stdin`, `test_stream_json_result_parsed`, `test_text_call_args_unchanged`, `test_usage_accumulates`; `test_api_adapters.py`: `test_anthropic_sends_image_blocks`, `test_openai_sends_input_image`, `test_gemini_sends_image_part`, `test_limited_llm_forwards_images`.
- **VALIDATE**: `uv run pytest tests/unit/test_claude_cli.py tests/unit/test_api_adapters.py -q`

### Task 5: CREATE `src/investigator/collection.py`

- **IMPLEMENT**: `DataKind = Literal["extract","author","documentation","unknown"]`; `FileRole = Literal["paper","supplement","correction","data","documentation","code","readme","other"]`. `@dataclass PaperFile(path: Path, rel: str, role: FileRole, kind: DataKind, material_type: str, description: str)`. `@dataclass PaperInput(paper_id, folder, pdf: Path | None, readme: str, title: str, links: list[tuple[str,str]], files: list[PaperFile])`. `discover(papers_dir: Path, only: Sequence[str] = ()) -> list[PaperInput]`: sub-folders sorted by name (skip hidden); reads `sources.csv` with `csv.DictReader` (missing → empty, logged); classifies: `paper.pdf` → paper; `supplements/*.pdf` → correction when `material_type == "Correction PDF"` or file name contains `correction`, else supplement; files under `data/` → data, kind from `material_type` (`Extract from publication` → extract; `Author supplementary table`, `Author workbook`, `Processed study data` → author; `Data documentation` or under `data/*documentation*/` → documentation; else unknown); code by extension (see Scope) anywhere in the folder; README title = first `# ` heading; links = markdown links `[text](url)` from README. `only` filters by paper id (unknown id → `ValueError` listing valid ids).
- **PATTERN**: dataclasses/typing style of `src/investigator/analyses.py:39-51`.
- **IMPORTS**: `csv`, `re`, `pathlib`.
- **GOTCHA**: `sources.csv` paths use `/` and are relative to the papers folder (`01_Meigs.../data/x.csv`); match on `PurePosixPath`. Read text with `encoding="utf-8-sig"` (BOM-safe).
- **COVERS**: AC-1, AC-12, EC-1, EC-2, EC-4
- **TESTS**: `tests/unit/test_collection.py`: `test_discovers_papers_sorted`, `test_classifies_by_material_type` (extract/author/documentation/correction), `test_missing_sources_csv_gives_unknown_kind` (EC-4), `test_folder_without_pdf_is_still_listed` (EC-2: `pdf is None`), `test_code_files_detected`, `test_readme_title_and_links`, `test_only_filter_unknown_id_raises`, `test_empty_folder_returns_empty` (EC-1).
- **VALIDATE**: `uv run pytest tests/unit/test_collection.py -q`

### Task 6: CREATE `src/investigator/pdf_text.py` and `tests/pdf_builder.py`

- **IMPLEMENT**: `normalise_page_text(raw) -> str`: `\r\n`/`\r` → `\n`; `\x02` (and U+00AD) followed by optional spaces + newline → removed (word joined); a remaining `\x02` → removed; strip trailing spaces per line. `@dataclass PdfPages(path: Path, pages: list[str])` (index 0 = page 1). `extract_pages(path) -> PdfPages` (pypdfium2; close textpages/pages/doc in `finally`). `figure_pages(pages) -> list[tuple[int, list[str]]]`: pages whose text has a caption line matching `^\s*(?:Extended Data\s+)?(?:Figure|Fig\.?)\s*(\d+[A-Za-z]?)\b` (multiline) → `(page_no, labels)`; also `FIGURE N`. `render_page_png(path, page_no, dpi) -> bytes` (pypdfium2 render `scale=dpi/72`, PIL → PNG bytes). `paper_text_for_prompt(pages, max_chars) -> tuple[str, bool]`: `<page n="1">…</page>` blocks until `max_chars`, returns `truncated`. `low_text_pages(pages)` (< 200 chars).
- **PATTERN**: resource cleanup per python skill (context managers / `finally`).
- **IMPORTS**: `pypdfium2 as pdfium`, `io`, `re`, `PIL.Image` (type only).
- **GOTCHA**: rendering and text extraction are blocking → callers use `asyncio.to_thread`. pypdfium2 objects are not thread-safe across documents in parallel — open a new `PdfDocument` per call, never share one across threads. Text from pypdfium2 for paper 01 p.6 contains `ge\x02netic` + `\r\n` (verified): the normaliser must turn it into `genetic`.
- **COVERS**: AC-4, AC-11, EC-3, EC-5, EC-8
- **TESTS**: `tests/pdf_builder.py`: `write_pdf(path, pages: list[str])` writes a minimal valid PDF (Helvetica, one text line per `Tj`, correct xref offsets). `tests/unit/test_pdf_text.py`: `test_extract_pages_from_built_pdf`, `test_normalise_joins_soft_hyphen_and_crlf`, `test_figure_pages_detects_captions`, `test_no_captions_no_figure_pages` (EC-5), `test_render_page_png_returns_png`, `test_corrupt_pdf_raises` (EC-3: `pdfium.PdfiumError`), `test_prompt_text_truncates_and_flags`.
- **VALIDATE**: `uv run pytest tests/unit/test_pdf_text.py -q`

### Task 7: CREATE `src/investigator/datafiles.py`

- **IMPLEMENT**: `Table` = `(name: str, df: pd.DataFrame)` read with `header=None` so DataFrame row i = sheet row i+1 and column j = letter `col_letter(j)`. `load_tables(path) -> dict[str, DataFrame]`: `.csv` → one table named `""` (`pd.read_csv(header=None, dtype=str, keep_default_na=False)` then numeric coercion on use); `.xlsx` → `read_excel(sheet_name=None, header=None, engine="openpyxl")`; `.xls` → `engine="xlrd"`; `.rda/.rdata/.rds` → `pyreadr.read_r` (object name → DataFrame; header row is the column names: store with `header=None` semantics by inserting names as row 1 so A1 references stay uniform). Files > `max_mb` → `DataFileError("too large")`; other formats → `DataFileError("unsupported")`. `profile(path, rel, kind, max_rows=8, max_cols=30, max_sheets=20) -> str`: text block per table: name, shape, first rows as `A1:…` grid (cell text ≤ 40 chars), noting kind (extract/author). `col_letter(i)`, `parse_a1(ref) -> (row, col)`, `parse_range("B4:B20")`. `PaperData` cache: `get(rel) -> dict[str, DataFrame]` loading once per paper.
- **PATTERN**: python skill §5 (vectorised pandas, explicit dtypes).
- **IMPORTS**: `pandas as pd`, `pyreadr`, `pathlib`.
- **GOTCHA**: Failure row "Data file load": errors become `DataFileError` with a reason, never crash the paper; call from `asyncio.to_thread`. The 24 MB workbook takes ~13 s — load once per paper (cache). `read_excel` returns cached formula values (no evaluation) — keep it that way.
- **COVERS**: AC-12, EC-17
- **TESTS**: `tests/unit/test_datafiles.py`: `test_csv_rows_map_to_a1`, `test_xlsx_sheets_loaded` (write with openpyxl in `tmp_path`), `test_rda_objects_loaded` (write with `pyreadr.write_rdata` in `tmp_path`), `test_too_large_file_rejected` (EC-17, `max_mb` tiny), `test_unsupported_extension`, `test_profile_contains_sheet_shape_and_kind`, `test_parse_a1_and_ranges`.
- **VALIDATE**: `uv run pytest tests/unit/test_datafiles.py -q`

### Task 8: CREATE `src/investigator/checks.py`

- **IMPLEMENT**: LLM schema `CheckFilter(column: str, op: Literal["==","!=","<","<=",">",">=","contains"], value: str)`; `CheckSpec(id: str, claim_ids: list[str], description: str, file: str, sheet: str, header_row: int, op: Literal["cell","count_rows","count","sum","mean","median","min","max","proportion","expression"], column: str, cell: str, filters: list[CheckFilter], expression: str, reported_value: float, reported_text: str, reported_page: int, tolerance: float, relative_tolerance: bool)` (sentinels: `""`, `-1`; `header_row` = 1-based sheet row holding column names, `-1` = use column letters). Result model `CheckResult(spec, status: Literal["match","mismatch","computed","invalid","error"], computed: float | None, reason: str, file_rel, sheet, range_ref, data_kind)`. `execute(specs, paper: PaperInput, data: PaperData, max_checks) -> list[CheckResult]`: process in order (expressions may reference earlier ids); validate file (resolve within `paper.folder`, must be a data file of the paper), sheet, column (by header name in `header_row`, or a column letter), cell/range bounds; filters coerce numerics when both sides parse as numbers; `proportion` = matching rows / all data rows; `expression` via `safe_eval(expr, values)` using `ast` (allow `Expression`, `BinOp` with `Add/Sub/Mult/Div`, `UnaryOp` `USub/UAdd`, `Constant` int/float, `Name` that is a prior check id with a numeric result); division by zero → `error`. Compare when `reported_value` is finite: `abs(c - r) <= tol` or `<= tol * abs(r)` → `match` else `mismatch`; otherwise `computed`. `range_ref` = the cells actually read (`B2:B106` for a column op, the cell for `cell`).
- **PATTERN**: `src/investigator/graph.py:83-112` (validate model output, never trust it).
- **IMPORTS**: `ast`, `math`, `pandas`.
- **GOTCHA**: Threat row "LLM-proposed CheckSpecs": `Path(paper.folder, spec.file).resolve().is_relative_to(paper.folder.resolve())` **and** must be one of the paper's `data` files; never `eval`/`exec`. Specs beyond `max_checks` are dropped and counted. CSV extracts like `37/105` stay strings: numeric ops ignore non-numeric cells and the result `reason` says how many cells were ignored.
- **COVERS**: AC-12, AC-13, EC-6, EC-7
- **TESTS**: `tests/unit/test_checks.py`: `test_cell_value_match`, `test_sum_with_filter_and_header_row`, `test_proportion`, `test_expression_over_prior_checks` (Meigs-style `C1 / C2 * 100`), `test_mismatch_outside_tolerance`, `test_relative_tolerance`, `test_path_traversal_invalid` (EC-6), `test_non_data_file_invalid`, `test_expression_rejects_calls_and_attributes` (EC-7: `__import__('os')`, `a.b`, `x**2`), `test_unknown_sheet_or_column_invalid`, `test_division_by_zero_error`, `test_max_checks_cap`.
- **VALIDATE**: `uv run pytest tests/unit/test_checks.py -q`

### Task 9: CREATE `src/investigator/review_models.py`

- **IMPLEMENT**: `_LLMOutput` base (`extra="forbid"`). LLM schemas (simple types; no optional unions):
  - `ExtractedClaim(text, quote, page: int, section, printed_page: str)`; `CorrectionNote(source_file, page: int, change)`; `ClaimsExtraction(summary, claims: list[ExtractedClaim], corrections: list[CorrectionNote])`.
  - `FigureObservation(figure_label, shows, values: list[str], consistent_with_text: Literal["yes","no","unclear"], issue, claim_ids: list[str])`; `FigureReading(figures: list[FigureObservation])`.
  - `DataCheckPlan(checks: list[CheckSpec])`.
  - `CodeNote(file, line_start: int, line_end: int, matches_methods: Literal["yes","no","unclear"], note, claim_ids: list[str])`; `CodeReview(notes: list[CodeNote])`.
  - `LLMCitation(kind: Literal["paper","figure","data_check","code","web"], ref: str, page: int, quote: str)` (`ref` = file rel path for paper/code, figure id `FIG-p6-1`, check id, or URL); `ClaimAssessment(verdict: Literal["Supported","Partially supported","Not supported","Cannot be assessed"], rationale, citations: list[LLMCitation])`.
  - `GapItem(description, citations: list[LLMCitation])`; `DossierSynthesis(problems: list[GapItem], missing_information: list[str], questions: list[str], recommendation: Literal["Accept","Minor revision","Major revision","Reject"], confidence: Literal["High","Medium","Low"], confidence_reason)`.
  - `CollectionFinding(description, paper_ids: list[str])`; `CollectionSynthesis(compared_papers: list[str], conflicts: list[CollectionFinding], shared_data: list[CollectionFinding], further_evidence: list[str])`.
  - App models: `Citation` (from Task 10), `Claim(id "C1"…, text, section, page, quote_verified, citation: Citation | None)`, `ClaimVerdict(claim_id, verdict, rationale, citations: list[Citation], dropped_citations: int, downgraded: bool)`, `FigureResult(id, page, labels, observation | None, error)`, `CodeResult`, `FileStatus(rel, role, kind, status: Literal["verified","failed","not_run","not_read","read"], note)`, `WebSource(id "W1"…, url, title, purpose, text, status)`, `Dossier(paper_id, title, status: Literal["ok","failed"], error, summary, summary_words, claims, verdicts, corrections, figures, checks, code, files, web, problems, missing_information, questions, recommendation, confidence, confidence_reason, warnings, llm_calls, duration_s)`, `CollectionSummary(...)`, `RunInfo(started_at, duration_s, provider, model, llm_calls, input_tokens, output_tokens, tokens_reported, firecrawl_calls, web_enabled, papers_ok, papers_failed)`.
  - `LLM_OUTPUT_MODELS` tuple for a schema-compat test.
- **PATTERN**: `src/investigator/domain.py:26-61`.
- **IMPORTS**: pydantic.
- **GOTCHA**: `CheckSpec` lives in `checks.py` and must also obey the `_LLMOutput` rules (import the base from here or define it in `checks.py` and re-export — one base class only).
- **COVERS**: enabling (AC-2, AC-3 shapes)
- **TESTS**: `tests/unit/test_review_models.py`: `test_llm_schemas_forbid_extra_and_have_no_optional_unions` (walk `model_json_schema()` of `LLM_OUTPUT_MODELS`: every object has `additionalProperties: false`, no `anyOf` with `null`).
- **VALIDATE**: `uv run pytest tests/unit/test_review_models.py -q`

### Task 10: CREATE `src/investigator/citations.py`

- **IMPLEMENT**: `Citation(kind, paper_id, label: str, href: str, quote: str, verified: bool)` where `label` is the human location (`paper.pdf p. 6 (printed 2213), Figure 1`, `data/supplementary_table_02.xlsx · sheet Ex · B2:B200`, `code/analysis.R lines 10–24`, `W2 example.org`). `verify(c: LLMCitation, ctx: CitationContext) -> Citation | None`: `paper` → `ref` must be the paper PDF or a supplement/correction PDF rel path (default `paper.pdf`); page in range; `quotes.evidence_span(quote, page_text)` must match (else search all pages; when found elsewhere, fix the page) → href `file_uri#page=N`; `figure` → id in figure results that were read; `data_check` → id in executed checks with status in {match, mismatch, computed}; label from its `range_ref`; href = data file URI; `code` → file is one of the paper's code files and `1 ≤ line_start ≤ line_end ≤ line count`; `web` → URL in the paper's web sources (status ok). `verify_all(list) -> (kept, dropped_count)`. `enforce_verdict(verdict, kept) -> (verdict, downgraded)`: anything but "Cannot be assessed" requires ≥ 1 kept citation whose kind ≠ web. `href_for_file(path)` → `path.resolve().as_uri()`; web hrefs only for `http/https`.
- **PATTERN**: `src/investigator/graph.py:71-112`; `src/investigator/quotes.py:282-309`.
- **IMPORTS**: `quotes`, `review_models`.
- **GOTCHA**: D-7 — strict `evidence_span` only, never fuzzy `locate`. Quote display = the source sentence from `evidence_display` (same as today's UI). Threat row "HTML output": hrefs are only produced here.
- **COVERS**: AC-4, AC-5, AC-11, EC-8
- **TESTS**: `tests/unit/test_citations.py`: `test_paper_quote_on_page_verified`, `test_paper_quote_on_other_page_fixes_page`, `test_paper_quote_absent_dropped` (EC-8), `test_paraphrased_quote_dropped` (one inserted "not"), `test_data_check_citation_requires_executed_check`, `test_invalid_check_citation_dropped`, `test_code_line_range_checked`, `test_web_only_verdict_downgraded`, `test_supported_with_paper_citation_kept`, `test_href_is_file_uri_with_page`, `test_javascript_url_not_linked`.
- **VALIDATE**: `uv run pytest tests/unit/test_citations.py -q`

### Task 11: UPDATE `src/investigator/firecrawl.py`; CREATE `src/investigator/web_context.py`

- **IMPLEMENT**: `FirecrawlClient.scrape(url) -> Source | None`: `url_allowed` first (return `None` when disallowed), `POST /v1/scrape {"url", "formats":["markdown"], "onlyMainContent": true}` via `_post_with_retry`; reuse `_to_source`-style truncation to `max_source_chars`. `web_context.gather_paper(paper, client, max_scrapes) -> list[WebSource]`: README links whose text or URL matches `supplement|appendix|supporting|supplementary` and are not `doi.org`/article pages, first `max_scrapes` → scrape (purpose "linked supplement"); one search `"<title>" correction OR retraction OR erratum` (limit 3, purpose "corrections/retractions"); every failure → `WebSource(status="unavailable", text="", ...)` with the reason; GitHub/code-repository links → `WebSource(status="not_retrieved", purpose="code repository (not downloaded)")`. `gather_collection(papers, client)` → one search per paper `"<title>" replication OR follow-up OR validation` (limit 3). IDs `W1…` per paper (`WC1…` collection). `client is None` (`--no-web`) → empty lists and `web_enabled=False`.
- **PATTERN**: `src/investigator/firecrawl.py:97-155`.
- **IMPORTS**: existing.
- **GOTCHA**: Failure row "Firecrawl search / scrape": never raise out of `web_context`; Threat row "Outbound Firecrawl calls": scrape only after `url_allowed`. A scraped PMC page that returns a bot-verification page (seen during assembly per README) is kept as `status="ok"` only when its text ≥ `min_source_chars`; else `unavailable: too little text`.
- **COVERS**: AC-14, EC-9, EC-10
- **TESTS**: `tests/unit/test_firecrawl.py` add `test_scrape_returns_markdown_source`, `test_scrape_disallowed_url_not_called` (respx asserts no call); `tests/unit/test_web_context.py`: `test_supplement_links_scraped_up_to_max`, `test_github_link_not_retrieved`, `test_search_failure_marks_unavailable` (EC-9), `test_localhost_link_skipped` (EC-10), `test_no_client_returns_empty`.
- **VALIDATE**: `uv run pytest tests/unit/test_firecrawl.py tests/unit/test_web_context.py -q`

### Task 12: CREATE `src/investigator/review_prompts.py`

- **IMPLEMENT**: system prompts (each ends with the `_DATA_RULE` text adapted to the tags `<paper>`, `<page>`, `<correction>`, `<data>`, `<code>`, `<web>`): `CLAIMS_SYSTEM` (summary ≤ 150 words of what the paper claims; 3–7 main claims, most important first; each with a verbatim quote ≤ 2 sentences copied from the page text and the PDF page number from the `<page n>` tag; read corrections first, report each correction and what it changed, and state claims in their corrected form); `FIGURE_SYSTEM` (for the page image + page text + claims: per figure on the page, what it shows, key values read, whether it is consistent with the text/claims, issues; only what is visible); `DATA_SYSTEM` (propose ≤ N checks in the DSL with exact semantics, A1 conventions, header_row meaning, tolerance guidance (rounding of the reported value), extract-vs-author rule: extracts are recomputation, not independent confirmation; only files in the profile); `CODE_SYSTEM` (static reading vs methods; cite file + line ranges; never claim it was run); `ASSESS_SYSTEM` (verdict scale definitions; cite only ids/pages given; quotes verbatim; web sources only as context, never sole basis; "Cannot be assessed" when evidence is absent); `SYNTH_SYSTEM` (problems = errors/inconsistencies found, each cited; missing information = not reported but needed; values fixed by a published correction are not problems; questions for authors; recommendation + confidence High/Medium/Low + one-sentence reason); `COLLECTION_SYSTEM` (conflicts across papers, shared data, further evidence; "no conflicts found"/"no shared data found" are valid; list compared papers). User builders: `claims_user(paper, pages_text, corrections_text, readme, retry_note)`, `figure_user(page_no, labels, page_text, claims)`, `data_user(claims, profiles)`, `code_user(claims, methods_text, code_blocks)` (code with line numbers), `assess_user(claim, pages_text, figures, checks, code_notes, web)`, `synth_user(...)`, `collection_user(dossiers, web)`.
- **PATTERN**: `src/investigator/prompts.py:8-65`.
- **IMPORTS**: review models.
- **GOTCHA**: system prompts stay short (CLI passes `--system-prompt` in argv; ~32k limit on Windows) — all paper/data/code text goes in the user message (stdin). Assert `len(system) < 8000` in a test.
- **COVERS**: AC-3, AC-15, AC-16 (instructions; enforcement in Task 13)
- **TESTS**: `tests/unit/test_review_prompts.py`: `test_system_prompts_short_and_include_data_rule`, `test_pages_tagged_with_numbers`, `test_code_has_line_numbers`.
- **VALIDATE**: `uv run pytest tests/unit/test_review_prompts.py -q`

### Task 13: CREATE `src/investigator/review_graph.py`

- **IMPLEMENT**: `@dataclass ReviewDeps(llm: LimitedLLM | LLMClient, web: FirecrawlClient | None, settings: Settings, out_dir: Path, paper_semaphore: asyncio.Semaphore)`. `async review_paper(paper, deps) -> Dossier` implementing the stages in the Approach section:
  - ingest: `paper.pdf is None` → failed dossier "paper.pdf not found"; `extract_pages` in `to_thread` (failure → failed dossier); supplements/corrections extracted (failure → `FileStatus failed`); `low_text_pages` → warning.
  - claims: call; enforce: words = `len(summary.split())`; claims outside [3,7] or words > 150 → one retry with `retry_note`; then cap claims to 7, trim summary to ≤ 150 words at the last sentence end within the limit (append "…" if none) and add a warning; < 3 claims after retry → warning "fewer than 3 main claims identified". Verify each claim quote (Task 10 paper rule) → `Claim.citation`.
  - parallel stage via `asyncio.gather(figures(), data(), code(), web())`, each internally catching non-provider `LLMError`/`SearchError`/`DataFileError` into item-level errors; `PROVIDER_LEVEL_ERRORS` propagate.
  - figures: `figure_pages` → first `max_figure_pages`; render PNG in `to_thread`, save `out/<id>/figures/page-NNN.png`; vision call; ids `FIG-p{page}-{i}`; skipped pages listed as warning (EC-19).
  - data: profiles for `role == "data"` files (documentation files listed `not_run` "documentation"); plan call (skipped when no data files); `checks.execute` in `to_thread`; `FileStatus` per data file (`verified` when ≥ 1 check matched, `failed` when any mismatch, `not_read` on load error, `read` otherwise).
  - code: when code files exist: read (cap `max_code_chars`), call, verify line ranges; each code file `FileStatus(status="not_run", note="read only; code is never executed")`.
  - assess: per claim `ClaimAssessment` → `verify_all` → `enforce_verdict`; append "(downgraded: no verified non-web evidence)" to the rationale when downgraded.
  - synthesis: call; problems' citations verified (problem kept even with 0 citations, marked "unverified location" — the spec keeps documented problems; count shown).
  - record `llm_calls` delta and duration; `render.write_dossier`.
  - Any non-provider exception escaping a stage → failed dossier with `stage` and message (`logger.warning`), still written (AC-7).
  - `build_collection_graph(deps)`: `StateGraph(CollectionState)` with `papers`, `dossiers: Annotated[list[Dossier], operator.add]`, `summary`; nodes `review` (via `Send` per paper; node body `async with deps.paper_semaphore: review_paper(...)`), `summarize` (skipped LLM call when < 1 ok dossier → summary "no completed dossiers"), `index` (writes `index.html` + `collection.json` via `render.write_index`). `run_review(papers, deps) -> CollectionResult`.
- **PATTERN**: `src/investigator/graph.py:115-156` (graph build, `Send`), `177-201` (error boundary), `296-304` (compile).
- **IMPORTS**: `langgraph.graph`, `langgraph.types.Send`, modules above.
- **GOTCHA**: Failure rows "LLM text call"/"LLM vision call"/"PDF parse"/"Data file load"/"Write out/<paper_id>". `PROVIDER_LEVEL_ERRORS` must escape the graph so the CLI exits 2 (EC-12); LangGraph re-raises node exceptions from `ainvoke` — test it. Never `gather` an unbounded list: figure pages and claims are capped first; the LLM semaphore bounds calls. All blocking work (`extract_pages`, render, `load_tables`, `execute`, file writes) via `asyncio.to_thread`.
- **COVERS**: AC-1, AC-2, AC-3, AC-6, AC-7, AC-11, AC-13, AC-15, AC-16, AC-17, EC-2, EC-3, EC-5, EC-12, EC-14, EC-15, EC-16, EC-19, EC-20
- **TESTS**: rewrite `tests/fakes.py` (`FakeLLM` keyed by schema with canned `ClaimsExtraction`, `FigureReading`, `DataCheckPlan`, `CodeReview`, `ClaimAssessment` factory, `DossierSynthesis`, `CollectionSynthesis`; records images per call; `FakeWeb`); fixture builder `make_paper(tmp_path, ...)` writing a PDF via `pdf_builder`, a CSV extract, `sources.csv`, an optional code file and correction. `tests/unit/test_review_graph.py`: `test_full_paper_produces_seven_sections`, `test_claim_quote_verified_sets_citation`, `test_verdict_without_verified_citation_downgraded`, `test_web_only_verdict_downgraded`, `test_figure_pages_sent_as_images` (images non-empty, PNG magic), `test_no_figures_no_vision_calls` (EC-5), `test_figure_cap_warns` (EC-19), `test_data_check_executed_and_cited`, `test_code_never_executed` (EC-16: monkeypatch `subprocess.Popen`/`asyncio.create_subprocess_exec` to raise; code file status `not_run`), `test_missing_pdf_failed_dossier_others_continue` (EC-2, AC-7), `test_corrupt_pdf_failed_dossier` (EC-3), `test_stage_error_degrades_not_fails` (EC-20: figures raise `LLMResponseError`), `test_provider_auth_error_aborts_run` (EC-12), `test_summary_over_150_words_retried_then_trimmed` (EC-14), `test_claim_count_enforced` (EC-15: 9 → 7; 2 → retry → warning), `test_correction_reported` (AC-16), `test_paper_concurrency_bounded` (max in-flight papers ≤ setting), `test_collection_summary_and_index_written`.
- **VALIDATE**: `uv run pytest tests/unit/test_review_graph.py -q`

### Task 14: CREATE `src/investigator/render.py` and `src/investigator/report_templates/`

- **IMPLEMENT**: Jinja2 `Environment(loader=PackageLoader("investigator","report_templates"), autoescape=select_autoescape(["html"]), undefined=StrictUndefined)`. `write_dossier(dossier, out_dir)`: `out/<paper_id>/dossier.html` and `dossier.json` (`model_dump_json(indent=2)`), atomic writes. Template sections in this order with these exact `h2` ids/texts: `1. Summary` (+ word count; published corrections box), `2. Main claims`, `3. Evidence check` (per claim: verdict badge, rationale, citations as links with the verified quote), `4. Data and code check` (files table with kind "extract from publication"/"author data"/…, checks table: description, file · sheet · range link, reported vs computed, status; figures with thumbnails linking to `figures/page-NNN.png`; code notes; "could not be run" list), `5. Reporting gaps` (two lists: "Problems" and "Missing information"), `6. Questions for the authors`, `7. Recommendation` (decision, confidence, reason). Failed dossier: header + error box + whatever was gathered. `write_index(summary, dossiers, run, out_dir)`: `index.html` (collection summary: compared papers, conflicts or "No conflicts found", shared data or "No shared data found", further evidence; table of papers with recommendation, confidence, verdict counts, link `<paper_id>/dossier.html`; run info: duration, provider, model, LLM calls, tokens or "not reported by provider", Firecrawl calls, web warning) + `collection.json`. Inline CSS in `_base.html` (no external assets; opens offline).
- **PATTERN**: `src/investigator/templates/base.html` (structure only; it is deleted in Task 16).
- **IMPORTS**: `jinja2`.
- **GOTCHA**: Threat row "HTML output": autoescape on; never mark LLM/paper text `|safe`; `href` only from `Citation.href`. Atomic write via tmp + `os.replace` (Failure row "Write").
- **COVERS**: AC-2, AC-5, AC-8, AC-18, EC-11
- **TESTS**: `tests/unit/test_render.py`: `test_dossier_has_seven_sections_in_order` (parse `h2` texts), `test_citations_rendered_as_links`, `test_script_in_text_is_escaped` (EC-11), `test_index_links_every_dossier_and_shows_run_info`, `test_no_conflicts_text`, `test_failed_dossier_renders_error`.
- **VALIDATE**: `uv run pytest tests/unit/test_render.py -q`

### Task 15: CREATE `src/investigator/cli.py`

- **IMPLEMENT**: `main(argv: Sequence[str] | None = None) -> int` (console script wraps with `sys.exit(main())`): argparse sub-command `review` with `papers` (Path), `--out` (Path, required), `--paper` (repeatable), `--no-web`. Validation → exit 2 with a one-line stderr message: papers folder missing/not a dir; no paper folders (EC-1); `--out` equal to or inside the papers folder (EC-13); unknown `--paper` id. `logging_setup.configure(settings.log_level)`. Build `httpx.AsyncClient(timeout=settings.firecrawl_timeout_s)` + `FirecrawlClient` unless `--no-web`; resolve and build the LLM client; `LimitedLLM(client, Semaphore(llm_concurrency))`; `asyncio.run(...)`; close clients in `finally`. Exit codes: 0 all papers ok; 1 ≥ 1 paper failed (dossiers still written); 2 usage/config/provider-level error (message from `LLMError.user_message`, translated to English for the new messages). Prints the path of `index.html` at the end.
- **PATTERN**: `src/investigator/app.py:320-328` (entry point), python skill §3a (close clients).
- **IMPORTS**: `argparse`, `asyncio`, `httpx`, modules above.
- **GOTCHA**: Threat row "CLI": compare `out.resolve()` with `papers.resolve()` (`is_relative_to`). Keep LLM `user_message`s as they are (Spanish) — out of scope to translate the adapters; new CLI messages in English.
- **COVERS**: AC-1, AC-7, EC-1, EC-12, EC-13
- **TESTS**: `tests/unit/test_cli.py`: `test_missing_folder_exit_2`, `test_out_inside_papers_exit_2` (EC-13), `test_empty_papers_exit_2` (EC-1), `test_review_with_fakes_exit_0_and_writes_index` (monkeypatch client builders to `FakeLLM`, `--no-web`), `test_failed_paper_exit_1`, `test_auth_error_exit_2` (EC-12).
- **VALIDATE**: `uv run pytest tests/unit/test_cli.py -q`

### Task 16: REMOVE the web app and the old pipeline; UPDATE `README.md`

- **IMPLEMENT**: delete `src/investigator/app.py`, `analyses.py`, `security.py`, `graph.py`, `prompts.py`, `provider_settings.py` (if not already), `static/`, `templates/`; tests `tests/unit/test_app.py`, `test_analyses.py`, `test_security.py`, `test_graph.py`, `test_provider_settings.py`, `test_domain.py` (or reduce to `ProviderChoice.label`), `tests/integration/test_e2e_live.py`, `tests/load/smoke.js`, `tests/fixtures/sample_article.md` (if unused). Move `_DATA_RULE` into `review_prompts.py` first. Rewrite `README.md` (English, matching the spec): what it does, requirements (uv, Python 3.12, Firecrawl optional with `--no-web`, Claude Code login or API key env vars), usage (`uv run investigator review Papers --out review-output`), output layout, configuration table, tests.
- **PATTERN**: n/a.
- **IMPORTS**: n/a.
- **GOTCHA**: run `uv run mypy` and `uv run pytest` after deletion: nothing may still import the removed modules (`grep -rn "investigator.app\|analyses\|provider_settings\|investigator.graph\|investigator.prompts" src tests`).
- **COVERS**: AC-9 (no web server), enabling
- **TESTS**: none new (suite must stay green)
- **VALIDATE**: `uv run ruff check . && uv run mypy && uv run pytest -q`

### Task 17: CREATE `tests/integration/test_review_live.py`

- **IMPLEMENT** (v4: first paper in `Papers/`, VD-2): marked `integration`; skips unless `Papers/` holds a paper folder with `paper.pdf` and `claude` is on PATH; Firecrawl optional (skips the web assertions when down). Runs `cli.main(["review", "Papers", "--paper", <first paper id>, "--out", tmp])` with the real CLI provider (`INVESTIGATOR_CLAUDE_CLI_MODEL` from env, default from settings). Asserts on `dossier.json` / `collection.json`: status ok; 3–7 claims; summary ≤ 150 words; every verdict ≠ "Cannot be assessed" has ≥ 1 verified citation; every paper citation's quote is found on its page by `quotes.evidence_span` (re-checked independently); ≥ 1 data check executed when the paper has data files, of extract kind when it has extracts; figures read when any are listed; `index.html` links `<paper_id>/dossier.html`; supported verdicts never rest on a source with the paper's README DOI; run info has llm_calls > 0.
- **PATTERN**: `tests/integration/test_e2e_live.py:1-60` (skip logic, real dependencies).
- **IMPORTS**: pytest, json, shutil.
- **GOTCHA**: spends real usage (~15–20 CLI calls). `Papers/` is gitignored, so the test skips on machines without it.
- **COVERS**: AC-1..AC-5, AC-10, AC-11
- **TESTS**: this file.
- **VALIDATE**: `uv run pytest -m integration tests/integration/test_review_live.py -q`

### Task 18: UPDATE `src/investigator/config.py`, `.env.example` — external evidence limits (v2)

- **IMPLEMENT**: `max_external_queries_per_claim: int = Field(2, ge=0, le=4)`, `external_results_per_query: int = Field(3, ge=1, le=5)`, `max_external_sources_per_paper: int = Field(30, ge=1, le=100)`, `max_mismatch_searches: int = Field(3, ge=0, le=10)`, `external_prompt_chars: int = Field(6000, ge=1000, le=20000)`; same keys with defaults in `.env.example` under "Web context".
- **PATTERN**: `src/investigator/config.py:49` (`max_web_scrapes` field).
- **IMPORTS**: none new.
- **GOTCHA**: `.env.example` is tracked documentation, not a secrets file; never touch `.env`.
- **COVERS**: AC-25
- **TESTS**: `tests/unit/test_config.py`: extend `test_defaults` with the five keys; `test_external_limits_out_of_range_rejected`.
- **VALIDATE**: `uv run pytest tests/unit/test_config.py -q`

### Task 19: UPDATE `src/investigator/collection.py` — `external/` folder, paper identifiers (v2)

- **IMPLEMENT**: `FileRole` gains `"external"`; `_classify`: files under `external/` with suffix `.pdf .txt .md` → role `external` (other suffixes → `other`). `PaperInput` gains `doi: str` (first `10.\d{4,9}/\S+` in README, trailing punctuation stripped) and `self_refs: list[str]` (all README link URLs, all DOIs in the README, and every `source_url` of this paper's `sources.csv` rows), used by the independence rule.
- **PATTERN**: `src/investigator/collection.py:118` (`_classify`), `:143` (`_readme`).
- **IMPORTS**: `re`.
- **GOTCHA**: Mathys' README has data DOIs (`10.7303/syn…`) besides the paper DOI: all go into `self_refs` (author material), only the first is `doi`.
- **COVERS**: AC-20, AC-23
- **TESTS**: `tests/unit/test_collection.py`: `test_external_folder_files_classified`, `test_doi_and_self_refs_from_readme_and_sources`.
- **VALIDATE**: `uv run pytest tests/unit/test_collection.py -q`

### Task 20: UPDATE `src/investigator/review_models.py` — verdict, citation kind, external models (v2)

- **IMPLEMENT**: `Verdict` adds `"Not independently verified"`; `CitationKind` adds `"external"`; `Stance = Literal["supports", "contradicts", "neutral"]`; `LLMCitation.stance: Stance` (required). LLM schemas: `ExternalQuery(claim_id: str, check_id: str, query: str)` (one of the ids `""`), `ExternalQueryPlan(queries: list[ExternalQuery])`, `SuggestedCorrectionItem(check_id, paper_value, suggested_value, explanation, citations: list[LLMCitation])`; `DossierSynthesis.suggested_corrections: list[SuggestedCorrectionItem]`; add `ExternalQueryPlan` to `LLM_OUTPUT_MODELS`. App models: `ExternalSource(id "X<n>", origin: Literal["web","local"], url, rel, title, query, claim_ids, check_ids, kind: Literal["page","snippet","document"], pages: list[str] = Field(exclude=True), text: str = Field(exclude=True), status: Literal["ok","excluded","unavailable","not_read"], note)`; `Citation.stance: Stance = "neutral"`; `ClaimVerdict.enforcement_note: str = ""`; `SuggestedCorrection(check_id, paper_value, suggested_value, explanation, citations: list[Citation])`; `Dossier.external`, `external_queries: list[str]`, `suggested_corrections`; `RunInfo.external_searches: int = 0`, `external_all_failed: bool = False`.
- **PATTERN**: `src/investigator/review_models.py:78-89` (`LLMCitation`, `ClaimAssessment`), `:183` (`WebSource` with excluded text).
- **IMPORTS**: none new.
- **GOTCHA**: LLM schemas keep the strict rules (no optional unions, all fields required, sentinels `""`/`-1`) — `test_llm_schemas_forbid_extra_and_have_no_optional_unions` covers the new ones automatically via `LLM_OUTPUT_MODELS`. Source text must not be serialised into `dossier.json` (size, copyright).
- **COVERS**: AC-19, AC-22, enabling
- **TESTS**: `tests/unit/test_review_models.py`: parametrised schema test picks up `ExternalQueryPlan`; `test_external_source_text_not_serialised`.
- **VALIDATE**: `uv run pytest tests/unit/test_review_models.py -q`

### Task 21: CREATE `src/investigator/external_evidence.py` (v2)

- **IMPLEMENT**: `is_same_publication(result_url, result_title, paper) -> bool` (D-15). `load_local(paper, max_chars) -> list[ExternalSource]` (`external/` PDFs via `pdf_text.extract_pages` in `to_thread`, TXT/MD read as UTF-8 with `errors="replace"`; ids `X1…`; unreadable → `not_read`). `async plan_queries(llm, claims, mismatches, paper, settings) -> ExternalQueryPlan` (caps: per claim `max_external_queries_per_claim`, mismatches `max_mismatch_searches`, query ≤ 200 chars, unknown claim/check ids dropped). `async search_all(client, plan, paper, settings) -> tuple[list[ExternalSource], int]` — one `client.search(query, external_results_per_query)` per query via `asyncio.gather` (Firecrawl's own semaphore bounds concurrency); dedupe by URL merging `claim_ids`/`check_ids`; self-excluded → status `excluded` with note; `SearchError` → one `unavailable` record per query; keep ≤ `max_external_sources_per_paper` ok sources, picked round-robin across claims and mismatch checks (v3 fair share), rest `excluded` "source limit reached"; returns sources + number of searches. `async gather_external(paper, claims, checks, deps) -> list[ExternalSource]` = local + (web when `deps.web` and `max_external_queries_per_claim > 0`). Log line from Operability.
- **PATTERN**: `src/investigator/web_context.py:57-77` (`_search`, failure → record), `src/investigator/review_graph.py:367-406` (`_data` stage: LLM call, provider errors propagate, degrade otherwise).
- **IMPORTS**: `difflib`, `asyncio`, `logging`, `re`, `investigator.pdf_text`, `investigator.web_context.WebClient`, `investigator.review_prompts`.
- **GOTCHA**: Failure rows "External query plan", "External search", "Local external/ document read". `PROVIDER_LEVEL_ERRORS` propagate; everything else degrades. Never `gather` an uncapped list: the plan is capped before searching. The paper's own DOI page (e.g. `nejm.org/doi/full/10.1056/NEJMoa0804742`, seen in the SearXNG probe) must be excluded.
- **COVERS**: AC-20, AC-22, AC-23, AC-24, AC-25, EC-21, EC-22, EC-24, EC-26, EC-27, EC-29
- **TESTS**: `tests/unit/test_external_evidence.py`: `test_same_publication_by_doi_url_and_title`, `test_self_refs_excluded`, `test_results_deduped_by_url_with_merged_claims`, `test_query_caps_and_unknown_ids_dropped`, `test_search_failure_marks_query_unavailable`, `test_source_limit`, `test_local_external_pdf_and_text_loaded`, `test_unreadable_local_file_not_read`, `test_no_web_uses_local_only`, `test_plan_llm_error_degrades`.
- **VALIDATE**: `uv run pytest tests/unit/test_external_evidence.py -q`

### Task 22: UPDATE `src/investigator/citations.py` — external citations and the v2 verdict rule

- **IMPLEMENT**: `CitationContext.external: list[ExternalSource]`. `_external(c, ctx)`: source with `status == "ok"` and `id == ref`; local PDF → quote searched on the cited page first, then the others (page corrected) like `_paper`, `href_for_file(path, page)`; web/text → `quotes.evidence_display(quote, source.text)`, `href_for_url(url)`; label `X3 · <host or rel>[ p. N][ · search snippet]`; stance copied. All verified citations keep `stance`. Replace `enforce_verdict` with D-13: `enforce_verdict(verdict, kept, checks) -> tuple[Verdict, str]` (note `""` when unchanged). `verify_suggestion(item, ctx) -> SuggestedCorrection | None` (≥ 1 verified external citation, else `None`).
- **PATTERN**: `src/investigator/citations.py:57-78` (`_paper`, page fallback), `:182` (`enforce_verdict`).
- **IMPORTS**: `ExternalSource`, `SuggestedCorrection`, `SuggestedCorrectionItem`.
- **GOTCHA**: D-7 still holds: whole-word exact match only, never fuzzy. A `data_check` "contradicts" counts only when the check status is `mismatch` (an LLM could label a matching check as contradicting). Context `web` citations never count for any verdict.
- **COVERS**: AC-19, AC-21, AC-22, EC-23, EC-25, EC-28
- **TESTS**: `tests/unit/test_citations.py`: replace `test_supported_with_paper_citation_kept` (its assertion contradicts Q-14) with `test_supported_without_external_becomes_niv`; update `test_web_only_verdict_downgraded` (now → "Cannot be assessed" with note, rule D-13); new `test_external_quote_verified_in_text`, `test_external_quote_not_in_text_dropped` (EC-23), `test_external_pdf_page_corrected`, `test_supported_without_external_becomes_niv`, `test_supported_with_external_supports_kept`, `test_external_contradicts_only_not_support` (EC-28), `test_not_supported_by_mismatch_kept`, `test_not_supported_by_matching_check_rejected`, `test_niv_without_internal_becomes_cannot`, `test_suggestion_needs_external_citation` (EC-25).
- **VALIDATE**: `uv run pytest tests/unit/test_citations.py -q`

### Task 23: UPDATE `src/investigator/review_prompts.py` (v2)

- **IMPLEMENT**: `EXTERNAL_QUERY_SYSTEM` (write ≤ N search queries per claim aimed at independent evidence — replications, meta-analyses, reviews, guidelines, registries, later corrections; never the paper's own title; for each mismatch check one query for the true value from an independent source; English; ≤ 200 chars) + `external_query_user(*, title, doi, claims, mismatches, per_claim)`. `ASSESS_SYSTEM` rewritten: the verdict scale with "Not independently verified"; "Supported"/"Partially supported" require an independent external source cited with stance supports; the paper, its figures, extracts and author data are internal; a source reporting the same study/cohort is not independent; every citation has `stance`; kind `external` (ref = X id, page for PDF documents, quote verbatim). `assess_user` gains `external: list[ExternalSource]` (only sources linked to the claim + local documents, `<external id=… origin=… kind=…>` cut to `external_prompt_chars`). `SYNTH_SYSTEM`/`synth_user` gain `suggested_corrections` (only for mismatched checks, only with an external citation stating the value) and the external sources linked to checks.
- **PATTERN**: `src/investigator/review_prompts.py:73-85` (`ASSESS_SYSTEM`), `:199-228` (`_web_block`, `assess_user`).
- **IMPORTS**: `ExternalSource`.
- **GOTCHA**: `DATA_RULE` covers `<external>` blocks too (untrusted text). Keep the context `web` block labelled "context only, not evidence".
- **COVERS**: AC-19, AC-22, enabling
- **TESTS**: `tests/unit/test_review_prompts.py`: `test_assess_user_includes_only_linked_external_sources`, `test_external_query_user_lists_claims_and_mismatches`.
- **VALIDATE**: `uv run pytest tests/unit/test_review_prompts.py -q`

### Task 24: UPDATE `src/investigator/review_graph.py` — external stage, enforcement, suggestions (v2)

- **IMPLEMENT**: after the parallel group: `stage = "external evidence"`; `external = await gather_external(paper, claims, checks, deps)`; `ctx.external = external`; `dossier.external`, `dossier.external_queries`. `_assess` passes each claim its linked sources (`claim_ids` contains the claim id, plus all `local` sources); uses the new `enforce_verdict(verdict, kept, ctx.checks)`; stores `enforcement_note` and appends it to the rationale. `_synthesis` verifies `suggested_corrections` with `verify_suggestion`. Warnings: `--no-web` and no local documents → "External web search is off: claims cannot be externally verified"; every external search unavailable → "Every external search failed". `run_review`: `RunInfo.external_searches` (sum), `external_all_failed`. `paper done` log adds `external=%d enforced=%d`.
- **PATTERN**: `src/investigator/review_graph.py:429-493` (`_assess`), `:535-620` (`review_paper` stages).
- **IMPORTS**: `investigator.external_evidence`.
- **GOTCHA**: Failure rows "External query plan" / "External search" — an external-stage failure never fails the paper (only provider errors propagate). The external stage runs after the data stage (D-17) so mismatches are known.
- **COVERS**: AC-19, AC-21, AC-22, AC-24, EC-22, EC-27
- **TESTS**: `tests/review_fakes.py`: `ReviewFakeLLM` returns an `ExternalQueryPlan`; `FakeWeb.search` returns an independent page whose text contains the fake assessment's external quote, plus a copy of the paper (excluded). Existing tests updated for the intended behaviour change: `test_full_paper_produces_seven_sections` (verdicts now need the external citation the fake returns), `test_verdict_without_verified_citation_downgraded`, `test_web_only_verdict_downgraded` (expect D-13 results). New: `test_internal_only_claim_not_independently_verified`, `test_external_support_keeps_supported`, `test_paper_copy_excluded_from_external` (EC-21), `test_no_web_warns_and_niv` (EC-22), `test_external_search_failure_degrades` (EC-27), `test_mismatch_search_and_suggestion` (AC-22), `test_local_external_document_cited`.
- **VALIDATE**: `uv run pytest tests/unit/test_review_graph.py -q`

### Task 25: UPDATE `src/investigator/render.py` and `report_templates/` (v2)

- **IMPLEMENT**: verdict badge class for "Not independently verified"; section 3 per claim: verdict, enforcement note, citations grouped "External evidence" / "Paper and data"; an "External sources" list (queries run; each source with status ok/excluded/unavailable and why); section 6 "Suggested corrections" (paper value → suggested value, explanation, citations); index: per-paper verdict counts already shown (new verdict included), a warning when `external_all_failed` or web disabled; replace the old line "verdicts are unaffected because they never rest on web sources".
- **PATTERN**: `src/investigator/render.py:68` (`_verdict_class`), `src/investigator/report_templates/dossier.html:44-60`, `report_templates/index.html:7`.
- **IMPORTS**: none new.
- **GOTCHA**: still autoescaped; external links only through `href_for_url`/`href_for_file` (computed in `citations`).
- **COVERS**: AC-22, AC-24
- **TESTS**: `tests/unit/test_render.py`: `test_niv_badge_and_external_sources_rendered`, `test_suggested_corrections_in_section_6`, `test_index_warns_when_external_search_failed`; `test_dossier_has_seven_sections_in_order` must still pass.
- **VALIDATE**: `uv run pytest tests/unit/test_render.py -q`

### Task 26: UPDATE `spec.md`, `README.md` (v2)

- **IMPLEMENT**: `spec.md` Technology bullet: Firecrawl (SearXNG backend) is used for context and for external verification; a claim is valid only with independent external evidence; the verdict scale includes "Not independently verified"; optional `external/` folder in the layout contract. README: verification rule, `external/` folder, new settings, SearXNG start command (already present).
- **PATTERN**: `spec.md:51`, `README.md` "Output" section.
- **IMPORTS**: n/a.
- **GOTCHA**: `spec.md` is the user's requirement document: change only the statements Q-13..Q-17 changed.
- **COVERS**: AC-26
- **TESTS**: none.
- **VALIDATE**: `grep -n "Not independently verified" spec.md README.md`

### Task 27: UPDATE `tests/integration/test_review_live.py` (v2)

- **IMPLEMENT**: with Firecrawl up: every "Supported"/"Partially supported" verdict has ≥ 1 citation of kind `external` with stance `supports`; that citation's source id exists in `dossier.external` with status `ok` and its URL does not contain the paper's DOI; `dossier.external_queries` is non-empty. Without Firecrawl: no verdict is "Supported" or "Partially supported".
- **PATTERN**: `tests/integration/test_review_live.py:51-55`.
- **IMPORTS**: none new.
- **GOTCHA**: spends real usage (~20 calls + ~17 searches).
- **COVERS**: AC-19, AC-20
- **TESTS**: this file.
- **VALIDATE**: `uv run pytest -m integration tests/integration/test_review_live.py -q`

### Task 28: UPDATE `src/investigator/llm/claude_cli.py` — usage limit is provider-level (from execution report)

- **IMPLEMENT**: map `api_error == "usage_limit_reached"` (seen in the Level 4 run) to a new `LLMUsageLimitError(LLMError)` that is part of `PROVIDER_LEVEL_ERRORS` (`llm/base.py`), not retried; message "Claude Code usage limit reached; try again after it resets or configure an API key". The CLI then exits 2 instead of degrading every remaining call.
- **PATTERN**: `src/investigator/llm/claude_cli.py:168-175` (`no_credential` → `LLMAuthError`).
- **IMPORTS**: none new.
- **GOTCHA**: keep the existing one retry for real 429/529 rate limits (`api_error` other than `usage_limit_reached`).
- **COVERS**: AC-7 (a run that cannot continue stops cleanly), EC-12
- **TESTS**: `tests/unit/test_claude_cli.py`: `test_usage_limit_is_provider_level_and_not_retried`.
- **VALIDATE**: `uv run pytest tests/unit/test_claude_cli.py -q`

---

## TESTING STRATEGY

### Unit Tests
pytest 9.2 + pytest-asyncio (auto mode) in `tests/unit/`, file per module. Boundaries faked: LLM (`tests/fakes.FakeLLM`), Claude CLI (`tests/fake_claude.py`), SDK clients (`_Recorder`), Firecrawl (`respx`), PDFs built at test time (`tests/pdf_builder.py`), spreadsheets written with openpyxl/pyreadr into `tmp_path`. No test depends on `Papers/` except the integration test.

### Integration Tests
`tests/integration/test_review_live.py` (real headless Claude Code + optional real Firecrawl), plus the existing `test_claude_cli_live.py` and `test_firecrawl_live.py`. Services: Firecrawl — `docker compose -f D:\firecrawl\docker-compose.yaml -f D:\firecrawl\docker-compose.searxng.yaml up -d` (run twice on a cold start: RabbitMQ healthcheck). No SQL Server/Azurite needed.

### Edge Cases

| # | Edge case | Expected behavior | Test |
|---|---|---|---|
| EC-1 | Papers folder empty / no paper sub-folders | exit 2, "no papers found in <path>" | `test_empty_papers_exit_2` (Task 15), `test_empty_folder_returns_empty` (Task 5) |
| EC-2 | Paper folder without `paper.pdf` | failed dossier "paper.pdf not found"; other papers reviewed; exit 1 | `test_missing_pdf_failed_dossier_others_continue` (Task 13) |
| EC-3 | Corrupt PDF | failed dossier with stage "ingest" | `test_corrupt_pdf_raises` (Task 6), `test_corrupt_pdf_failed_dossier` (Task 13) |
| EC-4 | No `sources.csv` | files kind "unknown", warning in dossier | `test_missing_sources_csv_gives_unknown_kind` (Task 5) |
| EC-5 | Paper without figure captions | no vision calls; dossier says no figures were found | `test_no_captions_no_figure_pages` (Task 6), `test_no_figures_no_vision_calls` (Task 13) |
| EC-6 | Check references a file outside the paper folder or not a data file | check `invalid`, nothing read | `test_path_traversal_invalid`, `test_non_data_file_invalid` (Task 8) |
| EC-7 | Expression with calls/attributes/power | check `invalid` | `test_expression_rejects_calls_and_attributes` (Task 8) |
| EC-8 | Cited quote not on the cited page / not anywhere | page corrected / citation dropped; verdict downgraded if nothing remains | `test_paper_quote_on_other_page_fixes_page`, `test_paper_quote_absent_dropped` (Task 10), `test_verdict_without_verified_citation_downgraded` (Task 13) |
| EC-9 | Firecrawl down | web sources "unavailable"; run completes; index shows a web warning | `test_search_failure_marks_unavailable` (Task 11) |
| EC-10 | README link to localhost/private IP | not fetched | `test_localhost_link_skipped` (Task 11), `test_scrape_disallowed_url_not_called` |
| EC-11 | `<script>` or `javascript:` in paper/LLM text | escaped; not linked | `test_script_in_text_is_escaped` (Task 14), `test_javascript_url_not_linked` (Task 10) |
| EC-12 | Provider auth/config error (not logged in, bad key) | run aborts, exit 2, message | `test_provider_auth_error_aborts_run` (Task 13), `test_auth_error_exit_2` (Task 15) |
| EC-13 | `--out` inside the papers folder | exit 2 | `test_out_inside_papers_exit_2` (Task 15) |
| EC-14 | Summary > 150 words | one retry, then trimmed to ≤ 150 words + warning | `test_summary_over_150_words_retried_then_trimmed` (Task 13) |
| EC-15 | Claims > 7 or < 3 | capped at 7 / one retry then warning | `test_claim_count_enforced` (Task 13) |
| EC-16 | Code files present | read and noted; never executed; status "not run" | `test_code_never_executed` (Task 13) |
| EC-17 | Data file larger than `max_data_file_mb` | not loaded; "could not be read: too large" | `test_too_large_file_rejected` (Task 7) |
| EC-18 | Legacy `.xls` | read with xlrd | Level 4 run (Mathys table 08) |
| EC-19 | More figure pages than `max_figure_pages` | first N read; warning lists the rest | `test_figure_cap_warns` (Task 13) |
| EC-20 | A non-provider LLM error in figures/data/code | that item "could not be assessed"; paper still ok | `test_stage_error_degrades_not_fails` (Task 13) |
| EC-21 | Search returns the paper itself (journal page with its DOI, PubMed page with its title — also truncated (`...`) or decorated (`PDF`, `- PubMed`, a `Site: ` prefix) by the engine; a README-linked copy on a sibling host such as `www.` vs `web.`) | excluded, listed "same publication"; never cited as external | `test_same_publication_by_doi_url_and_title`, `test_truncated_and_decorated_titles_excluded`, `test_independent_titles_not_excluded`, `test_self_ref_on_sibling_host_excluded` (Task 21), `test_paper_copy_excluded_from_external` (Task 24) |
| EC-22 | `--no-web` and no `external/` folder | no searches; warning; no verdict is "Supported"/"Partially supported" | `test_no_web_uses_local_only` (Task 21), `test_no_web_warns_and_niv` (Task 24) |
| EC-23 | External quote not verbatim in the source text | citation dropped; verdict re-evaluated by D-13 | `test_external_quote_not_in_text_dropped` (Task 22) |
| EC-24 | Result page not readable (paywall) | snippet kept, labelled "search snippet"; quote must be in the snippet | `test_results_deduped_by_url_with_merged_claims` (Task 21) asserts kind `snippet` handling; Level 4 step 9 |
| EC-25 | Data mismatch, no independent source gives the value | no suggested correction; the mismatch stays a problem | `test_suggestion_needs_external_citation` (Task 22) |
| EC-26 | `external/` file unreadable or unsupported type | listed "could not be read" / not classified external | `test_unreadable_local_file_not_read` (Task 21), `test_external_folder_files_classified` (Task 19) |
| EC-27 | Firecrawl/SearXNG down during external search | queries "unavailable"; claims "Not independently verified"; index warning; run completes | `test_search_failure_marks_query_unavailable` (Task 21), `test_external_search_failure_degrades` (Task 24), `test_index_warns_when_external_search_failed` (Task 25) |
| EC-28 | Model says "Supported" but its only external citation contradicts | → "Not independently verified" (or "Not supported" if the model's verdict was that) with note | `test_external_contradicts_only_not_support` (Task 22) |
| EC-29 | Same URL found by several claims' queries | one source, `claim_ids` merged | `test_results_deduped_by_url_with_merged_claims` (Task 21) |

---

## VALIDATION COMMANDS

All commands are non-interactive.

### Level 1: Syntax & Style
`uv run ruff check . && uv run ruff format --check . && uv run mypy`

### Level 2: Unit Tests
`uv run pytest -q`

### Level 3: Integration Tests
`uv run pytest -m integration tests/integration -q` — requires: logged-in `claude` CLI on PATH; Firecrawl for the web parts: `docker compose -f D:\firecrawl\docker-compose.yaml -f D:\firecrawl\docker-compose.searxng.yaml up -d` (twice on a cold start). `Papers/` present.

### Level 4: Manual Validation
1. `docker compose -f D:\firecrawl\docker-compose.yaml -f D:\firecrawl\docker-compose.searxng.yaml up -d` (repeat once if RabbitMQ is unhealthy); `curl -s -o NUL -w "%{http_code}" http://localhost:3002/` → `200`.
2. `uv run investigator review Papers --out review-output` → exit 0 (or 1 with a failed paper explained in its dossier); prints the `index.html` path.
3. Structure check (AC-1..AC-4, AC-8): `uv run python -c "import json,pathlib,sys; o=pathlib.Path('review-output'); c=json.loads((o/'collection.json').read_text()); ds=[json.loads(p.read_text()) for p in sorted(o.glob('*/dossier.json'))]; n=len([f for f in pathlib.Path('Papers').iterdir() if (f/'paper.pdf').is_file()]); assert len(ds)==n, (len(ds), n); [print(d['paper_id'], d['status'], len(d['claims']), d['summary_words'], d['recommendation'], d['confidence']) for d in ds]; assert all(3<=len(d['claims'])<=7 and d['summary_words']<=150 for d in ds if d['status']=='ok'); assert all(any(c['kind']!='web' for c in v['citations']) for d in ds for v in d['verdicts'] if v['verdict']!='Cannot be assessed'); print(c['run'])"`
4. Independent citation re-check (AC-4): a script that, for every `paper` citation in every `dossier.json`, re-extracts the page with `pdf_text.extract_pages` and asserts `quotes.evidence_span(quote, page)` is not None; for every data-check citation, re-reads the cell range and compares with `computed`.
5. NEEDS HUMAN: open `review-output/index.html` in a browser; click a dossier; click a paper citation (PDF opens at the page) and a data citation (file opens/downloads); check the 7 sections and that figures show thumbnails.
6. Corrections (AC-16): every paper with `supplements/correction*.pdf` (today `01_Meigs…`) lists ≥ 1 correction in its `dossier.json`.
7. No code executed (AC-6): grep the run log for subprocess launches other than `claude` — `uv run investigator review Papers --out review-output` with `INVESTIGATOR_LOG_LEVEL=DEBUG` shows only `claude-cli` calls (no code files are supplied in `Papers/`, so this is covered by the unit test EC-16).

8. External verification (AC-19, AC-20; v2): `uv run python -c "import json,pathlib; o=pathlib.Path('review-output'); ds=[json.loads(p.read_text(encoding='utf-8')) for p in sorted(o.glob('*/dossier.json'))]; bad=[(d['paper_id'],v['claim_id']) for d in ds for v in d['verdicts'] if v['verdict'] in ('Supported','Partially supported') and not any(c['kind']=='external' and c['stance']=='supports' for c in v['citations'])]; assert not bad, bad; print({d['paper_id']: (len(d['external_queries']), sum(s['status']=='ok' for s in d['external']), sum(s['status']=='excluded' for s in d['external'])) for d in ds})"` → no assertion error; every paper ran queries; each paper's own DOI page appears only as `excluded`.
9. NEEDS HUMAN: open two `Supported` claims' external citations in the browser and confirm the quoted sentence is on the page and the source is independent of the paper.

### Level 5: Additional Validation (optional)
none.

### Verified at planning
| Command | Exit | Result |
|---|---|---|
| `uv run ruff check .` | 0 | All checks passed |
| `uv run ruff format --check .` | 0 | clean |
| `uv run mypy` | 0 | no issues in 21 source files |
| `uv run pytest -q` | 0 | 170 passed / 0 failed / 5 deselected (integration) |
| pypdfium2 5.15.2 probe (paper 01) | 0 | 12 pages; p.6 text has `\x02` soft hyphens + `\r\n`; rendered 1182×1575 at 150 dpi |
| PyMuPDF survey (all 9 PDFs) | 0 | all have text layers; figure captions found in all 5 papers; paper 01 has 0 embedded images |
| pandas 3.1.2 / openpyxl / xlrd / pyreadr probe | 0 | all 9 workbooks + `.rda` (4 objects, up to 372,078 rows) read; Mathys table 02 13.1 s |
| `claude -p … --input-format stream-json --output-format stream-json --verbose` with a PNG | 0 | `is_error:false`, `structured_output` present, 3.4 s (haiku) |
| `claude -p … --input-format stream-json --output-format json` | 1 | "--input-format=stream-json requires output-format=stream-json" (hence D-5's flag set) |

v2 (2026-12-07): `uv run ruff check . && uv run ruff format --check . && uv run mypy` → exit 0 (25 source files); `uv run pytest -q` → 226 passed / 0 failed / 5 deselected. SearXNG behind Firecrawl verified: `POST /v1/search` "Meigs 2008 genotype score type 2 diabetes correction" → 5 results, the first being the paper's own NEJM DOI page (motivates D-15). `uv run pytest -m integration tests/integration/test_firecrawl_live.py` → 1 passed.

Environment gaps: Firecrawl was **down** at planning time (`localhost:3002` no answer) — start it for Level 3/4. Claude Code 2.1.337 logged in.
Tracked files changed by the build and restored: none.

---

## ACCEPTANCE CRITERIA

| # | Criterion (Given / When / Then, or a measurable statement) | Tasks | Verified by |
|---|---|---|---|
| AC-1 | Given `Papers/` with N paper folders (5 at planning, 1 since 2026-12-07 — v4), when `investigator review Papers --out <dir>` runs, then `<dir>/<paper_id>/dossier.html` exists for each of the N papers and `<dir>/index.html` links every dossier (spec AC 1) | 5, 13, 14, 15 | `test_collection_summary_and_index_written`, `test_review_with_fakes_exit_0_and_writes_index`; Level 4 steps 2–3 |
| AC-2 | Every dossier has the 7 sections in spec order (spec AC 2) | 13, 14 | `test_dossier_has_seven_sections_in_order`, `test_full_paper_produces_seven_sections`; Level 4 step 5 |
| AC-3 | Every ok dossier's summary is ≤ 150 words and it has 3–7 main claims, or a warning explains fewer than 3 (spec AC 3) | 12, 13 | `test_summary_over_150_words_retried_then_trimmed`, `test_claim_count_enforced`; Level 4 step 3 |
| AC-4 | **RETIRED in v2 → AC-19/AC-21** (verdict rule changed by Q-13..Q-15). Was: Every verdict other than "Cannot be assessed" has ≥ 1 verified non-web citation, and every citation names the paper ID and a location that exists (page/figure/file+sheet+range/file+lines) (spec AC 4) | 10, 13 | `test_citations.py` suite, `test_verdict_without_verified_citation_downgraded`; Level 4 steps 3–4; integration test |
| AC-5 | Citations are links: PDF `file:///…#page=N`, data file URI, or `http(s)` web URL (spec AC 5) | 10, 14 | `test_href_is_file_uri_with_page`, `test_citations_rendered_as_links`; Level 4 step 5 |
| AC-6 | No supplied code is executed during a run (spec AC 6) | 13 | `test_code_never_executed` |
| AC-7 | A paper that fails does not stop the run: its dossier states the failure and stage; the others are reviewed; exit 1 (spec AC 7) | 13, 15 | `test_missing_pdf_failed_dossier_others_continue`, `test_failed_paper_exit_1` |
| AC-8 | `index.html` and `collection.json` report run time, provider, model, LLM calls and tokens (or "not reported") (spec AC 8) | 4, 13, 14 | `test_index_links_every_dossier_and_shows_run_info`, `test_usage_accumulates`; Level 4 step 3 |
| AC-9 | No web server: the console script runs the CLI; provider keys come from `INVESTIGATOR_*` env vars with fallback to headless Claude Code | 2, 3, 15, 16 | `test_resolve_*` (Task 3), `test_priority_from_comma_list`; Level 1 (no FastAPI import remains) |
| AC-10 | Figure pages are sent to the model as images for every provider (CLI via stream-json) | 4, 13 | `test_images_use_stream_json_and_stdin`, `test_anthropic_sends_image_blocks`, `test_openai_sends_input_image`, `test_gemini_sends_image_part`, `test_figure_pages_sent_as_images`; integration test |
| AC-11 | PDF citations use the 1-based PDF page; the quote is verified on that page after soft-hyphen/CRLF normalisation | 6, 10 | `test_normalise_joins_soft_hyphen_and_crlf`, `test_paper_quote_on_page_verified`; Level 4 step 4 |
| AC-12 | Data checks are computed by Python from the files (DSL), and each file is labelled extract / author / documentation / unknown from `sources.csv` | 5, 7, 8, 13 | `test_classifies_by_material_type`, `test_checks.py` suite, `test_data_check_executed_and_cited` |
| AC-13 | A check's result states reported vs computed value and match/mismatch within its tolerance; spreadsheet citations give file, sheet and cell range; CSV citations give file and lines | 8, 10, 14 | `test_mismatch_outside_tolerance`, `test_relative_tolerance`, `test_data_check_citation_requires_executed_check` |
| AC-14 | **RETIRED in v2 → AC-19/AC-24** (web is now also the verification source, Q-13). Was: Web sources (Firecrawl) appear only as context: separately listed, never the only support of a verdict; failures don't stop the run | 10, 11, 13 | `test_web_only_verdict_downgraded`, `test_search_failure_marks_unavailable` |
| AC-15 | Reporting gaps are two separate lists (Problems with citations; Missing information), plus questions and a recommendation with High/Medium/Low confidence and a reason | 9, 12, 13, 14 | `test_full_paper_produces_seven_sections`, `test_dossier_has_seven_sections_in_order` |
| AC-16 | Published corrections are read first and listed in the dossier with what they changed | 5, 12, 13, 14 | `test_correction_reported`; Level 4 step 6 |
| AC-17 | Paper and LLM concurrency are bounded by `paper_concurrency` and `llm_concurrency` | 13 | `test_paper_concurrency_bounded` |
| AC-18 | When papers don't overlap, the collection summary says "No conflicts found" / "No shared data found" and lists the compared papers | 12, 13, 14 | `test_no_conflicts_text` |

| AC-19 | "Supported" / "Partially supported" appear only when the verdict has ≥ 1 verified `external` citation with stance `supports` (quote found verbatim in that source's retrieved text); a claim whose only verified support is the paper, its figures, extracts or author data is "Not independently verified"; every citation names the paper ID and an existing location | 20, 22, 23, 24, 27 | `test_supported_without_external_becomes_niv`, `test_supported_with_external_supports_kept`, `test_internal_only_claim_not_independently_verified`; Level 4 steps 3, 8 |
| AC-20 | Copies of the paper (its DOI, README/sources.csv URLs and DOIs, same title) never count as external; they are listed as excluded | 19, 21, 27 | `test_same_publication_by_doi_url_and_title`, `test_self_refs_excluded`, `test_paper_copy_excluded_from_external`; Level 4 step 8 |
| AC-21 | "Not supported" needs a verified contradicting citation: a mismatched data check, an internal quote/figure with stance contradicts, or a verified external source | 22, 24 | `test_not_supported_by_mismatch_kept`, `test_not_supported_by_matching_check_rejected` |
| AC-22 | For each data-check mismatch (≤ `max_mismatch_searches`) a targeted search runs; a suggested correction appears in section 6 only when ≥ 1 verified external citation gives the value | 20, 21, 22, 23, 24, 25 | `test_mismatch_search_and_suggestion`, `test_suggestion_needs_external_citation`, `test_suggested_corrections_in_section_6` |
| AC-23 | Files in `<paper>/external/` (PDF/TXT/MD) are read and citable as external evidence with page links, also with `--no-web` | 19, 21, 24 | `test_external_folder_files_classified`, `test_local_external_pdf_and_text_loaded`, `test_local_external_document_cited` |
| AC-24 | The dossier lists, per paper, the external queries run and each source with status (ok / excluded + reason / unavailable); `index.html` shows verdict counts including "Not independently verified" and warns when web search is off or every external search failed | 21, 24, 25 | `test_niv_badge_and_external_sources_rendered`, `test_index_warns_when_external_search_failed`, `test_no_web_warns_and_niv` |
| AC-25 | External search volume is bounded by the five new settings | 18, 21 | `test_query_caps_and_unknown_ids_dropped`, `test_source_limit`, `test_external_limits_out_of_range_rejected` |
| AC-26 | `spec.md` and README state the external-verification rule and the `external/` folder | 26 | Task 26 VALIDATE grep |

---

## PLAN CHANGE LOG

| Version | Date | Change | Reason / source |
|---|---|---|---|
| 1 | 2026-12-07 | Initial plan | spec.md rewrite (conversation 2026-12-07) |
| 2 | 2026-12-07 | Claims must be externally verified: Q-13..Q-19, D-11 superseded by D-13, D-14..D-18, AC-4 and AC-14 retired → AC-19..AC-26, EC-21..EC-29, Tasks 18–27, Level 4 steps 8–9, volumes/failure/threat/operability rows | User: "The paper data alone is not enough to say that a claim is valid" + AskUserQuestion answers |
| 2 | 2026-12-07 | Q-6 confirmed (web app deleted); Task 16 done | User: "Delete the web app" |
| 2 | 2026-12-07 | Recorded execution deviations: per-claim assessment failure → "Cannot be assessed" (not paper failure); process-wide PDFium lock (`pdf_text._PDFIUM_LOCK`); `usage_limit_reached` should abort the run like other provider-level errors — **added as Task 28** | execution-report.md deviations 4, 8; Level 4 finding |
| 3 | 2026-12-07 | VD-3: external source limit shared fairly across claims (round-robin); VD-8: Task 22 records the replaced v1 test; VD-1 fix keeps the planned local `external/` bounds | User: "Fair share across claims" (validation report VD-3) |
| 4 | 2026-12-08 | VD-2: the corpus is whatever `Papers/` holds (1 paper since 2026-12-07): Level 4 steps 3, 6, 7 and AC-1 count the papers present; Task 17 live test reviews the first paper; EC-18 stays verified by the 2026-12-07 direct `.xls` read. VD-19: Task 21 text says round-robin. VD-17: EC-21 lists truncated/decorated titles and sibling-host copies | User answers 2026-12-08: "1-paper corpus", "Yes, update it" (validation report VD-2, VD-19) |
| 5 | 2026-12-08 | CR-24: D-13 caps snippet-only external support at "Partially supported" and the dossier counts snippet sources. CR-26: a check that agrees only under a model-set tolerance > 10× the printed precision gets status `approximate` (not `match`) and is cited as neutral (Task 8, AC-13). CR-27/VD-22: EC-27 covers searches that return nothing as well as failures, the warnings name claims left without a web source, and papers with usable `external/` documents don't raise the index banner | User, 2026-12-08: "go with your recommendations" (decisions 1a, 2a, 3a, 4a after code review of 14:20) |

## NOTES

- The working tree holds the APPROVED, uncommitted fix round 5 of the `investigator` feature. The user commits; this pipeline does not.
- LLM `user_message`s in the adapters stay Spanish (existing behaviour); new CLI and dossier text is English (Q-8).
- A full Level 4 run uses real subscription usage (~100–130 calls with `opus`). For a cheaper smoke run set `INVESTIGATOR_CLAUDE_CLI_MODEL=sonnet`.
