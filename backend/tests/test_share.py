"""Phase E tests — MarwanaOS Share: documents, account shares, links,
public access, storage safety, version conflicts, admin boundary."""

from __future__ import annotations

import base64
import json
import threading
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from models.share import (
    DocumentEvent, DocumentShare, DocumentVersion, SharedDocument,
    ShareLink,
)
from models.user import User
from services import admin_auth_service as aas
from services import share_service as ss
from services import share_storage
from services.share_storage import LocalShareStorage, StorageError

UTC = timezone.utc


def _mwb(pages: int = 1, marker: str = "") -> bytes:
    doc = {"format": "MarwanaOS Whiteboard", "version": 5,
           "id": "doc_test", "title": "T",
           "metadata": {"title": "T"},
           "pages": [{"id": f"p{i}", "objects": [],
                      "background": {"type": "white"}}
                     for i in range(pages)]}
    if marker:
        doc["pages"][0]["objects"] = [
            {"kind": "stroke", "points": [[0, 0], [10, 10]],
             "stroke": "#fff"}]
    return json.dumps(doc).encode("utf-8")


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _create(client, headers, content: bytes | None = None,
            name: str = "board.mwb") -> dict:
    r = client.post("/api/v1/share/documents", headers=headers, json={
        "doc_type": "whiteboard", "filename": name,
        "display_name": name, "content_base64": _b64(content or _mwb())})
    assert r.status_code == 201, r.text
    return r.json()


def _uid(client, headers) -> str:
    return client.get("/api/v1/auth/me",
                      headers=headers).json()["id"]


@pytest.fixture()
def admin(db_session):
    result = aas.provision_admin(db_session, "share-admin@marwana.local",
                                 "Adm1n!SharePassw0rd", "Share Admin")
    assert result.ok
    db_session.commit()
    return result.admin


@pytest.fixture()
def admin_headers(client, admin):
    r = client.post("/api/v1/admin/auth/login", json={
        "email": "share-admin@marwana.local",
        "password": "Adm1n!SharePassw0rd"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


# ================================================================
# Document CRUD + isolation
# ================================================================

def test_create_and_list_document(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    assert d["doc_type"] == "whiteboard"
    assert d["current_version"] == 1
    assert d["permission"] == "owner"
    docs = client.get("/api/v1/share/documents", headers=h).json()
    assert any(x["id"] == d["id"] for x in docs)


def test_private_document_isolation(client, register_user):
    t1, _ = register_user("s_a@example.com", username="share_a1")
    t2, _ = register_user("s_b@example.com", username="share_b1")
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}
    d = _create(client, h1)
    # B cannot see metadata or content
    assert client.get(f"/api/v1/share/documents/{d['id']}",
                      headers=h2).status_code == 404
    assert client.get(f"/api/v1/share/documents/{d['id']}/content",
                      headers=h2).status_code == 404
    # B cannot guess-write either
    r = client.put(f"/api/v1/share/documents/{d['id']}/content",
                   headers=h2, json={"content_base64": _b64(_mwb()),
                                     "base_version": 1})
    assert r.status_code == 404
    # A reads fine
    r = client.get(f"/api/v1/share/documents/{d['id']}/content",
                   headers=h1)
    assert r.status_code == 200
    assert r.json()["version"] == 1


def test_invalid_document_rejected(client, auth_headers):
    h = auth_headers["headers"]
    for bad in (b"not json", b'{"format":"wrong"}',
                b'{"format":"MarwanaOS Whiteboard"}'):
        r = client.post("/api/v1/share/documents", headers=h, json={
            "doc_type": "whiteboard", "filename": "x.mwb",
            "content_base64": _b64(bad)})
        assert r.status_code == 422, (bad, r.text)
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "notes", "filename": "x",
        "content_base64": _b64(_mwb())})
    assert r.status_code == 422


def test_oversized_document_rejected(client, auth_headers, monkeypatch):
    from app.config import get_settings
    h = auth_headers["headers"]
    # shrink the limit for the test
    settings = get_settings()
    monkeypatch.setattr(settings, "share_max_bytes", 100)
    big = _mwb(50)
    assert len(big) > 100
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "whiteboard", "filename": "big.mwb",
        "content_base64": _b64(big)})
    assert r.status_code == 413


# ================================================================
# Version conflicts
# ================================================================

