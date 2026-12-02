"""Account authentication and session management service.

All authorization decisions happen here, server-side. The desktop client
is never trusted for identity, roles or account status.

Token model:
- Access token: short-lived JWT (sub=user_id, sid=session_id).
- Refresh token: opaque random, stored only as SHA-256 hash, rotated on
  every use. Reuse of a rotated token revokes ALL of the user's sessions.
"""

from __future__ import annotations

import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session as DbSession

from app.config import get_settings
from models.auth_event import AuthEvent, AuthEventType
from models.session import Session as SessionModel
from models.user import AccountStatus, User
from security import passwords as pw

# Real Argon2id hash of a random secret, computed once at import. Used to
# equalize login timing for unknown emails (mitigates account enumeration
# via response timing). A valid hash is required — an invalid one would
# fail fast and reintroduce the timing side channel.
_DUMMY_HASH = pw.hash_password(secrets.token_urlsafe(32))

_GENERIC_LOGIN_ERROR = "Invalid email or password."


@dataclass
class AuthResult:
    ok: bool
    code: str = ""
    message: str = ""
    user: User | None = None
    access_token: str = ""
    refresh_token: str = ""
    expires_in: int = 0
    session_id: str = ""


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    """SQLite returns naive datetimes; treat them as UTC."""
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _client_meta(ip: str | None, user_agent: str | None) -> dict[str, str | None]:
    return {"ip": ip, "user_agent": (user_agent or "")[:256] or None}


def _record_event(
    db: DbSession, event_type: AuthEventType, user_id: str | None,
    ip: str | None, user_agent: str | None, detail: dict | None = None,
) -> None:
    db.add(AuthEvent(
        user_id=user_id, event_type=event_type.value,
        ip_address=ip, user_agent=(user_agent or "")[:256] or None,
        detail=detail,
    ))


def _issue_tokens(db: DbSession, user: User, meta: dict) -> AuthResult:
    settings = get_settings()
    refresh_token = pw.generate_opaque_token()
    now = _utcnow()
    session = SessionModel(
        user_id=user.id,
        refresh_hash=pw.hash_token(refresh_token),
        created_at=now,
        expires_at=now + timedelta(seconds=settings.refresh_token_ttl_seconds),
        last_activity_at=now,
        ip_address=meta["ip"],
        user_agent=meta["user_agent"],
    )
    db.add(session)
    db.flush()  # session.id needed for the access token sid claim

    access_token = pw.create_access_token(user.id, session.id)
    return AuthResult(
        ok=True, code="ok", user=user,
        access_token=access_token, refresh_token=refresh_token,
        expires_in=settings.access_token_ttl_seconds,
        session_id=session.id,
    )


def register(
    db: DbSession, email: str, password: str, username: str,
    display_name: str, age: int,
    ip: str | None = None, user_agent: str | None = None,
    invitation_token: str | None = None,
) -> AuthResult:
    from services import profile_service
    from security import usernames as un

    settings = get_settings()
    norm_email = pw.normalize_email(email)
    if not settings.registration_enabled:
        # Phase F: a live platform invitation bound to this exact email
        # is the ONLY exception to closed registration. It is validated
        # but not consumed here — acceptance happens after the new
        # account verifies its email.
        invited = False
        if invitation_token:
            from services import invitation_service as inv_svc
            invited = inv_svc.registration_invitation_valid(
                db, invitation_token, norm_email)
        if not invited:
            return AuthResult(False, "registration_disabled",
                              "Registration is currently disabled.")
    display_name = display_name.strip()

    policy_err = pw.validate_password_policy(password, norm_email)
    if policy_err:
        return AuthResult(False, "weak_password", policy_err)
    if not display_name:
        return AuthResult(False, "invalid_display_name",
                          "Display name is required.")
    username_err = un.validate_username(username)
    if username_err:
        return AuthResult(False, "invalid_username", username_err)
    age_err = profile_service.validate_age(age)
    if age_err:
        return AuthResult(False, "invalid_age", age_err)

    existing = db.scalar(select(User).where(User.email == norm_email))
    if existing is not None:
        # Do not reveal which part collided; still a client-visible error
        # because the user must choose another email anyway.
        return AuthResult(False, "email_taken", "An account with this email already exists.")

    norm_username = un.normalize_username(username)
    if db.scalar(select(User.id).where(User.username == norm_username)) is not None:
        return AuthResult(False, "username_taken",
                          "This username is already taken.")

    user = User(
        email=norm_email,
        username=norm_username,
        display_name=display_name[:80],
        age=int(age),
        age_confirmed_at=_utcnow(),
        password_hash=pw.hash_password(password),
        status=AccountStatus.ACTIVE.value,
        email_verified=False,
        profile_completed=True,
    )
    db.add(user)

    try:
        db.flush()  # assigns user.id (uuid default) for FK references
        _record_event(db, AuthEventType.REGISTER, user.id, ip, user_agent)
        result = _issue_tokens(db, user, _client_meta(ip, user_agent))
        db.commit()
    except IntegrityError:
        # Concurrent registration claimed the same username (or email)
        # between our check and commit — the unique index is the final
        # arbiter. Roll back completely, then report which collided.
        db.rollback()
        if db.scalar(select(User.id).where(User.username == norm_username)):
            return AuthResult(False, "username_taken",
                              "This username is already taken.")
        return AuthResult(False, "email_taken",
                          "An account with this email already exists.")
    # Queue the verification message (dev outbox — no provider yet).
    from services import email_tokens
    email_tokens.request_email_verification(db, user, ip, user_agent)
    return result


