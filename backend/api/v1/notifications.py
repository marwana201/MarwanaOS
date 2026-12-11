"""User notification endpoints — /api/v1/notifications/*

Every endpoint resolves identity from the bearer token only; a
client-supplied user id is never consulted. Notifications are scoped to
the authenticated account.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session as DbSession

from api.deps import AuthContext, get_current_auth
from app.db import get_db
from models.notification import (
    Notification, NotificationCategory, NotificationRecipient,
)
from schemas.notifications import (
    NotificationDetail, NotificationOut, PreferenceOut, PreferenceUpdate,
)
from services import notification_service as ns

router = APIRouter(prefix="/notifications", tags=["notifications"])

_VALID_CATEGORIES = {c.value for c in NotificationCategory}
_MANDATORY = {"system", "security", "account"}


# Keys permitted to reach clients for deep-link navigation. Anything
# else in metadata_json stays server-side.
_SAFE_METADATA_KEYS = frozenset({
    "kind", "conversation_id", "workspace_id", "workspace_slug",
    "document_id", "doc_id", "invitation_id",
})


def _safe_metadata(raw: dict | None) -> dict | None:
    if not raw:
        return None
    out = {k: v for k, v in raw.items()
           if k in _SAFE_METADATA_KEYS
           and isinstance(v, (str, int)) and len(str(v)) <= 64}
    return out or None


def _out(recipient: NotificationRecipient,
         notification: Notification) -> NotificationOut:
    return NotificationOut(
        id=notification.id,
        title=notification.title,
        body=notification.body,
        category=notification.category,
        priority=notification.priority,
        read=recipient.read_at is not None,
        archived=recipient.archived_at is not None,
        delivered_at=recipient.delivered_at,
        read_at=recipient.read_at,
        created_at=notification.created_at,
        expires_at=notification.expires_at,
        metadata=_safe_metadata(notification.metadata_json),
    )


@router.get("", response_model=list[NotificationOut])
def inbox(
    unread_only: bool = Query(False),
    archived: bool = Query(False),
    category: str | None = Query(None),
    status_filter: Literal["read", "unread"] | None = Query(None),
    search: str | None = Query(None, max_length=200),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=100),
    auth: AuthContext = Depends(get_current_auth),
    db: DbSession = Depends(get_db),
):
    if category is not None and category not in _VALID_CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            {"code": "invalid_category"})
    q = ns.inbox_query(db, auth.user.id, unread_only=unread_only,
                       archived=archived, category=category,
                       status_filter=status_filter, search=search)
    count_q = select(func.count()).select_from(q.subquery())
    total = db.execute(count_q).scalar_one()
    rows = db.execute(
        q.offset((page - 1) * page_size).limit(page_size)).all()
    items = [_out(r, n) for r, n in rows]
    return items


@router.get("/unread-count")
def unread(auth: AuthContext = Depends(get_current_auth),
           db: DbSession = Depends(get_db)):
    return {"count": ns.unread_count(db, auth.user.id)}


@router.get("/preferences")
def get_prefs(auth: AuthContext = Depends(get_current_auth),
              db: DbSession = Depends(get_db)):
    prefs = ns.get_preferences(db, auth.user.id)
    mandatory = set(prefs.pop("_mandatory"))
    return {"preferences": [
        PreferenceOut(category=c, enabled=prefs[c],
                      mandatory=c in mandatory).model_dump()
        for c in prefs]}


@router.patch("/preferences")
def patch_prefs(body: PreferenceUpdate,
                auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    bad = set(body.enabled) - _VALID_CATEGORIES
    if bad:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            {"code": "invalid_category",
                             "categories": sorted(bad)})
    for cat, enabled in body.enabled.items():
        if cat in _MANDATORY and not enabled:
            raise HTTPException(
                status.HTTP_422_UNPROCESSABLE_CONTENT,
                {"code": "mandatory_category", "category": cat})
        ns.upsert_preference(db, auth.user.id, cat, enabled)
    db.commit()
    return get_prefs(auth, db)


# ---------------------------------------------------------------------------
# Realtime — authenticated SSE stream (inbox stays the source of truth)
# ---------------------------------------------------------------------------

@router.get("/stream")
async def stream(auth: AuthContext = Depends(get_current_auth)):
    """Server-Sent Events stream scoped to the caller's account.

    Emits ``{"type": "notification", "notification_id": ...}`` pings —
    never content — after publication commits. Clients refetch the inbox
    over the normal authenticated API, so a dropped ping or reconnect
    loses nothing. Heartbeat comments keep proxies from idling the
    connection out. Single-process registry; see
    ``services.notification_events`` for the multi-worker limitation.
    """
    import asyncio
    import json
    import queue as _queue

    from fastapi.responses import StreamingResponse
    from services import notification_events as events

    user_id = auth.user.id
    q = events.subscribe(user_id)

    async def _gen():
        try:
            while True:
                try:
                    evt = await asyncio.to_thread(q.get, True, 25)
                    yield f"data: {json.dumps(evt)}\n\n"
                except _queue.Empty:
                    yield ": heartbeat\n\n"
        finally:
            events.unsubscribe(user_id, q)

    return StreamingResponse(
        _gen(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache",
                 "X-Accel-Buffering": "no"})


def _get_owned_recipient(db: DbSession, auth: AuthContext,
                         notification_id: str) -> NotificationRecipient:
    rec = ns.get_recipient(db, notification_id, auth.user.id)
    if rec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    return rec


@router.get("/{notification_id}", response_model=NotificationDetail)
def detail(notification_id: str,
           auth: AuthContext = Depends(get_current_auth),
           db: DbSession = Depends(get_db)):
    rec = _get_owned_recipient(db, auth, notification_id)
    n = db.get(Notification, notification_id)
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    return NotificationDetail(**_out(rec, n).model_dump())


@router.post("/{notification_id}/read")
def mark_read(notification_id: str,
              auth: AuthContext = Depends(get_current_auth),
              db: DbSession = Depends(get_db)):
    rec = _get_owned_recipient(db, auth, notification_id)
    if rec.read_at is None:
        rec.read_at = datetime.now(timezone.utc)
        db.commit()
    return {"ok": True}


@router.post("/{notification_id}/unread")
def mark_unread(notification_id: str,
                auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    rec = _get_owned_recipient(db, auth, notification_id)
    rec.read_at = None
    db.commit()
    return {"ok": True}


@router.post("/{notification_id}/archive")
def archive(notification_id: str,
            auth: AuthContext = Depends(get_current_auth),
            db: DbSession = Depends(get_db)):
    rec = _get_owned_recipient(db, auth, notification_id)
    if rec.archived_at is None:
        rec.archived_at = datetime.now(timezone.utc)
        db.commit()
    return {"ok": True}


@router.post("/archive-all-read")
def archive_all_read(auth: AuthContext = Depends(get_current_auth),
                     db: DbSession = Depends(get_db)):
    res = db.execute(
        update(NotificationRecipient)
        .where(NotificationRecipient.user_id == auth.user.id,
               NotificationRecipient.read_at.isnot(None),
               NotificationRecipient.archived_at.is_(None))
        .values(archived_at=datetime.now(timezone.utc)))
    db.commit()
    return {"ok": True, "archived": res.rowcount or 0}
