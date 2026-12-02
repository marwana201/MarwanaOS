"""Phase H — MarwanaOS Workspaces API.

Authenticated user endpoints under ``/api/v1/workspaces``. All
authorization is enforced in ``services.workspace_service``; routers
only translate HTTP <-> Pydantic and map errors.
"""

from __future__ import annotations

from typing import Any

from fastapi import (
    APIRouter, Depends, HTTPException, Query, Request, status,
)
from sqlalchemy.orm import Session as DbSession

from api.deps import AuthContext, get_current_auth
from app.config import get_settings
from app.db import get_db
from models.user import User
from schemas.workspace import (
    InviteMember, MemberRoleUpdate, ProjectCreate, ProjectUpdate,
    ResourceLink, TransferOwnership, WorkspaceChatLink,
    WorkspaceCreate, WorkspaceUpdate,
)
from security.rate_limit import limiter
from services import invitation_service as inv_svc
from services import workspace_service as ws

router = APIRouter(prefix="/workspaces", tags=["workspaces"])


def _fail(e: ws.WorkspaceError) -> None:
    http = {
        "not_found": status.HTTP_404_NOT_FOUND,
        "not_member": status.HTTP_403_FORBIDDEN,
        "forbidden": status.HTTP_403_FORBIDDEN,
        "account_inactive": status.HTTP_403_FORBIDDEN,
        "workspace_unavailable": status.HTTP_403_FORBIDDEN,
        "workspace_archived": status.HTTP_409_CONFLICT,
        "project_archived": status.HTTP_409_CONFLICT,
        "already_linked": status.HTTP_409_CONFLICT,
        "cannot_remove_owner": status.HTTP_403_FORBIDDEN,
        "owner_cannot_leave": status.HTTP_400_BAD_REQUEST,
        "self_change": status.HTTP_400_BAD_REQUEST,
        "use_leave": status.HTTP_400_BAD_REQUEST,
        "limit_reached": status.HTTP_429_TOO_MANY_REQUESTS,
        "disabled": status.HTTP_503_SERVICE_UNAVAILABLE,
    }.get(e.code, status.HTTP_400_BAD_REQUEST)
    raise HTTPException(http, detail={"code": e.code,
                                      "message": e.message})


def _rate_limit(request: Request, bucket: str, limit: int,
                window: int) -> None:
    ok, retry = limiter.check(
        f"ws:{bucket}:{request.client.host if request.client else '?'}",
        limit, window)
    if not ok:
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            detail={"code": "rate_limited", "retry_after": retry})


def _ws_or_404(db: DbSession, ws_id: str, user: User):
    w = ws.get_workspace(db, ws_id)
    if w is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND,
                            detail={"code": "not_found",
                                    "message": "Workspace not found."})
    return w


def _commit(db: DbSession) -> None:
    try:
        db.commit()
    except Exception:
        db.rollback()
        raise


# ---------------------------------------------------------------------------
# Workspaces
# ---------------------------------------------------------------------------

