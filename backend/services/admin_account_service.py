"""Account administration service (Phase C).

All functions are server-side authoritative. Every mutating action writes
an ``admin_events`` audit row in the SAME transaction as the change.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from models.admin_event import AdminEventType
from models.session import Session as SessionModel
from models.user import AccountStatus, User
from services.admin_auth_service import record_event

_SORTABLE = {
    "created_at": User.created_at,
    "last_login_at": User.last_login_at,
    "email": User.email,
    "display_name": User.display_name,
    "status": User.status,
}


@dataclass
class AccountListQuery:
    q: str | None = None
    status: str | None = None
    email_verified: bool | None = None
    created_after: datetime | None = None
    created_before: datetime | None = None
    last_login_after: datetime | None = None
    last_login_before: datetime | None = None
    sort: str = "created_at"
    order: str = "desc"
    limit: int = 50
    offset: int = 0


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _apply_filters(stmt, q: AccountListQuery):
    if q.q:
        like = f"%{q.q.strip()}%"
        stmt = stmt.where(or_(
            User.email.ilike(like), User.display_name.ilike(like),
            User.username.ilike(like)))
    if q.status:
        stmt = stmt.where(User.status == q.status)
    if q.email_verified is not None:
        stmt = stmt.where(User.email_verified == q.email_verified)
    if q.created_after:
        stmt = stmt.where(User.created_at >= q.created_after)
    if q.created_before:
        stmt = stmt.where(User.created_at <= q.created_before)
    if q.last_login_after:
        stmt = stmt.where(User.last_login_at >= q.last_login_after)
    if q.last_login_before:
        stmt = stmt.where(User.last_login_at <= q.last_login_before)
    return stmt


def list_accounts(db: DbSession, q: AccountListQuery) -> dict[str, Any]:
    q.limit = max(1, min(q.limit, 200))
    q.offset = max(0, q.offset)
    sort_col = _SORTABLE.get(q.sort, User.created_at)
    stmt = _apply_filters(select(User), q)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    ordered = stmt.order_by(
        sort_col.desc() if q.order != "asc" else sort_col.asc())
    rows = db.scalars(
        ordered.offset(q.offset).limit(q.limit)).all()

    # Active session counts in one query.
    counts = dict(db.execute(
        select(SessionModel.user_id, func.count(SessionModel.id))
        .where(SessionModel.revoked_at.is_(None))
        .group_by(SessionModel.user_id)
    ).all())

    items = [{
        "id": u.id,
        "email": u.email,
        "username": u.username,
        "display_name": u.display_name,
        "status": u.status,
        "email_verified": u.email_verified,
        "profile_completed": bool(u.profile_completed),
        "created_at": u.created_at,
        "updated_at": u.updated_at,
        "last_login_at": u.last_login_at,
        "active_sessions": counts.get(u.id, 0),
    } for u in rows]
    return {"items": items, "total": total, "limit": q.limit,
            "offset": q.offset}


def get_account_detail(db: DbSession, user_id: str) -> dict[str, Any] | None:
    user = db.get(User, user_id)
    if user is None:
        return None
    now = datetime.now(timezone.utc)
    sessions = db.scalars(
        select(SessionModel).where(SessionModel.user_id == user_id)
        .order_by(SessionModel.created_at.desc())
    ).all()
    active_sessions = [
        s for s in sessions
        if s.revoked_at is None and _aware(s.expires_at) > now
    ]
    return {
        "id": user.id,
        "email": user.email,
        "username": user.username,
        "display_name": user.display_name,
        # Age is private but legitimately needed for administration —
        # admin-only endpoint, never exposed to other users.
        "age": user.age,
        "age_confirmed_at": user.age_confirmed_at,
        "pending_email": user.pending_email,
        "profile_completed": bool(user.profile_completed),
        "status": user.status,
        "email_verified": user.email_verified,
        "created_at": user.created_at,
        "updated_at": user.updated_at,
        "last_login_at": user.last_login_at,
        "deleted_at": user.deleted_at,
        "active_session_count": len(active_sessions),
        "sessions": [{
            "id": s.id,
            "created_at": s.created_at,
            "expires_at": s.expires_at,
            "last_activity_at": s.last_activity_at,
            "ip_address": s.ip_address,
            "user_agent": s.user_agent,
            "active": (s.revoked_at is None
                       and _aware(s.expires_at) > now),
            "revoked_reason": s.revoked_reason,
        } for s in sessions[:50]],
    }


def _get_user_or_none(db: DbSession, user_id: str) -> User | None:
    return db.get(User, user_id)


def _revoke_user_sessions(db: DbSession, user_id: str, reason: str) -> int:
    now = datetime.now(timezone.utc)
    rows = db.scalars(
        select(SessionModel).where(
            SessionModel.user_id == user_id,
            SessionModel.revoked_at.is_(None),
        )
    ).all()
    for s in rows:
        s.revoked_at = now
        s.revoked_reason = reason
    return len(rows)


def suspend_account(db: DbSession, admin_id: str, user_id: str,
                    reason: str, ip: str | None,
                    user_agent: str | None) -> tuple[bool, str, str]:
    """Returns (ok, code, message). Caller commits."""
    user = _get_user_or_none(db, user_id)
    if user is None:
        return False, "not_found", "Account not found."
    if user.status == AccountStatus.SUSPENDED.value:
        return False, "already_suspended", "Account is already suspended."
    if user.status == AccountStatus.DELETED.value:
        return False, "already_deleted", "Account is deleted."
    revoked = _revoke_user_sessions(db, user.id, "admin_suspend")
    user.status = AccountStatus.SUSPENDED.value
    record_event(
        db, AdminEventType.ACCOUNT_SUSPENDED, admin_id,
        target_type="user", target_id=user.id, reason=reason,
        ip=ip, user_agent=user_agent,
        detail={"sessions_revoked": revoked})
    return True, "ok", "Account suspended."


def reactivate_account(db: DbSession, admin_id: str, user_id: str,
                       reason: str | None, ip: str | None,
                       user_agent: str | None) -> tuple[bool, str, str]:
    user = _get_user_or_none(db, user_id)
    if user is None:
        return False, "not_found", "Account not found."
    if user.status == AccountStatus.ACTIVE.value:
        return False, "already_active", "Account is already active."
    if user.status == AccountStatus.DELETED.value:
        return (False, "already_deleted",
                "Deleted accounts cannot be reactivated.")
    # Only suspended (or pending_verification) may return to active.
    user.status = AccountStatus.ACTIVE.value
    record_event(
        db, AdminEventType.ACCOUNT_REACTIVATED, admin_id,
        target_type="user", target_id=user.id, reason=reason,
        ip=ip, user_agent=user_agent,
        detail={"note": "previously revoked sessions are NOT restored"})
    return True, "ok", "Account reactivated."


def delete_account(db: DbSession, admin_id: str, user_id: str,
                   reason: str, confirm: str, ip: str | None,
                   user_agent: str | None) -> tuple[bool, str, str]:
    """Soft delete: status=deleted + deleted_at; row & audit preserved."""
    if confirm != "DELETE":
        return (False, "confirmation_required",
                "Explicit confirmation 'DELETE' is required.")
    user = _get_user_or_none(db, user_id)
    if user is None:
        return False, "not_found", "Account not found."
    if user.status == AccountStatus.DELETED.value:
        return False, "already_deleted", "Account is already deleted."
    revoked = _revoke_user_sessions(db, user.id, "admin_delete")
    user.status = AccountStatus.DELETED.value
    user.deleted_at = datetime.now(timezone.utc)
    user.email_verified = False
    record_event(
        db, AdminEventType.ACCOUNT_DELETED, admin_id,
        target_type="user", target_id=user.id, reason=reason,
        ip=ip, user_agent=user_agent,
        detail={"sessions_revoked": revoked})
    return True, "ok", "Account deleted."


def revoke_account_sessions(db: DbSession, admin_id: str, user_id: str,
                            session_id: str | None, ip: str | None,
                            user_agent: str | None) -> tuple[bool, str, str, int]:
    """Revoke one session (session_id) or all (None). Returns count."""
    user = _get_user_or_none(db, user_id)
    if user is None:
        return False, "not_found", "Account not found.", 0
    now = datetime.now(timezone.utc)
    stmt = select(SessionModel).where(
        SessionModel.user_id == user_id,
        SessionModel.revoked_at.is_(None))
    if session_id:
        stmt = stmt.where(SessionModel.id == session_id)
    rows = db.scalars(stmt).all()
    if session_id and not rows:
        # Distinguish missing session from already-revoked for UX, but
        # keep the response generic enough not to leak foreign data.
        exists = db.get(SessionModel, session_id)
        if exists is None or exists.user_id != user_id:
            return False, "not_found", "Session not found.", 0
    for s in rows:
        s.revoked_at = now
        s.revoked_reason = "admin_revoke"
    if rows:
        record_event(
            db, AdminEventType.ACCOUNT_SESSIONS_REVOKED, admin_id,
            target_type="user", target_id=user.id,
            reason="single" if session_id else "all",
            ip=ip, user_agent=user_agent,
            detail={"count": len(rows), "session_id": session_id})
    return True, "ok", "Sessions revoked.", len(rows)


def admin_update_profile(db: DbSession, admin_id: str, user_id: str,
                         *, username: str | None = None,
                         display_name: str | None = None,
                         age: int | None = None,
                         ip: str | None = None,
                         user_agent: str | None = None
                         ) -> tuple[bool, str, str]:
    """Administrative profile correction. Same validators as the
    self-service path; audited via admin_events (not auth_events)."""
    from security import usernames as un
    from services import profile_service as ps

    user = _get_user_or_none(db, user_id)
    if user is None:
        return False, "not_found", "Account not found."
    if user.status == AccountStatus.DELETED.value:
        return False, "already_deleted", "Account is deleted."

    changed: list[str] = []
    try:
        if username is not None:
            err = un.validate_username(username)
            if err:
                return False, "invalid_username", err
            norm = un.normalize_username(username)
            if norm != (user.username or ""):
                clash = db.scalar(select(User.id).where(
                    User.username == norm, User.id != user.id))
                if clash is not None:
                    return (False, "username_taken",
                            "Username is already taken.")
                user.username = norm
                changed.append("username")
        if display_name is not None:
            name = display_name.strip()
            if not name or len(name) > 80:
                return (False, "invalid_display_name",
                        "Display name must be 1–80 characters.")
            if name != user.display_name:
                user.display_name = name
                changed.append("display_name")
        if age is not None:
            err = ps.validate_age(age)
            if err:
                return False, "invalid_age", err
            if int(age) != user.age:
                user.age = int(age)
                user.age_confirmed_at = datetime.now(timezone.utc)
                changed.append("age")
        ps.refresh_profile_completed(user)
        record_event(
            db, AdminEventType.ACCOUNT_PROFILE_UPDATED, admin_id,
            target_type="user", target_id=user.id,
            result="ok" if changed else "noop",
            ip=ip, user_agent=user_agent,
            detail={"fields": changed})
        db.commit()
    except IntegrityError:
        db.rollback()
        return False, "username_taken", "Username is already taken."
    if not changed:
        return True, "ok", "No changes."
    return True, "ok", "Profile updated."


def get_stats(db: DbSession) -> dict[str, int]:
    rows = db.execute(
        select(User.status, func.count(User.id)).group_by(User.status)
    ).all()
    stats = {"total": 0, "active": 0, "suspended": 0,
             "pending_deletion": 0, "deleted": 0,
             "pending_verification": 0}
    for status, count in rows:
        stats["total"] += count
        key = status if status in stats else "pending_verification"
        stats[key] = stats.get(key, 0) + count
    stats["verified"] = db.scalar(
        select(func.count(User.id)).where(User.email_verified.is_(True))) or 0
    stats["unverified"] = stats["total"] - stats["verified"]
    week_ago = datetime.now(timezone.utc).timestamp() - 7 * 86400
    from datetime import datetime as _dt
    stats["recent_7d"] = db.scalar(
        select(func.count(User.id)).where(
            User.created_at >= _dt.fromtimestamp(week_ago, timezone.utc))
    ) or 0
    return stats


def list_audit_events(db: DbSession, admin_id_filter: str | None = None,
                      action: str | None = None, target_id: str | None = None,
                      limit: int = 100, offset: int = 0) -> dict[str, Any]:
    from models.admin_event import AdminEvent
    stmt = select(AdminEvent)
    if admin_id_filter:
        stmt = stmt.where(AdminEvent.admin_id == admin_id_filter)
    if action:
        stmt = stmt.where(AdminEvent.action == action)
    if target_id:
        stmt = stmt.where(AdminEvent.target_id == target_id)
    total = db.scalar(
        select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(AdminEvent.created_at.desc())
        .offset(max(0, offset)).limit(max(1, min(limit, 500)))
    ).all()
    return {
        "items": [{
            "id": e.id, "admin_id": e.admin_id, "action": e.action,
            "target_type": e.target_type, "target_id": e.target_id,
            "result": e.result, "reason": e.reason,
            "ip_address": e.ip_address, "user_agent": e.user_agent,
            "detail": e.detail, "created_at": e.created_at,
        } for e in rows],
        "total": total, "limit": limit, "offset": offset,
    }
