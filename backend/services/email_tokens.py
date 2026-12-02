"""Email token issuance and redemption (verification + password reset).

Tokens are opaque, single-use, purpose-scoped and stored only as SHA-256
hashes. In Phase B there is no mail provider: tokens go to the dev
outbox (services.email_service) and are never exposed outside DEV_MODE.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session as DbSession

from models.auth_event import AuthEvent, AuthEventType
from models.email_token import EmailToken, EmailTokenPurpose
from models.user import User
from security import passwords as pw
from services.email_service import email_service

_VERIFY_TTL = timedelta(hours=24)
_RESET_TTL = timedelta(hours=1)
_CHANGE_TTL = timedelta(hours=24)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def _issue(
    db: DbSession, user: User, purpose: EmailTokenPurpose, ttl: timedelta,
) -> str:
    token = pw.generate_opaque_token()
    db.add(EmailToken(
        user_id=user.id, purpose=purpose.value,
        token_hash=pw.hash_token(token),
        expires_at=_utcnow() + ttl,
    ))
    db.flush()  # sessions run with autoflush=False — make the row visible
    return token


def request_email_verification(
    db: DbSession, user: User, ip: str | None = None,
    user_agent: str | None = None,
) -> None:
    token = _issue(db, user, EmailTokenPurpose.VERIFY_EMAIL, _VERIFY_TTL)
    db.add(AuthEvent(
        user_id=user.id,
        event_type=AuthEventType.EMAIL_VERIFICATION_REQUESTED.value,
        ip_address=ip, user_agent=(user_agent or "")[:256] or None,
    ))
    db.commit()
    # Dev outbox only — no provider is configured in Phase B.
    email_service.send_verification(user.email, token, user.display_name)


def confirm_email_verification(db: DbSession, token: str) -> bool:
    record = _find_valid(db, token, EmailTokenPurpose.VERIFY_EMAIL)
    if record is None or not _claim(db, record):
        return False
    user = db.get(User, record.user_id)
    if user is not None:
        user.email_verified = True
        db.add(AuthEvent(
            user_id=user.id,
            event_type=AuthEventType.EMAIL_VERIFIED.value,
        ))
    db.commit()
    return True


def request_password_reset(
    db: DbSession, email: str, ip: str | None = None,
    user_agent: str | None = None,
) -> None:
    """Always succeeds silently for unknown emails (no enumeration)."""
    user = db.scalar(select(User).where(User.email == pw.normalize_email(email)))
    if user is None:
        return
    token = _issue(db, user, EmailTokenPurpose.PASSWORD_RESET, _RESET_TTL)
    db.add(AuthEvent(
        user_id=user.id,
        event_type=AuthEventType.PASSWORD_RESET_REQUESTED.value,
        ip_address=ip, user_agent=(user_agent or "")[:256] or None,
    ))
    db.commit()
    email_service.send_password_reset(user.email, token, user.display_name)


def reset_password(db: DbSession, token: str, new_password: str) -> bool:
    """Redeem a reset token. Returns False for invalid/expired/used tokens."""
    record = _find_valid(db, token, EmailTokenPurpose.PASSWORD_RESET)
    if record is None:
        return False
    user = db.get(User, record.user_id)
    if user is None:
        return False

    from security.passwords import validate_password_policy, hash_password
    if validate_password_policy(new_password, user.email):
        return False

    # Claim the token atomically — exactly one concurrent redemption wins.
    if not _claim(db, record):
        return False

    user.password_hash = hash_password(new_password)
    db.add(AuthEvent(
        user_id=user.id,
        event_type=AuthEventType.PASSWORD_RESET_COMPLETED.value,
    ))
    # Reset invalidates every existing session.
    from services.auth_service import _revoke_all_sessions
    _revoke_all_sessions(db, user.id, "password_reset")
    db.commit()
    return True


def _claim(db: DbSession, record: EmailToken) -> bool:
    """Atomically mark the token used. Returns False if another request
    already claimed it (single-use guarantee under concurrency)."""
    try:
        return db.execute(
            update(EmailToken)
            .where(EmailToken.id == record.id,
                   EmailToken.used_at.is_(None))
            .values(used_at=_utcnow())
        ).rowcount == 1
    except OperationalError:
        db.rollback()
        return False


def _find_valid(
    db: DbSession, token: str, purpose: EmailTokenPurpose,
) -> EmailToken | None:
    record = db.scalar(
        select(EmailToken).where(EmailToken.token_hash == pw.hash_token(token))
    )
    if record is None or record.purpose != purpose.value:
        return None
    if record.used_at is not None:
        return None
    if _aware(record.expires_at) <= _utcnow():
        return None
    return record
