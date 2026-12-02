"""FastAPI dependencies: DB session and bearer-token authentication."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session as DbSession

from app.db import get_db
from models.user import User
from security import passwords as pw
from services import auth_service

_bearer = HTTPBearer(auto_error=False)


@dataclass
class AuthContext:
    user: User
    session_id: str


def get_current_auth(
    request: Request,
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: DbSession = Depends(get_db),
) -> AuthContext:
    """Resolve the bearer access token to a user + session.

    Returns 401 for missing/invalid/expired tokens and for suspended
    accounts. Never trusts client-supplied identity fields.
    """
    if credentials is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing bearer token.")
    claims = pw.decode_access_token(credentials.credentials)
    if claims is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Invalid or expired token.")

    user = auth_service.get_user_by_id(db, str(claims["sub"]))
    if user is None or user.status != "active":
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Account unavailable.")

    session_id = str(claims.get("sid", ""))
    # If the session was revoked (logout/password change/reuse/expiry),
    # reject — the access JWT alone is not sufficient.
    if session_id:
        from datetime import datetime, timezone
        from models.session import Session as SessionModel
        session = db.get(SessionModel, session_id)
        if session is None or session.revoked_at is not None:
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session revoked.")
        expires = session.expires_at
        if expires.tzinfo is None:
            expires = expires.replace(tzinfo=timezone.utc)
        if expires <= datetime.now(timezone.utc):
            raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Session expired.")
        auth_service.touch_session_activity(db, session_id)

    return AuthContext(user=user, session_id=session_id)


def client_ip(request: Request) -> str | None:
    """Best-effort client IP. Trusts X-Forwarded-For only from configured
    proxies in production — for local dev the direct peer is used."""
    return request.client.host if request.client else None


def user_agent(request: Request) -> str | None:
    return request.headers.get("user-agent")
