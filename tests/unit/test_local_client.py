"""LocalLLM against a scripted OpenAI-compatible server (a real AsyncOpenAI over a mock transport)."""

import asyncio
import json
from collections.abc import Callable
from typing import Any

import httpx2
import openai
import pytest
from pydantic import BaseModel

from investigator.llm.base import (
    ImageInput,
    LLMAuthError,
    LLMConfigError,
    LLMError,
    LLMRefusalError,
    LLMResponseError,
)
from investigator.llm.local_client import LocalLLM

BASE = "http://127.0.0.1:1919/v1"
NO_CONSTRAINED = {
    "error": {"message": "response_format json_object/json_schema is not supported (no constrained decoding)"}
}


class Answer(BaseModel):
    answer: str
    number: int


def _completion(content: str, finish: str = "stop") -> dict[str, Any]:
    return {
        "id": "c1",
        "object": "chat.completion",
        "created": 0,
        "model": "gpt-oss-20b",
        "choices": [
            {"index": 0, "finish_reason": finish, "message": {"role": "assistant", "content": content}}
        ],
        "usage": {"prompt_tokens": 11, "completion_tokens": 7, "total_tokens": 18},
    }


class Server:
    """Answers each POST /chat/completions with the next scripted reply; records request bodies."""

    def __init__(self, *replies: tuple[int, Any], models: tuple[int, Any] | None = None) -> None:
        self.replies = list(replies)
        self.models = models or (200, {"object": "list", "data": [{"id": "gpt-oss-20b", "object": "model"}]})
        self.bodies: list[dict[str, Any]] = []
        self.paths: list[str] = []

    def handler(self, request: httpx2.Request) -> httpx2.Response:
        self.paths.append(request.url.path)
        if request.url.path.endswith("/models"):
            return httpx2.Response(self.models[0], json=self.models[1])
        self.bodies.append(json.loads(request.content))
        status, body = self.replies.pop(0)
        return httpx2.Response(status, json=body)


def _llm(server: Server | None = None, **kw: Any) -> LocalLLM:
    llm = LocalLLM(BASE, None, "gpt-oss-20b", 10, **kw)
    if server is not None:
        llm._client = openai.AsyncOpenAI(
            base_url=BASE,
            api_key="local",
            max_retries=0,
            http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(server.handler)),
        )
    return llm


def _raising(exc: Exception) -> Callable[[httpx2.Request], httpx2.Response]:
    def handler(request: httpx2.Request) -> httpx2.Response:
        raise exc

    return handler


GOOD = '{"answer": "yes", "number": 3}'


async def test_client_built_with_base_url_and_no_retries() -> None:
    llm = LocalLLM(BASE, None, "gpt-oss-20b", 42)  # AC-4
    assert str(llm._client.base_url).rstrip("/") == BASE
    assert llm._client.max_retries == 0 and llm._client.api_key == "local"
    assert LocalLLM(BASE, "sk-x", "m", 1)._client.api_key == "sk-x"


async def test_schema_mode_returns_parsed() -> None:
    server = Server((200, _completion(GOOD)))
    out = await _llm(server).generate(system="s", user="u", schema=Answer)
    assert out == Answer(answer="yes", number=3)
    assert server.bodies[0]["response_format"]["type"] == "json_schema"


async def test_auto_switches_to_prompt_mode_on_response_format_400_and_stays() -> None:
    # EC-9 / AC-5: the user's server has no constrained decoding
    server = Server((400, NO_CONSTRAINED), (200, _completion(GOOD)), (200, _completion(GOOD)))
    llm = _llm(server)
    assert await llm.generate(system="s", user="u", schema=Answer) == Answer(answer="yes", number=3)
    assert await llm.generate(system="s", user="u", schema=Answer) == Answer(answer="yes", number=3)
    assert ["response_format" in b for b in server.bodies] == [True, False, False]
    assert llm._mode == "prompt"


