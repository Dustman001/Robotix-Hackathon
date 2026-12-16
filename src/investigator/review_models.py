"""Schemas for the review pipeline.

* **LLM output schemas** subclass ``LLMOutput`` (``extra="forbid"``, simple types, every field
  required, no optional unions) so one schema works for Anthropic, OpenAI, Gemini and the Claude
  Code CLI ``--json-schema``. Sentinels: ``""`` for "none", ``-1`` for "no number".
* **App models** are what the pipeline stores in ``dossier.json`` / ``collection.json`` and renders.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from investigator.checks import CheckResult, CheckSpec
from investigator.collection import DataKind, FileRole
from investigator.domain import LLMOutput
from investigator.i18n import Language

Verdict = Literal[
    "Supported", "Partially supported", "Not supported", "Not independently verified", "Cannot be assessed"
]
Recommendation = Literal["Accept", "Minor revision", "Major revision", "Reject"]
Confidence = Literal["High", "Medium", "Low"]
# paper/figure/data_check/code: the paper itself (internal); external: an independent source that
# can verify a claim (plan v2, Q-13); web: context pages that never count for a verdict.
CitationKind = Literal["paper", "figure", "data_check", "code", "external", "web"]
Stance = Literal["supports", "contradicts", "neutral"]
YesNo = Literal["yes", "no", "unclear"]

# --- LLM output schemas ------------------------------------------------------------------------


class ExtractedClaim(LLMOutput):
    text: str
    quote: str
    page: int
    section: str
    printed_page: str


class CorrectionNote(LLMOutput):
    source_file: str
    page: int
    change: str


class ClaimsExtraction(LLMOutput):
    summary: str
    claims: list[ExtractedClaim]
    corrections: list[CorrectionNote]


class FigureObservation(LLMOutput):
    figure_label: str
    shows: str
    values: list[str]
    consistent_with_text: YesNo
    issue: str
    claim_ids: list[str]


class FigureReading(LLMOutput):
    figures: list[FigureObservation]


class DataCheckPlan(LLMOutput):
    checks: list[CheckSpec]


class CodeNote(LLMOutput):
    file: str
    line_start: int
    line_end: int
    matches_methods: YesNo
    note: str
    claim_ids: list[str]


class CodeReview(LLMOutput):
    notes: list[CodeNote]


class LLMCitation(LLMOutput):
    kind: CitationKind
    ref: str
    page: int
    quote: str
    stance: Stance


class ClaimAssessment(LLMOutput):
    verdict: Verdict
    rationale: str
    citations: list[LLMCitation]


class GapItem(LLMOutput):
    description: str
    citations: list[LLMCitation]


class SuggestedCorrectionItem(LLMOutput):
    check_id: str
    paper_value: str
    suggested_value: str
    explanation: str
    citations: list[LLMCitation]


class DossierSynthesis(LLMOutput):
    problems: list[GapItem]
    suggested_corrections: list[SuggestedCorrectionItem]
    missing_information: list[str]
    questions: list[str]
    recommendation: Recommendation
    confidence: Confidence
    confidence_reason: str


class ExternalQuery(LLMOutput):
    claim_id: str  # "" for a mismatch query
    check_id: str  # "" for a claim query
    query: str


class ExternalQueryPlan(LLMOutput):
    queries: list[ExternalQuery]


class CollectionFinding(LLMOutput):
    description: str
    paper_ids: list[str]


class CollectionSynthesis(LLMOutput):
    compared_papers: list[str]
    conflicts: list[CollectionFinding]
    shared_data: list[CollectionFinding]
    further_evidence: list[str]


LLM_OUTPUT_MODELS: tuple[type[BaseModel], ...] = (
    ClaimsExtraction,
    FigureReading,
    DataCheckPlan,
    CodeReview,
    ExternalQueryPlan,
    ClaimAssessment,
    DossierSynthesis,
    CollectionSynthesis,
)

# --- App models --------------------------------------------------------------------------------


class Citation(BaseModel):
    kind: CitationKind
    paper_id: str
    label: str
    href: str
    quote: str
    page: int = 0  # PDF page for paper/figure/external-PDF citations, 0 otherwise
    verified: bool = True
    stance: Stance = "neutral"
    snippet: bool = False  # external citation verified against a search snippet only (CR-24)


class Claim(BaseModel):
    id: str
    text: str
    section: str
    page: int
    quote_verified: bool
    citation: Citation | None


class ClaimVerdict(BaseModel):
    claim_id: str
    verdict: Verdict
    rationale: str
    citations: list[Citation]
    dropped_citations: int
    downgraded: bool
    error: str = ""
    enforcement_note: str = ""  # why the code changed the model's verdict (plan D-13)


class FigureResult(BaseModel):
    id: str
    page: int
    labels: list[str]
    image: str  # path relative to the dossier folder
    observation: FigureObservation | None
    error: str = ""


class CodeResult(BaseModel):
    note: CodeNote
    citation: Citation | None


class FileStatus(BaseModel):
    rel: str
    role: FileRole
    kind: DataKind
    material_type: str
    status: Literal["verified", "failed", "not_run", "not_read", "read"]
    note: str
    href: str


class WebSource(BaseModel):
    id: str
    url: str
    title: str
    purpose: str
    text: str = Field(default="", exclude=True)  # sent to the model, not stored in JSON
    status: Literal["ok", "unavailable", "not_retrieved", "skipped"]
    note: str = ""


class ExternalSource(BaseModel):
    """A candidate independent source for verifying claims: a search result or an external/ file."""

    id: str  # X1, X2, ...
    origin: Literal["web", "local"]
    url: str = ""
    rel: str = ""  # path inside the paper folder for local documents
    title: str
    query: str = ""
    claim_ids: list[str] = Field(default_factory=list)
    check_ids: list[str] = Field(default_factory=list)
    kind: Literal["page", "snippet", "document"]
    status: Literal["ok", "excluded", "unavailable", "not_read"]
    note: str = ""
    text: str = Field(default="", exclude=True)  # web page / text document; not stored in JSON
    pages: list[str] = Field(default_factory=list, exclude=True)  # local PDF pages


class SuggestedCorrection(BaseModel):
    check_id: str
    paper_value: str
    suggested_value: str
    explanation: str
    citations: list[Citation]


class Problem(BaseModel):
    description: str
    citations: list[Citation]
    dropped_citations: int


class Dossier(BaseModel):
    paper_id: str
    title: str
    status: Literal["ok", "failed"]
    error: str = ""
    failed_stage: str = ""
    summary: str = ""
    summary_words: int = 0
    claims: list[Claim] = Field(default_factory=list)
    verdicts: list[ClaimVerdict] = Field(default_factory=list)
    corrections: list[CorrectionNote] = Field(default_factory=list)
    figures: list[FigureResult] = Field(default_factory=list)
    checks: list[CheckResult] = Field(default_factory=list)
    checks_dropped: int = 0
    code: list[CodeResult] = Field(default_factory=list)
    files: list[FileStatus] = Field(default_factory=list)
    web: list[WebSource] = Field(default_factory=list)
    external: list[ExternalSource] = Field(default_factory=list)
    external_queries: list[str] = Field(default_factory=list)
    external_searches: int = 0
    suggested_corrections: list[SuggestedCorrection] = Field(default_factory=list)
    problems: list[Problem] = Field(default_factory=list)
    missing_information: list[str] = Field(default_factory=list)
    questions: list[str] = Field(default_factory=list)
    recommendation: Recommendation | None = None
    confidence: Confidence | None = None
    confidence_reason: str = ""
    warnings: list[str] = Field(default_factory=list)
    # dossier-language: the language of the prose and labels; the default keeps older files valid
    language: Language = "en"
    pdf_href: str = ""
    llm_calls: int = 0
    duration_s: float = 0.0


class StageProvider(BaseModel):
    """The provider (label, model included) one review stage used."""

    stage: str
    provider: str


class ProviderUsage(BaseModel):
    """Calls and tokens of one distinct LLM client in a run."""

    provider: str
    calls: int
    input_tokens: int
    output_tokens: int
    tokens_reported: bool


class RunInfo(BaseModel):
    started_at: str
    duration_s: float
    provider: str
    model: str
    llm_calls: int
    input_tokens: int
    output_tokens: int
    tokens_reported: bool
    firecrawl_calls: int
    web_enabled: bool
    web_all_failed: bool
    papers_ok: int
    papers_failed: int
    external_searches: int = 0
    external_all_failed: bool = False
    # per-stage-providers: defaults keep older collection.json files and callers valid
    stages: list[StageProvider] = Field(default_factory=list)
    providers: list[ProviderUsage] = Field(default_factory=list)
    # dossier-language: defaults keep older collection.json files valid
    language: Language = "en"


class CollectionSummary(BaseModel):
    compared_papers: list[str]
    conflicts: list[CollectionFinding]
    shared_data: list[CollectionFinding]
    further_evidence: list[str]
    web: list[WebSource] = Field(default_factory=list)
    note: str = ""
