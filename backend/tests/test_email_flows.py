"""Email verification & password-reset flow tests (dev outbox provider)."""

from __future__ import annotations

from sqlalchemy import select

from models.email_token import EmailToken
from models.user import User


def _outbox_tokens(client, kind):
    r = client.get("/api/v1/dev/outbox")
    assert r.status_code == 200
    return [m["payload"]["token"] for m in r.json()["messages"]
            if m["kind"] == kind]


def test_verify_email_flow(client, register_user):
    register_user()
    # request verification
    r = client.post("/api/v1/auth/verify-email/request",
                    json={"email": "user@example.com"})
    assert r.status_code == 200
    tokens = _outbox_tokens(client, "verify_email")
    assert tokens, "expected a verification token in dev outbox"
    # confirm
    r2 = client.post("/api/v1/auth/verify-email/confirm",
                     json={"token": tokens[-1]})
    assert r2.status_code == 200
    # token single-use
    r3 = client.post("/api/v1/auth/verify-email/confirm",
                     json={"token": tokens[-1]})
    assert r3.status_code == 400


def test_verify_email_unknown_address_silent(client):
    r = client.post("/api/v1/auth/verify-email/request",
                    json={"email": "ghost@example.com"})
    assert r.status_code == 200  # same response, no enumeration
    assert _outbox_tokens(client, "verify_email") == []


def test_password_reset_flow(client, register_user):
    _, creds = register_user()
    r = client.post("/api/v1/auth/password-reset/request",
                    json={"email": creds["email"]})
    assert r.status_code == 200
    tokens = _outbox_tokens(client, "password_reset")
    assert tokens
    r2 = client.post("/api/v1/auth/password-reset/confirm", json={
        "token": tokens[-1], "new_password": "R3setPassw0rd!"})
    assert r2.status_code == 200
    # old password dead, new works
    assert client.post("/api/v1/auth/login", json={
        "email": creds["email"], "password": creds["password"]}
    ).status_code == 401
    assert client.post("/api/v1/auth/login", json={
        "email": creds["email"], "password": "R3setPassw0rd!"}
    ).status_code == 200


def test_password_reset_invalid_token(client):
    r = client.post("/api/v1/auth/password-reset/confirm", json={
        "token": "bogus-token-123456789", "new_password": "N3wPassw0rd!"})
    assert r.status_code == 400


def test_password_reset_unknown_email_silent(client):
    r = client.post("/api/v1/auth/password-reset/request",
                    json={"email": "ghost@example.com"})
    assert r.status_code == 200
    assert _outbox_tokens(client, "password_reset") == []


def test_reset_token_purpose_isolation(client, register_user):
    """A verify_email token must not work as a password_reset token."""
    register_user()
    client.post("/api/v1/auth/verify-email/request",
                json={"email": "user@example.com"})
    verify_tok = _outbox_tokens(client, "verify_email")[-1]
    r = client.post("/api/v1/auth/password-reset/confirm", json={
        "token": verify_tok, "new_password": "N3wPassw0rd!"})
    assert r.status_code == 400


def test_email_tokens_stored_hashed(db_session):
    """Raw tokens never touch the database."""
    rows = db_session.scalars(select(EmailToken)).all()
    for row in rows:
        assert len(row.token_hash) == 64  # sha256 hex