async def test_schema_mode_unsupported_is_config_error() -> None:
    server = Server((400, NO_CONSTRAINED))
    with pytest.raises(LLMConfigError, match="INVESTIGATOR_LOCAL_STRUCTURED_OUTPUT=prompt"):  # EC-9
        await _llm(server, mode="schema").generate(system="s", user="u", schema=Answer)


async def test_other_400_is_llm_error_and_no_switch() -> None:
    server = Server((400, {"error": {"message": "context length exceeded"}}))
    llm = _llm(server)
    with pytest.raises(LLMError) as info:
        await llm.generate(system="s", user="u", schema=Answer)
    assert type(info.value) is LLMError and not info.value.retryable
    assert llm._mode == "auto"


async def test_prompt_mode_puts_schema_in_system_prompt() -> None:
    server = Server((200, _completion(GOOD)))
    await _llm(server, mode="prompt").generate(system="Be careful.", user="u", schema=Answer)
    body = server.bodies[0]
    system = body["messages"][0]["content"]
    assert "response_format" not in body
    assert system.startswith("Be careful.") and "Reply with exactly one JSON object" in system
    assert json.dumps(Answer.model_json_schema()) in system


async def test_prompt_mode_extracts_json_from_fence_and_prose() -> None:
    fenced = f"Sure, here it is:\n```json\n{GOOD}\n```\nHope that helps."  # EC-10
    server = Server((200, _completion(fenced)))
    assert await _llm(server, mode="prompt").generate(system="s", user="u", schema=Answer) == Answer(
        answer="yes", number=3
    )


async def test_repair_round_fixes_invalid_json() -> None:
    # EC-11: one invalid reply, then a valid one after the error is quoted back
    server = Server((200, _completion('{"answer": "yes"}')), (200, _completion(GOOD)))
    llm = _llm(server, mode="prompt", repair_attempts=1)
    assert await llm.generate(system="s", user="u", schema=Answer) == Answer(answer="yes", number=3)
    assert llm.usage.calls == 2 and llm.usage.input_tokens == 22
    repair = server.bodies[1]["messages"]
    assert repair[-2] == {"role": "assistant", "content": '{"answer": "yes"}'}
    assert repair[-1]["role"] == "user" and "number" in repair[-1]["content"]


async def test_repair_exhausted_raises_response_error() -> None:
    bad = (200, _completion("not json at all"))
    server = Server(bad, bad, bad)
    llm = _llm(server, mode="prompt", repair_attempts=2)
    with pytest.raises(LLMResponseError, match="after 3 attempt"):  # EC-12
        await llm.generate(system="s", user="u", schema=Answer)
    assert len(server.bodies) == 3


async def test_zero_repair_attempts_fails_first_invalid() -> None:
    server = Server((200, _completion("{}")))
    with pytest.raises(LLMResponseError, match="after 1 attempt"):
        await _llm(server, mode="prompt", repair_attempts=0).generate(system="s", user="u", schema=Answer)
    assert len(server.bodies) == 1


async def test_length_finish_reason_raises_truncated_without_repair() -> None:
    server = Server((200, _completion('{"answer": "ye', finish="length")))  # EC-13
    with pytest.raises(LLMResponseError, match="INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS"):
        await _llm(server, mode="prompt", repair_attempts=3).generate(system="s", user="u", schema=Answer)
    assert len(server.bodies) == 1


@pytest.mark.parametrize("mode", ["auto", "schema"])
async def test_length_finish_reason_in_schema_mode_is_response_error(mode: str) -> None:
    # VD-3 / EC-13: on a server that enforces the schema, parse() raises LengthFinishReasonError itself
    server = Server((200, _completion('{"answer": "ye', finish="length")))
    llm = _llm(server, mode=mode, repair_attempts=3)
    with pytest.raises(LLMResponseError, match="INVESTIGATOR_LOCAL_MAX_OUTPUT_TOKENS"):
        await llm.generate(system="s", user="u", schema=Answer)
    assert len(server.bodies) == 1  # no repair
    assert llm.usage.calls == 1 and llm.usage.input_tokens == 11


