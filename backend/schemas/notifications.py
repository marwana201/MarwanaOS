"""Pydantic schemas for the notification center (Phase D)."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


# ---------------------------------------------------------------------------
# Shared
# ---------------------------------------------------------------------------

class RecipientPreview(BaseModel):
    targeting_mode: str
    eligible_count: int
    excluded_count: int
    exclusion_reasons: dict[str, int]


class NotificationOut(BaseModel):
    """User-facing inbox item — no admin identity, no targeting internals."""
    id: str
    title: str
    body: str
    category: str
    priority: str
    read: bool
    archived: bool
    delivered_at: datetime | None
    read_at: datetime | None
    created_at: datetime
    expires_at: datetime | None
    # Allowlisted navigation hints only (kind + entity ids) — never
    # arbitrary internal metadata. See api/v1/notifications._safe_metadata.
    metadata: dict | None = None

    model_config = ConfigDict(from_attributes=True)


class NotificationDetail(NotificationOut):
    pass


class PreferenceOut(BaseModel):
    category: str
    enabled: bool
    mandatory: bool


class PreferenceUpdate(BaseModel):
    enabled: dict[str, bool] = Field(default_factory=dict)


# ---------------------------------------------------------------------------
# Admin — composer / management
# ---------------------------------------------------------------------------

class DraftCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    body: str = Field(min_length=1, max_length=8000)
    category: str
    priority: str = "normal"
    targeting_mode: str = "all"
    target_user_ids: list[str] | None = None
    expires_at: datetime | None = None
    scheduled_at: datetime | None = None


class DraftUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    body: str | None = Field(default=None, min_length=1, max_length=8000)
    category: str | None = None
    priority: str | None = None
    targeting_mode: str | None = None
    target_user_ids: list[str] | None = None
    expires_at: datetime | None = None
    scheduled_at: datetime | None = None


class PublishRequest(BaseModel):
    confirm: bool = False


class RetractRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=300)


class NotificationAdminOut(BaseModel):
    id: str
    title: str
    body: str
    category: str
    priority: str
    status: str
    targeting_mode: str
    target_user_ids: list[str] | None
    created_by_admin_id: str | None
    published_at: datetime | None
    scheduled_at: datetime | None
    expires_at: datetime | None
    retracted_at: datetime | None
    retract_reason: str | None
    recipient_count: int | None = None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class NotificationStatsOut(BaseModel):
    total_recipients: int
    delivered: int
    pending: int
    failed: int
    read: int
    archived: int
