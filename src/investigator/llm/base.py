"""The LLM abstraction every graph node uses, and its error hierarchy."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class LLMError(Exception):
    """Base error. ``user_message`` is safe to show in the UI (Spanish, no secrets)."""

    def __init__(self, provider: str, user_message: str, *, retryable: bool = False) -> None:
        super().__init__(user_message)
        self.provider = provider
        self.user_message = user_message
        self.retryable = retryable


class LLMConfigError(LLMError):
    """Provider can't be used as configured (binary missing, unknown model)."""


class LLMAuthError(LLMError):
    """Credentials rejected or missing."""


class LLMRateLimitError(LLMError):
    def __init__(self, provider: str, user_message: str) -> None:
        super().__init__(provider, user_message, retryable=True)


class LLMUsageLimitError(LLMError):
    """The account usage limit is reached: no call can succeed until it resets."""


class LLMTimeoutError(LLMError):
    def __init__(self, provider: str, user_message: str) -> None:
        super().__init__(provider, user_message, retryable=True)


class LLMRefusalError(LLMError):
    """The model declined the request."""


class LLMResponseError(LLMError):
    """The response could not be parsed into the requested schema."""


# Errors that make the whole analysis unusable (no point trying other findings).
PROVIDER_LEVEL_ERRORS: tuple[type[LLMError], ...] = (LLMConfigError, LLMAuthError, LLMUsageLimitError)


@dataclass(frozen=True)
class ImageInput:
    """An image sent with the user message (a rendered PDF page)."""

    data: bytes
    media_type: str = "image/png"


@dataclass
class Usage:
    """Token totals across a client's calls; ``tokens_reported`` is False until a provider reports them."""

    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    tokens_reported: bool = False

    def add(self, input_tokens: int | None, output_tokens: int | None) -> None:
        self.calls += 1
        if input_tokens is None and output_tokens is None:
            return
        self.tokens_reported = True
        self.input_tokens += input_tokens or 0
        self.output_tokens += output_tokens or 0


class LLMClient(Protocol):
    name: str
    model: str

    @property
    def usage(self) -> Usage: ...

    async def generate(
        self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput] = ()
    ) -> T: ...

    async def aclose(self) -> None: ...


class LimitedLLM:
    """Wraps a client so every call holds the process-wide LLM semaphore."""

    def __init__(self, inner: LLMClient, semaphore: asyncio.Semaphore) -> None:
        self._inner = inner
        self._semaphore = semaphore
        self.name = inner.name
        self.model = inner.model
        self.calls = 0

    @property
    def usage(self) -> Usage:
        return self._inner.usage

    async def generate(
        self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput] = ()
    ) -> T:
        async with self._semaphore:
            self.calls += 1
            return await self._inner.generate(system=system, user=user, schema=schema, images=images)

    async def aclose(self) -> None:
        await self._inner.aclose()
