# Investigator — "How to use it" video script

**Length**: about 6 minutes (narration about 850 words at a relaxed pace)
**Audience**: researchers or reviewers who can run commands in a terminal but have never seen Investigator
**Demo paper**: `Papers/01_Meigs_2008_Type_2_Diabetes`
**Shell on screen**: PowerShell (Windows). Bash equivalents are in the README.

---

## Before you record

**Prepare the output in advance.** A real review takes minutes and the screen would be idle, so
run both reviews beforehand and keep the folders:

```powershell
# Headless Claude Code (default)
uv run investigator review Papers --out demo-claude

# OpenRouter for every stage (the .env lines from README Example 2; the key comes from the file)
$env:INVESTIGATOR_LOCAL_API_KEY = (Get-Content OpenRouter.Key -Raw).Trim()
uv run investigator review Papers --out demo-openrouter
```

On camera, start the command, let it run for a few seconds, then cut to the finished output.

**Keep secrets off screen:**
- Never open `.env`, `OpenRouter.Key` or `D:\firecrawl\.env`. Show `.env.example` instead.
- Don't type `echo $env:INVESTIGATOR_LOCAL_API_KEY` or `Get-ChildItem env:`.
- In the browser, close tabs and bookmarks that show accounts. Hide the bookmarks bar.
- Scenes 3 and 4 show `.env` lines. Show them in an editor on `.env.example`, or on a slide,
  with `sk-or-...` as the key.

**Screen setup:**
- 1920×1080 resolution. Terminal font at 18–20 pt, browser zoom at 125%.
- A short prompt, e.g. `function prompt { "PS> " }` for the session.
- A clean desktop, and notifications off (Windows Focus assist).
- Start Docker Desktop and Firecrawl + SearXNG before you record (scene 5 shows them running).

**Recording:**
- Record each scene as its own clip. Re-takes are easier and the editor can cut on scene
  boundaries.
- Record the narration separately if you prefer, and lay it under the clips.

---

## Scene 1 — Cold open (0:00–0:15)

**On screen**: `demo-claude/01_Meigs_2008_Type_2_Diabetes/dossier.html`, scrolled slowly from
the title to the verdict badges in "3. Evidence check".

**Narration**:
> This is a peer-review dossier for a published paper. No person wrote it: Investigator did. Every
> finding in it links back to its evidence, whether that's a page in the PDF, a cell in a data
> file, or an independent source on the web. In the next few minutes I'll show you how to set it
> up and run it.

---

## Scene 2 — What it does (0:15–0:45)

**On screen**: the README on GitHub, or a simple slide with these five steps as a list:
1. read the paper
2. check figures
3. recompute numbers
4. search for independent evidence
5. write the dossier

**Narration**:
> Point Investigator at a folder of papers. For each one, it reads the PDF and any published
> corrections. A vision model checks the figures. Python recomputes the reported numbers from
> the authors' data files. The program searches the web for independent evidence for each main
> claim. Then it writes a dossier.
>
> Two rules make the dossier trustworthy. First, a citation is kept only if the program can
> confirm it: a quote has to appear word for word on the page it cites. Second, the paper can't
> verify itself. A claim is "Supported" only when an independent source confirms it.
> And any code that comes with a paper is read, never executed.

---

## Scene 3 — Install (0:45–1:15)

**On screen**: terminal.

**Actions**:
```powershell
git clone https://github.com/Dustman001/Robotix-Hackathon.git
cd Robotix-Hackathon
uv sync
Copy-Item .env.example .env
```

**Narration**:
> You need three things: Git, uv (a fast Python package manager) and Docker for web search.
> Clone the repository and run `uv sync`. It installs Python and every dependency into a local
> environment. Then copy `.env.example` to `.env`. Every setting lives there, and every setting
> has a sensible default.

**Note**: cut the `uv sync` progress if it's long.

---

## Scene 4 — Choose a model (1:15–2:30)

