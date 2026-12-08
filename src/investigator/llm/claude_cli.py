"""Headless Claude Code (``claude -p``) as an LLM backend.

Verified on 2026-12-02 (see ai-tasks/prime/prime-report.md → LLM access):

* The isolation flags below keep each call to ~1k tokens of context and stop the user's hooks,
  CLAUDE.md, MCP servers and tools from loading. ``--bare`` must not be used: it skips the
  keychain, so a subscription login fails with "Not logged in".
* The prompt goes on stdin (Windows caps argv at ~32k chars); the system prompt stays short.
* ``--json-schema`` returns the parsed object in ``structured_output``.
* Images (rendered PDF pages) go on stdin as one stream-json user message with base64 image
  blocks; ``--input-format stream-json`` requires ``--output-format stream-json`` (verified
  2026-12-07), so the result is the last ``{"type": "result"}`` line. Tools stay disabled.
"""

from __future__ import annotations

import asyncio
import base64
import json
import logging
import random
import shutil
import time
from collections.abc import Sequence
from typing import Any

from pydantic import BaseModel, ValidationError

from investigator.llm.base import (
    ImageInput,
    LLMAuthError,
    LLMConfigError,
    LLMError,
    LLMRateLimitError,
    LLMResponseError,
    LLMTimeoutError,
    LLMUsageLimitError,
    T,
    Usage,
)

logger = logging.getLogger(__name__)

PROVIDER = "claude-cli"


class _Probe(BaseModel):
    ok: bool


def build_args(
    command: list[str], *, system: str, model: str, schema: dict[str, Any], stream: bool = False
) -> list[str]:
    output = (
        ["--input-format", "stream-json", "--output-format", "stream-json", "--verbose"]
        if stream
        else ["--output-format", "json"]
    )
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
        *output,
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
        self.usage = Usage()

    def _resolved_command(self) -> list[str]:
        head = self._command[0]
        resolved = shutil.which(head)
        if resolved is None:
            raise LLMConfigError(PROVIDER, "claude no está instalado o no está en el PATH")
        return [resolved, *self._command[1:]]

    async def generate(
        self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput] = ()
    ) -> T:
        try:
            return await self._generate_once(system=system, user=user, schema=schema, images=images)
        except LLMRateLimitError:
            # Only rate limit / overloaded is retried (plan: Failure design, headless row).
            delay = self._retry_delay_s + random.uniform(0, 3)  # noqa: S311 - jitter, not crypto
            logger.warning("claude-cli rate limited; retrying once in %.1fs", delay)
            await asyncio.sleep(delay)
            return await self._generate_once(system=system, user=user, schema=schema, images=images)

    async def _generate_once(
        self, *, system: str, user: str, schema: type[T], images: Sequence[ImageInput]
    ) -> T:
        stream = bool(images)
        args = build_args(
            self._resolved_command(),
            system=system,
            model=self.model,
            schema=schema.model_json_schema(),
            stream=stream,
        )
        payload = stream_message(user, images) if stream else user.encode("utf-8")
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
            stdout, _stderr = await asyncio.wait_for(proc.communicate(payload), timeout=self._timeout_s)
        except TimeoutError as err:
            proc.kill()
            await proc.wait()
            raise LLMTimeoutError(PROVIDER, f"Claude Code no respondió en {self._timeout_s:.0f} s") from err
        except asyncio.CancelledError:
            proc.kill()
            await proc.wait()
            raise
        duration = time.monotonic() - started
        text = stdout.decode("utf-8", errors="replace")
        data = _result_from_stream(text) if stream else _result_from_json(text)
        if data is None:
            logger.warning(
                "claude-cli returned non-JSON output exit=%s duration=%.1fs", proc.returncode, duration
            )
            raise LLMResponseError(PROVIDER, "Claude Code devolvió una respuesta no válida")
        return self._parse(data, proc.returncode, schema, duration)

    def _parse(self, data: dict[str, Any], returncode: int | None, schema: type[T], duration: float) -> T:
        self._record_usage(data)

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
                    "o configure INVESTIGATOR_<PROVEEDOR>_API_KEY y _MODEL",
                )
            if api_error == "usage_limit_reached":  # not retried: it lasts until the limit resets
                raise LLMUsageLimitError(
                    PROVIDER,
                    "Claude Code usage limit reached; try again after it resets or configure an API key",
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

    def _record_usage(self, data: dict[str, Any]) -> None:
        usage = data.get("usage")
        if not isinstance(usage, dict):
            self.usage.add(None, None)
            return
        inputs = sum(
            int(usage.get(k) or 0)
            for k in ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
        )
        self.usage.add(inputs, int(usage.get("output_tokens") or 0))

    async def probe(self) -> bool:
        """Tiny real call to confirm the CLI is installed and logged in."""
        result = await self.generate(
            system="Answer with the JSON object requested.", user='Return {"ok": true}.', schema=_Probe
        )
        return result.ok

    async def aclose(self) -> None:
        return None


def stream_message(user: str, images: Sequence[ImageInput]) -> bytes:
    """One stream-json user message: the images first, then the text."""
    content: list[dict[str, Any]] = [
        {
            "type": "image",
            "source": {
                "type": "base64",
                "media_type": image.media_type,
                "data": base64.b64encode(image.data).decode("ascii"),
            },
        }
        for image in images
    ]
    content.append({"type": "text", "text": user})
    message = {"type": "user", "message": {"role": "user", "content": content}}
    return (json.dumps(message) + "\n").encode("utf-8")


def _result_from_json(text: str) -> dict[str, Any] | None:
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    return data if isinstance(data, dict) else None


def _result_from_stream(text: str) -> dict[str, Any] | None:
    """The last ``{"type": "result"}`` line of a stream-json transcript."""
    result: dict[str, Any] | None = None
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            item = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(item, dict) and item.get("type") == "result":
            result = item
    return result
