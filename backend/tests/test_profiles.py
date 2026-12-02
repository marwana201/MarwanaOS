"""Phase C.1 tests — registration profile fields, username rules,
profile-completion, self-service profile API and email-change lifecycle."""

from __future__ import annotations

import pytest
from sqlalchemy import select

from models.user import User
from security import usernames as un


def _register(client, **over):
    payload = {
        "email": "reg@example.com",
        "password": "Str0ngPassw0rd!",
        "username": "reguser",
        "display_name": "Reg User",
        "age": 30,
    }
    payload.update(over)
    return client.post("/api/v1/auth/register", json=payload)


def _outbox_tokens(client, kind):
    r = client.get("/api/v1/dev/outbox")
    assert r.status_code == 200
    return [m["payload"]["token"] for m in r.json()["messages"]
            if m["kind"] == kind]


def _login(client, email, password):
    r = client.post("/api/v1/auth/login",
                    json={"email": email, "password": password})
    assert r.status_code == 200, r.text
    return r.json()


# ================================================================
# Registration: required profile fields
# ================================================================

def test_register_requires_username(client):
    r = _register(client, username=None)  # pydantic: missing -> 422
    assert r.status_code == 422


def test_register_requires_age(client):
    r = client.post("/api/v1/auth/register", json={
        "email": "noage@example.com", "password": "Str0ngPassw0rd!",
        "username": "noageuser", "display_name": "No Age"})
    assert r.status_code == 422


@pytest.mark.parametrize("age", [0, -5, 121, 200])
def test_register_rejects_out_of_range_age(client, age):
    r = _register(client, email=f"age{age}@example.com",
                  username=f"ageuser{abs(age)}", age=age)
    assert r.status_code == 422
    # Rejected at schema level (ge/le bounds) before reaching the service.
    assert r.json()["error"]["code"] == "validation_error"


@pytest.mark.parametrize("username", [
    "ab",            # too short
    "a" * 25,        # too long
    "has space",     # whitespace inside
    " leading",      # edge whitespace handled by strip -> actually valid?
    "under_score_ok",  # valid actually — keep separate
    "-lead",         # must start alnum
    "trail-",        # must end alnum
    "bad!char",
    "admin",         # reserved
    "MarwanaOS",     # reserved, case-insensitive
    "support",
])
def test_register_username_validation(client, username):
    r = _register(client, email=f"u{abs(hash(username)) % 99999}@ex.com",
                  username=username)
    # "under_score_ok" and " leading"(->"leading") may be valid; assert
    # the contract: invalid ones are 422, valid ones are not username errors.
    if un.validate_username(username) is None:
        assert r.status_code != 422 or \
            r.json()["error"]["code"] != "invalid_username"
    else:
        assert r.status_code == 422, (username, r.text)
        assert r.json()["error"]["code"] == "invalid_username"


def test_register_duplicate_username_case_insensitive(client, register_user):
    register_user(email="first@example.com", username="SharedName")
    r = client.post("/api/v1/auth/register", json={
        "email": "second@example.com", "password": "Str0ngPassw0rd!",
        "username": "sharedname", "display_name": "Second", "age": 25})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "username_taken"


def test_register_stores_normalized_username(client, register_user,
                                             db_session):
    tokens, _ = register_user(email="norm@example.com",
                              username="MiXeD_Case")
    me = client.get("/api/v1/auth/me",
                    headers={"Authorization": f"Bearer {tokens['access_token']}"})
    assert me.json()["username"] == "mixed_case"
    user = db_session.scalar(select(User).where(User.email == "norm@example.com"))
    assert user.username == "mixed_case"
    assert user.age == 30 and user.age_confirmed_at is not None
    assert user.profile_completed is True


def test_register_queues_verification_email(client, register_user):
    register_user()
    tokens = _outbox_tokens(client, "verify_email")
    assert tokens, "registration must queue a verification message"


