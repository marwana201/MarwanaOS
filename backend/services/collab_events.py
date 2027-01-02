"""In-process realtime pub/sub + ephemeral presence for collaboration.

Same single-process architecture as ``chat_events`` /
``notification_events``: each SSE connection registers a bounded
``queue.Queue`` under its user id; document events are published
**after commit** by the API layer, addressed per-user. Recipients are
recomputed from *current* authorization at publish time, so a revoked
share or removed workspace member simply stops receiving future
events — already-delivered events are harmless hints (clients always
re-authorize on every REST call).

Event types:
- ``collab.ops``        {document_id, revision, ops:[...]}  live ops
- ``collab.presence``   {document_id, participants:[...]}   roster
- ``collab.document``   {document_id, revision, kind}       meta (restore/archive)

Presence is ephemeral in-memory state scoped per document session —
never persisted, never an audit record, and it never grants access.
Sessions expire after ``PRESENCE_TTL_SECONDS`` without a heartbeat.

Limitation (documented): the registry is per-process. Multi-worker
deployments need a shared broker; clients recover via the persisted
operation log + REST catch-up, so a missed event degrades to normal
reconnect behaviour.
"""

from __future__ import annotations

import queue
import threading
import time
import uuid
from typing import Any

_lock = threading.Lock()
_subscribers: dict[str, set[queue.Queue]] = {}

_MAX_EVENTS = 200  # drop-oldest bound; clients resync via REST

# --- document presence -------------------------------------------------------
# doc_id -> { session_id -> {user_id, name, username, state, last_seen} }

PRESENCE_TTL_SECONDS = 60.0
_presence: dict[str, dict[str, dict[str, Any]]] = {}
_presence_lock = threading.Lock()

# Throttle presence-change broadcasts per document.
_presence_emit_at: dict[str, float] = {}
PRESENCE_EMIT_MIN_INTERVAL = 1.0

# --- cursors (WP-COLLAB-A) -----------------------------------------------------
# Cursor-posities zijn ephemeral net als presence: ze leven alleen in
# heartbeat/presence-events en worden nooit gepersisteerd. Elke sessie
# krijgt een stabiele kleur (afgeleid van user_id) zodat cursors en
# presence-kaartjes over alle clients identiek outbound.
CURSOR_COLORS = (
    "#e5534b", "#3e8ef7", "#30a46c", "#e5a13c", "#9a6ee8",
    "#12a5b8", "#e35ba6", "#7c8a3f",
)

_cursor_emit_at: dict[str, float] = {}
CURSOR_EMIT_MIN_INTERVAL = 0.066  # ~15 updates/sec per sessie


def color_for(user_id: str) -> str:
    """Deterministische cursor/presence-kleur per user."""
    import hashlib
    h = hashlib.sha256(str(user_id).encode()).digest()
    return CURSOR_COLORS[int.from_bytes(h[:4], "big") % len(CURSOR_COLORS)]


def _cursor_changed(rec: dict[str, Any], cursor: dict[str, Any]) -> bool:
    old = rec.get("cursor")
    if not isinstance(old, dict):
        return True
    # Vergelijk op de cursor-relevante velden; ts/meta-ruis negeren.
    # Vergelijk op de cursor-relevante velden; ts/meta-ruis negeren.
    # ``laser`` is de ephemeral punttrail van de laser-pointer —
    # clients sturen 'm (of null) mee in elke cursor-push.
    keys = ("page", "x", "y", "zoom", "select", "tool", "laser")
    return any(old.get(k) != cursor.get(k) for k in keys)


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


def active_session_count() -> int:
    now = time.time()
    with _presence_lock:
        return sum(
            1 for sessions in _presence.values()
            for s in sessions.values()
            if s["last_seen"] > now - PRESENCE_TTL_SECONDS)


# ---------------------------------------------------------------------------
# Document presence — bounded, ephemeral, TTL-swept.
# ---------------------------------------------------------------------------

def _unique_display_name(sessions: dict, user_id: str,
                         name: str) -> str:
    """Geen twee *andere* deelnemers met dezelfde naam in één doc.

    Botsing → numeric suffix ("Joris 2") i.p.v. rejecten: een rejoin
    of refresh mag nooit falen._sessions van hetzelfde user_id
    tellen niet mee — twee tabs van dezelfde persoon zijn nog
    steeds één naam."""
    taken = {
        str(s.get("name") or "").strip().lower()
        for s in sessions.values()
        if s.get("user_id") != user_id
    }
    base = (name or "").strip() or "Deelnemer"
    if base.lower() not in taken:
        return base
    for i in range(2, 1000):
        cand = f"{base} {i}"
        if cand.lower() not in taken:
            return cand
    return f"{base} {uuid.uuid4().hex[:4]}"


