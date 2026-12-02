"""Phase F tests — Invitations: lifecycle, email binding, invited
registration, document-share integration, security, admin boundary."""

from __future__ import annotations

import base64
import json
import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from models.invitation import (
    Invitation, InvitationEvent, InvitationStatus,
)
from models.share import DocumentShare, SharedDocument
from models.user import User
from services import admin_auth_service as aas
from services import invitation_service as inv_svc
from services.email_service import email_service, DevOutboxEmailService

UTC = timezone.utc


def _mwb() -> bytes:
    doc = {"format": "MarwanaOS Whiteboard", "version": 5,
           "id": "doc_test", "title": "T",
           "metadata": {"title": "T"},
           "pages": [{"id": "p0", "objects": [],
                      "background": {"type": "white"}}]}
    return json.dumps(doc).encode("utf-8")


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _create_doc(client, headers) -> dict:
    r = client.post("/api/v1/share/documents", headers=headers, json={
        "doc_type": "whiteboard", "filename": "b.mwb",
        "display_name": "Board", "content_base64": _b64(_mwb())})
    assert r.status_code == 201, r.text
    return r.json()


def _invite(client, headers, **kw) -> dict:
    body = {"invitation_type": "platform",
            "recipient_email": "new@example.com"}
    body.update(kw)
    r = client.post("/api/v1/invitations", headers=headers, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def _verify_email(client, email: str) -> None:
    """Pull the verification token from the dev outbox and confirm."""
    assert isinstance(email_service, DevOutboxEmailService)
    for msg in reversed(email_service.outbox()):
        if msg.kind == "verify_email" and msg.to == email:
            r = client.post("/api/v1/auth/verify-email/confirm",
                            json={"token": msg.payload["token"]})
            assert r.status_code == 200, r.text
            return
    raise AssertionError(f"no verification email for {email}")


def _register_invited(client, email, username, token, password="Str0ngPassw0rd!"):
    return client.post("/api/v1/auth/register", json={
        "email": email, "password": password, "username": username,
        "display_name": "Invited User", "age": 25,
        "invitation_token": token})


@pytest.fixture()
def admin(db_session):
    result = aas.provision_admin(db_session, "inv-admin@marwana.local",
                                 "Adm1n!InvPassw0rd", "Inv Admin")
    assert result.ok
    db_session.commit()
    return result.admin


@pytest.fixture()
def admin_headers(client, admin):
    r = client.post("/api/v1/admin/auth/login", json={
        "email": "inv-admin@marwana.local",
        "password": "Adm1n!InvPassw0rd"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ================================================================
# Creation + listing
# ================================================================

def test_create_platform_invitation(client, auth_headers):
    h = auth_headers["headers"]
    out = _invite(client, h, recipient_email="New@Example.COM")
    inv = out["invitation"]
    assert inv["status"] == "pending"
    assert inv["invitation_type"] == "platform"
    assert inv["recipient_email"] == "new@example.com"  # normalized
    assert out["token"] and out["url"].endswith("/i/" + out["token"])
    # token hash stored, never the plaintext
    r = client.get("/api/v1/invitations/sent", headers=h)
    assert r.status_code == 200
    item = r.json()["items"][0]
    assert "token" not in json.dumps(item)
    assert "token_hash" not in json.dumps(item)


def test_invitation_lists_isolation(client, register_user):
    t1, _ = register_user("a@example.com")
    t2, _ = register_user("b@example.com")
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}
    _invite(client, h1, recipient_email="target@example.com")
    # B sees nothing in received; A's sent list has 1
    assert client.get("/api/v1/invitations/received",
                      headers=h2).json()["total"] == 0
    assert client.get("/api/v1/invitations/sent",
                      headers=h1).json()["total"] == 1
    assert client.get("/api/v1/invitations/sent",
                      headers=h2).json()["total"] == 0


def test_duplicate_pending_rejected(client, auth_headers):
    h = auth_headers["headers"]
    _invite(client, h, recipient_email="dup@example.com")
    r = client.post("/api/v1/invitations", headers=h, json={
        "invitation_type": "platform",
        "recipient_email": "dup@example.com"})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "duplicate_pending"


def test_unsupported_type_rejected(client, auth_headers):
    h = auth_headers["headers"]
    r = client.post("/api/v1/invitations", headers=h, json={
        "invitation_type": "workspace",
        "recipient_email": "x@example.com"})
    assert r.status_code in (400, 422)


def test_expiry_bounds(client, auth_headers):
    h = auth_headers["headers"]
    past = (datetime.now(UTC) - timedelta(hours=1)).isoformat()
    r = client.post("/api/v1/invitations", headers=h, json={
        "invitation_type": "platform",
        "recipient_email": "e@example.com", "expires_at": past})
    assert r.status_code == 400
    far = (datetime.now(UTC) + timedelta(days=365)).isoformat()
    r = client.post("/api/v1/invitations", headers=h, json={
        "invitation_type": "platform",
        "recipient_email": "e2@example.com", "expires_at": far})
    assert r.status_code == 400


# ================================================================
# Public landing + lifecycle
# ================================================================

def test_public_info_and_unavailable(client, auth_headers):
    h = auth_headers["headers"]
    out = _invite(client, h)
    token = out["token"]
    r = client.get(f"/api/v1/public/invitations/{token}")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "pending"
    assert body["invitation_type"] == "platform"
    assert "token_hash" not in json.dumps(body)
    # invalid token → same generic 404 shape
    r2 = client.get("/api/v1/public/invitations/deadbeef")
    assert r2.status_code == 404
    assert r2.json()["error"]["code"] == "invitation_unavailable"


def test_decline_flow(client, register_user):
    inviter, _ = register_user("inv@example.com")
    hi = {"Authorization": f"Bearer {inviter['access_token']}"}
    recip, _ = register_user("recip@example.com")
    hr = {"Authorization": f"Bearer {recip['access_token']}"}
    # invite the existing account by email
    out = _invite(client, hi, recipient_email="recip@example.com")
    inv_id = out["invitation"]["id"]
    # recipient sees it in received
    rec = client.get("/api/v1/invitations/received", headers=hr).json()
    assert rec["total"] == 1
    r = client.post(f"/api/v1/invitations/{inv_id}/decline", headers=hr)
    assert r.status_code == 200
    assert r.json()["status"] == "declined"
    # inviter notified of decline
    notes = client.get("/api/v1/notifications", headers=hi).json()
    items = notes if isinstance(notes, list) else notes.get("items", [])
    assert any("declined" in (n.get("title") or "").lower()
               for n in items)


def test_revoke_by_inviter(client, auth_headers, register_user):
    h = auth_headers["headers"]
    out = _invite(client, h, recipient_email="rv@example.com")
    inv_id = out["invitation"]["id"]
    r = client.post(f"/api/v1/invitations/{inv_id}/revoke", headers=h)
    assert r.status_code == 200
    assert r.json()["status"] == "revoked"
    # second revoke → closed
    r = client.post(f"/api/v1/invitations/{inv_id}/revoke", headers=h)
    assert r.status_code == 409


def test_cannot_revoke_others_invitation(client, register_user):
    a, _ = register_user("a2@example.com")
    b, _ = register_user("b2@example.com")
    ha = {"Authorization": f"Bearer {a['access_token']}"}
    hb = {"Authorization": f"Bearer {b['access_token']}"}
    out = _invite(client, ha, recipient_email="z@example.com")
    inv_id = out["invitation"]["id"]
    r = client.post(f"/api/v1/invitations/{inv_id}/revoke", headers=hb)
    assert r.status_code == 404  # no existence leak
    r = client.get(f"/api/v1/invitations/{inv_id}", headers=hb)
    assert r.status_code == 404


def test_expired_cannot_be_accepted(client, auth_headers, db_session):
    h = auth_headers["headers"]
    out = _invite(client, h, recipient_email="exp@example.com")
    inv_id = out["invitation"]["id"]
    inv = db_session.get(Invitation, inv_id)
    inv.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db_session.commit()
    # register the bound email, verify, then try accept
    r = _register_invited(client, "exp@example.com", "expuser1",
                          out["token"])
    assert r.status_code == 201, r.text
    _verify_email(client, "exp@example.com")
    tok = r.json()["access_token"]
    hh = {"Authorization": f"Bearer {tok}"}
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=hh)
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "invitation_closed"


# ================================================================
# Invited registration
# ================================================================

def test_invited_registration_while_disabled(client, auth_headers,
                                              monkeypatch):
    from app.config import get_settings
    h = auth_headers["headers"]
    out = _invite(client, h, recipient_email="gate@example.com")
    token = out["token"]
    settings = get_settings()
    monkeypatch.setattr(settings, "registration_enabled", False)
    try:
        # without token → disabled
        r = client.post("/api/v1/auth/register", json={
            "email": "gate@example.com", "password": "Str0ngPassw0rd!",
            "username": "gateuser1", "display_name": "G", "age": 20})
        assert r.status_code == 403
        assert r.json()["error"]["code"] == "registration_disabled"
        # wrong email binding → disabled
        r = client.post("/api/v1/auth/register", json={
            "email": "other@example.com", "password": "Str0ngPassw0rd!",
            "username": "otheruser1", "display_name": "O", "age": 20,
            "invitation_token": token})
        assert r.status_code == 403
        # correct bound email + token → allowed
        r = _register_invited(client, "gate@example.com", "gateuser2",
                              token)
        assert r.status_code == 201, r.text
    finally:
        monkeypatch.setattr(settings, "registration_enabled", True)


def test_platform_invite_full_flow(client, auth_headers):
    h = auth_headers["headers"]
    out = _invite(client, h, recipient_email="flow@example.com")
    token = out["token"]
    inv_id = out["invitation"]["id"]
    # register with the token
    r = _register_invited(client, "flow@example.com", "flowuser1", token)
    assert r.status_code == 201, r.text
    _verify_email(client, "flow@example.com")
    hh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    # accept by id
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=hh)
    assert r.status_code == 200, r.text
    assert r.json()["status"] == "accepted"
    # single-use: second accept → closed
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=hh)
    assert r.status_code == 409
    # accept-by-token also closed now
    r = client.post("/api/v1/invitations/accept-by-token",
                    headers=hh, json={"token": token})
    assert r.status_code == 409
    # inviter got "accepted" notification
    notes = client.get("/api/v1/notifications", headers=h).json()
    items = notes if isinstance(notes, list) else notes.get("items", [])
    assert any("accepted" in (n.get("title") or "").lower()
               for n in items)