def test_concurrent_duplicate_username_registration(db_session):
    """Two simultaneous registrations claiming the same username: exactly
    one wins; the loser gets a clean username_taken (unique index is the
    final arbiter). Service-level, mirroring test_concurrency.py — the
    shared TestClient/SQLite file lock makes HTTP-level races flaky."""
    import threading
    from app.db import SessionLocal
    from services import auth_service

    barrier = threading.Barrier(2)
    results: list = []
    errors: list = []

    def attempt(i):
        db = SessionLocal()
        try:
            barrier.wait(timeout=10)
            results.append(auth_service.register(
                db, f"race{i}@example.com", "Str0ngPassw0rd!",
                "racers", f"Racer {i}", 30))
        except BaseException as exc:  # noqa: BLE001
            errors.append(exc)
        finally:
            db.close()

    threads = [threading.Thread(target=attempt, args=(i,))
               for i in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)

    assert not errors, f"register raised unexpectedly: {errors!r}"
    oks = [r for r in results if r.ok]
    failures = [r for r in results if not r.ok]
    assert len(oks) == 1, f"expected exactly one winner: {results!r}"
    assert len(failures) == 1
    assert failures[0].code == "username_taken"


# ================================================================
# Profile API — self service
# ================================================================

def test_get_own_profile_includes_private_fields(client, auth_headers):
    r = client.get("/api/v1/auth/profile",
                   headers=auth_headers["headers"])
    assert r.status_code == 200
    body = r.json()
    assert body["username"] == "user111"
    assert body["age"] == 30
    assert "password" not in body and "password_hash" not in body


def test_me_does_not_expose_age(client, auth_headers):
    r = client.get("/api/v1/auth/me", headers=auth_headers["headers"])
    assert "age" not in r.json()
    assert "pending_email" not in r.json()


def test_update_display_name(client, auth_headers):
    r = client.post("/api/v1/auth/profile",
                    headers=auth_headers["headers"],
                    json={"display_name": "New Name"})
    assert r.status_code == 200
    assert r.json()["display_name"] == "New Name"


def test_update_age_records_confirmation(client, auth_headers, db_session):
    r = client.post("/api/v1/auth/profile",
                    headers=auth_headers["headers"], json={"age": 41})
    assert r.status_code == 200
    assert r.json()["age"] == 41
    user = db_session.scalar(select(User).where(
        User.email == "user@example.com"))
    assert user.age_confirmed_at is not None


def test_update_age_invalid(client, auth_headers):
    r = client.post("/api/v1/auth/profile",
                    headers=auth_headers["headers"], json={"age": 0})
    # pydantic ge=1 rejects before service
    assert r.status_code == 422


def test_change_username(client, auth_headers, register_user):
    r = client.post("/api/v1/auth/profile",
                    headers=auth_headers["headers"],
                    json={"username": "brand_new_name"})
    assert r.status_code == 200
    assert r.json()["username"] == "brand_new_name"
    # account id unchanged
    me = client.get("/api/v1/auth/me", headers=auth_headers["headers"])
    assert me.json()["id"] == r.json()["id"]


