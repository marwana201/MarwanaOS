"""In-process realtime pub/sub + ephemeral presence/typing (Phase G).

Same architecture as ``notification_events``: each SSE connection
registers a bounded ``queue.Queue`` under its user id. Chat events are
published **after commit** by API endpoints, so a rolled-back
transaction never emits. Payloads carry the serialized object (a
message, a reaction update, a read cursor) — this is safe because
publication is addressed per-member: ``emit_to_users`` only ever
targets accounts that are active members of the conversation at
publish time.

Event types: ``message.created|edited|deleted``,
``reaction.updated``, ``read.updated``, ``member.updated``,
``conversation.updated``, ``typing``, ``presence``.

Presence and typing are deliberately ephemeral: bounded in-memory
state, never persisted, and presence failures can never break message
delivery. Typing events expire after ``TYPING_TTL_SECONDS`` and are
rate-limited per (conversation, user).

Limitation (documented): the registry is per-process. Multiple
backend workers would need a shared broker; the local deployment is
single-process. Clients always keep polling/re-fetch as the source of
truth, so a missed event degrades to normal reconnect behaviour.
"""

from __future__ import annotations

import queue
import threading
import time
from typing import Any

_lock = threading.Lock()
_subscribers: dict[str, set[queue.Queue]] = {}

_MAX_EVENTS = 200  # drop-oldest bound; clients resync via REST

# --- ephemeral presence -----------------------------------------------------

PRESENCE_TTL_SECONDS = 90

_presence: dict[str, dict[str, Any]] = {}   # user_id -> {status,last_seen}
_presence_lock = threading.Lock()

# --- ephemeral typing --------------------------------------------------------

TYPING_TTL_SECONDS = 6.0
_typing: dict[tuple[str, str], float] = {}  # (conv_id,user_id) -> expiry
_typing_lock = threading.Lock()
_typing_last: dict[tuple[str, str], float] = {}
TYPING_MIN_INTERVAL = 2.0  # seconds between accepted typing pings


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


def _deliver(user_ids: list[str], event: dict[str, Any]) -> None:
    with _lock:
        targets = []
        for uid in user_ids:
            targets.extend(_subscribers.get(uid, ()))
    for q in targets:
        try:
            q.put_nowait(event)
        except queue.Full:
            pass


def emit_to_users(user_ids: list[str], event: dict[str, Any]) -> None:
    """Publish one event dict to each user's SSE queues (non-blocking)."""
    if user_ids:
        _deliver(list(dict.fromkeys(user_ids)), event)


def subscriber_count() -> int:
    with _lock:
        return sum(len(s) for s in _subscribers.values())


# ---------------------------------------------------------------------------
# Presence — bounded in-memory; last_seen granularity only.
# ---------------------------------------------------------------------------

def presence_touch(user_id: str, status: str = "online") -> None:
    now = time.time()
    with _presence_lock:
        _presence[user_id] = {"status": status, "last_seen": now}
        if len(_presence) > 50000:  # bound memory
            cutoff = now - PRESENCE_TTL_SECONDS * 10
            for k in [k for k, v in _presence.items()
                      if v["last_seen"] < cutoff]:
                _presence.pop(k, None)


def presence_remove(user_id: str) -> None:
    with _presence_lock:
        _presence.pop(user_id, None)


def presence_of(user_id: str) -> dict[str, Any]:
    """Return {'online': bool, 'last_seen': epoch|None} for one user."""
    now = time.time()
    with _presence_lock:
        p = _presence.get(user_id)
        if p is None:
            return {"online": False, "last_seen": None}
        if p["status"] == "online" and \
                now - p["last_seen"] <= PRESENCE_TTL_SECONDS:
            return {"online": True, "last_seen": None}
        return {"online": False, "last_seen": p["last_seen"]}


def presence_many(user_ids: list[str]) -> dict[str, dict[str, Any]]:
    return {uid: presence_of(uid) for uid in user_ids}


# ---------------------------------------------------------------------------
# Typing — ephemeral, rate-limited, auto-expiring.
# ---------------------------------------------------------------------------

def typing_allowed(conversation_id: str, user_id: str) -> bool:
    """Rate-limit typing pings; also sweeps expired entries lazily."""
    key = (conversation_id, user_id)
    now = time.time()
    with _typing_lock:
        if len(_typing) > 10000:
            for k in [k for k, v in _typing.items() if v < now]:
                _typing.pop(k, None)
                _typing_last.pop(k, None)
        last = _typing_last.get(key, 0.0)
        if now - last < TYPING_MIN_INTERVAL:
            return False
        _typing_last[key] = now
        _typing[key] = now + TYPING_TTL_SECONDS
        return True


def typing_active(conversation_id: str) -> list[str]:
    """User ids currently typing in a conversation (unexpired)."""
    now = time.time()
    with _typing_lock:
        return [uid for (cid, uid), exp in _typing.items()
                if cid == conversation_id and exp > now]
