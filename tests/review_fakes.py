"""Test doubles for the review pipeline: an LLM keyed by schema, and a web client."""

from __future__ import annotations

import asyncio
import re
from collections.abc import Callable, Sequence
from typing import Any

from pydantic import BaseModel
from review_fixtures import spec

from investigator.domain import Source
from investigator.firecrawl import SearchError
from investigator.llm.base import ImageInput, Usage
from investigator.review_models import (
    ClaimAssessment,
    ClaimsExtraction,
    CodeNote,
    CodeReview,
    CollectionSynthesis,
    CorrectionNote,
    DataCheckPlan,
    DossierSynthesis,
    ExternalQuery,
    ExternalQueryPlan,
    ExtractedClaim,
    FigureObservation,
    FigureReading,
    GapItem,
    LLMCitation,
)

# An independent source the fake web returns for every search; the fake assessment quotes it.
EXTERNAL_URL = "https://journal.example.org/independent-replication"
EXTERNAL_QUOTE = "An independent cohort of 5,000 adults confirmed the modest gain in the C statistic."
EXTERNAL_TEXT = ("Background of the replication study. " * 20) + EXTERNAL_QUOTE + (" Further text." * 20)
# A copy of the paper itself (same title as make_paper's README): must be excluded.
PAPER_COPY_URL = "https://pubmed.example.org/12345/"
PAPER_COPY_TITLE = "Genotype Score and Diabetes"

_EXTERNAL_BLOCK = re.compile(r'<external id="(X\d+)"[^>]*>(.*?)</external>', re.DOTALL)
_CLAIM_ID = re.compile(r"^(C\d+):", re.MULTILINE)

CLAIMS = ClaimsExtraction(
    summary="The paper reports that a genotype score predicts diabetes but adds little to clinical factors.",
    claims=[
        ExtractedClaim(
            text="The C statistic rose from 0.534 to 0.581 with the score.",
            quote="The C statistic was 0.581 with the score and 0.534 without it.",
            page=2,
            section="Results",
            printed_page="",
        ),
        ExtractedClaim(
            text="The genotype score is associated with diabetes risk.",
            quote="The genotype score was associated with an increased risk of diabetes in this cohort.",
            page=1,
            section="Abstract",
            printed_page="",
        ),
        ExtractedClaim(
            text="The score adds little to clinical risk factors.",
            quote="The score added little to clinical risk factors for prediction.",
            page=3,
            section="Discussion",
            printed_page="",
        ),
    ],
    corrections=[],
)

FIGURES = FigureReading(
    figures=[
        FigureObservation(
            figure_label="Figure 1",
            shows="Incidence by genotype score group",
            values=["41/605"],
            consistent_with_text="yes",
            issue="",
            claim_ids=["C2"],
        )
    ]
)

DATA_PLAN = DataCheckPlan(
    checks=[
        spec("cases", op="cell", cell="D2", has_reported_value=True, reported_value=41, reported_text="41"),
        spec("at_risk", op="cell", cell="C2"),
        spec("pct", op="expression", expression="cases / at_risk * 100"),
    ]
)


def cite(kind: str, ref: str, *, page: int = -1, quote: str = "", stance: str = "neutral") -> LLMCitation:
    return LLMCitation(kind=kind, ref=ref, page=page, quote=quote, stance=stance)  # type: ignore[arg-type]


def external_id_with(user: str, needle: str = EXTERNAL_QUOTE) -> str:
    """The id of the first <external> block in the prompt whose text contains ``needle``."""
    return next((m.group(1) for m in _EXTERNAL_BLOCK.finditer(user) if needle in m.group(2)), "")


def default_assess(user: str) -> ClaimAssessment:
    citations = [
        cite(
            "paper", "paper.pdf", page=2, quote="The C statistic was 0.581 with the score", stance="supports"
        ),
        cite("data_check", "cases", stance="supports"),
        cite("figure", "FIG-p2-1", stance="supports"),
        cite(
            "paper",
            "paper.pdf",
            page=2,
            quote="A sentence that is not in the paper at all",
            stance="supports",
        ),
    ]
    xid = external_id_with(user)
    if xid:
        citations.append(cite("external", xid, quote=EXTERNAL_QUOTE, stance="supports"))
    return ClaimAssessment(
        verdict="Supported",
        rationale="The results page reports it, the counts recompute and an independent cohort confirms it.",
        citations=citations,
    )


def default_queries(user: str) -> ExternalQueryPlan:
    return ExternalQueryPlan(
        queries=[
            ExternalQuery(claim_id=cid, check_id="", query=f"independent evidence for {cid}")
            for cid in _CLAIM_ID.findall(user)
        ]
    )


