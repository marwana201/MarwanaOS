"""Database layer tests: constraints, uniqueness, transactions."""

from __future__ import annotations

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db import SessionLocal
from models.user import User
from security import passwords as pw


def _user(email="db@example.com"):
    return User(
        email=email, display_name="DB", password_hash=pw.hash_password("x" * 12),
        status="active", email_verified=False,
    )


def test_unique_email_constraint(db_session):
    db_session.add(_user())
    db_session.commit()
    db_session.add(_user())  # same email
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_email_lookup_is_case_normalized_at_service_level(client,
                                                           register_user):
    """Service normalizes; DB stores what it's given — verify stored form."""
    register_user(email="Norm@Example.COM")
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == "norm@example.com"))
        assert user is not None
        assert user.email == "norm@example.com"
    finally:
        db.close()


def test_foreign_key_cascade_sessions(db_session):
    from models.session import Session as SessionModel
    from datetime import datetime, timedelta, timezone
    u = _user("cascade@example.com")
    db_session.add(u)
    db_session.flush()
    db_session.add(SessionModel(
        user_id=u.id, refresh_hash="a" * 64,
        created_at=datetime.now(timezone.utc),
        expires_at=datetime.now(timezone.utc) + timedelta(days=1),
        last_activity_at=datetime.now(timezone.utc),
    ))
    db_session.commit()
    db_session.delete(u)
    db_session.commit()
    assert db_session.scalar(select(SessionModel)) is None


def test_transaction_rollback_on_error(db_session):
    db_session.add(_user("rollback@example.com"))
    db_session.flush()
    db_session.rollback()
    assert db_session.scalar(select(User)) is None
