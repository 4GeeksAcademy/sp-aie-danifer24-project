"""In-process fan-out for live RFP ticket notifications.

This broker is intentionally lightweight for a single API process. For multiple
workers/replicas, replace it with Redis Pub/Sub or another shared event bus.
"""
from __future__ import annotations

import asyncio
import json
import logging
from typing import Any

from fastapi import Request

logger = logging.getLogger(__name__)


class RFPEventBroker:
    def __init__(self) -> None:
        self._subscribers: set[tuple[asyncio.AbstractEventLoop, asyncio.Queue[str]]] = set()

    def subscribe(self) -> asyncio.Queue[str]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        self._subscribers.add((asyncio.get_running_loop(), queue))
        return queue

    def unsubscribe(self, queue: asyncio.Queue[str]) -> None:
        self._subscribers = {(loop, item) for loop, item in self._subscribers if item is not queue}

    def publish(self, event_name: str, payload: dict[str, Any]) -> None:
        frame = f"event: {event_name}\ndata: {json.dumps(payload, ensure_ascii=False, default=str)}\n\n"
        for loop, queue in tuple(self._subscribers):
            def enqueue(target: asyncio.Queue[str] = queue) -> None:
                if target.full():
                    try:
                        target.get_nowait()
                    except asyncio.QueueEmpty:
                        pass
                target.put_nowait(frame)
            try:
                loop.call_soon_threadsafe(enqueue)
            except RuntimeError:
                self.unsubscribe(queue)


rfp_event_broker = RFPEventBroker()


async def stream_rfp_events(request: Request):
    """Yield keep-alive comments and named event frames until client disconnects."""
    queue = rfp_event_broker.subscribe()
    try:
        while not await request.is_disconnected():
            try:
                yield await asyncio.wait_for(queue.get(), timeout=15)
            except asyncio.TimeoutError:
                yield ": keep-alive\n\n"
    finally:
        rfp_event_broker.unsubscribe(queue)
