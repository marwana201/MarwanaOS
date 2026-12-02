"""Administrator authentication & session management (Phase C).

Separate identity system from normal accounts:
- ``admins`` table, Argon2id hashes, admin JWTs (``type=admin_access``).
- ``admin_sessions`` with rotating opaque refresh tokens (SHA-256 at rest).
- Every security-relevant action writes an ``admin_events`` audit row.

Provisioning is deliberately NOT an API endpoint — see
``scripts/provision_admin.py``. There is no public admin registration.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from models.admin import Admin, AdminStatus
from models.admin_event import AdminEvent, AdminEventType
from models.admin_session import AdminSession
from security import passwords as pw

_DUMMY_HASH = pw.hash_password(secrets.token_urlsafe(32))
_GENERIC_LOGIN_ERROR = "Invalid email or password."


@dataclass
class AdminAuthResult:
    ok: bool
    code: str = ""
    message: str = ""
    admin: Admin | None = None
    access_token: str = ""
    refresh_token: str = ""
    expires_in: int = 0
    session_id: str = ""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _meta(ip: str | None, user_agent: str | None) -> dict[str, str | None]:
    return {"ip": ip, "user_agent": (user_agent or "")[:256] or None}


def record_event(
    db: DbSession, action: str, admin_id: str | None = None,
    target_type: str | None = None, target_id: str | None = None,
    result: str = "ok", reason: str | None = None,
    ip: str | None = None, user_agent: str | None = None,
    detail: dict | None = None,
) -> None:
    """Append an administrative audit event. Never commit here — the
    caller controls the transaction so events are atomic with the action."""
    db.add(AdminEvent(
        admin_id=admin_id, action=action,
        target_type=target_type, target_id=target_id, result=result,
        reason=(reason or "")[:256] or None,
        ip_address=ip, user_agent=(user_agent or "")[:256] or None,
        detail=detail,
    ))


# ----------------------------------------------------------------------
# Provisioning — local operator action only, never an API endpoint.
# ----------------------------------------------------------------------

def admin_count(db: DbSession) -> int:
    from sqlalchemy import func
    return db.scalar(select(func.count()).select_from(Admin)) or 0


def provision_admin(
    db: DbSession, email: str, password: str, display_name: str = "Owner",
    allow_additional: bool = False,
) -> AdminAuthResult:
    """Create an administrator. Refuses when admins already exist unless
    ``allow_additional`` is explicitly set (deliberate operator action)."""
    if admin_count(db) > 0 and not allow_additional:
        return AdminAuthResult(
            False, "admin_exists",
            "An administrator already exists. Use --add to create another.")

    norm = pw.normalize_email(email)
    if db.scalar(select(Admin).where(Admin.email == norm)) is not None:
        return AdminAuthResult(False, "email_taken",
                               "An administrator with this email exists.")
    policy_err = pw.validate_password_policy(password, norm)
    if policy_err:
        return AdminAuthResult(False, "weak_password", policy_err)

    admin = Admin(
        email=norm, display_name=display_name.strip()[:80] or "Owner",
        password_hash=pw.hash_password(password),
        status=AdminStatus.ACTIVE.value, email_verified=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return AdminAuthResult(True, "ok", "Administrator provisioned.", admin=admin)


# ----------------------------------------------------------------------
# Login / refresh / logout — mirrors auth_service semantics.
# ----------------------------------------------------------------------

def _issue_tokens(db: DbSession, admin: Admin,
                  meta: dict) -> AdminAuthResult:
    settings = get_settings()
    refresh_token = pw.generate_opaque_token()
    now = _utcnow()
    session = AdminSession(
        admin_id=admin.id,
        refresh_hash=pw.hash_token(refresh_token),
        created_at=now,
        expires_at=now + timedelta(
            seconds=settings.refresh_token_ttl_seconds),
        last_activity_at=now,
        ip_address=meta["ip"], user_agent=meta["user_agent"],
    )
    db.add(session)
    db.flush()
    access_token = pw.create_admin_access_token(admin.id, session.id)
    return AdminAuthResult(
        ok=True, code="ok", admin=admin,
        access_token=access_token, refresh_token=refresh_token,
        expires_in=settings.access_token_ttl_seconds,
        session_id=session.id,
    )


def login(db: DbSession, email: str, password: str,
          ip: str | None = None, user_agent: str | None = None,
          ) -> AdminAuthResult:
    norm = pw.normalize_email(email)
    admin = db.scalar(select(Admin).where(Admin.email == norm))
    stored = admin.password_hash if admin else _DUMMY_HASH
    password_ok = pw.verify_password(stored, password)
    meta = _meta(ip, user_agent)

    if admin is None or not password_ok:
        record_event(db, AdminEventType.ADMIN_LOGIN_FAILED, None,
                     result="denied", reason="bad_credentials",
                     ip=ip, user_agent=user_agent)
        db.commit()
        return AdminAuthResult(False, "invalid_credentials",
                               _GENERIC_LOGIN_ERROR)
    if admin.status != AdminStatus.ACTIVE.value:
        record_event(db, AdminEventType.ADMIN_LOGIN_FAILED, admin.id,
                     result="denied", reason="suspended",
                     ip=ip, user_agent=user_agent)
        db.commit()
        return AdminAuthResult(False, "account_suspended",
                               "This administrator account is suspended.")

    admin.last_login_at = _utcnow()
    record_event(db, AdminEventType.ADMIN_LOGIN_SUCCESS, admin.id,
                 ip=ip, user_agent=user_agent)
    result = _issue_tokens(db, admin, meta)
    db.commit()
    return result


def refresh(db: DbSession, refresh_token: str,
            ip: str | None = None, user_agent: str | None = None,
            ) -> AdminAuthResult:
    token_hash = pw.hash_token(refresh_token)
    session = db.scalar(
        select(AdminSession).where(AdminSession.refresh_hash == token_hash)
    )
    meta = _meta(ip, user_agent)

    if session is None:
        return AdminAuthResult(False, "invalid_grant",
                               "Invalid refresh token.")
    now = _utcnow()
    expires = _aware(session.expires_at)

    if (session.revoked_at is not None
            and session.revoked_reason == "rotated"):
        record_event(db, AdminEventType.AUTHORIZATION_DENIED,
                     session.admin_id, result="denied",
                     reason="refresh_reuse", ip=ip, user_agent=user_agent)
        _revoke_all_sessions(db, session.admin_id, "reuse",
                             ip, user_agent)
        db.commit()
        return AdminAuthResult(
            False, "token_reuse",
            "Refresh token reuse detected; all sessions revoked.")

    if session.revoked_at is not None or expires <= now:
        return AdminAuthResult(False, "invalid_grant",
                               "Session expired or revoked.")

    admin = db.get(Admin, session.admin_id)
    if admin is None or admin.status != AdminStatus.ACTIVE.value:
        return AdminAuthResult(False, "invalid_grant",
                               "Account unavailable.")

    # Atomic claim — identical semantics to the user refresh path.
    try:
        claimed = db.execute(
            update(AdminSession)
            .where(AdminSession.id == session.id,
                   AdminSession.revoked_at.is_(None))
            .values(revoked_at=now, revoked_reason="rotated")
        ).rowcount
    except OperationalError:
        db.rollback()
        claimed = 0

    if claimed != 1:
        fresh = db.scalar(
            select(AdminSession).where(AdminSession.id == session.id))
        if fresh is not None and fresh.revoked_reason == "rotated":
            record_event(db, AdminEventType.AUTHORIZATION_DENIED,
                         session.admin_id, result="denied",
                         reason="refresh_reuse", ip=ip,
                         user_agent=user_agent)
            _revoke_all_sessions(db, session.admin_id, "reuse",
                                 ip, user_agent)
            db.commit()
            return AdminAuthResult(
                False, "token_reuse",
                "Refresh token reuse detected; all sessions revoked.")
        return AdminAuthResult(False, "invalid_grant",
                               "Session expired or revoked.")

    session.revoked_at = now
    session.revoked_reason = "rotated"

    new_refresh = pw.generate_opaque_token()
    new_session = AdminSession(
        admin_id=admin.id,
        refresh_hash=pw.hash_token(new_refresh),
        created_at=now,
        expires_at=now + timedelta(
            seconds=get_settings().refresh_token_ttl_seconds),
        last_activity_at=now,
        ip_address=meta["ip"], user_agent=meta["user_agent"],
    )
    db.add(new_session)
    db.flush()
    result = AdminAuthResult(
        ok=True, code="ok", admin=admin,
        access_token=pw.create_admin_access_token(admin.id, new_session.id),
        refresh_token=new_refresh,
        expires_in=get_settings().access_token_ttl_seconds,
        session_id=new_session.id,
    )
    db.commit()
    return result


def logout(db: DbSession, session_id: str,
           ip: str | None = None, user_agent: str | None = None) -> bool:
    session = db.get(AdminSession, session_id)
    if session is None or session.revoked_at is not None:
        return True
    session.revoked_at = _utcnow()
    session.revoked_reason = "logout"
    record_event(db, AdminEventType.ADMIN_LOGOUT, session.admin_id,
                 ip=ip, user_agent=user_agent)
    db.commit()
    return True


def _revoke_all_sessions(db: DbSession, admin_id: str, reason: str,
                         ip: str | None, user_agent: str | None) -> int:
    now = _utcnow()
    rows = db.scalars(
        select(AdminSession).where(
            AdminSession.admin_id == admin_id,
            AdminSession.revoked_at.is_(None),
        )
    ).all()
    for s in rows:
        s.revoked_at = now
        s.revoked_reason = reason
    record_event(db, AdminEventType.ADMIN_LOGOUT_ALL, admin_id,
                 result="ok", reason=reason, ip=ip, user_agent=user_agent)
    return len(rows)


def logout_all(db: DbSession, admin_id: str,
               ip: str | None = None, user_agent: str | None = None) -> int:
    count = _revoke_all_sessions(db, admin_id, "logout_all", ip, user_agent)
    db.commit()
    return count


def change_password(db: DbSession, admin_id: str, current_password: str,
                    new_password: str, ip: str | None = None,
                    user_agent: str | None = None) -> AdminAuthResult:
    admin = db.get(Admin, admin_id)
    if admin is None:
        return AdminAuthResult(False, "not_found", "Admin not found.")
    if not pw.verify_password(admin.password_hash, current_password):
        return AdminAuthResult(False, "invalid_credentials",
                               "Current password is incorrect.")
    policy_err = pw.validate_password_policy(new_password, admin.email)
    if policy_err:
        return AdminAuthResult(False, "weak_password", policy_err)
    admin.password_hash = pw.hash_password(new_password)
    _revoke_all_sessions(db, admin_id, "password_change", ip, user_agent)
    record_event(db, AdminEventType.ADMIN_PASSWORD_CHANGE, admin_id,
                 ip=ip, user_agent=user_agent)
    db.commit()
    return AdminAuthResult(True, "ok", "Password changed; all sessions revoked.")


def list_sessions(db: DbSession, admin_id: str,
                  current_session_id: str | None) -> list[dict[str, Any]]:
    now = _utcnow()
    rows = db.scalars(
        select(AdminSession).where(AdminSession.admin_id == admin_id)
    ).all()
    out = []
    for s in rows:
        expires = _aware(s.expires_at)
        revoked = s.revoked_at is not None
        out.append({
            "id": s.id,
            "created_at": s.created_at,
            "expires_at": s.expires_at,
            "last_activity_at": s.last_activity_at,
            "ip_address": s.ip_address,
            "user_agent": s.user_agent,
            "active": (not revoked) and expires > now,
            "current": s.id == current_session_id,
        })
    out.sort(key=lambda r: r["created_at"], reverse=True)
    return out


def revoke_session(db: DbSession, admin_id: str, session_id: str,
                   ip: str | None = None,
                   user_agent: str | None = None) -> AdminAuthResult:
    session = db.get(AdminSession, session_id)
    if session is None or session.admin_id != admin_id:
        return AdminAuthResult(False, "not_found", "Session not found.")
    if session.revoked_at is None:
        session.revoked_at = _utcnow()
        session.revoked_reason = "logout"
        record_event(db, AdminEventType.ADMIN_SESSION_REVOKED, admin_id,
                     target_type="admin_session", target_id=session_id,
                     ip=ip, user_agent=user_agent)
        db.commit()
    return AdminAuthResult(True, "ok", "Session revoked.")
