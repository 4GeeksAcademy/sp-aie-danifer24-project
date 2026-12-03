"""Durable chat sessions and per-session pub/sub for a single API process."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from sqlalchemy import text
from sqlmodel import Session

from services.api.database import engine as _default_engine


@dataclass
class ChatSession:
    session_id: str
    agent_id: str
    user_id: int
    client_id: str | None
    status: str
    created_at: str
    messages: list[dict[str, Any]] = field(default_factory=list)
    generation_task: asyncio.Task | None = field(default=None, repr=False)


class ChatSessionStore:
    """PostgreSQL transcript storage plus process-local WebSocket pub/sub."""

    def __init__(self, db_engine=_default_engine) -> None:
        self._memory = db_engine is None
        self.engine = db_engine
        self.sessions: dict[str, ChatSession] = {}  # Used only by isolated unit tests.
        self.subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = {}
        self._lock = asyncio.Lock()

    async def create(self, user_id: int, client_id: str | None = None) -> ChatSession:
        session = ChatSession(
            session_id=str(uuid4()), agent_id="first_line_support", user_id=user_id,
            client_id=client_id, status="active",
            created_at=datetime.now(timezone.utc).isoformat(),
        )
        if self._memory:
            async with self._lock:
                self.sessions[session.session_id] = session
            return session
        with Session(self.engine) as db:
            db.exec(text("""INSERT INTO public.chat_sessions
                (session_id, agent_id, user_id, client_id, status, created_at)
                VALUES (:session_id, :agent_id, :user_id, :client_id, :status, :created_at)"""),
                params={"session_id": session.session_id, "agent_id": session.agent_id,
                        "user_id": session.user_id, "client_id": session.client_id,
                        "status": session.status, "created_at": session.created_at})
            db.commit()
        return session

    async def get_for_user(self, session_id: str, user_id: int) -> ChatSession | None:
        if self._memory:
            async with self._lock:
                session = self.sessions.get(session_id)
                if session and session.user_id == user_id:
                    return session
                return None
        with Session(self.engine) as db:
            row = db.exec(text("""SELECT s.session_id, s.agent_id, s.user_id, s.client_id,
                s.status, s.created_at, COALESCE(jsonb_agg(
                  jsonb_build_object('message_id', m.message_id, 'role', m.role,
                    'text', m.content,
                    'status', CASE WHEN m.status = 'streaming' THEN 'interrupted' ELSE m.status END
                  ) ORDER BY m.sequence
                ) FILTER (WHERE m.message_id IS NOT NULL), '[]'::jsonb) AS messages,
                COALESCE(bool_or(m.status = 'streaming'), false) AS has_streaming
                FROM public.chat_sessions s LEFT JOIN public.chat_messages m USING (session_id)
                WHERE s.session_id = :session_id AND s.user_id = :user_id
                GROUP BY s.session_id"""), params={"session_id": session_id, "user_id": user_id}).mappings().first()
        if row is None:
            return None
        # Recover abandoned generations after API restart: retain their partial
        # transcript, but do not leave a permanently active stream in the DB.
        if row["has_streaming"]:
            with Session(self.engine) as db:
                db.exec(text("""UPDATE public.chat_messages SET status='interrupted', updated_at=now()
                    WHERE session_id=:session_id AND status='streaming'"""),
                    params={"session_id": session_id})
                db.exec(text("""UPDATE public.chat_sessions SET status='interrupted'
                    WHERE session_id=:session_id"""),
                    params={"session_id": session_id})
                db.commit()
        created_at = row["created_at"]
        return ChatSession(
            session_id=str(row["session_id"]), agent_id=row["agent_id"],
            user_id=row["user_id"], client_id=row["client_id"],
            status="interrupted" if row["has_streaming"] else row["status"],
            created_at=created_at.isoformat() if hasattr(created_at, "isoformat") else str(created_at),
            messages=[
                {**message, "status": "interrupted" if message["status"] == "streaming" else message["status"]}
                for message in (row["messages"] or [])
            ],
        )

    async def restore(self, session_id: str, user_id: int) -> ChatSession:
        session = await self.get_for_user(session_id, user_id)
        if session is None:
            raise PermissionError("Session not found or belongs to another user")
        return session

    async def save_message(self, session: ChatSession, message: dict[str, Any]) -> None:
        if self._memory:
            async with self._lock:
                existing = next((m for m in session.messages if m["message_id"] == message["message_id"]), None)
                if existing is None:
                    session.messages.append(dict(message))
                else:
                    existing.update(message)
            return
        with Session(self.engine) as db:
            params = {"message_id": message["message_id"], "session_id": session.session_id,
                      "role": message["role"], "content": message.get("text", ""),
                      "status": message["status"]}
            updated = db.exec(text("""UPDATE public.chat_messages
                SET content=:content, status=:status, updated_at=now()
                WHERE message_id=:message_id AND session_id=:session_id"""), params=params)
            if updated.rowcount == 0:
                # Serialize sequence assignment per session to prevent concurrent turns
                # from selecting the same MAX(sequence) + 1.
                db.exec(text("SELECT session_id FROM public.chat_sessions WHERE session_id=:session_id FOR UPDATE"),
                        params={"session_id": session.session_id})
                db.exec(text("""INSERT INTO public.chat_messages
                    (message_id, session_id, sequence, role, content, status, created_at, updated_at)
                    VALUES (:message_id, :session_id,
                        (SELECT COALESCE(MAX(sequence), 0) + 1 FROM public.chat_messages WHERE session_id=:session_id),
                        :role, :content, :status, now(), now())"""), params=params)
            db.commit()

    async def update_session_status(self, session: ChatSession) -> None:
        if self._memory:
            return
        with Session(self.engine) as db:
            db.exec(text("UPDATE public.chat_sessions SET status=:status WHERE session_id=:session_id"),
                    params={"status": session.status, "session_id": session.session_id})
            db.commit()

    async def subscribe(self, session_id: str) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue()
        async with self._lock:
            self.subscribers.setdefault(session_id, set()).add(queue)
        return queue

    async def unsubscribe(self, session_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        async with self._lock:
            listeners = self.subscribers.get(session_id)
            if listeners:
                listeners.discard(queue)
                if not listeners:
                    self.subscribers.pop(session_id, None)

    async def publish(self, session_id: str, event: dict[str, Any]) -> None:
        async with self._lock:
            listeners = tuple(self.subscribers.get(session_id, ()))
        for queue in listeners:
            queue.put_nowait(event)


chat_sessions = ChatSessionStore(_default_engine)
