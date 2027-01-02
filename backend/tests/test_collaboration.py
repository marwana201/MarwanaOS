"""Phase I — MarwanaOS Real-Time Collaboration tests.

Covers document lifecycle, server-side op validation + sequencing,
idempotency, whiteboard + note operation models, permissions
(incl. revocation), presence, versions/restore, admin overview and
SSE fan-out authorization.
"""

from __future__ import annotations

import base64
import json

import pytest
from sqlalchemy import select

from models.collab import (
    CollabDocument, CollabOperation, CollabSnapshot,
)
from models.share import SharedDocument
from models.user import AccountStatus, User
from models.workspace import WsMemberStatus, WorkspaceMember

_seq = [0]


def _uname(prefix: str) -> str:
    _seq[0] += 1
    return f"{prefix}{_seq[0]:04d}"


def make_user(client, register_user, prefix="cu"):
    uname = _uname(prefix)
    email = f"{uname}@example.com"
    tokens, creds = register_user(email=email, username=uname)
    r = client.post("/api/v1/auth/login", json=creds)
    assert r.status_code == 200, r.text
    headers = {"Authorization": f"Bearer {r.json()['access_token']}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    uid = me.json().get("id") or me.json().get("user", {}).get("id")
    return headers, uname, uid, email


def _mwb(pages: int = 1) -> bytes:
    doc = {"format": "MarwanaOS Whiteboard", "version": 5,
           "id": "doc_test", "title": "T",
           "metadata": {"title": "T"},
           "pages": [{"id": f"p{i}", "objects": [],
                      "background": {"type": "white"}}
                     for i in range(pages)]}
    return json.dumps(doc).encode("utf-8")


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def share_doc(client, h, name="board.mwb"):
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "whiteboard", "filename": name,
        "display_name": name,
        "content_base64": _b64(_mwb())})
    assert r.status_code == 201, r.text
    return r.json()


def collab_create(client, h, **body):
    r = client.post("/api/v1/collaboration/documents",
                    json=body, headers=h)
    return r


def ops(client, h, doc_id, ops, base_revision=None):
    return client.post(f"/api/v1/collaboration/documents/{doc_id}"
                       "/operations",
                       json={"ops": ops, "base_revision": base_revision},
                       headers=h)


def op(oid, otype, payload):
    return {"client_op_id": oid, "type": otype, "payload": payload}