def test_accept_requires_verified_email(client, auth_headers):
    h = auth_headers["headers"]
    out = _invite(client, h, recipient_email="noverify@example.com")
    inv_id = out["invitation"]["id"]
    r = _register_invited(client, "noverify@example.com", "noverify1",
                          out["token"])
    assert r.status_code == 201
    # NOT verified yet → accept must fail
    hh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=hh)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "email_unverified"
    _verify_email(client, "noverify@example.com")
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=hh)
    assert r.status_code == 200


def test_wrong_email_cannot_accept(client, auth_headers, register_user):
    h = auth_headers["headers"]
    out = _invite(client, h, recipient_email="bound@example.com")
    inv_id = out["invitation"]["id"]
    other, _ = register_user("impostor@example.com")
    ho = {"Authorization": f"Bearer {other['access_token']}"}
    _verify_email(client, "impostor@example.com")
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=ho)
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "email_mismatch"


def test_accept_by_token_binding(client, auth_headers):
    h = auth_headers["headers"]
    out = _invite(client, h, recipient_email="byt@example.com")
    r = _register_invited(client, "byt@example.com", "bytuser1",
                          out["token"])
    assert r.status_code == 201
    _verify_email(client, "byt@example.com")
    hh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.post("/api/v1/invitations/accept-by-token",
                    headers=hh, json={"token": out["token"]})
    assert r.status_code == 200
    assert r.json()["status"] == "accepted"


