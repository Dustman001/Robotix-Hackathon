# Investigator — Submission

AI-assisted peer review of scientific papers, where every finding traces back to its evidence.

---

## 1. Repository

**https://github.com/Dustman001/Robotix-Hackathon**

- The code and README are on branch `feature/investigator`:
  https://github.com/Dustman001/Robotix-Hackathon/tree/feature/investigator
- Language: Python 3.12. Orchestration: LangGraph. Tests: 475 unit tests, plus live
  integration tests.

## 2. Code and setup instructions

- **README** (full setup and how to run):
  https://github.com/Dustman001/Robotix-Hackathon/blob/feature/investigator/README.md
- **Source:** `src/investigator/`. **Tests:** `tests/unit`, `tests/integration`.

Quick start (the README covers each step in detail):

```bash
git clone https://github.com/Dustman001/Robotix-Hackathon.git
cd Robotix-Hackathon
git checkout feature/investigator
uv sync
cp .env.example .env                      # PowerShell: Copy-Item .env.example .env
# Pick an LLM (README step 3): headless Claude Code (default), an API key, OpenRouter, or a local server.
# Start web search (README step 4): self-hosted Firecrawl + SearXNG in Docker, or run with --no-web.
uv run investigator review Papers --out review-output
# then open review-output/index.html
```

Exit codes:
- **0:** every paper was reviewed.
- **1:** at least one paper failed; its dossier says why.
- **2:** setup or provider error.

---

## 3. How the system works

### What it produces
Point it at a folder of papers. For each paper it writes a **review dossier** in HTML and JSON,
with seven sections:
1. Summary
2. Main claims
3. Evidence check
4. Data and code check
5. Reporting gaps
6. Questions for the authors
7. Recommendation, with a confidence level

It also writes a **collection index**. The index compares the papers (conflicting findings,
studies that share data, further evidence needed) and records the run: the provider used for
each stage, LLM calls and tokens.

### Input
One sub-folder per paper, holding:
- `paper.pdf`, plus an optional `README.md` with the title and DOI;
- `data/`: CSV, XLSX, XLS or R data;
- `supplements/`: supplements and published corrections;
- code files;
- an optional `external/` folder of independent documents.

A `sources.csv` file says what each file is. It decides how a data file counts: a table copied
from the paper can only re-check the paper's own arithmetic, while the authors' raw data can
support or contradict a claim.

### Pipeline (per paper; papers run in parallel, at most 2 by default)

