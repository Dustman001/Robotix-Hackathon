"""Adapter tests with SDK-shaped fakes (anthropic uses httpx2, so respx can't intercept it)."""

from types import SimpleNamespace
from typing import Any

import anthropic
import httpx2
import openai
import pytest
from anthropic.types.beta import BetaTextBlock
from google import genai
from google.genai import errors as genai_errors
from google.genai import types as genai_types
from pydantic import BaseModel

from investigator.config import Settings
from investigator.domain import ProviderChoice
from investigator.llm import factory
from investigator.llm.anthropic_client import AnthropicLLM
from investigator.llm.base import (
    LLMAuthError,
    LLMError,
    LLMRateLimitError,
    LLMRefusalError,
    LLMResponseError,
    LLMTimeoutError,
)
from investigator.llm.claude_cli import ClaudeCliClient
from investigator.llm.gemini_client import GeminiLLM
from investigator.llm.openai_client import OpenAILLM


class Answer(BaseModel):
    ok: bool


class _Recorder:
    def __init__(self, result: Any = None, exc: BaseException | list[BaseException] | None = None) -> None:
        self.result = result
        self.exc = exc
        self.kwargs: list[dict[str, Any]] = []

    async def __call__(self, **kwargs: Any) -> Any:
        self.kwargs.append(kwargs)
        if isinstance(self.exc, list):
            if self.exc:
                raise self.exc.pop(0)
        elif self.exc is not None:
            raise self.exc
        return self.result


def _anthropic_with(create: _Recorder) -> AnthropicLLM:
    llm = AnthropicLLM("sk-ant-test", "claude-opus-5-5", 10)
    llm._client = SimpleNamespace(beta=SimpleNamespace(messages=SimpleNamespace(create=create)))  # type: ignore[assignment]
    return llm


def _anthropic_reply(text: str | None, stop_reason: str = "end_turn", **extra: Any) -> SimpleNamespace:
    content = [] if text is None else [BetaTextBlock(type="text", text=text)]
    return SimpleNamespace(
        stop_reason=stop_reason, stop_details=None, content=content, _request_id="req_1", **extra
    )


async def test_anthropic_returns_parsed_output() -> None:
    create = _Recorder(_anthropic_reply('{"ok": true}'))
    result = await _anthropic_with(create).generate(system="s", user="u", schema=Answer)
    assert result == Answer(ok=True)
    kw = create.kwargs[0]
    assert kw["output_config"]["format"] == {
        "type": "json_schema",
        "schema": anthropic.transform_schema(Answer),
    }
    assert kw["model"] == "claude-opus-5-5"
    assert kw["system"] == "s"
    assert "temperature" not in kw and "thinking" not in kw


async def test_anthropic_passes_fallbacks_default() -> None:
    create = _Recorder(_anthropic_reply('{"ok": true}'))
    await _anthropic_with(create).generate(system="s", user="u", schema=Answer)
    assert create.kwargs[0]["fallbacks"] == "default"
    assert create.kwargs[0]["betas"] == ["server-side-fallback-2026-07-01"]


async def test_anthropic_refusal_raises() -> None:
    reply = _anthropic_reply(None, "refusal")
    reply.stop_details = SimpleNamespace(category="cyber")
    with pytest.raises(LLMRefusalError):
        await _anthropic_with(_Recorder(reply)).generate(system="s", user="u", schema=Answer)