def test_save_requires_editor_and_detects_conflict(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    did = d["id"]
    # owner saves v2
    r = client.put(f"/api/v1/share/documents/{did}/content", headers=h,
                   json={"content_base64": _b64(_mwb(marker="x")),
                         "base_version": 1})
    assert r.status_code == 200 and r.json()["version"] == 2
    # stale base_version=1 → conflict
    r = client.put(f"/api/v1/share/documents/{did}/content", headers=h,
                   json={"content_base64": _b64(_mwb()),
                         "base_version": 1})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "version_conflict"
    # correct base works
    r = client.put(f"/api/v1/share/documents/{did}/content", headers=h,
                   json={"content_base64": _b64(_mwb()),
                         "base_version": 2})
    assert r.status_code == 200 and r.json()["version"] == 3
    # versions listed
    vs = client.get(f"/api/v1/share/documents/{did}/versions",
                    headers=h).json()
    assert [v["version_no"] for v in vs] == [3, 2, 1]


# ================================================================
# Account sharing
# ================================================================

def _share_setup(client, register_user):
    t1, _ = register_user("own1@example.com", username="own_u1")
    t2, _ = register_user("rec1@example.com", username="rec_u1")
    h1 = {"Authorization": f"Bearer {t1['access_token']}"}
    h2 = {"Authorization": f"Bearer {t2['access_token']}"}
    d = _create(client, h1)
    return h1, h2, d["id"]


def test_account_share_viewer_cannot_edit(client, register_user):
    h1, h2, did = _share_setup(client, register_user)
    r = client.post(f"/api/v1/share/documents/{did}/shares", headers=h1,
                    json={"recipient": "rec_u1", "permission": "viewer"})
    assert r.status_code == 201, r.text
    # recipient sees it in shared-with-me
    mine = client.get("/api/v1/share/documents/shared-with-me",
                      headers=h2).json()
    assert any(x["id"] == did and x["permission"] == "viewer"
               for x in mine)
    # can read content
    assert client.get(f"/api/v1/share/documents/{did}/content",
                      headers=h2).status_code == 200
    # cannot save
    r = client.put(f"/api/v1/share/documents/{did}/content", headers=h2,
                   json={"content_base64": _b64(_mwb()),
                         "base_version": 1})
    assert r.status_code == 403
    # cannot manage shares
    assert client.get(f"/api/v1/share/documents/{did}/shares",
                      headers=h2).status_code == 404


def test_account_share_editor_can_save(client, register_user):
    h1, h2, did = _share_setup(client, register_user)
    client.post(f"/api/v1/share/documents/{did}/shares", headers=h1,
                json={"recipient": "rec_u1", "permission": "editor"})
    r = client.put(f"/api/v1/share/documents/{did}/content", headers=h2,
                   json={"content_base64": _b64(_mwb(marker="e")),
                         "base_version": 1})
    assert r.status_code == 200 and r.json()["version"] == 2


def test_share_permission_change_and_revoke(client, register_user):
    h1, h2, did = _share_setup(client, register_user)
    r = client.post(f"/api/v1/share/documents/{did}/shares", headers=h1,
                    json={"recipient": "rec_u1", "permission": "editor"})
    sid = r.json()["id"]
    # downgrade to viewer → edit now forbidden
    r = client.patch(f"/api/v1/share/documents/{did}/shares/{sid}",
                     headers=h1, json={"permission": "viewer"})
    assert r.status_code == 200
    r = client.put(f"/api/v1/share/documents/{did}/content", headers=h2,
                   json={"content_base64": _b64(_mwb()),
                         "base_version": 1})
    assert r.status_code == 403
    # revoke → all access gone
    r = client.delete(f"/api/v1/share/documents/{did}/shares/{sid}",
                      headers=h1)
    assert r.status_code == 200
    assert client.get(f"/api/v1/share/documents/{did}/content",
                      headers=h2).status_code == 404
    mine = client.get("/api/v1/share/documents/shared-with-me",
                      headers=h2).json()
    assert not any(x["id"] == did for x in mine)


def test_share_recipient_resolution_and_validation(client, register_user):
    h1, h2, did = _share_setup(client, register_user)
    # by email and by uuid both work; unknown fails
    uid2 = _uid(client, h2)
    r = client.post(f"/api/v1/share/documents/{did}/shares", headers=h1,
                    json={"recipient": "rec1@example.com",
                          "permission": "viewer"})
    assert r.status_code == 201
    r = client.post(f"/api/v1/share/documents/{did}/shares", headers=h1,
                    json={"recipient": "ghost@example.com",
                          "permission": "viewer"})
    assert r.status_code == 422
    # cannot share with self
    uid1 = _uid(client, h1)
    r = client.post(f"/api/v1/share/documents/{did}/shares", headers=h1,
                    json={"recipient": uid1, "permission": "viewer"})
    assert r.status_code == 422
    # duplicate active share → updates, not duplicates
    r = client.post(f"/api/v1/share/documents/{did}/shares", headers=h1,
                    json={"recipient": uid2, "permission": "editor"})
    assert r.status_code == 201
    shares = client.get(f"/api/v1/share/documents/{did}/shares",
                        headers=h1).json()
    assert len([s for s in shares if not s["revoked"]]) == 1
    assert shares[0]["permission"] == "editor"


def test_share_suspended_recipient_rejected(client, register_user,
                                            db_session):
    h1, h2, did = _share_setup(client, register_user)
    uid2 = _uid(client, h2)
    u = db_session.get(User, uid2)
    u.status = "suspended"
    db_session.commit()
    r = client.post(f"/api/v1/share/documents/{did}/shares", headers=h1,
                    json={"recipient": "rec_u1", "permission": "viewer"})
    assert r.status_code == 422


def test_share_creates_notification(client, register_user):
    h1, h2, did = _share_setup(client, register_user)
    client.post(f"/api/v1/share/documents/{did}/shares", headers=h1,
                json={"recipient": "rec_u1", "permission": "viewer"})
    r = client.get("/api/v1/notifications", headers=h2)
    titles = [n["title"] for n in r.json()]
    assert any("shared with you" in t for t in titles)


# ================================================================
# Link sharing
# ================================================================

def _make_link(client, h, did, **kw):
    body = {"permission": "viewer"}
    body.update(kw)
    r = client.post(f"/api/v1/share/documents/{did}/links",
                    headers=h, json=body)
    assert r.status_code == 201, r.text
    return r.json()


def test_link_view_and_content(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    out = _make_link(client, h, d["id"])
    token = out["token"]
    url = out["url"]
    # WP-SHARE-02: canonieke publieke route is /les/<token>
    assert "/les/" in url and token not in str(out["link"])
    # public meta — no auth
    r = client.get(f"/api/v1/public/share/{token}")
    assert r.status_code == 200
    assert r.json()["permission"] == "viewer"
    assert "token_hash" not in r.text and "password_hash" not in r.text
    # content
    r = client.get(f"/api/v1/public/share/{token}/content")
    assert r.status_code == 200
    assert r.json()["permission"] == "viewer"


def test_link_unknown_and_revoked_unavailable(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    r = client.get("/api/v1/public/share/deadbeef-token")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "share_unavailable"
    out = _make_link(client, h, d["id"])
    lid = out["link"]["id"]
    r = client.delete(f"/api/v1/share/documents/{d['id']}/links/{lid}",
                      headers=h)
    assert r.status_code == 200
    # revoked → unavailable immediately
    r = client.get(f"/api/v1/public/share/{out['token']}")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "share_unavailable"


def test_link_expiry(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    past = (datetime.now(UTC) - timedelta(minutes=1)).isoformat()
    # expires_at in the past is rejected at creation
    r = client.post(f"/api/v1/share/documents/{d['id']}/links",
                    headers=h, json={"permission": "viewer",
                                     "expires_at": past})
    assert r.status_code == 422
    future = (datetime.now(UTC) + timedelta(hours=1)).isoformat()
    out = _make_link(client, h, d["id"], expires_at=future)
    assert client.get(f"/api/v1/public/share/{out['token']}").status_code == 200
    # force expiry in DB, then access fails
    from app.db import SessionLocal
    db = SessionLocal()
    link = db.get(ShareLink, out["link"]["id"])
    link.expires_at = datetime.now(UTC) - timedelta(minutes=1)
    db.commit()
    db.close()
    assert client.get(f"/api/v1/public/share/{out['token']}").status_code == 404


def test_link_password_protection(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    out = _make_link(client, h, d["id"], password="s3cret-pass")
    token = out["token"]
    # meta without password → 401 required
    r = client.get(f"/api/v1/public/share/{token}")
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "share_password_required"
    # wrong password → invalid, still no content
    r = client.get(f"/api/v1/public/share/{token}",
                   headers={"X-Share-Password": "wrong"})
    assert r.status_code == 401
    assert r.json()["error"]["code"] == "share_password_invalid"
    # right password → meta + content
    hdrs = {"X-Share-Password": "s3cret-pass"}
    r = client.get(f"/api/v1/public/share/{token}", headers=hdrs)
    assert r.status_code == 200 and r.json()["has_password"] is True
    r = client.get(f"/api/v1/public/share/{token}/content",
                   headers=hdrs)
    assert r.status_code == 200
    # password not in URL, not in response body
    assert "s3cret" not in r.text


def test_link_password_attempts_rate_limited(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    out = _make_link(client, h, d["id"], password="s3cret-pass")
    token = out["token"]
    # Exhaust the per-IP+token attempt budget with wrong passwords.
    got_429 = False
    for _ in range(15):
        r = client.get(f"/api/v1/public/share/{token}",
                       headers={"X-Share-Password": "nope"})
        if r.status_code == 429:
            got_429 = True
            break
        assert r.status_code == 401
    assert got_429, "password attempts were not rate limited"
    # The limiter counts failed attempts only — a correct password still
    # authenticates (a guessed-password flood is what gets blocked).
    r = client.get(f"/api/v1/public/share/{token}",
                   headers={"X-Share-Password": "s3cret-pass"})
    assert r.status_code == 200


def test_link_editor_permission_enforced(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    # viewer link cannot save
    out = _make_link(client, h, d["id"], permission="viewer")
    r = client.put(f"/api/v1/public/share/{out['token']}/content",
                   json={"content_base64": _b64(_mwb()),
                         "base_version": 1})
    assert r.status_code == 403
    # editor link can save
    out2 = _make_link(client, h, d["id"], permission="editor")
    r = client.put(f"/api/v1/public/share/{out2['token']}/content",
                   json={"content_base64": _b64(_mwb(marker="L")),
                         "base_version": 1})
    assert r.status_code == 200 and r.json()["version"] == 2
    # downgrade link → subsequent saves rejected (permission re-read)
    lid = out2["link"]["id"]
    client.patch(f"/api/v1/share/documents/{d['id']}/links/{lid}",
                 headers=h, json={"permission": "viewer"})
    r = client.put(f"/api/v1/public/share/{out2['token']}/content",
                   json={"content_base64": _b64(_mwb()),
                         "base_version": 2})
    assert r.status_code == 403


def test_link_list_hides_token_hash(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    _make_link(client, h, d["id"])
    links = client.get(f"/api/v1/share/documents/{d['id']}/links",
                       headers=h).json()
    assert len(links) == 1
    assert "token_hash" not in links[0]
    assert "password_hash" not in links[0]
    assert links[0]["has_password"] is False


def test_link_update_expiry_and_password(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    out = _make_link(client, h, d["id"])
    lid = out["link"]["id"]
    exp = (datetime.now(UTC) + timedelta(days=7)).isoformat()
    r = client.patch(f"/api/v1/share/documents/{d['id']}/links/{lid}",
                     headers=h, json={"expires_at": exp,
                                      "set_expires": True,
                                      "password": "newpass1"})
    assert r.status_code == 200
    assert r.json()["has_password"] is True
    assert r.json()["expires_at"] is not None
    # now requires password
    assert client.get(f"/api/v1/public/share/{out['token']}").status_code == 401
    # clear password
    r = client.patch(f"/api/v1/share/documents/{d['id']}/links/{lid}",
                     headers=h, json={"clear_password": True})
    assert r.status_code == 200
    assert r.json()["has_password"] is False
    assert client.get(f"/api/v1/public/share/{out['token']}").status_code == 200


# ================================================================
# WP-SHARE-26 — Community gallery
# ================================================================

def test_gallery_opt_in_listing_and_unlist(client, auth_headers):
    h = auth_headers["headers"]
    d1 = _create(client, h, name="les-een.mwb")
    d2 = _create(client, h, name="les-twee.mwb")
    out1 = _make_link(client, h, d1["id"])
    out2 = _make_link(client, h, d2["id"])
    lid1, lid2 = out1["link"]["id"], out2["link"]["id"]

    # initiële state: lege galerij
    r = client.get("/api/v1/public/share/gallery")
    assert r.status_code == 200
    assert r.json()["total"] == 0
    assert r.json()["items"] == []

    # opt-in link 1 → gallery_ref gegenereerd
    r = client.patch(f"/api/v1/share/documents/{d1['id']}/links/{lid1}",
                     headers=h, json={"gallery_listed": True})
    assert r.status_code == 200
    body = r.json()
    assert body["gallery_listed"] is True
    ref = body["gallery_ref"]
    assert ref and len(ref) >= 20

    # listing bevat exact dit item
    r = client.get("/api/v1/public/share/gallery")
    g = r.json()
    assert g["total"] == 1
    assert g["items"][0]["ref"] == ref
    assert g["items"][0]["title"] == "les-een.mwb"
    assert "token_hash" not in r.text and "password_hash" not in r.text

    # gallery_ref is een werkende bearer-ref op de public routes
    r = client.get(f"/api/v1/public/share/{ref}")
    assert r.status_code == 200
    assert r.json()["title"] == "les-een.mwb"
    r = client.get(f"/api/v1/public/share/{ref}/content")
    assert r.status_code == 200

    # opt-in link 2 → total 2
    r = client.patch(f"/api/v1/share/documents/{d2['id']}/links/{lid2}",
                     headers=h, json={"gallery_listed": True})
    assert r.status_code == 200
    ref2 = r.json()["gallery_ref"]
    assert client.get("/api/v1/public/share/gallery").json()["total"] == 2

    # unlist link 1 → ref direct dood, listing terug naar 1
    r = client.patch(f"/api/v1/share/documents/{d1['id']}/links/{lid1}",
                     headers=h, json={"gallery_listed": False})
    assert r.status_code == 200
    assert r.json()["gallery_listed"] is False
    assert r.json()["gallery_ref"] is None
    # de token-link blijft gewoon werken (alleen de community-ref dood)
    assert client.get(f"/api/v1/public/share/{ref}").status_code == 404
    assert client.get(f"/api/v1/public/share/{out1['token']}").status_code == 200
    g = client.get("/api/v1/public/share/gallery").json()
    assert g["total"] == 1
    assert g["items"][0]["ref"] == ref2


def test_gallery_password_flag_and_revocation(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h, name="les-slot.mwb")
    out = _make_link(client, h, d["id"], password="geheim1")
    lid = out["link"]["id"]
    client.patch(f"/api/v1/share/documents/{d['id']}/links/{lid}",
                 headers=h, json={"gallery_listed": True})

    g = client.get("/api/v1/public/share/gallery").json()
    assert g["total"] == 1
    assert g["items"][0]["has_password"] is True
    ref = g["items"][0]["ref"]
    # ref respecteert password-flow
    assert client.get(f"/api/v1/public/share/{ref}").status_code == 401
    r = client.get(f"/api/v1/public/share/{ref}",
                   headers={"X-Share-Password": "geheim1"})
    assert r.status_code == 200

    # revoke → uit de galerij
    client.delete(f"/api/v1/share/documents/{d['id']}/links/{lid}",
                  headers=h)
    assert client.get("/api/v1/public/share/gallery").json()["total"] == 0


# ================================================================
# Storage safety
# ================================================================

def test_storage_rejects_bad_keys(tmp_path):
    st = LocalShareStorage(tmp_path / "root")
    for bad in ("../escape", "a/b/c", "doc/../../etc", "doc/v1.mwb/extra",
                "", "doc/vx.mwb", "C:/windows"):
        with pytest.raises(StorageError):
            st.put(bad, b"x")
    # valid key roundtrip
    st.put("abc123/v1.mwb", b"hello")
    assert st.get("abc123/v1.mwb") == b"hello"
    assert st.exists("abc123/v1.mwb")
    st.delete("abc123/v1.mwb")
    assert not st.exists("abc123/v1.mwb")


def test_storage_atomic_write(tmp_path):
    st = LocalShareStorage(tmp_path / "root")
    st.put("d1/v1.mwb", b"v1")
    st.put("d1/v2.mwb", b"v2-content")
    assert st.get("d1/v1.mwb") == b"v1"  # untouched


def test_documents_table_no_content(db_session):
    """Document bytes must never live in DB columns."""
    cols = {c.name for c in SharedDocument.__table__.columns}
    assert not any("content" in c or "data" in c or "blob" in c
                   for c in cols)


# ================================================================
# Admin boundary + audit
# ================================================================

def test_admin_cannot_read_content(client, auth_headers, admin_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    ah = admin_headers
    # admin overview exists and exposes only counts
    r = client.get("/api/v1/admin/share/overview", headers=ah)
    assert r.status_code == 200
    body = r.text
    assert d["id"] not in body  # no per-document content/ids leaked
    assert "content_access" in body
    # no admin endpoint serves document content — try obvious paths
    for path in (f"/api/v1/admin/share/documents/{d['id']}/content",
                 f"/api/v1/admin/documents/{d['id']}"):
        assert client.get(path, headers=ah).status_code in (404, 405)


def test_document_events_audited(client, auth_headers, register_user):
    h1, h2, did = _share_setup(client, register_user)
    client.post(f"/api/v1/share/documents/{did}/shares", headers=h1,
                json={"recipient": "rec_u1", "permission": "viewer"})
    _make_link(client, h1, did)
    r = client.get(f"/api/v1/share/documents/{did}/events", headers=h1)
    assert r.status_code == 200
    actions = [e["action"] for e in r.json()]
    assert "document_created" in actions
    assert "share_created" in actions
    assert "link_created" in actions
    # events never contain tokens/passwords
    assert "token" not in r.text.lower().replace("token_hash", "")
    # recipient cannot read owner's event log
    assert client.get(f"/api/v1/share/documents/{did}/events",
                      headers=h2).status_code == 404


def test_archive_hides_document(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    r = client.post(f"/api/v1/share/documents/{d['id']}/archive",
                    headers=h)
    assert r.status_code == 200
    docs = client.get("/api/v1/share/documents", headers=h).json()
    assert not any(x["id"] == d["id"] for x in docs)
    # content no longer served even to owner via normal path? archived
    # docs are hidden from lists; direct meta still resolves but status
    # shows archived — content read still works for owner (documented).


# ================================================================
# Concurrent saves
# ================================================================

def test_concurrent_saves_single_winner(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    did = d["id"]
    results = []

    def _save(i):
        r = client.put(f"/api/v1/share/documents/{did}/content",
                       headers=h, json={
                           "content_base64": _b64(_mwb(marker=str(i))),
                           "base_version": 1})
        results.append(r.status_code)

    ts = [threading.Thread(target=_save, args=(i,)) for i in range(4)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    # exactly one wins; the rest conflict
    assert results.count(200) == 1
    assert results.count(409) == 3
    meta = client.get(f"/api/v1/share/documents/{did}",
                      headers=h).json()
    assert meta["current_version"] == 2


# ================================================================
# WP-SHARE-02C — publicatiemodi (snapshot/live)
# ================================================================

def test_publish_mode_stored_and_returned(client, auth_headers):
    h = auth_headers["headers"]
    # snapshot publicatie
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "whiteboard", "filename": "snap.mwb",
        "display_name": "snap.mwb", "content_base64": _b64(_mwb()),
        "publish_mode": "snapshot"})
    assert r.status_code == 201, r.text
    assert r.json()["publish_mode"] == "snapshot"
    # live publicatie
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "whiteboard", "filename": "live.mwb",
        "display_name": "live.mwb", "content_base64": _b64(_mwb()),
        "publish_mode": "live"})
    assert r.status_code == 201, r.text
    assert r.json()["publish_mode"] == "live"
    # zonder modus → NULL
    d = _create(client, h)
    assert d["publish_mode"] is None
    # ongeldige modus → 422
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "whiteboard", "filename": "x.mwb",
        "content_base64": _b64(_mwb()), "publish_mode": "bogus"})
    assert r.status_code == 422
    # lijst toont de modi
    docs = client.get("/api/v1/share/documents", headers=h).json()
    by_name = {x["display_name"]: x["publish_mode"] for x in docs}
    assert by_name.get("snap.mwb") == "snapshot"
    assert by_name.get("live.mwb") == "live"


def test_live_mode_update_keeps_link_valid(client, auth_headers):
    """Live-semantiek: PUT content op een live-doc updated dezelfde
    publicatie; de link blijft pointed naar dezelfde token."""
    h = auth_headers["headers"]
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "whiteboard", "filename": "les.mwb",
        "display_name": "les.mwb", "content_base64": _b64(_mwb()),
        "publish_mode": "live"})
    did = r.json()["id"]
    # link aanmaken
    lr = client.post(f"/api/v1/share/documents/{did}/links",
                     headers=h, json={"permission": "viewer"})
    assert lr.status_code == 201, lr.text
    token = lr.json()["token"]
    # content updaten (versie 1 → 2)
    r2 = client.put(f"/api/v1/share/documents/{did}/content", headers=h,
                    json={"content_base64": _b64(_mwb(marker="v2")),
                          "base_version": 1})
    assert r2.status_code == 200, r2.text
    assert r2.json()["version"] == 2
    # dezelfde token serveert de nieuwe versie
    pub = client.get(f"/api/v1/public/share/{token}/content")
    assert pub.status_code == 200, pub.text
    body = json.loads(base64.b64decode(pub.json()["content_base64"]))
    assert body["pages"][0]["objects"], "live update niet zichtbaar via token"
    # verouderde base_version wordt geweigerd
    r3 = client.put(f"/api/v1/share/documents/{did}/content", headers=h,
                    json={"content_base64": _b64(_mwb(marker="old")),
                          "base_version": 1})
    assert r3.status_code == 409
    # intrekken → token direct dood
    link_id = lr.json()["link"]["id"]
    client.delete(f"/api/v1/share/documents/{did}/links/{link_id}",
                  headers=h)
    assert client.get(f"/api/v1/public/share/{token}").status_code in (401, 403, 404)


def test_snapshot_mode_new_publication_per_publish(client, auth_headers):
    """Momentopname: elke publish is een eigen document+link; het
    origineel blijft onaangeroerd omdat er nooit PUT opSharing komt."""
    h = auth_headers["headers"]
    ids = []
    for i in range(2):
        r = client.post("/api/v1/share/documents", headers=h, json={
            "doc_type": "whiteboard", "filename": f"snap{i}.mwb",
            "display_name": f"snap{i}.mwb",
            "content_base64": _b64(_mwb(marker=f"v{i}")),
            "publish_mode": "snapshot"})
        assert r.status_code == 201
        ids.append(r.json()["id"])
    assert ids[0] != ids[1]
    # beide staan als snapshot in de lijst
    docs = client.get("/api/v1/share/documents", headers=h).json()
    by_id = {x["id"]: x for x in docs}
    assert by_id[ids[0]]["publish_mode"] == "snapshot"
    assert by_id[ids[1]]["publish_mode"] == "snapshot"
    # eerste snapshot-content is onaangeroerd (version 1, eigen blob)
    c1 = client.get(f"/api/v1/share/documents/{ids[0]}/content",
                    headers=h).json()
    assert c1["version"] == 1


# ================================================================
# WP-SHARE-02C — publicatiemodi: live-sync + snapshot-immuniteit
# ================================================================

def _create_mode(client, headers, mode, marker="v1"):
    r = client.post("/api/v1/share/documents", headers=headers, json={
        "doc_type": "whiteboard", "filename": "live.mwb",
        "display_name": "live.mwb",
        "content_base64": _b64(_mwb(marker=marker)),
        "publish_mode": mode})
    assert r.status_code == 201, r.text
    return r.json()


def test_live_mode_updates_same_link(client, auth_headers):
    """Live: owner-save maakt nieuwe versie; dezelfde link toont 'm."""
    h = auth_headers["headers"]
    d = _create_mode(client, h, "live")
    assert d["publish_mode"] == "live"
    link = client.post(f"/api/v1/share/documents/{d['id']}/links",
                       headers=h, json={}).json()
    token = link["token"]

    v1 = client.get(f"/api/v1/public/share/{token}/content").json()
    assert v1["version"] == 1

    # owner save → version 2; link serveert direct de nieuwe versie
    r = client.put(f"/api/v1/share/documents/{d['id']}/content",
                   headers=h, json={
                       "content_base64": _b64(_mwb(marker="v2")),
                       "base_version": 1})
    assert r.status_code == 200, r.text
    v2 = client.get(f"/api/v1/public/share/{token}/content").json()
    assert v2["version"] == 2


def test_snapshot_mode_rejects_content_save(client, auth_headers):
    """Momentopname is onveranderlijk — owner-PUT wordt geweigerd."""
    h = auth_headers["headers"]
    d = _create_mode(client, h, "snapshot")
    r = client.put(f"/api/v1/share/documents/{d['id']}/content",
                   headers=h, json={
                       "content_base64": _b64(_mwb(marker="changed")),
                       "base_version": 1})
    assert r.status_code in (400, 403, 409, 422)
    # content blijft version 1
    c = client.get(f"/api/v1/share/documents/{d['id']}/content",
                   headers=h).json()
    assert c["version"] == 1


def test_live_mode_stale_base_rejected(client, auth_headers):
    """Verouderde upload (base_version ≠ current) → conflict, geen overschrijving."""
    h = auth_headers["headers"]
    d = _create_mode(client, h, "live")
    ok = client.put(f"/api/v1/share/documents/{d['id']}/content",
                    headers=h, json={
                        "content_base64": _b64(_mwb(marker="v2")),
                        "base_version": 1})
    assert ok.status_code == 200
    stale = client.put(f"/api/v1/share/documents/{d['id']}/content",
                       headers=h, json={
                           "content_base64": _b64(_mwb(marker="old")),
                           "base_version": 1})  # zou v2 moeten zijn
    assert stale.status_code == 409
    c = client.get(f"/api/v1/share/documents/{d['id']}/content",
                   headers=h).json()
    assert c["version"] == 2


def test_publish_mode_validation(client, auth_headers):
    h = auth_headers["headers"]
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "whiteboard", "filename": "x.mwb",
        "content_base64": _b64(_mwb()), "publish_mode": "bogus"})
    assert r.status_code == 422


# ================================================================
# WP-SHARE-07 — early link, idempotency, config
# ================================================================

def test_client_token_idempotent_replay(client, auth_headers):
    """Zelfde client_token → zelfde document, geen duplicaat."""
    h = auth_headers["headers"]
    body = {"doc_type": "whiteboard", "filename": "l.mwb",
            "display_name": "l.mwb", "content_base64": _b64(_mwb()),
            "publish_mode": "live", "client_token": "tok-abc-123"}
    r1 = client.post("/api/v1/share/documents", headers=h, json=body)
    assert r1.status_code == 201, r1.text
    r2 = client.post("/api/v1/share/documents", headers=h, json=body)
    assert r2.status_code == 201, r2.text
    assert r1.json()["id"] == r2.json()["id"]
    docs = client.get("/api/v1/share/documents", headers=h).json()
    assert sum(1 for d in docs if d.get("client_token") is not None
               or d["id"] == r1.json()["id"]) >= 1


def test_client_token_scoped_per_owner(client, register_user):
    """Zelfde client_token bij een ándere owner → eigen document."""
    ta, _ = register_user("share-a@example.com")
    tb, _ = register_user("share-b@example.com")
    r1 = client.post("/api/v1/auth/login",
                     json={"email": "share-a@example.com",
                           "password": "Str0ngPassw0rd!"})
    r2 = client.post("/api/v1/auth/login",
                     json={"email": "share-b@example.com",
                           "password": "Str0ngPassw0rd!"})
    ha = {"Authorization": f"Bearer {r1.json()['access_token']}"}
    hb = {"Authorization": f"Bearer {r2.json()['access_token']}"}
    body = {"doc_type": "whiteboard", "filename": "x.mwb",
            "content_base64": _b64(_mwb()), "client_token": "same-tok"}
    r1 = client.post("/api/v1/share/documents", headers=ha, json=body)
    r2 = client.post("/api/v1/share/documents", headers=hb, json=body)
    assert r1.status_code == 201 and r2.status_code == 201, (r1.text, r2.text)
    assert r1.json()["id"] != r2.json()["id"]


def test_client_token_invalid_rejected(client, auth_headers):
    h = auth_headers["headers"]
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "whiteboard", "filename": "x.mwb",
        "content_base64": _b64(_mwb()),
        "client_token": "bad token! spaces"})
    assert r.status_code == 422


def test_link_client_token_idempotent(client, auth_headers):
    """Zelfde link-token voor hetzelfde doc → zelfde link."""
    h = auth_headers["headers"]
    d = _create(client, h)
    tok = "A" * 43  # 43 base64url-tekens = 256 bit
    r1 = client.post(f"/api/v1/share/documents/{d['id']}/links",
                     headers=h, json={"token": tok})
    assert r1.status_code == 201, r1.text
    r2 = client.post(f"/api/v1/share/documents/{d['id']}/links",
                     headers=h, json={"token": tok})
    assert r2.status_code == 201, r2.text
    assert r1.json()["token"] == tok == r2.json()["token"]
    assert r1.json()["link"]["id"] == r2.json()["link"]["id"]
    # publieke route werkt met de client-token
    pub = client.get(f"/api/v1/public/share/{tok}")
    assert pub.status_code == 200


def test_link_client_token_rejects_weak(client, auth_headers):
    h = auth_headers["headers"]
    d = _create(client, h)
    r = client.post(f"/api/v1/share/documents/{d['id']}/links",
                    headers=h, json={"token": "short"})
    assert r.status_code == 422
    r = client.post(f"/api/v1/share/documents/{d['id']}/links",
                    headers=h, json={"token": "x" * 43 + "!"})
    assert r.status_code == 422


def test_link_client_token_conflict_other_doc(client, auth_headers):
    """Zelfde token op een ánder document → conflict, geen hergebruik."""
    h = auth_headers["headers"]
    d1, d2 = _create(client, h), _create(client, h, name="b.mwb")
    tok = "B" * 43
    client.post(f"/api/v1/share/documents/{d1['id']}/links",
                headers=h, json={"token": tok})
    r = client.post(f"/api/v1/share/documents/{d2['id']}/links",
                    headers=h, json={"token": tok})
    assert r.status_code == 409


def test_share_config_endpoint(client, auth_headers):
    r = client.get("/api/v1/share/config", headers=auth_headers["headers"])
    assert r.status_code == 200, r.text
    assert "public_base_url" in r.json()
    # anoniem → 401/403
    r2 = client.get("/api/v1/share/config")
    assert r2.status_code in (401, 403)
