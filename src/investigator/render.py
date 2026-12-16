"""Static HTML output: one dossier per paper and the collection ``index.html``.

Autoescaping is on and no template marks text ``|safe``: paper and model text is untrusted
(plan: Threat considerations, "HTML output"). Links come only from ``Citation.href`` and the
hrefs built in :mod:`investigator.citations`. Files are written atomically (tmp + replace).

Labels come from :mod:`investigator.i18n` in the dossier's (or run's) language: templates call
``tr(key)`` for catalog text and ``lbl(value)`` for enum display labels; both return plain ``str``
(never ``Markup``), so autoescaping still applies. CSS classes keep the English enum values.
"""

from __future__ import annotations

import json
import os
from collections import Counter
from functools import partial
from pathlib import Path

from jinja2 import Environment, PackageLoader, StrictUndefined, select_autoescape

from investigator.citations import href_for_url
from investigator.i18n import Language, kind_labels, label, sections, t, web_purpose
from investigator.review_models import CollectionSummary, Dossier, RunInfo

# The English titles and kind labels (kept for callers and tests that import them)
SECTIONS = sections("en")
KIND_LABELS = kind_labels("en")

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


def _language_vars(language: Language) -> dict[str, object]:
    """Template variables for one language: ``lang``, ``tr`` (catalog text), ``lbl`` (enum labels),
    ``purpose`` (web source purposes)."""
    return {
        "lang": language,
        "tr": partial(t, language),
        "lbl": partial(label, language),
        "purpose": partial(web_purpose, language),
    }


def dossier_html(dossier: Dossier) -> str:
    language = dossier.language
    return _env.get_template("dossier.html").render(
        d=dossier,
        sections=sections(language),
        kind_labels=kind_labels(language),
        verdict_class=_verdict_class,
        **_language_vars(language),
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
        summary=summary, rows=rows, run=run, verdict_class=_verdict_class, **_language_vars(run.language)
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
