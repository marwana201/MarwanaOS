"""Phase H — MarwanaOS Workspaces tests.

Covers workspace lifecycle, membership & roles, Phase F invitation
integration, projects, resource linking (Share), chat integration,
activity, notifications and admin oversight.
"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from models.invitation import Invitation
from models.share import DocumentStatus, SharedDocument
from models.user import AccountStatus, User
from models.workspace import (
    Project, Workspace, WorkspaceActivity, WorkspaceMember,
    WorkspaceResource, WsMemberStatus,
)

_seq = [0]


def _uname(prefix: str) -> str:
    _seq[0] += 1
    return f"{prefix}{_seq[0]:04d}"


def make_user(client, register_user, prefix="wu"):
    uname = _uname(prefix)
    email = f"{uname}@example.com"
    tokens, creds = register_user(email=email, username=uname)
    r = client.post("/api/v1/auth/login", json=creds)
    assert r.status_code == 200, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    uid = me.json().get("id") or me.json().get("user", {}).get("id")
    return headers, uname, uid, email


def ws_create(client, h, name="Test WS", **kw):
    body = {"name": name}
    body.update(kw)
    r = client.post("/api/v1/workspaces", json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def ws_id(w):
    return w["id"]


def add_member_direct(db_session, workspace_id, user_id, role="member"):
    """Insert an active membership directly (test setup shortcut)."""
    from models.workspace import WorkspaceMember
    db_session.add(WorkspaceMember(
        workspace_id=workspace_id, user_id=user_id, role=role,
        status=WsMemberStatus.ACTIVE.value))
    db_session.commit()


def make_doc(db_session, owner_id, name="Doc"):
    d = SharedDocument(
        owner_user_id=owner_id, doc_type="text",
        filename=f"{name}.txt", display_name=name,
        mime_type="text/plain", size_bytes=10,
        status=DocumentStatus.ACTIVE.value)
    db_session.add(d)
    db_session.commit()
    return d


# ================================================================
# Lifecycle
# ================================================================

def test_create_and_list(client, register_user):
    h, u, uid, _ = make_user(client, register_user, "wl")
    w = ws_create(client, h, "Math Department",
                  description="Year 2 math")
    assert w["slug"] == "math-department"
    assert w["role"] == "owner"
    assert w["member_count"] == 1
    items = client.get("/api/v1/workspaces", headers=h).json()["items"]
    assert any(i["id"] == w["id"] for i in items)
    d = client.get(f"/api/v1/workspaces/{w['id']}", headers=h)
    assert d.status_code == 200
    assert d.json()["name"] == "Math Department"


def test_slug_dedup(client, register_user):
    h, *_ = make_user(client, register_user, "ws")
    a = ws_create(client, h, "Same Name")
    b = ws_create(client, h, "Same Name")
    assert a["slug"] != b["slug"]


def test_nonmember_cannot_read(client, register_user):
    h1, *_ = make_user(client, register_user, "wn1")
    h2, *_ = make_user(client, register_user, "wn2")
    w = ws_create(client, h1)
    r = client.get(f"/api/v1/workspaces/{w['id']}", headers=h2)
    assert r.status_code == 403
    r = client.get("/api/v1/workspaces", headers=h2)
    assert all(i["id"] != w["id"] for i in r.json()["items"])


def test_rename_update(client, register_user):
    h, *_ = make_user(client, register_user, "wr")
    w = ws_create(client, h)
    r = client.patch(f"/api/v1/workspaces/{w['id']}", headers=h,
                     json={"name": "Renamed", "description": "new"})
    assert r.status_code == 200
    assert r.json()["name"] == "Renamed"


def test_archive_restore(client, register_user):
    h, *_ = make_user(client, register_user, "wa")
    w = ws_create(client, h)
    r = client.post(f"/api/v1/workspaces/{w['id']}/archive", headers=h)
    assert r.status_code == 200
    assert r.json()["status"] == "archived"
    # archived → read-only: member update rejected
    r = client.patch(f"/api/v1/workspaces/{w['id']}", headers=h,
                     json={"name": "Nope"})
    assert r.status_code == 409
    r = client.post(f"/api/v1/workspaces/{w['id']}/restore", headers=h)
    assert r.status_code == 200
    assert r.json()["status"] == "active"


def test_transfer_ownership(client, register_user, db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "wt1")
    h2, u2, uid2, _ = make_user(client, register_user, "wt2")
    w = ws_create(client, h1)
    add_member_direct(db_session, w["id"], uid2, "member")
    r = client.post(f"/api/v1/workspaces/{w['id']}/transfer",
                    json={"user": u2}, headers=h1)
    assert r.status_code == 200, r.text
    assert r.json()["role"] == "admin"  # old owner demoted
    d = client.get(f"/api/v1/workspaces/{w['id']}", headers=h2)
    assert d.json()["role"] == "owner"
    # new owner can now manage; old owner cannot transfer back alone
    # (they are admin now)
    r = client.post(f"/api/v1/workspaces/{w['id']}/transfer",
                    json={"user": u1}, headers=h2)
    assert r.status_code == 200


def test_member_cannot_transfer(client, register_user, db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "wm1")
    h2, u2, uid2, _ = make_user(client, register_user, "wm2")
    h3, u3, uid3, _ = make_user(client, register_user, "wm3")
    w = ws_create(client, h1)
    add_member_direct(db_session, w["id"], uid2, "member")
    add_member_direct(db_session, w["id"], uid3, "member")
    r = client.post(f"/api/v1/workspaces/{w['id']}/transfer",
                    json={"user": u3}, headers=h2)
    assert r.status_code == 403


def test_leave_and_remove(client, register_user, db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "wl1")
    h2, u2, uid2, _ = make_user(client, register_user, "wl2")
    h3, u3, uid3, _ = make_user(client, register_user, "wl3")
    w = ws_create(client, h1)
    add_member_direct(db_session, w["id"], uid2, "member")
    add_member_direct(db_session, w["id"], uid3, "member")
    # member leaves
    r = client.post(f"/api/v1/workspaces/{w['id']}/leave", headers=h2)
    assert r.status_code == 200
    assert client.get(f"/api/v1/workspaces/{w['id']}",
                      headers=h2).status_code == 403
    # owner removes member
    r = client.delete(
        f"/api/v1/workspaces/{w['id']}/members/{u3}", headers=h1)
    assert r.status_code == 200
    assert client.get(f"/api/v1/workspaces/{w['id']}",
                      headers=h3).status_code == 403


def test_owner_cannot_leave(client, register_user):
    h, *_ = make_user(client, register_user, "wlo")
    w = ws_create(client, h)
    r = client.post(f"/api/v1/workspaces/{w['id']}/leave", headers=h)
    assert r.status_code == 400


def test_role_management(client, register_user, db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "wg1")
    h2, u2, uid2, _ = make_user(client, register_user, "wg2")
    w = ws_create(client, h1)
    add_member_direct(db_session, w["id"], uid2, "member")
    # member cannot change roles
    r = client.patch(
        f"/api/v1/workspaces/{w['id']}/members/{u2}/role",
        json={"role": "admin"}, headers=h2)
    assert r.status_code == 403
    # owner promotes
    r = client.patch(
        f"/api/v1/workspaces/{w['id']}/members/{u2}/role",
        json={"role": "admin"}, headers=h1)
    assert r.status_code == 200
    assert r.json()["role"] == "admin"
    # cannot assign owner via role endpoint
    r = client.patch(
        f"/api/v1/workspaces/{w['id']}/members/{u2}/role",
        json={"role": "owner"}, headers=h1)
    assert r.status_code == 400
    # admin cannot remove owner
    r = client.delete(
        f"/api/v1/workspaces/{w['id']}/members/{u1}", headers=h2)
    assert r.status_code == 403


def test_cross_workspace_isolation(client, register_user,
                                   db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "wx1")
    h2, u2, uid2, _ = make_user(client, register_user, "wx2")
    w1 = ws_create(client, h1, "WS One")
    w2 = ws_create(client, h2, "WS Two")
    add_member_direct(db_session, w1["id"], uid2, "viewer")
    # member of w1 cannot touch w2
    assert client.get(f"/api/v1/workspaces/{w2['id']}",
                      headers=h1).status_code == 403
    # project in w2 invisible to w1 member
    p = client.post(f"/api/v1/workspaces/{w2['id']}/projects",
                    json={"name": "P"}, headers=h2)
    assert p.status_code == 201
    pid = p.json()["id"]
    r = client.get(f"/api/v1/workspaces/{w1['id']}/projects/{pid}",
                   headers=h1)
    assert r.status_code == 404


# ================================================================
# Invitations (Phase F integration)
# ================================================================

def _invite_ws(client, h, wsid, email, role="member"):
    r = client.post(f"/api/v1/workspaces/{wsid}/invitations",
                    json={"email": email, "role": role}, headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def test_workspace_invite_accept(client, register_user):
    h1, u1, uid1, _ = make_user(client, register_user, "wi1")
    h2, u2, uid2, email2 = make_user(client, register_user, "wi2")
    w = ws_create(client, h1)
    out = _invite_ws(client, h1, w["id"], email2, "member")
    inv_id = out["id"]
    # recipient sees it
    rec = client.get("/api/v1/invitations/received",
                     headers=h2).json()
    assert any(i["id"] == inv_id for i in rec["items"])
    # no membership yet
    assert client.get(f"/api/v1/workspaces/{w['id']}",
                      headers=h2).status_code == 403
    r = client.post(f"/api/v1/invitations/{inv_id}/accept",
                    headers=h2)
    assert r.status_code == 200, r.text
    d = client.get(f"/api/v1/workspaces/{w['id']}", headers=h2)
    assert d.status_code == 200
    assert d.json()["role"] == "member"


def test_invite_role_escalation_rejected(client, register_user,
                                         db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "we1")
    h2, u2, uid2, email2 = make_user(client, register_user, "we2")
    w = ws_create(client, h1)
    add_member_direct(db_session, w["id"], uid2, "member")
    # member cannot invite at all
    r = client.post(f"/api/v1/workspaces/{w['id']}/invitations",
                    json={"email": "x@example.com", "role": "member"},
                    headers=h2)
    assert r.status_code == 403
    # admin cannot invite admins
    client.patch(f"/api/v1/workspaces/{w['id']}/members/{u2}/role",
                 json={"role": "admin"}, headers=h1)
    h3, u3, uid3, email3 = make_user(client, register_user, "we3")
    r = client.post(f"/api/v1/workspaces/{w['id']}/invitations",
                    json={"email": email3, "role": "admin"},
                    headers=h2)
    assert r.status_code == 403
    r = client.post(f"/api/v1/workspaces/{w['id']}/invitations",
                    json={"email": email3, "role": "member"},
                    headers=h2)
    assert r.status_code == 201


def test_revoked_invite_cannot_accept(client, register_user):
    h1, u1, uid1, _ = make_user(client, register_user, "wvr")
    h2, u2, uid2, email2 = make_user(client, register_user, "wvt")
    w = ws_create(client, h1)
    out = _invite_ws(client, h1, w["id"], email2)
    inv_id = out["id"]
    r = client.delete(
        f"/api/v1/workspaces/{w['id']}/invitations/{inv_id}",
        headers=h1)
    assert r.status_code == 200
    r = client.post(f"/api/v1/invitations/{inv_id}/accept",
                    headers=h2)
    assert r.status_code == 409
    assert client.get(f"/api/v1/workspaces/{w['id']}",
                      headers=h2).status_code == 403


def test_invite_list_and_revoke_others(client, register_user):
    h1, *_ = make_user(client, register_user, "vil")
    h2, *_ = make_user(client, register_user, "vin")
    w = ws_create(client, h1)
    out = _invite_ws(client, h1, w["id"], "pending@example.com")
    items = client.get(f"/api/v1/workspaces/{w['id']}/invitations",
                       headers=h1).json()["items"]
    assert any(i["id"] == out["id"] for i in items)
    # non-member cannot list
    r = client.get(f"/api/v1/workspaces/{w['id']}/invitations",
                   headers=h2)
    assert r.status_code == 403


# ================================================================
# Projects
# ================================================================

def test_project_crud(client, register_user, db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "wp1")
    h2, u2, uid2, _ = make_user(client, register_user, "wp2")
    w = ws_create(client, h1)
    add_member_direct(db_session, w["id"], uid2, "member")
    r = client.post(f"/api/v1/workspaces/{w['id']}/projects",
                    json={"name": "Geometry", "description": "d"},
                    headers=h1)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["slug"] == "geometry"
    # member cannot create project
    r = client.post(f"/api/v1/workspaces/{w['id']}/projects",
                    json={"name": "Nope"}, headers=h2)
    assert r.status_code == 403
    # member can view
    r = client.get(f"/api/v1/workspaces/{w['id']}/projects",
                   headers=h2)
    assert any(i["id"] == p["id"] for i in r.json()["items"])
    # admin (promote h2) can update
    client.patch(f"/api/v1/workspaces/{w['id']}/members/{u2}/role",
                 json={"role": "admin"}, headers=h1)
    r = client.patch(
        f"/api/v1/workspaces/{w['id']}/projects/{p['id']}",
        json={"name": "Geometry 2"}, headers=h2)
    assert r.status_code == 200
    # archive + restore
    r = client.post(
        f"/api/v1/workspaces/{w['id']}/projects/{p['id']}/archive",
        headers=h1)
    assert r.json()["status"] == "archived"
    r = client.patch(
        f"/api/v1/workspaces/{w['id']}/projects/{p['id']}",
        json={"name": "X"}, headers=h1)
    assert r.status_code == 409
    r = client.post(
        f"/api/v1/workspaces/{w['id']}/projects/{p['id']}/restore",
        headers=h1)
    assert r.json()["status"] == "active"


# ================================================================
# Resources (Share integration)
# ================================================================

def test_resource_link_unlink(client, register_user, db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "wr1")
    h2, u2, uid2, _ = make_user(client, register_user, "wr2")
    w = ws_create(client, h1)
    add_member_direct(db_session, w["id"], uid2, "member")
    doc = make_doc(db_session, uid1, "Shared Doc")
    # non-owner non-editor cannot link
    r = client.post(f"/api/v1/workspaces/{w['id']}/resources",
                    json={"resource_type": "document",
                          "resource_id": doc.id}, headers=h2)
    assert r.status_code == 403
    # owner links
    r = client.post(f"/api/v1/workspaces/{w['id']}/resources",
                    json={"resource_type": "document",
                          "resource_id": doc.id}, headers=h1)
    assert r.status_code == 201, r.text
    rid = r.json()["id"]
    items = client.get(f"/api/v1/workspaces/{w['id']}/resources",
                       headers=h2).json()["items"]
    assert any(i["id"] == rid for i in items)
    # member cannot unlink
    r = client.delete(
        f"/api/v1/workspaces/{w['id']}/resources/{rid}", headers=h2)
    assert r.status_code == 403
    # owner unlinks; original doc untouched
    r = client.delete(
        f"/api/v1/workspaces/{w['id']}/resources/{rid}", headers=h1)
    assert r.status_code == 200
    assert db_session.get(SharedDocument, doc.id) is not None


def test_resource_unsupported_type(client, register_user,
                                   db_session):
    h, *_ = make_user(client, register_user, "wru")
    w = ws_create(client, h)
    r = client.post(f"/api/v1/workspaces/{w['id']}/resources",
                    json={"resource_type": "whiteboard",
                          "resource_id": "x"}, headers=h)
    assert r.status_code == 400


# ================================================================
# Chat integration
# ================================================================

def test_workspace_chat_link_and_removal(client, register_user,
                                         db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "wc1")
    h2, u2, uid2, _ = make_user(client, register_user, "wc2")
    h3, u3, uid3, _ = make_user(client, register_user, "wc3")
    w = ws_create(client, h1)
    add_member_direct(db_session, w["id"], uid2, "member")
    add_member_direct(db_session, w["id"], uid3, "viewer")
    # ensure chat conversation
    r = client.post(f"/api/v1/workspaces/{w['id']}/chat", headers=h1)
    assert r.status_code == 200, r.text
    conv_id = r.json()["conversation_id"]
    # viewer cannot access chat endpoint
    r = client.post(f"/api/v1/workspaces/{w['id']}/chat", headers=h3)
    assert r.status_code == 403
    # member can send
    r = client.post(
        f"/api/v1/chat/conversations/{conv_id}/messages",
        json={"content": "hello ws"}, headers=h2)
    assert r.status_code == 201, r.text
    # remove member from workspace → chat access lost
    client.delete(f"/api/v1/workspaces/{w['id']}/members/{u2}",
                  headers=h1)
    r = client.get(
        f"/api/v1/chat/conversations/{conv_id}/messages", headers=h2)
    assert r.status_code == 403


def test_workspace_chat_sync_on_invite(client, register_user):
    h1, u1, uid1, _ = make_user(client, register_user, "wci1")
    h2, u2, uid2, email2 = make_user(client, register_user, "wci2")
    w = ws_create(client, h1)
    client.post(f"/api/v1/workspaces/{w['id']}/chat", headers=h1)
    out = _invite_ws(client, h1, w["id"], email2)
    client.post(f"/api/v1/invitations/{out['id']}/accept", headers=h2)
    # new member should be in the conv member list
    convs = client.get("/api/v1/chat/conversations",
                       headers=h2).json()
    items = convs if isinstance(convs, list) else convs.get(
        "items", convs.get("conversations", []))
    assert any(c.get("id") and True for c in items)  # conv visible


# ================================================================
# Activity
# ================================================================

def test_activity_timeline(client, register_user, db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "wac")
    w = ws_create(client, h1)
    client.post(f"/api/v1/workspaces/{w['id']}/projects",
                json={"name": "P1"}, headers=h1)
    r = client.get(f"/api/v1/workspaces/{w['id']}/activity",
                   headers=h1)
    assert r.status_code == 200
    actions = [i["action"] for i in r.json()["items"]]
    assert "workspace_created" in actions
    assert "project_created" in actions
    # non-member cannot read activity
    h2, *_ = make_user(client, register_user, "wac2")
    assert client.get(f"/api/v1/workspaces/{w['id']}/activity",
                      headers=h2).status_code == 403


# ================================================================
# Notifications
# ================================================================

def test_invite_notification(client, register_user):
    h1, *_ = make_user(client, register_user, "wn1")
    h2, *_ = make_user(client, register_user, "wn2")
    w = ws_create(client, h1)
    me2 = client.get("/api/v1/auth/me", headers=h2).json()
    email2 = me2.get("email")
    _invite_ws(client, h1, w["id"], email2)
    notes = client.get("/api/v1/notifications", headers=h2).json()
    items = notes if isinstance(notes, list) else notes.get(
        "items", [])
    assert any("invitation" in (n.get("title") or "").lower()
               or "workspace" in (n.get("body") or "").lower()
               for n in items)


# ================================================================
# Admin overview
# ================================================================

@pytest.fixture()
def admin_headers(client, db_session):
    from services import admin_auth_service as aas
    res = aas.provision_admin(db_session, "wsadmin@example.com",
                              "Str0ng!Passw0rd", "WS Admin")
    assert res.ok, res.message
    db_session.commit()
    r = client.post("/api/v1/admin/auth/login", json={
        "email": "wsadmin@example.com",
        "password": "Str0ng!Passw0rd"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_admin_workspace_overview(client, register_user,
                                  admin_headers):
    h, *_ = make_user(client, register_user, "wad")
    ws_create(client, h, "Admin Visible WS")
    r = client.get("/api/v1/admin/workspaces/overview",
                   headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["workspaces_total"] >= 1
    r = client.get("/api/v1/admin/workspaces?q=Admin+Visible",
                   headers=admin_headers)
    assert r.status_code == 200
    assert any("Admin Visible" in i["name"]
               for i in r.json()["items"])


def test_admin_suspend_restore(client, register_user, admin_headers):
    h, *_ = make_user(client, register_user, "was")
    w = ws_create(client, h)
    r = client.post(f"/api/v1/admin/workspaces/{w['id']}/suspend",
                    json={"reason": "policy review"},
                    headers=admin_headers)
    assert r.status_code == 200
    assert r.json()["status"] == "suspended"
    # suspended workspace denies member access
    assert client.get(f"/api/v1/workspaces/{w['id']}",
                      headers=h).status_code == 403
    r = client.post(f"/api/v1/admin/workspaces/{w['id']}/restore",
                    headers=admin_headers)
    assert r.status_code == 200
    assert client.get(f"/api/v1/workspaces/{w['id']}",
                      headers=h).status_code == 200


def test_admin_endpoints_require_admin(client, register_user):
    h, *_ = make_user(client, register_user, "wan")
    r = client.get("/api/v1/admin/workspaces/overview", headers=h)
    assert r.status_code in (401, 403)
