"""Canonical collaboration state: in-memory cache + op application.

The server is authoritative: every accepted operation is applied here,
sequenced, persisted to the operation log, and fanned out. State is
rebuilt lazily per document as::

    latest auto snapshot blob  +  collab_operations(seq > snapshot_revision)

Whiteboard state is the ``.mwb`` document dict (same shape
``WhiteboardDocument.to_dict`` produces — clients deserialize with the
existing model, so no second format exists). Note state is::

    {"title": str, "blocks": [{"id","type","content"}, ...]}

Block-level granularity is the documented Notes editing model:
concurrent edits to *different* blocks merge cleanly; concurrent edits
to the *same* block resolve by server sequence order (deterministic
last-writer-wins at block granularity — never character-level).

Single-process limitation (documented): the cache assumes one backend
process owns writes — same constraint as the SSE layer. A restart
simply rebuilds from snapshot + op log.
"""

from __future__ import annotations

import json
import threading
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from models.collab import (
    CollabDocument, CollabOperation, CollabSnapshot,
    CollabSnapshotKind,
)
from services import share_storage

# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------

MAX_OPS_PER_BATCH = 50
MAX_OP_PAYLOAD_BYTES = 300_000      # serialized single op
WB_REPLACE_MAX_BYTES = 1_200_000    # wb.doc.replace mag groter (hele state)
MAX_BATCH_BYTES = 1_500_000
MAX_STATE_BYTES = 8_000_000         # serialized canonical state
AUTO_SNAPSHOT_OPS = 200             # compaction cadence
MAX_SNAPSHOTS_KEPT = 50             # per doc, versions included cap

WB_MAX_OBJECT_BYTES = 256_000
WB_MAX_OBJECTS_PER_PAGE = 2000
WB_MAX_PAGES = 200
NOTE_MAX_BLOCKS = 500
NOTE_MAX_BLOCK_CHARS = 32_000
NOTE_MAX_TITLE_CHARS = 200

WB_OP_TYPES = {
    "wb.object.upsert", "wb.object.delete",
    "wb.page.upsert", "wb.page.delete", "wb.page.move",
    "wb.doc.update", "wb.doc.replace",
}
NOTE_OP_TYPES = {
    "note.title.set", "note.block.insert", "note.block.update",
    "note.block.delete", "note.block.move",
}


