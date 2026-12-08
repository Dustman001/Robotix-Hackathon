# The problem
Before a paper is published, a few experts review it, but they rarely have time to re-run the code or check every number. Errors slip through, and reviews often don't show where the evidence is, so no one can easily verify them.

# Your challenge

Build an AI system that reviews scientific papers. For each paper in a collection, your system reads the paper, its supplementary data, and its code (when provided), checks whether the evidence supports the main claims, and produces a review dossier in which every finding points back to its exact source.

# Examples
The example papers are in `Papers/` (relative to the repository root). The system must accept any folder with the same layout, not only this one:

- `<papers-folder>/sources.csv`: one row per file, with `file`, `material_type`, `source_url`, `description` and `sha256`.
- `<papers-folder>/<paper-id>/`: one folder per paper. The folder name is the paper ID used in citations (for example `01_Meigs_2008_Type_2_Diabetes`).
  - `paper.pdf`: the published paper (required).
  - `README.md`: DOI, links, and notes on what data is or isn't available (optional).
  - `data/`: data files: CSV, XLSX/XLS, R data (`.rda`), documentation (optional).
  - `supplements/`: supplementary PDFs and published corrections (optional).
  - Code files, when supplied, anywhere in the paper's folder (optional).
  - `external/`: independent documents (PDF, TXT, MD) to verify the claims against, such as a replication, meta-analysis, guideline or registry entry (optional).

# What your system must do

1) Review every paper.
2) Check methods, results, figures, tables, and supplements against the paper's main claims. Read published corrections (`material_type` "Correction PDF", or files in `supplements/` that are corrections) first, and review the corrected version: a value that a correction fixes is not reported as a problem; the dossier notes that the correction exists and what it changed.
3) Check the data and code. When data tables or code are supplied, check whether they support or reproduce the reported results (data by recomputing from the files; code by reading it, never by running it). Keep two kinds of data apart, using `material_type` in `sources.csv`:
   - Extracts from the publication ("Extract from publication"): numbers copied from the paper's own tables or figures. Checking them only shows the extract matches the paper; use them for recomputation (totals, percentages, statistics), never as independent confirmation of a claim.
   - Author data (author tables or workbooks, processed study data): independent evidence that can support or contradict a claim.
   The dossier's "Data and code check" says which kind each file is.
4) Trace every finding. Cite the paper ID and exact location for every claim your review makes:
   - In a PDF: the PDF page number (1 = first page of the file), plus section, figure or table when there is one. The printed journal page may be added in parentheses, but the PDF page is what the link opens.
   - In a spreadsheet: file, sheet and cell or cell range (for example `data/supplementary_table_02.xlsx`, sheet `S2`, `B4:B20`).
   - In a CSV or code file: file and line.
   - In R data: file and object name (and column, when relevant).
5) Write one dossier per paper, then a short summary of the whole collection.

# The review dossier (one per paper)
**preferably in html with the necessary links to show traceability.**

1) Summary: what the paper claims, in 150 words or fewer
2) Main claims: the paper's key claims, numbered, 3 to 7 of them
3) Evidence check: for each claim, a verdict (Supported / Partially supported / Not supported / Not independently verified / Cannot be assessed) with citations. A claim is valid only when independent external evidence confirms it (a web search result or a document in `external/`, never the paper itself, a copy of it, or its authors' own data): the paper's text, figures and data alone give at most "Not independently verified". A data check that does not match can make a claim "Not supported"; when an independent source gives the correct value, it is offered to the authors as a suggested correction in section 6.
4) Data and code check: what was verified, what failed, and what could not be run
5) Reporting gaps, in two separate lists:
   - Problems: errors or inconsistencies found in what the paper reports (a number that doesn't match its table, a figure that contradicts the text), each with citations.
   - Missing information: things the paper doesn't report that a reader would need to verify a claim (sample sizes, a method detail, unavailable data).
6) Questions for the authors
7) Recommendation: Accept / Minor revision / Major revision / Reject, with a confidence level of High, Medium or Low and one sentence on why

# Technology

- Python, with LangGraph to orchestrate the agents.
- A command-line batch run, no web server: `investigator review <papers-folder> --out <output-folder>` reviews every paper folder and writes static HTML: one dossier per paper plus an `index.html` with the collection summary and links to each dossier. The output opens in a browser from disk, with no server.
- Firecrawl (self-hosted in Docker, with SearXNG as its search backend) for web search, with two uses. Context: fetch supplementary files linked from a paper's README, find published corrections or retractions, and find related literature for the collection summary's "further evidence needed"; context pages are never the basis of a verdict. External verification: search for independent evidence for each main claim and for the true value behind each data mismatch; these sources are the only basis for "Supported" and "Partially supported". Web and external sources are cited separately from the paper's own evidence.
- Numbers are checked by Python code (pandas, pyreadr for R data), not by the LLM. The LLM decides what to check; the code computes it.
- Code supplied with a paper is never executed. It is read and checked against the methods (does it do what the paper says?), and the dossier's "Data and code check" lists it under "could not be run". Data files are only parsed, never executed (`.rda` is read with pyreadr, without R).
- Figures are checked with a vision model: when a paper has figures, each figure is extracted as an image (with its page number and caption) and sent to a vision-capable model, which compares what the figure shows with what the text and data claim. Figure citations point to the figure number and page.
- PDFs are parsed locally with page numbers kept, so every citation can point to a page.

# Collection summary

After all dossiers are complete, summarize the collection: conflicting findings across papers, studies that share the same data, and what further evidence is needed. When the papers don't overlap, "No conflicts found" and "No shared data found" are valid answers; say which papers were compared.

# Acceptance criteria

1) One run of `investigator review Papers --out <folder>` produces one HTML dossier for each of the 5 example papers, plus an `index.html` with the collection summary that links to every dossier.
2) Every dossier has all 7 sections, in order.
3) Every summary is 150 words or fewer, and every paper has 3 to 7 main claims.
4) Every verdict other than "Cannot be assessed" has at least one citation, and every citation names the paper ID and a location that exists (a page in the PDF, a figure or table number in the paper, a file and sheet/cell or line in the paper's folder).
5) Citations are links: to the page of the local PDF, to the data file, or to the web source.
6) No supplied code is executed during the run.
7) A paper that fails does not stop the run: its dossier says what failed, and the other papers are still reviewed.
8) `index.html` reports the run time and the LLM calls used (provider, model, tokens when the provider reports them).
