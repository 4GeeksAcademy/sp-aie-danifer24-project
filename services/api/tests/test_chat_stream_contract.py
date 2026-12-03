"""Contract tests for cancellable support-chat generation."""
import asyncio
from threading import Event

import pytest

from services.api.services.chat_sessions import ChatSessionStore
from services.api.services.chat_stream import run_turn


@pytest.mark.asyncio
async def test_event_contract_and_abort_has_no_late_chunks(monkeypatch):
    store = ChatSessionStore(db_engine=None)
    session = await store.create(5)
    queue = await store.subscribe(session.session_id)
    monkeypatch.setattr(
        "services.api.services.chat_stream.pre_graph_guardrails",
        lambda question: {"blocked": False, "redirected": False},
    )

    upstream_started = Event()
    release_upstream = Event()

    def fake_builder(**kwargs):
        class Graph:
            def stream(self, *args, **invoke_kwargs):
                upstream_started.set()
                while not kwargs["is_cancelled"]():
                    release_upstream.wait(0.01)
                raise RuntimeError("upstream cancelled")
                yield
        return Graph()

    monkeypatch.setattr(
        "services.api.services.chat_stream.build_knowledge_graph", fake_builder
    )
    started = asyncio.Event()
    original_publish = store.publish
    async def blocked_publish(session_id, event):
        if event["event"] == "user_message":
            started.set()
        await original_publish(session_id, event)
    monkeypatch.setattr(store, "publish", blocked_publish)
    turn = asyncio.create_task(run_turn(store, session, "¿Cuál es la tarifa?"))
    collected = []
    await started.wait()
    await asyncio.wait_for(asyncio.to_thread(upstream_started.wait), timeout=2)
    turn.cancel()
    with pytest.raises(asyncio.CancelledError):
        await asyncio.wait_for(turn, timeout=2)
    while not queue.empty():
        collected.append(queue.get_nowait())
    await asyncio.sleep(0.05)
    while not queue.empty():
        collected.append(queue.get_nowait())
    assert any(event["event"] == "user_message" for event in collected)
    assert any(event["event"] == "generation_interrupted" for event in collected)
    assert not any(event["event"] == "token_chunk" for event in collected)
    await store.unsubscribe(session.session_id, queue)


def test_stream_answer_closes_upstream_on_cancellation(monkeypatch):
    from services.api.services import rag_generation

    class Upstream:
        closed = False
        def __iter__(self):
            yield type("Chunk", (), {"choices": [type("Choice", (), {"delta": type("Delta", (), {"content": "x"})()})()]})()
        def close(self):
            self.closed = True

    upstream = Upstream()
    client = type("Client", (), {"chat": type("Chat", (), {"completions": type("Completions", (), {"create": lambda self, **kwargs: upstream})()})()})()
    monkeypatch.setenv("GENERATION_MODEL", "test")
    iterator = rag_generation.stream_answer("q", [], client=client, is_cancelled=lambda: True)
    with pytest.raises(rag_generation.GenerationCancelled):
        next(iterator)
    assert upstream.closed