async def test_anthropic_auth_error_mapped() -> None:
    response = httpx2.Response(401, request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    err = anthropic.AuthenticationError("bad key", response=response, body=None)
    with pytest.raises(LLMAuthError) as exc:
        await _anthropic_with(_Recorder(exc=err)).generate(system="s", user="u", schema=Answer)
    assert "sk-ant-test" not in exc.value.user_message


def _openai_with(parse: _Recorder) -> OpenAILLM:
    llm = OpenAILLM("sk-test", "gpt-x", 10)
    llm._client = SimpleNamespace(responses=SimpleNamespace(parse=parse))  # type: ignore[assignment]
    return llm


async def test_openai_returns_output_parsed() -> None:
    parse = _Recorder(SimpleNamespace(output=[], output_parsed=Answer(ok=True)))
    assert await _openai_with(parse).generate(system="s", user="u", schema=Answer) == Answer(ok=True)
    kw = parse.kwargs[0]
    assert kw["text_format"] is Answer and kw["instructions"] == "s" and kw["input"] == "u"


async def test_openai_none_parsed_raises() -> None:
    parse = _Recorder(SimpleNamespace(output=[], output_parsed=None))
    with pytest.raises(LLMResponseError):
        await _openai_with(parse).generate(system="s", user="u", schema=Answer)


async def test_openai_refusal_raises() -> None:
    refusal = SimpleNamespace(content=[SimpleNamespace(type="refusal", refusal="no")])
    parse = _Recorder(SimpleNamespace(output=[refusal], output_parsed=None))
    with pytest.raises(LLMRefusalError):
        await _openai_with(parse).generate(system="s", user="u", schema=Answer)


def _gemini_with(generate: _Recorder) -> GeminiLLM:
    llm = GeminiLLM("g-key", "gemini-x", 10, retry_delay_s=0.01)
    llm._client = SimpleNamespace(aio=SimpleNamespace(models=SimpleNamespace(generate_content=generate)))  # type: ignore[assignment]
    return llm


async def test_gemini_returns_parsed() -> None:
    gen = _Recorder(SimpleNamespace(parsed=Answer(ok=True)))
    assert await _gemini_with(gen).generate(system="s", user="u", schema=Answer) == Answer(ok=True)
    config = gen.kwargs[0]["config"]
    assert config.response_schema is Answer
    assert config.response_mime_type == "application/json"
    assert config.system_instruction == "s"


async def test_gemini_429_retried_once() -> None:
    err = genai_errors.ClientError(429, {"error": {"message": "quota"}})
    gen = _Recorder(SimpleNamespace(parsed={"ok": True}), exc=[err])
    assert await _gemini_with(gen).generate(system="s", user="u", schema=Answer) == Answer(ok=True)
    assert len(gen.kwargs) == 2


async def test_gemini_429_twice_raises() -> None:
    errs: list[BaseException] = [
        genai_errors.ClientError(429, {"error": {"message": "quota"}}),
        genai_errors.ClientError(429, {"error": {"message": "quota"}}),
    ]
    with pytest.raises(LLMRateLimitError):
        await _gemini_with(_Recorder(exc=errs)).generate(system="s", user="u", schema=Answer)


async def test_gemini_auth_error_not_retried() -> None:
    gen = _Recorder(exc=genai_errors.ClientError(403, {"error": {"message": "denied"}}))
    with pytest.raises(LLMAuthError):
        await _gemini_with(gen).generate(system="s", user="u", schema=Answer)
    assert len(gen.kwargs) == 1


_GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/models/gemini-x:generateContent"


@pytest.mark.parametrize("exc_type", [httpx2.ReadTimeout, httpx2.ConnectTimeout])
async def test_gemini_transport_timeout_mapped_and_retried(exc_type: type[httpx2.TimeoutException]) -> None:
    # CR-2: google-genai raises httpx2 timeouts, which are not TimeoutError.
    err = exc_type("timed out", request=httpx2.Request("POST", _GEMINI_URL))
    gen = _Recorder(SimpleNamespace(parsed=Answer(ok=True)), exc=[err])
    assert await _gemini_with(gen).generate(system="s", user="u", schema=Answer) == Answer(ok=True)
    assert len(gen.kwargs) == 2


async def test_gemini_transport_timeout_twice_raises_timeout_error() -> None:
    errs: list[BaseException] = [
        httpx2.ReadTimeout("timed out", request=httpx2.Request("POST", _GEMINI_URL)) for _ in range(2)
    ]
    with pytest.raises(LLMTimeoutError):
        await _gemini_with(_Recorder(exc=errs)).generate(system="s", user="u", schema=Answer)


async def test_gemini_connection_error_mapped_retryable() -> None:
    errs: list[BaseException] = [
        httpx2.ConnectError("refused", request=httpx2.Request("POST", _GEMINI_URL)) for _ in range(2)
    ]
    gen = _Recorder(exc=errs)
    with pytest.raises(LLMError) as info:
        await _gemini_with(gen).generate(system="s", user="u", schema=Answer)
    assert info.value.retryable is True
    assert not isinstance(info.value, LLMTimeoutError)
    assert len(gen.kwargs) == 2


# CR-17: malformed structured output must become LLMResponseError (a per-finding error), never a
# raw pydantic/JSON exception that fails the whole analysis. These drive the real SDKs through a
# mock HTTP transport so the SDK's own parsing runs.


def _mock_http(body: Any, *, content_type: str = "application/json") -> httpx2.AsyncClient:
    def handler(request: httpx2.Request) -> httpx2.Response:
        if isinstance(body, str):
            return httpx2.Response(200, text=body, headers={"content-type": content_type})
        return httpx2.Response(200, json=body)

    return httpx2.AsyncClient(transport=httpx2.MockTransport(handler))


def _anthropic_message(text: str, stop_reason: str) -> dict[str, Any]:
    return {
        "id": "msg_1",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": [{"type": "text", "text": text}],
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    }


@pytest.mark.parametrize(
    ("text", "stop_reason"),
    [('{"ok": tr', "max_tokens"), ("Lo siento, no puedo responder en JSON.", "end_turn")],
    ids=["truncated", "prose"],
)
async def test_anthropic_unparseable_output_is_response_error(text: str, stop_reason: str) -> None:
    llm = AnthropicLLM("sk-ant-test", "claude-opus-5-5", 10)
    llm._client = anthropic.AsyncAnthropic(
        api_key="k", http_client=_mock_http(_anthropic_message(text, stop_reason)), max_retries=0
    )
    with pytest.raises(LLMResponseError):
        await llm.generate(system="s", user="u", schema=Answer)


async def test_openai_truncated_output_is_response_error() -> None:
    body = {
        "id": "resp_1",
        "object": "response",
        "created_at": 1,
        "model": "gpt-x",
        "status": "incomplete",
        "incomplete_details": {"reason": "max_output_tokens"},
        "output": [
            {
                "type": "message",
                "id": "m1",
                "role": "assistant",
                "status": "incomplete",
                "content": [{"type": "output_text", "text": '{"ok": tr', "annotations": []}],
            }
        ],
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
    }
    llm = OpenAILLM("sk-test", "gpt-x", 10)
    llm._client = openai.AsyncOpenAI(api_key="k", http_client=_mock_http(body), max_retries=0)
    with pytest.raises(LLMResponseError):
        await llm.generate(system="s", user="u", schema=Answer)


async def test_gemini_non_json_200_is_response_error() -> None:
    llm = GeminiLLM("g-key", "gemini-x", 10, retry_delay_s=0.01)
    llm._client = genai.Client(
        api_key="k",
        http_options=genai_types.HttpOptions(
            base_url="https://generativelanguage.googleapis.com/",
            httpx_async_client=_mock_http("<html>captive portal</html>", content_type="text/html"),
        ),
    )
    with pytest.raises(LLMResponseError):
        await llm.generate(system="s", user="u", schema=Answer)


async def test_gemini_408_is_retried() -> None:
    err = genai_errors.ClientError(408, {"error": {"message": "timeout"}})
    gen = _Recorder(SimpleNamespace(parsed=Answer(ok=True)), exc=[err])
    assert await _gemini_with(gen).generate(system="s", user="u", schema=Answer) == Answer(ok=True)
    assert len(gen.kwargs) == 2


async def test_gemini_redirect_loop_mapped_retryable() -> None:
    req = httpx2.Request("POST", _GEMINI_URL)
    gen = _Recorder(exc=[httpx2.TooManyRedirects("loop", request=req) for _ in range(2)])
    with pytest.raises(LLMError) as info:
        await _gemini_with(gen).generate(system="s", user="u", schema=Answer)
    assert info.value.retryable is True


async def test_anthropic_refusal_with_text_is_refusal_through_sdk() -> None:
    # CR-22: a refusal that carries text must not be reported as a schema error.
    llm = AnthropicLLM("sk-ant-test", "claude-opus-5-5", 10)
    body = _anthropic_message("I can't help with that.", "refusal")
    llm._client = anthropic.AsyncAnthropic(api_key="k", http_client=_mock_http(body), max_retries=0)
    with pytest.raises(LLMRefusalError):
        await llm.generate(system="s", user="u", schema=Answer)


async def test_anthropic_truncated_output_says_truncated() -> None:
    llm = AnthropicLLM("sk-ant-test", "claude-opus-5-5", 10)
    body = _anthropic_message('{"ok": tr', "max_tokens")
    llm._client = anthropic.AsyncAnthropic(api_key="k", http_client=_mock_http(body), max_retries=0)
    with pytest.raises(LLMResponseError) as info:
        await llm.generate(system="s", user="u", schema=Answer)
    assert "truncada" in info.value.user_message


async def test_anthropic_prose_is_schema_error_not_truncation() -> None:
    llm = AnthropicLLM("sk-ant-test", "claude-opus-5-5", 10)
    body = _anthropic_message("Lo siento, no puedo responder en JSON.", "end_turn")
    llm._client = anthropic.AsyncAnthropic(api_key="k", http_client=_mock_http(body), max_retries=0)
    with pytest.raises(LLMResponseError) as info:
        await llm.generate(system="s", user="u", schema=Answer)
    assert "esquema" in info.value.user_message and "trunc" not in info.value.user_message


_GEMINI_BAD_KEY = {
    "error": {
        "code": 400,
        "message": "API key not valid. Please pass a valid API key.",
        "status": "INVALID_ARGUMENT",
        "details": [
            {
                "@type": "type.googleapis.com/google.rpc.ErrorInfo",
                "reason": "API_KEY_INVALID",
                "domain": "googleapis.com",
            }
        ],
    }
}


async def test_gemini_invalid_key_400_is_auth_error() -> None:
    # CR-23: Google reports a bad key as 400 API_KEY_INVALID, not 401.
    gen = _Recorder(exc=genai_errors.ClientError(400, _GEMINI_BAD_KEY))
    with pytest.raises(LLMAuthError) as info:
        await _gemini_with(gen).generate(system="s", user="u", schema=Answer)
    assert "clave" in info.value.user_message
    assert len(gen.kwargs) == 1  # not retried


async def test_gemini_other_400_is_not_auth_error() -> None:
    gen = _Recorder(
        exc=genai_errors.ClientError(400, {"error": {"message": "bad", "status": "INVALID_ARGUMENT"}})
    )
    with pytest.raises(LLMError) as info:
        await _gemini_with(gen).generate(system="s", user="u", schema=Answer)
    assert not isinstance(info.value, LLMAuthError)


def test_factory_builds_cli_when_choice_is_cli() -> None:
    client = factory.build_client(
        ProviderChoice(provider="claude-cli", model="opus"), None, Settings(_env_file=None)
    )  # type: ignore[call-arg]
    assert isinstance(client, ClaudeCliClient)
    assert client.model == "opus"


def test_factory_builds_api_client_with_key() -> None:
    client = factory.build_client(
        ProviderChoice(provider="openai", model="gpt-x"),
        "sk-test",
        Settings(_env_file=None),  # type: ignore[call-arg]
    )
    assert isinstance(client, OpenAILLM)


async def test_list_models_maps_auth_failure(monkeypatch: pytest.MonkeyPatch) -> None:
    class _Bad:
        async def list_models(self) -> list[str]:
            raise genai_errors.ClientError(400, {"error": {"message": "API key not valid"}})

        async def aclose(self) -> None:
            return None

    monkeypatch.setattr(factory, "_api_client", lambda *a, **k: _Bad())
    with pytest.raises(LLMAuthError):
        await factory.list_models("google", "bad")
