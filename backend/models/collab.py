"""Phase I — MarwanaOS Real-Time Collaboration.

Server-authoritative operation log model. ``CollabDocument`` is a
thin collaboration envelope around an existing resource: for
``whiteboard`` the canonical payload is a MarwanaOS Whiteboard
``.mwb`` JSON document (same dict shape the desktop ``WhiteboardDocument``
serializes to); for ``note`` it is a block-structured note state.

The *canonical content* lives in the storage abstraction
(``services.share_storage``) as versioned snapshots — never in the
database row itself. ``CollabOperation`` is the append-only,
per-document sequenced operation log that gives every accepted change
an authoritative revision. ``CollabSnapshot`` rows point at immutable
snapshot blobs used for fast join/catch-up and version history.

Presence and sessions are deliberately ephemeral (in-memory,
``services.collab_events``) — they are realtime hints, not durable
data.
"""

from __future__ import annotations

import enum
from datetime import datetime
from typing import Any

from sqlalchemy import (
    JSON, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin, new_uuid, utcnow


class CollabResourceType(str, enum.Enum):
    WHITEBOARD = "whiteboard"
    NOTE = "note"


SUPPORTED_COLLAB_TYPES = {t.value for t in CollabResourceType}


class CollabDocumentStatus(str, enum.Enum):
    ACTIVE = "active"
    ARCHIVED = "archived"


class CollabSnapshotKind(str, enum.Enum):
    AUTO = "auto"        # periodic compaction snapshot
    VERSION = "version"  # named user-facing version


class CollabOperation(Base):
    """One accepted collaborative operation.

    ``seq`` is the authoritative per-document revision: unique,
    monotonically increasing, assigned inside the accepting
    transaction. ``client_op_id`` gives clients idempotent retries —
    the same client op id can never produce two rows.
    """

    __tablename__ = "collab_operations"
    __table_args__ = (
        UniqueConstraint("document_id", "seq", name="uq_collab_op_seq"),
        UniqueConstraint("document_id", "client_op_id",
                         name="uq_collab_op_client"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("collab_documents.id", ondelete="CASCADE"),
        index=True, nullable=False)
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    client_op_id: Mapped[str] = mapped_column(String(64), nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=True)
    # WP-COLLAB-D: guests hebben geen User — naam reist hier mee.
    actor_label: Mapped[str | None] = mapped_column(
        String(80), nullable=True)
    op_type: Mapped[str] = mapped_column(String(48), nullable=False)
    payload: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    base_revision: Mapped[int | None] = mapped_column(Integer,
                                                    nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False,
        index=True)


class CollabDocument(TimestampMixin, Base):
    __tablename__ = "collab_documents"
    __table_args__ = (
        UniqueConstraint("resource_type", "resource_id",
                         name="uq_collab_doc_resource"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    # WP-COLLAB-E: korte, typbare join-code ("K7F2QM9X") — deelbaar in
    # de klas zonder UUID te typen. Resolution: collaboration
    # ._doc_or_404 herkent zowel id als code.
    join_code: Mapped[str | None] = mapped_column(
        String(12), unique=True, index=True, nullable=True)
    resource_type: Mapped[str] = mapped_column(String(24), nullable=False)
    # whiteboard -> shared_documents.id ; note -> client-supplied uuid
    resource_id: Mapped[str] = mapped_column(String(64), nullable=False)
    workspace_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspaces.id", ondelete="SET NULL"),
        index=True, nullable=True)
    project_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("workspace_projects.id",
                               ondelete="SET NULL"),
        index=True, nullable=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False,
                                       default="")
    format_version: Mapped[int] = mapped_column(Integer, nullable=False,
                                                default=1)
    current_revision: Mapped[int] = mapped_column(Integer, nullable=False,
                                                  default=0)
    # Revision the latest *auto* snapshot covers; ops after this are the
    # live tail clients replay on join.
    snapshot_revision: Mapped[int] = mapped_column(Integer, nullable=False,
                                                   default=0)
    snapshot_key: Mapped[str | None] = mapped_column(String(160),
                                                    nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=CollabDocumentStatus.ACTIVE.value)
    created_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        index=True, nullable=False)
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True)


class CollabSnapshot(Base):
    """Immutable snapshot blob reference (auto compaction or version)."""

    __tablename__ = "collab_snapshots"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid)
    document_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("collab_documents.id", ondelete="CASCADE"),
        index=True, nullable=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False)
    kind: Mapped[str] = mapped_column(String(16), nullable=False,
                                      default=CollabSnapshotKind.AUTO.value)
    storage_key: Mapped[str] = mapped_column(String(160), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False,
                                            default=0)
    label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    created_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False,
        index=True)
