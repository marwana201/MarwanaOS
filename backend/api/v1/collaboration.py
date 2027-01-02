"""Phase I — MarwanaOS Real-Time Collaboration API.

Authenticated endpoints under ``/api/v1/collaboration`` plus the
per-user SSE event stream. All authorization lives in
``services.collab_service`` / ``services.collab_state``; routers only
translate HTTP <-> Pydantic and map errors. Operation payloads are
validated server-side before they touch canonical state.
"""

from __future__ import annotations

import asyncio
import json
import queue as _queue
from typing import Any

from fastapi import (
    APIRouter, Depends, HTTPException, Query, Request, status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session as DbSession

from api.deps import AuthContext, get_current_auth
from app.db import get_db
from schemas.collab import (
    CollabDocumentCreate, CollabHeartbeat, CollabOpsSubmit,
    CollabSessionJoin, CollabVersionCreate,
)
from services import collab_events, collab_state
from services import collab_service as cs
from services.workspace_service import WorkspaceError

router = APIRouter(prefix="/collaboration", tags=["collaboration"])

_HTTP = {
    "not_found": status.HTTP_404_NOT_FOUND,
    "forbidden": status.HTTP_403_FORBIDDEN,
    "account_inactive": status.HTTP_403_FORBIDDEN,
    "not_member": status.HTTP_403_FORBIDDEN,
    "workspace_unavailable": status.HTTP_403_FORBIDDEN,
    "workspace_archived": status.HTTP_409_CONFLICT,
    "document_archived": status.HTTP_409_CONFLICT,
    "access_revoked": status.HTTP_403_FORBIDDEN,
    "session_expired": status.HTTP_409_CONFLICT,
    "resync_required": status.HTTP_409_CONFLICT,
    "invalid": status.HTTP_400_BAD_REQUEST,
    "unsupported_type": status.HTTP_400_BAD_REQUEST,
    "invalid_seed": status.HTTP_400_BAD_REQUEST,
    "invalid_op": status.HTTP_400_BAD_REQUEST,
    "batch_too_large": status.HTTP_413_CONTENT_TOO_LARGE,
    "payload_too_large": status.HTTP_413_CONTENT_TOO_LARGE,
    "document_too_large": status.HTTP_413_CONTENT_TOO_LARGE,
    "limit_reached": status.HTTP_429_TOO_MANY_REQUESTS,
    "storage_error": status.HTTP_500_INTERNAL_SERVER_ERROR,
    "corrupt_state": status.HTTP_500_INTERNAL_SERVER_ERROR,
}


def _fail(e: cs.CollabError) -> None:
    detail: dict[str, Any] = {"code": e.code, "message": e.message}
    if e.current_revision is not None:
        detail["current_revision"] = e.current_revision
    raise HTTPException(_HTTP.get(e.code, status.HTTP_400_BAD_REQUEST),
                        detail=detail)


def _doc_or_404(db: DbSession, doc_id: str):
    # WP-COLLAB-E: doc_id mag de UUID of de korte join-code zijn —
    # de code is het deelbare artefact in de klas.
    cdoc = cs.get_document_by_ref(db, doc_id)
    if cdoc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            detail={"code": "not_found"})
    return cdoc


# ---------------------------------------------------------------------------
# Documents
# ---------------------------------------------------------------------------

