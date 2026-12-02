"""Account administration endpoints — /api/v1/admin/accounts/* and audit."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy.orm import Session as DbSession

from api.admin_deps import AdminContext, get_current_admin
from app.db import get_db
from models.user import AccountStatus
from schemas.admin import (
    AdminAccountDetail, AdminAccountListResponse, AdminActionRequest,
    AdminActionResponse, AdminAuditListResponse, AdminDeleteRequest,
    AdminProfileUpdateRequest, AdminReactivateRequest,
    AdminRevokeRequest, AdminStatsResponse,
)
from services import admin_account_service as svc
from services.admin_auth_service import record_event
from models.admin_event import AdminEventType

router = APIRouter(prefix="/admin", tags=["admin"])

_VALID_STATUSES = {s.value for s in AccountStatus}


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    return (request.client.host if request.client else None,
            request.headers.get("user-agent"))


def _commit_action(db: DbSession, ok: bool, code: str, message: str,
                   revoked: int = 0, admin_id: str | None = None,
                   request: Request | None = None,
                   action: str | None = None) -> AdminActionResponse:
    """Commit and shape the response; failed actions also get an audit row."""
    if not ok and admin_id and action:
        ip, ua = _client_meta(request) if request else (None, None)
        record_event(db, action, admin_id, result="denied",
                     reason=code, ip=ip, user_agent=ua)
    db.commit()
    return AdminActionResponse(ok=ok, code=code, message=message,
                               revoked_sessions=revoked)


def _parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            "Invalid date format (ISO 8601 required).")


# ----------------------------------------------------------------------
# Stats
# ----------------------------------------------------------------------

@router.get("/stats", response_model=AdminStatsResponse)
def admin_stats(ctx: AdminContext = Depends(get_current_admin),
                db: DbSession = Depends(get_db)):
    record_event(db, AdminEventType.ADMIN_STATS_VIEWED, ctx.admin.id,
                 result="ok")
    db.commit()
    return svc.get_stats(db)


# ----------------------------------------------------------------------
# Account list / detail
# ----------------------------------------------------------------------

@router.get("/accounts", response_model=AdminAccountListResponse)
def list_accounts(
    ctx: AdminContext = Depends(get_current_admin),
    db: DbSession = Depends(get_db),
    q: str | None = Query(None, max_length=200),
    status_filter: str | None = Query(None, alias="status", max_length=32),
    email_verified: bool | None = None,
    created_after: str | None = None,
    created_before: str | None = None,
    last_login_after: str | None = None,
    last_login_before: str | None = None,
    sort: str = Query("created_at", max_length=32),
    order: str = Query("desc", pattern="^(asc|desc)$"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    if status_filter and status_filter not in _VALID_STATUSES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY,
                            f"Invalid status '{status_filter}'.")
    query = svc.AccountListQuery(
        q=q, status=status_filter, email_verified=email_verified,
        created_after=_parse_dt(created_after),
        created_before=_parse_dt(created_before),
        last_login_after=_parse_dt(last_login_after),
        last_login_before=_parse_dt(last_login_before),
        sort=sort, order=order, limit=limit, offset=offset)
    record_event(db, AdminEventType.ACCOUNT_LISTED, ctx.admin.id,
                 result="ok", detail={"q": q, "status": status_filter})
    db.commit()
    return svc.list_accounts(db, query)


@router.get("/accounts/{user_id}", response_model=AdminAccountDetail)
def get_account(user_id: str,
                ctx: AdminContext = Depends(get_current_admin),
                db: DbSession = Depends(get_db)):
    detail = svc.get_account_detail(db, user_id)
    if detail is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Account not found.")
    record_event(db, AdminEventType.ACCOUNT_VIEWED, ctx.admin.id,
                 target_type="user", target_id=user_id, result="ok")
    db.commit()
    return detail


# ----------------------------------------------------------------------
# Actions
# ----------------------------------------------------------------------

@router.post("/accounts/{user_id}/suspend", response_model=AdminActionResponse)
def suspend_account(user_id: str, body: AdminActionRequest,
                    request: Request,
                    ctx: AdminContext = Depends(get_current_admin),
                    db: DbSession = Depends(get_db)):
    ok, code, msg = svc.suspend_account(
        db, ctx.admin.id, user_id, body.reason, *_client_meta(request))
    return _commit_action(db, ok, code, msg, admin_id=ctx.admin.id,
                          request=request,
                          action=AdminEventType.ACCOUNT_SUSPENDED)


@router.post("/accounts/{user_id}/reactivate",
             response_model=AdminActionResponse)
def reactivate_account(user_id: str, body: AdminReactivateRequest,
                       request: Request,
                       ctx: AdminContext = Depends(get_current_admin),
                       db: DbSession = Depends(get_db)):
    if not body.confirm:
        return _commit_action(
            db, False, "confirmation_required",
            "Explicit confirmation is required.",
            admin_id=ctx.admin.id, request=request,
            action=AdminEventType.ACCOUNT_REACTIVATED)
    ok, code, msg = svc.reactivate_account(
        db, ctx.admin.id, user_id, body.reason,
        *_client_meta(request))
    return _commit_action(db, ok, code, msg, admin_id=ctx.admin.id,
                          request=request,
                          action=AdminEventType.ACCOUNT_REACTIVATED)


@router.post("/accounts/{user_id}/delete", response_model=AdminActionResponse)
def delete_account(user_id: str, body: AdminDeleteRequest,
                   request: Request,
                   ctx: AdminContext = Depends(get_current_admin),
                   db: DbSession = Depends(get_db)):
    ok, code, msg = svc.delete_account(
        db, ctx.admin.id, user_id, body.reason, body.confirm,
        *_client_meta(request))
    return _commit_action(db, ok, code, msg, admin_id=ctx.admin.id,
                          request=request,
                          action=AdminEventType.ACCOUNT_DELETED)


@router.post("/accounts/{user_id}/profile",
             response_model=AdminActionResponse)
def update_account_profile(user_id: str, body: AdminProfileUpdateRequest,
                           request: Request,
                           ctx: AdminContext = Depends(get_current_admin),
                           db: DbSession = Depends(get_db)):
    if (body.username is None and body.display_name is None
            and body.age is None):
        return _commit_action(db, False, "nothing_to_update",
                              "No profile fields provided.",
                              admin_id=ctx.admin.id, request=request,
                              action=AdminEventType.ACCOUNT_PROFILE_UPDATED)
    ip, ua = _client_meta(request)
    ok, code, msg = svc.admin_update_profile(
        db, ctx.admin.id, user_id,
        username=body.username, display_name=body.display_name,
        age=body.age, ip=ip, user_agent=ua)
    return _commit_action(db, ok, code, msg, admin_id=ctx.admin.id,
                          request=request,
                          action=AdminEventType.ACCOUNT_PROFILE_UPDATED)


@router.post("/accounts/{user_id}/revoke-sessions",
             response_model=AdminActionResponse)
def revoke_sessions(user_id: str, body: AdminRevokeRequest,
                    request: Request,
                    ctx: AdminContext = Depends(get_current_admin),
                    db: DbSession = Depends(get_db)):
    ok, code, msg, count = svc.revoke_account_sessions(
        db, ctx.admin.id, user_id, body.session_id,
        *_client_meta(request))
    return _commit_action(db, ok, code, msg, revoked=count,
                          admin_id=ctx.admin.id, request=request,
                          action=AdminEventType.ACCOUNT_SESSIONS_REVOKED)


# ----------------------------------------------------------------------
# Audit history (read-only — no write endpoints exist for events)
# ----------------------------------------------------------------------

@router.get("/audit", response_model=AdminAuditListResponse)
def list_audit(
    ctx: AdminContext = Depends(get_current_admin),
    db: DbSession = Depends(get_db),
    admin_id: str | None = None,
    action: str | None = Query(None, max_length=64),
    target_id: str | None = None,
    limit: int = Query(100, ge=1, le=500),
    offset: int = Query(0, ge=0),
):
    record_event(db, AdminEventType.ADMIN_AUDIT_VIEWED, ctx.admin.id,
                 result="ok")
    db.commit()
    return svc.list_audit_events(db, admin_id_filter=admin_id, action=action,
                                 target_id=target_id,
                                 limit=limit, offset=offset)
