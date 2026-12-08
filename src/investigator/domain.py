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