@router.get("/documents")
def list_documents(auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    return {"items": cs.list_documents(db, auth.user)}


@router.post("/documents", status_code=status.HTTP_201_CREATED)
def create_document(body: CollabDocumentCreate,
                    auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    try:
        cdoc = cs.create_document(
            db, auth.user, resource_type=body.resource_type,
            resource_id=body.resource_id,
            workspace_id=body.workspace_id,
            project_id=body.project_id, title=body.title,
            note_blocks=body.note_blocks)
        db.commit()
    except cs.CollabError as e:
        _fail(e)
    except WorkspaceError as e:
        _fail(cs.CollabError(e.code, e.message))
    perm = cs.permission_for(db, cdoc, auth.user) or "viewer"
    return cs.document_dict(db, cdoc, perm)


@router.get("/documents/{doc_id}")
def get_document(doc_id: str,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        perm = cs.require_access(db, cdoc, auth.user, "viewer")
    except cs.CollabError as e:
        _fail(e)
    return cs.document_dict(db, cdoc, perm)


@router.get("/documents/{doc_id}/state")
def get_state(doc_id: str,
              auth: AuthContext = Depends(get_current_auth),
              db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        return cs.get_state(db, cdoc, auth.user)
    except cs.CollabError as e:
        _fail(e)
    except collab_state.StateError as e:
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR,
                            detail={"code": e.code,
                                    "message": e.message})


@router.get("/documents/{doc_id}/operations")
def get_operations(doc_id: str, after_seq: int = Query(0, ge=0),
                   auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        return cs.operations_after(db, cdoc, auth.user, after_seq)
    except cs.CollabError as e:
        _fail(e)


@router.post("/documents/{doc_id}/operations")
def submit_operations(doc_id: str, body: CollabOpsSubmit,
                      auth: AuthContext = Depends(get_current_auth),
                      db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    ops = [o.model_dump() for o in body.ops]
    try:
        result = cs.submit_ops(db, cdoc, auth.user, ops,
                               body.base_revision)
        db.commit()
    except cs.CollabError as e:
        db.rollback()
        _fail(e)
    if result["accepted"]:
        # cdoc.id — niet de raw ref: doc_id mag een join-code zijn
        # en emit_ops doet db.get(CollabDocument, …).
        cs.emit_ops(db, cdoc.id, result["revision"],
                    [{**o, "actor_user_id": auth.user.id}
                     for o in result["accepted"]])
    return result


# ---------------------------------------------------------------------------
# Sessions / presence
# ---------------------------------------------------------------------------

@router.post("/documents/{doc_id}/sessions",
             status_code=status.HTTP_201_CREATED)
def join_session(doc_id: str, body: CollabSessionJoin,
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        return cs.join_session(db, cdoc, auth.user, body.state)
    except cs.CollabError as e:
        _fail(e)


@router.post("/documents/{doc_id}/sessions/{session_id}/leave")
def leave_session(doc_id: str, session_id: str,
                  auth: AuthContext = Depends(get_current_auth),
                  db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        return cs.leave_session(db, cdoc, auth.user, session_id)
    except cs.CollabError as e:
        _fail(e)


@router.post("/documents/{doc_id}/sessions/{session_id}/heartbeat")
def heartbeat(doc_id: str, session_id: str, body: CollabHeartbeat,
              auth: AuthContext = Depends(get_current_auth),
              db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        return cs.heartbeat(db, cdoc, auth.user, session_id, body.state,
                            cursor=body.cursor)
    except cs.CollabError as e:
        _fail(e)


@router.get("/documents/{doc_id}/participants")
def get_participants(doc_id: str,
                     auth: AuthContext = Depends(get_current_auth),
                     db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        return cs.participants(db, cdoc, auth.user)
    except cs.CollabError as e:
        _fail(e)


# ---------------------------------------------------------------------------
# Versions
# ---------------------------------------------------------------------------

def _version_out(snap) -> dict:
    return {"id": snap.id, "revision": snap.revision,
            "kind": snap.kind, "label": snap.label,
            "size_bytes": snap.size_bytes,
            "created_at": snap.created_at.isoformat()}


@router.post("/documents/{doc_id}/versions",
             status_code=status.HTTP_201_CREATED)
def create_version(doc_id: str, body: CollabVersionCreate,
                   auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        snap = cs.create_version(db, cdoc, auth.user, body.label)
        db.commit()
    except cs.CollabError as e:
        db.rollback()
        _fail(e)
    return _version_out(snap)


@router.get("/documents/{doc_id}/versions")
def list_versions(doc_id: str,
                  auth: AuthContext = Depends(get_current_auth),
                  db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        snaps = cs.list_versions(db, cdoc, auth.user)
    except cs.CollabError as e:
        _fail(e)
    return {"items": [_version_out(s) for s in snaps]}


@router.post("/documents/{doc_id}/versions/{version_id}/restore")
def restore_version(doc_id: str, version_id: str,
                    auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        result = cs.restore_version(db, cdoc, auth.user, version_id)
        db.commit()
    except cs.CollabError as e:
        db.rollback()
        _fail(e)
    cs.emit_document(cdoc.id, result["revision"], "restored")
    return result


# ---------------------------------------------------------------------------
# Archive / restore (collaboration session control)
# ---------------------------------------------------------------------------

@router.post("/documents/{doc_id}/archive")
def archive_document(doc_id: str,
                     auth: AuthContext = Depends(get_current_auth),
                     db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        cs.set_archived(db, cdoc, auth.user, True)
        db.commit()
    except cs.CollabError as e:
        db.rollback()
        _fail(e)
    cs.emit_document(cdoc.id, cdoc.current_revision, "archived")
    return {"status": cdoc.status}


@router.post("/documents/{doc_id}/restore")
def restore_document(doc_id: str,
                     auth: AuthContext = Depends(get_current_auth),
                     db: DbSession = Depends(get_db)):
    cdoc = _doc_or_404(db, doc_id)
    try:
        cs.set_archived(db, cdoc, auth.user, False)
        db.commit()
    except cs.CollabError as e:
        db.rollback()
        _fail(e)
    cs.emit_document(cdoc.id, cdoc.current_revision, "active")
    return {"status": cdoc.status}


# ---------------------------------------------------------------------------
# Realtime — authenticated SSE stream (per-user, doc-scoped events)
# ---------------------------------------------------------------------------

@router.get("/events")
async def events_stream(auth: AuthContext = Depends(get_current_auth)):
    """SSE stream of collaboration events for the caller's account.

    Events (``collab.ops``, ``collab.presence``, ``collab.document``)
    are addressed per-user at publish time to the currently authorized
    reader set. Clients treat events as hints and re-fetch over REST —
    the operation log is the source of truth.
    """
    user_id = auth.user.id
    q = collab_events.subscribe(user_id)

    async def _gen():
        try:
            yield 'data: {"type": "connected"}\n\n'
            while True:
                try:
                    evt = await asyncio.to_thread(q.get, True, 25)
                    yield f"data: {json.dumps(evt)}\n\n"
                except _queue.Empty:
                    yield ": heartbeat\n\n"
        finally:
            collab_events.unsubscribe(user_id, q)

    return StreamingResponse(
        _gen(), media_type="text/event-stream",
        headers={"Cache-Control": "no-cache",
                 "X-Accel-Buffering": "no"})