def state(client, h, doc_id):
    r = client.get(f"/api/v1/collaboration/documents/{doc_id}/state",
                   headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def get_ops(client, h, doc_id, after=0):
    r = client.get(f"/api/v1/collaboration/documents/{doc_id}"
                   f"/operations?after_seq={after}", headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def make_workspace(client, h, name="Collab WS"):
    r = client.post("/api/v1/workspaces", json={"name": name},
                    headers=h)
    assert r.status_code == 201, r.text
    return r.json()


def add_ws_member(db_session, ws_id, user_id, role="member"):
    db_session.add(WorkspaceMember(
        workspace_id=ws_id, user_id=user_id, role=role,
        status=WsMemberStatus.ACTIVE.value))
    db_session.commit()


def note_create(client, h, ws_id, **kw):
    body = {"resource_type": "note", "workspace_id": ws_id,
            "title": kw.pop("title", "Shared note")}
    body.update(kw)
    r = collab_create(client, h, **body)
    assert r.status_code == 201, r.text
    return r.json()


# ================================================================
# Whiteboard collaboration
# ================================================================

def test_wb_create_and_state(client, register_user):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    r = collab_create(client, h, resource_type="whiteboard",
                      resource_id=doc["id"])
    assert r.status_code == 201, r.text
    cd = r.json()
    assert cd["resource_type"] == "whiteboard"
    st = state(client, h, cd["id"])
    assert st["revision"] == 0
    assert st["state"]["pages"][0]["id"] == "p0"


def test_join_code_resolves_like_doc_id(client, register_user):
    """WP-COLLAB-E: de korte join-code werkt overal waar doc_id werkt —
    hoofdletter-ongevoelig en '-'-vrij."""
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    code = cd.get("join_code")
    assert code and len(code) == 8
    # state via code (ook lowercase + streepje-tussen blocked)
    st = state(client, h, code.lower())
    assert st["document"]["id"] == cd["id"]
    # ops posten via code — de emit-pad moet cdoc.id gebruiken
    r = ops(client, h, code, [op("c1", "wb.object.upsert",
                              {"page_id": "p0",
                               "object": {"id": "o1", "kind": "rect",
                                          "x": 1, "y": 2,
                                          "width": 3, "height": 4}})],
            base_revision=0)
    assert r.status_code == 200, r.text
    # participants via code
    r = client.get(f"/api/v1/collaboration/documents/{code}"
                   "/participants", headers=h)
    assert r.status_code == 200, r.text


def test_wb_object_ops_apply_and_order(client, register_user):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    rect = {"id": "obj1", "kind": "rectangle", "x": 10, "y": 20,
            "width": 30, "height": 40}
    r = ops(client, h, cd["id"], [
        op("c1", "wb.object.upsert",
           {"page_id": "p0", "object": rect}),
        op("c2", "wb.object.upsert",
           {"page_id": "p0", "object":
            {"id": "obj2", "kind": "stroke",
             "points": [[0, 0], [5, 5]]}}),
    ])
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["revision"] == 2
    assert [a["seq"] for a in body["accepted"]] == [1, 2]
    st = state(client, h, cd["id"])
    objs = st["state"]["pages"][0]["objects"]
    assert {o["id"] for o in objs} == {"obj1", "obj2"}
    # update same object -> replaces in place
    r2 = ops(client, h, cd["id"], [op(
        "c3", "wb.object.upsert",
        {"page_id": "p0", "object": {**rect, "x": 99}})])
    assert r2.json()["revision"] == 3
    objs = state(client, h, cd["id"])["state"]["pages"][0]["objects"]
    assert next(o for o in objs if o["id"] == "obj1")["x"] == 99
    # delete
    ops(client, h, cd["id"], [op("c4", "wb.object.delete",
                                 {"page_id": "p0", "object_id": "obj2"})])
    objs = state(client, h, cd["id"])["state"]["pages"][0]["objects"]
    assert {o["id"] for o in objs} == {"obj1"}


def test_wb_op_rejections(client, register_user):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    r = ops(client, h, cd["id"], [
        op("b1", "wb.object.upsert",
           {"page_id": "nope", "object": {"id": "x", "kind": "rect"}}),
        op("b2", "wb.object.upsert",
           {"page_id": "p0", "object": {"id": "x"}}),  # no kind
        op("b3", "nonsense.op", {"page_id": "p0"}),
        op("b4", "wb.object.upsert",
           {"page_id": "p0", "object": {"id": "ok", "kind": "rect"}}),
    ])
    body = r.json()
    assert body["revision"] == 1
    rej = {x["client_op_id"]: x["code"] for x in body["rejected"]}
    assert rej["b1"] == "page_not_found"
    assert rej["b2"] == "invalid_op"
    assert rej["b3"] == "unsupported_op"
    assert "b4" not in rej


def test_wb_idempotent_client_op_id(client, register_user):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    payload = {"page_id": "p0",
               "object": {"id": "o1", "kind": "rect"}}
    r1 = ops(client, h, cd["id"], [op("same", "wb.object.upsert",
                                      payload)])
    assert r1.json()["revision"] == 1
    r2 = ops(client, h, cd["id"], [op("same", "wb.object.upsert",
                                      payload)])
    a2 = r2.json()["accepted"][0]
    assert a2["seq"] == 1 and a2["duplicate"] is True
    assert r2.json()["revision"] == 1  # no new revision


def test_wb_permissions_and_revocation(client, register_user,
                                       db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "ca")
    h2, u2, uid2, _ = make_user(client, register_user, "cb")
    h3, u3, uid3, _ = make_user(client, register_user, "cc")
    doc = share_doc(client, h1)
    cd = collab_create(client, h1, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    # stranger: no access at all
    r = client.get(f"/api/v1/collaboration/documents/{cd['id']}",
                   headers=h3)
    assert r.status_code == 404
    # stranger cannot even create a collab doc for it (no share perm)
    r = collab_create(client, h3, resource_type="whiteboard",
                      resource_id=doc["id"])
    assert r.status_code == 403
    # share viewer to u2, editor to u3
    doc_id = doc["id"]
    r = client.post(f"/api/v1/share/documents/{doc_id}/shares",
                    headers=h1, json={"recipient": u2,
                                      "permission": "viewer"})
    assert r.status_code == 201, r.text
    r = client.post(f"/api/v1/share/documents/{doc_id}/shares",
                    headers=h1, json={"recipient": u3,
                                      "permission": "editor"})
    assert r.status_code == 201, r.text
    # viewer can read state but not write
    assert state(client, h2, cd["id"])["revision"] == 0
    r = ops(client, h2, cd["id"], [op("v1", "wb.doc.update",
                                     {"title": "no"})])
    assert r.status_code == 403
    # editor can write
    r = ops(client, h3, cd["id"], [op("e1", "wb.doc.update",
                                     {"title": "yes"})])
    assert r.status_code == 200
    assert state(client, h1, cd["id"])["state"]["metadata"]["title"] \
        == "yes"
    # revoke u3's share -> ops now forbidden
    from models.share import DocumentShare
    from datetime import datetime, timezone
    share_rows = db_session.execute(
        select(DocumentShare).where(
            DocumentShare.document_id == doc_id,
            DocumentShare.recipient_user_id == uid3)
    ).scalars().all()
    for s in share_rows:
        s.revoked_at = datetime.now(timezone.utc)
    db_session.commit()
    r = ops(client, h3, cd["id"], [op("e2", "wb.doc.update",
                                     {"title": "nope"})])
    assert r.status_code == 404  # revoked share -> not_found


def test_wb_page_ops(client, register_user):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h, name="multi.mwb")
    # rebuild with 2 pages
    r = client.put(f"/api/v1/share/documents/{doc['id']}/content",
                   headers=h, json={
                       "content_base64": _b64(json.dumps({
                           "format": "MarwanaOS Whiteboard", "version": 5,
                           "id": "d", "metadata": {"title": "T"},
                           "pages": [
                               {"id": "pa", "objects": [],
                                "background": {}},
                               {"id": "pb", "objects": [],
                                "background": {}}]}).encode()),
                       "base_version": 1})
    assert r.status_code == 200, r.text
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    # delete last remaining page must fail
    r = ops(client, h, cd["id"], [
        op("d1", "wb.page.delete", {"page_id": "pa"}),
        op("d2", "wb.page.delete", {"page_id": "pb"}),
        op("d3", "wb.page.upsert",
           {"page": {"id": "pc", "name": "New", "background": {},
                     "objects": []}}),
        op("d4", "wb.page.move", {"page_id": "pc", "to_index": 0}),
    ])
    body = r.json()
    rej = {x["client_op_id"]: x["code"] for x in body["rejected"]}
    assert rej["d2"] == "last_page"
    pages = state(client, h, cd["id"])["state"]["pages"]
    assert [p["id"] for p in pages] == ["pc", "pb"]


def test_wb_share_content_serves_collab_state(client, register_user):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    ops(client, h, cd["id"], [op("s1", "wb.doc.update",
                                 {"title": "Live Title"})])
    # authenticated share content endpoint serves live collab state
    r = client.get(f"/api/v1/share/documents/{doc['id']}/content",
                   headers=h)
    assert r.status_code == 200
    payload = json.loads(base64.b64decode(r.json()["content_base64"]))
    assert payload["metadata"]["title"] == "Live Title"
    # whole-doc save is rejected while collab-managed
    r = client.put(f"/api/v1/share/documents/{doc['id']}/content",
                   headers=h, json={
                       "content_base64": _b64(_mwb()),
                       "base_version": r.json()["version"]})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "collaboration_managed"


# ================================================================
# Notes collaboration (block model)
# ================================================================

def test_note_create_and_block_ops(client, register_user,
                                   db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "na")
    h2, u2, uid2, _ = make_user(client, register_user, "nb")
    ws = make_workspace(client, h1)
    add_ws_member(db_session, ws["id"], uid2, "member")
    cd = note_create(client, h1, ws["id"], title="Lesson notes",
                     note_blocks=[{"content": "intro", "type": "paragraph"}])
    st = state(client, h2, cd["id"])  # member B can read
    assert st["state"]["title"] == "Lesson notes"
    assert len(st["state"]["blocks"]) == 1
    bid = st["state"]["blocks"][0]["id"]
    # B inserts a block after A's block; A updates its own block — merge
    r = ops(client, h2, cd["id"], [op(
        "n1", "note.block.insert",
        {"after_block_id": bid,
         "block": {"content": "B's block"}})])
    assert r.status_code == 200, r.text
    new_bid = r.json()["accepted"][0]["payload"]["block"]["id"]
    ops(client, h1, cd["id"], [op(
        "n2", "note.block.update",
        {"block_id": bid, "content": "intro edited"})])
    st = state(client, h1, cd["id"])["state"]
    assert [b["content"] for b in st["blocks"]] == [
        "intro edited", "B's block"]
    # move B's block to top
    ops(client, h2, cd["id"], [op(
        "n3", "note.block.move",
        {"block_id": new_bid, "after_block_id": None})])
    st = state(client, h1, cd["id"])["state"]
    assert st["blocks"][0]["id"] == new_bid
    # delete
    ops(client, h1, cd["id"], [op("n4", "note.block.delete",
                                 {"block_id": new_bid})])
    assert len(state(client, h1, cd["id"])["state"]["blocks"]) == 1


def test_note_block_conflicts(client, register_user, db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "ca")
    ws = make_workspace(client, h1)
    cd = note_create(client, h1, ws["id"], note_blocks=[])
    r = ops(client, h1, cd["id"], [op(
        "x1", "note.block.update", {"block_id": "ghost",
                                    "content": "hi"})])
    body = r.json()
    assert body["rejected"][0]["code"] == "block_not_found"
    # insert with missing anchor rejected
    r = ops(client, h1, cd["id"], [op(
        "x2", "note.block.insert",
        {"after_block_id": "ghost", "block": {"content": "hi"}})])
    assert r.json()["rejected"][0]["code"] == "anchor_not_found"
    # valid insert then title set
    r = ops(client, h1, cd["id"], [
        op("x3", "note.block.insert",
           {"after_block_id": None, "block": {"content": "first"}}),
        op("x4", "note.title.set", {"title": "New title"}),
    ])
    assert r.json()["revision"] == 2
    st = state(client, h1, cd["id"])["state"]
    assert st["title"] == "New title"
    assert st["blocks"][0]["content"] == "first"


def test_note_requires_workspace_and_role(client, register_user,
                                          db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "wa")
    h2, u2, uid2, _ = make_user(client, register_user, "wb")
    h3, u3, uid3, _ = make_user(client, register_user, "wc")
    # no workspace -> invalid
    r = collab_create(client, h1, resource_type="note",
                      title="orphan")
    assert r.status_code == 400
    ws = make_workspace(client, h1)
    add_ws_member(db_session, ws["id"], uid2, "viewer")
    add_ws_member(db_session, ws["id"], uid3, "member")
    # viewer cannot create a collab note
    r = collab_create(client, h2, resource_type="note",
                      workspace_id=ws["id"], title="v")
    assert r.status_code == 403
    cd = note_create(client, h3, ws["id"], title="m")
    # viewer can read state but not write
    st = state(client, h2, cd["id"])
    assert st["document"]["permission"] == "viewer"
    r = ops(client, h2, cd["id"], [op("v", "note.title.set",
                                     {"title": "x"})])
    assert r.status_code == 403
    # non-member gets 404
    h4, u4, uid4, _ = make_user(client, register_user, "wd")
    r = client.get(f"/api/v1/collaboration/documents/{cd['id']}",
                   headers=h4)
    assert r.status_code == 404
    # cross-workspace isolation (h4 owns ws2 -> already a member there)
    ws2 = make_workspace(client, h4, "Other WS")
    r = client.get(f"/api/v1/collaboration/documents/{cd['id']}",
                   headers=h4)
    assert r.status_code == 404


def test_note_workspace_archived_readonly(client, register_user,
                                          db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "aa")
    ws = make_workspace(client, h1)
    cd = note_create(client, h1, ws["id"], title="t")
    r = client.post(f"/api/v1/workspaces/{ws['id']}/archive",
                    headers=h1)
    assert r.status_code == 200, r.text
    st = state(client, h1, cd["id"])  # still readable
    assert st["revision"] == 0
    r = ops(client, h1, cd["id"], [op("a", "note.title.set",
                                     {"title": "x"})])
    assert r.status_code == 403


def test_suspended_account_denied(client, register_user, db_session):
    h1, u1, uid1, _ = make_user(client, register_user, "sa")
    ws = make_workspace(client, h1)
    cd = note_create(client, h1, ws["id"], title="t")
    user = db_session.get(User, uid1)
    user.status = AccountStatus.SUSPENDED.value
    db_session.commit()
    r = client.get(f"/api/v1/collaboration/documents/{cd['id']}",
                   headers=h1)
    assert r.status_code in (401, 403)  # auth layer or collab layer


# ================================================================
# Versions, presence, ops log, admin
# ================================================================

def test_versions_and_restore(client, register_user):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    ops(client, h, cd["id"], [op("v1", "wb.doc.update",
                                 {"title": "V1 title"})])
    r = client.post(f"/api/v1/collaboration/documents/{cd['id']}"
                    "/versions", json={"label": "first"}, headers=h)
    assert r.status_code == 201, r.text
    ver = r.json()
    ops(client, h, cd["id"], [op("v2", "wb.doc.update",
                                 {"title": "V2 title"})])
    assert state(client, h, cd["id"])["state"]["metadata"]["title"] \
        == "V2 title"
    r = client.post(f"/api/v1/collaboration/documents/{cd['id']}"
                    f"/versions/{ver['id']}/restore", headers=h)
    assert r.status_code == 200, r.text
    new_rev = r.json()["revision"]
    assert new_rev == 3  # restore creates a new revision
    st = state(client, h, cd["id"])
    assert st["state"]["metadata"]["title"] == "V1 title"
    # history preserved: version still listed
    r = client.get(f"/api/v1/collaboration/documents/{cd['id']}"
                   "/versions", headers=h)
    assert any(v["id"] == ver["id"] for v in r.json()["items"])


def test_presence_join_heartbeat_leave(client, register_user):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    r = client.post(f"/api/v1/collaboration/documents/{cd['id']}"
                    "/sessions", json={"state": "editing"},
                    headers=h)
    assert r.status_code == 201, r.text
    sess = r.json()
    assert sess["session_id"]
    parts = sess["participants"]
    assert any(p["user_id"] == uid for p in parts)
    r = client.post(f"/api/v1/collaboration/documents/{cd['id']}"
                    f"/sessions/{sess['session_id']}/heartbeat",
                    json={"state": "editing"}, headers=h)
    assert r.json()["ok"] is True
    r = client.post(f"/api/v1/collaboration/documents/{cd['id']}"
                    f"/sessions/{sess['session_id']}/leave",
                    headers=h)
    assert r.json()["left"] is True
    parts = client.get(f"/api/v1/collaboration/documents/{cd['id']}"
                       "/participants", headers=h).json()
    assert parts["participants"] == []


def test_presence_cursor_heartbeat(client, register_user):
    """WP-COLLAB-A: heartbeat cursor → participants+p cursor+color."""
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    sess = client.post(f"/api/v1/collaboration/documents/{cd['id']}"
                       "/sessions", json={"state": "editing"},
                       headers=h).json()
    sid = sess["session_id"]
    hb = f"/api/v1/collaboration/documents/{cd['id']}/sessions/{sid}/heartbeat"
    cur = {"page": 0, "x": 10.5, "y": -3.25, "zoom": 1.0,
           "tool": "draw"}
    r = client.post(hb, json={"state": "editing", "cursor": cur},
                    headers=h)
    assert r.json()["ok"] is True
    me = [p for p in r.json()["participants"]
          if p["user_id"] == uid][0]
    assert me["cursor"]["x"] == 10.5 and me["cursor"]["page"] == 0
    assert me["color"]
    # participants-endpoint toont dezelfde cursor
    parts = client.get(f"/api/v1/collaboration/documents/{cd['id']}"
                       "/participants", headers=h).json()
    assert parts["participants"][0]["cursor"]["tool"] == "draw"
    # cursor-verandering updatet
    cur2 = dict(cur, x=99.0)
    r = client.post(hb, json={"cursor": cur2}, headers=h)
    me2 = [p for p in r.json()["participants"]
           if p["user_id"] == uid][0]
    assert me2["cursor"]["x"] == 99.0
    # heartbeat zonder cursor behoudt de oude cursor
    r = client.post(hb, json={"state": "editing"}, headers=h)
    me3 = [p for p in r.json()["participants"]
           if p["user_id"] == uid][0]
    assert me3["cursor"]["x"] == 99.0
    # >2KB cursor wordt genegeerd (cursor blijft ongewijzigd)
    big = {"page": 0, "x": 1, "y": 1, "pad": "x" * 3000}
    r = client.post(hb, json={"cursor": big}, headers=h)
    assert r.json()["ok"] is True
    me4 = [p for p in r.json()["participants"]
           if p["user_id"] == uid][0]
    assert me4["cursor"]["x"] == 99.0


def test_ops_catchup_and_resync(client, register_user):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    # push enough ops to trigger an auto snapshot (>200)
    for i in range(5):
        ops(client, h, cd["id"], [
            op(f"bulk{i}_{j}", "wb.doc.update",
               {"title": f"t{i}_{j}"})
            for j in range(50)])
    st = state(client, h, cd["id"])
    assert st["revision"] == 250
    assert st["snapshot_revision"] > 0
    # after_seq below snapshot_revision -> resync required
    r = get_ops(client, h, cd["id"], after=0)
    assert r["resync_required"] is True
    # after_seq at snapshot -> ops tail
    r = get_ops(client, h, cd["id"],
                after=st["snapshot_revision"])
    assert r["resync_required"] is False
    assert all(o["seq"] > st["snapshot_revision"]
               for o in r["ops"])


def test_malformed_and_oversized(client, register_user):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    r = client.post(f"/api/v1/collaboration/documents/{cd['id']}"
                    "/operations", json={"ops": "nope"}, headers=h)
    assert r.status_code == 422
    r = ops(client, h, cd["id"], [op("big", "wb.object.upsert", {
        "page_id": "p0",
        "object": {"id": "big", "kind": "stroke",
                   "points": [[0, 0]] * 1,
                   "pad": "x" * 400_000}})])
    body = r.json()
    assert body["rejected"][0]["code"] == "payload_too_large"


def test_unauthenticated_denied(client):
    r = client.get("/api/v1/collaboration/documents")
    assert r.status_code == 401
    r = client.get("/api/v1/collaboration/events")
    assert r.status_code == 401


def test_admin_overview(client, register_user, db_session):
    from services import admin_auth_service as aas
    result = aas.provision_admin(db_session, "collab-admin@marwana.local",
                                 "Adm1n!CollabPassw0rd", "Collab Admin")
    assert result.ok
    db_session.commit()
    r = client.post("/api/v1/admin/auth/login", json={
        "email": "collab-admin@marwana.local",
        "password": "Adm1n!CollabPassw0rd"})
    assert r.status_code == 200, r.text
    ah = {"Authorization": f"Bearer {r.json()['access_token']}"}
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    collab_create(client, h, resource_type="whiteboard",
                  resource_id=doc["id"])
    r = client.get("/api/v1/admin/collaboration/overview",
                   headers=ah)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["documents_total"] >= 1
    assert body["documents_by_type"]["whiteboard"] >= 1
    # non-admin denied
    r = client.get("/api/v1/admin/collaboration/overview",
                   headers=h)
    assert r.status_code in (401, 403)


def test_sse_fanout_authorized_only(client, register_user,
                                     db_session):
    """emit_ops reaches authorized readers, not strangers."""
    from services import collab_events, collab_service as cs
    collab_events.test_reset()
    h1, u1, uid1, _ = make_user(client, register_user, "ea")
    h2, u2, uid2, _ = make_user(client, register_user, "eb")
    h3, u3, uid3, _ = make_user(client, register_user, "ec")
    doc = share_doc(client, h1)
    cd = collab_create(client, h1, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    # share viewer to u2 only
    client.post(f"/api/v1/share/documents/{doc['id']}/shares",
                headers=h1, json={"recipient": u2,
                                  "permission": "viewer"})
    q1 = collab_events.subscribe(uid1)
    q2 = collab_events.subscribe(uid2)
    q3 = collab_events.subscribe(uid3)
    try:
        db = db_session
        cdoc = db.get(CollabDocument, cd["id"])
        cs.emit_ops(db, cd["id"], 1, [{
            "seq": 1, "op_type": "wb.doc.update",
            "payload": {"title": "x"}}])
        assert q1.get_nowait()["type"] == "collab.ops"
        assert q2.get_nowait()["type"] == "collab.ops"
        assert q3.empty
    finally:
        collab_events.unsubscribe(uid1, q1)
        collab_events.unsubscribe(uid2, q2)
        collab_events.unsubscribe(uid3, q3)
        collab_events.test_reset()


def test_document_list_scoped(client, register_user):
    h1, u1, uid1, _ = make_user(client, register_user, "la")
    h2, u2, uid2, _ = make_user(client, register_user, "lb")
    doc = share_doc(client, h1)
    collab_create(client, h1, resource_type="whiteboard",
                  resource_id=doc["id"])
    ws = make_workspace(client, h1)
    note_create(client, h1, ws["id"], title="n1")
    items1 = client.get("/api/v1/collaboration/documents",
                        headers=h1).json()["items"]
    types = {i["resource_type"] for i in items1}
    assert types == {"whiteboard", "note"}
    items2 = client.get("/api/v1/collaboration/documents",
                        headers=h2).json()["items"]
    assert items2 == []