async def test_content_filter_in_schema_mode_is_refusal() -> None:
    server = Server((200, _completion("", finish="content_filter")))
    with pytest.raises(LLMRefusalError):
        await _llm(server).generate(system="s", user="u", schema=Answer)


async def test_images_sent_as_image_url_parts() -> None:
    server = Server((200, _completion(GOOD)))
    llm = _llm(server, mode="prompt", supports_images=True)
    await llm.generate(system="s", user="look", schema=Answer, images=[ImageInput(b"\x89PNG")])
    content = server.bodies[0]["messages"][1]["content"]
    assert content[0]["type"] == "image_url" and content[0]["image_url"]["url"].startswith(
        "data:image/png;base64,"
    )
    assert content[-1] == {"type": "text", "text": "look"}


async def test_images_refused_when_not_supported() -> None:
    server = Server()
    with pytest.raises(LLMConfigError, match="INVESTIGATOR_LOCAL_SUPPORTS_IMAGES"):
        await _llm(server).generate(system="s", user="u", schema=Answer, images=[ImageInput(b"x")])
    assert server.bodies == []


async def test_max_output_tokens_passed_only_when_set() -> None:
    server = Server((200, _completion(GOOD)), (200, _completion(GOOD)))
    await _llm(server, mode="prompt", max_output_tokens=4096).generate(system="s", user="u", schema=Answer)
    await _llm(server, mode="prompt").generate(system="s", user="u", schema=Answer)
    assert server.bodies[0]["max_completion_tokens"] == 4096
    assert "max_completion_tokens" not in server.bodies[1]


async def test_connection_error_is_retryable_llm_error() -> None:
    llm = _llm()  # EC-15: the server went away mid-run
    llm._client = openai.AsyncOpenAI(
        base_url=BASE,
        api_key="local",
        max_retries=0,
        http_client=httpx2.AsyncClient(
            transport=httpx2.MockTransport(_raising(httpx2.ConnectError("refused")))
        ),
    )
    with pytest.raises(LLMError) as info:
        await llm.generate(system="s", user="u", schema=Answer)
    assert info.value.retryable and "127.0.0.1:1919" in info.value.user_message


async def test_auth_error_maps_to_llm_auth_error() -> None:
    server = Server((401, {"error": {"message": "bad key"}}))
    with pytest.raises(LLMAuthError, match="INVESTIGATOR_LOCAL_API_KEY"):
        await _llm(server).generate(system="s", user="u", schema=Answer)


async def test_preflight_ok() -> None:
    server = Server()
    await _llm(server).preflight()
    assert server.paths == ["/v1/models"]


async def test_preflight_unreachable_is_config_error() -> None:
    llm = _llm()  # EC-7
    llm._client = openai.AsyncOpenAI(
        base_url=BASE,
        api_key="local",
        max_retries=0,
        http_client=httpx2.AsyncClient(
            transport=httpx2.MockTransport(_raising(httpx2.ConnectError("refused")))
        ),
    )
    with pytest.raises(LLMConfigError, match="not reachable at http://127.0.0.1:1919/v1"):
        await llm.preflight()


async def test_preflight_model_not_served_lists_available() -> None:
    server = Server(models=(200, {"object": "list", "data": [{"id": "qwen3", "object": "model"}]}))  # EC-8
    with pytest.raises(LLMConfigError, match="does not serve model gpt-oss-20b; available: qwen3"):
        await _llm(server).preflight()


async def test_preflight_models_404_continues() -> None:
    server = Server(models=(404, {"error": {"message": "not found"}}))  # EC-16
    await _llm(server).preflight()


