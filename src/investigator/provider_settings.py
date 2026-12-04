"""API keys, models and provider priority, stored in ``data/settings.json``.

The file holds secrets: it is gitignored, written atomically, and its keys never leave this
module except to build an LLM client (``api_key``). ``public_view`` is the only shape that
reaches the browser and masks every key.
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, ValidationError

from investigator.domain import CLI_PROVIDER, PROVIDERS, ProviderChoice, ProviderName

logger = logging.getLogger(__name__)


class ProviderEntry(BaseModel):
    api_key: str | None = None
    model: str | None = None
    valid: bool = False
    models: list[str] = Field(default_factory=list)


class StoredSettings(BaseModel):
    providers: dict[ProviderName, ProviderEntry] = Field(
        default_factory=lambda: {p: ProviderEntry() for p in PROVIDERS}
    )
    priority: list[ProviderName] = Field(default_factory=lambda: list(PROVIDERS))


class SettingsValidationError(ValueError):
    """Invalid input for a settings change; message is safe to show to the user."""


def mask_key(key: str) -> str:
    if len(key) >= 12:
        return f"{key[:3]}…{key[-4:]}"
    return "••••"


class SettingsStore:
    def __init__(self, path: Path, cli_model: str) -> None:
        self._path = path
        self._cli_model = cli_model
        self._lock = asyncio.Lock()
        self._state = StoredSettings()

    async def load(self) -> None:
        async with self._lock:
            self._state = await asyncio.to_thread(self._read)

    def _read(self) -> StoredSettings:
        if not self._path.exists():
            return StoredSettings()
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
            state = StoredSettings.model_validate(raw)
        except (OSError, json.JSONDecodeError, ValidationError):
            logger.warning("settings file unreadable; using defaults path=%s", self._path)
            return StoredSettings()
        for p in PROVIDERS:
            state.providers.setdefault(p, ProviderEntry())
        if sorted(state.priority) != sorted(PROVIDERS):
            state.priority = list(PROVIDERS)
        return state

    def _write_atomic(self, state: StoredSettings) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self._path.with_suffix(".json.tmp")
        tmp.write_text(state.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, self._path)

    async def _commit(self, state: StoredSettings) -> None:
        await asyncio.to_thread(self._write_atomic, state)
        self._state = state

    async def save_provider(
        self, name: ProviderName, *, api_key: str | None = None, model: str | None = None
    ) -> None:
        async with self._lock:
            state = self._state.model_copy(deep=True)
            entry = state.providers[name]
            if api_key is not None:
                entry.api_key = api_key
                entry.valid = False
                entry.models = []
            if model is not None:
                if entry.models and model not in entry.models:
                    raise SettingsValidationError("el modelo no está en la lista del proveedor")
                entry.model = model
            await self._commit(state)

    async def delete_provider(self, name: ProviderName) -> None:
        async with self._lock:
            state = self._state.model_copy(deep=True)
            state.providers[name] = ProviderEntry()
            await self._commit(state)

    async def set_priority(self, order: list[ProviderName]) -> None:
        if sorted(order) != sorted(PROVIDERS):
            raise SettingsValidationError("el orden debe incluir cada proveedor exactamente una vez")
        async with self._lock:
            state = self._state.model_copy(deep=True)
            state.priority = list(order)
            await self._commit(state)

    async def mark_tested(self, name: ProviderName, models: list[str]) -> None:
        async with self._lock:
            state = self._state.model_copy(deep=True)
            entry = state.providers[name]
            entry.valid = True
            entry.models = models
            if entry.model and entry.model not in models:
                entry.model = None
            await self._commit(state)

    def api_key(self, name: str) -> str | None:
        if name == CLI_PROVIDER:
            return None
        entry = self._state.providers.get(name)  # type: ignore[call-overload]
        return entry.api_key if entry else None

    def resolve(self) -> ProviderChoice:
        for name in self._state.priority:
            entry = self._state.providers[name]
            if entry.api_key and entry.model:
                return ProviderChoice(provider=name, model=entry.model)
        return ProviderChoice(provider="claude-cli", model=self._cli_model)

    def public_view(self) -> dict[str, Any]:
        providers: dict[str, Any] = {}
        for name in PROVIDERS:
            entry = self._state.providers[name]
            providers[name] = {
                "configured": bool(entry.api_key),
                "key_masked": mask_key(entry.api_key) if entry.api_key else None,
                "model": entry.model,
                "valid": entry.valid,
                "models": list(entry.models),
            }
        active = self.resolve()
        return {
            "providers": providers,
            "priority": list(self._state.priority),
            "active": {"provider": active.provider, "model": active.model, "label": active.label},
        }
