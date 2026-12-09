"""Shared types: provider names and choice, the LLM output base, and a retrieved web source.

The review pipeline's own schemas live in ``review_models.py``.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict

SourceKind = Literal["page", "snippet"]
ProviderName = Literal["anthropic", "openai", "google"]
PROVIDERS: tuple[ProviderName, ...] = ("anthropic", "openai", "google")
CLI_PROVIDER = "claude-cli"
LOCAL_PROVIDER = "local"
ChoiceProvider = Literal["anthropic", "openai", "google", "claude-cli", "local"]

# The LLM stages of a review, each of which can use its own provider (per-stage-providers).
Stage = Literal["claims", "figures", "data", "code", "queries", "assess", "synthesis", "collection"]
STAGES: tuple[Stage, ...] = (
    "claims",
    "figures",
    "data",
    "code",
    "queries",
    "assess",
    "synthesis",
    "collection",
)


class LLMOutput(BaseModel):
    """Base for every schema a model must return: simple types, no extra keys.

    Kept to simple types (no optional unions, ``additionalProperties: false``) so the same schema
    works for Anthropic, OpenAI, Gemini and the Claude Code CLI ``--json-schema``.
    """

    model_config = ConfigDict(extra="forbid")


class Source(BaseModel):
    """A web page or search snippet returned by Firecrawl."""

    id: str
    url: str
    title: str
    content: str
    kind: SourceKind
    truncated: bool


class ProviderChoice(BaseModel):
    """A provider and model. Frozen: it keys the per-run client map."""

    model_config = ConfigDict(frozen=True)

    provider: ChoiceProvider
    model: str

    @property
    def label(self) -> str:
        names = {
            "anthropic": "Anthropic",
            "openai": "OpenAI",
            "google": "Google",
            "claude-cli": "Claude Code (headless)",
            "local": "Local (OpenAI-compatible)",
        }
        return f"{names[self.provider]} · {self.model}"