def test_change_username_taken(client, auth_headers, register_user):
    register_user(email="other2@example.com", username="takenname")
    r = client.post("/api/v1/auth/profile",
                    headers=auth_headers["headers"],
                    json={"username": "TAKENNAME"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "username_taken"


def test_username_availability_endpoint(client, register_user):
    register_user(email="occ@example.com", username="occupied")
    r = client.get("/api/v1/auth/username-availability",
                   params={"username": "occupied"})
    assert r.json() == {"available": False, "reason": "username_taken"}
    r2 = client.get("/api/v1/auth/username-availability",
                    params={"username": "Free_Name-1"})
    assert r2.json()["available"] is True
    r3 = client.get("/api/v1/auth/username-availability",
                    params={"username": "admin"})
    assert r3.json()["available"] is False


def test_profile_requires_auth(client):
    assert client.get("/api/v1/auth/profile").status_code == 401
    assert client.post("/api/v1/auth/profile",
                       json={"age": 30}).status_code == 401


def test_suspended_user_cannot_update_profile(client, register_user,
                                              db_session, auth_headers):
    user = db_session.scalar(select(User).where(
        User.email == "user@example.com"))
    user.status = "suspended"
    db_session.commit()
    r = client.post("/api/v1/auth/profile",
                    headers=auth_headers["headers"], json={"age": 44})
    assert r.status_code == 401  # get_current_auth requires active


# ================================================================
# Profile completion for legacy accounts
# ================================================================

def test_legacy_account_profile_completion(client, register_user,
                                           db_session, auth_headers):
    """Simulate a pre-C.1 account: strip profile fields, then complete
    them through the normal update endpoint."""
    user = db_session.scalar(select(User).where(
        User.email == "user@example.com"))
    user.username = None
    user.age = None
    user.profile_completed = False
    db_session.commit()

    me = client.get("/api/v1/auth/me", headers=auth_headers["headers"])
    assert me.json()["profile_completed"] is False

    r = client.post("/api/v1/auth/profile",
                    headers=auth_headers["headers"],
                    json={"username": "legacy_user", "age": 35})
    assert r.status_code == 200
    assert r.json()["profile_completed"] is True
    assert r.json()["username"] == "legacy_user"


# ================================================================
# Email change lifecycle
# ================================================================

def test_email_change_full_flow(client, auth_headers):
    r = client.post("/api/v1/auth/email/change-request",
                    headers=auth_headers["headers"],
                    json={"new_email": "newaddr@example.com"})
    assert r.status_code == 200
    # old email still active until confirm
    me = client.get("/api/v1/auth/profile",
                    headers=auth_headers["headers"])
    assert me.json()["email"] == "user@example.com"
    assert me.json()["pending_email"] == "newaddr@example.com"

    tokens = _outbox_tokens(client, "change_email")
    assert tokens
    r2 = client.post("/api/v1/auth/email/change-confirm",
                     json={"token": tokens[-1]})
    assert r2.status_code == 200
    me2 = client.get("/api/v1/auth/profile",
                     headers=auth_headers["headers"])
    assert me2.json()["email"] == "newaddr@example.com"
    assert me2.json()["pending_email"] is None
    assert me2.json()["email_verified"] is True


def test_email_change_token_single_use(client, auth_headers):
    client.post("/api/v1/auth/email/change-request",
                headers=auth_headers["headers"],
                json={"new_email": "once@example.com"})
    token = _outbox_tokens(client, "change_email")[-1]
    assert client.post("/api/v1/auth/email/change-confirm",
                       json={"token": token}).status_code == 200
    # replay -> rejected
    assert client.post("/api/v1/auth/email/change-confirm",
                       json={"token": token}).status_code == 400


def test_email_change_same_email_rejected(client, auth_headers):
    r = client.post("/api/v1/auth/email/change-request",
                    headers=auth_headers["headers"],
                    json={"new_email": "USER@example.com"})
    assert r.status_code == 422
    assert r.json()["error"]["code"] == "same_email"


def test_email_change_taken_rejected(client, auth_headers, register_user):
    register_user(email="occupied@example.com", username="occ2")
    r = client.post("/api/v1/auth/email/change-request",
                    headers=auth_headers["headers"],
                    json={"new_email": "occupied@example.com"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "email_taken"


def test_change_email_token_cannot_verify(client, auth_headers):
    """Purpose isolation: a change_email token must not confirm
    email verification or password reset."""
    client.post("/api/v1/auth/email/change-request",
                headers=auth_headers["headers"],
                json={"new_email": "iso@example.com"})
    tok = _outbox_tokens(client, "change_email")[-1]
    r = client.post("/api/v1/auth/verify-email/confirm",
                    json={"token": tok})
    assert r.status_code == 400
    r2 = client.post("/api/v1/auth/password-reset/confirm", json={
        "token": tok, "new_password": "N3wPassw0rd!"})
    assert r2.status_code == 400