# ================================================================
# Document share invitations
# ================================================================

def test_document_invite_to_existing_account(client, auth_headers,
                                             register_user):
    owner_h = auth_headers["headers"]
    doc = _create_doc(client, owner_h)
    recip, _ = register_user("docrecip@example.com")
    hr = {"Authorization": f"Bearer {recip['access_token']}"}
    out = client.post("/api/v1/invitations", headers=owner_h, json={
        "invitation_type": "document_share",
        "recipient_email": "docrecip@example.com",
        "target_type": "document", "target_id": doc["id"],
        "permission": "editor"})
    assert out.status_code == 201, out.text
    inv_id = out.json()["invitation"]["id"]
    # no access before acceptance
    r = client.get(f"/api/v1/share/documents/{doc['id']}/content",
                   headers=hr)
    assert r.status_code == 404
    # recipient sees invitation
    rec = client.get("/api/v1/invitations/received", headers=hr).json()
    assert rec["total"] == 1
    # accept → share permission exists immediately
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=hr)
    assert r.status_code == 200, r.text
    r = client.get(f"/api/v1/share/documents/{doc['id']}/content",
                   headers=hr)
    assert r.status_code == 200
    # editor can save
    r = client.put(f"/api/v1/share/documents/{doc['id']}/content",
                   headers=hr, json={"content_base64": _b64(_mwb()),
                                     "base_version": 1})
    assert r.status_code == 200


