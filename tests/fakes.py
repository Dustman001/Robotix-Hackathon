"""Test doubles for the LLM and search boundaries."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from typing import Any

from pydantic import BaseModel

from investigator.domain import (
    Assessment,
    ExtractedFinding,
    FindingExtraction,
    QueryPlan,
    Source,
    SourceJudgement,
)
from investigator.firecrawl import SearchError

ARTICLE = (
    "Resultados\n\nLow-dose aspirin reduced the risk of first myocardial infarction by 44% in male "
    "physicians. Statin therapy lowered LDL cholesterol by about 30% over five years. "
    "Vitamin C cured the common cold in every participant.\n"
)

FINDINGS = [
    ExtractedFinding(
        claim="Aspirin reduced first MI by 44%",
        section="Resultados",
        quote="Low-dose aspirin reduced the risk of first myocardial infarction by 44% in male physicians.",
        kind="result",
    ),
    ExtractedFinding(
        claim="Statins lowered LDL by 30%",
        section="Resultados",
        quote="Statin therapy lowered LDL cholesterol by about 30% over five years.",
        kind="result",
    ),
]

SOURCE_TEXT = (
    "The Physicians' Health Study found that aspirin was associated with a 44 percent reduction "
    "in the risk of myocardial infarction. Bleeding was more common."
)


def default_assessment(user: str) -> Assessment:
    return Assessment(
        judgements=[
            SourceJudgement(
                source_id="S1",
                stance="supports",
                quote=(
                    "aspirin was associated with a 44 percent reduction in the risk of myocardial infarction"
                ),
                rationale="Same effect size.",
            )
        ],
        verdict="supported",
        rationale="A large trial reports the same effect.",
    )


Handler = Callable[[str], BaseModel]


class FakeLLM:
    """Returns canned objects by schema; tracks calls and maximum concurrency."""

    name = "fake"
    model = "fake-model"

    def __init__(
        self,
        *,
        extraction: FindingExtraction | None = None,
        queries: QueryPlan | None = None,
        assess: Callable[[str], Assessment] | None = None,
        errors: dict[type[BaseModel], BaseException] | None = None,
        delay_s: float = 0.0,
        block: asyncio.Event | None = None,
    ) -> None:
        self.extraction = extraction or FindingExtraction(findings=FINDINGS)
        self.queries = queries or QueryPlan(queries=["aspirin myocardial infarction trial"])
        self.assess = assess or default_assessment
        self.errors = errors or {}
        self.delay_s = delay_s
        self.block = block
        self.calls: list[tuple[str, str]] = []
        self.in_flight = 0
        self.max_in_flight = 0
        self.closed = False

    async def generate(self, *, system: str, user: str, schema: type[Any]) -> Any:
        self.calls.append((schema.__name__, user))
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            if self.block is not None:
                await self.block.wait()
            if self.delay_s:
                await asyncio.sleep(self.delay_s)
            if schema in self.errors:
                raise self.errors[schema]
            if schema is FindingExtraction:
                return self.extraction
            if schema is QueryPlan:
                return self.queries
            if schema is Assessment:
                return self.assess(user)
            raise AssertionError(f"unexpected schema {schema}")
        finally:
            self.in_flight -= 1

    async def aclose(self) -> None:
        self.closed = True


class FakeSearch:
    def __init__(
        self,
        sources: list[Source] | None = None,
        *,
        fail: bool = False,
        fail_for: Callable[[str], bool] | None = None,
    ) -> None:
        self.sources = (
            sources
            if sources is not None
            else [
                Source(
                    id="",
                    url="https://phs.example.org/aspirin",
                    title="PHS",
                    content=SOURCE_TEXT,
                    kind="page",
                    truncated=False,
                )
            ]
        )
        self.fail = fail
        self.fail_for = fail_for
        self.queries: list[str] = []
        self.calls = 0

    async def search(self, query: str, limit: int) -> list[Source]:
        self.calls += 1
        self.queries.append(query)
        if self.fail or (self.fail_for is not None and self.fail_for(query)):
            raise SearchError("búsqueda no disponible")
        return [s.model_copy() for s in self.sources]
