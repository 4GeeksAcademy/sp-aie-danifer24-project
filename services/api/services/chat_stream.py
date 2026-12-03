"""Asynchronous orchestration of cancellable agent generations."""

from __future__ import annotations

import asyncio
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from typing import Any
from uuid import uuid4

from services.api.security import create_access_token
from services.api.services.chat_sessions import ChatSessionStore
from services.api.services.harness import pre_graph_guardrails
from services.api.services.knowledge_graph import build_knowledge_graph, knowledge_graph
from services.api.services.rag_generation import GenerationCancelled, stream_answer
from mcps.nexova_mcp.request_context import api_bearer_token

_EXECUTOR = ThreadPoolExecutor(max_workers=8, thread_name_prefix="chat-generation")


def _produce(
    question: str, session_id: str, user_id: int, cancelled: Event,
    publish: Callable[[dict[str, Any]], Any],
) -> dict[str, Any]:
    guard = pre_graph_guardrails(question)
    if guard["blocked"]:
        raise ValueError("Lo siento, solo puedo ayudarte con consultas de soporte de Nexova.")
    if guard.get("redirected"):
        text = "¡Hola! Soy el asistente comercial de Nexova. ¿En qué puedo ayudarte con servicios, tarifas o propuestas?"
        chunks = [text]
    else:
        # Preserve the existing graph, tools, prompts and post-generation
        # guardrails; only the transport delivers its approved answer in chunks.
        mcp_token = create_access_token(user_id, scopes=("incidents:read", "inventory:read"))
        ctx = api_bearer_token.set(mcp_token)
        try:
            graph = build_knowledge_graph(
                is_cancelled=cancelled.is_set,
                stream_fn=stream_answer,
            )
            latest_state = None
            for mode, payload in graph.stream(
                {"question": question, "run_id": session_id, "chunks": [], "trace": []},
                config={"configurable": {"thread_id": session_id}},
                context={"mcp_token": mcp_token},
                stream_mode=["values", "custom"],
            ):
                if cancelled.is_set():
                    raise GenerationCancelled()
                if mode == "custom" and payload.get("event") == "token_chunk":
                    publish({"event": "token_chunk", "data": {"session_id": session_id, **payload.get("data", {})}})
                elif mode == "values":
                    latest_state = payload
            state = latest_state or {}
            if state.get("error"):
                raise ValueError(state["error"])
            answer = state.get("answer", "")
            return {"answer": answer, "run_id": state.get("run_id", session_id)}
        finally:
            api_bearer_token.reset(ctx)
    answer = "".join(chunks)
    for text in chunks:
        if cancelled.is_set():
            raise GenerationCancelled()
        publish({"event": "token_chunk", "data": {"session_id": session_id, "token": text}})
    return {"answer": answer, "run_id": session_id}


async def run_turn(store: ChatSessionStore, session: Any, text: str) -> None:
    loop = asyncio.get_running_loop()
    cancelled = Event()
    message_id = str(uuid4())
    sequence = 0
    user_msg = {"message_id": str(uuid4()), "role": "user", "text": text, "status": "completed"}
    session.messages.append(user_msg)
    await store.save_message(session, user_msg)
    assistant_msg = {"message_id": message_id, "role": "assistant", "text": "", "status": "streaming"}
    session.messages.append(assistant_msg)
    await store.save_message(session, assistant_msg)
    await store.publish(session.session_id, {"event": "user_message", "data": {"session_id": session.session_id, "text": text, "message_id": user_msg["message_id"]}})

    def publish(event: dict[str, Any]) -> None:
        nonlocal sequence
        if event["event"] == "token_chunk":
            sequence += 1
            event["data"]["sequence"] = sequence
            event["data"]["message_id"] = message_id
            assistant_msg["text"] += event["data"].get("token", "")
            try:
                asyncio.run_coroutine_threadsafe(store.save_message(session, assistant_msg), loop).result()
            except Exception:
                # A storage outage must not silently terminate generation by callback error.
                # Surface it to the turn task, which marks the turn failed and reports it.
                raise
        asyncio.run_coroutine_threadsafe(store.publish(session.session_id, event), loop).result()

    future = loop.run_in_executor(
        _EXECUTOR, _produce, text, session.session_id, session.user_id, cancelled, publish
    )
    async def wait_for_worker() -> dict[str, Any]:
        return await asyncio.shield(future)

    worker_waiter = asyncio.create_task(wait_for_worker())
    session.generation_task = asyncio.current_task()
    try:
        result = await worker_waiter
    except (asyncio.CancelledError, GenerationCancelled):
        cancelled.set()
        worker_waiter.add_done_callback(lambda task: task.exception() if not task.cancelled() else None)
        session.status = "active"
        session.generation_task = None
        assistant_msg["status"] = "interrupted"
        await store.save_message(session, assistant_msg)
        await store.update_session_status(session)
        await store.publish(session.session_id, {"event": "generation_interrupted", "data": {"session_id": session.session_id, "message_id": message_id, "status": "interrupted"}})
        raise
    except Exception as exc:
        session.generation_task = None
        assistant_msg["status"] = "failed"
        await store.save_message(session, assistant_msg)
        await store.update_session_status(session)
        await store.publish(session.session_id, {"event": "generation_failed", "data": {"session_id": session.session_id, "message_id": message_id, "detail": str(exc)}})
        return
    assistant_msg["text"] = result["answer"]
    assistant_msg["status"] = "completed"
    session.status = "active"
    session.generation_task = None
    await store.save_message(session, assistant_msg)
    await store.update_session_status(session)
    await store.publish(session.session_id, {"event": "generation_completed", "data": {"session_id": session.session_id, "message_id": message_id, "answer": result["answer"]}})
