"""WP-COLLAB-D — anonieme collab-sessies via publieke share-links.

De link is de credential: guests join met een display-name, lezen
state/ops/participants en pollen; schrijven vereist link-permissie
'editor' (zelfde drempel als PUT /content).
"""

from __future__ import annotations

import base64
import json

import pytest

from services import collab_events


def _mwb() -> bytes:
    doc = {"format": "MarwanaOS Whiteboard", "version": 5,
           "id": "doc_guest", "title": "T",
           "metadata": {"title": "T"},
           "pages": [{"id": "p0", "objects": [],
                      "background": {"type": "white"}}]}
    return json.dumps(doc).encode("utf-8")


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def _setup(client, register_user, perm="editor", password=None):
    _setup.n = getattr(_setup, "n", 0) + 1
    uname = f"owner{_setup.n:04d}"
    tokens, creds = register_user(email=f"{uname}@example.com",
                                  username=uname)
    r = client.post("/api/v1/auth/login", json=creds)
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "whiteboard", "filename": "g.mwb",
        "display_name": "g.mwb", "content_base64": _b64(_mwb())})
    assert r.status_code == 201, r.text
    did = r.json()["id"]
    r = client.post("/api/v1/collaboration/documents", headers=h, json={
        "resource_type": "whiteboard", "resource_id": did})
    assert r.status_code == 201, r.text
    body = {"permission": perm}
    if password:
        body["password"] = password
    r = client.post(f"/api/v1/share/documents/{did}/links",
                    headers=h, json=body)
    assert r.status_code == 201, r.text
    return h, did, r.json()["token"]


def _join(client, token, name="Ada", password=None):
    hdrs = {"X-Share-Password": password} if password else {}
    return client.post(f"/api/v1/public/share/{token}/collab/session",
                       json={"name": name, "state": "editing"},
                       headers=hdrs)


def test_guest_join_state_participants(client, register_user):
    _h, _did, token = _setup(client, register_user)
    r = _join(client, token, "Ada")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["session_id"]
    assert body["permission"] == "editor"
    names = [p["name"] for p in body["participants"]]
    assert "Ada" in names
    # state + participants endpoints
    r = client.get(f"/api/v1/public/share/{token}/collab/state")
    assert r.status_code == 200
    assert r.json()["revision"] == 0
    r = client.get(f"/api/v1/public/share/{token}/collab/participants")
    assert r.status_code == 200
    assert any(p["name"] == "Ada"
               for p in r.json()["participants"])


def test_guest_ops_editor_link_apply(client, register_user):
    _h, _did, token = _setup(client, register_user)
    sid = _join(client, token, "Bob").json()["session_id"]
    r = client.post(f"/api/v1/public/share/{token}/collab/ops",
                    json={"session_id": sid, "base_revision": 0,
                          "ops": [{"client_op_id": "g1", "type": "wb.object.upsert",
                                   "payload": {
                                       "page_id": "p0",
                                       "object": {"id": "g1",
                                                  "kind": "rectangle",
                                                  "x": 1, "y": 2,
                                                  "width": 3,
                                                  "height": 4}}}]})
    assert r.status_code == 200, r.text
    assert r.json()["revision"] == 1
    assert r.json()["accepted"][0]["seq"] == 1
    # ops-log is pollbaar voor andere guests
    r = client.get(f"/api/v1/public/share/{token}/collab/operations",
                   params={"after_seq": 0})
    assert r.status_code == 200
    ops = r.json()["ops"]
    assert len(ops) == 1
    assert ops[0]["payload"]["object"]["id"] == "g1"
    assert ops[0]["actor_user_id"] is None
    assert ops[0]["actor_label"] == "Bob"
    # state toont het object
    st = client.get(f"/api/v1/public/share/{token}/collab/state").json()
    assert st["revision"] == 1
    objs = st["state"]["pages"][0]["objects"]
    assert any(o.get("id") == "g1" for o in objs)


def test_guest_ops_viewer_link_forbidden(client, register_user):
    _h, _did, token = _setup(client, register_user, perm="viewer")
    r = _join(client, token, "View")
    assert r.status_code == 200
    assert r.json()["permission"] == "viewer"
    sid = r.json()["session_id"]
    # lezen mag
    assert client.get(
        f"/api/v1/public/share/{token}/collab/state").status_code == 200
    # schrijven niet
    r = client.post(f"/api/v1/public/share/{token}/collab/ops",
                    json={"session_id": sid,
                          "ops": [{"client_op_id": "g1", "type": "wb.object.upsert",
                                   "payload": {"page_id": "p0",
                                               "object": {"id": "x"}}}]})
    assert r.status_code == 403
    assert r.json()["error"]["code"] == "forbidden"