async def test_wrong_shape_json_in_auto_mode_repairs_and_keeps_schema_mode() -> None:
    # CR-14: JSON of the wrong shape is a model slip, not proof the server ignores the schema
    server = Server((200, _completion('{"answer": 1}')), (200, _completion(GOOD)), (200, _completion(GOOD)))
    llm = _llm(server, repair_attempts=1)
    assert await llm.generate(system="s", user="u", schema=Answer) == Answer(answer="yes", number=3)
    assert llm.usage.calls == 2 and "response_format" not in server.bodies[1]
    assert "Your reply was not valid" in server.bodies[1]["messages"][-1]["content"]
    assert llm._mode == "auto"
    await llm.generate(system="s", user="u", schema=Answer)
    assert "response_format" in server.bodies[2]  # constrained decoding is still used


@pytest.mark.parametrize("reply", ['{"answer": 1}', "The answer is five.", ""])
async def test_schema_mode_invalid_reply_goes_to_repair(reply: str) -> None:
    # CR-13: in schema mode any unusable reply is repaired; the mode never changes
    server = Server((200, _completion(reply)), (200, _completion(GOOD)))
    llm = _llm(server, mode="schema", repair_attempts=1)
    assert await llm.generate(system="s", user="u", schema=Answer) == Answer(answer="yes", number=3)
    assert ["response_format" in b for b in server.bodies] == [True, False]
    assert server.bodies[1]["messages"][-1]["content"].startswith("Your reply was not valid")
    assert llm._mode == "schema" and llm.usage.calls == 2


async def test_schema_mode_invalid_reply_without_repairs_fails() -> None:
    server = Server((200, _completion('{"answer": 1}')))
    with pytest.raises(LLMResponseError, match="after 1 attempt"):
        await _llm(server, mode="schema", repair_attempts=0).generate(system="s", user="u", schema=Answer)
    assert len(server.bodies) == 1


async def test_empty_reply_in_auto_mode_repairs_and_keeps_schema_mode() -> None:
    # CR-13/CR-14: parsed is None with no text is not evidence of an ignored schema
    server = Server((200, _completion("")), (200, _completion(GOOD)))
    llm = _llm(server, repair_attempts=1)
    assert await llm.generate(system="s", user="u", schema=Answer) == Answer(answer="yes", number=3)
    assert ["response_format" in b for b in server.bodies] == [True, False]
    assert llm._mode == "auto"


async def test_content_filter_in_prompt_mode_is_refusal_without_repair() -> None:
    server = Server((200, _completion("", finish="content_filter")))  # CR-15
    with pytest.raises(LLMRefusalError):
        await _llm(server, mode="prompt", repair_attempts=3).generate(system="s", user="u", schema=Answer)
    assert len(server.bodies) == 1


@pytest.mark.parametrize("repair_attempts", [0, 1])
async def test_auto_switches_when_server_ignores_response_format(repair_attempts: int) -> None:
    # CR-1: a 200 in free text to response_format → prompt mode from now on; the reply doesn't
    # use up the repair budget, so even repair_attempts=0 gets one prompt-mode attempt
    server = Server(
        (200, _completion("The answer is five.")), (200, _completion(GOOD)), (200, _completion(GOOD))
    )
    llm = _llm(server, repair_attempts=repair_attempts)
    assert await llm.generate(system="s", user="u", schema=Answer) == Answer(answer="yes", number=3)
    assert await llm.generate(system="s", user="u", schema=Answer) == Answer(answer="yes", number=3)
    assert llm._mode == "prompt"
    assert ["response_format" in b for b in server.bodies] == [True, False, False]
    assert "Reply with exactly one JSON object" in server.bodies[1]["messages"][0]["content"]


