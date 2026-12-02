"""Admin authentication dependency — resolves admin bearer tokens.

Admin access tokens carry ``type=admin_access`` and are rejected here if
they are normal account tokens (and vice versa — see
``security.passwords.decode_admin_access_token``). Every admin endpoint
fails closed: missing/invalid/expired token, suspended admin, revoked or
expired session → 401. Denied attempts are audit-logged.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from models.admin import Admin
from models.admin_session import AdminSession
from security import passwords as pw
from services import admin_auth_service

_bearer = HTTPBearer(auto_error=False)


@dataclass
class AdminContext:
    admin: Admin
    session_id: str


def get_current_admin(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: DbSession = Depends(get_db),
) -> AdminContext:
    ip = request.client.host if request.client else None
    ua = request.headers.get("user-agent")

    def _deny(code: str, message: str, admin_id: str | None = None) -> None:
        try:
            admin_auth_service.record_event(
                db, "authorization_denied", admin_id, result="denied",
                reason=code, ip=ip, user_agent=ua,
                detail={"path": request.url.path})
            db.commit()
        except Exception:
            db.rollback()
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, message)

    if credentials is None:
        _deny("missing_token", "Missing bearer token.")
    claims = pw.decode_admin_access_token(credentials.credentials)
    if claims is None:
        # Covers expired, malformed AND normal-account tokens.
        _deny("invalid_token", "Invalid or expired admin token.")

    admin = db.get(Admin, str(claims["sub"]))
    if admin is None or admin.status != "active":
        _deny("admin_unavailable", "Administrator unavailable.",
              str(claims.get("sub")))

    session_id = str(claims.get("sid", ""))
    if session_id:
        session = db.get(AdminSession, session_id)
        if session is None or session.revoked_at is not None:
            _deny("session_revoked", "Admin session revoked.", admin.id)
        expires = session.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires <= datetime.now(timezone.utc):
            _deny("session_expired", "Admin session expired.", admin.id)
        session.last_activity_at = datetime.now(timezone.utc)
        db.commit()

    return AdminContext(admin=admin, session_id=session_id)
