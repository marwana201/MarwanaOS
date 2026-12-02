"""Pydantic schemas for Phase F invitations."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class InvitationCreate(BaseModel):
    invitation_type: Literal["platform", "document_share"]
    recipient_email: str = Field(min_length=3, max_length=320)
    recipient: str | None = Field(
        default=None, max_length=200,
        description="Existing account username/email/UUID — optional; "
                    "resolved server-side.")
    target_type: str | None = Field(default=None, max_length=32)
    target_id: str | None = Field(default=None, max_length=36)
    permission: Literal["viewer", "editor"] | None = None
    expires_at: datetime | None = None


class InvitationOut(BaseModel):
    id: str
    invitation_type: str
    status: str
    inviter_name: str
    is_inviter: bool
    is_recipient: bool
    recipient_email: str
    recipient_masked: str
    recipient_user_id: str | None = None
    target_type: str | None = None
    target_id: str | None = None
    target_name: str | None = None
    permission: str | None = None
    expires_at: datetime | None = None
    accepted_at: datetime | None = None
    declined_at: datetime | None = None
    revoked_at: datetime | None = None
    created_at: datetime | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class InvitationCreatedOut(BaseModel):
    invitation: dict[str, Any]
    url: str
    token: str  # shown exactly once — never retrievable again


class InvitationListOut(BaseModel):
    items: list[dict[str, Any]]
    total: int
    page: int
    page_size: int


class PublicInvitationOut(BaseModel):
    invitation_type: str
    status: str
    inviter_name: str
    permission: str | None = None
    expires_at: datetime | None = None
    recipient_masked: str
    recipient_email: str
    target_name: str | None = None
    target_available: bool | None = None


class AcceptRequest(BaseModel):
    token: str | None = Field(default=None, max_length=200)


class RevokeRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=200)
