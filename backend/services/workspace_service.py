"""Phase H — MarwanaOS Workspaces: business logic.

Layers: routers translate HTTP <-> Pydantic; everything security-
relevant lives here. Authorization is always server-side:

    account status -> workspace exists/status -> membership -> role
    -> operation -> (project scope / resource permission)

Policies (documented in PHASE_H_WORKSPACES.md):
* Workspace membership is the baseline boundary for ALL projects —
  there are no project-level grants in Phase H.
* Viewer members can read workspace/project/resource metadata but
  cannot mutate anything and are NOT added to workspace chat
  conversations.
* Archived workspaces are read-only for members; owner/admin can
  restore. Suspended/deleted workspaces deny all member access.
* Workspace-linked chat conversations additionally require active
  workspace membership (enforced in chat_service.require_member);
  workspace membership changes are synced into the conversation's
  member rows so chat authz stays consistent.
* Linked resources keep their ORIGINAL permission system
  authoritative — linking never copies content and never grants
  access by itself.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from models.base import utcnow
from models.chat import (
    Conversation, ConversationMember, ConversationStatus,
    ConversationType, MemberRole as ChatRole, MemberStatus as ChatMemberStatus,
)
from models.invitation import Invitation, InvitationStatus
from models.notification import NotificationCategory
from models.share import DocumentStatus, SharedDocument
from models.user import AccountStatus, User
from models.workspace import (
    ASSIGNABLE_ROLES, Project, ProjectStatus, ROLE_RANK,
    SUPPORTED_RESOURCE_TYPES, Workspace, WorkspaceActivity,
    WorkspaceActivityType, WorkspaceMember, WorkspaceResource,
    WorkspaceResourceType, WorkspaceRole, WorkspaceStatus,
    WorkspaceVisibility, WsMemberStatus,
)
from services import chat_service as cs
from services import invitation_service as inv_svc
from services import notification_service as notif
from services import share_service


class WorkspaceError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and dt.tzinfo is None:
        return dt.replace(tzinfo=utcnow().tzinfo)
    return dt


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text).encode(
        "ascii", "ignore").decode()
    text = re.sub(r"[^a-zA-Z0-9]+", "-", text).strip("-").lower()
    return text[:70] or "workspace"


def _unique_slug(db: Session, model, column, base: str,
                 exclude_id: str | None = None) -> str:
    slug = base
    n = 2
    while True:
        q = select(model.id).where(column == slug)
        if exclude_id:
            q = q.where(model.id != exclude_id)
        if db.execute(q).first() is None:
            return slug
        slug = f"{base[:60]}-{n}"
        n += 1


def _activity(db: Session, workspace_id: str, actor: User | None,
              action: str, *, project_id: str | None = None,
              target_type: str | None = None,
              target_id: str | None = None,
              detail: dict | None = None) -> None:
    db.add(WorkspaceActivity(
        workspace_id=workspace_id,
        project_id=project_id,
        actor_user_id=actor.id if actor else None,
        action=action, target_type=target_type, target_id=target_id,
        detail=detail or {}))


def _notify(db: Session, user_ids: list[str], *, title: str,
            body: str, metadata: dict | None = None) -> None:
    ids = [u for u in dict.fromkeys(user_ids) if u]
    if not ids:
        return
    notif.notify_users(
        db, ids, title=title, body=body,
        category=NotificationCategory.GENERAL.value,
        extra_metadata=metadata or {})


# ---------------------------------------------------------------------------
# Authorization core
# ---------------------------------------------------------------------------

def get_member(db: Session, workspace_id: str,
               user_id: str) -> WorkspaceMember | None:
    return db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == workspace_id,
            WorkspaceMember.user_id == user_id,
            WorkspaceMember.status == WsMemberStatus.ACTIVE.value)
    ).scalar_one_or_none()


def get_workspace(db: Session, workspace_id: str) -> Workspace | None:
    return db.get(Workspace, workspace_id)


def require_workspace(db: Session, workspace_id: str) -> Workspace:
    ws = db.get(Workspace, workspace_id)
    if ws is None or ws.status == WorkspaceStatus.DELETED.value:
        raise WorkspaceError("not_found", "Workspace not found.")
    return ws


def require_member(db: Session, ws: Workspace,
                   user: User) -> WorkspaceMember:
    if user.status != AccountStatus.ACTIVE.value:
        raise WorkspaceError("account_inactive",
                             "This account cannot access workspaces.")
    if ws.status in (WorkspaceStatus.SUSPENDED.value,
                     WorkspaceStatus.DELETED.value):
        raise WorkspaceError("workspace_unavailable",
                             "This workspace is not available.")
    m = get_member(db, ws.id, user.id)
    if m is None:
        raise WorkspaceError("not_member",
                             "You are not a member of this workspace.")
    return m


def require_role(member: WorkspaceMember, *roles: str) -> None:
    if ROLE_RANK.get(member.role, 0) < min(
            ROLE_RANK[r] for r in roles):
        raise WorkspaceError("forbidden", "Insufficient workspace role.")


def require_writable(db: Session, ws: Workspace,
                     member: WorkspaceMember) -> None:
    """Archived workspaces are read-only for everyone."""
    if ws.status == WorkspaceStatus.ARCHIVED.value:
        raise WorkspaceError("workspace_archived",
                             "This workspace is archived and read-only.")


def _check_account(user: User) -> None:
    if user.status != AccountStatus.ACTIVE.value:
        raise WorkspaceError("account_inactive",
                             "This account cannot use workspaces.")


# ---------------------------------------------------------------------------
# Serialization
# ---------------------------------------------------------------------------

def _user_brief(u: User | None) -> dict | None:
    if u is None:
        return None
    return {"id": u.id, "username": u.username,
            "display_name": u.display_name, "status": u.status}


def workspace_dict(db: Session, ws: Workspace,
                   member: WorkspaceMember | None = None) -> dict:
    owner = db.get(User, ws.owner_user_id)
    counts = db.execute(
        select(func.count()).select_from(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ws.id,
            WorkspaceMember.status == WsMemberStatus.ACTIVE.value)
    ).scalar_one()
    projects = db.execute(
        select(func.count()).select_from(Project).where(
            Project.workspace_id == ws.id,
            Project.status != ProjectStatus.ARCHIVED.value)
    ).scalar_one()
    return {
        "id": ws.id, "name": ws.name, "slug": ws.slug,
        "description": ws.description, "status": ws.status,
        "visibility": ws.visibility,
        "owner": _user_brief(owner),
        "member_count": counts, "project_count": projects,
        "archived_at": ws.archived_at.isoformat()
        if ws.archived_at else None,
        "created_at": ws.created_at.isoformat(),
        "role": member.role if member else None,
    }


def member_dict(db: Session, m: WorkspaceMember) -> dict:
    u = db.get(User, m.user_id)
    return {
        "id": m.id, "user": _user_brief(u), "role": m.role,
        "status": m.status,
        "joined_at": m.joined_at.isoformat() if m.joined_at else None,
        "invited_at": m.invited_at.isoformat() if m.invited_at else None,
    }


def project_dict(p: Project) -> dict:
    return {
        "id": p.id, "workspace_id": p.workspace_id, "name": p.name,
        "slug": p.slug, "description": p.description,
        "status": p.status,
        "created_by_user_id": p.created_by_user_id,
        "archived_at": p.archived_at.isoformat()
        if p.archived_at else None,
        "created_at": p.created_at.isoformat(),
    }


# ---------------------------------------------------------------------------
# Workspace lifecycle
# ---------------------------------------------------------------------------

def create_workspace(db: Session, user: User, *, name: str,
                     description: str | None = None,
                     visibility: str = WorkspaceVisibility.INVITE_ONLY.value
                     ) -> Workspace:
    _check_account(user)
    settings = get_settings()
    if not settings.workspaces_enabled:
        raise WorkspaceError("disabled", "Workspaces are disabled.")
    name = (name or "").strip()
    if not name or len(name) > 120:
        raise WorkspaceError("invalid_name",
                             "Workspace name must be 1-120 characters.")
    if visibility not in (WorkspaceVisibility.PRIVATE.value,
                          WorkspaceVisibility.INVITE_ONLY.value):
        raise WorkspaceError("invalid_visibility",
                             "Invalid workspace visibility.")
    owned = db.execute(
        select(func.count()).select_from(WorkspaceMember).where(
            WorkspaceMember.user_id == user.id,
            WorkspaceMember.status == WsMemberStatus.ACTIVE.value)
    ).scalar_one()
    if owned >= settings.workspace_max_per_user:
        raise WorkspaceError("limit_reached",
                             "Workspace membership limit reached.")

    slug = _unique_slug(db, Workspace, Workspace.slug, slugify(name))
    ws = Workspace(
        name=name, slug=slug,
        description=(description or "").strip()[:2000] or None,
        owner_user_id=user.id, status=WorkspaceStatus.ACTIVE.value,
        visibility=visibility)
    db.add(ws)
    db.flush()
    db.add(WorkspaceMember(
        workspace_id=ws.id, user_id=user.id,
        role=WorkspaceRole.OWNER.value,
        status=WsMemberStatus.ACTIVE.value, joined_at=utcnow()))
    _activity(db, ws.id, user, WorkspaceActivityType.CREATED,
              detail={"name": name, "slug": slug})
    db.flush()
    return ws


def list_workspaces(db: Session, user: User) -> list[dict]:
    _check_account(user)
    rows = db.execute(
        select(Workspace, WorkspaceMember).join(
            WorkspaceMember,
            (WorkspaceMember.workspace_id == Workspace.id)
            & (WorkspaceMember.user_id == user.id)
            & (WorkspaceMember.status == WsMemberStatus.ACTIVE.value))
        .where(Workspace.status != WorkspaceStatus.DELETED.value)
        .order_by(Workspace.updated_at.desc())
    ).all()
    return [workspace_dict(db, ws, m) for ws, m in rows]


def workspace_detail(db: Session, ws: Workspace,
                     user: User) -> dict:
    m = require_member(db, ws, user)
    return workspace_dict(db, ws, m)


def update_workspace(db: Session, ws: Workspace, user: User, *,
                     name: str | None = None,
                     description: str | None = None,
                     visibility: str | None = None) -> Workspace:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    changes = {}
    if name is not None:
        name = name.strip()
        if not name or len(name) > 120:
            raise WorkspaceError("invalid_name",
                                 "Workspace name must be 1-120 characters.")
        if name != ws.name:
            ws.name = name
            changes["name"] = name
    if description is not None:
        desc = description.strip()[:2000] or None
        if desc != ws.description:
            ws.description = desc
            changes["description"] = True
    if visibility is not None:
        if visibility not in (WorkspaceVisibility.PRIVATE.value,
                              WorkspaceVisibility.INVITE_ONLY.value):
            raise WorkspaceError("invalid_visibility",
                                 "Invalid workspace visibility.")
        if visibility != ws.visibility:
            ws.visibility = visibility
            changes["visibility"] = visibility
    if changes:
        db.flush()
        _activity(db, ws.id, user,
                  WorkspaceActivityType.SETTINGS_CHANGED
                  if "name" not in changes else
                  WorkspaceActivityType.RENAMED,
                  detail=changes)
    return ws


def archive_workspace(db: Session, ws: Workspace, user: User) -> Workspace:
    m = require_member(db, ws, user)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    if ws.status == WorkspaceStatus.ACTIVE.value:
        ws.status = WorkspaceStatus.ARCHIVED.value
        ws.archived_at = utcnow()
        _activity(db, ws.id, user, WorkspaceActivityType.ARCHIVED)
        _sync_chat_status(db, ws, ConversationStatus.CLOSED.value)
    return ws


def restore_workspace(db: Session, ws: Workspace, user: User) -> Workspace:
    m = require_member(db, ws, user)
    require_role(m, WorkspaceRole.OWNER.value)
    if ws.status == WorkspaceStatus.ARCHIVED.value:
        ws.status = WorkspaceStatus.ACTIVE.value
        ws.archived_at = None
        _activity(db, ws.id, user, WorkspaceActivityType.RESTORED)
        _sync_chat_status(db, ws, ConversationStatus.ACTIVE.value)
    return ws


def soft_delete_workspace(db: Session, ws: Workspace, user: User,
                          reason: str | None = None) -> Workspace:
    """Owner-only soft delete. Resources/history are preserved."""
    m = require_member(db, ws, user)
    require_role(m, WorkspaceRole.OWNER.value)
    if ws.status == WorkspaceStatus.ACTIVE.value:
        ws.status = WorkspaceStatus.DELETED.value
        _activity(db, ws.id, user, WorkspaceActivityType.DELETED,
                  detail={"reason": (reason or "")[:200] or None})
        _sync_chat_status(db, ws, ConversationStatus.CLOSED.value)
    return ws


# ---------------------------------------------------------------------------
# Membership & roles
# ---------------------------------------------------------------------------

def transfer_ownership(db: Session, ws: Workspace, user: User,
                       target_ref: str) -> Workspace:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value)
    target = cs.resolve_user(db, target_ref)
    if target is None or target.status != AccountStatus.ACTIVE.value:
        raise WorkspaceError("invalid_member",
                             "This account is not available.")
    tm = get_member(db, ws.id, target.id)
    if tm is None or tm.role == WorkspaceRole.OWNER.value:
        raise WorkspaceError("invalid_target",
                             "Target must be an active non-owner "
                             "member.")
    # Atomic within caller's transaction: exactly one owner at all
    # times — demote self first, then promote target.
    m.role = WorkspaceRole.ADMIN.value
    tm.role = WorkspaceRole.OWNER.value
    ws.owner_user_id = target.id
    db.flush()
    _activity(db, ws.id, user,
              WorkspaceActivityType.OWNERSHIP_TRANSFERRED,
              target_type="user", target_id=target.id,
              detail={"new_owner": target.username})
    _sync_chat_roles(db, ws)
    _notify(db, [target.id],
            title="Workspace ownership transferred",
            body=f"You are now the owner of '{ws.name}'.",
            metadata={"workspace_id": ws.id})
    return ws


def leave_workspace(db: Session, ws: Workspace, user: User) -> None:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    if m.role == WorkspaceRole.OWNER.value:
        raise WorkspaceError("owner_cannot_leave",
                             "Transfer ownership before leaving.")
    m.status = WsMemberStatus.LEFT.value
    m.left_at = utcnow()
    db.flush()
    _activity(db, ws.id, user, WorkspaceActivityType.MEMBER_LEFT,
              target_type="user", target_id=user.id)
    _sync_chat_remove(db, ws, user.id)


def remove_member(db: Session, ws: Workspace, user: User,
                  target_ref: str) -> None:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    target = cs.resolve_user(db, target_ref)
    if target is None:
        raise WorkspaceError("invalid_member",
                             "This account is not available.")
    tm = get_member(db, ws.id, target.id)
    if tm is None:
        raise WorkspaceError("not_member", "Not an active member.")
    if tm.role == WorkspaceRole.OWNER.value:
        raise WorkspaceError("cannot_remove_owner",
                             "The owner cannot be removed.")
    if m.role == WorkspaceRole.ADMIN.value and \
            tm.role != WorkspaceRole.MEMBER.value:
        raise WorkspaceError("forbidden",
                             "Admins can only remove members.")
    if target.id == user.id:
        raise WorkspaceError("use_leave", "Use leave for yourself.")
    tm.status = WsMemberStatus.REMOVED.value
    tm.left_at = utcnow()
    db.flush()
    _activity(db, ws.id, user,
              WorkspaceActivityType.MEMBER_REMOVED,
              target_type="user", target_id=target.id)
    _notify(db, [target.id],
            title="Removed from workspace",
            body=f"You were removed from '{ws.name}'.",
            metadata={"workspace_id": ws.id})
    _sync_chat_remove(db, ws, target.id)


def set_member_role(db: Session, ws: Workspace, user: User,
                    target_ref: str, role: str) -> WorkspaceMember:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value)
    if role not in ASSIGNABLE_ROLES:
        raise WorkspaceError("invalid_role",
                             "Role must be admin, member or viewer.")
    target = cs.resolve_user(db, target_ref)
    if target is None:
        raise WorkspaceError("invalid_member",
                             "This account is not available.")
    tm = get_member(db, ws.id, target.id)
    if tm is None:
        raise WorkspaceError("not_member", "Not an active member.")
    if tm.role == WorkspaceRole.OWNER.value:
        raise WorkspaceError("cannot_change_owner",
                             "Use ownership transfer for the owner.")
    if tm.id == m.id:
        raise WorkspaceError("self_change",
                             "You cannot change your own role.")
    old = tm.role
    tm.role = role
    db.flush()
    _activity(db, ws.id, user, WorkspaceActivityType.ROLE_CHANGED,
              target_type="user", target_id=target.id,
              detail={"from": old, "to": role})
    _sync_chat_roles(db, ws)
    return tm


def list_members(db: Session, ws: Workspace, user: User,
                 *, status: str | None = None) -> list[dict]:
    require_member(db, ws, user)
    q = select(WorkspaceMember).where(
        WorkspaceMember.workspace_id == ws.id)
    if status:
        q = q.where(WorkspaceMember.status == status)
    else:
        q = q.where(WorkspaceMember.status ==
                    WsMemberStatus.ACTIVE.value)
    rows = db.execute(q.order_by(WorkspaceMember.joined_at)).scalars()
    return [member_dict(db, m) for m in rows]


# ---------------------------------------------------------------------------
# Invitation integration (Phase F)
# ---------------------------------------------------------------------------

def invite_member(db: Session, ws: Workspace, user: User, *,
                  email: str, role: str,
                  expires_at: datetime | None = None) -> tuple:
    """Create a Phase F workspace invitation. Returns (invitation,
    token). The caller builds the URL via invitation_service."""
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    if role not in ASSIGNABLE_ROLES:
        raise WorkspaceError("invalid_role",
                             "Role must be admin, member or viewer.")
    if role == WorkspaceRole.ADMIN.value and \
            m.role != WorkspaceRole.OWNER.value:
        raise WorkspaceError("forbidden",
                             "Only the owner can invite admins.")
    settings = get_settings()
    pending = db.execute(
        select(func.count()).select_from(Invitation).where(
            Invitation.invitation_type == "workspace",
            Invitation.target_type == "workspace",
            Invitation.target_id == ws.id,
            Invitation.status == InvitationStatus.PENDING.value)
    ).scalar_one()
    if pending >= 50:
        raise WorkspaceError("limit_reached",
                             "Too many pending invitations.")
    try:
        inv, token = inv_svc.create_invitation(
            db, invitation_type="workspace",
            recipient_email=email,
            inviter_user=user,
            target_type="workspace", target_id=ws.id,
            permission=role, expires_at=expires_at,
            metadata={"workspace_slug": ws.slug,
                      "workspace_name": ws.name})
    except inv_svc.InvitationError as e:
        raise WorkspaceError(e.code, e.message) from e
    _activity(db, ws.id, user,
              WorkspaceActivityType.MEMBER_INVITED,
              target_type="invitation", target_id=inv.id,
              detail={"role": role})
    return inv, token


def list_invitations(db: Session, ws: Workspace, user: User
                     ) -> list[dict]:
    m = require_member(db, ws, user)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    rows = db.execute(
        select(Invitation).where(
            Invitation.invitation_type == "workspace",
            Invitation.target_type == "workspace",
            Invitation.target_id == ws.id,
            Invitation.status == InvitationStatus.PENDING.value)
        .order_by(Invitation.created_at.desc())
    ).scalars().all()
    now = utcnow()
    out = []
    for inv in rows:
        out.append({
            "id": inv.id,
            "recipient_email": inv.recipient_email,
            "role": inv.permission,
            "status": inv.status,
            "expires_at": inv.expires_at.isoformat()
            if inv.expires_at else None,
            "expired": _aware(inv.expires_at) is not None
            and _aware(inv.expires_at) <= now,
            "created_at": inv.created_at.isoformat(),
        })
    return out


def revoke_invitation(db: Session, ws: Workspace, user: User,
                      invitation_id: str):
    m = require_member(db, ws, user)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    inv = db.get(Invitation, invitation_id)
    if inv is None or inv.target_id != ws.id or \
            inv.invitation_type != "workspace":
        raise WorkspaceError("not_found", "Invitation not found.")
    try:
        return inv_svc.revoke(db, user, invitation_id)
    except inv_svc.InvitationError as e:
        raise WorkspaceError(e.code, e.message) from e


def join_from_invitation(db: Session, inv: Invitation,
                         user: User) -> None:
    """Grant hook called by invitation_service._apply_grant inside the
    accept transaction. Adds the workspace membership atomically with
    the invitation claim."""
    ws = db.get(Workspace, inv.target_id)
    if ws is None or ws.status != WorkspaceStatus.ACTIVE.value:
        raise inv_svc.InvitationError(
            "target_unavailable", "The workspace is not available.")
    if get_member(db, ws.id, user.id) is not None:
        # Already a member — idempotent no-op.
        return
    role = inv.permission or WorkspaceRole.MEMBER.value
    if role not in ASSIGNABLE_ROLES:
        role = WorkspaceRole.MEMBER.value
    settings = get_settings()
    count = db.execute(
        select(func.count()).select_from(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ws.id,
            WorkspaceMember.status == WsMemberStatus.ACTIVE.value)
    ).scalar_one()
    if count >= settings.workspace_max_members:
        raise inv_svc.InvitationError(
            "limit_reached", "Workspace member limit reached.")
    inviter = db.get(User, inv.inviter_user_id) if inv.inviter_user_id \
        else None
    db.add(WorkspaceMember(
        workspace_id=ws.id, user_id=user.id, role=role,
        status=WsMemberStatus.ACTIVE.value,
        invited_by_user_id=inv.inviter_user_id,
        invited_at=inv.created_at, joined_at=utcnow()))
    db.flush()
    _activity(db, ws.id, user,
              WorkspaceActivityType.INVITATION_ACCEPTED,
              target_type="user", target_id=user.id,
              detail={"role": role})
    _activity(db, ws.id, inviter or user,
              WorkspaceActivityType.MEMBER_JOINED,
              target_type="user", target_id=user.id,
              detail={"via": "invitation"})
    _sync_chat_add(db, ws, user)
    if role != WorkspaceRole.VIEWER.value:
        _notify(db, [m.user_id for m in db.execute(
            select(WorkspaceMember).where(
                WorkspaceMember.workspace_id == ws.id,
                WorkspaceMember.status == WsMemberStatus.ACTIVE.value,
                WorkspaceMember.user_id != user.id)).scalars()],
            title="New workspace member",
            body=f"{user.display_name or user.username} joined "
                 f"'{ws.name}'.",
            metadata={"workspace_id": ws.id})


# ---------------------------------------------------------------------------
# Projects
# ---------------------------------------------------------------------------

def _get_project(db: Session, ws: Workspace, project_id: str
                 ) -> Project:
    p = db.get(Project, project_id)
    if p is None or p.workspace_id != ws.id:
        raise WorkspaceError("not_found", "Project not found.")
    return p


def create_project(db: Session, ws: Workspace, user: User, *,
                   name: str, description: str | None = None
                   ) -> Project:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    name = (name or "").strip()
    if not name or len(name) > 160:
        raise WorkspaceError("invalid_name",
                             "Project name must be 1-160 characters.")
    settings = get_settings()
    count = db.execute(
        select(func.count()).select_from(Project).where(
            Project.workspace_id == ws.id,
            Project.status != ProjectStatus.ARCHIVED.value)
    ).scalar_one()
    if count >= settings.workspace_max_projects:
        raise WorkspaceError("limit_reached",
                             "Project limit reached for this workspace.")
    # Project slugs are unique per workspace.
    base = slugify(name)
    slug = base
    n = 2
    while db.execute(
            select(Project.id).where(
                Project.workspace_id == ws.id,
                Project.slug == slug)).first() is not None:
        slug = f"{base[:60]}-{n}"
        n += 1
    p = Project(workspace_id=ws.id, name=name, slug=slug,
                description=(description or "").strip()[:2000] or None,
                status=ProjectStatus.ACTIVE.value,
                created_by_user_id=user.id)
    db.add(p)
    db.flush()
    _activity(db, ws.id, user, WorkspaceActivityType.PROJECT_CREATED,
              project_id=p.id, target_type="project", target_id=p.id,
              detail={"name": name})
    return p


def list_projects(db: Session, ws: Workspace, user: User,
                  *, include_archived: bool = False) -> list[dict]:
    require_member(db, ws, user)
    q = select(Project).where(Project.workspace_id == ws.id)
    if not include_archived:
        q = q.where(Project.status != ProjectStatus.ARCHIVED.value)
    rows = db.execute(q.order_by(Project.created_at.desc())).scalars()
    out = []
    for p in rows:
        d = project_dict(p)
        d["resource_count"] = db.execute(
            select(func.count()).select_from(WorkspaceResource).where(
                WorkspaceResource.workspace_id == ws.id,
                WorkspaceResource.project_id == p.id)
        ).scalar_one()
        out.append(d)
    return out


def project_detail(db: Session, ws: Workspace, user: User,
                   project_id: str) -> dict:
    require_member(db, ws, user)
    p = _get_project(db, ws, project_id)
    d = project_dict(p)
    d["resources"] = [
        resource_dict(r) for r in db.execute(
            select(WorkspaceResource).where(
                WorkspaceResource.project_id == p.id)).scalars()]
    return d


def update_project(db: Session, ws: Workspace, user: User,
                   project_id: str, *, name: str | None = None,
                   description: str | None = None) -> Project:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    p = _get_project(db, ws, project_id)
    if p.status == ProjectStatus.ARCHIVED.value:
        raise WorkspaceError("project_archived",
                             "Archived projects are read-only.")
    changes = {}
    if name is not None:
        name = name.strip()
        if not name or len(name) > 160:
            raise WorkspaceError("invalid_name",
                                 "Project name must be 1-160 chars.")
        if name != p.name:
            p.name = name
            changes["name"] = name
    if description is not None:
        desc = description.strip()[:2000] or None
        if desc != p.description:
            p.description = desc
            changes["description"] = True
    if changes:
        db.flush()
        _activity(db, ws.id, user,
                  WorkspaceActivityType.PROJECT_UPDATED,
                  project_id=p.id, target_type="project",
                  target_id=p.id, detail=changes)
    return p


def archive_project(db: Session, ws: Workspace, user: User,
                    project_id: str, *, complete: bool = False
                    ) -> Project:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    p = _get_project(db, ws, project_id)
    p.status = (ProjectStatus.COMPLETED.value if complete
                else ProjectStatus.ARCHIVED.value)
    p.archived_at = utcnow()
    db.flush()
    _activity(db, ws.id, user,
              WorkspaceActivityType.PROJECT_ARCHIVED,
              project_id=p.id, target_type="project", target_id=p.id,
              detail={"status": p.status})
    return p


def restore_project(db: Session, ws: Workspace, user: User,
                    project_id: str) -> Project:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    p = _get_project(db, ws, project_id)
    if p.status in (ProjectStatus.ARCHIVED.value,
                    ProjectStatus.COMPLETED.value):
        p.status = ProjectStatus.ACTIVE.value
        p.archived_at = None
        db.flush()
        _activity(db, ws.id, user,
                  WorkspaceActivityType.PROJECT_RESTORED,
                  project_id=p.id, target_type="project",
                  target_id=p.id)
    return p


# ---------------------------------------------------------------------------
# Resources (Phase E Share integration)
# ---------------------------------------------------------------------------

def resource_dict(r: WorkspaceResource) -> dict:
    return {
        "id": r.id, "workspace_id": r.workspace_id,
        "project_id": r.project_id, "resource_type": r.resource_type,
        "resource_id": r.resource_id, "display_name": r.display_name,
        "linked_by_user_id": r.linked_by_user_id,
        "created_at": r.created_at.isoformat(),
    }


def link_resource(db: Session, ws: Workspace, user: User, *,
                  resource_type: str, resource_id: str,
                  project_id: str | None = None) -> WorkspaceResource:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    if resource_type not in SUPPORTED_RESOURCE_TYPES:
        raise WorkspaceError("unsupported_type",
                             "This resource type is not supported.")
    if project_id is not None:
        p = _get_project(db, ws, project_id)
        if p.status != ProjectStatus.ACTIVE.value:
            raise WorkspaceError("project_archived",
                                 "Cannot link to an inactive project.")
    if resource_type == WorkspaceResourceType.DOCUMENT:
        doc = db.get(SharedDocument, resource_id)
        if doc is None or doc.status != DocumentStatus.ACTIVE.value:
            raise WorkspaceError("target_unavailable",
                                 "The document is not available.")
        # Linker must own the document or hold editor rights —
        # linking exposes the reference to the whole workspace.
        perm = share_service.effective_permission(db, doc, user)
        if doc.owner_user_id != user.id and perm != "editor":
            raise WorkspaceError("forbidden",
                                 "You need document ownership or "
                                 "editor rights to link it.")
        display = doc.display_name
    else:
        display = None
    existing = db.execute(
        select(WorkspaceResource).where(
            WorkspaceResource.workspace_id == ws.id,
            WorkspaceResource.resource_type == resource_type,
            WorkspaceResource.resource_id == resource_id,
            WorkspaceResource.project_id == project_id)
    ).scalar_one_or_none()
    if existing is not None:
        raise WorkspaceError("already_linked", "Resource already linked.")
    r = WorkspaceResource(
        workspace_id=ws.id, project_id=project_id,
        resource_type=resource_type, resource_id=resource_id,
        display_name=display, linked_by_user_id=user.id)
    db.add(r)
    db.flush()
    _activity(db, ws.id, user,
              WorkspaceActivityType.RESOURCE_LINKED,
              project_id=project_id,
              target_type=resource_type, target_id=resource_id,
              detail={"display_name": display})
    return r


def unlink_resource(db: Session, ws: Workspace, user: User,
                    resource_ref_id: str) -> None:
    m = require_member(db, ws, user)
    require_writable(db, ws, m)
    require_role(m, WorkspaceRole.OWNER.value, WorkspaceRole.ADMIN.value)
    r = db.get(WorkspaceResource, resource_ref_id)
    if r is None or r.workspace_id != ws.id:
        raise WorkspaceError("not_found", "Resource link not found.")
    db.delete(r)
    db.flush()
    _activity(db, ws.id, user,
              WorkspaceActivityType.RESOURCE_UNLINKED,
              project_id=r.project_id,
              target_type=r.resource_type, target_id=r.resource_id)


def list_resources(db: Session, ws: Workspace, user: User,
                   *, project_id: str | None = None) -> list[dict]:
    require_member(db, ws, user)
    q = select(WorkspaceResource).where(
        WorkspaceResource.workspace_id == ws.id)
    if project_id is not None:
        q = q.where(WorkspaceResource.project_id == project_id)
    else:
        q = q.where(WorkspaceResource.project_id.is_(None))
    return [resource_dict(r) for r in db.execute(
        q.order_by(WorkspaceResource.created_at.desc())).scalars()]


# ---------------------------------------------------------------------------
# Activity
# ---------------------------------------------------------------------------

def list_activity(db: Session, ws: Workspace, user: User, *,
                  before_id: int | None = None,
                  limit: int = 50) -> dict:
    require_member(db, ws, user)
    limit = max(1, min(limit, 100))
    q = select(WorkspaceActivity).where(
        WorkspaceActivity.workspace_id == ws.id)
    if before_id is not None:
        q = q.where(WorkspaceActivity.id < before_id)
    rows = db.execute(
        q.order_by(WorkspaceActivity.id.desc()).limit(limit + 1)
    ).scalars().all()
    items = []
    for a in rows[:limit]:
        actor = db.get(User, a.actor_user_id) if a.actor_user_id else None
        items.append({
            "id": a.id, "action": a.action,
            "project_id": a.project_id,
            "actor": _user_brief(actor),
            "target_type": a.target_type, "target_id": a.target_id,
            "detail": a.detail or {},
            "created_at": a.created_at.isoformat(),
        })
    return {"items": items,
            "next_before_id": items[-1]["id"] if len(rows) > limit
            and items else None}


# ---------------------------------------------------------------------------
# Workspace Chat integration (Phase G)
# ---------------------------------------------------------------------------

_WS_TO_CHAT_ROLE = {
    WorkspaceRole.OWNER.value: ChatRole.OWNER.value,
    WorkspaceRole.ADMIN.value: ChatRole.ADMIN.value,
    WorkspaceRole.MEMBER.value: ChatRole.MEMBER.value,
    # Viewer is intentionally excluded from chat conversations.
}


def _linked_conversations(db: Session, ws: Workspace
                          ) -> list[Conversation]:
    return list(db.execute(
        select(Conversation).where(
            Conversation.workspace_id == ws.id,
            Conversation.conv_type == ConversationType.GROUP.value)
    ).scalars())


def ensure_workspace_conversation(db: Session, ws: Workspace,
                                  actor: User) -> Conversation | None:
    """Return the workspace's primary group conversation, creating and
    populating it on first use. Viewers are not added."""
    convs = _linked_conversations(db, ws)
    if convs:
        return convs[0]
    members = db.execute(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == ws.id,
            WorkspaceMember.status == WsMemberStatus.ACTIVE.value,
            WorkspaceMember.role != WorkspaceRole.VIEWER.value)
    ).scalars().all()
    conv = Conversation(
        conv_type=ConversationType.GROUP.value, title=ws.name,
        created_by_user_id=actor.id,
        status=(ConversationStatus.ACTIVE.value
                if ws.status == WorkspaceStatus.ACTIVE.value
                else ConversationStatus.CLOSED.value),
        workspace_id=ws.id)
    db.add(conv)
    db.flush()
    for m in members:
        db.add(ConversationMember(
            conversation_id=conv.id, user_id=m.user_id,
            role=_WS_TO_CHAT_ROLE.get(m.role, ChatRole.MEMBER.value),
            status=ChatMemberStatus.ACTIVE.value))
    db.flush()
    _activity(db, ws.id, actor, WorkspaceActivityType.CHAT_LINKED,
              target_type="conversation", target_id=conv.id)
    return conv


def _sync_chat_add(db: Session, ws: Workspace, user: User) -> None:
    m = get_member(db, ws.id, user.id)
    if m is None or m.role == WorkspaceRole.VIEWER.value:
        return
    for conv in _linked_conversations(db, ws):
        existing = cs.active_member(db, conv.id, user.id)
        if existing is not None:
            continue
        db.add(ConversationMember(
            conversation_id=conv.id, user_id=user.id,
            role=_WS_TO_CHAT_ROLE.get(m.role, ChatRole.MEMBER.value),
            status=ChatMemberStatus.ACTIVE.value,
            joined_seq=conv.seq_counter))
    db.flush()


def _sync_chat_remove(db: Session, ws: Workspace, user_id: str) -> None:
    for conv in _linked_conversations(db, ws):
        row = db.execute(
            select(ConversationMember).where(
                ConversationMember.conversation_id == conv.id,
                ConversationMember.user_id == user_id,
                ConversationMember.status ==
                ChatMemberStatus.ACTIVE.value)
        ).scalar_one_or_none()
        if row is not None:
            row.status = ChatMemberStatus.REMOVED.value
            row.left_at = utcnow()
    db.flush()


def _sync_chat_roles(db: Session, ws: Workspace) -> None:
    for conv in _linked_conversations(db, ws):
        for m in db.execute(
                select(WorkspaceMember).where(
                    WorkspaceMember.workspace_id == ws.id,
                    WorkspaceMember.status ==
                    WsMemberStatus.ACTIVE.value)).scalars():
            cm = cs.active_member(db, conv.id, m.user_id)
            if cm is None:
                if m.role != WorkspaceRole.VIEWER.value:
                    db.add(ConversationMember(
                        conversation_id=conv.id, user_id=m.user_id,
                        role=_WS_TO_CHAT_ROLE.get(
                            m.role, ChatRole.MEMBER.value),
                        status=ChatMemberStatus.ACTIVE.value,
                        joined_seq=conv.seq_counter))
                continue
            new_role = _WS_TO_CHAT_ROLE.get(m.role)
            if new_role is None:
                cm.status = ChatMemberStatus.REMOVED.value
                cm.left_at = utcnow()
            else:
                cm.role = new_role
    db.flush()


def _sync_chat_status(db: Session, ws: Workspace, status: str) -> None:
    for conv in _linked_conversations(db, ws):
        conv.status = status
    db.flush()


# ---------------------------------------------------------------------------
# Admin overview (metadata only — never content)
# ---------------------------------------------------------------------------

def admin_overview(db: Session) -> dict:
    def _count(model, *conds):
        q = select(func.count()).select_from(model)
        for c in conds:
            q = q.where(c)
        return db.execute(q).scalar_one()

    return {
        "workspaces_total": _count(Workspace),
        "workspaces_active": _count(
            Workspace, Workspace.status ==
            WorkspaceStatus.ACTIVE.value),
        "workspaces_archived": _count(
            Workspace, Workspace.status ==
            WorkspaceStatus.ARCHIVED.value),
        "workspaces_suspended": _count(
            Workspace, Workspace.status ==
            WorkspaceStatus.SUSPENDED.value),
        "memberships_active": _count(
            WorkspaceMember,
            WorkspaceMember.status == WsMemberStatus.ACTIVE.value),
        "projects_total": _count(Project),
        "resources_total": _count(WorkspaceResource),
        "pending_invitations": _count(
            Invitation,
            Invitation.invitation_type == "workspace",
            Invitation.status == InvitationStatus.PENDING.value),
    }


def admin_list(db: Session, *, q: str | None = None,
               status: str | None = None,
               page: int = 1, page_size: int = 50) -> dict:
    query = select(Workspace)
    if status:
        query = query.where(Workspace.status == status)
    if q:
        like = f"%{q.strip()}%"
        query = query.where(
            (Workspace.name.ilike(like)) | (Workspace.slug.ilike(like)))
    total = db.execute(
        select(func.count()).select_from(query.subquery())
    ).scalar_one()
    rows = db.execute(
        query.order_by(Workspace.created_at.desc())
        .offset((page - 1) * page_size).limit(page_size)
    ).scalars().all()
    return {"items": [workspace_dict(db, w) for w in rows],
            "total": total, "page": page, "page_size": page_size}


def admin_suspend(db: Session, admin_id: str, workspace_id: str,
                  reason: str) -> Workspace:
    ws = require_workspace(db, workspace_id)
    if ws.status == WorkspaceStatus.ACTIVE.value:
        ws.status = WorkspaceStatus.SUSPENDED.value
        _activity(db, ws.id, None, WorkspaceActivityType.SUSPENDED,
                  detail={"reason": (reason or "")[:300] or None,
                          "admin_id": admin_id})
        _sync_chat_status(db, ws, ConversationStatus.CLOSED.value)
    return ws


def admin_restore(db: Session, admin_id: str, workspace_id: str
                  ) -> Workspace:
    ws = require_workspace(db, workspace_id)
    if ws.status == WorkspaceStatus.SUSPENDED.value:
        ws.status = WorkspaceStatus.ACTIVE.value
        _activity(db, ws.id, None, WorkspaceActivityType.RESTORED,
                  detail={"admin_id": admin_id})
        _sync_chat_status(db, ws, ConversationStatus.ACTIVE.value)
    return ws
