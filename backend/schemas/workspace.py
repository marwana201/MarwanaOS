"""Phase H — MarwanaOS Workspaces: Pydantic schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field


class WorkspaceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=10000)
    visibility: str = "invite_only"


class WorkspaceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=10000)
    visibility: str | None = None


class MemberRoleUpdate(BaseModel):
    role: str = Field(min_length=1, max_length=16)


class TransferOwnership(BaseModel):
    user: str = Field(min_length=1, max_length=200)


class InviteMember(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    role: str = Field(default="member", min_length=1, max_length=16)


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=10000)


class ProjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=10000)


class ResourceLink(BaseModel):
    resource_type: str = Field(min_length=1, max_length=32)
    resource_id: str = Field(min_length=1, max_length=64)
    project_id: str | None = None


class WorkspaceChatLink(BaseModel):
    """Optional explicit chat link; workspace conv is auto-created on
    first access when absent."""
    pass
