"""Admin authentication endpoints — /api/v1/admin/auth/*"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session as DbSession

from api.admin_deps import AdminContext, get_current_admin
from app.config import get_settings
from app.db import get_db
from schemas.admin import (
    AdminLoginRequest, AdminMeResponse, AdminPasswordChangeRequest,
    AdminRefreshRequest, AdminSessionInfo, AdminTokenResponse,
)
from security.rate_limit import limiter
from services import admin_auth_service as svc

router = APIRouter(prefix="/admin/auth", tags=["admin-auth"])


def _rate_limit(request: Request, bucket: str, limit: int, window: int) -> None:
    ip = request.client.host if request.client else "unknown"
    allowed, retry = limiter.check(f"{bucket}:{ip}", limit, window)
    if not allowed:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited",
                    "message": "Too many attempts. Try again later."},
            headers={"Retry-After": str(retry)},
        )


def _client_meta(request: Request) -> tuple[str | None, str | None]:
    return (request.client.host if request.client else None,
            request.headers.get("user-agent"))


def _err(result) -> HTTPException:
    code = 400
    if result.code in ("invalid_credentials", "account_suspended",
                       "invalid_grant", "token_reuse"):
        code = 401
    return HTTPException(code, result.message or result.code)


@router.post("/login", response_model=AdminTokenResponse)
def admin_login(body: AdminLoginRequest, request: Request,
                db: DbSession = Depends(get_db)):
    settings = get_settings()
    _rate_limit(request, "admin_login",
                settings.rate_limit_login_per_minute, 60)
    ip, ua = _client_meta(request)
    result = svc.login(db, body.email, body.password, ip, ua)
    if not result.ok:
        raise _err(result)
    admin = result.admin
    return AdminTokenResponse(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        expires_in=result.expires_in,
        admin_id=admin.id,
        display_name=admin.display_name or "",
    )


@router.post("/refresh", response_model=AdminTokenResponse)
def admin_refresh(body: AdminRefreshRequest, request: Request,
                  db: DbSession = Depends(get_db)):
    settings = get_settings()
    _rate_limit(request, "admin_refresh",
                settings.rate_limit_refresh_per_minute, 60)
    ip, ua = _client_meta(request)
    result = svc.refresh(db, body.refresh_token, ip, ua)
    if not result.ok:
        raise _err(result)
    admin = result.admin
    return AdminTokenResponse(
        access_token=result.access_token,
        refresh_token=result.refresh_token,
        expires_in=result.expires_in,
        admin_id=admin.id,
        display_name=admin.display_name or "",
    )


@router.post("/logout")
def admin_logout(request: Request,
                 ctx: AdminContext = Depends(get_current_admin),
                 db: DbSession = Depends(get_db)):
    ip, ua = _client_meta(request)
    svc.logout(db, ctx.session_id, ip, ua)
    return {"ok": True}


@router.post("/logout-all")
def admin_logout_all(request: Request,
                     ctx: AdminContext = Depends(get_current_admin),
                     db: DbSession = Depends(get_db)):
    ip, ua = _client_meta(request)
    count = svc.logout_all(db, ctx.admin.id, ip, ua)
    return {"ok": True, "revoked": count}


@router.get("/me", response_model=AdminMeResponse)
def admin_me(ctx: AdminContext = Depends(get_current_admin)):
    return {"id": ctx.session_id, "admin_id": ctx.admin.id,
            "display_name": ctx.admin.display_name,
            "email": ctx.admin.email, "status": ctx.admin.status}


@router.get("/sessions", response_model=list[AdminSessionInfo])
def admin_sessions(ctx: AdminContext = Depends(get_current_admin),
                   db: DbSession = Depends(get_db)):
    return svc.list_sessions(db, ctx.admin.id, ctx.session_id)


@router.post("/change-password")
def admin_change_password(body: AdminPasswordChangeRequest,
                          request: Request,
                          ctx: AdminContext = Depends(get_current_admin),
                          db: DbSession = Depends(get_db)):
    ip, ua = _client_meta(request)
    result = svc.change_password(
        db, ctx.admin.id, body.current_password, body.new_password, ip, ua)
    if not result.ok:
        raise _err(result)
    return {"ok": True, "message": result.message}