@router.get("")
def list_workspaces(auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    return {"items": ws.list_workspaces(db, auth.user)}


@router.post("", status_code=status.HTTP_201_CREATED)
def create_workspace(body: WorkspaceCreate, request: Request,
                     auth: AuthContext = Depends(get_current_auth),
                     db: DbSession = Depends(get_db)):
    _rate_limit(request, "create",
                get_settings().rate_limit_workspace_create_per_day,
                86400)
    try:
        w = ws.create_workspace(
            db, auth.user, name=body.name,
            description=body.description, visibility=body.visibility)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.workspace_dict(db, w,
                             ws.get_member(db, w.id, auth.user.id))


@router.get("/{workspace_id}")
def workspace_detail(workspace_id: str,
                     auth: AuthContext = Depends(get_current_auth),
                     db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        return ws.workspace_detail(db, w, auth.user)
    except ws.WorkspaceError as e:
        _fail(e)


@router.patch("/{workspace_id}")
def update_workspace(workspace_id: str, body: WorkspaceUpdate,
                     auth: AuthContext = Depends(get_current_auth),
                     db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        ws.update_workspace(
            db, w, auth.user, name=body.name,
            description=body.description, visibility=body.visibility)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.workspace_dict(db, w,
                             ws.get_member(db, w.id, auth.user.id))


@router.post("/{workspace_id}/archive")
def archive_workspace(workspace_id: str,
                      auth: AuthContext = Depends(get_current_auth),
                      db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        ws.archive_workspace(db, w, auth.user)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.workspace_dict(db, w,
                             ws.get_member(db, w.id, auth.user.id))


@router.post("/{workspace_id}/restore")
def restore_workspace(workspace_id: str,
                      auth: AuthContext = Depends(get_current_auth),
                      db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        ws.restore_workspace(db, w, auth.user)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.workspace_dict(db, w,
                             ws.get_member(db, w.id, auth.user.id))


@router.post("/{workspace_id}/transfer")
def transfer_ownership(workspace_id: str, body: TransferOwnership,
                       auth: AuthContext = Depends(get_current_auth),
                       db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        ws.transfer_ownership(db, w, auth.user, body.user)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.workspace_dict(db, w,
                             ws.get_member(db, w.id, auth.user.id))


@router.delete("/{workspace_id}")
def delete_workspace(workspace_id: str,
                     auth: AuthContext = Depends(get_current_auth),
                     db: DbSession = Depends(get_db)):
    """Owner-only soft delete — history and resources are preserved."""
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        ws.soft_delete_workspace(db, w, auth.user)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return {"ok": True}


@router.post("/{workspace_id}/chat")
def ensure_chat(workspace_id: str,
                auth: AuthContext = Depends(get_current_auth),
                db: DbSession = Depends(get_db)):
    """Get-or-create the workspace's primary group conversation."""
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        m = ws.require_member(db, w, auth.user)
        if m.role == "viewer":
            raise ws.WorkspaceError(
                "forbidden", "Viewers cannot access workspace chat.")
        conv = ws.ensure_workspace_conversation(db, w, auth.user)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return {"conversation_id": conv.id, "title": conv.title}


# ---------------------------------------------------------------------------
# Members
# ---------------------------------------------------------------------------

@router.get("/{workspace_id}/members")
def list_members(workspace_id: str,
                 status_filter: str | None = Query(None, alias="status"),
                 auth: AuthContext = Depends(get_current_auth),
                 db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        return {"items": ws.list_members(db, w, auth.user,
                                         status=status_filter)}
    except ws.WorkspaceError as e:
        _fail(e)


@router.patch("/{workspace_id}/members/{user_ref}/role")
def set_role(workspace_id: str, user_ref: str, body: MemberRoleUpdate,
             auth: AuthContext = Depends(get_current_auth),
             db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        tm = ws.set_member_role(db, w, auth.user, user_ref, body.role)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.member_dict(db, tm)


@router.delete("/{workspace_id}/members/{user_ref}")
def remove_member(workspace_id: str, user_ref: str,
                  auth: AuthContext = Depends(get_current_auth),
                  db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        ws.remove_member(db, w, auth.user, user_ref)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return {"ok": True}


@router.post("/{workspace_id}/leave")
def leave_workspace(workspace_id: str,
                    auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        ws.leave_workspace(db, w, auth.user)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return {"ok": True}


# ---------------------------------------------------------------------------
# Invitations (Phase F backed)
# ---------------------------------------------------------------------------

@router.post("/{workspace_id}/invitations",
             status_code=status.HTTP_201_CREATED)
def invite_member(workspace_id: str, body: InviteMember,
                  request: Request,
                  auth: AuthContext = Depends(get_current_auth),
                  db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        inv, token = ws.invite_member(
            db, w, auth.user, email=body.email, role=body.role)
        inv_svc.notify_invitation_created(db, inv)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    except inv_svc.InvitationError as e:
        raise HTTPException(status.HTTP_400_BAD_REQUEST,
                            detail={"code": e.code,
                                    "message": e.message})
    url = inv_svc.invite_url(db, inv, token)
    return {"id": inv.id, "invite_url": url,
            "expires_at": inv.expires_at.isoformat()}


@router.get("/{workspace_id}/invitations")
def list_invitations(workspace_id: str,
                     auth: AuthContext = Depends(get_current_auth),
                     db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        return {"items": ws.list_invitations(db, w, auth.user)}
    except ws.WorkspaceError as e:
        _fail(e)


@router.delete("/{workspace_id}/invitations/{invitation_id}")
def revoke_invitation(workspace_id: str, invitation_id: str,
                      auth: AuthContext = Depends(get_current_auth),
                      db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        ws.revoke_invitation(db, w, auth.user, invitation_id)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return {"ok": True}


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

@router.get("/{workspace_id}/projects")
def list_projects(workspace_id: str,
                  include_archived: bool = False,
                  auth: AuthContext = Depends(get_current_auth),
                  db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        return {"items": ws.list_projects(
            db, w, auth.user, include_archived=include_archived)}
    except ws.WorkspaceError as e:
        _fail(e)


@router.post("/{workspace_id}/projects",
             status_code=status.HTTP_201_CREATED)
def create_project(workspace_id: str, body: ProjectCreate,
                   auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        p = ws.create_project(db, w, auth.user, name=body.name,
                              description=body.description)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.project_dict(p)


@router.get("/{workspace_id}/projects/{project_id}")
def project_detail(workspace_id: str, project_id: str,
                   auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        return ws.project_detail(db, w, auth.user, project_id)
    except ws.WorkspaceError as e:
        _fail(e)


@router.patch("/{workspace_id}/projects/{project_id}")
def update_project(workspace_id: str, project_id: str,
                   body: ProjectUpdate,
                   auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        p = ws.update_project(db, w, auth.user, project_id,
                              name=body.name,
                              description=body.description)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.project_dict(p)


@router.post("/{workspace_id}/projects/{project_id}/archive")
def archive_project(workspace_id: str, project_id: str,
                    complete: bool = False,
                    auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        p = ws.archive_project(db, w, auth.user, project_id,
                               complete=complete)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.project_dict(p)


@router.post("/{workspace_id}/projects/{project_id}/restore")
def restore_project(workspace_id: str, project_id: str,
                    auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        p = ws.restore_project(db, w, auth.user, project_id)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.project_dict(p)


# ---------------------------------------------------------------------------
# Resources
# ---------------------------------------------------------------------------

@router.get("/{workspace_id}/resources")
def list_resources(workspace_id: str,
                   project_id: str | None = None,
                   auth: AuthContext = Depends(get_current_auth),
                   db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        return {"items": ws.list_resources(
            db, w, auth.user, project_id=project_id)}
    except ws.WorkspaceError as e:
        _fail(e)


@router.post("/{workspace_id}/resources",
             status_code=status.HTTP_201_CREATED)
def link_resource(workspace_id: str, body: ResourceLink,
                  auth: AuthContext = Depends(get_current_auth),
                  db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        r = ws.link_resource(db, w, auth.user,
                             resource_type=body.resource_type,
                             resource_id=body.resource_id,
                             project_id=body.project_id)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return ws.resource_dict(r)


@router.delete("/{workspace_id}/resources/{resource_ref_id}")
def unlink_resource(workspace_id: str, resource_ref_id: str,
                    auth: AuthContext = Depends(get_current_auth),
                    db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        ws.unlink_resource(db, w, auth.user, resource_ref_id)
        _commit(db)
    except ws.WorkspaceError as e:
        _fail(e)
    return {"ok": True}


# ---------------------------------------------------------------------------
# Activity
# ---------------------------------------------------------------------------

@router.get("/{workspace_id}/activity")
def list_activity(workspace_id: str,
                  before_id: int | None = None,
                  limit: int = Query(50, ge=1, le=100),
                  auth: AuthContext = Depends(get_current_auth),
                  db: DbSession = Depends(get_db)):
    w = _ws_or_404(db, workspace_id, auth.user)
    try:
        return ws.list_activity(db, w, auth.user,
                                before_id=before_id, limit=limit)
    except ws.WorkspaceError as e:
        _fail(e)
