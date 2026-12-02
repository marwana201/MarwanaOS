"""In-process pub/sub for notification events (Phase D realtime).

Each SSE connection registers a ``queue.Queue`` under its user id.
``ping_user`` is called after publication commits; subscribers receive a
small ``{"type": "notification", "notification_id": ...}`` payload —
never notification content — and re-fetch the inbox over the normal
authenticated API. The persistent inbox remains the source of truth, so
a missed ping is recovered on reconnect/next poll.

Limitation: this registry is per-process. Multiple backend workers
would each need their own subscribers; a ping published on worker A is
not visible to a connection held by worker B. For the local development
deployment (single process) this is correct. A shared broker would be
required for multi-worker production — documented, not implemented.
"""

from __future__ import annotations

import queue
import threading
from typing import Any

_lock = threading.Lock()
_subscribers: dict[str, set[queue.Queue]] = {}

_MAX_EVENTS = 100  # drop oldest beyond this — clients resync via inbox


def subscribe(user_id: str) -> queue.Queue:
    q: queue.Queue = queue.Queue(maxsize=_MAX_EVENTS)
    with _lock:
        _subscribers.setdefault(user_id, set()).add(q)
    return q


def unsubscribe(user_id: str, q: queue.Queue) -> None:
    with _lock:
        subs = _subscribers.get(user_id)
        if subs:
            subs.discard(q)
            if not subs:
                _subscribers.pop(user_id, None)


def ping_user(user_id: str, notification_id: str) -> None:
    "*Never blocks publication: full queues drop the ping.*"
    event: dict[str, Any] = {
        "type": "notification",
        "notification_id": notification_id,
    }
    with _lock:
        subs = list(_subscribers.get(user_id, ()))
    for q in subs:
        try:
            q.put_nowait(event)
        except queue.Full:
            pass
