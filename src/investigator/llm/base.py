"""The LLM abstraction every graph node uses, and its error hierarchy."""

from __future__ import annotations

import asyncio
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


class LLMTimeoutError(LLMError):
    def __init__(self, provider: str, user_message: str) -> None:
        super().__init__(provider, user_message, retryable=True)


class LLMRefusalError(LLMError):
    """The model declined the request."""


class LLMResponseError(LLMError):
    """The response could not be parsed into the requested schema."""


# Errors that make the whole analysis unusable (no point trying other findings).
PROVIDER_LEVEL_ERRORS: tuple[type[LLMError], ...] = (LLMConfigError, LLMAuthError)


class LLMClient(Protocol):
    name: str
    model: str

    async def generate(self, *, system: str, user: str, schema: type[T]) -> T: ...

    async def aclose(self) -> None: ...


class LimitedLLM:
    """Wraps a client so every call holds the process-wide LLM semaphore."""

    def __init__(self, inner: LLMClient, semaphore: asyncio.Semaphore) -> None:
        self._inner = inner
        self._semaphore = semaphore
        self.name = inner.name
        self.model = inner.model
        self.calls = 0

    async def generate(self, *, system: str, user: str, schema: type[T]) -> T:
        async with self._semaphore:
            self.calls += 1
            return await self._inner.generate(system=system, user=user, schema=schema)

    async def aclose(self) -> None:
        await self._inner.aclose()
