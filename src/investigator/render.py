"""Static HTML output: one dossier per paper and the collection ``index.html``.

Autoescaping is on and no template marks text ``|safe``: paper and model text is untrusted
(plan: Threat considerations, "HTML output"). Links come only from ``Citation.href`` and the
hrefs built in :mod:`investigator.citations`. Files are written atomically (tmp + replace).
"""

from __future__ import annotations

import json
import os
from collections import Counter
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined, select_autoescape

from investigator.citations import href_for_url
from investigator.review_models import CollectionSummary, Dossier, RunInfo

SECTIONS = (
    "1. Summary",
    "2. Main claims",
    "3. Evidence check",
    "4. Data and code check",
    "5. Reporting gaps",
    "6. Questions for the authors",
    "7. Recommendation",
)

KIND_LABELS = {
    "extract": "extract from the publication (recomputation only)",
    "author": "author data",
    "documentation": "documentation",
    "unknown": "unknown kind (not in sources.csv)",
}

_env = Environment(
    loader=PackageLoader("investigator", "report_templates"),
    autoescape=select_autoescape(["html"]),
    undefined=StrictUndefined,
    trim_blocks=True,
    lstrip_blocks=True,
)
_env.filters["web_href"] = href_for_url


def write_atomic(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.replace(tmp, path)


def dossier_html(dossier: Dossier) -> str:
    return _env.get_template("dossier.html").render(
        d=dossier, sections=SECTIONS, kind_labels=KIND_LABELS, verdict_class=_verdict_class
    )


def write_dossier(dossier: Dossier, out_dir: Path) -> Path:
    folder = out_dir / dossier.paper_id
    write_atomic(folder / "dossier.json", dossier.model_dump_json(indent=2))
    html_path = folder / "dossier.html"
    write_atomic(html_path, dossier_html(dossier))
    return html_path


def _verdict_class(verdict: str) -> str:
    return verdict.lower().replace(" ", "-")


def index_html(summary: CollectionSummary, dossiers: list[Dossier], run: RunInfo) -> str:
    rows = []
    for d in dossiers:
        counts = Counter(v.verdict for v in d.verdicts)
        rows.append({"d": d, "counts": dict(counts)})
    return _env.get_template("index.html").render(
        summary=summary, rows=rows, run=run, verdict_class=_verdict_class
    )


def write_index(summary: CollectionSummary, dossiers: list[Dossier], run: RunInfo, out_dir: Path) -> Path:
    payload = {
        "run": run.model_dump(mode="json"),
        "summary": summary.model_dump(mode="json"),
        "papers": [
            {
                "paper_id": d.paper_id,
                "title": d.title,
                "status": d.status,
                "error": d.error,
                "recommendation": d.recommendation,
                "confidence": d.confidence,
                "dossier": f"{d.paper_id}/dossier.html",
            }
            for d in dossiers
        ],
    }
    write_atomic(out_dir / "collection.json", json.dumps(payload, indent=2))
    path = out_dir / "index.html"
    write_atomic(path, index_html(summary, dossiers, run))
    return path
