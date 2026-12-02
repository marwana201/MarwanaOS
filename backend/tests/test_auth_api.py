"""Authentication API tests - register, login, refresh, sessions, password."""

from __future__ import annotations

import jwt
import pytest

from app.config import get_settings


def test_health_and_ready(client):
    assert client.get("/api/v1/health").json()["status"] == "ok"
    assert client.get("/api/v1/ready").json()["status"] == "ready"


def test_register_disabled_by_default(client, db_session):
    get_settings().registration_enabled = False
    try:
        r = client.post("/api/v1/auth/register", json={
            "email": "x@example.com", "password": "Str0ngPassw0rd!",
            "username": "xuser", "display_name": "X", "age": 25})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "registration_disabled"
    finally:
        get_settings().registration_enabled = True


def test_register_success(client, register_user):
    tokens, _ = register_user()
    assert tokens["access_token"]
    assert tokens["refresh_token"]
    assert tokens["token_type"] == "bearer"


def test_register_duplicate_email(client, register_user):
    register_user(email="dup@example.com")
    r = client.post("/api/v1/auth/register", json={
        "email": "DUP@example.com", "password": "An0therPassw0rd!",
        "username": "dupother", "display_name": "Dup", "age": 25})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "email_taken"


def test_register_weak_password(client):
    r = client.post("/api/v1/auth/register", json={
        "email": "weak@example.com", "password": "short",
        "username": "weakuser", "display_name": "Weak", "age": 25})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "weak_password"


def test_register_invalid_email(client):
    r = client.post("/api/v1/auth/register", json={
        "email": "not-an-email", "password": "Str0ngPassw0rd!",
        "username": "baduser", "display_name": "Bad", "age": 25})
    assert r.status_code == 422


def test_login_success(client, register_user):
    _, creds = register_user()
    r = client.post("/api/v1/auth/login", json=creds)
    assert r.status_code == 200
    assert r.json()["access_token"]