def test_guest_no_collab_404(client, register_user):
    uname = "nocollab1"
    tokens, creds = register_user(email=f"{uname}@example.com",
                                  username=uname)
    r = client.post("/api/v1/auth/login", json=creds)
    h = {"Authorization": f"Bearer {r.json()['access_token']}"}
    r = client.post("/api/v1/share/documents", headers=h, json={
        "doc_type": "whiteboard", "filename": "n.mwb",
        "display_name": "n.mwb", "content_base64": _b64(_mwb())})
    did = r.json()["id"]
    r = client.post(f"/api/v1/share/documents/{did}/links",
                    headers=h, json={"permission": "editor"})
    token = r.json()["token"]
    r = _join(client, token, "X")
    assert r.status_code == 404
    assert r.json()["error"]["code"] == "collab_unavailable"


def test_guest_password_and_bad_name(client, register_user):
    _h, _did, token = _setup(client, register_user, perm="editor",
                             password="secret123")
    # zonder wachtwoord
    r = _join(client, token, "Ada")
    assert r.status_code == 401
    # met verkeerd wachtwoord
    r = _join(client, token, "Ada", password="wrong")
    assert r.status_code == 401
    # met goed wachtwoord
    r = _join(client, token, "Ada", password="secret123")
    assert r.status_code == 200, r.text
    # ongeldige naam
    r = client.post(f"/api/v1/public/share/{token}/collab/session",
                    json={"name": "<script>"},
                    headers={"X-Share-Password": "secret123"})
    assert r.status_code == 400


def test_guest_leave_and_expired_session(client, register_user):
    _h, _did, token = _setup(client, register_user)
    sid = _join(client, token, "Lee").json()["session_id"]
    r = client.post(f"/api/v1/public/share/{token}/collab/leave",
                    json={"session_id": sid})
    assert r.status_code == 200
    r = client.post(f"/api/v1/public/share/{token}/collab/ops",
                    json={"session_id": sid,
                          "ops": [{"client_op_id": "g1", "type": "wb.object.upsert",
                                   "payload": {"page_id": "p0",
                                               "object": {"id": "y"}}}]})
    assert r.status_code == 409
    assert r.json()["error"]["code"] == "session_expired"


def test_guest_heartbeat_cursor(client, register_user):
    _h, _did, token = _setup(client, register_user)
    sid = _join(client, token, "Cur").json()["session_id"]
    r = client.post(f"/api/v1/public/share/{token}/collab/heartbeat",
                    json={"session_id": sid, "state": "viewing",
                          "cursor": {"page": "p0", "x": 12, "y": 34}})
    assert r.status_code == 200, r.text
    # participants toont cursor mee
    r = client.get(f"/api/v1/public/share/{token}/collab/participants")
    rec = [p for p in r.json()["participants"]
           if p.get("session_id") == sid]
    assert rec and rec[0]["cursor"]["x"] == 12


def test_guest_heartbeat_oversized_cursor_dropped(client, register_user):
    """Cursor-payload >2KB wordt genegeerd i.p.v. in geheugen/SSE
    te belanden — zelfde grens als de account-heartbeat."""
    _h, _did, token = _setup(client, register_user)
    sid = _join(client, token, "Big").json()["session_id"]
    huge = {"page": "p0", "x": 1, "y": 2, "pad": "x" * 5000}
    r = client.post(f"/api/v1/public/share/{token}/collab/heartbeat",
                    json={"session_id": sid, "state": None,
                          "cursor": huge})
    assert r.status_code == 200, r.text
    r = client.get(f"/api/v1/public/share/{token}/collab/participants")
    rec = [p for p in r.json()["participants"]
           if p.get("session_id") == sid]
    # cursor is óf afwezig of een kleine dict — nooit de 5KB-pad
    cur = rec[0].get("cursor") if rec else None
    assert cur is None or len(json.dumps(cur)) < 3000