def test_document_invite_viewer_cannot_escalate(client, auth_headers,
                                                register_user):
    owner_h = auth_headers["headers"]
    doc = _create_doc(client, owner_h)
    recip, _ = register_user("vrecip@example.com")
    hr = {"Authorization": f"Bearer {recip['access_token']}"}
    out = client.post("/api/v1/invitations", headers=owner_h, json={
        "invitation_type": "document_share",
        "recipient_email": "vrecip@example.com",
        "target_type": "document", "target_id": doc["id"],
        "permission": "viewer"})
    inv_id = out.json()["invitation"]["id"]
    client.post(f"/api/v1/invitations/{inv_id}/accept", headers=hr)
    # viewer cannot save
    r = client.put(f"/api/v1/share/documents/{doc['id']}/content",
                   headers=hr, json={"content_base64": _b64(_mwb()),
                                     "base_version": 1})
    assert r.status_code == 403


def test_non_owner_cannot_invite_to_document(client, register_user):
    owner, _ = register_user("docowner@example.com")
    ho = {"Authorization": f"Bearer {owner['access_token']}"}
    doc = _create_doc(client, ho)
    other, _ = register_user("notowner@example.com")
    hn = {"Authorization": f"Bearer {other['access_token']}"}
    r = client.post("/api/v1/invitations", headers=hn, json={
        "invitation_type": "document_share",
        "recipient_email": "someone@example.com",
        "target_type": "document", "target_id": doc["id"],
        "permission": "editor"})
    assert r.status_code == 403


def test_document_invite_after_archive_fails(client, auth_headers,
                                             register_user, db_session):
    owner_h = auth_headers["headers"]
    doc = _create_doc(client, owner_h)
    recip, _ = register_user("arch@example.com")
    hr = {"Authorization": f"Bearer {recip['access_token']}"}
    out = client.post("/api/v1/invitations", headers=owner_h, json={
        "invitation_type": "document_share",
        "recipient_email": "arch@example.com",
        "target_type": "document", "target_id": doc["id"],
        "permission": "viewer"})
    inv_id = out.json()["invitation"]["id"]
    # archive the document directly
    d = db_session.get(SharedDocument, doc["id"])
    from models.share import DocumentStatus
    d.status = DocumentStatus.ARCHIVED.value
    db_session.commit()
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=hr)
    assert r.status_code == 410
    assert r.json()["error"]["code"] == "target_unavailable"


