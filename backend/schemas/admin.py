"""Request/response schemas for the admin API (Phase C)."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, Field


class AdminLoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class AdminTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int
    admin_id: str
    display_name: str


class AdminRefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=256)


class AdminPasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=256)
    new_password: str = Field(min_length=1, max_length=256)


class AdminMeResponse(BaseModel):
    id: str
    admin_id: str
    display_name: str | None
    email: str
    status: str


class AdminSessionInfo(BaseModel):
    id: str
    created_at: datetime
    expires_at: datetime
    last_activity_at: datetime | None
    ip_address: str | None
    user_agent: str | None
    active: bool
    current: bool


class AdminAccountItem(BaseModel):
    id: str
    email: str
    username: str | None = None
    display_name: str | None
    status: str
    email_verified: bool
    profile_completed: bool = False
    created_at: datetime
    updated_at: datetime | None
    last_login_at: datetime | None
    active_sessions: int


class AdminAccountListResponse(BaseModel):
    items: list[AdminAccountItem]
    total: int
    limit: int
    offset: int


class AdminSessionDetail(BaseModel):
    id: str
    created_at: datetime
    expires_at: datetime
    last_activity_at: datetime | None
    ip_address: str | None
    user_agent: str | None
    active: bool
    revoked_reason: str | None


class AdminAccountDetail(BaseModel):
    id: str
    email: str
    username: str | None = None
    display_name: str | None
    age: int | None = None
    age_confirmed_at: datetime | None = None
    pending_email: str | None = None
    profile_completed: bool = False
    status: str
    email_verified: bool
    created_at: datetime
    updated_at: datetime | None
    last_login_at: datetime | None
    deleted_at: datetime | None
    active_session_count: int
    sessions: list[AdminSessionDetail]


class AdminActionRequest(BaseModel):
    """Reason-bearing action request (suspend/delete)."""
    reason: str = Field(min_length=3, max_length=256)


class AdminReactivateRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=256)
    confirm: bool = False


class AdminDeleteRequest(BaseModel):
    reason: str = Field(min_length=3, max_length=256)
    confirm: str = Field(min_length=1, max_length=32)  # must be "DELETE"


class AdminProfileUpdateRequest(BaseModel):
    """Administrative profile correction — all fields optional, each
    validated server-side."""
    username: str | None = Field(default=None, min_length=1, max_length=64)
    display_name: str | None = Field(default=None, min_length=1,
                                      max_length=80)
    age: int | None = Field(default=None, ge=1, le=120)


class AdminRevokeRequest(BaseModel):
    """session_id optional — omit to revoke all of the account's sessions."""
    session_id: str | None = None


class AdminStatsResponse(BaseModel):
    total: int
    active: int
    suspended: int
    pending_deletion: int
    pending_verification: int
    deleted: int
    verified: int
    unverified: int
    recent_7d: int


class AdminAuditEvent(BaseModel):
    id: str
    admin_id: str | None
    action: str
    target_type: str | None
    target_id: str | None
    result: str
    reason: str | None
    ip_address: str | None
    user_agent: str | None
    detail: dict[str, Any] | None
    created_at: datetime


class AdminAuditListResponse(BaseModel):
    items: list[AdminAuditEvent]
    total: int
    limit: int
    offset: int


class AdminActionResponse(BaseModel):
    ok: bool = True
    code: str = "ok"
    message: str = ""
    revoked_sessions: int = 0