def test_guest_cursor_delta_merge(client, register_user):
    """Delta-cursorsemantiek: clients sturen alleen gewijzigde velden
    ({x,y} per beat, {page} bij wissel) en {} om te wissen — de
    backend merged partiële cursors."""
    _h, _did, token = _setup(client, register_user)
    sid = _join(client, token, "Delta").json()["session_id"]
    hb = f"/api/v1/public/share/{token}/collab/heartbeat"
    # volle cursor eerst
    r = client.post(hb, json={"session_id": sid, "state": None,
                              "cursor": {"page": "p0", "x": 10,
                                         "y": 20}})
    assert r.status_code == 200
    # delta: alleen x — page moet bewaard blijven
    r = client.post(hb, json={"session_id": sid, "state": None,
                              "cursor": {"x": 99}})
    assert r.status_code == 200
    rec = [p for p in client.get(
        f"/api/v1/public/share/{token}/collab/participants"
    ).json()["participants"] if p.get("session_id") == sid][0]
    assert rec["cursor"]["page"] == "p0"
    assert rec["cursor"]["x"] == 99
    assert rec["cursor"]["y"] == 20
    # {} wist de cursor helemaal
    r = client.post(hb, json={"session_id": sid, "state": None,
                              "cursor": {}})
    assert r.status_code == 200
    rec = [p for p in client.get(
        f"/api/v1/public/share/{token}/collab/participants"
    ).json()["participants"] if p.get("session_id") == sid][0]
    assert not rec.get("cursor")


def test_guest_viewer_link_cannot_claim_editing(client, register_user):
    """Viewer-link guestsclaimen geen 'editing'-presence-state —
    de ✎-glyph mag alleen bij echte bewerkpermissie."""
    _h, _did, token = _setup(client, register_user, perm="viewer")
    r = _join(client, token, "View")  # stuurt state:'editing'
    assert r.status_code == 200
    sid = r.json()["session_id"]
    rec = [p for p in r.json()["participants"]
           if p.get("session_id") == sid][0]
    assert rec["state"] == "viewing"
    # heartbeat met 'editing' evenmin
    r = client.post(
        f"/api/v1/public/share/{token}/collab/heartbeat",
        json={"session_id": sid, "state": "editing", "cursor": {}})
    assert r.status_code == 200
    rec = [p for p in client.get(
        f"/api/v1/public/share/{token}/collab/participants"
    ).json()["participants"] if p.get("session_id") == sid][0]
    assert rec["state"] == "viewing"


def test_guest_sse_events_stream(client, register_user):
    """GET /collab/events levert collab.ops-events live aan een
    gevalideerde guest-sessie; ongeldige sessie → 404."""
    _h, _did, token = _setup(client, register_user)
    sid_a = _join(client, token, "A").json()["session_id"]
    sid_b = _join(client, token, "B").json()["session_id"]
    # ongeldige sessie → 404
    r = client.get(
        f"/api/v1/public/share/{token}/collab/events",
        params={"session_id": "nope"})
    assert r.status_code == 404
    # stream voor B; A post een op → B moet 'm via SSE ontvangen
    with client.stream(
            "GET", f"/api/v1/public/share/{token}/collab/events",
            params={"session_id": sid_b}) as resp:
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        lines = resp.iter_lines()
        first = next(lines)  # data: {"type": "connected"}
        assert "connected" in first
        # puppeteer: A's op produces a collab.ops event op B's queue
        r = client.post(f"/api/v1/public/share/{token}/collab/ops",
                        json={"session_id": sid_a,
                              "ops": [{"client_op_id": "sse1",
                                       "type": "wb.object.upsert",
                                       "payload": {"page_id": "p0",
                                       "object": {"id": "s",
                                       "kind": "rectangle"}}}]})
        assert r.status_code == 200
        seen = None
        for _ in range(10):
            line = next(lines, "")
            if "collab.ops" in line:
                seen = line
                break
        assert seen, "collab.ops event niet op de SSE-stream"
        assert '"seq": 1' in seen or '"seq":1' in seen


def test_guest_stale_base_revision(client, register_user):
    _h, _did, token = _setup(client, register_user)
    sid = _join(client, token, "Stale").json()["session_id"]
    r = client.post(f"/api/v1/public/share/{token}/collab/ops",
                    json={"session_id": sid, "base_revision": -1000,
                          "ops": [{"client_op_id": "g1", "type": "wb.object.upsert",
                                   "payload": {"page_id": "p0",
                                               "object": {"id": "z"}}}]})
    # base_revision verouderd -> 409 resync (of accepted als binnen window)
    assert r.status_code in (200, 409)
    if r.status_code == 409:
        assert r.json()["error"]["code"] == "resync_required"


def test_guest_bad_link_404(client):
    r = _join(client, "does-not-exist", "X")
    assert r.status_code == 404