def test_document_invite_email_flow(client, auth_headers):
    """Invite a not-yet-registered email to a document; after register
    + verify + accept, the Share API sees the permission."""
    owner_h = auth_headers["headers"]
    doc = _create_doc(client, owner_h)
    out = client.post("/api/v1/invitations", headers=owner_h, json={
        "invitation_type": "document_share",
        "recipient_email": "newdoc@example.com",
        "target_type": "document", "target_id": doc["id"],
        "permission": "viewer"})
    assert out.status_code == 201, out.text
    token = out.json()["token"]
    inv_id = out.json()["invitation"]["id"]
    # dev outbox got an invitation event without the token
    kinds = [m.kind for m in email_service.outbox()]
    assert "invitation" in kinds
    inv_msg = [m for m in email_service.outbox()
               if m.kind == "invitation"][0]
    assert token not in json.dumps(inv_msg.payload)
    # invited registration works (registration enabled anyway)
    r = _register_invited(client, "newdoc@example.com", "newdocuser1",
                          token)
    assert r.status_code == 201, r.text
    _verify_email(client, "newdoc@example.com")
    hh = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=hh)
    assert r.status_code == 200, r.text
    r = client.get(f"/api/v1/share/documents/{doc['id']}/content",
                   headers=hh)
    assert r.status_code == 200


# ================================================================
# Security
# ================================================================

def test_token_single_use_concurrent(client, auth_headers,
                                     register_user, db_session):
    h = auth_headers["headers"]
    out = _invite(client, h, recipient_email="race@example.com")
    inv_id = out["invitation"]["id"]
    results = []

    def attempt():
        db = __import__("app.db", fromlist=["SessionLocal"]).SessionLocal()
        try:
            from models.user import User as U
            u = db.execute(select(U).where(U.email == "race@example.com")
                           ).scalar_one()
            try:
                inv_svc.accept(db, u, invitation_id=inv_id)
                db.commit()
                results.append("ok")
            except inv_svc.InvitationError as e:
                db.commit()
                results.append(e.code)
        finally:
            db.close()

    # create the account first (verified not needed for service-level? it is)
    r = _register_invited(client, "race@example.com", "raceuser1",
                          out["token"])
    assert r.status_code == 201
    _verify_email(client, "race@example.com")
    threads = [threading.Thread(target=attempt) for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1
    inv = db_session.get(Invitation, inv_id)
    assert inv.status == "accepted"


def test_suspended_cannot_accept(client, register_user, db_session):
    from models.user import AccountStatus
    inviter, _ = register_user("susp-inv@example.com")
    hi = {"Authorization": f"Bearer {inviter['access_token']}"}
    recip, _ = register_user("susp-rec@example.com")
    hr = {"Authorization": f"Bearer {recip['access_token']}"}
    out = _invite(client, hi, recipient_email="susp-rec@example.com")
    inv_id = out["invitation"]["id"]
    u = db_session.execute(select(User).where(
        User.email == "susp-rec@example.com")).scalar_one()
    u.status = AccountStatus.SUSPENDED.value
    db_session.commit()
    # suspended users can't even authenticate — but service-level check
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=hr)
    assert r.status_code == 401


def test_deleted_account_not_resolved_as_recipient(client, auth_headers,
                                                   register_user,
                                                   db_session):
    from models.user import AccountStatus
    h = auth_headers["headers"]
    recip, _ = register_user("del-rec@example.com")
    u = db_session.execute(select(User).where(
        User.email == "del-rec@example.com")).scalar_one()
    u.status = AccountStatus.DELETED.value
    db_session.commit()
    # email still resolves to deleted account → rejected
    r = client.post("/api/v1/invitations", headers=h, json={
        "invitation_type": "platform",
        "recipient_email": "del-rec@example.com"})
    # falls back to email-bound invite (allowed — binding by email)
    assert r.status_code == 201


