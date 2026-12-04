"""Headless Claude Code (``claude -p``) as an LLM backend.

Verified on 2026-12-02 (see ai-tasks/prime/prime-report.md → LLM access):

* The isolation flags below keep each call to ~1k tokens of context and stop the user's hooks,
  CLAUDE.md, MCP servers and tools from loading. ``--bare`` must not be used: it skips the
  keychain, so a subscription login fails with "Not logged in".
* The prompt goes on stdin (Windows caps argv at ~32k chars); the system prompt stays short.
* ``--json-schema`` returns the parsed object in ``structured_output``.
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import shutil
import time
from typing import Any

from pydantic import BaseModel, ValidationError

from investigator.llm.base import (
    LLMAuthError,
    LLMConfigError,
    LLMError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
    T,
)

logger = logging.getLogger(__name__)

PROVIDER = "claude-cli"


class _Probe(BaseModel):
    ok: bool


def build_args(command: list[str], *, system: str, model: str, schema: dict[str, Any]) -> list[str]:
    return [
        *command,
        "-p",
        "--setting-sources",
        "",
        "--strict-mcp-config",
        "--tools",
        "",
        "--system-prompt",
        system,
        "--model",
        model,
        "--no-session-persistence",
        "--output-format",
        "json",
        "--json-schema",
        json.dumps(schema, separators=(",", ":")),
    ]


class ClaudeCliClient:
    name = PROVIDER

    def __init__(
        self,
        command: list[str] | str,
        model: str,
        timeout_s: float,
        *,
        retry_delay_s: float = 10.0,
    ) -> None:
        self._command = [command] if isinstance(command, str) else list(command)
        self.model = model
        self._timeout_s = timeout_s
        self._retry_delay_s = retry_delay_s

    def _resolved_command(self) -> list[str]:
        head = self._command[0]
        resolved = shutil.which(head)
        if resolved is None:
            raise LLMConfigError(PROVIDER, "claude no está instalado o no está en el PATH")
        return [resolved, *self._command[1:]]

    async def generate(self, *, system: str, user: str, schema: type[T]) -> T:
        try:
            return await self._generate_once(system=system, user=user, schema=schema)
        except LLMRateLimitError:
            # Only rate limit / overloaded is retried (plan: Failure design, headless row).
            delay = self._retry_delay_s + random.uniform(0, 3)  # noqa: S311 - jitter, not crypto
            logger.warning("claude-cli rate limited; retrying once in %.1fs", delay)
            await asyncio.sleep(delay)
            return await self._generate_once(system=system, user=user, schema=schema)

    async def _generate_once(self, *, system: str, user: str, schema: type[T]) -> T:
        args = build_args(
            self._resolved_command(), system=system, model=self.model, schema=schema.model_json_schema()
        )
        started = time.monotonic()
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                stdin=asyncio.subprocess.PIPE,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
        except FileNotFoundError as err:
            raise LLMConfigError(PROVIDER, "claude no está instalado o no está en el PATH") from err
        try:
            stdout, _stderr = await asyncio.wait_for(
                proc.communicate(user.encode("utf-8")), timeout=self._timeout_s
            )
        except TimeoutError as err:
            proc.kill()
            await proc.wait()
            raise LLMTimeoutError(PROVIDER, f"Claude Code no respondió en {self._timeout_s:.0f} s") from err
        except asyncio.CancelledError:
            proc.kill()
            await proc.wait()
            raise
        duration = time.monotonic() - started
        return self._parse(stdout, proc.returncode, schema, duration)

    def _parse(self, stdout: bytes, returncode: int | None, schema: type[T], duration: float) -> T:
        try:
            data = json.loads(stdout.decode("utf-8", errors="replace"))
        except json.JSONDecodeError as err:
            logger.warning("claude-cli returned non-JSON output exit=%s duration=%.1fs", returncode, duration)
            raise LLMResponseError(PROVIDER, "Claude Code devolvió una respuesta no válida") from err
        if not isinstance(data, dict):
            raise LLMResponseError(PROVIDER, "Claude Code devolvió una respuesta no válida")

        if data.get("is_error"):
            api_error = data.get("api_error")
            status = data.get("api_error_status")
            logger.warning(
                "claude-cli error api_error=%s status=%s exit=%s duration=%.1fs",
                api_error,
                status,
                returncode,
                duration,
            )
            if api_error == "no_credential":
                raise LLMAuthError(
                    PROVIDER,
                    "Claude Code no ha iniciado sesión: ejecute 'claude' y use /login, "
                    "o configure una clave de API en Configuración",
                )
            if status in (429, 529):
                raise LLMRateLimitError(PROVIDER, "Claude Code está limitado por uso; inténtelo más tarde")
            raise LLMError(PROVIDER, "Claude Code devolvió un error", retryable=False)

        logger.debug("claude-cli ok duration=%.1fs", duration)
        try:
            if data.get("structured_output") is not None:
                return schema.model_validate(data["structured_output"])
            return schema.model_validate_json(str(data.get("result", "")))
        except ValidationError as err:
            raise LLMResponseError(PROVIDER, "Claude Code devolvió datos que no cumplen el esquema") from err

    async def probe(self) -> bool:
        """Tiny real call to confirm the CLI is installed and logged in."""
        result = await self.generate(
            system="Answer with the JSON object requested.", user='Return {"ok": true}.', schema=_Probe
        )
        return result.ok

    async def aclose(self) -> None:
        return None