SYNTHESIS = DossierSynthesis(
    problems=[
        GapItem(
            description="The incidence figure is not broken down by age.",
            citations=[cite("figure", "FIG-p2-1")],
        )
    ],
    suggested_corrections=[],
    missing_information=["The number of participants lost to follow-up is not reported."],
    questions=["How were missing genotypes handled?"],
    recommendation="Minor revision",
    confidence="Medium",
    confidence_reason="Data extracts recompute, but no participant-level data were available.",
)

COLLECTION = CollectionSynthesis(
    compared_papers=[], conflicts=[], shared_data=[], further_evidence=["Replication."]
)

CODE = CodeReview(
    notes=[
        CodeNote(
            file="code/analysis.py",
            line_start=2,
            line_end=2,
            matches_methods="no",
            note="Calls os.system; unrelated to the methods.",
            claim_ids=["C1"],
        )
    ]
)


class ReviewFakeLLM:
    name = "fake"
    model = "fake-model"

    def __init__(
        self,
        *,
        claims: ClaimsExtraction | Callable[[int], ClaimsExtraction] = CLAIMS,
        assess: Callable[[str], ClaimAssessment] = default_assess,
        queries: Callable[[str], ExternalQueryPlan] = default_queries,
        synthesis: Callable[[str], DossierSynthesis] = lambda user: SYNTHESIS,
        data_plan: DataCheckPlan = DATA_PLAN,
        errors: dict[type[BaseModel], BaseException] | None = None,
        delay_s: float = 0.0,
    ) -> None:
        self.claims = claims
        self.assess = assess
        self.queries = queries
        self.synthesis = synthesis
        self.data_plan = data_plan
        self.errors = errors or {}
        self.delay_s = delay_s
        self.calls: list[tuple[str, str, int]] = []  # schema, user, number of images
        self.systems: list[tuple[str, str]] = []  # schema, system prompt
        self.usage = Usage()
        self.in_flight = 0
        self.max_in_flight = 0

    async def generate(
        self, *, system: str, user: str, schema: type[Any], images: Sequence[ImageInput] = ()
    ) -> Any:
        self.calls.append((schema.__name__, user, len(images)))
        self.systems.append((schema.__name__, system))
        self.usage.add(10, 5)
        self.in_flight += 1
        self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            if self.delay_s:
                await asyncio.sleep(self.delay_s)
            if schema in self.errors:
                raise self.errors[schema]
            if schema is ClaimsExtraction:
                n = sum(1 for c in self.calls if c[0] == "ClaimsExtraction")
                return self.claims(n) if callable(self.claims) else self.claims
            if schema is FigureReading:
                return FIGURES
            if schema is DataCheckPlan:
                return self.data_plan
            if schema is CodeReview:
                return CODE
            if schema is ExternalQueryPlan:
                return self.queries(user)
            if schema is ClaimAssessment:
                return self.assess(user)
            if schema is DossierSynthesis:
                return self.synthesis(user)
            if schema is CollectionSynthesis:
                return COLLECTION
            raise AssertionError(f"unexpected schema {schema}")
        finally:
            self.in_flight -= 1

    def count(self, schema_name: str) -> int:
        return sum(1 for c in self.calls if c[0] == schema_name)

    async def aclose(self) -> None:
        return None


class FakeWeb:
    """Every search returns a copy of the paper (to be excluded) and one independent page."""

    def __init__(self, *, fail: bool = False, results: list[Source] | None = None) -> None:
        self.fail = fail
        self.results = results
        self.calls = 0
        self.queries: list[str] = []

    async def search(self, query: str, limit: int) -> list[Source]:
        self.calls += 1
        self.queries.append(query)
        if self.fail:
            raise SearchError("search down")
        if self.results is not None:
            return self.results
        copy = Source(
            id="", url=PAPER_COPY_URL, title=PAPER_COPY_TITLE, content="z" * 600, kind="page", truncated=False
        )
        independent = Source(
            id="",
            url=EXTERNAL_URL,
            title="Independent replication",
            content=EXTERNAL_TEXT,
            kind="page",
            truncated=False,
        )
        return [copy, independent]

    async def scrape(self, url: str) -> Source | None:
        self.calls += 1
        if self.fail:
            raise SearchError("scrape down")
        return Source(id="", url=url, title="Supp", content="y" * 600, kind="page", truncated=False)


def correction_claims() -> ClaimsExtraction:
    return CLAIMS.model_copy(
        update={
            "corrections": [
                CorrectionNote(source_file="supplements/correction.pdf", page=1, change="HR 1.12 not 1.21")
            ]
        }
    )
