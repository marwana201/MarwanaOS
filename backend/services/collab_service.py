"""Phase I — MarwanaOS Real-Time Collaboration service.

Central authorization + orchestration for collaborative documents.

Permission model (server-enforced, re-checked on EVERY call):

- ``whiteboard`` docs wrap a Phase E ``SharedDocument``
  (``resource_id = shared_documents.id``). Read = Share
  ``effective_permission`` is not None; write = ``editor``/``owner``.
  Share remains the authoritative permission system — workspace
  membership alone never grants document access.
- ``note`` docs are workspace-scoped (``workspace_id`` required).
  Read = active workspace member (any role); write = owner/admin/
  member. Viewers are read-only. Workspace must be active; archived
  workspaces are read-only (ops rejected), suspended/deleted deny
  access entirely.

Writes go through the sequenced op log (``collab_state.apply_batch``);
accepted ops are broadcast after commit via ``collab_events`` to the
*currently authorized* reader set, recomputed per publish — a revoked
principal stops receiving events immediately and is rejected on the
next REST/heartbeat call.
"""

from __future__ import annotations

import json
import secrets
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from models.collab import (
    CollabDocument, CollabDocumentStatus, CollabOperation,
    CollabResourceType, CollabSnapshot, CollabSnapshotKind,
    SUPPORTED_COLLAB_TYPES,
)
from models.share import (
    DocumentShare, DocumentStatus, SharedDocument,
)
from models.user import AccountStatus, User
from models.workspace import (
    ROLE_RANK, Workspace, WorkspaceMember, WorkspaceStatus, Project,
)
from services import collab_events, collab_state, share_service
from services import workspace_service as ws_svc

MAX_OPS_PER_BATCH = collab_state.MAX_OPS_PER_BATCH
STALE_REVISION_WINDOW = 500
MAX_BATCH_BYTES = collab_state.MAX_BATCH_BYTES


