from typing import Any

import pytest
from pydantic import BaseModel

from investigator.domain import LLM_OUTPUT_MODELS, Assessment, Finding, SourceJudgement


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
def test_llm_schemas_have_no_unsupported_keywords(model: type[BaseModel]) -> None:
    schema = model.model_json_schema()
    nodes = _walk(schema)
    assert not any("anyOf" in n or "oneOf" in n for n in nodes)
    objects = [n for n in nodes if n.get("type") == "object"]
    assert objects
    assert all(n.get("additionalProperties") is False for n in objects)
    assert all(set(n.get("required", [])) == set(n.get("properties", {})) for n in objects)


def test_round_trip() -> None:
    a = Assessment(
        judgements=[SourceJudgement(source_id="S1", stance="supports", quote="q", rationale="r")],
        verdict="supported",
        rationale="ok",
    )
    assert Assessment.model_validate_json(a.model_dump_json()) == a
    f = Finding(id="F1", claim="c", section="s", quote="q", kind="result", span=(1, 2), quote_located=True)
    assert Finding.model_validate(f.model_dump(mode="json")) == f
