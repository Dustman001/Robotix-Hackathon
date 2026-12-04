import asyncio
from typing import Any

import pytest
from fakes import ARTICLE, FakeLLM, FakeSearch

from investigator.analyses import AnalysisRegistry, Busy
from investigator.config import Settings
from investigator.domain import FindingExtraction, ProviderChoice, QueryPlan
from investigator.llm.base import LLMAuthError


def _registry(llm: Any, search: Any | None = None, **settings: Any) -> AnalysisRegistry:
    s = Settings(_env_file=None, **settings)  # type: ignore[call-arg]
    return AnalysisRegistry(
        s,
        resolve_choice=lambda: ProviderChoice(provider="openai", model="gpt-x"),
        client_builder=lambda choice: llm,
        search=search or FakeSearch(),
        llm_semaphore=asyncio.Semaphore(4),
    )


async def _finish(reg: AnalysisRegistry, analysis_id: str) -> None:
    a = reg.get(analysis_id)
    assert a is not None and a.task is not None
    await asyncio.wait_for(a.task, timeout=10)


async def test_start_records_provider_and_emits_started() -> None:
    llm = FakeLLM()
    reg = _registry(llm)
    a = reg.start(ARTICLE)
    assert a.events[0].type == "analysis_started"
    assert a.events[0].data["provider"] == "openai"
    await _finish(reg, a.id)
    assert a.status == "done"
    assert a.snapshot()["provider"] == "openai"
    assert len(a.snapshot()["results"]) == 2
    assert llm.closed is True


async def test_cap_allows_exactly_max_active() -> None:
    gate = asyncio.Event()
    reg = _registry(FakeLLM(block=gate))

    async def try_start() -> str:
        await asyncio.sleep(0)
        try:
            reg.start(ARTICLE)
            return "ok"
        except Busy:
            return "busy"

    outcomes = await asyncio.gather(*(try_start() for _ in range(10)))
    assert outcomes.count("ok") == 2 and outcomes.count("busy") == 8
    gate.set()
    await reg.shutdown()


async def test_subscribe_replays_after_last_seq_without_gaps_or_duplicates() -> None:
    reg = _registry(FakeLLM(delay_s=0.02))
    a = reg.start(ARTICLE)
    # Let a few events accumulate, then subscribe from seq 3.
    while len(a.events) < 4:
        await asyncio.sleep(0.01)
    seqs = [e.seq async for e in reg.subscribe(a.id, last_seq=3)]
    assert seqs == list(range(4, len(a.events) + 1))
    assert a.events[-1].type == "analysis_done"


async def test_subscribe_after_finish_replays_everything_and_ends() -> None:
    reg = _registry(FakeLLM())
    a = reg.start(ARTICLE)
    await _finish(reg, a.id)
    events = [e async for e in reg.subscribe(a.id, last_seq=0)]
    assert [e.seq for e in events] == list(range(1, len(a.events) + 1))


async def test_provider_auth_error_marks_failed_with_message() -> None:
    llm = FakeLLM(errors={FindingExtraction: LLMAuthError("openai", "La clave de OpenAI fue rechazada")})
    reg = _registry(llm)
    a = reg.start(ARTICLE)
    await _finish(reg, a.id)
    assert a.status == "failed"
    assert a.events[-1].type == "analysis_failed"
    assert "OpenAI" in a.events[-1].data["message"]


async def test_auth_error_during_investigation_fails_analysis() -> None:
    llm = FakeLLM(errors={QueryPlan: LLMAuthError("openai", "clave rechazada")})
    reg = _registry(llm)
    a = reg.start(ARTICLE)
    await _finish(reg, a.id)
    assert a.status == "failed"


async def test_unexpected_exception_marks_failed() -> None:
    llm = FakeLLM(errors={FindingExtraction: RuntimeError("boom")})
    reg = _registry(llm)
    a = reg.start(ARTICLE)
    await _finish(reg, a.id)
    assert a.status == "failed"
    assert "inesperado" in (a.error or "")


async def test_client_builder_failure_marks_failed() -> None:
    def builder(choice: ProviderChoice) -> Any:
        raise LLMAuthError("openai", "Falta la clave")

    reg = AnalysisRegistry(
        Settings(_env_file=None),  # type: ignore[call-arg]
        resolve_choice=lambda: ProviderChoice(provider="openai", model="m"),
        client_builder=builder,
        search=FakeSearch(),
        llm_semaphore=asyncio.Semaphore(1),
    )
    a = reg.start(ARTICLE)
    await _finish(reg, a.id)
    assert a.status == "failed" and a.error == "Falta la clave"


async def test_lru_evicts_oldest_finished() -> None:
    reg = _registry(FakeLLM(), max_stored_analyses=2)
    ids = []
    for _ in range(3):
        a = reg.start(ARTICLE)
        await _finish(reg, a.id)
        ids.append(a.id)
    assert reg.get(ids[0]) is None
    assert reg.get(ids[1]) is not None and reg.get(ids[2]) is not None


async def test_shutdown_cancels_running() -> None:
    gate = asyncio.Event()
    reg = _registry(FakeLLM(block=gate))
    a = reg.start(ARTICLE)
    await asyncio.sleep(0.01)
    await reg.shutdown()
    assert a.status == "failed"
    assert a.task is not None and a.task.cancelled()


async def test_slow_subscriber_is_dropped_and_can_replay(monkeypatch: pytest.MonkeyPatch) -> None:
    import investigator.analyses as mod

    monkeypatch.setattr(mod, "SUBSCRIBER_QUEUE_SIZE", 2)
    gate = asyncio.Event()
    reg = _registry(FakeLLM(block=gate))
    a = reg.start(ARTICLE)
    stream = reg.subscribe(a.id, last_seq=0)
    first = await anext(stream)  # replayed analysis_started; now registered and not reading
    for i in range(5):
        reg._emit(a, "test_event", {"i": i})
    assert not a.subscribers  # dropped on overflow
    rest = [e.seq async for e in stream]  # drains what it had, then the sentinel ends it
    assert rest and rest[-1] < a.events[-1].seq
    gate.set()
    await _finish(reg, a.id)
    replay = [e.seq async for e in reg.subscribe(a.id, last_seq=first.seq)]
    assert replay == list(range(2, len(a.events) + 1))
