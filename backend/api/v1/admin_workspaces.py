"""Admin workspace oversight — /api/v1/admin/workspaces/*

Aggregate operational statistics and workspace metadata search only.
Administrators get NO access to workspace content: there is no
endpoint returning project descriptions beyond metadata, document
contents, or chat messages. Suspend/restore are audited.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session as DbSession

from api.admin_deps import AdminContext, get_current_admin
from app.db import get_db
from services import workspace_service as ws
from services.admin_auth_service import record_event

router = APIRouter(prefix="/admin/workspaces", tags=["admin-workspaces"])


def _fail(e: ws.WorkspaceError) -> None:
    raise HTTPException(
        status.HTTP_404_NOT_FOUND if e.code == "not_found"
        else status.HTTP_400_BAD_REQUEST,
        detail={"code": e.code, "message": e.message})


class SuspendBody(BaseModel):
    reason: str = Field(default="", max_length=300)


@router.get("/overview")
def overview(ctx: AdminContext = Depends(get_current_admin),
             db: DbSession = Depends(get_db)):
    record_event(db, "workspace_overview_viewed", ctx.admin.id,
                 detail={"action": "workspace_overview"})
    db.commit()
    return ws.admin_overview(db)


@router.get("")
def list_workspaces(q: str | None = None,
                    status_filter: str | None = Query(None, alias="status"),
                    page: int = Query(1, ge=1),
                    page_size: int = Query(50, ge=1, le=100),
                    ctx: AdminContext = Depends(get_current_admin),
                    db: DbSession = Depends(get_db)):
    record_event(db, "workspace_list_viewed", ctx.admin.id,
                 detail={"q": bool(q), "status": status_filter})
    db.commit()
    return ws.admin_list(db, q=q, status=status_filter,
                         page=page, page_size=page_size)


@router.post("/{workspace_id}/suspend")
def suspend(workspace_id: str, body: SuspendBody,
            ctx: AdminContext = Depends(get_current_admin),
            db: DbSession = Depends(get_db)):
    try:
        w = ws.admin_suspend(db, ctx.admin.id, workspace_id,
                             body.reason)
        record_event(db, "workspace_suspended", ctx.admin.id,
                     target_type="workspace", target_id=workspace_id,
                     detail={"reason": body.reason[:200] or None})
        db.commit()
    except ws.WorkspaceError as e:
        _fail(e)
    return {"id": w.id, "status": w.status}


@router.post("/{workspace_id}/restore")
def restore(workspace_id: str,
            ctx: AdminContext = Depends(get_current_admin),
            db: DbSession = Depends(get_db)):
    try:
        w = ws.admin_restore(db, ctx.admin.id, workspace_id)
        record_event(db, "workspace_restored", ctx.admin.id,
                     target_type="workspace", target_id=workspace_id)
        db.commit()
    except ws.WorkspaceError as e:
        _fail(e)
    return {"id": w.id, "status": w.status}
