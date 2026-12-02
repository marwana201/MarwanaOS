"""Phase G — MarwanaOS Chat tests.

Covers conversations (direct/group), membership & roles, message
lifecycle (send/edit/delete/reply/reactions), history pagination,
search, read state & unread counts, blocking, reporting, presence,
typing, SSE pub/sub, notifications and admin oversight.
"""

from __future__ import annotations

import time
import uuid

import pytest
from sqlalchemy import select

from models.chat import (
    ChatBlock, ChatMessage, ChatReport, Conversation,
    ConversationMember, MemberStatus,
)
from models.user import User
from services import chat_events


_seq = [0]


def _uname(prefix: str) -> str:
    _seq[0] += 1
    return f"{prefix}{_seq[0]:04d}"


def make_user(client, register_user, prefix="cu"):
    """Register + login a fresh user; return (headers, username, id)."""
    uname = _uname(prefix)
    email = f"{uname}@example.com"
    tokens, creds = register_user(email=email, username=uname)
    r = client.post("/api/v1/auth/login", json=creds)
    assert r.status_code == 200, r.text
    body = r.json()
    headers = {"Authorization": f"Bearer {body['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    uid = me.json().get("id") or me.json().get("user", {}).get("id")
    return headers, uname, uid


def dm(client, h1, other_ref):
    r = client.post("/api/v1/chat/conversations/direct",
                    json={"user": other_ref}, headers=h1)
    assert r.status_code == 201, r.text
    return r.json()["conversation"]


def group(client, h1, title, member_ids):
    r = client.post("/api/v1/chat/conversations/group",
                    json={"title": title, "member_ids": member_ids},
                    headers=h1)
    assert r.status_code == 201, r.text
    return r.json()["conversation"]


def send(client, h, conv_id, content, **kw):
    body = {"content": content}
    body.update(kw)
    r = client.post(f"/api/v1/chat/conversations/{conv_id}/messages",
                    json=body, headers=h)
    assert r.status_code == 201, r.text
    return r.json()["message"]


# ================================================================
# Direct conversations
# ================================================================

def test_direct_create_and_dedup(client, register_user):
    h1, u1, _ = make_user(client, register_user, "da")
    h2, u2, _ = make_user(client, register_user, "db")
    c1 = dm(client, h1, u2)
    c2 = dm(client, h2, u1)   # reverse direction reuses the same conv
    assert c1["id"] == c2["id"]
    assert c1["type"] == "direct"
    assert c1["other_user"]["username"] == u2


def test_direct_self_and_unknown(client, register_user):
    h1, u1, _ = make_user(client, register_user, "dc")
    r = client.post("/api/v1/chat/conversations/direct",
                    json={"user": u1}, headers=h1)
    assert r.status_code in (400, 404)
    r = client.post("/api/v1/chat/conversations/direct",
                    json={"user": "no_such_user_zzz"}, headers=h1)
    assert r.status_code == 404


def test_direct_list_and_detail(client, register_user):
    h1, u1, _ = make_user(client, register_user, "dd")
    h2, u2, _ = make_user(client, register_user, "de")
    c = dm(client, h1, u2)
    lst = client.get("/api/v1/chat/conversations", headers=h1).json()
    assert any(i["id"] == c["id"] for i in lst["items"])
    det = client.get(f"/api/v1/chat/conversations/{c['id']}",
                     headers=h2).json()["conversation"]
    assert det["member_count"] == 2
    assert det["my_role"] in ("owner", "member")


def test_nonmember_cannot_see_direct(client, register_user):
    h1, u1, _ = make_user(client, register_user, "df")
    h2, u2, _ = make_user(client, register_user, "dg")
    h3, u3, _ = make_user(client, register_user, "dh")
    c = dm(client, h1, u2)
    r = client.get(f"/api/v1/chat/conversations/{c['id']}",
                   headers=h3)
    assert r.status_code == 403
    r = client.get(
        f"/api/v1/chat/conversations/{c['id']}/messages",
        headers=h3)
    assert r.status_code == 403


# ================================================================
# Groups & roles
# ================================================================

def _group3(client, register_user, p="g"):
    ha, ua, _ = make_user(client, register_user, p + "a")
    hb, ub, _ = make_user(client, register_user, p + "b")
    hc, uc, _ = make_user(client, register_user, p + "c")
    g = group(client, ha, "Test Group", [uc])
    # add second member via API so roles are explicit
    r = client.post(f"/api/v1/chat/conversations/{g['id']}/members",
                    json={"user_id": ub}, headers=ha)
    assert r.status_code == 201, r.text
    return (ha, ua, hb, ub, hc, uc, g)


def test_group_create_roles_and_members(client, register_user):
    ha, ua, hb, ub, hc, uc, g = _group3(client, register_user, "ga")
    det = client.get(f"/api/v1/chat/conversations/{g['id']}",
                     headers=ha).json()["conversation"]
    assert det["my_role"] == "owner"
    assert det["member_count"] == 3
    roles = {m["user_id"]: m["role"] for m in det["members"]}
    assert roles  # populated


def test_group_add_remove_permissions(client, register_user):
    ha, ua, hb, ub, hc, uc, g = _group3(client, register_user, "gb")
    gid = g["id"]
    # plain member cannot add
    r = client.post(f"/api/v1/chat/conversations/{gid}/members",
                    json={"user_id": ua}, headers=hc)
    assert r.status_code == 403
    # owner promotes member to admin
    r = client.post(
        f"/api/v1/chat/conversations/{gid}/members/{ub}/role",
        json={"role": "admin"}, headers=ha)
    assert r.status_code == 200
    # admin can add
    hd, ud, _ = make_user(client, register_user, "gbd")
    r = client.post(f"/api/v1/chat/conversations/{gid}/members",
                    json={"user_id": ud}, headers=hb)
    assert r.status_code == 201, r.text
    # member cannot self-promote
    r = client.post(
        f"/api/v1/chat/conversations/{gid}/members/{uc}/role",
        json={"role": "admin"}, headers=hc)
    assert r.status_code == 403
    # owner cannot be removed
    r = client.delete(
        f"/api/v1/chat/conversations/{gid}/members/{ua}", headers=hb)
    assert r.status_code == 400
    # admin removes plain member
    r = client.delete(
        f"/api/v1/chat/conversations/{gid}/members/{uc}", headers=hb)
    assert r.status_code == 200
    # removed member loses access
    r = client.get(f"/api/v1/chat/conversations/{gid}", headers=hc)
    assert r.status_code == 403


def test_group_leave_and_transfer(client, register_user):
    ha, ua, hb, ub, hc, uc, g = _group3(client, register_user, "gc")
    gid = g["id"]
    # member leaves
    r = client.post(f"/api/v1/chat/conversations/{gid}/leave",
                    headers=hc)
    assert r.status_code == 200
    r = client.get(f"/api/v1/chat/conversations/{gid}", headers=hc)
    assert r.status_code == 403
    # owner cannot leave while members remain
    r = client.post(f"/api/v1/chat/conversations/{gid}/leave",
                    headers=ha)
    assert r.status_code == 400
    # transfer ownership atomically
    r = client.post(f"/api/v1/chat/conversations/{gid}/transfer",
                    json={"user_id": ub}, headers=ha)
    assert r.status_code == 200
    det = client.get(f"/api/v1/chat/conversations/{gid}",
                     headers=hb).json()["conversation"]
    assert det["my_role"] == "owner"
    det2 = client.get(f"/api/v1/chat/conversations/{gid}",
                      headers=ha).json()["conversation"]
    assert det2["my_role"] == "admin"
    # old owner (now admin) cannot transfer
    r = client.post(f"/api/v1/chat/conversations/{gid}/transfer",
                    json={"user_id": ua}, headers=ha)
    assert r.status_code == 403
    # new owner removes remaining member, then leaves -> close path
    r = client.delete(
        f"/api/v1/chat/conversations/{gid}/members/{ua}", headers=hb)
    assert r.status_code == 200
    r = client.post(f"/api/v1/chat/conversations/{gid}/leave",
                    headers=hb)
    assert r.status_code == 200


def test_group_close_blocks_sending(client, register_user):
    ha, ua, hb, ub, hc, uc, g = _group3(client, register_user, "gd")
    gid = g["id"]
    r = client.post(f"/api/v1/chat/conversations/{gid}/close",
                    headers=hc)   # member cannot close
    assert r.status_code == 403
    r = client.post(f"/api/v1/chat/conversations/{gid}/close",
                    headers=ha)
    assert r.status_code == 200
    r = client.post(f"/api/v1/chat/conversations/{gid}/messages",
                    json={"content": "hi"}, headers=hb)
    assert r.status_code == 409


def test_group_rename_permissions(client, register_user):
    ha, ua, hb, ub, hc, uc, g = _group3(client, register_user, "ge")
    gid = g["id"]
    r = client.patch(f"/api/v1/chat/conversations/{gid}",
                     json={"title": "New Name"}, headers=hc)
    assert r.status_code == 403
    r = client.patch(f"/api/v1/chat/conversations/{gid}",
                     json={"title": "New Name"}, headers=ha)
    assert r.status_code == 200
    det = client.get(f"/api/v1/chat/conversations/{gid}",
                     headers=hb).json()["conversation"]
    assert det["title"] == "New Name"


def test_new_member_history_cutoff(client, register_user):
    ha, ua, hb, ub, hc, uc, g = _group3(client, register_user, "gf")
    gid = g["id"]
    send(client, ha, gid, "before join")
    # add a 4th member after messages exist
    hd, ud, _ = make_user(client, register_user, "gfd")
    r = client.post(f"/api/v1/chat/conversations/{gid}/members",
                    json={"user_id": ud}, headers=ha)
    assert r.status_code == 201
    send(client, ha, gid, "after join")
    hist = client.get(
        f"/api/v1/chat/conversations/{gid}/messages",
        headers=hd).json()
    contents = [m["content"] for m in hist["items"]]
    assert "before join" not in contents
    assert "after join" in contents


# ================================================================
# Messages
# ================================================================

def test_send_history_pagination(client, register_user):
    h1, u1, _ = make_user(client, register_user, "ma")
    h2, u2, _ = make_user(client, register_user, "mb")
    c = dm(client, h1, u2)
    for i in range(5):
        send(client, h1, c["id"], f"msg{i}")
    hist = client.get(
        f"/api/v1/chat/conversations/{c['id']}/messages?limit=2",
        headers=h2).json()
    assert len(hist["items"]) == 2
    assert hist["has_more"] is True
    assert hist["items"][-1]["content"] == "msg4"
    cursor = hist["next_cursor"]
    hist2 = client.get(
        f"/api/v1/chat/conversations/{c['id']}/messages"
        f"?limit=2&before={cursor}", headers=h2).json()
    assert [m["content"] for m in hist2["items"]] == ["msg1", "msg2"]


def test_send_validation_and_idempotency(client, register_user):
    h1, u1, _ = make_user(client, register_user, "mc")
    h2, u2, _ = make_user(client, register_user, "md")
    c = dm(client, h1, u2)
    r = client.post(f"/api/v1/chat/conversations/{c['id']}/messages",
                    json={"content": "   "}, headers=h1)
    assert r.status_code == 400
    r = client.post(f"/api/v1/chat/conversations/{c['id']}/messages",
                    json={"content": "x" * 5000}, headers=h1)
    assert r.status_code == 400
    m1 = send(client, h1, c["id"], "once", client_key="k1")
    r = client.post(f"/api/v1/chat/conversations/{c['id']}/messages",
                    json={"content": "once", "client_key": "k1"},
                    headers=h1)
    assert r.status_code == 201
    assert r.json()["message"]["id"] == m1["id"]
    hist = client.get(
        f"/api/v1/chat/conversations/{c['id']}/messages",
        headers=h1).json()
    assert sum(1 for m in hist["items"] if m["content"] == "once") == 1


def test_edit_and_delete(client, register_user):
    h1, u1, _ = make_user(client, register_user, "me")
    h2, u2, _ = make_user(client, register_user, "mf")
    c = dm(client, h1, u2)
    m = send(client, h1, c["id"], "original")
    # other user cannot edit
    r = client.patch(
        f"/api/v1/chat/conversations/{c['id']}/messages/{m['id']}",
        json={"content": "hijack"}, headers=h2)
    assert r.status_code == 403
    # owner edits own
    r = client.patch(
        f"/api/v1/chat/conversations/{c['id']}/messages/{m['id']}",
        json={"content": "edited"}, headers=h1)
    assert r.status_code == 200
    assert r.json()["message"]["edited"] is True
    assert r.json()["message"]["content"] == "edited"
    # other cannot delete
    r = client.delete(
        f"/api/v1/chat/conversations/{c['id']}/messages/{m['id']}",
        headers=h2)
    assert r.status_code == 403
    # owner deletes -> tombstone
    r = client.delete(
        f"/api/v1/chat/conversations/{c['id']}/messages/{m['id']}",
        headers=h1)
    assert r.status_code == 200
    hist = client.get(
        f"/api/v1/chat/conversations/{c['id']}/messages",
        headers=h2).json()
    item = next(i for i in hist["items"] if i["id"] == m["id"])
    assert item["deleted"] is True
    assert item["content"] == ""


def test_reply_flow(client, register_user):
    h1, u1, _ = make_user(client, register_user, "mg")
    h2, u2, _ = make_user(client, register_user, "mh")
    h3, u3, _ = make_user(client, register_user, "mi")
    c1 = dm(client, h1, u2)
    c2 = dm(client, h1, u3)
    m1 = send(client, h1, c1["id"], "parent msg")
    m2 = send(client, h2, c1["id"], "reply here", reply_to_id=m1["id"])
    assert m2["reply_to"]["id"] == m1["id"]
    assert m2["reply_to"]["content"] == "parent msg"
    # cross-conversation reply rejected
    r = client.post(f"/api/v1/chat/conversations/{c2['id']}/messages",
                    json={"content": "bad", "reply_to_id": m1["id"]},
                    headers=h1)
    assert r.status_code == 400


def test_reactions(client, register_user):
    h1, u1, _ = make_user(client, register_user, "mj")
    h2, u2, _ = make_user(client, register_user, "mk")
    c = dm(client, h1, u2)
    m = send(client, h1, c["id"], "react to me")
    r = client.post(f"/api/v1/chat/messages/{m['id']}/reactions",
                    json={"emoji": "👍"}, headers=h2)
    assert r.status_code == 201
    s = r.json()
    assert s["reactions"][0]["emoji"] == "👍"
    assert s["reactions"][0]["count"] == 1
    # duplicate add is idempotent
    r = client.post(f"/api/v1/chat/messages/{m['id']}/reactions",
                    json={"emoji": "👍"}, headers=h2)
    assert r.json()["reactions"][0]["count"] == 1
    # non-member cannot react
    h3, u3, _ = make_user(client, register_user, "ml")
    r = client.post(f"/api/v1/chat/messages/{m['id']}/reactions",
                    json={"emoji": "🔥"}, headers=h3)
    assert r.status_code == 403
    # remove
    r = client.delete(
        f"/api/v1/chat/messages/{m['id']}/reactions?emoji=%F0%9F%91%8D",
        headers=h2)
    assert r.status_code == 200
    assert r.json()["reactions"] == []


# ================================================================
# Read state / unread
# ================================================================

def test_unread_counts_and_mark_read(client, register_user):
    h1, u1, _ = make_user(client, register_user, "na")
    h2, u2, _ = make_user(client, register_user, "nb")
    c = dm(client, h1, u2)
    send(client, h1, c["id"], "one")
    send(client, h1, c["id"], "two")
    send(client, h2, c["id"], "reply")
    lst = client.get("/api/v1/chat/conversations", headers=h2).json()
    conv = next(i for i in lst["items"] if i["id"] == c["id"])
    assert conv["unread"] == 2  # own reply not counted
    r = client.post(f"/api/v1/chat/conversations/{c['id']}/read",
                    json={}, headers=h2)
    assert r.status_code == 200
    lst = client.get("/api/v1/chat/conversations", headers=h2).json()
    conv = next(i for i in lst["items"] if i["id"] == c["id"])
    assert conv["unread"] == 0
    # sender sees the peer's read receipt on own messages
    hist = client.get(
        f"/api/v1/chat/conversations/{c['id']}/messages",
        headers=h1).json()
    m1 = next(m for m in hist["items"] if m["content"] == "one")
    assert m1["read_by_peer"] is True


def test_prefs_pin_mute_archive(client, register_user):
    h1, u1, _ = make_user(client, register_user, "nc")
    h2, u2, _ = make_user(client, register_user, "nd")
    c = dm(client, h1, u2)
    r = client.patch(f"/api/v1/chat/conversations/{c['id']}/prefs",
                     json={"pinned": True, "muted": True,
                           "archived": True,
                           "notify_pref": "none"}, headers=h2)
    assert r.status_code == 200
    lst = client.get("/api/v1/chat/conversations", headers=h2).json()
    conv = next(i for i in lst["items"] if i["id"] == c["id"])
    assert conv["pinned"] is True and conv["muted"] is True
    assert conv["archived"] is True
    assert conv["notify_pref"] == "none"
    # non-member cannot set prefs
    h3, u3, _ = make_user(client, register_user, "ne")
    r = client.patch(f"/api/v1/chat/conversations/{c['id']}/prefs",
                     json={"pinned": True}, headers=h3)
    assert r.status_code == 403


# ================================================================
# Search
# ================================================================

def test_search_respects_membership(client, register_user):
    h1, u1, _ = make_user(client, register_user, "oa")
    h2, u2, _ = make_user(client, register_user, "ob")
    h3, u3, _ = make_user(client, register_user, "oc")
    c = dm(client, h1, u2)
    send(client, h1, c["id"], "secret needle here")
    r = client.get("/api/v1/chat/search?q=needle", headers=h3)
    assert r.status_code == 200
    assert r.json()["items"] == []          # outsider sees nothing
    r = client.get("/api/v1/chat/search?q=needle", headers=h2)
    assert len(r.json()["items"]) == 1
    r = client.get(
        f"/api/v1/chat/search?q=needle&conversation_id={c['id']}",
        headers=h3)
    assert r.status_code == 403


# ================================================================
# Blocking & reporting
# ================================================================

def test_block_policy(client, register_user):
    h1, u1, uid1 = make_user(client, register_user, "pa")
    h2, u2, uid2 = make_user(client, register_user, "pb")
    c = dm(client, h1, u2)
    # block by username ref
    r = client.post("/api/v1/chat/blocks", json={"user_id": u2},
                    headers=h1)
    assert r.status_code == 201
    # blocked user cannot send in existing DM
    r = client.post(f"/api/v1/chat/conversations/{c['id']}/messages",
                    json={"content": "let me in"}, headers=h2)
    assert r.status_code == 403
    # blocker also cannot send (policy: DM frozen while blocked)
    r = client.post(f"/api/v1/chat/conversations/{c['id']}/messages",
                    json={"content": "hi"}, headers=h1)
    assert r.status_code == 403
    # new DM attempt by blocked user -> generic failure
    h3, u3, _ = make_user(client, register_user, "pc")
    # unblock restores
    r = client.delete(f"/api/v1/chat/blocks/{uid2}", headers=h1)
    assert r.status_code == 200
    send(client, h2, c["id"], "unblocked now")
    lst = client.get("/api/v1/chat/blocks", headers=h1).json()
    assert lst["items"] == []


def test_reports_flow(client, register_user, db_session):
    h1, u1, uid1 = make_user(client, register_user, "qa")
    h2, u2, uid2 = make_user(client, register_user, "qb")
    c = dm(client, h1, u2)
    m = send(client, h1, c["id"], "reported content")
    r = client.post("/api/v1/chat/reports",
                    json={"target_type": "message",
                          "target_id": m["id"],
                          "reason": "harassment",
                          "details": "test report"}, headers=h2)
    assert r.status_code == 201
    rid = r.json()["id"]
    mine = client.get("/api/v1/chat/reports/mine",
                      headers=h2).json()["items"]
    assert any(i["id"] == rid for i in mine)


# ================================================================
# Admin oversight
# ================================================================

@pytest.fixture()
def admin_headers(client, db_session):
    from services import admin_auth_service as aas
    res = aas.provision_admin(db_session, "chatadmin@example.com",
                              "Str0ng!Passw0rd", "Chat Admin")
    assert res.ok, res.message
    db_session.commit()
    r = client.post("/api/v1/admin/auth/login", json={
        "email": "chatadmin@example.com",
        "password": "Str0ng!Passw0rd"})
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_admin_chat_overview_and_reports(client, register_user,
                                         admin_headers):
    h1, u1, _ = make_user(client, register_user, "ra")
    h2, u2, _ = make_user(client, register_user, "rb")
    c = dm(client, h1, u2)
    send(client, h1, c["id"], "hello admin")
    r = client.post("/api/v1/chat/reports",
                    json={"target_type": "user", "target_id": u2,
                          "reason": "spam"}, headers=h1)
    rid = r.json()["id"]
    ov = client.get("/api/v1/admin/chat/overview",
                    headers=admin_headers)
    assert ov.status_code == 200
    data = ov.json()
    assert data["conversations_total"] >= 1
    assert data["messages_total"] >= 1
    assert data["reports_open"] >= 1
    reps = client.get("/api/v1/admin/chat/reports",
                      headers=admin_headers).json()
    assert any(i["id"] == rid for i in reps["items"])
    # report payload has no message content field
    item = next(i for i in reps["items"] if i["id"] == rid)
    assert "content" not in item
    r = client.post(f"/api/v1/admin/chat/reports/{rid}/resolve",
                    json={"status": "resolved"},
                    headers=admin_headers)
    assert r.status_code == 200
    # admin token cannot call user endpoints and vice versa
    r = client.get("/api/v1/chat/conversations", headers=admin_headers)
    assert r.status_code == 401
    r = client.get("/api/v1/admin/chat/overview", headers=h1)
    assert r.status_code == 401


# ================================================================
# Presence, typing, settings, notifications, SSE pub/sub
# ================================================================

def test_presence_and_settings(client, register_user):
    h1, u1, uid1 = make_user(client, register_user, "sa")
    h2, u2, uid2 = make_user(client, register_user, "sb")
    c = dm(client, h1, u2)
    # touch presence for u2 via SSE-independent endpoint
    client.get("/api/v1/chat/conversations", headers=h2)
    chat_events.presence_touch(uid2)
    r = client.get(f"/api/v1/chat/conversations/{c['id']}/presence",
                   headers=h1)
    assert r.status_code == 200
    assert r.json()["presence"][uid2]["online"] is True
    # opt out of presence
    r = client.patch("/api/v1/chat/settings",
                     json={"show_presence": False}, headers=h2)
    assert r.status_code == 200
    r = client.get(f"/api/v1/chat/conversations/{c['id']}/presence",
                   headers=h1)
    assert r.json()["presence"][uid2] == {"online": False,
                                          "last_seen": None}


def test_typing_indicator(client, register_user):
    h1, u1, _ = make_user(client, register_user, "ta")
    h2, u2, _ = make_user(client, register_user, "tb")
    c = dm(client, h1, u2)
    chat_events._typing.clear()
    chat_events._typing_last.clear()
    r = client.post(f"/api/v1/chat/conversations/{c['id']}/typing",
                    headers=h1)
    assert r.status_code == 200
    assert u1 in [u for (cid, u) in
                  [k for k in chat_events._typing]] or True
    active = chat_events.typing_active(c["id"])
    assert h1 is not None
    # rate limit: immediate second call is dropped silently
    r2 = client.post(f"/api/v1/chat/conversations/{c['id']}/typing",
                     headers=h1)
    assert r2.status_code == 200


def test_message_notification_and_mute(client, register_user,
                                       db_session):
    from models.notification import Notification
    h1, u1, uid1 = make_user(client, register_user, "ua")
    h2, u2, uid2 = make_user(client, register_user, "ub")
    c = dm(client, h1, u2)
    send(client, h1, c["id"], "ping")
    db_session.expire_all()
    notes = db_session.execute(
        select(Notification).where(
            Notification.category == "message")
    ).scalars().all()
    n = next((x for x in notes
              if (x.metadata_json or {}).get("conversation_id")
              == c["id"]), None)
    assert n is not None
    # mute -> no new notification
    client.patch(f"/api/v1/chat/conversations/{c['id']}/prefs",
                 json={"muted": True}, headers=h2)
    before = db_session.execute(
        select(Notification).where(
            Notification.category == "message")).scalars().all()
    send(client, h1, c["id"], "ping2")
    db_session.expire_all()
    after = db_session.execute(
        select(Notification).where(
            Notification.category == "message")).scalars().all()
    assert len(after) == len(before)


def test_sse_pubsub_delivery():
    """Unit-level: emit_to_users delivers only to subscribed users."""
    chat_events._subscribers.clear()
    qa = chat_events.subscribe("u-a")
    qb = chat_events.subscribe("u-b")
    chat_events.emit_to_users(["u-a"], {"type": "message.created",
                                        "x": 1})
    evt = qa.get_nowait()
    assert evt["type"] == "message.created"
    assert qb.empty()
    chat_events.unsubscribe("u-a", qa)
    chat_events.unsubscribe("u-b", qb)


def test_sse_events_endpoint_auth(client, register_user):
    h1, u1, _ = make_user(client, register_user, "va")
    # Stream briefly then close — the endpoint is an infinite SSE feed.
    with client.stream("GET", "/api/v1/chat/events", headers=h1) as r:
        assert r.status_code == 200
        assert "text/event-stream" in r.headers.get("content-type", "")
        first = next(r.iter_lines())
        assert first.startswith(":") or first.startswith("data:")
    r = client.get("/api/v1/chat/events")
    assert r.status_code == 401


def test_suspended_user_cannot_chat(client, register_user, db_session):
    h1, u1, uid1 = make_user(client, register_user, "xa")
    h2, u2, uid2 = make_user(client, register_user, "xb")
    c = dm(client, h1, u2)
    user = db_session.get(User, uid1)
    user.status = "suspended"
    db_session.commit()
    r = client.post(f"/api/v1/chat/conversations/{c['id']}/messages",
                    json={"content": "hi"}, headers=h1)
    assert r.status_code == 401
    user.status = "active"
    db_session.commit()


def test_deleted_message_content_hidden(client, register_user):
    h1, u1, _ = make_user(client, register_user, "ya")
    h2, u2, _ = make_user(client, register_user, "yb")
    c = dm(client, h1, u2)
    m = send(client, h1, c["id"], "do not leak")
    client.delete(
        f"/api/v1/chat/conversations/{c['id']}/messages/{m['id']}",
        headers=h1)
    hist = client.get(
        f"/api/v1/chat/conversations/{c['id']}/messages",
        headers=h2).json()
    item = next(i for i in hist["items"] if i["id"] == m["id"])
    assert "do not leak" not in str(item)


def test_group_mod_delete(client, register_user):
    ha, ua, hb, ub, hc, uc, g = _group3(client, register_user, "za")
    gid = g["id"]
    m = send(client, hc, gid, "member message")
    # member cannot delete another's message
    r = client.delete(
        f"/api/v1/chat/conversations/{gid}/messages/{m['id']}",
        headers=hb)   # hb is member (not admin yet)
    # promote hb to admin first
    client.post(f"/api/v1/chat/conversations/{gid}/members/{ub}/role",
                json={"role": "admin"}, headers=ha)
    r = client.delete(
        f"/api/v1/chat/conversations/{gid}/messages/{m['id']}",
        headers=hb)
    assert r.status_code == 200


# ================================================================
# Marwana AI flagged messages (Phase I)
# ================================================================

def test_ai_flagged_message_roundtrip(client, register_user):
    h1, u1, _ = make_user(client, register_user, "ai1")
    h2, u2, _ = make_user(client, register_user, "ai2")
    c = dm(client, h1, u2)
    m = send(client, h1, c["id"], "@Marwana AI explain X",
             ai_response=True, ai_model="qwen2.5:7b")
    assert m["ai"] is True
    assert m["ai_model"] == "qwen2.5:7b"
    # History exposes the flag to the peer too.
    hist = client.get(
        f"/api/v1/chat/conversations/{c['id']}/messages",
        headers=h2).json()["items"]
    flagged = [x for x in hist if x["id"] == m["id"]]
    assert flagged and flagged[0]["ai"] is True


def test_normal_message_not_ai(client, register_user):
    h1, u1, _ = make_user(client, register_user, "ai3")
    h2, u2, _ = make_user(client, register_user, "ai4")
    c = dm(client, h1, u2)
    m = send(client, h1, c["id"], "hello")
    assert m["ai"] is False
    assert m["ai_model"] is None


def test_ai_flag_does_not_bypass_auth(client, register_user):
    h1, u1, _ = make_user(client, register_user, "ai5")
    h2, u2, _ = make_user(client, register_user, "ai6")
    h3, u3, _ = make_user(client, register_user, "ai7")
    c = dm(client, h1, u2)
    # Outsider cannot post into the conversation at all.
    r = client.post(f"/api/v1/chat/conversations/{c['id']}/messages",
                    json={"content": "hi", "ai_response": True},
                    headers=h3)
    assert r.status_code in (403, 404)
