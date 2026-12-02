"""Concurrency regression tests for Phase B.1.

Verifies that simultaneous refresh requests cannot create multiple
valid session branches, and that email tokens stay single-use under
concurrent redemption.
"""

from __future__ import annotations

import threading

from sqlalchemy import select

from app.db import SessionLocal
from models.session import Session as SessionModel
from models.user import User
from services import auth_service, email_tokens


def _login_tokens(client, register_user):
    tokens, _ = register_user()
    return tokens["refresh_token"]


def test_concurrent_refresh_single_winner(client, register_user):
    """Two simultaneous refreshes with the same token: exactly one may
    succeed; the loser is classified as reuse and the family is revoked.
    No silent second valid branch may exist."""
    refresh_token = _login_tokens(client, register_user)

    barrier = threading.Barrier(2)
    results: list[auth_service.AuthResult] = []
    errors: list[BaseException] = []

    def attempt():
        db = SessionLocal()
        try:
            barrier.wait(timeout=10)
            results.append(auth_service.refresh(db, refresh_token))
        except BaseException as exc:  # noqa: BLE001 — captured for assert
            errors.append(exc)
        finally:
            db.close()

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert not errors, f"refresh raised unexpectedly: {errors!r}"
    assert len(results) == 2
    oks = [r for r in results if r.ok]
    failures = [r for r in results if not r.ok]
    assert len(oks) == 1, f"expected exactly one winner: {results!r}"
    assert len(failures) == 1
    # Loser must be classified as reuse (family revoked) or, at worst,
    # invalid_grant — never a second ok.
    assert failures[0].code in ("token_reuse", "invalid_grant")

    # After the race, NO unrevoked session may remain for the user:
    # either the winner's branch was revoked by reuse detection, or —
    # if the loser was classified invalid_grant — only the winner's
    # branch stays active. Verify consistency: active sessions <= 1 and
    # if reuse fired, zero.
    db = SessionLocal()
    try:
        user = db.scalar(select(User))
        active = db.scalars(
            select(SessionModel).where(
                SessionModel.user_id == user.id,
                SessionModel.revoked_at.is_(None),
            )
        ).all()
        if failures[0].code == "token_reuse":
            assert not active, "reuse must revoke the whole family"
        else:
            assert len(active) <= 1
    finally:
        db.close()


def test_refresh_reuse_still_revokes_family_sequentially(client,
                                                        register_user):
    """Baseline: old-token replay after a completed rotation nukes all."""
    tokens, _ = register_user()
    old_refresh = tokens["refresh_token"]
    r1 = client.post("/api/v1/auth/refresh",
                     json={"refresh_token": old_refresh})
    assert r1.status_code == 200
    r2 = client.post("/api/v1/auth/refresh",
                     json={"refresh_token": old_refresh})
    assert r2.status_code == 401
    assert r2.json()["error"]["code"] == "token_reuse"
    # New token from r1 is now also dead.
    r3 = client.post("/api/v1/auth/refresh",
                     json={"refresh_token": r1.json()["refresh_token"]})
    assert r3.status_code == 401


def test_concurrent_email_token_single_use(client, register_user,
                                            db_session):
    """Two concurrent redemptions of the same reset token: exactly one
    succeeds."""
    from services.email_service import email_service, DevOutboxEmailService
    assert isinstance(email_service, DevOutboxEmailService)

    tokens, creds = register_user()
    client.post("/api/v1/auth/password-reset/request",
                json={"email": creds["email"]})
    msgs = [m for m in email_service.outbox() if m.kind == "password_reset"]
    assert msgs, "expected a reset message in the dev outbox"
    raw_token = msgs[-1].payload["token"]

    barrier = threading.Barrier(2)
    outcomes: list[bool] = []
    errors: list[BaseException] = []

    def attempt():
        db = SessionLocal()
        try:
            barrier.wait(timeout=10)
            outcomes.append(email_tokens.reset_password(
                db, raw_token, "An0therGoodPass99!"))
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            db.close()

    threads = [threading.Thread(target=attempt) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert not errors, f"reset raised unexpectedly: {errors!r}"
    assert sorted(outcomes) == [False, True], (
        f"exactly one redemption may succeed: {outcomes!r}")
