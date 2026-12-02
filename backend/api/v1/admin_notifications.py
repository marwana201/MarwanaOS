"""Admin notification management — /api/v1/admin/notifications/*

All endpoints require ``get_current_admin`` (admin_access tokens only).
Every mutating action is appended to the admin audit trail. Recipient
resolution always happens server-side at publish/preview time; target
ids supplied by the client are validated against real accounts.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from api.admin_deps import AdminContext, get_current_admin
from api.deps import client_ip, user_agent
from app.db import get_db
from models.admin_event import AdminEventType
from models.notification import (
    Notification, NotificationCategory, NotificationRecipient,
    NotificationStatus, NotificationPriority, TargetingMode,
)
from schemas.notifications import (
    DraftCreate, DraftUpdate, NotificationAdminOut, NotificationStatsOut,
    PublishRequest, RecipientPreview, RetractRequest,
)
from services import notification_service as ns
from services.admin_auth_service import record_event

router = APIRouter(prefix="/admin/notifications", tags=["admin-notifications"])

_VALID_CATEGORIES = {c.value for c in NotificationCategory}
_VALID_PRIORITIES = {p.value for p in NotificationPriority}
_VALID_MODES = {m.value for m in TargetingMode}


def _audit(db, ctx: AdminContext, request: Request, action: str,
           notification_id: str | None = None, detail: dict | None = None,
           result: str = "ok", reason: str | None = None) -> None:
    record_event(
        db, action, admin_id=ctx.admin.id,
        target_type="notification", target_id=notification_id,
        result=result, reason=reason,
        ip=client_ip(request), user_agent=user_agent(request),
        detail=detail)


def _validate(category, priority, targeting_mode) -> None:
    if category is not None and category not in _VALID_CATEGORIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            {"code": "invalid_category"})
    if priority is not None and priority not in _VALID_PRIORITIES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            {"code": "invalid_priority"})
    if targeting_mode is not None and targeting_mode not in _VALID_MODES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT,
                            {"code": "invalid_targeting_mode"})


def _get(db: DbSession, notification_id: str) -> Notification:
    n = db.get(Notification, notification_id)
    if n is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            {"code": "not_found"})
    return n


def _admin_out(db: DbSession, n: Notification) -> NotificationAdminOut:
    count = db.execute(
        select(func.count()).select_from(NotificationRecipient)
        .where(NotificationRecipient.notification_id == n.id)
    ).scalar_one()
    data = NotificationAdminOut.model_validate(n).model_dump()
    data["recipient_count"] = count
    return NotificationAdminOut(**data)


# ---------------------------------------------------------------------------
# Drafts
# ---------------------------------------------------------------------------

@router.post("/drafts", status_code=status.HTTP_201_CREATED,
             response_model=NotificationAdminOut)
def create_draft(body: DraftCreate, request: Request,
                 ctx: AdminContext = Depends(get_current_admin),
                 db: DbSession = Depends(get_db)):
    _validate(body.category, body.priority, body.targeting_mode)
    n = ns.create_draft(
        db, admin_id=ctx.admin.id, title=body.title, body=body.body,
        category=body.category, priority=body.priority,
        targeting_mode=body.targeting_mode,
        target_user_ids=body.target_user_ids,
        expires_at=body.expires_at, scheduled_at=body.scheduled_at)
    _audit(db, ctx, request, AdminEventType.NOTIFICATION_DRAFT_CREATED,
           n.id, detail={"category": n.category, "priority": n.priority,
                         "targeting_mode": n.targeting_mode})
    db.commit()
    return _admin_out(db, n)


@router.get("/drafts", response_model=list[NotificationAdminOut])
def list_drafts(page: int = Query(1, ge=1),
                page_size: int = Query(50, ge=1, le=100),
                ctx: AdminContext = Depends(get_current_admin),
                db: DbSession = Depends(get_db)):
    q = (select(Notification)
         .where(Notification.status == NotificationStatus.DRAFT.value)
         .order_by(Notification.created_at.desc())
         .offset((page - 1) * page_size).limit(page_size))
    return [_admin_out(db, n) for n in db.execute(q).scalars().all()]


@router.patch("/drafts/{notification_id}",
              response_model=NotificationAdminOut)
def update_draft(notification_id: str, body: DraftUpdate, request: Request,
                 ctx: AdminContext = Depends(get_current_admin),
                 db: DbSession = Depends(get_db)):
    n = _get(db, notification_id)
    _validate(body.category, body.priority, body.targeting_mode)
    try:
        ns.update_draft(
            db, n, title=body.title, body=body.body, category=body.category,
            priority=body.priority, targeting_mode=body.targeting_mode,
            target_user_ids=body.target_user_ids,
            expires_at=body.expires_at, scheduled_at=body.scheduled_at)
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"code": "invalid_state", "message": str(e)})
    _audit(db, ctx, request, AdminEventType.NOTIFICATION_DRAFT_UPDATED, n.id)
    db.commit()
    return _admin_out(db, n)


@router.delete("/drafts/{notification_id}")
def delete_draft(notification_id: str, request: Request,
                 ctx: AdminContext = Depends(get_current_admin),
                 db: DbSession = Depends(get_db)):
    """Only unpublished drafts may be deleted; published history is kept."""
    n = _get(db, notification_id)
    if n.status != NotificationStatus.DRAFT.value:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"code": "cannot_delete_published"})
    _audit(db, ctx, request, AdminEventType.NOTIFICATION_DRAFT_DELETED, n.id)
    db.delete(n)
    db.commit()
    return {"ok": True}


# ---------------------------------------------------------------------------
# Preview / publish / retract
# ---------------------------------------------------------------------------

@router.post("/{notification_id}/preview", response_model=RecipientPreview)
def preview(notification_id: str, request: Request,
            ctx: AdminContext = Depends(get_current_admin),
            db: DbSession = Depends(get_db)):
    n = _get(db, notification_id)
    preview = ns.preview_recipients(db, n)
    _audit(db, ctx, request, AdminEventType.NOTIFICATION_PREVIEWED, n.id,
           detail={"eligible": preview["eligible_count"],
                   "excluded": preview["excluded_count"],
                   "mode": n.targeting_mode})
    db.commit()
    return RecipientPreview(**preview)


@router.post("/{notification_id}/publish", response_model=NotificationAdminOut)
def publish(notification_id: str, body: PublishRequest, request: Request,
            ctx: AdminContext = Depends(get_current_admin),
            db: DbSession = Depends(get_db)):
    n = _get(db, notification_id)
    if not body.confirm:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            {"code": "confirmation_required"})
    try:
        result = ns.publish(db, n, admin_id=ctx.admin.id)
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"code": "invalid_state", "message": str(e)})
    _audit(db, ctx, request, AdminEventType.NOTIFICATION_PUBLISHED, n.id,
           detail={"status": result["status"],
                   "recipients": result["recipient_count"],
                   "skipped_preference": result["skipped_preference"],
                   "targeting_mode": n.targeting_mode,
                   "excluded": len(result["excluded"])})
    db.commit()
    # Post-commit realtime pings — recipients refetch via the inbox API.
    from services import notification_events as events
    for uid in result.get("delivered_user_ids", []):
        events.ping_user(uid, n.id)
    return _admin_out(db, n)


@router.post("/{notification_id}/retract",
             response_model=NotificationAdminOut)
def retract(notification_id: str, body: RetractRequest, request: Request,
            ctx: AdminContext = Depends(get_current_admin),
            db: DbSession = Depends(get_db)):
    n = _get(db, notification_id)
    if n.status in (NotificationStatus.RETRACTED.value,
                    NotificationStatus.CANCELLED.value):
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"code": "already_retracted"})
    ns.retract(db, n, reason=body.reason, admin_id=ctx.admin.id)
    _audit(db, ctx, request,
           (AdminEventType.NOTIFICATION_CANCELLED
            if n.status == NotificationStatus.CANCELLED.value
            else AdminEventType.NOTIFICATION_RETRACTED),
           n.id, detail={"reason": (body.reason or "")[:120] or None})
    db.commit()
    return _admin_out(db, n)


# ---------------------------------------------------------------------------
# History / stats
# ---------------------------------------------------------------------------

@router.get("", response_model=list[NotificationAdminOut])
def history(status_filter: str | None = Query(None),
            page: int = Query(1, ge=1),
            page_size: int = Query(50, ge=1, le=100),
            ctx: AdminContext = Depends(get_current_admin),
            db: DbSession = Depends(get_db)):
    q = select(Notification).order_by(Notification.created_at.desc())
    if status_filter:
        q = q.where(Notification.status == status_filter)
    q = q.offset((page - 1) * page_size).limit(page_size)
    return [_admin_out(db, n) for n in db.execute(q).scalars().all()]


@router.get("/{notification_id}", response_model=NotificationAdminOut)
def get_one(notification_id: str,
            ctx: AdminContext = Depends(get_current_admin),
            db: DbSession = Depends(get_db)):
    return _admin_out(db, _get(db, notification_id))


@router.get("/{notification_id}/stats", response_model=NotificationStatsOut)
def stats(notification_id: str,
          ctx: AdminContext = Depends(get_current_admin),
          db: DbSession = Depends(get_db)):
    _get(db, notification_id)
    return NotificationStatsOut(**ns.notification_stats(db, notification_id))
