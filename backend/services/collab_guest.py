"""WP-COLLAB-D — anonieme collab-sessies via publieke share-links.

De share-link (token of gallery_ref + optioneel wachtwoord) ís de
credential — zelfde model als de rest van /public/share/*. De link
gent alleen toe tot een collab-document dat de owner al enablede
(bestaat via de authenticated create-flow); er is geen guest-account.

Toegangsmatrix:
  - join/state/participants/heartbeat/leave: élke valide link
    (presence is onschuldig); named guests
  - ops: alleen links met permission == 'editor' — zelfde drempel
    als link_save (PUT /content).

Guest actor-id's zijn synthetisch (``guest:<session_id>``); ze leven
in het op-log en presence maar nooit als User.
"""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from models.collab import CollabDocument
from services import collab_events, collab_service as cs, collab_state
from services import share_service as ss
from services.collab_service import (
    CollabError, MAX_BATCH_BYTES, MAX_OPS_PER_BATCH, STALE_REVISION_WINDOW,
    emit_ops, emit_presence,
)
from services.share_service import ShareError

MAX_GUEST_NAME = 40
_NAME_RE = re.compile(r"^[^<>\"']+$")

# Guest actor's hebben geen User — ``actor_user_id`` blijft NULL en de
# weergavenaam reist in ``actor_label`` (CollabOperation-rij).
# Presence gebruikt een synthetische ``guest:<uuid>``-sleutel.


def clean_guest_name(raw: Any) -> str:
    name = str(raw or "").strip()[:MAX_GUEST_NAME]
    if not name or not _NAME_RE.match(name):
        raise CollabError("invalid_name",
                          "Display name is required (<=40 chars).")
    return name


def doc_for_link(db: DbSession, token: str,
                 password: str | None) -> tuple[CollabDocument, ShareLink, str]:
    """Resolve link → collab-doc. Collab moet al bestaan (owner-enable);
    nooit impliciet aanmaken — dat is een owner-beslissing."""
    try:
        doc, link, perm = ss.link_document(db, token, password)
    except ShareError as e:
        raise CollabError(e.code, e.message) from e
    cdoc = ss._collab_for(db, doc)  # noqa: SLF001 — zelfde lookup
    if cdoc is None or cdoc.status != "active":
        raise CollabError("collab_unavailable",
                          "Live collaboration is not enabled for "
                          "this link.")
    return cdoc, link, perm


def guest_state(db: DbSession, cdoc: CollabDocument) -> dict:
    state = collab_state.load(db, cdoc)
    return {"revision": cdoc.current_revision,
            "snapshot_revision": cdoc.snapshot_revision,
            "state": state,
            "participants": collab_events.participants(cdoc.id)}


def guest_operations(db: DbSession, cdoc: CollabDocument,
                     after_seq: int) -> dict:
    if after_seq < cdoc.snapshot_revision:
        return {"resync_required": True,
                "revision": cdoc.current_revision,
                "snapshot_revision": cdoc.snapshot_revision}
    ops = db.execute(
        select(collab_state.CollabOperation)
        .where(collab_state.CollabOperation.document_id == cdoc.id,
               collab_state.CollabOperation.seq > after_seq)
        .order_by(collab_state.CollabOperation.seq)
        .limit(500)
    ).scalars().all()
    return {
        "resync_required": False,
        "revision": cdoc.current_revision,
        "ops": [{"seq": o.seq, "op_type": o.op_type,
                 "payload": o.payload, "actor_user_id": o.actor_user_id,
                 "actor_label": o.actor_label,
                 "created_at": o.created_at.isoformat()}
                for o in ops],
    }


def guest_join(db: DbSession, cdoc: CollabDocument,
               name: str, state: str = "editing",
               link_perm: str = "viewer") -> dict:
    uid = f"guest:{uuid.uuid4().hex[:20]}"
    # Presence-state mag nooit claimen wat de link niet toestaat:
    # een viewer-link guest die 'editing' post krijgt ten onrechte
    # de ✎-glyph bij anderen (writes zelf worden sowieso geblocked).
    eff = ("editing" if state == "editing" and link_perm == "editor"
           else "viewing")
    sid = collab_events.join(
        cdoc.id, uid, name=name, username=name, state=eff)
    if collab_events.maybe_emit_presence(cdoc.id):
        emit_presence(cdoc.id)
    # De toegewezen (eventueel gesuffixede) naam teruggeven — de
    # client toont 'm zodat "Joris 2" geen verrassing is.
    rec = collab_events.session_record(cdoc.id, sid)
    return {"session_id": sid, "revision": cdoc.current_revision,
            "name": (rec or {}).get("name") or name,
            "participants": collab_events.participants(cdoc.id)}