**On screen**: README table "3. Choose an LLM" for a few seconds, then three short segments.

**Narration (intro)**:
> Investigator needs a language model. There are three common ways to provide one.

### 4a — Headless Claude Code (default)

**Actions**: terminal: `claude --version`.

**Narration**:
> The default is Claude Code, running headless. If you have a Claude subscription, install
> Claude Code and log in once. That's it: there are no keys to configure, and Investigator
> uses your logged-in session.

### 4b — OpenRouter

**On screen**: editor showing these lines (`.env.example` style, key shown as `sk-or-...`):
```
INVESTIGATOR_LOCAL_BASE_URL=https://openrouter.ai/api/v1
INVESTIGATOR_LOCAL_MODEL=openrouter/free
INVESTIGATOR_LOCAL_SUPPORTS_IMAGES=true
INVESTIGATOR_STAGE_PROVIDERS=claims=local,figures=local,data=local,code=local,queries=local,assess=local,synthesis=local,collection=local
```
Then the terminal:
```powershell
$env:INVESTIGATOR_LOCAL_API_KEY = (Get-Content OpenRouter.Key -Raw).Trim()
```

**Narration**:
> The second option is OpenRouter, which also offers free models. Point the OpenAI-compatible
> provider at OpenRouter, choose a model, and assign the review stages to it. Here, every stage
> uses it. Keep the key out of `.env` if you like: this line loads it from a file for the current
> window only.

### 4c — A local model

**On screen**: terminal with `ollama pull gpt-oss:20b` (already downloaded, so it finishes
quickly). Then the editor:
```
INVESTIGATOR_LOCAL_BASE_URL=http://127.0.0.1:11434/v1
INVESTIGATOR_LOCAL_MODEL=gpt-oss:20b
INVESTIGATOR_STAGE_PROVIDERS=claims=local,queries=local,data=local
```

**Narration**:
> Third, a model on your own machine: Ollama, LM Studio, llama.cpp, or vLLM. The setup is the
> same, with a local address. You can mix providers, too. Here, the mechanical stages
> (extracting claims, planning searches and data checks) run locally, and Claude keeps the
> judgement calls. Before it reads any paper, Investigator checks that the server answers and
> serves the model.

---

## Scene 5 — Web search: Firecrawl + SearXNG (2:30–3:05)

**On screen**: terminal in the Firecrawl folder.

**Actions**:
```powershell
docker compose -f docker-compose.yaml -f docker-compose.searxng.yaml up -d
(Invoke-RestMethod "http://127.0.0.1:8899/search?q=APOE4&format=json").results.Count
```
(The count prints a number greater than 0.)

**Narration**:
> For independent evidence, Investigator searches the web through a self-hosted Firecrawl,
> with SearXNG as its search engine. The README walks through the one-time setup. After that,
> one command starts both. This check should print a number, not zero: if search returns
> nothing, no claim can be independently verified.
>
> No Docker? Run with `--no-web`. Then claims are verified only against the documents you put
> in each paper's `external` folder.

---

## Scene 6 — The papers folder (3:05–3:30)

**On screen**: File Explorer or `tree /F Papers` with the Meigs folder expanded: `paper.pdf`,
`README.md`, `data/`, `supplements/`, plus `sources.csv` at the top level.

**Narration**:
> Papers go in a folder, with one sub-folder per paper. The folder name becomes the paper's ID.
> All you need is `paper.pdf`. Add the data files, supplements and published corrections, and any
> code, when you have them. `sources.csv` says what each file is. That matters because a table
> copied from the paper itself can only check the paper's own arithmetic. It can't confirm a
> claim.

---

## Scene 7 — Run it (3:30–4:00)

**On screen**: terminal.

**Actions**:
```powershell
uv run investigator review Papers --out demo-claude --paper 01_Meigs_2008_Type_2_Diabetes
```
Let it run for 3–5 seconds, then **cut** to the finished output. Show the last two lines
("Reviewed 1 paper(s), 0 failed." and "Open …\index.html"). If needed, take them from the
pre-recorded run.