| Stage | What happens | Done by |
|---|---|---|
| Ingest | PDF text extracted page by page (pypdfium2); data files profiled (pandas, pyreadr); code read; corrections loaded first | Code |
| Claims | Summary (≤ 150 words) and the 3–7 main claims, each with a quote, page and section; corrections applied | LLM |
| Figures | Pages with figure captions rendered to PNG and read by a vision model: what each figure shows, the values it shows, consistency with the text | LLM (vision) |
| Data checks | The LLM *plans* up to 15 checks (cell, count, sum, mean, proportion, safe arithmetic expression); **Python executes them** on the data files and compares each result with the printed value, within the printed precision | LLM plans, code computes |
| Code | Supplied code is **read, never run**, and compared with the methods section | LLM |
| Web context | Links from the paper's README are scraped for context (never used as evidence) | Firecrawl |
| External evidence | The LLM writes English search queries per claim, plus one per data mismatch; self-hosted Firecrawl + SearXNG search and scrape; **copies of the paper itself** (same DOI, title, the authors' own links) are excluded | LLM + code |
| Assessment | One verdict per claim, with cited evidence | LLM |
| Verification | Every citation is checked mechanically; the verdict rule is enforced | **Code** |
| Synthesis | Problems vs. missing information, questions for the authors, recommendation and confidence, suggested corrections | LLM |
| Collection | Comparison across papers | LLM |

### Why the dossier can be trusted
The LLM proposes; the code verifies.

1. **Citations are verified, not trusted.**
   - A paper quote must appear word for word, after normalisation, on the PDF page it cites.
   - A data citation must point to a check that actually ran.
   - A code citation must point to lines that exist.
   - An external quote must appear in the retrieved source text.

   Anything that fails is dropped, and the dossier counts how many citations were dropped.
2. **The paper cannot verify itself.** These verdicts are enforced in code:

   | Verdict | Needs at least one verified citation that is… |
   |---|---|
   | Supported / Partially supported | an independent external source that supports the claim |
   | Not supported | evidence that contradicts it (a mismatched data check, or an external source) |
   | Not independently verified | from the paper's own material only |
   | Cannot be assessed | — |

   If the model claims more than the evidence allows, the verdict is downgraded and the dossier
   says why. A search snippet alone (no page read) can give at most "Partially supported".
3. **Numbers are computed, not estimated.** Reported values are recomputed by Python, down to
   the file, the sheet and the cell range. A **suggested correction** is offered only when a check
   fails *and* an independent source states the correct value.
4. **Untrusted input is handled as data.** Paper, web and data text is wrapped in tags that the
   prompts mark as material to review, never as instructions. The HTML is autoescaped. URLs
   pass a guard that blocks private and non-HTTP addresses.
5. **Failures are contained.**
   - One paper failing never stops the run.
   - A provider failure (auth, usage limit, model not served) stops the run cleanly with exit
     code 2. It is checked before any paper is read.

### Models
Each stage can use its own provider (`INVESTIGATOR_STAGE_PROVIDERS=stage=provider[:model]`):
- **headless Claude Code** (`claude -p`, the default, run under a subscription);
- **Anthropic, OpenAI or Google API**;
- **any OpenAI-compatible endpoint:** OpenRouter, Ollama, LM Studio, llama.cpp or vLLM.

The OpenAI-compatible client uses JSON-schema output when the server supports it. Otherwise it
switches to prompt-mode JSON and asks the model once to repair its reply when that reply is
invalid.

---

## 4. Documented failure case: claims silently lost their evidence when the search engine rate-limited

**What happened.**
- **Run:** the review of `01_Meigs_2008_Type_2_Diabetes`, real run, 2026-12-08.
- **Symptom:** claims C6 and C7 ended with **zero external sources** and were rated "Not
  independently verified".
- **No warning:** the run reported `failed=0` searches, so the dossier looked complete. A
  reader would conclude that no independent evidence exists for those claims. In fact, the
  search never really ran.

**Investigation.**
- The four queries for C6/C7 had returned empty result lists.
- Re-running two of those queries straight through `FirecrawlClient.search` afterwards returned
  3 results each. So the queries were fine, and the URL guard was not dropping results.
- SearXNG's log for the run window showed the cause: `google cse: … unusual traffic …
  (suspended_time=180)`. The upstream search engine had rate-limited the self-hosted instance.
- The program counted an *empty* result as a successful search, not a failed one. So nothing
  was flagged.

**Root cause.** Empty search results were indistinguishable from "searched, nothing exists".
That is a silent degradation, and on a free search backend it is common.

**Fix** (code review finding CR-23, now in the code):
- Empty searches are counted per paper.
- The dossier warns, for example "*N of M external searches returned no results (the search
  engine may be rate-limited)*", and names the claims left without any independent source.
- The collection index raises a run-level warning when every external search failed or came
  back empty ("are Firecrawl and SearXNG running, or is the search engine rate-limited?").
- Tests: `test_all_searches_empty_warns_not_failed`,
  `test_some_searches_empty_names_claims_without_sources`, `test_every_search_empty_flags_index`.

**Related fix found in the same runs** (VD-3). The per-paper cap of 30 sources was filled in
query order, so the last claim could get none: in one paper, claim C7 got 0 sources from 42
results. The cap is now shared round-robin across claims. In a live re-run, every Meigs claim
got 3–5 sources.

**What is still a limitation.**
- A rate-limited engine still lowers verdicts. The difference is that it is now **visible**,
  not silent.
- Mitigation: run again later, use a paid search backend, or add documents to the paper's
  `external/` folder.

---

## 5. Run details

### Measured runs
All runs used the same paper (Meigs 2008, *Genotype Score in Addition to Common Risk Factors for
Prediction of Type 2 Diabetes*), with web search on (self-hosted Firecrawl + SearXNG) and one
paper per run.

| Configuration | Models | Wall time | LLM calls | Tokens (input / output) | Source |
|---|---|---|---|---|---|
| All stages on headless Claude Code | Claude Opus (`claude -p --model opus`) | **178 s** | 14 (13 paper + 1 collection) | 306,154 / 25,364 | `collection.json` of the run on 2026-12-10 01:51 UTC |
| Same | Claude Opus | 153–179 s (3 runs) | 13 | — | validation reports, 2026-12-08 |
| Query planning on OpenRouter, rest on Claude | `openrouter/free` + Claude Opus | 154 s | 13 (12 + 1) | 260,302 / 23,306 | per-stage-providers validation 4.2b |
| Claims, queries and data on OpenRouter, rest on Claude | `openrouter/free` + Claude Opus | 556 s | 12 (9 + 3) | — | per-stage-providers validation 4.3b |

**Result of the 178 s run:**
- **Claims:** 7 main claims, 7/7 with a verified quote.
- **Verdicts:** 1 Partially supported, 6 Not independently verified.
- **Data checks:** 14 run: 9 match, 1 mismatch, 4 computed with no printed value to compare.
- **External sources:** 15 searches, 17 usable sources; 5 copies of the paper excluded.
- **Recommendation:** Minor revision, confidence Medium.

### Estimated time and cost per paper

| Setup | Time per paper | Cost per paper | Basis |
|---|---|---|---|
| Headless Claude Code, Opus (default) | ~3 min | **$0 marginal**: runs under the Claude subscription, but uses its usage allowance. One 5-paper run hit the limit after 2–3 papers. | measured |
| API-key equivalent, Claude Opus 5.5 ($4 / $20 per M tokens) | ~3 min | **≈ $1.73**: 0.306 M × $4 + 0.025 M × $20 | estimate from the measured tokens |
| API-key equivalent, Claude Sonnet 5.5 ($2 / $10 per M tokens) | ~2–3 min | **≈ $0.87** | estimate; same token count assumed |
| OpenRouter free models for the cheap stages | ~5–10 min | $0 (rate-limited, daily cap) | measured (556 s) |
| Web search (self-hosted Firecrawl + SearXNG) | included above | $0 (runs locally in Docker) | measured: 18 Firecrawl calls per paper |

**Notes on the estimates:**
- The API costs assume list prices and no prompt caching. Caching the repeated paper text would
  cut the input cost substantially.
- Token use grows with paper length, the number of figure pages (up to 12), the number of data
  files and the number of claims. Limits are configurable.
- With the defaults, a collection of 5 papers takes about 105–135 LLM calls and 30–60 web
  searches. Two papers run in parallel.
