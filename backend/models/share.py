"""Phase E — MarwanaOS Share: documents, versions, shares, links.

``SharedDocument`` holds metadata only — content lives in the storage
abstraction (``services.share_storage``), never in the database.

``DocumentVersion`` rows point at immutable per-version blobs, which is
what makes optimistic-concurrency saves safe: a client must present the
version it based its edit on.

``DocumentShare`` is account-based sharing; the unique
``(document_id, recipient_user_id)`` constraint means a revoked share
is *updated* (re-granted) rather than duplicated.

``ShareLink`` stores only the SHA-256 hash of the bearer token — the
plaintext token exists exactly once, in the create response. Link
passwords are Argon2id hashes via ``security.passwords``.

``DocumentEvent`` is the user-side audit trail (distinct from
``admin_events``, which remains administrator-only).
"""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin, new_uuid, utcnow


class DocumentType(str, enum.Enum):
    WHITEBOARD = "whiteboard"


SUPPORTED_TYPES = {DocumentType.WHITEBOARD.value: "MarwanaOS Whiteboard"}


class DocumentStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class SharePermission(str, enum.Enum):
    VIEWER = "viewer"
    EDITOR = "editor"


class DocumentEventType:
    DOCUMENT_CREATED = "document_created"
    DOCUMENT_UPDATED = "document_updated"
    DOCUMENT_ARCHIVED = "document_archived"
    SHARE_CREATED = "share_created"
    SHARE_PERMISSION_CHANGED = "share_permission_changed"
    SHARE_REVOKED = "share_revoked"
    LINK_CREATED = "link_created"
    LINK_PERMISSION_CHANGED = "link_permission_changed"
    LINK_REVOKED = "link_revoked"
    LINK_PASSWORD_SET = "link_password_set"
    LINK_PASSWORD_CLEARED = "link_password_cleared"
    LINK_EXPIRED_SET = "link_expired_set"
    LINK_GALLERY_CHANGED = "link_gallery_changed"
    SAVE_CONFLICT = "save_conflict"
    ACCESS_DENIED = "access_denied"


class SharedDocument(TimestampMixin, Base):
    __tablename__ = "shared_documents"
    __table_args__ = (
        # WP-SHARE-07: idempotency-sleutel is per owner uniek —
        # client_tokens zijn wel willekeurig maar owner-scope voorkomt
        # cross-account collissions. NULL = geen client-token.
        UniqueConstraint("owner_user_id", "client_token",
                         name="uq_shared_doc_client_token"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    owner_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(200), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False,
                                           default=0)
    current_version: Mapped[int] = mapped_column(Integer, nullable=False,
                                                 default=1)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=DocumentStatus.ACTIVE.value)
    # WP-SHARE-02C: publicatiemodus — 'snapshot' (immutabel) of 'live'
    # (de Desktop-app mag content blijven updaten; de link blijft
    # gelden). NULL = publicatie zonder modus (legacy/extern).
    publish_mode: Mapped[str | None] = mapped_column(
        String(16), nullable=True)
    # WP-SHARE-07: client-gegenereerde idempotency-sleutel voor de
    # publicatieflow (Render cold-start retries). Niet geheim — alleen
    # voor deduplicatie; tokens blijven.sha256-gehasht.
    client_token: Mapped[str | None] = mapped_column(
        String(128), nullable=True)


class DocumentVersion(Base):
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_no",
                         name="uq_doc_version"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shared_documents.id", ondelete="CASCADE"),
        index=True, nullable=False)
    version_no: Mapped[int] = mapped_column(Integer, nullable=False)
    storage_key: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    # "owner" | "link:<id>" | "share:<id>" — never a raw token.
    created_by: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False)


class DocumentShare(TimestampMixin, Base):
    __tablename__ = "document_shares"
    __table_args__ = (
        UniqueConstraint("document_id", "recipient_user_id",
                         name="uq_doc_share_pair"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shared_documents.id", ondelete="CASCADE"),
        index=True, nullable=False)
    recipient_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    permission: Mapped[str] = mapped_column(
        String(16), nullable=False, default=SharePermission.VIEWER.value)
    created_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    revoked_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True)


class ShareLink(TimestampMixin, Base):
    __tablename__ = "share_links"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shared_documents.id", ondelete="CASCADE"),
        index=True, nullable=False)
    # SHA-256 hex of the bearer token. The plaintext is never stored.
    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False)
    permission: Mapped[str] = mapped_column(
        String(16), nullable=False, default=SharePermission.VIEWER.value)
    password_hash: Mapped[str | None] = mapped_column(
        String(256), nullable=True)
    created_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    last_accessed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)
    access_count: Mapped[int] = mapped_column(Integer, nullable=False,
                                              default=0)
    # WP-SHARE-26 (Community): publiek opt-in voor de community-galerij.
    # gallery_ref is een aparte plaintext public ref (token-achtig)
    # die alleen bestaat zolang de link in de galerij staat — bij
    # uitlisten wordt 'ie NULL'd zodat oude community-URL's direct
    # sterven. resolve_link accepteert 'm als credential: de content
    # is toch al openbaar, password/revocation checks blijven gelden.
    gallery_listed: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False)
    gallery_ref: Mapped[str | None] = mapped_column(
        String(64), unique=True, index=True, nullable=True)


class DocumentEvent(Base):
    """User-side share/document audit trail (append-only)."""

    __tablename__ = "document_events"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("shared_documents.id", ondelete="CASCADE"),
        index=True, nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True)
    share_link_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("share_links.id", ondelete="SET NULL"),
        nullable=True)
    action: Mapped[str] = mapped_column(String(48), index=True,
                                        nullable=False)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSON,
                                                          nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False,
        index=True)