**Narration**:
> To run a review, give it the papers folder and an output folder. `--paper` limits the run to
> one paper. Leave it out to review the whole collection. A review takes a few minutes per
> paper: the time goes on model calls and web searches.
>
> Exit code 0 means every paper was reviewed. 1 means at least one paper failed, and its
> dossier says why. 2 means a setup problem, such as a bad setting or an unreachable model.

---

## Scene 8 — Read the results (4:00–5:30)

**On screen**: browser. Go slowly; this is the most important scene.

1. **`demo-claude/index.html`** (0:15): the Papers table (status, recommendation, verdict
   counts), then the Run table (provider per stage, LLM calls, tokens).
   > The collection index lists every paper with its recommendation and verdicts. At the bottom,
   > it shows which model served each stage, how many calls it made and how many tokens it used.

2. **Open the dossier → "1. Summary" and "2. Main claims"** (0:15): hover over a claim's quote.
   > Each dossier has seven sections: a summary, then the paper's main claims, each with the
   > exact sentence it comes from.

3. **Click a citation link** (0:15): it opens `paper.pdf` at the cited page. Point at the
   sentence.
   > Click a citation and the PDF opens at that page, and the quote is there word for word.
   > A quote the program couldn't find on the page is dropped, never shown as evidence.

4. **"3. Evidence check"** (0:20): a verdict badge, its rationale, "External evidence" against
   "Paper and data". Show an enforcement note if one exists ("Model verdict … changed to …").
   > Each claim gets a verdict. "Supported" needs an independent source, not the paper or its
   > authors' own data. If the model claims more than the evidence shows, the program downgrades
   > the verdict and says why.

5. **"4. Data and code check"** (0:15): the data-checks table (reported vs. computed vs. status),
   then the Figures cards.
   > Numbers are recomputed with Python from the data files, down to the sheet and the cell
   > range, and compared with what the paper prints. Figures are read by a vision model and
   > checked against the text.

6. **Sections 5–7** (0:10): problems vs. missing information, questions for the authors,
   suggested corrections, and the recommendation with its confidence.
   > Finally, the problems found, the information that's missing, questions for the authors, and
   > a recommendation with its confidence.

---

## Scene 9 — Wrap-up (5:30–6:00)

**On screen**: README, scrolled to "Troubleshooting", then back to the top.

**Narration**:
> If something doesn't work, the Troubleshooting section in the README lists the real error
> messages and how to fix each one. To recap: install with uv, choose a model, start web search,
> put your papers in a folder, and run one command. You get a dossier where every finding can be
> checked in one click. Thanks for watching.

---

## Optional scene — Spanish dossiers (after `dossier-language` ships)

Insert it between scenes 7 and 8. It's about 20 seconds.

**Actions**: `uv run investigator review Papers --out demo-es --language es`, cut, then open the
Spanish dossier.

**Narration**:
> Add `--language es` and the dossier is written in Spanish. The quotes stay in the paper's own
> words, so they can still be checked against the PDF.

Don't record this until the feature is implemented and validated: the flag doesn't exist yet.

---

## Shot checklist

- [ ] Scene 1: the dossier for the cold open
- [ ] Scene 2: the README or the slide
- [ ] Scene 3: clone, `uv sync`, copy `.env.example`
- [ ] Scene 4a: `claude --version`
- [ ] Scene 4b: the OpenRouter lines (on `.env.example` or a slide) and the key-from-file line
- [ ] Scene 4c: Ollama and the local lines
- [ ] Scene 5: `docker compose up` and the search count
- [ ] Scene 6: the papers folder tree
- [ ] Scene 7: the run command, then cut to the final lines
- [ ] Scene 8: the index, the dossier sections, and a citation opening the PDF page
- [ ] Scene 9: Troubleshooting and the outro
- [ ] Final pass: no key, `.env` or account visible in any frame
