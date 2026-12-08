"""End-to-end: the real CLI on one real paper → LangGraph → headless Claude Code (→ Firecrawl if up).

Reviews the first paper in ``Papers/`` (plan v4, VD-2: the corpus may hold one paper or five).
Spends real subscription usage (~15–20 CLI calls and ~17 searches). Skips when ``Papers/``
(gitignored) has no paper or the ``claude`` CLI is missing. Web assertions apply only when
Firecrawl answers.
"""

import json
import os
import shutil
from pathlib import Path
from typing import Any

import httpx
import pytest

from investigator import cli, quotes
from investigator.collection import PaperInput, discover
from investigator.pdf_text import extract_pages

pytestmark = pytest.mark.integration

ROOT = Path(__file__).resolve().parents[2]
PAPERS = ROOT / "Papers"


def _first_paper() -> PaperInput | None:
    if not PAPERS.is_dir():
        return None
    papers = [p for p in discover(PAPERS) if p.pdf is not None]
    return papers[0] if papers else None


PAPER = _first_paper()
PAPER_ID = PAPER.paper_id if PAPER else ""
FIRECRAWL_URL = os.environ.get("INVESTIGATOR_FIRECRAWL_URL", "http://localhost:3002")


def _firecrawl_up() -> bool:
    try:
        return httpx.get(f"{FIRECRAWL_URL}/", timeout=5).status_code == 200
    except httpx.HTTPError:
        return False


@pytest.mark.skipif(PAPER is None, reason="no paper with paper.pdf in Papers/")
@pytest.mark.skipif(shutil.which("claude") is None, reason="claude CLI not installed")
def test_review_one_real_paper(tmp_path: Path) -> None:
    assert PAPER is not None
    web = _firecrawl_up()
    args = ["review", str(PAPERS), "--paper", PAPER_ID, "--out", str(tmp_path)]
    if not web:
        args.append("--no-web")
    assert cli.main(args) == 0

    dossier: dict[str, Any] = json.loads((tmp_path / PAPER_ID / "dossier.json").read_text(encoding="utf-8"))
    collection: dict[str, Any] = json.loads((tmp_path / "collection.json").read_text(encoding="utf-8"))
    assert dossier["status"] == "ok", dossier["error"]
    assert 3 <= len(dossier["claims"]) <= 7
    assert dossier["summary_words"] <= 150
    assert dossier["recommendation"] in {"Accept", "Minor revision", "Major revision", "Reject"}
    assert dossier["confidence"] in {"High", "Medium", "Low"}

    # Every verdict other than "Cannot be assessed" rests on at least one verified non-web citation.
    for v in dossier["verdicts"]:
        if v["verdict"] != "Cannot be assessed":
            assert any(c["kind"] != "web" for c in v["citations"]), v

    # Plan v2 (D-13): "Supported" / "Partially supported" need a verified independent source that
    # supports the claim; that source was retrieved, is usable, and is not the paper itself.
    external = {x["id"]: x for x in dossier["external"]}
    doi = PAPER.doi  # this paper's DOI (README)
    assert doi, "the paper's README should give its DOI"
    supported = [v for v in dossier["verdicts"] if v["verdict"] in ("Supported", "Partially supported")]
    for v in supported:
        backing = [c for c in v["citations"] if c["kind"] == "external" and c["stance"] == "supports"]
        assert backing, v
        for c in backing:
            source = external[c["label"].split(" · ")[0]]
            assert source["status"] == "ok" and doi not in source["url"].lower(), source
    if not web:
        assert not supported, "without web search and without external/ nothing can be Supported"

    # Independent re-check: every paper citation's quote is on its page.
    pages = extract_pages(PAPERS / PAPER_ID / "paper.pdf").pages
    paper_cites = [c for v in dossier["verdicts"] for c in v["citations"] if c["kind"] == "paper"]
    paper_cites += [c["citation"] for c in dossier["claims"] if c["citation"]]
    assert paper_cites
    for c in paper_cites:
        if "paper.pdf" in c["label"]:
            page_text = pages[c["page"] - 1]
            assert quotes.evidence_span(c["quote"].strip("… "), page_text) is not None, c

    # Data checks ran when the paper supplies data; figures went to the vision model.
    data = PAPER.by_role("data")
    if data:
        assert any(r["status"] in {"match", "mismatch", "computed"} for r in dossier["checks"])
    if any(f.kind == "extract" for f in data):
        assert any(r["data_kind"] == "extract" for r in dossier["checks"])
    if dossier["figures"]:
        assert any(f["observation"] for f in dossier["figures"])

    index = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert f'href="{PAPER_ID}/dossier.html"' in index
    assert collection["run"]["llm_calls"] > 0
    if web:
        assert collection["run"]["firecrawl_calls"] > 0
        assert dossier["external_queries"] and collection["run"]["external_searches"] > 0
