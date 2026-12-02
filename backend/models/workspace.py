"""Phase H — MarwanaOS Workspaces: workspaces, members, projects,
resources, activity.

Design notes
------------
* ``Workspace.slug`` is globally unique and used for stable
  human-readable references (browser URLs, deep links).
* ``WorkspaceMember`` is the single membership row per
  (workspace, user); UNIQUE(workspace_id, user_id) plus status CHECKs
  prevent duplicate *active* memberships while preserving history of
  left/removed members. Roles: owner > admin > member > viewer.
* There is intentionally NO project-membership table in Phase H:
  workspace membership is the baseline access boundary for every
  project (documented extension point).
* ``WorkspaceResource`` is a *reference* row only — it stores
  (resource_type, resource_id), never content. The original system
  (Share documents today; Whiteboard/Notes later) remains
  authoritative for permissions; opening a resource re-checks the
  original permission at access time.
* ``WorkspaceActivity`` is the workspace-scoped audit trail. It
  records actor/action/target metadata only — never message bodies,
  document contents, tokens or credentials.
* Workspace invitations reuse the Phase F ``invitations`` table
  (invitation_type='workspace', target_type='workspace',
  target_id=workspace id, permission=role). No workspace-side token
  storage exists.
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import (
    JSON, Boolean, CheckConstraint, DateTime, ForeignKey, Integer,
    String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin, new_uuid, utcnow


class WorkspaceStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    SUSPENDED = "suspended"
    DELETED = "deleted"


class WorkspaceVisibility(str, enum.Enum):
    PRIVATE = "private"
    INVITE_ONLY = "invite_only"


class WorkspaceRole(str, enum.Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


class WsMemberStatus(str, enum.Enum):
    ACTIVE = "active"
    LEFT = "left"
    REMOVED = "removed"


# Ordered from most to least privileged — used for hierarchy checks.
ROLE_RANK = {
    WorkspaceRole.OWNER.value: 4,
    WorkspaceRole.ADMIN.value: 3,
    WorkspaceRole.MEMBER.value: 2,
    WorkspaceRole.VIEWER.value: 1,
}
ASSIGNABLE_ROLES = frozenset({
    WorkspaceRole.ADMIN.value, WorkspaceRole.MEMBER.value,
    WorkspaceRole.VIEWER.value})


class ProjectStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"
    COMPLETED = "completed"


class WorkspaceResourceType:
    DOCUMENT = "document"          # Phase E SharedDocument
    # Reserved extension points (no fake records):
    # WHITEBOARD = "whiteboard"
    # NOTE = "note"
    # LESSON = "lesson"


SUPPORTED_RESOURCE_TYPES = frozenset({WorkspaceResourceType.DOCUMENT})


class WorkspaceActivityType:
    CREATED = "workspace_created"
    RENAMED = "workspace_renamed"
    SETTINGS_CHANGED = "workspace_settings_changed"
    ARCHIVED = "workspace_archived"
    RESTORED = "workspace_restored"
    DELETED = "workspace_deleted"
    SUSPENDED = "workspace_suspended"
    MEMBER_INVITED = "member_invited"
    MEMBER_JOINED = "member_joined"
    MEMBER_LEFT = "member_left"
    MEMBER_REMOVED = "member_removed"
    ROLE_CHANGED = "role_changed"
    OWNERSHIP_TRANSFERRED = "ownership_transferred"
    INVITATION_ACCEPTED = "invitation_accepted"
    PROJECT_CREATED = "project_created"
    PROJECT_UPDATED = "project_updated"
    PROJECT_ARCHIVED = "project_archived"
    PROJECT_RESTORED = "project_restored"
    RESOURCE_LINKED = "resource_linked"
    RESOURCE_UNLINKED = "resource_unlinked"
    CHAT_LINKED = "chat_linked"


class Workspace(TimestampMixin, Base):
    __tablename__ = "workspaces"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    slug: Mapped[str] = mapped_column(
        String(80), nullable=False, unique=True, index=True)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    owner_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"),
        index=True, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=WorkspaceStatus.ACTIVE.value,
        index=True)
    visibility: Mapped[str] = mapped_column(
        String(16), nullable=False,
        default=WorkspaceVisibility.INVITE_ONLY.value)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    __table_args__ = (
        CheckConstraint(
            "status IN ('active','archived','suspended','deleted')",
            name="ck_ws_status"),
        CheckConstraint(
            "visibility IN ('private','invite_only')",
            name="ck_ws_visibility"),
    )


class WorkspaceMember(TimestampMixin, Base):
    __tablename__ = "workspace_members"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    role: Mapped[str] = mapped_column(String(16), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=WsMemberStatus.ACTIVE.value)
    invited_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True)
    invited_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    joined_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    left_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    last_active_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)

    __table_args__ = (
        UniqueConstraint("workspace_id", "user_id",
                         name="uq_ws_member"),
        CheckConstraint(
            "role IN ('owner','admin','member','viewer')",
            name="ck_wsm_role"),
        CheckConstraint(
            "status IN ('active','left','removed')",
            name="ck_wsm_status"),
    )


class Project(TimestampMixin, Base):
    __tablename__ = "workspace_projects"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ProjectStatus.ACTIVE.value)
    created_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    __table_args__ = (
        UniqueConstraint("workspace_id", "slug",
                         name="uq_project_slug"),
        CheckConstraint(
            "status IN ('active','archived','completed')",
            name="ck_proj_status"),
    )


class WorkspaceResource(TimestampMixin, Base):
    __tablename__ = "workspace_resources"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True, nullable=False)
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspace_projects.id",
                               ondelete="CASCADE"),
        index=True, nullable=True)
    resource_type: Mapped[str] = mapped_column(String(32), nullable=False)
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    display_name: Mapped[str | None] = mapped_column(
        String(200), nullable=True)
    linked_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False)
    metadata_json: Mapped[dict] = mapped_column(JSON, default=dict)

    __table_args__ = (
        UniqueConstraint("workspace_id", "resource_type",
                         "resource_id", "project_id",
                         name="uq_ws_resource"),
        CheckConstraint(
            "resource_type IN ('document')",
            name="ck_wsr_type"),
    )


class WorkspaceActivity(Base):
    __tablename__ = "workspace_activity"

    id: Mapped[int] = mapped_column(
        Integer, primary_key=True, autoincrement=True)
    workspace_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="CASCADE"),
        index=True, nullable=False)
    project_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True)
    action: Mapped[str] = mapped_column(String(48), nullable=False)
    target_type: Mapped[str | None] = mapped_column(
        String(32), nullable=True)
    target_id: Mapped[str | None] = mapped_column(
        String(64), nullable=True)
    detail: Mapped[dict] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, index=True,
        nullable=False)


# Chat integration note: migration 0008 adds nullable
# ``workspace_id`` / ``project_id`` columns to ``chat_conversations``.
# Authorization for workspace-linked conversations additionally
# requires an active workspace membership, enforced centrally in
# ``chat_service.require_member``.