class OpReject(Exception):
    """Per-operation rejection — the batch continues for other ops."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


class StateError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# In-memory cache
# ---------------------------------------------------------------------------

_lock = threading.RLock()
_cache: dict[str, dict[str, Any]] = {}


def _empty_wb_state() -> dict[str, Any]:
    return {
        "format": "MarwanaOS Whiteboard",
        "version": 5,
        "id": "",
        "metadata": {"title": "", "author": "", "created_at": "",
                     "updated_at": ""},
        "active_page_index": 0,
        "pages": [{
            "id": "pg_collab_1", "name": "Pagina 1",
            "background": {"type": "grid", "size": 25.0,
                           "color": "#DCE8EE", "fill_color": "#FAFCFF",
                           "subdivisions": 5, "show_axes": True,
                           "show_grid_lines": True,
                           "show_axis_labels": True},
            "objects": [], "viewport": {},
        }],
    }


def _empty_note_state() -> dict[str, Any]:
    return {"title": "", "blocks": []}


def _storage_key(doc_id: str, kind: str, revision: int) -> str:
    """Storage keys must match ``<id>/v<n>.<ext>`` (share_storage).

    A per-write random suffix keeps version and auto snapshots
    distinct even at the same revision.
    """
    import uuid
    prefix = f"{doc_id}_{kind[0]}{uuid.uuid4().hex[:6]}"
    return f"{prefix}/v{revision}.json"


def _loads(raw: bytes) -> dict[str, Any]:
    data = json.loads(raw.decode("utf-8"))
    if not isinstance(data, dict):
        raise StateError("corrupt_state", "Snapshot is not an object.")
    return data


def _apply_op_row(state: dict[str, Any], resource_type: str,
                  op_type: str, payload: dict[str, Any]
                  ) -> dict[str, Any]:
    """Apply one persisted op to state; returns (possibly enriched) payload."""
    from services import collab_ops
    return collab_ops.apply_op(state, resource_type, op_type, payload)


def load(db: DbSession, cdoc: CollabDocument) -> dict[str, Any]:
    """Return the live canonical state for a document (cached)."""
    with _lock:
        entry = _cache.get(cdoc.id)
        if entry is not None and entry["revision"] == cdoc.current_revision:
            return entry["state"]

        # (Re)build: snapshot blob + ops after snapshot_revision.
        state: dict[str, Any]
        if cdoc.snapshot_key:
            try:
                state = _loads(share_storage.get_storage().get(
                    cdoc.snapshot_key))
            except Exception as e:
                raise StateError("storage_error",
                                 f"Cannot read snapshot: {e}") from e
        elif cdoc.resource_type == "whiteboard":
            state = _empty_wb_state()
        else:
            state = _empty_note_state()

        ops = db.execute(
            select(CollabOperation)
            .where(CollabOperation.document_id == cdoc.id,
                   CollabOperation.seq > cdoc.snapshot_revision)
            .order_by(CollabOperation.seq)
        ).scalars().all()
        for op in ops:
            _apply_op_row(state, cdoc.resource_type, op.op_type,
                          dict(op.payload or {}))
        _cache[cdoc.id] = {"state": state,
                           "revision": cdoc.current_revision}
        return state


def invalidate(doc_id: str) -> None:
    with _lock:
        _cache.pop(doc_id, None)


def serialize(state: dict[str, Any]) -> bytes:
    return json.dumps(state, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")


def apply_batch(db: DbSession, cdoc: CollabDocument, user_id: str | None,
                ops: list[dict[str, Any]],
                actor_label: str | None = None
                ) -> tuple[list[dict], list[dict]]:
    """Validate + apply a batch of client ops.

    Returns (accepted, rejected); accepted entries carry the assigned
    ``seq`` and the server-enriched payload. Mutates the cached state
    and appends CollabOperation rows (caller commits).
    """
    state = load(db, cdoc)
    accepted: list[dict] = []
    rejected: list[dict] = []

    for op in ops:
        client_op_id = str(op.get("client_op_id") or "")[:64]
        op_type = str(op.get("type") or "")
        payload = op.get("payload")
        base_revision = op.get("base_revision")

        # Idempotent retry: already accepted -> echo stored seq.
        if client_op_id:
            existing = db.execute(
                select(CollabOperation).where(
                    CollabOperation.document_id == cdoc.id,
                    CollabOperation.client_op_id == client_op_id)
            ).scalar_one_or_none()
            if existing is not None:
                accepted.append({
                    "client_op_id": client_op_id, "seq": existing.seq,
                    "op_type": existing.op_type,
                    "payload": existing.payload, "duplicate": True,
                })
                continue

        if not client_op_id:
            rejected.append({"client_op_id": "", "code": "invalid_op",
                             "message": "client_op_id is required."})
            continue
        if not isinstance(payload, dict):
            rejected.append({"client_op_id": client_op_id,
                             "code": "invalid_op",
                             "message": "payload must be an object."})
            continue

        allowed = (WB_OP_TYPES if cdoc.resource_type == "whiteboard"
                   else NOTE_OP_TYPES)
        if op_type not in allowed:
            rejected.append({"client_op_id": client_op_id,
                             "code": "unsupported_op",
                             "message": f"Unknown operation '{op_type}'."})
            continue

        # wb.doc.replace is een whole-state overwrite — alleen voor
        # signed-in editors (user_id=None = anonieme guest).Guests
        # synchroniseren feingranular via hun eigen ops.
        if op_type == "wb.doc.replace" and user_id is None:
            rejected.append({"client_op_id": client_op_id,
                             "code": "forbidden",
                             "message": "Whole-document replace is "
                                        "limited to signed-in editors."})
            continue

        try:
            size = len(json.dumps(payload, ensure_ascii=False).encode())
        except (TypeError, ValueError):
            rejected.append({"client_op_id": client_op_id,
                             "code": "invalid_op",
                             "message": "payload is not JSON-serializable."})
            continue
        op_limit = (WB_REPLACE_MAX_BYTES
                    if op_type == "wb.doc.replace"
                    else MAX_OP_PAYLOAD_BYTES)
        if size > op_limit:
            rejected.append({"client_op_id": client_op_id,
                             "code": "payload_too_large",
                             "message": "Operation payload too large."})
            continue

        try:
            resolved = _apply_op_row(state, cdoc.resource_type,
                                     op_type, payload)
        except OpReject as e:
            rejected.append({"client_op_id": client_op_id,
                             "code": e.code, "message": e.message})
            continue

        cdoc.current_revision += 1
        seq = cdoc.current_revision
        row = CollabOperation(
            document_id=cdoc.id, seq=seq, client_op_id=client_op_id,
            actor_user_id=user_id, actor_label=actor_label,
            op_type=op_type,
            payload=resolved,
            base_revision=base_revision if isinstance(
                base_revision, int) else None)
        db.add(row)
        accepted.append({"client_op_id": client_op_id, "seq": seq,
                         "op_type": op_type, "payload": resolved})

    # Post-batch state size guard.
    try:
        if len(serialize(state)) > MAX_STATE_BYTES:
            raise StateError("document_too_large",
                             "Document size limit reached.")
    except StateError:
        # Roll back in-memory mutations is not possible per-op; the
        # caller's transaction rollback discards DB rows, and we
        # invalidate the cache so state rebuilds from storage+ops.
        invalidate(cdoc.id)
        raise

    _cache[cdoc.id] = {"state": state,
                       "revision": cdoc.current_revision}
    return accepted, rejected


# ---------------------------------------------------------------------------
# Snapshots
# ---------------------------------------------------------------------------

def write_snapshot(db: DbSession, cdoc: CollabDocument,
                   kind: str, user_id: str | None,
                   label: str | None = None) -> CollabSnapshot:
    """Persist current state as an immutable snapshot blob."""
    state = load(db, cdoc)
    data = serialize(state)
    revision = cdoc.current_revision
    key = _storage_key(cdoc.id, kind, revision)
    try:
        share_storage.get_storage().put(key, data)
    except share_storage.StorageError as e:
        raise StateError("storage_error", str(e)) from e
    snap = CollabSnapshot(
        document_id=cdoc.id, revision=revision, kind=kind,
        storage_key=key, size_bytes=len(data), label=label,
        created_by_user_id=user_id)
    db.add(snap)
    if kind == CollabSnapshotKind.AUTO.value:
        cdoc.snapshot_key = key
        cdoc.snapshot_revision = revision
        _prune_auto_snapshots(db, cdoc.id, keep_key=key)
    return snap


def _prune_auto_snapshots(db: DbSession, doc_id: str,
                          keep_key: str) -> None:
    """Auto snapshots are single-slot: drop older ones (rows + blobs).

    Version snapshots are never pruned — they are the user-facing
    history. Only the latest auto snapshot is ever read.
    """
    from sqlalchemy import select as _select
    old = db.execute(
        _select(CollabSnapshot).where(
            CollabSnapshot.document_id == doc_id,
            CollabSnapshot.kind == CollabSnapshotKind.AUTO.value,
            CollabSnapshot.storage_key != keep_key)
    ).scalars().all()
    storage = share_storage.get_storage()
    for s in old:
        try:
            storage.delete(s.storage_key)
        except Exception:
            pass
        db.delete(s)


def maybe_auto_snapshot(db: DbSession, cdoc: CollabDocument,
                        user_id: str | None) -> CollabSnapshot | None:
    if (cdoc.current_revision - cdoc.snapshot_revision
            >= AUTO_SNAPSHOT_OPS):
        return write_snapshot(db, cdoc, CollabSnapshotKind.AUTO.value,
                              user_id)
    return None


def prune_old_ops(db: DbSession, cdoc: CollabDocument) -> int:
    """Delete ops covered by the latest auto snapshot (bounded log)."""
    from sqlalchemy import delete
    res = db.execute(
        delete(CollabOperation).where(
            CollabOperation.document_id == cdoc.id,
            # Strictly below: the op AT snapshot_revision (e.g. a
            # doc.restored marker) stays visible to catch-up clients.
            CollabOperation.seq < cdoc.snapshot_revision)
    )
    return res.rowcount or 0


def read_snapshot(db: DbSession, snap: CollabSnapshot
                  ) -> dict[str, Any]:
    try:
        return _loads(share_storage.get_storage().get(snap.storage_key))
    except Exception as e:
        raise StateError("storage_error", f"Cannot read snapshot: {e}"
                         ) from e


def state_bytes(db: DbSession, cdoc: CollabDocument) -> bytes:
    return serialize(load(db, cdoc))


def test_reset() -> None:
    with _lock:
        _cache.clear()
