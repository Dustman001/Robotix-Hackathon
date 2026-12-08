from typing import Any

import pytest
from pydantic import BaseModel

from investigator.review_models import LLM_OUTPUT_MODELS, ExternalQueryPlan, ExternalSource, WebSource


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
