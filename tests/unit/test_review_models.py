from typing import Any

import pytest
from pydantic import BaseModel

from investigator.review_models import (
    LLM_OUTPUT_MODELS,
    Dossier,
    ExternalQueryPlan,
    ExternalSource,
    RunInfo,
    WebSource,
)


def _walk(schema: Any) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if isinstance(schema, dict):
        out.append(schema)
        for v in schema.values():
            out.extend(_walk(v))
    elif isinstance(schema, list):
        for v in schema:
            out.extend(_walk(v))
    return out


@pytest.mark.parametrize("model", LLM_OUTPUT_MODELS)
def test_llm_schemas_forbid_extra_and_have_no_optional_unions(model: type[BaseModel]) -> None:
    nodes = _walk(model.model_json_schema())
    assert not any("anyOf" in n or "oneOf" in n for n in nodes)
    objects = [n for n in nodes if n.get("type") == "object"]
    assert objects
    assert all(n.get("additionalProperties") is False for n in objects)
    assert all(set(n.get("required", [])) == set(n.get("properties", {})) for n in objects)


def test_web_source_text_not_serialised() -> None:
    w = WebSource(id="W1", url="https://x.org", title="t", purpose="p", text="long scraped text", status="ok")
    assert "long scraped text" not in w.model_dump_json()


def test_external_query_plan_is_an_llm_schema() -> None:
    assert ExternalQueryPlan in LLM_OUTPUT_MODELS


def test_external_source_text_not_serialised() -> None:
    x = ExternalSource(
        id="X1",
        origin="web",
        url="https://x.org",
        title="t",
        kind="page",
        status="ok",
        text="long scraped page text",
        pages=["page one text"],
    )
    dumped = x.model_dump_json()
    assert "long scraped page text" not in dumped and "page one text" not in dumped


def test_old_dossier_and_run_json_without_language_load_as_english() -> None:
    # EC-7: dossier.json / collection.json written before dossier-language still validate
    dossier = Dossier.model_validate({"paper_id": "01_A", "title": "A", "status": "ok"})
    run = RunInfo.model_validate(
        {
            "started_at": "2026-12-01T10:00:00+00:00",
            "duration_s": 1.0,
            "provider": "p",
            "model": "m",
            "llm_calls": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "tokens_reported": False,
            "firecrawl_calls": 0,
            "web_enabled": False,
            "web_all_failed": False,
            "papers_ok": 1,
            "papers_failed": 0,
        }
    )
    assert dossier.language == "en" and run.language == "en"
