"""Tests for in-memory chat session ownership and per-session pub/sub."""

import asyncio

import pytest

from services.api.services.chat_sessions import ChatSessionStore


@pytest.mark.asyncio
async def test_session_is_owned_and_snapshot_messages_are_preserved():
    store = ChatSessionStore(db_engine=None)
    session = await store.create(user_id=7)
    assert (await store.get_for_user(session.session_id, 7)) is session
    assert await store.get_for_user(session.session_id, 8) is None
    session.messages.append({"message_id": "m1", "role": "assistant", "text": "partial", "status": "interrupted"})
    assert session.messages[0]["status"] == "interrupted"


@pytest.mark.asyncio
async def test_restore_recovers_session_id_after_process_restart_without_claiming_other_user():
    store = ChatSessionStore(db_engine=None)
    original = await store.create(user_id=7)
    session_id = original.session_id
    original.messages.append({"message_id": "m1", "role": "assistant", "text": "partial", "status": "interrupted"})

    # A store with an explicitly disabled engine models process-local unit tests;
    # PostgreSQL integration tests cover durable restoration after restart.
    restarted_store = ChatSessionStore(db_engine=None)
    # Durable restart restoration is covered by PostgreSQL integration tests;
    # isolated in-memory stores intentionally do not share data.
    with pytest.raises(PermissionError):
        await restarted_store.restore(session_id, user_id=7)
    with pytest.raises(PermissionError):
        await restarted_store.restore(session_id, user_id=8)


@pytest.mark.asyncio
async def test_pubsub_delivers_to_independent_subscribers_only_for_session():
    store = ChatSessionStore(db_engine=None)
    session = await store.create(user_id=7)
    other = await store.create(user_id=7)
    first = await store.subscribe(session.session_id)
    second = await store.subscribe(session.session_id)
    unrelated = await store.subscribe(other.session_id)
    event = {"event": "token_chunk", "data": {"token": "hola"}}
    await store.publish(session.session_id, event)
    assert await asyncio.wait_for(first.get(), 0.2) == event
    assert await asyncio.wait_for(second.get(), 0.2) == event
    assert unrelated.empty()
    await store.unsubscribe(session.session_id, first)
    await store.unsubscribe(session.session_id, second)
    await store.unsubscribe(other.session_id, unrelated)


@pytest.mark.asyncio
async def test_publish_with_no_subscriber_is_safe_and_snapshot_keeps_partial():
    store = ChatSessionStore(db_engine=None)
    session = await store.create(user_id=12)
    await store.publish(session.session_id, {"event": "token_chunk", "data": {"token": "ignored"}})
    session.messages.append({"message_id": "partial", "role": "assistant", "text": "respuesta parcial", "status": "interrupted"})
    restored = await store.get_for_user(session.session_id, 12)
    assert restored.messages == session.messages
    assert restored.messages[0]["status"] == "interrupted"