def guest_leave(db: DbSession, cdoc: CollabDocument,
                session_id: str) -> dict:
    collab_events.leave(cdoc.id, session_id)
    if collab_events.maybe_emit_presence(cdoc.id):
        emit_presence(cdoc.id)
    return {"left": True}


def _require_guest_session(cdoc: CollabDocument,
                           session_id: str) -> dict:
    rec = collab_events.session_record(cdoc.id, session_id)
    if rec is None:
        raise CollabError("session_expired",
                          "Guest session is not active; rejoin.")
    return rec


def guest_heartbeat(db: DbSession, cdoc: CollabDocument,
                    session_id: str, state: str | None,
                    cursor: dict | None,
                    link_perm: str = "viewer") -> dict:
    _require_guest_session(cdoc, session_id)
    # Zelfde clamp als join: viewer-link sessions blijven 'viewing'
    # hoe het body-state veld er ook uitziet.
    if state is not None and link_perm != "editor":
        state = "viewing" if state == "viewing" else None
    # Zelfde cursor-grens als cs.heartbeat: cursor is ephemeral maar
    # wordt wél in geheugen kept en via presence/SSE gestreamd —
    # zonder limiet is dit een memory/egress-vector per guest.
    cur = None
    if isinstance(cursor, dict):
        try:
            if len(json.dumps(cursor, ensure_ascii=False)
                   .encode()) <= 2048:
                cur = cursor
        except (TypeError, ValueError):
            cur = None
    rec, changed = collab_events.heartbeat(
        cdoc.id, session_id, state=state, cursor=cur)
    if rec is None:
        raise CollabError("session_expired",
                          "Guest session is not active; rejoin.")
    if changed:
        cs.emit_cursor(cdoc.id, rec)  # noqa: SLF001 — guest hergebruikt het
    return {"ok": True}


def guest_ops(db: DbSession, cdoc: CollabDocument, link_perm: str,
              session_id: str, ops: list[dict],
              base_revision: int | None) -> dict:
    """Guest writes — zelfde validatie als cs.submit_ops, maar de
    'editor'-drempel komt van de share-link i.p.v. een User."""
    rec = _require_guest_session(cdoc, session_id)
    if link_perm != "editor":
        raise CollabError("forbidden", "Link is view-only.")
    if cdoc.status != "active":
        raise CollabError("document_archived",
                          "This document is archived and read-only.")
    if not isinstance(ops, list) or not ops:
        raise CollabError("invalid", "ops must be a non-empty list.")
    if len(ops) > MAX_OPS_PER_BATCH:
        raise CollabError("batch_too_large",
                          f"At most {MAX_OPS_PER_BATCH} ops per batch.")
    try:
        if len(json.dumps(ops, ensure_ascii=False).encode()) \
                > MAX_BATCH_BYTES:
            raise CollabError("batch_too_large", "Batch too large.")
    except (TypeError, ValueError) as e:
        raise CollabError("invalid", "ops are not JSON-serializable.") from e
    if isinstance(base_revision, int) and \
            cdoc.current_revision - base_revision > STALE_REVISION_WINDOW:
        raise CollabError(
            "resync_required",
            "Document changed substantially; resynchronize first.",
            current_revision=cdoc.current_revision)
    locked = db.execute(
        select(CollabDocument)
        .where(CollabDocument.id == cdoc.id)
        .with_for_update()
    ).scalar_one()
    accepted, rejected = collab_state.apply_batch(
        db, locked, None, ops, actor_label=rec.get("name"))
    snap = collab_state.maybe_auto_snapshot(db, locked, None)
    if snap is not None:
        collab_state.prune_old_ops(db, locked)
    result = {"revision": locked.current_revision,
              "accepted": accepted, "rejected": rejected,
              "snapshot": snap is not None}
    db.commit()
    if accepted:
        emit_ops(db, cdoc.id, result["revision"],
                 [{**o, "actor_label": rec.get("name")}
                  for o in accepted])
    return result
