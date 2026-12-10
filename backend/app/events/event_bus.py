"""In-process asyncio.Queue pub/sub event bus backed by TaskEvent DB persistence."""

from __future__ import annotations

import asyncio
from collections import defaultdict
from contextlib import asynccontextmanager
from typing import Any, AsyncIterator

from sqlalchemy.ext.asyncio import AsyncSession

from app.models.entities import TaskEvent

EVENT_TYPES = (
    "task_started",
    "node_started",
    "node_completed",
    "node_cached",
    "audit_failed",
    "audit_passed",
    "waiting_review",
    "review_resumed",
    "node_stale",
    "task_completed",
    "task_failed",
)


class TaskEventBus:
    """In-process pub/sub keyed by task_id for live SSE streaming."""

    def __init__(self, max_queue_size: int = 1000) -> None:
        self._subscribers: dict[str, set[asyncio.Queue[dict[str, Any]]]] = defaultdict(set)
        self._max_queue_size = max_queue_size

    def subscribe(self, task_id: str) -> asyncio.Queue[dict[str, Any]]:
        """Register a new subscriber queue for a task_id."""
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=self._max_queue_size)
        self._subscribers[task_id].add(queue)
        return queue

    def unsubscribe(self, task_id: str, queue: asyncio.Queue[dict[str, Any]]) -> None:
        """Remove a subscriber queue for a task_id."""
        queues = self._subscribers.get(task_id)
        if not queues:
            return
        queues.discard(queue)
        if not queues:
            self._subscribers.pop(task_id, None)

    @asynccontextmanager
    async def subscription(self, task_id: str) -> AsyncIterator[asyncio.Queue[dict[str, Any]]]:
        """Async context manager that subscribes and cleans up automatically."""
        queue = self.subscribe(task_id)
        try:
            yield queue
        finally:
            self.unsubscribe(task_id, queue)

    def publish(self, task_id: str, event: dict[str, Any]) -> None:
        """Broadcast an event dict to all live subscribers for task_id."""
        queues = list(self._subscribers.get(task_id, ()))
        for queue in queues:
            if queue.full():
                try:
                    queue.get_nowait()
                except asyncio.QueueEmpty:
                    pass
            try:
                queue.put_nowait(event)
            except asyncio.QueueFull:
                pass


event_bus = TaskEventBus()


def serialize_task_event(event: TaskEvent) -> dict[str, Any]:
    """Convert a persisted TaskEvent ORM row into the wire SSE payload."""
    return {
        "id": event.id,
        "task_id": event.task_id,
        "event_type": event.event_type,
        "payload": event.payload_json or {},
        "created_at": event.created_at.isoformat() if event.created_at else None,
    }


async def emit_task_event(
    session: AsyncSession,
    task_id: str,
    event_type: str,
    payload: dict[str, Any] | None = None,
    *,
    commit: bool = True,
) -> dict[str, Any]:
    """Persist TaskEvent to DB first (for monotonic ID & replay), then broadcast via EventBus."""
    event = TaskEvent(
        task_id=task_id,
        event_type=event_type,
        payload_json=payload or {},
    )
    session.add(event)
    if commit:
        await session.commit()
        await session.refresh(event)
    else:
        await session.flush()

    wire_event = serialize_task_event(event)
    event_bus.publish(task_id, wire_event)
    return wire_event