class CollabError(Exception):
    def __init__(self, code: str, message: str,
                 current_revision: int | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.current_revision = current_revision


# ---------------------------------------------------------------------------
# Authorization
# ---------------------------------------------------------------------------

def _check_account(user: User) -> None:
    if user.status != AccountStatus.ACTIVE.value:
        raise CollabError("account_inactive",
                          "This account cannot collaborate.")


def get_document(db: DbSession, doc_id: str) -> CollabDocument | None:
    return db.get(CollabDocument, doc_id)


_JOIN_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # geen 0/O/1/I/L


def _gen_join_code(db: DbSession) -> str:
    """Unieke 8-char code ("K7F2QM9X") — ~40 bits, typbaar in een klas."""
    for _ in range(20):
        code = "".join(secrets.choice(_JOIN_ALPHABET)
                       for _ in range(8))
        exists = db.execute(
            select(CollabDocument.id).where(
                CollabDocument.join_code == code)).first()
        if exists is None:
            return code
    raise CollabError("error", "Could not allocate a join code.")


def get_document_by_ref(db: DbSession, ref: str) -> CollabDocument | None:
    """Doc-id of join-code → document. De code is hoofdletter-ongevoelig
    en '-'/' '-vrij (K7F2-QM9X == k7f2qm9x)."""
    cdoc = get_document(db, ref)
    if cdoc is not None:
        return cdoc
    code = "".join(ch for ch in str(ref or "").upper()
                   if ch.isalnum())
    if not code:
        return None
    return db.execute(
        select(CollabDocument).where(
            func.upper(CollabDocument.join_code) == code)
    ).scalar_one_or_none()


def _ensure_join_code(db: DbSession, cdoc: CollabDocument) -> None:
    """Lazy backfill voor docs die vóór de feature zijn aangemaakt
    (shouldn't happen post-migratie, maar defensief)."""
    if cdoc.join_code:
        return
    cdoc.join_code = _gen_join_code(db)


def _wb_permission(db: DbSession, cdoc: CollabDocument,
                   user: User) -> str | None:
    doc = db.get(SharedDocument, cdoc.resource_id)
    if doc is None or doc.doc_type != "whiteboard":
        return None
    if doc.status != DocumentStatus.ACTIVE.value:
        return None
    return share_service.effective_permission(db, doc, user)


def _note_permission(db: DbSession, cdoc: CollabDocument,
                     user: User) -> str | None:
    if not cdoc.workspace_id:
        return None
    try:
        ws = ws_svc.require_workspace(db, cdoc.workspace_id)
        member = ws_svc.require_member(db, ws, user)
    except ws_svc.WorkspaceError as e:
        if e.code == "not_member":
            return None  # anti-enumeration: same as wb not_found
        raise CollabError(e.code, e.message) from e
    if ws.status == WorkspaceStatus.ARCHIVED.value:
        return "viewer"  # archived workspace: read-only
    return "editor" if ROLE_RANK.get(member.role, 0) >= ROLE_RANK[
        "member"] else "viewer"


def permission_for(db: DbSession, cdoc: CollabDocument,
                   user: User) -> str | None:
    """Fresh permission check: 'owner'|'editor'|'viewer'|None."""
    _check_account(user)
    if cdoc.status != CollabDocumentStatus.ACTIVE.value \
            and cdoc.status != CollabDocumentStatus.ARCHIVED.value:
        return None
    if cdoc.resource_type == CollabResourceType.WHITEBOARD.value:
        perm = _wb_permission(db, cdoc, user)
        if perm is None:
            return None
        return {"owner": "owner", "editor": "editor",
                "viewer": "viewer"}[perm]
    if cdoc.resource_type == CollabResourceType.NOTE.value:
        return _note_permission(db, cdoc, user)
    return None


def require_access(db: DbSession, cdoc: CollabDocument, user: User,
                   minimum: str = "viewer") -> str:
    """Raise CollabError unless the user holds at least ``minimum``."""
    try:
        perm = permission_for(db, cdoc, user)
    except CollabError:
        raise
    if perm is None:
        raise CollabError("not_found", "Document not found.")
    rank = {"viewer": 1, "editor": 2, "owner": 3}
    # 'owner' (share owner) satisfies 'editor' minimum.
    eff = "editor" if perm == "owner" else perm
    if rank[eff] < rank[minimum]:
        raise CollabError("forbidden", "Insufficient permission.")
    return perm


def require_writable(db: DbSession, cdoc: CollabDocument,
                     user: User) -> str:
    if cdoc.status == CollabDocumentStatus.ARCHIVED.value:
        raise CollabError("document_archived",
                          "This document is archived and read-only.")
    perm = require_access(db, cdoc, user, "editor")
    return perm


# ---------------------------------------------------------------------------
# Document lifecycle
# ---------------------------------------------------------------------------

def _note_seed_state(title: str | None,
                     blocks: list[dict] | None) -> dict[str, Any]:
    """Validate + normalize a note seed into canonical state."""
    from services import collab_ops
    state: dict[str, Any] = {"title": "", "blocks": []}
    if title is not None:
        if not isinstance(title, str):
            raise CollabError("invalid", "title must be a string.")
        state["title"] = title[: collab_state.NOTE_MAX_TITLE_CHARS]
    for raw in (blocks or [])[: collab_state.NOTE_MAX_BLOCKS]:
        try:
            b = collab_ops._note_check_block(raw)  # noqa: SLF001
        except collab_state.OpReject as e:
            raise CollabError("invalid", e.message) from e
        if not b["id"]:
            import uuid
            b["id"] = uuid.uuid4().hex[:16]
        state["blocks"].append(b)
    return state


def create_document(db: DbSession, user: User, *,
                    resource_type: str, resource_id: str | None,
                    workspace_id: str | None = None,
                    project_id: str | None = None,
                    title: str | None = None,
                    note_blocks: list[dict] | None = None
                    ) -> CollabDocument:
    """Create (or return existing) collaboration document."""
    _check_account(user)
    if resource_type not in SUPPORTED_COLLAB_TYPES:
        raise CollabError("unsupported_type",
                          f"Unsupported resource type '{resource_type}'.")

    if resource_type == CollabResourceType.WHITEBOARD.value:
        if not resource_id:
            raise CollabError("invalid", "resource_id is required.")
        shared = db.get(SharedDocument, resource_id)
        if shared is None or shared.doc_type != "whiteboard" \
                or shared.status != DocumentStatus.ACTIVE.value:
            raise CollabError("not_found", "Document not found.")
        perm = share_service.effective_permission(db, shared, user)
        if perm not in ("owner", "editor"):
            raise CollabError("forbidden",
                              "Editor access is required to collaborate.")
        # Optional workspace/project context — membership verified, but
        # Share permission remains the access gate.
        if workspace_id:
            ws = ws_svc.require_workspace(db, workspace_id)
            ws_svc.require_member(db, ws, user)
            if ws.status in (WorkspaceStatus.SUSPENDED.value,
                             WorkspaceStatus.DELETED.value):
                raise CollabError("workspace_unavailable",
                                  "Workspace is not available.")
        if project_id and workspace_id:
            proj = db.get(Project, project_id)
            if proj is None or proj.workspace_id != workspace_id:
                raise CollabError("not_found", "Project not found.")
        existing = db.execute(
            select(CollabDocument).where(
                CollabDocument.resource_type == resource_type,
                CollabDocument.resource_id == resource_id)
        ).scalar_one_or_none()
        if existing is not None:
            require_access(db, existing, user, "viewer")
            return existing
        # Seed state from the Share document's current content.
        try:
            content, _v = share_service.read_content(db, shared)
            seed = json.loads(content.decode("utf-8"))
            if not isinstance(seed, dict) or "pages" not in seed:
                raise ValueError("not a whiteboard document")
        except Exception as e:
            raise CollabError(
                "invalid_seed",
                "Shared document content is not a valid whiteboard.") from e
        cdoc = CollabDocument(
            resource_type=resource_type, resource_id=resource_id,
            workspace_id=workspace_id, project_id=project_id,
            title=title or shared.display_name,
            join_code=_gen_join_code(db),
            created_by_user_id=user.id)
        db.add(cdoc)
        db.flush()
        collab_state._cache[cdoc.id] = {  # noqa: SLF001
            "state": seed, "revision": 0}
        collab_state.write_snapshot(
            db, cdoc, CollabSnapshotKind.AUTO.value, user.id)
        return cdoc

    # --- note ---
    if not workspace_id:
        raise CollabError("invalid",
                          "Collaborative notes require a workspace.")
    ws = ws_svc.require_workspace(db, workspace_id)
    member = ws_svc.require_member(db, ws, user)
    ws_svc.require_role(member, "member")  # viewers cannot create
    ws_svc.require_writable(db, ws, member)
    if project_id:
        proj = db.get(Project, project_id)
        if proj is None or proj.workspace_id != workspace_id:
            raise CollabError("not_found", "Project not found.")
    import uuid
    rid = resource_id or f"note_{uuid.uuid4().hex[:20]}"
    existing = db.execute(
        select(CollabDocument).where(
            CollabDocument.resource_type == resource_type,
            CollabDocument.resource_id == rid)
        ).scalar_one_or_none()
    if existing is not None:
        require_access(db, existing, user, "viewer")
        return existing
    state = _note_seed_state(title, note_blocks)
    cdoc = CollabDocument(
        resource_type=resource_type, resource_id=rid,
        workspace_id=workspace_id, project_id=project_id,
        title=(title or "")[:200], join_code=_gen_join_code(db),
        created_by_user_id=user.id)
    db.add(cdoc)
    db.flush()
    collab_state._cache[cdoc.id] = {"state": state, "revision": 0}  # noqa
    collab_state.write_snapshot(
        db, cdoc, CollabSnapshotKind.AUTO.value, user.id)
    return cdoc


def list_documents(db: DbSession, user: User) -> list[dict]:
    """Collaboration documents visible to this account."""
    _check_account(user)
    rows = db.execute(
        select(CollabDocument).where(
            CollabDocument.status.in_(
                [CollabDocumentStatus.ACTIVE.value,
                 CollabDocumentStatus.ARCHIVED.value]))
        .order_by(CollabDocument.updated_at.desc())
        .limit(200)
    ).scalars().all()
    out = []
    for cdoc in rows:
        perm = permission_for(db, cdoc, user)
        if perm is not None:
            out.append(document_dict(db, cdoc, perm))
    return out


def document_dict(db: DbSession, cdoc: CollabDocument,
                  perm: str) -> dict:
    creator = db.get(User, cdoc.created_by_user_id)
    ws_name = None
    if cdoc.workspace_id:
        ws = db.get(Workspace, cdoc.workspace_id)
        ws_name = ws.name if ws else None
    _ensure_join_code(db, cdoc)
    return {
        "id": cdoc.id, "join_code": cdoc.join_code,
        "resource_type": cdoc.resource_type,
        "resource_id": cdoc.resource_id,
        "workspace_id": cdoc.workspace_id, "workspace_name": ws_name,
        "project_id": cdoc.project_id, "title": cdoc.title,
        "revision": cdoc.current_revision,
        "status": cdoc.status, "permission": perm,
        "created_by": {"id": creator.id, "username": creator.username,
                       "display_name": creator.display_name}
        if creator else None,
        "created_at": cdoc.created_at.isoformat(),
        "updated_at": cdoc.updated_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# State & operation log
# ---------------------------------------------------------------------------

def get_state(db: DbSession, cdoc: CollabDocument,
              user: User) -> dict:
    perm = require_access(db, cdoc, user, "viewer")
    state = collab_state.load(db, cdoc)
    return {"document": document_dict(db, cdoc, perm),
            "revision": cdoc.current_revision,
            "snapshot_revision": cdoc.snapshot_revision,
            "state": state}


def operations_after(db: DbSession, cdoc: CollabDocument, user: User,
                     after_seq: int) -> dict:
    require_access(db, cdoc, user, "viewer")
    if after_seq < cdoc.snapshot_revision:
        return {"resync_required": True,
                "revision": cdoc.current_revision,
                "snapshot_revision": cdoc.snapshot_revision}
    ops = db.execute(
        select(CollabOperation)
        .where(CollabOperation.document_id == cdoc.id,
               CollabOperation.seq > after_seq)
        .order_by(CollabOperation.seq)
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


def submit_ops(db: DbSession, cdoc: CollabDocument, user: User,
               ops: list[dict], base_revision: int | None
               ) -> dict:
    """Validate + persist a batch; caller commits then emits events."""
    require_writable(db, cdoc, user)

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

    # Outdated-revision guard: clients too far behind must resync
    # rather than risk applying ops against a stale mental model.
    if isinstance(base_revision, int) and \
            cdoc.current_revision - base_revision > STALE_REVISION_WINDOW:
        raise CollabError(
            "resync_required",
            "Document changed substantially; resynchronize first.",
            current_revision=cdoc.current_revision)

    # Serialize concurrent submissions on the document row.
    locked = db.execute(
        select(CollabDocument)
        .where(CollabDocument.id == cdoc.id)
        .with_for_update()
    ).scalar_one()
    accepted, rejected = collab_state.apply_batch(
        db, locked, user.id, ops)
    snap = collab_state.maybe_auto_snapshot(db, locked, user.id)
    if snap is not None:
        collab_state.prune_old_ops(db, locked)
    return {
        "revision": locked.current_revision,
        "accepted": accepted, "rejected": rejected,
        "snapshot": snap is not None,
    }


# ---------------------------------------------------------------------------
# Presence / sessions (ephemeral)
# ---------------------------------------------------------------------------

def join_session(db: DbSession, cdoc: CollabDocument, user: User,
                 state: str = "viewing") -> dict:
    perm = require_access(db, cdoc, user, "viewer")
    sid = collab_events.join(
        cdoc.id, user.id, name=user.display_name or user.username,
        username=user.username, state=state)
    if collab_events.maybe_emit_presence(cdoc.id):
        emit_presence(cdoc.id)
    rec = collab_events.session_record(cdoc.id, sid)
    return {"session_id": sid, "permission": perm,
            "revision": cdoc.current_revision,
            "name": (rec or {}).get("name")
                    or user.display_name or user.username,
            "participants": collab_events.participants(cdoc.id)}


def leave_session(db: DbSession, cdoc: CollabDocument, user: User,
                  session_id: str) -> dict:
    require_access(db, cdoc, user, "viewer")
    collab_events.leave(cdoc.id, session_id)
    if collab_events.maybe_emit_presence(cdoc.id):
        emit_presence(cdoc.id)
    return {"left": True}


def heartbeat(db: DbSession, cdoc: CollabDocument, user: User,
              session_id: str, state: str | None,
              cursor: dict | None = None) -> dict:
    """Touch presence AND re-validate access (revocation check).

    ``cursor`` is an optional ephemeral pointer payload
    ({page,x,y,zoom,select,tool}) — bounded, never persisted."""
    perm = permission_for(db, cdoc, user)
    if perm is None:
        collab_events.leave(cdoc.id, session_id)
        raise CollabError("access_revoked",
                          "Your access to this document was revoked.")
    cur = None
    if isinstance(cursor, dict):
        try:
            if len(json.dumps(cursor, ensure_ascii=False)
                   .encode()) <= 2048:
                cur = cursor
        except (TypeError, ValueError):
            cur = None
    rec, cursor_changed = collab_events.heartbeat(
        cdoc.id, session_id, state=state, cursor=cur)
    if rec is None:
        raise CollabError("session_expired",
                          "Collaboration session expired; rejoin.")
    if cursor_changed and collab_events.emit_cursor_allowed(session_id):
        emit_cursor(cdoc.id, rec)
    return {"ok": True, "permission": perm,
            "revision": cdoc.current_revision,
            "participants": collab_events.participants(cdoc.id)}


def participants(db: DbSession, cdoc: CollabDocument,
                 user: User) -> dict:
    perm = require_access(db, cdoc, user, "viewer")
    return {"permission": perm, "revision": cdoc.current_revision,
            "participants": collab_events.participants(cdoc.id)}


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------

def create_version(db: DbSession, cdoc: CollabDocument, user: User,
                   label: str | None) -> CollabSnapshot:
    require_writable(db, cdoc, user)
    return collab_state.write_snapshot(
        db, cdoc, CollabSnapshotKind.VERSION.value, user.id,
        label=(label or "")[:120] or None)


def list_versions(db: DbSession, cdoc: CollabDocument,
                  user: User) -> list[CollabSnapshot]:
    require_access(db, cdoc, user, "viewer")
    return db.execute(
        select(CollabSnapshot)
        .where(CollabSnapshot.document_id == cdoc.id,
               CollabSnapshot.kind == CollabSnapshotKind.VERSION.value)
        .order_by(CollabSnapshot.created_at.desc())
        .limit(100)
    ).scalars().all()


def restore_version(db: DbSession, cdoc: CollabDocument, user: User,
                    snapshot_id: str) -> dict:
    """Restore a version as a NEW revision (history is preserved)."""
    require_writable(db, cdoc, user)
    snap = db.get(CollabSnapshot, snapshot_id)
    if snap is None or snap.document_id != cdoc.id \
            or snap.kind != CollabSnapshotKind.VERSION.value:
        raise CollabError("not_found", "Version not found.")
    state = collab_state.read_snapshot(db, snap)
    # Install restored state as the new canonical state.
    cdoc.current_revision += 1
    collab_state._cache[cdoc.id] = {  # noqa: SLF001
        "state": state, "revision": cdoc.current_revision}
    op = CollabOperation(
        document_id=cdoc.id, seq=cdoc.current_revision,
        client_op_id=f"restore_{snap.id[:24]}",
        actor_user_id=user.id, op_type="doc.restored",
        payload={"version_id": snap.id,
                 "restored_revision": snap.revision},
        base_revision=None)
    db.add(op)
    collab_state.write_snapshot(
        db, cdoc, CollabSnapshotKind.AUTO.value, user.id)
    collab_state.prune_old_ops(db, cdoc)
    _activity_note(db, cdoc, user, "collab_version_restored",
                   {"version_id": snap.id})
    return {"revision": cdoc.current_revision}


def set_archived(db: DbSession, cdoc: CollabDocument, user: User,
                 archived: bool) -> None:
    perm = require_access(db, cdoc, user, "viewer")
    # Only share-owner / note workspace owner|admin may archive.
    if cdoc.resource_type == CollabResourceType.WHITEBOARD.value:
        if perm != "owner":
            raise CollabError("forbidden",
                              "Only the document owner can archive.")
    else:
        if perm != "owner":
            member = _note_member(db, cdoc, user)
            if member is None or ROLE_RANK.get(member.role, 0) < \
                    ROLE_RANK["admin"]:
                raise CollabError("forbidden",
                                  "Only workspace admins can archive.")
    cdoc.status = (CollabDocumentStatus.ARCHIVED.value if archived
                   else CollabDocumentStatus.ACTIVE.value)
    from models.base import utcnow
    cdoc.archived_at = utcnow() if archived else None


def _note_member(db: DbSession, cdoc: CollabDocument,
                 user: User) -> WorkspaceMember | None:
    if not cdoc.workspace_id:
        return None
    ws = db.get(Workspace, cdoc.workspace_id)
    if ws is None:
        return None
    return ws_svc.get_member(db, ws.id, user.id)


def _activity_note(db: DbSession, cdoc: CollabDocument, user: User,
                   action: str, detail: dict) -> None:
    """Record meaningful durable events in workspace activity."""
    if not cdoc.workspace_id:
        return
    try:
        ws_svc._activity(  # noqa: SLF001
            db, cdoc.workspace_id, user, action,
            project_id=cdoc.project_id,
            target_type="collab_document", target_id=cdoc.id,
            detail=detail)
    except Exception:
        pass


# ---------------------------------------------------------------------------
# Event fan-out (called AFTER commit by routes)
# ---------------------------------------------------------------------------

def recipients_for(db: DbSession, cdoc: CollabDocument) -> list[str]:
    """Currently-authorized reader set — recomputed per publish."""
    if cdoc.resource_type == CollabResourceType.WHITEBOARD.value:
        shared = db.get(SharedDocument, cdoc.resource_id)
        if shared is None:
            return []
        ids = {shared.owner_user_id}
        rows = db.execute(
            select(DocumentShare.recipient_user_id).where(
                DocumentShare.document_id == shared.id,
                DocumentShare.revoked_at.is_(None))
        ).scalars().all()
        ids.update(rows)
        return list(ids)
    # note: active workspace members
    if not cdoc.workspace_id:
        return []
    rows = db.execute(
        select(WorkspaceMember.user_id).where(
            WorkspaceMember.workspace_id == cdoc.workspace_id,
            WorkspaceMember.status == "active")
    ).scalars().all()
    return list(rows)


def emit_ops(db: DbSession, doc_id: str, revision: int,
             ops: list[dict]) -> None:
    cdoc = db.get(CollabDocument, doc_id)
    if cdoc is None:
        return
    payload_ops = [{"seq": o["seq"], "op_type": o["op_type"],
                    "payload": o["payload"],
                    "actor_user_id": o.get("actor_user_id"),
                    "actor_label": o.get("actor_label")}
                   for o in ops]
    # Lookups de presence-deelnemers: guests (user_id 'guest:…')
    # zitten niet in recipients_for maar hebben wél een SSE-stream.
    recips = set(recipients_for(db, cdoc))
    recips.update(_presence_recipients(doc_id))
    collab_events.emit_to_users(list(recips), {
        "type": "collab.ops", "document_id": doc_id,
        "revision": revision, "ops": payload_ops})


def emit_presence(doc_id: str) -> None:
    collab_events.emit_to_users(
        _presence_recipients(doc_id),
        {"type": "collab.presence", "document_id": doc_id,
         "participants": collab_events.participants(doc_id)})


def _presence_recipients(doc_id: str) -> list[str]:
    """Presence goes only to users with live sessions on the doc."""
    return list({p["user_id"]
                 for p in collab_events.participants(doc_id)})


def emit_cursor(doc_id: str, rec: dict) -> None:
    """WP-COLLAB-A: cursor-update event naar presence-deelnemers.
    Lightweight: geen full roster, alleen de bewogen cursor."""
    collab_events.emit_to_users(_presence_recipients(doc_id), {
        "type": "collab.cursor", "document_id": doc_id,
        "session_id": rec.get("session_id"),
        "user_id": rec.get("user_id"),
        "name": rec.get("name"), "color": rec.get("color"),
        "cursor": rec.get("cursor"),
        "cursor_at": rec.get("cursor_at")})


def emit_document(doc_id: str, revision: int, kind: str) -> None:
    """Meta-level event (restore/archive) — recipients re-authorized."""
    from app.db import SessionLocal
    db = SessionLocal()
    try:
        cdoc = db.get(CollabDocument, doc_id)
        if cdoc is None:
            return
        collab_events.emit_to_users(recipients_for(db, cdoc), {
            "type": "collab.document", "document_id": doc_id,
            "revision": revision, "kind": kind})
    finally:
        db.close()


def overview(db: DbSession) -> dict:
    """Admin aggregate metrics — metadata only, no content."""
    total = db.execute(select(func.count()).select_from(
        CollabDocument)).scalar_one()
    by_type = dict(db.execute(
        select(CollabDocument.resource_type, func.count())
        .group_by(CollabDocument.resource_type)).all())
    active_sessions = collab_events.active_session_count()
    from datetime import datetime, timedelta, timezone
    cutoff = datetime.now(timezone.utc) - timedelta(hours=24)
    ops_24h = db.execute(
        select(func.count()).select_from(CollabOperation).where(
            CollabOperation.created_at >= cutoff)
    ).scalar_one()
    ops_total = db.execute(
        select(func.count()).select_from(CollabOperation)).scalar_one()
    versions = db.execute(
        select(func.count()).select_from(CollabSnapshot).where(
            CollabSnapshot.kind == CollabSnapshotKind.VERSION.value)
    ).scalar_one()
    return {
        "documents_total": total,
        "documents_by_type": by_type,
        "active_sessions": active_sessions,
        "operations_24h": ops_24h,
        "operations_total": ops_total,
        "versions_total": versions,
        "sse_subscribers": collab_events.subscriber_count(),
    }
