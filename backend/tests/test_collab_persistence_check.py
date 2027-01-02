"""Persistence-check: collab-wijzigingen slaan echt op — ops committen
naar de DB, en na een cache-flush (= server-herstart) is de state
volledig herbouwd uit snapshot + ops-log. De share-link serveert de
zelfde canonieke staat."""
from __future__ import annotations

import base64
import json

from sqlalchemy import select

from models.collab import CollabOperation
from services import collab_state

from test_collaboration import (
    make_user, share_doc, collab_create, ops, op, state,
)


def _flush_cache(doc_id: str) -> None:
    """Simuleer een server-herstart: in-memory cache weg; load() moet
    dan de auto-snapshot + CollabOperation-rijen herlezen."""
    collab_state.invalidate(doc_id)


def test_ops_persist_across_cache_flush(client, register_user,
                                        db_session):
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    did = cd["id"]

    r = ops(client, h, did, [
        op("p1", "wb.object.upsert",
           {"page_id": "p0",
            "object": {"id": "rect1", "kind": "rectangle",
                       "x": 10, "y": 20, "width": 30, "height": 40}}),
        op("p2", "wb.object.upsert",
           {"page_id": "p0",
            "object": {"id": "stroke1", "kind": "stroke",
                       "points": [[0, 0], [5, 5]]}}),
    ], base_revision=0)
    assert r.status_code == 200, r.text
    rev1 = r.json()["revision"]
    assert rev1 >= 2

    # Ops staan als rijen in de DB — direct persistent, niet alleen
    # in de memory-cache
    rows = db_session.execute(
        select(CollabOperation).where(
            CollabOperation.document_id == did)
        .order_by(CollabOperation.seq)).scalars().all()
    assert len(rows) >= 2
    assert {x.op_type for x in rows} >= {"wb.object.upsert"}

    # "Herstart": cache leeg -> state herbouw uit snapshot + ops
    _flush_cache(did)
    st = state(client, h, did)
    objs = st["state"]["pages"][0].get("objects", [])
    ids = {o.get("id") for o in objs}
    assert "rect1" in ids and "stroke1" in ids, ids
    assert st["revision"] == rev1

    # De share-content endpoint serveert dezelfde canonieke staat
    r = client.get(f"/api/v1/share/documents/{doc['id']}/content",
                   headers=h)
    assert r.status_code == 200
    payload = json.loads(base64.b64decode(r.json()["content_base64"]))
    blob = json.dumps(payload)
    assert "rect1" in blob and "stroke1" in blob


def test_guest_ops_persist_across_cache_flush(client, register_user,
                                              db_session):
    """Guest-pad: anonieme editor-link ops -> zelfde durable pad."""
    from test_collab_guest import _setup, _join
    h, did, token = _setup(client, register_user)
    sid = _join(client, token, "Bouw").json()["session_id"]

    r = client.post(f"/api/v1/public/share/{token}/collab/ops",
                    json={"session_id": sid, "base_revision": 0,
                          "ops": [{"client_op_id": "g1",
                                   "type": "wb.object.upsert",
                                   "payload": {
                                       "page_id": "p0",
                                       "object": {
                                           "id": "guest_rect",
                                           "kind": "rectangle",
                                           "x": 1, "y": 2,
                                           "width": 3,
                                           "height": 4}}}]})
    assert r.status_code == 200, r.text
    assert r.json()["accepted"]

    # _setup's did is het SHARE-doc-id; de collab-doc-id resolven we
    # via resource_id
    from models.collab import CollabDocument
    cdoc = db_session.execute(
        select(CollabDocument).where(
            CollabDocument.resource_id == did)
    ).scalar_one()
    # "Herstart": cache leeg -> state herbouw uit snapshot + ops
    collab_state.invalidate(cdoc.id)
    # ops-log check: de guest-op staat in de DB
    rows = db_session.execute(
        select(CollabOperation).where(
            CollabOperation.document_id == cdoc.id)
        .order_by(CollabOperation.seq)).scalars().all()
    assert any(x.op_type == "wb.object.upsert" for x in rows)

    # En de guest-zichtbare state bevat het object na rebuild
    st = client.get(f"/api/v1/public/share/{token}/collab/state")
    assert st.status_code == 200
    objs = st.json()["state"]["pages"][0].get("objects", [])
    assert any(o.get("id") == "guest_rect" for o in objs), objs


def test_doc_replace_op(client, register_user):
    """wb.doc.replace: whole-state overwrite voor signed-in editors —
    het recovery-pad als de app offline bewerkte terwijl het doc
    collaboration-managed is."""
    h, u, uid, _ = make_user(client, register_user)
    doc = share_doc(client, h)
    cd = collab_create(client, h, resource_type="whiteboard",
                       resource_id=doc["id"]).json()
    did = cd["id"]

    new_state = {
        "format": "MarwanaOS Whiteboard", "version": 5,
        "metadata": {"title": "Offline versie"},
        "pages": [{"id": "np1", "name": "Nieuw",
                   "background": {"type": "white"},
                   "objects": [{"id": "big", "kind": "rectangle",
                                "x": 1, "y": 1, "width": 9,
                                "height": 9}]}],
    }
    r = ops(client, h, did, [op(
        "r1", "wb.doc.replace", {"state": new_state})],
        base_revision=0)
    assert r.status_code == 200, r.text
    assert r.json()["accepted"], r.json()

    _flush_cache(did)
    st = state(client, h, did)
    assert st["state"]["metadata"]["title"] == "Offline versie"
    assert st["state"]["pages"][0]["id"] == "np1"
    assert st["state"]["pages"][0]["objects"][0]["id"] == "big"

    # guest-pads mogen de whole-state replace NIET (user_id=None)
    from test_collab_guest import _setup, _join
    _h2, did2, token2 = _setup(client, register_user)
    sid = _join(client, token2, "Gast").json()["session_id"]
    r = client.post(f"/api/v1/public/share/{token2}/collab/ops",
                    json={"session_id": sid, "base_revision": 0,
                          "ops": [{"client_op_id": "g-rep",
                                   "type": "wb.doc.replace",
                                   "payload": {"state": new_state}}]})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["accepted"] == []
    assert body["rejected"][0]["code"] == "forbidden"

    # ongeldige state -> rejected
    r = ops(client, h, did, [op(
        "r2", "wb.doc.replace", {"state": {"pages": "geen-lijst"}})])
    assert r.json()["rejected"][0]["code"] == "invalid_op"