def join(doc_id: str, user_id: str, *, name: str, username: str,
         state: str = "viewing") -> str:
    """Register a session; returns the session id."""
    sid = uuid.uuid4().hex[:16]
    now = time.time()
    with _presence_lock:
        sessions = _presence.setdefault(doc_id, {})
        # Bound: at most 64 live sessions per document.
        if len(sessions) >= 64:
            for k in [k for k, v in sessions.items()
                      if v["last_seen"] < now - PRESENCE_TTL_SECONDS]:
                sessions.pop(k, None)
        sessions[sid] = {
            "session_id": sid, "user_id": user_id,
            "name": _unique_display_name(sessions, user_id, name),
            "username": username, "state": state, "last_seen": now,
            "color": color_for(user_id),
        }
    return sid


def leave(doc_id: str, session_id: str) -> bool:
    with _presence_lock:
        sessions = _presence.get(doc_id)
        if not sessions:
            return False
        removed = sessions.pop(session_id, None) is not None
        if not sessions:
            _presence.pop(doc_id, None)
        return removed


def heartbeat(doc_id: str, session_id: str, *,
              state: str | None = None,
              cursor: dict[str, Any] | None = None
              ) -> tuple[dict[str, Any] | None, bool]:
    """Touch a session; returns (record, cursor_changed).

    ``cursor`` is an optional ephemeral pointer payload
    ({page,x,y,zoom,select,tool}); it is stored on the session record
    and broadcast via ``emit_cursor`` — never persisted, never an
    access grant."""
    now = time.time()
    cursor_changed = False
    with _presence_lock:
        sessions = _presence.get(doc_id)
        rec = sessions.get(session_id) if sessions else None
        if rec is None or rec["last_seen"] < now - PRESENCE_TTL_SECONDS * 4:
            if sessions and session_id in sessions:
                sessions.pop(session_id, None)
            return None, False
        rec["last_seen"] = now
        if state in ("viewing", "editing"):
            rec["state"] = state
        if isinstance(cursor, dict):
            # Delta-semantiek: clients sturen alleen gewijzigde velden
            # ({x,y} per beat, {page} bij wissel) en {} om te wissen.
            # Merge — anders zou een partiële cursor page/x wissen.
            if cursor:
                merged = dict(rec.get("cursor") or {})
                merged.update(cursor)
                cursor_changed = _cursor_changed(rec, merged)
                rec["cursor"] = merged
            else:
                cursor_changed = bool(rec.get("cursor"))
                rec["cursor"] = {}
            rec["cursor_at"] = now
        return dict(rec), cursor_changed


def session_record(doc_id: str,
                   session_id: str) -> dict[str, Any] | None:
    """Lookup van één live sessie (WP-COLLAB-D guest-validatie)."""
    now = time.time()
    with _presence_lock:
        sessions = _presence.get(doc_id)
        rec = sessions.get(session_id) if sessions else None
        if rec is None or rec["last_seen"] < now - PRESENCE_TTL_SECONDS * 4:
            return None
        return dict(rec)


def participants(doc_id: str) -> list[dict[str, Any]]:
    """Live participant list (unexpired sessions), oldest first."""
    now = time.time()
    with _presence_lock:
        sessions = _presence.get(doc_id, {})
        out = [
            {"session_id": s["session_id"], "user_id": s["user_id"],
             "name": s["name"], "username": s["username"],
             "state": s["state"], "last_seen": s["last_seen"],
             "color": s.get("color") or color_for(s["user_id"]),
             "cursor": s.get("cursor"), "cursor_at": s.get("cursor_at")}
            for s in sessions.values()
            if s["last_seen"] > now - PRESENCE_TTL_SECONDS
        ]
        out.sort(key=lambda p: p["last_seen"])
        return out


def drop_user_everywhere(user_id: str) -> list[str]:
    """Remove all sessions for a user; returns affected doc ids."""
    affected: list[str] = []
    with _presence_lock:
        for doc_id, sessions in list(_presence.items()):
            for sid in [s for s, v in sessions.items()
                        if v["user_id"] == user_id]:
                sessions.pop(sid, None)
                affected.append(doc_id)
            if not sessions:
                _presence.pop(doc_id, None)
    return affected


def maybe_emit_presence(doc_id: str) -> bool:
    """Rate-limited presence broadcast; returns True if emitted."""
    now = time.time()
    with _presence_lock:
        last = _presence_emit_at.get(doc_id, 0.0)
        if now - last < PRESENCE_EMIT_MIN_INTERVAL:
            return False
        _presence_emit_at[doc_id] = now
    return True


def emit_cursor_allowed(session_id: str) -> bool:
    """Per-sessie throttle voor cursor-events (~12/sec max)."""
    now = time.time()
    with _presence_lock:
        last = _cursor_emit_at.get(session_id, 0.0)
        if now - last < CURSOR_EMIT_MIN_INTERVAL:
            return False
        _cursor_emit_at[session_id] = now
    return True


def test_reset() -> None:
    """Clear all in-memory state (tests only)."""
    with _lock:
        _subscribers.clear()
    with _presence_lock:
        _presence.clear()
        _presence_emit_at.clear()
        _cursor_emit_at.clear()
