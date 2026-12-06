"""Account profile management (Phase C.1).

Covers username rules, age, display name, profile-completion state and
the verify-then-swap email-change flow. All mutations are server-side
authorized by the caller (auth dep supplies the user id — there is no
way to address another account through these functions).
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession

from models.auth_event import AuthEvent, AuthEventType
from models.email_token import EmailTokenPurpose
from models.user import User
from security import passwords as pw
from security import usernames as un
from services import email_tokens
from services.email_service import email_service

AGE_MIN, AGE_MAX = 1, 120


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def refresh_profile_completed(user: User) -> bool:
    """Recompute the completion flag from the actual fields."""
    user.profile_completed = bool(
        user.username and user.display_name and user.age is not None)
    return user.profile_completed


def validate_age(age: Any) -> str | None:
    """Return an error string or None. Accepts int-like input."""
    try:
        value = int(age)
    except (TypeError, ValueError):
        return "Age must be a whole number."
    if isinstance(age, float) and not float(age).is_integer():
        return "Age must be a whole number."
    if value < AGE_MIN or value > AGE_MAX:
        return f"Age must be between {AGE_MIN} and {AGE_MAX}."
    return None


def username_available(db: DbSession, username: str,
                       exclude_user_id: str | None = None) -> tuple[bool, str]:
    """(available, reason). Reason is a stable machine code."""
    err = un.validate_username(username)
    if err:
        return False, "invalid_username"
    norm = un.normalize_username(username)
    stmt = select(User.id).where(User.username == norm)
    if exclude_user_id:
        stmt = stmt.where(User.id != exclude_user_id)
    if db.scalar(stmt) is not None:
        return False, "username_taken"
    return True, "ok"


def update_display_name(db: DbSession, user: User, display_name: str,
                        ip: str | None = None,
                        user_agent: str | None = None) -> tuple[bool, str, str]:
    name = (display_name or "").strip()
    if not name:
        return False, "invalid_display_name", "Display name is required."
    if len(name) > 80:
        return False, "invalid_display_name", "Display name too long."
    user.display_name = name
    refresh_profile_completed(user)
    db.add(AuthEvent(user_id=user.id,
                     event_type=AuthEventType.PROFILE_UPDATED.value,
                     ip_address=ip,
                     user_agent=(user_agent or "")[:256] or None,
                     detail={"field": "display_name"}))
    db.commit()
    return True, "ok", "Display name updated."


def change_username(db: DbSession, user: User, username: str,
                    ip: str | None = None,
                    user_agent: str | None = None) -> tuple[bool, str, str]:
    """Atomic rename: the unique index is the final arbiter; an
    IntegrityError under a concurrent claim maps to username_taken."""
    err = un.validate_username(username)
    if err:
        return False, "invalid_username", err
    norm = un.normalize_username(username)
    if norm == (user.username or ""):
        return True, "ok", "Username unchanged."
    available, reason = username_available(db, norm, user.id)
    if not available:
        return False, reason, (
            "Username is already taken." if reason == "username_taken"
            else un.validate_username(username) or "Invalid username.")
    user.username = norm
    refresh_profile_completed(user)
    try:
        db.add(AuthEvent(user_id=user.id,
                         event_type=AuthEventType.USERNAME_CHANGED.value,
                         ip_address=ip,
                         user_agent=(user_agent or "")[:256] or None))
        db.commit()
    except IntegrityError:
        db.rollback()
        return False, "username_taken", "Username is already taken."
    return True, "ok", "Username updated."


def update_age(db: DbSession, user: User, age: Any,
               ip: str | None = None,
               user_agent: str | None = None) -> tuple[bool, str, str]:
    err = validate_age(age)
    if err:
        return False, "invalid_age", err
    user.age = int(age)
    user.age_confirmed_at = _utcnow()
    refresh_profile_completed(user)
    db.add(AuthEvent(user_id=user.id,
                     event_type=AuthEventType.PROFILE_UPDATED.value,
                     ip_address=ip,
                     user_agent=(user_agent or "")[:256] or None,
                     detail={"field": "age"}))
    db.commit()
    return True, "ok", "Age updated."


def complete_profile(db: DbSession, user: User, *, username: str | None = None,
                     display_name: str | None = None, age: Any = None,
                     ip: str | None = None,
                     user_agent: str | None = None) -> tuple[bool, str, str]:
    """Fill missing profile fields for legacy/incomplete accounts.
    Applies only the fields provided; all provided fields are validated."""
    if username is not None:
        ok, code, msg = change_username(db, user, username, ip, user_agent)
        if not ok:
            return ok, code, msg
    if display_name is not None:
        ok, code, msg = update_display_name(db, user, display_name,
                                            ip, user_agent)
        if not ok:
            return ok, code, msg
    if age is not None:
        ok, code, msg = update_age(db, user, age, ip, user_agent)
        if not ok:
            return ok, code, msg
    refresh_profile_completed(user)
    db.commit()
    return True, "ok", "Profile updated."


# ----------------------------------------------------------------------
# Email change — verify the NEW address before it replaces the old one.
# ----------------------------------------------------------------------

def request_email_change(db: DbSession, user: User, new_email: str,
                         ip: str | None = None,
                         user_agent: str | None = None) -> tuple[bool, str, str]:
    norm = pw.normalize_email(new_email)
    if norm == user.email:
        return False, "same_email", "This is already your email address."
    if norm == (user.pending_email or ""):
        # Re-request for the same pending address is allowed (new token).
        pass
    taken = db.scalar(select(User.id).where(
        User.email == norm, User.id != user.id))
    if taken is not None:
        return False, "email_taken", "An account with this email exists."
    user.pending_email = norm
    token = email_tokens._issue(
        db, user, EmailTokenPurpose.CHANGE_EMAIL,
        email_tokens._CHANGE_TTL)
    # Bind the token to THIS target so a later change can't be confirmed
    # by an earlier token.
    from models.email_token import EmailToken
    record = db.scalar(select(EmailToken).where(
        EmailToken.token_hash == pw.hash_token(token)))
    record.new_email = norm
    db.add(AuthEvent(
        user_id=user.id,
        event_type=AuthEventType.EMAIL_CHANGE_REQUESTED.value,
        ip_address=ip, user_agent=(user_agent or "")[:256] or None,
        detail={"new_email": norm}))
    db.commit()
    # Dev outbox only — no provider exists yet (see PHASE_C1 doc).
    email_service.send_email_change(norm, token, user.display_name)
    return True, "ok", "Verification message queued for the new address."


def confirm_email_change(db: DbSession, token: str) -> tuple[bool, str]:
    """Redeem a CHANGE_EMAIL token. On success the verified address
    replaces user.email atomically with the token claim."""
    record = email_tokens._find_valid(db, token,
                                      EmailTokenPurpose.CHANGE_EMAIL)
    if record is None or not record.new_email:
        return False, "invalid_token"
    if not email_tokens._claim(db, record):
        return False, "invalid_token"
    user = db.get(User, record.user_id)
    if user is None:
        return False, "invalid_token"
    # The pending change may have been superseded — only apply when the
    # token's bound address still matches what the user currently waits on.
    if user.pending_email != record.new_email:
        db.commit()
        return False, "stale_token"
    # Another account may have claimed the address meanwhile — the unique
    # index on email is the final arbiter.
    clash = db.scalar(select(User.id).where(
        User.email == record.new_email, User.id != user.id))
    if clash is not None:
        user.pending_email = None
        db.commit()
        return False, "email_taken"
    user.email = record.new_email
    user.pending_email = None
    # The new address is proven — mark verified.
    user.email_verified = True
    db.add(AuthEvent(
        user_id=user.id,
        event_type=AuthEventType.EMAIL_CHANGE_CONFIRMED.value,
        detail={"new_email": user.email}))
    try:
        db.commit()
    except IntegrityError:
        # Another account claimed the address between our check and
        # commit — the unique index is the final arbiter.
        db.rollback()
        return False, "email_taken"
    return True, "ok"


def normalize_organization(name: str | None) -> str:
    """Normalized org key for discovery matching (lower/strip)."""
    return " ".join(str(name or "").strip().lower().split())


def update_organization(db, user: User, name: str | None,
                        discoverable: bool | None = None):
    """Store self-declared org affiliation + discoverability opt-in/out.

    Writes ONLY user.metadata_json — grants no privileges; directory
    discovery still requires discoverable != False and matching org.
    """
    meta = dict(user.metadata_json or {})
    org = (name or "").strip()[:120]
    meta["organization"] = org or None
    meta["organization_normalized"] = normalize_organization(org) or None
    if discoverable is not None:
        meta["discoverable"] = bool(discoverable)
    user.metadata_json = meta
    return True, "ok", ""


def organization_of(user: User) -> str:
    meta = user.metadata_json or {}
    return str(meta.get("organization") or "").strip()


def is_discoverable(user: User) -> bool:
    meta = user.metadata_json or {}
    return meta.get("discoverable", True) is not False