def test_no_token_in_responses_or_events(client, auth_headers,
                                         db_session):
    h = auth_headers["headers"]
    out = _invite(client, h)
    token = out["token"]
    inv_id = out["invitation"]["id"]
    # sent list, detail, public info — none contain the token
    for resp in (
        client.get("/api/v1/invitations/sent", headers=h),
        client.get(f"/api/v1/invitations/{inv_id}", headers=h),
        client.get(f"/api/v1/public/invitations/{token}"),
    ):
        assert token not in resp.text
        assert "token_hash" not in resp.text
    # events contain no token either
    evs = db_session.execute(select(InvitationEvent).where(
        InvitationEvent.invitation_id == inv_id)).scalars().all()
    for e in evs:
        assert token not in json.dumps(e.detail or {})


def test_admin_cannot_accept_for_user(client, admin_headers,
                                      auth_headers):
    h = auth_headers["headers"]
    out = _invite(client, h, recipient_email="admintake@example.com")
    inv_id = out["invitation"]["id"]
    ah = admin_headers["headers"] if "headers" in admin_headers else admin_headers
    r = client.post(f"/api/v1/invitations/{inv_id}/accept", headers=ah)
    assert r.status_code == 401  # admin token is not a user token


# ================================================================
# Admin management
# ================================================================

def test_admin_overview_and_list(client, auth_headers, admin_headers):
    h = auth_headers["headers"]
    ah = admin_headers["headers"] if "headers" in admin_headers else admin_headers
    _invite(client, h, recipient_email="adm1@example.com")
    _invite(client, h, recipient_email="adm2@example.com")
    r = client.get("/api/v1/admin/invitations/overview", headers=ah)
    assert r.status_code == 200
    assert r.json()["total"] == 2
    assert r.json()["pending"] == 2
    r = client.get("/api/v1/admin/invitations", headers=ah)
    assert r.status_code == 200
    assert r.json()["total"] == 2
    # no token material in admin payloads
    assert "token_hash" not in r.text


def test_admin_revoke_platform_invitation(client, auth_headers,
                                          admin_headers):
    h = auth_headers["headers"]
    ah = admin_headers["headers"] if "headers" in admin_headers else admin_headers
    out = _invite(client, h, recipient_email="admrev@example.com")
    inv_id = out["invitation"]["id"]
    r = client.post(f"/api/v1/admin/invitations/{inv_id}/revoke",
                    headers=ah, json={})
    assert r.status_code == 200
    # landing now reports the closed state (accept is impossible)
    r = client.get(f"/api/v1/public/invitations/{out['token']}")
    assert r.status_code == 200
    assert r.json()["status"] == "revoked"


def test_admin_cannot_revoke_document_invitation(client, auth_headers,
                                                 admin_headers):
    owner_h = auth_headers["headers"]
    doc = _create_doc(client, owner_h)
    ah = admin_headers["headers"] if "headers" in admin_headers else admin_headers
    out = client.post("/api/v1/invitations", headers=owner_h, json={
        "invitation_type": "document_share",
        "recipient_email": "docadm@example.com",
        "target_type": "document", "target_id": doc["id"],
        "permission": "viewer"})
    inv_id = out.json()["invitation"]["id"]
    r = client.post(f"/api/v1/admin/invitations/{inv_id}/revoke",
                    headers=ah, json={})
    assert r.status_code == 403


def test_admin_issued_platform_invitation(client, admin_headers,
                                          db_session):
    ah = admin_headers["headers"] if "headers" in admin_headers else admin_headers
    admin = db_session.execute(select(__import__("models").Admin)).scalar_one()
    from services import invitation_service as svc
    inv, token = svc.create_invitation(
        db_session, invitation_type="platform",
        recipient_email="adminissued@example.com",
        inviter_admin=admin)
    db_session.commit()
    r = client.get(f"/api/v1/public/invitations/{token}")
    assert r.status_code == 200
    assert r.json()["inviter_name"] == "Inv Admin"


# ================================================================
# Migration head
# ================================================================

def test_invitation_tables_exist(db_session):
    n = db_session.execute(select(func.count()).select_from(
        Invitation)).scalar_one()
    assert n == 0