def test_login_wrong_password_generic(client, register_user):
    _, creds = register_user()
    r = client.post("/api/v1/auth/login", json={
        "email": creds["email"], "password": "Wr0ngPassw0rd!"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"


def test_login_unknown_email_same_error(client, register_user):
    register_user()
    r = client.post("/api/v1/auth/login", json={
        "email": "ghost@example.com", "password": "Wr0ngPassw0rd!"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "invalid_credentials"
    assert r.json()["error"]["message"] == "Invalid email or password."


def test_login_email_normalization(client, register_user):
    _, creds = register_user(email="Case@Test.com")
    r = client.post("/api/v1/auth/login", json={
        "email": "  case@test.com ", "password": creds["password"]})
    assert r.status_code == 200


def test_suspended_account_cannot_login(client, register_user, db_session):
    from models.user import User
    from sqlalchemy import select
    _, creds = register_user()
    user = db_session.scalar(select(User).where(User.email == creds["email"]))
    user.status = "suspended"
    db_session.commit()
    r = client.post("/api/v1/auth/login", json=creds)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "account_suspended"


def test_me_requires_auth(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_me_returns_profile(client, auth_headers):
    r = client.get("/api/v1/auth/me", headers=auth_headers["headers"])
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == "user@example.com"
    assert body["status"] == "active"
    assert "password" not in body


def test_expired_access_token_rejected(client, auth_headers):
    settings = get_settings()
    claims = jwt.decode(auth_headers["access_token"], settings.jwt_secret,
                        algorithms=[settings.jwt_algorithm])
    claims["exp"] = claims["iat"] - 10
    bad = jwt.encode(claims, settings.jwt_secret, algorithm=settings.jwt_algorithm)
    r = client.get("/api/v1/auth/me",
                   headers={"Authorization": f"Bearer {bad}"})
    assert r.status_code == 401


def test_garbage_token_rejected(client):
    r = client.get("/api/v1/auth/me",
                   headers={"Authorization": "Bearer not-a-jwt"})
    assert r.status_code == 401


# ---------------- refresh / rotation / reuse ----------------

def test_refresh_rotates_tokens(client, auth_headers):
    r = client.post("/api/v1/auth/refresh",
                    json={"refresh_token": auth_headers["refresh_token"]})
    assert r.status_code == 200
    new = r.json()
    assert new["refresh_token"] != auth_headers["refresh_token"]
    assert new["access_token"] != auth_headers["access_token"]


def test_refresh_reuse_revokes_all_sessions(client, auth_headers):
    rt = auth_headers["refresh_token"]
    r1 = client.post("/api/v1/auth/refresh", json={"refresh_token": rt})
    assert r1.status_code == 200
    # Replay the OLD (rotated) token -> reuse detection
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": rt})
    assert r2.status_code == 401
    assert r2.json()["error"]["code"] == "token_reuse"
    # Even the NEW refresh token is now dead (whole family revoked)
    r3 = client.post("/api/v1/auth/refresh",
                     json={"refresh_token": r1.json()["refresh_token"]})
    assert r3.status_code == 401


def test_invalid_refresh_token(client):
    r = client.post("/api/v1/auth/refresh",
                    json={"refresh_token": "bogus-token-value-123456"})
    assert r.status_code == 401


# ---------------- logout / sessions ----------------

def test_logout_revokes_session(client, auth_headers):
    r = client.post("/api/v1/auth/logout", headers=auth_headers["headers"])
    assert r.status_code == 200
    # Access token now dead (session revoked)
    r2 = client.get("/api/v1/auth/me", headers=auth_headers["headers"])
    assert r2.status_code == 401


def test_logout_all_revokes_everything(client, auth_headers):
    # second session
    r = client.post("/api/v1/auth/login", json={
        "email": "user@example.com", "password": "Str0ngPassw0rd!"})
    other_at = r.json()["access_token"]
    r2 = client.post("/api/v1/auth/logout-all", headers=auth_headers["headers"])
    assert r2.status_code == 200
    for at in (auth_headers["access_token"], other_at):
        rr = client.get("/api/v1/auth/me",
                        headers={"Authorization": f"Bearer {at}"})
        assert rr.status_code == 401


def test_list_sessions(client, auth_headers):
    r = client.get("/api/v1/auth/sessions", headers=auth_headers["headers"])
    assert r.status_code == 200
    sessions = r.json()
    assert len(sessions) >= 1
    assert any(s["current"] for s in sessions)
    for s in sessions:
        assert "refresh" not in s  # no token material exposed


def test_revoke_other_session(client, auth_headers):
    r = client.post("/api/v1/auth/login", json={
        "email": "user@example.com", "password": "Str0ngPassw0rd!"})
    other = r.json()
    sessions = client.get("/api/v1/auth/sessions",
                          headers=auth_headers["headers"]).json()
    target = next(s for s in sessions if not s["current"])
    rr = client.delete(f"/api/v1/auth/sessions/{target['id']}",
                       headers=auth_headers["headers"])
    assert rr.status_code == 200
    # revoked session's access token dead
    dead = client.get("/api/v1/auth/me",
                      headers={"Authorization": f"Bearer {other['access_token']}"})
    assert dead.status_code == 401


def test_cannot_revoke_foreign_session(client, auth_headers, register_user):
    register_user(email="other@example.com", password="An0therPass99!")
    r = client.post("/api/v1/auth/login", json={
        "email": "other@example.com", "password": "An0therPass99!"})
    other_at = r.json()["access_token"]
    other_sessions = client.get(
        "/api/v1/auth/sessions",
        headers={"Authorization": f"Bearer {other_at}"}).json()
    foreign_id = other_sessions[0]["id"]
    # try to delete it with OUR token -> 404 (no enumeration)
    rr = client.delete(f"/api/v1/auth/sessions/{foreign_id}",
                       headers=auth_headers["headers"])
    assert rr.status_code == 404
    # and it still works
    assert client.get("/api/v1/auth/me",
                      headers={"Authorization": f"Bearer {other_at}"}
                      ).status_code == 200


# ---------------- password change ----------------

def test_change_password_flow(client, auth_headers):
    r = client.post("/api/v1/auth/password",
                    headers=auth_headers["headers"], json={
                        "current_password": "Str0ngPassw0rd!",
                        "new_password": "N3wStr0ngPass!"})
    assert r.status_code == 200
    # all sessions revoked -> must re-login
    assert client.get("/api/v1/auth/me",
                      headers=auth_headers["headers"]).status_code == 401
    r2 = client.post("/api/v1/auth/login", json={
        "email": "user@example.com", "password": "N3wStr0ngPass!"})
    assert r2.status_code == 200
    # old password dead
    r3 = client.post("/api/v1/auth/login", json={
        "email": "user@example.com", "password": "Str0ngPassw0rd!"})
    assert r3.status_code == 401


def test_change_password_wrong_current(client, auth_headers):
    r = client.post("/api/v1/auth/password",
                    headers=auth_headers["headers"], json={
                        "current_password": "Wr0ngCurrent1!",
                        "new_password": "N3wStr0ngPass!"})
    assert r.status_code == 401


def test_change_password_weak_new(client, auth_headers):
    r = client.post("/api/v1/auth/password",
                    headers=auth_headers["headers"], json={
                        "current_password": "Str0ngPassw0rd!",
                        "new_password": "short"})
    assert r.status_code == 422


# ---------------- rate limiting ----------------

def test_login_rate_limit(client, register_user):
    register_user()
    codes = []
    for _ in range(7):
        r = client.post("/api/v1/auth/login", json={
            "email": "user@example.com", "password": "Wr0ngPassw0rd!"})
        codes.append(r.status_code)
    assert 429 in codes
    limited = client.post("/api/v1/auth/login", json={
        "email": "user@example.com", "password": "Wr0ngPassw0rd!"})
    assert limited.status_code == 429
    assert limited.json()["error"]["code"] == "rate_limited"


# ---------------- input validation ----------------

def test_register_missing_fields(client):
    r = client.post("/api/v1/auth/register", json={"email": "a@b.com"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "validation_error"


def test_error_envelope_shape(client):
    r = client.post("/api/v1/auth/login", json={
        "email": "nobody@example.com", "password": "x" * 20})
    body = r.json()
    assert "error" in body
    assert set(body["error"]) >= {"code", "message"}