def login(
    db: DbSession, email: str, password: str,
    ip: str | None = None, user_agent: str | None = None,
) -> AuthResult:
    norm_email = pw.normalize_email(email)
    user = db.scalar(select(User).where(User.email == norm_email))

    # Always run a hash verification to equalize timing.
    stored = user.password_hash if user else _DUMMY_HASH
    password_ok = pw.verify_password(stored, password)

    meta = _client_meta(ip, user_agent)
    if user is None or not password_ok:
        _record_event(db, AuthEventType.LOGIN_FAILED, user.id if user else None,
                      ip, user_agent, {"reason": "bad_credentials"})
        db.commit()
        return AuthResult(False, "invalid_credentials", _GENERIC_LOGIN_ERROR)

    if user.status == AccountStatus.SUSPENDED.value:
        _record_event(db, AuthEventType.LOGIN_FAILED, user.id, ip, user_agent,
                      {"reason": "suspended"})
        db.commit()
        return AuthResult(False, "account_suspended",
                          "This account has been suspended.")

    # Any non-active status (pending_verification, pending_deletion,
    # deleted, unknown) must not authenticate — fail closed with the
    # same generic error as bad credentials.
    if user.status != AccountStatus.ACTIVE.value:
        _record_event(db, AuthEventType.LOGIN_FAILED, user.id, ip, user_agent,
                      {"reason": "inactive_status"})
        db.commit()
        return AuthResult(False, "invalid_credentials", _GENERIC_LOGIN_ERROR)

    user.last_login_at = _utcnow()
    _record_event(db, AuthEventType.LOGIN_SUCCESS, user.id, ip, user_agent)
    result = _issue_tokens(db, user, meta)
    db.commit()
    return result


def refresh(
    db: DbSession, refresh_token: str,
    ip: str | None = None, user_agent: str | None = None,
) -> AuthResult:
    token_hash = pw.hash_token(refresh_token)
    session = db.scalar(
        select(SessionModel).where(SessionModel.refresh_hash == token_hash)
    )
    meta = _client_meta(ip, user_agent)

    if session is None:
        return AuthResult(False, "invalid_grant", "Invalid refresh token.")

    now = _utcnow()
    expires = _aware(session.expires_at)

    # Reuse detection: token belongs to a session that was ROTATED —
    # someone is replaying an old token. Revoke the entire family.
    if session.revoked_at is not None and session.revoked_reason == "rotated":
        _record_event(db, AuthEventType.REFRESH_REUSE_DETECTED, session.user_id,
                      ip, user_agent)
        _revoke_all_sessions(db, session.user_id, "reuse", ip, user_agent)
        db.commit()
        return AuthResult(False, "token_reuse", "Refresh token reuse detected; all sessions revoked.")

    if session.revoked_at is not None or expires <= now:
        return AuthResult(False, "invalid_grant", "Session expired or revoked.")

    user = db.get(User, session.user_id)
    if user is None or user.status != AccountStatus.ACTIVE.value:
        return AuthResult(False, "invalid_grant", "Account unavailable.")

    # Atomically claim the session for rotation. A concurrent refresh
    # presenting the same token loses the claim (rowcount 0) or hits a
    # snapshot conflict — in both cases exactly ONE branch may proceed.
    try:
        claimed = db.execute(
            update(SessionModel)
            .where(
                SessionModel.id == session.id,
                SessionModel.revoked_at.is_(None),
            )
            .values(revoked_at=now, revoked_reason="rotated")
        ).rowcount
    except OperationalError:
        # e.g. SQLite WAL snapshot conflict — roll back and re-classify.
        db.rollback()
        claimed = 0

    if claimed != 1:
        # Lost the race (or the transaction was rolled back). Re-read the
        # session to distinguish benign expiry from token reuse.
        fresh = db.scalar(
            select(SessionModel).where(SessionModel.id == session.id)
        )
        if fresh is not None and fresh.revoked_reason == "rotated":
            _record_event(db, AuthEventType.REFRESH_REUSE_DETECTED,
                          session.user_id, ip, user_agent)
            _revoke_all_sessions(db, session.user_id, "reuse", ip, user_agent)
            db.commit()
            return AuthResult(
                False, "token_reuse",
                "Refresh token reuse detected; all sessions revoked.")
        return AuthResult(False, "invalid_grant",
                          "Session expired or revoked.")

    # Keep the ORM object consistent with the claimed row (the Core
    # UPDATE bypassed it; expire_on_commit=False would leave it stale).
    session.revoked_at = now
    session.revoked_reason = "rotated"

    # Rotate: retire this session row, issue a fresh one.
    new_refresh = pw.generate_opaque_token()
    new_session = SessionModel(
        user_id=user.id,
        refresh_hash=pw.hash_token(new_refresh),
        created_at=now,
        expires_at=now + timedelta(
            seconds=get_settings().refresh_token_ttl_seconds),
        last_activity_at=now,
        ip_address=meta["ip"],
        user_agent=meta["user_agent"],
    )
    db.add(new_session)
    db.flush()

    _record_event(db, AuthEventType.REFRESH, user.id, ip, user_agent)
    result = AuthResult(
        ok=True, code="ok", user=user,
        access_token=pw.create_access_token(user.id, new_session.id),
        refresh_token=new_refresh,
        expires_in=get_settings().access_token_ttl_seconds,
        session_id=new_session.id,
    )
    db.commit()
    return result


