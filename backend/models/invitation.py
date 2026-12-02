"""Phase F — Invitations & membership foundation.

An ``Invitation`` is a secure, single-use, expiring credential that
carries a typed intent: ``platform`` (account creation) or
``document_share`` (grant Viewer/Editor on a SharedDocument through
the existing Phase E permission model).

Only the SHA-256 hash of the bearer token is stored — the plaintext
token is returned exactly once at creation and is never persisted,
logged or exposed again. ``target_type``/``target_id``/``permission``
are typed resource references so future phases (workspaces, projects,
groups) can plug into the same lifecycle without schema changes; only
the types enumerated in ``SUPPORTED_INVITATION_TYPES`` may become
active.
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin, new_uuid, utcnow


class InvitationType(str, enum.Enum):
    PLATFORM = "platform"                # invite someone to create an account
    DOCUMENT_SHARE = "document_share"    # invite access to a shared document
    WORKSPACE = "workspace"              # Phase H: invite to a workspace
    # Reserved for future phases — must NOT become active:
    # PROJECT = "project"
    # GROUP = "group"


# Types that may be created today. Anything else is rejected.
SUPPORTED_INVITATION_TYPES = frozenset({
    InvitationType.PLATFORM.value,
    InvitationType.DOCUMENT_SHARE.value,
    InvitationType.WORKSPACE.value,
})


class InvitationStatus(str, enum.Enum):
    PENDING = "pending"
    ACCEPTED = "accepted"
    DECLINED = "declined"
    EXPIRED = "expired"
    REVOKED = "revoked"
    CANCELLED = "cancelled"


class InvitationTargetType:
    """Typed resource references — keep in sync with grant handlers."""
    DOCUMENT = "document"
    WORKSPACE = "workspace"
    # Reserved: "project", "group", "note", ...


class InvitationEventType:
    CREATED = "invitation_created"
    ACCEPTED = "invitation_accepted"
    DECLINED = "invitation_declined"
    REVOKED = "invitation_revoked"
    EXPIRED = "invitation_expired"
    CANCELLED = "invitation_cancelled"
    ACCEPT_FAILED = "invitation_accept_failed"
    ADMIN_REVOKED = "invitation_admin_revoked"
    REGISTRATION_COMPLETED = "invitation_registration_completed"
    PERMISSION_GRANTED = "invitation_permission_granted"


class Invitation(TimestampMixin, Base):
    __tablename__ = "invitations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid
    )
    invitation_type: Mapped[str] = mapped_column(
        String(32), nullable=False, index=True
    )
    # Exactly one inviter identity: a user account OR an online admin.
    inviter_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        index=True, nullable=True
    )
    inviter_admin_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("admins.id", ondelete="SET NULL"),
        index=True, nullable=True
    )
    # Intended recipient. ``recipient_email`` is always normalized;
    # ``recipient_user_id`` is set when the invitee already has an
    # account (strongest binding — acceptance is account-scoped).
    recipient_email: Mapped[str] = mapped_column(
        String(320), nullable=False, index=True
    )
    recipient_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        index=True, nullable=True
    )
    # Typed target — what accepting this invitation grants.
    target_type: Mapped[str | None] = mapped_column(
        String(32), nullable=True
    )
    target_id: Mapped[str | None] = mapped_column(
        String(36), nullable=True, index=True
    )
    permission: Mapped[str | None] = mapped_column(
        String(16), nullable=True
    )  # viewer | editor (document_share only)
    token_hash: Mapped[str] = mapped_column(
        String(64), unique=True, index=True, nullable=False
    )
    status: Mapped[str] = mapped_column(
        String(16), default=InvitationStatus.PENDING.value,
        nullable=False, index=True
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    accepted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    accepted_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )
    declined_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    revoked_by_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )
    # Non-sensitive context only — never tokens, passwords or content.
    metadata_json: Mapped[dict | None] = mapped_column(
        "metadata", JSON, nullable=True
    )


class InvitationEvent(Base):
    """Append-only audit trail for the invitation lifecycle."""

    __tablename__ = "invitation_events"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid
    )
    invitation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("invitations.id", ondelete="CASCADE"),
        index=True, nullable=False
    )
    action: Mapped[str] = mapped_column(String(48), index=True,
                                        nullable=False)
    actor_user_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True
    )
    actor_admin_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("admins.id", ondelete="SET NULL"),
        nullable=True
    )
    result: Mapped[str] = mapped_column(
        String(16), default="ok", nullable=False
    )  # ok | denied | failed
    detail: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False,
        index=True
    )
