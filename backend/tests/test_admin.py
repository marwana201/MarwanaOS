"""Phase C tests — admin identity, authorization, account management, audit."""

from __future__ import annotations

import pytest

from models.admin import Admin
from models.admin_event import AdminEvent
from models.admin_session import AdminSession
from models.session import Session as SessionModel
from models.user import AccountStatus, User
from services import admin_auth_service as aas
from services import admin_account_service as aas_acct
from sqlalchemy import select

ADMIN_EMAIL = "root@marwana.local"
ADMIN_PASSWORD = "Adm1n!Str0ngPassw0rd"


def _uid(client, tokens: dict) -> str:
    """Fetch the user id for a token pair."""
    r = client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {tokens['access_token']}"})
    assert r.status_code == 200, r.text
    return r.json()["id"]


@pytest.fixture()
def admin(db_session):
    result = aas.provision_admin(
        db_session, ADMIN_EMAIL, ADMIN_PASSWORD, "Root Owner")
    assert result.ok, result.message
    db_session.commit()
    return result.admin


@pytest.fixture()
def admin_headers(client, admin):
    r = client.post("/api/v1/admin/auth/login", json={
        "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200, r.text
    body = r.json()
    return {"Authorization": f"Bearer {body['access_token']}",
            "refresh_token": body["refresh_token"],
            "admin_id": body["admin_id"]}


# ================================================================
# Provisioning
# ================================================================

def test_provisioning_creates_admin(db_session):
    result = aas.provision_admin(db_session, "a@b.c", "Str0ng!Passw0rd")
    assert result.ok
    admin = db_session.scalar(select(Admin).where(Admin.email == "a@b.c"))
    assert admin is not None and admin.status == "active"
    assert admin.email_verified is True


def test_provisioning_refuses_second_admin_by_default(db_session, admin):
    result = aas.provision_admin(db_session, "second@b.c", "Str0ng!Passw0rd")
    assert not result.ok and result.code == "admin_exists"


def test_provisioning_additional_with_flag(db_session, admin):
    result = aas.provision_admin(db_session, "second@b.c",
                                 "Str0ng!Passw0rd", allow_additional=True)
    assert result.ok


def test_provisioning_weak_password_rejected(db_session):
    result = aas.provision_admin(db_session, "a@b.c", "weak")
    assert not result.ok and result.code == "weak_password"


# ================================================================
# Admin authentication
# ================================================================

def test_admin_login_success(client, admin):
    r = client.post("/api/v1/admin/auth/login", json={
        "email": ADMIN_EMAIL, "password": ADMIN_PASSWORD})
    assert r.status_code == 200
    body = r.json()
    assert body["access_token"] and body["refresh_token"]
    assert body["admin_id"] == admin.id
    assert body["token_type"] == "bearer"


def test_admin_login_wrong_password(client, admin):
    r = client.post("/api/v1/admin/auth/login", json={
        "email": ADMIN_EMAIL, "password": "wrong-password-xx"})
    assert r.status_code == 401


def test_admin_login_unknown_email(client, admin):
    r = client.post("/api/v1/admin/auth/login", json={
        "email": "nobody@x.y", "password": "whatever-123"})
    assert r.status_code == 401


def test_admin_login_failure_audited(client, admin, db_session):
    client.post("/api/v1/admin/auth/login", json={
        "email": ADMIN_EMAIL, "password": "bad-password-xx"})
    events = db_session.scalars(select(AdminEvent).where(
        AdminEvent.action == "admin_login_failed")).all()
    assert len(events) == 1
    assert events[0].result == "denied"
    assert "password" not in str(events[0].detail or "")


def test_admin_me(client, admin_headers):
    r = client.get("/api/v1/admin/auth/me", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == ADMIN_EMAIL
    assert body["status"] == "active"


def test_admin_refresh_rotates(client, admin_headers):
    r = client.post("/api/v1/admin/auth/refresh", json={
        "refresh_token": admin_headers["refresh_token"]})
    assert r.status_code == 200
    assert r.json()["refresh_token"] != admin_headers["refresh_token"]


def test_admin_refresh_reuse_revokes_family(client, admin_headers):
    old_refresh = admin_headers["refresh_token"]
    client.post("/api/v1/admin/auth/refresh", json={
        "refresh_token": old_refresh})
    # Reuse of the rotated token → token_reuse + all sessions revoked.
    r = client.post("/api/v1/admin/auth/refresh", json={
        "refresh_token": old_refresh})
    assert r.status_code == 401
    # All admin sessions must be revoked now — /me with old access token
    # fails because its session row was revoked.
    r2 = client.get("/api/v1/admin/auth/me", headers=admin_headers)
    assert r2.status_code == 401


def test_admin_logout(client, admin_headers):
    r = client.post("/api/v1/admin/auth/logout", headers=admin_headers)
    assert r.status_code == 200
    r2 = client.get("/api/v1/admin/auth/me", headers=admin_headers)
    assert r2.status_code == 401


def test_admin_logout_all(client, admin_headers):
    r = client.post("/api/v1/admin/auth/logout-all", headers=admin_headers)
    assert r.status_code == 200
    r2 = client.get("/api/v1/admin/auth/me", headers=admin_headers)
    assert r2.status_code == 401


def test_admin_change_password(client, admin_headers, db_session):
    r = client.post("/api/v1/admin/auth/change-password",
                    headers=admin_headers, json={
                        "current_password": ADMIN_PASSWORD,
                        "new_password": "N3w!Adm1nPassw0rd"})
    assert r.status_code == 200
    # Old sessions revoked.
    r2 = client.get("/api/v1/admin/auth/me", headers=admin_headers)
    assert r2.status_code == 401
    # New password works.
    r3 = client.post("/api/v1/admin/auth/login", json={
        "email": ADMIN_EMAIL, "password": "N3w!Adm1nPassw0rd"})
    assert r3.status_code == 200


# ================================================================
# Token separation
# ================================================================

def test_user_token_rejected_on_admin_endpoints(client, auth_headers):
    r = client.get("/api/v1/admin/accounts", headers=auth_headers["headers"])
    assert r.status_code == 401


def test_admin_token_rejected_on_user_endpoints(client, admin_headers):
    # Admin bearer must not authenticate as a normal user.
    r = client.get("/api/v1/auth/me", headers=admin_headers)
    assert r.status_code == 401


def test_anonymous_denied(client):
    for path in ("/api/v1/admin/accounts", "/api/v1/admin/stats",
                 "/api/v1/admin/audit"):
        assert client.get(path).status_code == 401, path


# ================================================================
# Account management
# ================================================================

def _make_users(client, n=3):
    ids = []
    for i in range(n):
        r = client.post("/api/v1/auth/register", json={
            "email": f"user{i}@example.com", "password": "Str0ngPassw0rd!",
            "username": f"user{i}", "display_name": f"User {i}",
            "age": 30})
        assert r.status_code == 201, r.text
        ids.append(_uid(client, r.json()))
    return ids


def test_list_accounts(client, admin_headers, register_user):
    register_user("alice@example.com", display_name="Alice")
    register_user("bob@example.com", display_name="Bob")
    r = client.get("/api/v1/admin/accounts", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2
    emails = {i["email"] for i in body["items"]}
    assert emails == {"alice@example.com", "bob@example.com"}
    # No secrets in payload.
    for item in body["items"]:
        assert "password" not in item and "hash" not in item
        assert "refresh" not in item


def test_list_accounts_search(client, admin_headers, register_user):
    register_user("alice@example.com", display_name="Alice Cooper")
    register_user("bob@example.com", display_name="Bob")
    r = client.get("/api/v1/admin/accounts",
                   params={"q": "alice"}, headers=admin_headers)
    assert r.json()["total"] == 1
    assert r.json()["items"][0]["email"] == "alice@example.com"
    r2 = client.get("/api/v1/admin/accounts",
                    params={"q": "cooper"}, headers=admin_headers)
    assert r2.json()["total"] == 1


def test_list_accounts_status_filter(client, admin_headers, register_user):
    tokens, creds = register_user("carol@example.com")
    uid = _uid(client, tokens)
    # Suspend via service directly to set up filter test.
    db = None
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        ok, code, _ = aas_acct.suspend_account(
            db, admin_headers["admin_id"], uid, "test", None, None)
        assert ok, code
        db.commit()
    finally:
        db.close()
    r = client.get("/api/v1/admin/accounts",
                   params={"status": "suspended"}, headers=admin_headers)
    assert r.json()["total"] == 1
    r2 = client.get("/api/v1/admin/accounts",
                    params={"status": "bogus"}, headers=admin_headers)
    assert r2.status_code == 422


def test_list_accounts_pagination(client, admin_headers, register_user):
    for i in range(5):
        register_user(f"p{i}@example.com")
    r = client.get("/api/v1/admin/accounts",
                   params={"limit": 2, "offset": 0}, headers=admin_headers)
    body = r.json()
    assert len(body["items"]) == 2 and body["total"] == 5
    r2 = client.get("/api/v1/admin/accounts",
                    params={"limit": 2, "offset": 4}, headers=admin_headers)
    assert len(r2.json()["items"]) == 1
    # limit is bounded server-side
    r3 = client.get("/api/v1/admin/accounts",
                    params={"limit": 9999}, headers=admin_headers)
    assert r3.status_code == 422


def test_account_detail(client, admin_headers, register_user):
    tokens, _ = register_user("dave@example.com")
    uid = _uid(client, tokens)
    r = client.get(f"/api/v1/admin/accounts/{uid}", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["email"] == "dave@example.com"
    assert "sessions" in body and "active_session_count" in body
    assert "password" not in str(body).lower()


def test_account_detail_not_found(client, admin_headers):
    r = client.get("/api/v1/admin/accounts/nonexistent",
                   headers=admin_headers)
    assert r.status_code == 404


def test_suspend_account(client, admin_headers, register_user, db_session):
    tokens, creds = register_user("erin@example.com")
    uid = _uid(client, tokens)
    # User can log in before suspension.
    assert client.post("/api/v1/auth/login", json=creds).status_code == 200

    r = client.post(f"/api/v1/admin/accounts/{uid}/suspend",
                    headers=admin_headers,
                    json={"reason": "policy violation"})
    assert r.status_code == 200
    # Login now blocked (403 account_suspended).
    r2 = client.post("/api/v1/auth/login", json=creds)
    assert r2.status_code == 403
    # Double suspend → 400-ish error code.
    r3 = client.post(f"/api/v1/admin/accounts/{uid}/suspend",
                     headers=admin_headers, json={"reason": "again"})
    assert r3.status_code == 200
    assert r3.json()["ok"] is False
    assert r3.json()["code"] == "already_suspended"
    # Audit events: one ok (first suspend) + one denied (double suspend).
    events = db_session.scalars(select(AdminEvent).where(
        AdminEvent.action == "account_suspended")).all()
    assert len(events) == 2
    ok_events = [e for e in events if e.result == "ok"]
    assert len(ok_events) == 1
    assert ok_events[0].target_id == uid
    assert ok_events[0].admin_id == admin_headers["admin_id"]
    assert ok_events[0].reason == "policy violation"


def test_suspend_missing_reason_rejected(client, admin_headers,
                                         register_user):
    tokens, _ = register_user("fred@example.com")
    uid = _uid(client, tokens)
    r = client.post(f"/api/v1/admin/accounts/{uid}/suspend",
                    headers=admin_headers, json={"reason": ""})
    assert r.status_code == 422


def test_reactivate_account(client, admin_headers, register_user):
    tokens, creds = register_user("gina@example.com")
    uid = _uid(client, tokens)
    client.post(f"/api/v1/admin/accounts/{uid}/suspend",
                headers=admin_headers, json={"reason": "abuse"})
    assert client.post("/api/v1/auth/login",
                       json=creds).status_code == 403

    # Reactivation requires explicit confirm.
    r0 = client.post(f"/api/v1/admin/accounts/{uid}/reactivate",
                     headers=admin_headers, json={})
    assert r0.status_code == 200 and r0.json()["ok"] is False
    r = client.post(f"/api/v1/admin/accounts/{uid}/reactivate",
                    headers=admin_headers, json={"confirm": True,
                                                 "reason": "appeal granted"})
    assert r.status_code == 200 and r.json()["ok"] is True
    assert client.post("/api/v1/auth/login", json=creds).status_code == 200


def test_delete_account(client, admin_headers, register_user, db_session):
    tokens, creds = register_user("henry@example.com")
    uid = _uid(client, tokens)

    # Wrong confirmation rejected.
    r0 = client.post(f"/api/v1/admin/accounts/{uid}/delete",
                     headers=admin_headers,
                     json={"reason": "user request", "confirm": "yes"})
    assert r0.json()["ok"] is False
    assert r0.json()["code"] == "confirmation_required"

    r = client.post(f"/api/v1/admin/accounts/{uid}/delete",
                    headers=admin_headers,
                    json={"reason": "user request", "confirm": "DELETE"})
    assert r.status_code == 200 and r.json()["ok"] is True

    # Cannot authenticate anymore (deleted → generic 401).
    assert client.post("/api/v1/auth/login",
                       json=creds).status_code == 401
    # Row preserved (soft delete) with status=deleted.
    user = db_session.get(User, uid)
    assert user.status == AccountStatus.DELETED.value
    assert user.deleted_at is not None
    # Deleted account excluded from... actually still listed with status.
    r2 = client.get(f"/api/v1/admin/accounts/{uid}", headers=admin_headers)
    assert r2.json()["status"] == "deleted"
    # Audit events: ok delete + denied confirmation attempt.
    events = db_session.scalars(select(AdminEvent).where(
        AdminEvent.action == "account_deleted")).all()
    ok_events = [e for e in events if e.result == "ok"]
    assert len(ok_events) == 1 and ok_events[0].target_id == uid


def test_revoke_sessions(client, admin_headers, register_user):
    tokens, creds = register_user("iris@example.com")
    uid = _uid(client, tokens)
    r = client.post(f"/api/v1/admin/accounts/{uid}/revoke-sessions",
                    headers=admin_headers, json={})
    assert r.status_code == 200
    assert r.json()["revoked_sessions"] >= 1
    # Old access token's session is revoked → /me fails.
    r2 = client.get("/api/v1/auth/me", headers={
        "Authorization": f"Bearer {tokens['access_token']}"})
    assert r2.status_code == 401
    # User can still log in again (account not suspended).
    assert client.post("/api/v1/auth/login", json=creds).status_code == 200


def test_revoke_single_session(client, admin_headers, register_user):
    tokens, _ = register_user("jack@example.com")
    uid = _uid(client, tokens)
    detail = client.get(f"/api/v1/admin/accounts/{uid}",
                        headers=admin_headers).json()
    sid = detail["sessions"][0]["id"]
    r = client.post(f"/api/v1/admin/accounts/{uid}/revoke-sessions",
                    headers=admin_headers, json={"session_id": sid})
    assert r.json()["ok"] is True


def test_stats_endpoint(client, admin_headers, register_user):
    register_user("s1@example.com")
    register_user("s2@example.com")
    r = client.get("/api/v1/admin/stats", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] == 2 and body["active"] == 2


def test_audit_endpoint(client, admin_headers, register_user):
    register_user("aud@example.com")
    client.get("/api/v1/admin/accounts", headers=admin_headers)
    r = client.get("/api/v1/admin/audit", headers=admin_headers)
    assert r.status_code == 200
    body = r.json()
    assert body["total"] >= 1
    actions = {e["action"] for e in body["items"]}
    assert "account_listed" in actions


def test_audit_not_readable_by_users(client, auth_headers):
    r = client.get("/api/v1/admin/audit", headers=auth_headers["headers"])
    assert r.status_code == 401


def test_privilege_escalation_attempts(client, admin_headers):
    """Client-supplied role/permission fields must be ignored."""
    r = client.post("/api/v1/auth/register", json={
        "email": "escalate@example.com", "password": "Str0ngPassw0rd!",
        "username": "escalateuser", "display_name": "Eve",
        "age": 30, "role": "admin", "is_admin": True,
        "status": "admin"})
    # Registration may 201 (extra fields ignored) or 422 — either way the
    # account must NOT gain admin access.
    if r.status_code == 201:
        token = r.json()["access_token"]
        r2 = client.get("/api/v1/admin/accounts",
                        headers={"Authorization": f"Bearer {token}"})
        assert r2.status_code == 401


def test_admin_endpoints_fail_closed_on_garbage_token(client):
    for tok in ("garbage", "", "eyJhbGciOiJIUzI1NiJ9.eyJzdWIiOiJhIn0.x"):
        r = client.get("/api/v1/admin/accounts",
                       headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 401


def test_no_secrets_in_admin_payloads(client, admin_headers, register_user):
    tokens, _ = register_user("secret@example.com", password="Sup3rSecret!")
    uid = _uid(client, tokens)
    for path in (f"/api/v1/admin/accounts/{uid}", "/api/v1/admin/accounts",
                 "/api/v1/admin/audit"):
        r = client.get(path, headers=admin_headers)
        text = r.text.lower()
        assert "password_hash" not in text
        assert "argon2" not in text
        assert "refresh_hash" not in text
        assert "sup3rsecret" not in text


# ================================================================
# Phase C.1 — profile fields & administrative profile editing
# ================================================================

def test_admin_search_by_username(client, admin_headers, register_user):
    register_user("findme@example.com", username="FindMe_User")
    register_user("other3@example.com", username="someoneelse")
    r = client.get("/api/v1/admin/accounts",
                   params={"q": "findme_user"}, headers=admin_headers)
    body = r.json()
    assert body["total"] == 1
    assert body["items"][0]["username"] == "findme_user"
    # case-insensitive search on the normalized column
    r2 = client.get("/api/v1/admin/accounts",
                    params={"q": "FINDME"}, headers=admin_headers)
    assert r2.json()["total"] == 1


def test_admin_detail_shows_profile_fields(client, admin_headers,
                                           register_user):
    tokens, _ = register_user("prof@example.com", username="prof_user",
                              display_name="Prof", age=44)
    uid = _uid(client, tokens)
    r = client.get(f"/api/v1/admin/accounts/{uid}", headers=admin_headers)
    body = r.json()
    assert body["username"] == "prof_user"
    assert body["age"] == 44
    assert body["profile_completed"] is True
    assert "age_confirmed_at" in body
    assert "pending_email" in body


def test_admin_update_profile(client, admin_headers, register_user):
    tokens, _ = register_user("fixme@example.com", username="fixme_user",
                              age=30)
    uid = _uid(client, tokens)
    r = client.post(f"/api/v1/admin/accounts/{uid}/profile",
                    headers=admin_headers,
                    json={"username": "fixed_user", "age": 45,
                          "display_name": "Fixed Name"})
    assert r.status_code == 200, r.text
    detail = client.get(f"/api/v1/admin/accounts/{uid}",
                        headers=admin_headers).json()
    assert detail["username"] == "fixed_user"
    assert detail["age"] == 45
    assert detail["display_name"] == "Fixed Name"
    # Audit event recorded with admin identity, no secrets.
    audit = client.get("/api/v1/admin/audit", headers=admin_headers).json()
    evt = next(e for e in audit["items"]
               if e["action"] == "account_profile_updated")
    assert evt["admin_id"] == admin_headers["admin_id"]
    assert "password" not in str(evt).lower()


def test_admin_update_profile_username_conflict(client, admin_headers,
                                                register_user):
    register_user("a1@example.com", username="first_name")
    tokens, _ = register_user("a2@example.com", username="second_name")
    uid = _uid(client, tokens)
    r = client.post(f"/api/v1/admin/accounts/{uid}/profile",
                    headers=admin_headers,
                    json={"username": "FIRST_NAME"})
    # Admin action endpoints return 200 + ok/code envelope.
    assert r.status_code == 200
    assert r.json()["ok"] is False
    assert r.json()["code"] == "username_taken"


def test_admin_update_profile_validation(client, admin_headers,
                                         register_user):
    tokens, _ = register_user("val@example.com")
    uid = _uid(client, tokens)
    for body, code in [
        ({"username": "admin"}, "invalid_username"),
        ({"username": "ab"}, "invalid_username"),
        ({"age": 0}, None),          # pydantic ge=1 -> 422
        ({"age": 121}, None),
        ({"display_name": ""}, None),
    ]:
        r = client.post(f"/api/v1/admin/accounts/{uid}/profile",
                        headers=admin_headers, json=body)
        if code:
            # Service-level rejection inside the ok/code envelope.
            assert r.status_code == 200, (body, r.text)
            assert r.json()["ok"] is False
            assert r.json()["code"] == code
        else:
            assert r.status_code == 422, (body, r.text)


def test_admin_profile_endpoint_requires_admin(client, register_user,
                                               auth_headers):
    tokens, _ = register_user("who@example.com")
    uid = _uid(client, tokens)
    # user token must not reach admin endpoints
    r = client.post(f"/api/v1/admin/accounts/{uid}/profile",
                    headers=auth_headers["headers"],
                    json={"age": 50})
    assert r.status_code == 401
    # unauthenticated too
    r2 = client.post(f"/api/v1/admin/accounts/{uid}/profile",
                     json={"age": 50})
    assert r2.status_code == 401


def test_admin_profile_update_incomplete_legacy(client, admin_headers,
                                                register_user, db_session):
    """Admin can complete a legacy account's missing profile."""
    tokens, _ = register_user("legacy@example.com")
    uid = _uid(client, tokens)
    user = db_session.scalar(select(User).where(User.id == uid))
    user.username = None
    user.age = None
    user.profile_completed = False
    db_session.commit()
    r = client.post(f"/api/v1/admin/accounts/{uid}/profile",
                    headers=admin_headers,
                    json={"username": "legacy_done", "age": 60})
    assert r.status_code == 200, r.text
    db_session.expire_all()
    assert user.profile_completed is True
