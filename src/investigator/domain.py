"""Domain models.

Two groups:

* **LLM output schemas** — what a model must return. Kept to simple types (no optional unions,
  ``additionalProperties: false``) so the same schema works for Anthropic, OpenAI, Gemini and the
  Claude Code CLI ``--json-schema``.
* **App models** — what the app stores and streams to the browser.
"""

from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

Stance = Literal["supports", "contradicts", "irrelevant"]
Verdict = Literal["supported", "contradicted", "mixed", "insufficient"]
FindingKind = Literal["result", "method", "interpretation", "background"]
SourceKind = Literal["page", "snippet"]
ProviderName = Literal["anthropic", "openai", "google"]
PROVIDERS: tuple[ProviderName, ...] = ("anthropic", "openai", "google")
CLI_PROVIDER = "claude-cli"


class _LLMOutput(BaseModel):
    model_config = ConfigDict(extra="forbid")


# --- LLM output schemas -------------------------------------------------------------------


class ExtractedFinding(_LLMOutput):
    claim: str
    section: str
    quote: str
    kind: FindingKind


class FindingExtraction(_LLMOutput):
    findings: list[ExtractedFinding]


class QueryPlan(_LLMOutput):
    queries: list[str]


class SourceJudgement(_LLMOutput):
    source_id: str
    stance: Stance
    quote: str
    rationale: str


class Assessment(_LLMOutput):
    judgements: list[SourceJudgement]
    verdict: Verdict
    rationale: str


LLM_OUTPUT_MODELS: tuple[type[BaseModel], ...] = (FindingExtraction, QueryPlan, Assessment)


# --- App models ---------------------------------------------------------------------------


class Finding(BaseModel):
    id: str
    claim: str
    section: str
    quote: str
    kind: FindingKind
    span: tuple[int, int] | None
    quote_located: bool


class Source(BaseModel):
    id: str
    url: str
    title: str
    content: str
    kind: SourceKind
    truncated: bool


class Evidence(BaseModel):
    source_id: str
    url: str
    title: str
    stance: Literal["supports", "contradicts"]
    quote: str
    rationale: str
    kind: SourceKind


class FindingResult(BaseModel):
    finding_id: str
    status: Literal["done", "error"]
    verdict: Verdict
    rationale: str
    evidence: list[Evidence]
    discarded: int
    error: str | None = None
    # Retrieved sources (with content) kept server-side so quotes can be re-verified; the HTTP
    # snapshot excludes their content.
    sources: list[Source] = []


class ProviderChoice(BaseModel):
    provider: Literal["anthropic", "openai", "google", "claude-cli"]
    model: str

    @property
    def label(self) -> str:
        names = {
            "anthropic": "Anthropic",
            "openai": "OpenAI",
            "google": "Google",
            "claude-cli": "Claude Code (headless)",
        }
        return f"{names[self.provider]} · {self.model}"


class AnalysisEvent(BaseModel):
    seq: int
    type: str
    data: dict[str, Any]