async def test_mode_switch_warns_once(caplog: pytest.LogCaptureFixture) -> None:
    # CR-8: concurrent first calls each get the 400, but the switch is logged once
    import asyncio

    def handler(request: httpx2.Request) -> httpx2.Response:
        if "response_format" in json.loads(request.content):
            return httpx2.Response(400, json=NO_CONSTRAINED)
        return httpx2.Response(200, json=_completion(GOOD))

    llm = _llm()
    llm._client = openai.AsyncOpenAI(
        base_url=BASE,
        api_key="local",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    with caplog.at_level("WARNING", logger="investigator.llm.local_client"):
        results = await asyncio.gather(*(llm.generate(system="s", user="u", schema=Answer) for _ in range(3)))
    assert results == [Answer(answer="yes", number=3)] * 3
    assert sum("using prompt-mode JSON" in r.getMessage() for r in caplog.records) == 1


@pytest.mark.parametrize(
    "models",
    [
        (200, "<html><body>Open WebUI</body></html>"),
        (200, {"unexpected": True}),
    ],
)
async def test_preflight_non_openai_answer_is_config_error(models: tuple[int, Any]) -> None:
    server = Server(models=models)  # CR-3: e.g. the base URL misses /v1 and hits a web UI
    with pytest.raises(LLMConfigError, match="did not answer /models like an OpenAI-compatible API"):
        await _llm(server).preflight()


async def test_preflight_malformed_model_list_is_config_error() -> None:
    server = Server(models=(200, {"object": "list", "data": "nope"}))  # no usable ids: exit 2 too
    with pytest.raises(LLMConfigError, match="does not serve model gpt-oss-20b"):
        await _llm(server).preflight()


def _json_mode_server(seen: list[bool]) -> LocalLLM:
    """A server that maps response_format to plain JSON mode: without the schema in the system
    prompt the model answers with JSON of its own shape (CR-20)."""

    def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        seen.append("response_format" in body)
        if '"answer"' in body["messages"][0]["content"]:  # the schema is in the system prompt
            return httpx2.Response(200, json=_completion(GOOD))
        return httpx2.Response(200, json=_completion('{"result": 5}'))

    return _llm_with(handler)


def _llm_with(handler: Callable[[httpx2.Request], httpx2.Response], **kw: Any) -> LocalLLM:
    llm = _llm(**kw)
    llm._client = openai.AsyncOpenAI(
        base_url=BASE,
        api_key="local",
        max_retries=0,
        http_client=httpx2.AsyncClient(transport=httpx2.MockTransport(handler)),
    )
    return llm


@pytest.mark.parametrize("repairs", [0, 1])
async def test_auto_switches_after_repeated_wrong_shape_json(repairs: int) -> None:
    # CR-20: two wrong-shape replies in a row are evidence the server ignores the schema
    seen: list[bool] = []
    llm = _json_mode_server(seen)
    llm._repair_attempts = repairs
    results: list[Answer | None] = []
    for _ in range(4):
        try:
            results.append(await llm.generate(system="s", user="u", schema=Answer))
        except LLMResponseError:
            results.append(None)
    good = Answer(answer="yes", number=3)
    # the first miss is repaired (or fails with no repairs left); the second switches for good
    assert results == [good if repairs else None, good, good, good]
    assert llm._mode == "prompt"
    assert seen.count(True) == 2  # response_format is sent only twice, never after the switch
    assert len(seen) == (2 if repairs else 1) + 2 + 2


async def test_one_wrong_shape_slip_between_successes_never_switches() -> None:
    # CR-14 kept: a success resets the count, so isolated slips don't drop constrained decoding
    server = Server(
        (200, _completion('{"answer": 1}')),
        (200, _completion(GOOD)),  # repair
        (200, _completion(GOOD)),  # schema-path success resets the count
        (200, _completion('{"answer": 1}')),
        (200, _completion(GOOD)),  # repair
    )
    llm = _llm(server, repair_attempts=1)
    for _ in range(3):
        assert await llm.generate(system="s", user="u", schema=Answer) == Answer(answer="yes", number=3)
    assert llm._mode == "auto"
    assert ["response_format" in b for b in server.bodies] == [True, False, True, True, False]


async def test_schema_mode_never_switches_on_repeated_wrong_shape() -> None:
    seen: list[bool] = []
    llm = _json_mode_server(seen)
    llm._mode = "schema"
    for _ in range(3):
        await llm.generate(system="s", user="u", schema=Answer)
    assert llm._mode == "schema" and seen == [True, False] * 3


EMPTY_CHOICES = {"id": "x", "object": "chat.completion", "created": 0, "model": "m", "choices": []}
ERROR_BODY = {"error": {"message": "upstream provider failed", "code": 502}}


def _with_choices(choices: Any) -> dict[str, Any]:
    return {**_completion(GOOD), "choices": choices}


@pytest.mark.filterwarnings("ignore:Pydantic serializer warnings:UserWarning")  # content-int, on purpose
@pytest.mark.parametrize("mode", ["auto", "schema", "prompt"])
@pytest.mark.parametrize(
    "response",
    [
        httpx2.Response(200, json=EMPTY_CHOICES),
        httpx2.Response(200, json=ERROR_BODY),
        httpx2.Response(200, text="<html>proxy error</html>", headers={"content-type": "text/html"}),
        # a body cut off by a proxy: JSONDecodeError is a ValueError, never a bad-schema reply
        httpx2.Response(200, content=b'{"choices": [', headers={"content-type": "application/json"}),
        httpx2.Response(200, json=_with_choices({"0": _completion(GOOD)["choices"][0]})),
        httpx2.Response(200, json=_with_choices([{"index": 0, "finish_reason": "stop", "message": "hi"}])),
        httpx2.Response(
            200,
            json=_with_choices(
                [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": 5}}]
            ),
        ),
        # cut inside a multi-byte character (an en dash): UnicodeDecodeError, a ValueError (CR-19)
        httpx2.Response(
            200,
            content=b'{"choices": [{"message": {"content": "a \xe2\x80',
            headers={"content-type": "application/json"},
        ),
        # nesting deeper than the JSON decoder's recursion limit: RecursionError (CR-29)
        httpx2.Response(200, content=b"[" * 200_000, headers={"content-type": "application/json"}),
    ],
    ids=[
        "empty-choices",
        "error-body",
        "html",
        "truncated-json",
        "choices-not-list",
        "message-str",
        "content-int",
        "truncated-utf8",
        "deep-nesting",
    ],
)
async def test_malformed_200_is_response_error(mode: str, response: httpx2.Response) -> None:
    # CR-19: stage handlers and summarize catch only LLMError, so nothing else may escape; a broken
    # reply says nothing about schema support, so auto mode keeps constrained decoding
    llm = _llm_with(lambda request: response, mode=mode)
    with pytest.raises(LLMResponseError, match="without a completion"):
        await llm.generate(system="s", user="u", schema=Answer)
    assert llm.usage.calls == 1
    assert llm._mode == mode


@pytest.mark.parametrize("repairs", [0, 1])
async def test_requests_in_flight_at_the_switch_are_not_charged_a_repair(repairs: int) -> None:
    # CR-26: once a concurrent request switched to prompt mode, a wrong-shape reply to a request sent
    # before the switch is the same evidence, not a slip: it retries in prompt mode without a repair
    seen: list[bool] = []
    prompt_turns: list[int] = []  # messages per prompt-mode request: 2 fresh, 4 with a repair turn

    async def handler(request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        seen.append("response_format" in body)
        if "response_format" not in body:
            prompt_turns.append(len(body["messages"]))
        await asyncio.sleep(0.05 if "response_format" in body else 0)  # all four are in flight at once
        if '"answer"' in body["messages"][0]["content"]:
            return httpx2.Response(200, json=_completion(GOOD))
        return httpx2.Response(200, json=_completion('{"result": 5}'))

    llm = _llm_with(handler, repair_attempts=repairs)
    results = await asyncio.gather(
        *(llm.generate(system="s", user="u", schema=Answer) for _ in range(4)), return_exceptions=True
    )
    failures = [r for r in results if isinstance(r, Exception)]
    # only the first miss is a slip: it fails with no repairs left, or is repaired
    assert len(failures) == (0 if repairs else 1)
    assert all(isinstance(f, LLMResponseError) for f in failures)
    assert llm._mode == "prompt"
    assert seen.count(True) == 4 and len(seen) == 4 + (1 if repairs else 0) + 3
    assert sorted(prompt_turns) == [2, 2, 2] + ([4] if repairs else [])


@pytest.mark.filterwarnings("ignore:Pydantic serializer warnings:UserWarning")  # bad usage, on purpose
@pytest.mark.parametrize("mode", ["auto", "schema", "prompt"])
async def test_non_numeric_usage_is_ignored(mode: str) -> None:
    # CR-30: usage is informational; a server's odd token counts must not fail the call
    body = {**_completion(GOOD), "usage": {"prompt_tokens": "abc", "completion_tokens": True}}
    llm = _llm_with(lambda request: httpx2.Response(200, json=body), mode=mode)
    assert await llm.generate(system="s", user="u", schema=Answer) == Answer(answer="yes", number=3)
    assert llm.usage.calls == 1
    assert (llm.usage.input_tokens, llm.usage.output_tokens, llm.usage.tokens_reported) == (0, 0, False)


@pytest.mark.parametrize("mode", ["auto", "prompt"])
async def test_400_naming_json_schema_in_prompt_mode_is_llm_error(mode: str) -> None:
    # CR-5: a 400 to a request without response_format is not "no constrained decoding"; it must
    # surface as an LLMError (auto: the first call switches, the prompt-mode call gets the 400)
    server = Server((400, NO_CONSTRAINED), (400, NO_CONSTRAINED))
    llm = _llm(server, mode=mode)
    with pytest.raises(LLMError, match=r"rejected the request \(400\)"):
        await llm.generate(system="s", user="u", schema=Answer)
    assert llm._mode == "prompt"
    assert ["response_format" in b for b in server.bodies] == ([True, False] if mode == "auto" else [False])


async def test_blank_reply_in_flight_at_the_switch_is_not_charged_a_repair() -> None:
    # CR-26: request A's 400 switches to prompt mode while request B is in flight; B's blank reply
    # then retries fresh in prompt mode instead of using up the (zero) repair budget
    prompt_turns: list[int] = []
    sent = 0

    async def handler(request: httpx2.Request) -> httpx2.Response:
        nonlocal sent
        body = json.loads(request.content)
        if "response_format" not in body:
            prompt_turns.append(len(body["messages"]))
            return httpx2.Response(200, json=_completion(GOOD))
        sent += 1
        if sent == 1:
            return httpx2.Response(400, json=NO_CONSTRAINED)
        await asyncio.sleep(0.05)  # B answers after A switched
        return httpx2.Response(200, json=_completion(""))

    llm = _llm_with(handler, repair_attempts=0)
    results = await asyncio.gather(*(llm.generate(system="s", user="u", schema=Answer) for _ in range(2)))
    assert results == [Answer(answer="yes", number=3)] * 2
    assert prompt_turns == [2, 2]


async def test_unexpected_error_becomes_response_error_and_is_logged(
    caplog: pytest.LogCaptureFixture,
) -> None:
    # safety net: stage handlers and summarize catch only LLMError, so nothing else may leave
    # generate(); the cause is logged at ERROR so a bug in this client stays visible (CR-27)
    llm = _llm()

    async def broken(*args: Any, **kwargs: Any) -> Any:
        raise RuntimeError("boom")

    llm._call = broken  # type: ignore[method-assign]
    with (
        caplog.at_level("ERROR", logger="investigator.llm.local_client"),
        pytest.raises(LLMResponseError, match="unexpected error"),
    ):
        await llm.generate(system="s", user="u", schema=Answer)
    assert any("RuntimeError" in r.getMessage() and r.levelname == "ERROR" for r in caplog.records)