def logout(
    db: DbSession, session_id: str,
    ip: str | None = None, user_agent: str | None = None,
) -> bool:
    session = db.get(SessionModel, session_id)
    if session is None or session.revoked_at is not None:
        return True  # idempotent
    session.revoked_at = _utcnow()
    session.revoked_reason = "logout"
    _record_event(db, AuthEventType.LOGOUT, session.user_id, ip, user_agent)
    db.commit()
    return True


def _revoke_all_sessions(
    db: DbSession, user_id: str, reason: str,
    ip: str | None = None, user_agent: str | None = None,
) -> int:
    now = _utcnow()
    count = 0
    rows = db.scalars(
        select(SessionModel).where(
            SessionModel.user_id == user_id,
            SessionModel.revoked_at.is_(None),
        )
    ).all()
    for s in rows:
        s.revoked_at = now
        s.revoked_reason = reason
        count += 1
    _record_event(db, AuthEventType.LOGOUT_ALL, user_id, ip, user_agent,
                  {"reason": reason, "count": count})
    return count


def logout_all(
    db: DbSession, user_id: str,
    ip: str | None = None, user_agent: str | None = None,
) -> int:
    count = _revoke_all_sessions(db, user_id, "logout_all", ip, user_agent)
    db.commit()
    return count


def change_password(
    db: DbSession, user_id: str, current_password: str, new_password: str,
    ip: str | None = None, user_agent: str | None = None,
) -> AuthResult:
    user = db.get(User, user_id)
    if user is None:
        return AuthResult(False, "not_found", "Account not found.")
    if not pw.verify_password(user.password_hash, current_password):
        return AuthResult(False, "invalid_credentials",
                          "Current password is incorrect.")

    policy_err = pw.validate_password_policy(new_password, user.email)
    if policy_err:
        return AuthResult(False, "weak_password", policy_err)

    user.password_hash = pw.hash_password(new_password)
    _revoke_all_sessions(db, user_id, "password_change", ip, user_agent)
    _record_event(db, AuthEventType.PASSWORD_CHANGE, user_id, ip, user_agent)
    db.commit()
    return AuthResult(True, "ok", "Password changed; all sessions revoked.")


def list_sessions(db: DbSession, user_id: str, current_session_id: str | None
                  ) -> list[dict[str, Any]]:
    now = _utcnow()
    rows = db.scalars(
        select(SessionModel).where(SessionModel.user_id == user_id)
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


def revoke_session(
    db: DbSession, user_id: str, session_id: str,
    ip: str | None = None, user_agent: str | None = None,
) -> AuthResult:
    session = db.get(SessionModel, session_id)
    if session is None or session.user_id != user_id:
        # Same response for missing and foreign sessions — no enumeration.
        return AuthResult(False, "not_found", "Session not found.")
    if session.revoked_at is None:
        session.revoked_at = _utcnow()
        session.revoked_reason = "logout"
        _record_event(db, AuthEventType.SESSION_REVOKED, user_id,
                      ip, user_agent, {"session_id": session_id})
        db.commit()
    return AuthResult(True, "ok", "Session revoked.")


def get_user_by_id(db: DbSession, user_id: str) -> User | None:
    return db.get(User, user_id)


def touch_session_activity(db: DbSession, session_id: str) -> None:
    session = db.get(SessionModel, session_id)
    if session is not None and session.revoked_at is None:
        session.last_activity_at = _utcnow()
        db.commit()
