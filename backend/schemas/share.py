"""Pydantic schemas for MarwanaOS Share (Phase E)."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DocumentCreate(BaseModel):
    doc_type: str = "whiteboard"
    filename: str = Field(default="document.mwb", max_length=255)
    display_name: str | None = Field(default=None, max_length=200)
    content_base64: str = Field(min_length=1)
    # WP-SHARE-02C: 'snapshot' | 'live' — optioneel, NULL = geen modus.
    publish_mode: Literal["snapshot", "live"] | None = None
    # WP-SHARE-07: client-gegenereerde idempotency-sleutel. Maakt
    # publicatie-retries na een onzekere fout (cold start/timeout)
    # veilig: herhaald aanmaken met dezelfde sleutel levert het
    # bestaande document op in plaats van een duplicaat.
    client_token: str | None = Field(default=None, max_length=128,
                                     pattern=r"^[A-Za-z0-9_-]+$")


class DocumentOut(BaseModel):
    id: str
    doc_type: str
    filename: str
    display_name: str
    mime_type: str
    size_bytes: int
    current_version: int
    status: str
    publish_mode: str | None = None
    owner_user_id: str
    permission: str
    shared_account_count: int | None = None
    active_link_count: int | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True)


class SharedWithMeOut(BaseModel):
    id: str
    doc_type: str
    filename: str
    display_name: str
    size_bytes: int
    current_version: int
    permission: str
    owner_user_id: str


class ContentOut(BaseModel):
    content_base64: str
    version: int


class SaveRequest(BaseModel):
    content_base64: str = Field(min_length=1)
    base_version: int = Field(ge=1)


class ShareCreate(BaseModel):
    recipient: str = Field(min_length=1, max_length=200)
    permission: Literal["viewer", "editor"] = "viewer"


class SharePermissionUpdate(BaseModel):
    permission: Literal["viewer", "editor"]


class ShareOut(BaseModel):
    id: str
    permission: str
    recipient_username: str | None = None
    recipient_user_id: str
    revoked: bool
    created_at: datetime | None = None


class LinkCreate(BaseModel):
    permission: Literal["viewer", "editor"] = "viewer"
    password: str | None = Field(default=None, min_length=4,
                                 max_length=200)
    expires_at: datetime | None = None
    # WP-SHARE-07: optionele client-gegenereerde token (min. 256 bit
    # entropy ⇒ ≥43 base64url-tekens). Maakt de "early link" mogelijk:
    # de desktop toont de URL meteen en registreert de token pas als de
    # backend bereikbaar is. De backend slaat alleen sha256 op.
    token: str | None = Field(
        default=None, min_length=43, max_length=128,
        pattern=r"^[A-Za-z0-9_-]+$")


class LinkUpdate(BaseModel):
    permission: Literal["viewer", "editor"] | None = None
    expires_at: datetime | None = None
    set_expires: bool = False
    password: str | None = Field(default=None, min_length=4,
                                 max_length=200)
    clear_password: bool = False
    # WP-SHARE-26 (Community): público-opt-in voor de community-galerij.
    gallery_listed: bool | None = None


class LinkCreatedOut(BaseModel):
    link: dict[str, Any]
    url: str
    token: str  # shown exactly once — never retrievable again


class LinkOut(BaseModel):
    id: str
    permission: str
    has_password: bool
    expires_at: datetime | None = None
    revoked: bool
    expired: bool
    last_accessed_at: datetime | None = None
    access_count: int
    gallery_listed: bool = False
    gallery_ref: str | None = None
    created_at: datetime | None = None


class GalleryItemOut(BaseModel):
    """WP-SHARE-26 (Community): publeke metadata; content via
    /public/share/{ref} (de gallery_ref is de bearer-ref)."""
    ref: str
    title: str
    author: str
    doc_type: str
    has_password: bool
    permission: str
    created_at: datetime | None = None


class GalleryOut(BaseModel):
    items: list[GalleryItemOut]
    total: int
    limit: int
    offset: int


class PublicMetaOut(BaseModel):
    title: str
    doc_type: str
    permission: str
    has_password: bool
    version: int
    size_bytes: int
    publish_mode: str | None = None
    author: str = ""


class PublicContentOut(BaseModel):
    content_base64: str
    version: int
    permission: str


class VersionOut(BaseModel):
    version_no: int
    size_bytes: int
    created_by: str
    created_at: datetime | None = None


class EventOut(BaseModel):
    id: str
    action: str
    actor_user_id: str | None = None
    share_link_id: str | None = None
    detail: dict[str, Any] | None = None
    created_at: datetime | None = None
