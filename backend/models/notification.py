"""Notification platform models (Phase D).

Three account-facing tables plus the notification itself:

- ``notifications``      — the published/draft/scheduled announcement.
- ``notification_recipients`` — per-user inbox rows (read/archive state,
  delivery attempt counters live here — see note below).
- ``notification_preferences`` — per-user per-category opt-outs for
  OPTIONAL categories only; mandatory categories (security, system,
  account) can never be disabled.

Delivery-attempt state is kept ON the recipient row rather than a
separate table: each recipient IS the unit of delivery work, so
``attempt_count`` / ``next_attempt_at`` / ``last_error_code`` give the
same recoverability with one less join. Historical attempts are
preserved via ``AdminEvent``/``AuthEvent`` audit rows instead.
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import (JSON, Boolean, DateTime, ForeignKey, Integer,
                        String, Text, UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin, new_uuid, utcnow


class NotificationCategory(str, enum.Enum):
    SYSTEM = "system"
    SECURITY = "security"
    ACCOUNT = "account"
    ANNOUNCEMENT = "announcement"
    UPDATE = "update"
    MAINTENANCE = "maintenance"
    GENERAL = "general"
    MESSAGE = "message"


# Categories a user may disable. Everything else is mandatory and can
# never be silenced by preferences (security/system/account always
# deliver).
OPTIONAL_CATEGORIES = frozenset({
    NotificationCategory.ANNOUNCEMENT.value,
    NotificationCategory.UPDATE.value,
    NotificationCategory.MAINTENANCE.value,
    NotificationCategory.GENERAL.value,
    NotificationCategory.MESSAGE.value,
})
MANDATORY_CATEGORIES = frozenset(c.value for c in NotificationCategory
                                 ) - OPTIONAL_CATEGORIES


class NotificationPriority(str, enum.Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"
    CRITICAL = "critical"


class NotificationStatus(str, enum.Enum):
    DRAFT = "draft"
    SCHEDULED = "scheduled"
    PUBLISHED = "published"
    RETRACTED = "retracted"
    CANCELLED = "cancelled"


class TargetingMode(str, enum.Enum):
    ALL = "all"
    SINGLE = "single"        # exactly one account id
    MULTIPLE = "multiple"    # a selected list of account ids
    EXPLICIT = "explicit"    # legacy alias for MULTIPLE


class DeliveryStatus(str, enum.Enum):
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"


class Notification(TimestampMixin, Base):
    __tablename__ = "notifications"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False,
                                          index=True)
    priority: Mapped[str] = mapped_column(String(16), nullable=False,
                                          default=NotificationPriority.NORMAL.value)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=NotificationStatus.DRAFT.value,
        index=True
    )
    targeting_mode: Mapped[str] = mapped_column(
        String(16), nullable=False, default=TargetingMode.ALL.value
    )
    # JSON list of user ids for EXPLICIT targeting (validated server-side
    # at publish time — never trusted from earlier client input).
    target_user_ids: Mapped[list | None] = mapped_column(JSON, nullable=True)
    created_by_admin_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("admins.id", ondelete="SET NULL"),
        nullable=True, index=True
    )
    published_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    scheduled_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    retracted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    retract_reason: Mapped[str | None] = mapped_column(String(300),
                                                       nullable=True)
    # Extensible payload for future integrations (chat refs, deep links…).
    metadata_json: Mapped[dict | None] = mapped_column(
        "metadata", JSON, nullable=True
    )


class NotificationRecipient(Base):
    """One inbox row per (notification, user). Unique constraint makes
    publication idempotent — duplicate inserts are impossible."""

    __tablename__ = "notification_recipients"
    __table_args__ = (
        # Idempotent publication: one inbox row per user per notification.
        UniqueConstraint("notification_id", "user_id",
                         name="uq_notif_recipient"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid
    )
    notification_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("notifications.id", ondelete="CASCADE"),
        nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True
    )
    delivery_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=DeliveryStatus.DELIVERED.value
    )
    delivered_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    archived_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Bounded retry state (delivery engine).
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False,
                                               default=0)
    last_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    next_attempt_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True, index=True
    )
    last_error_code: Mapped[str | None] = mapped_column(String(64),
                                                        nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )


class NotificationPreference(TimestampMixin, Base):
    """Per-user opt-out for OPTIONAL categories only. Mandatory
    categories have no row here — they always deliver."""

    __tablename__ = "notification_preferences"
    __table_args__ = (
        UniqueConstraint("user_id", "category", name="uq_notif_pref"),
    )

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False, index=True
    )
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False,
                                          default=True)
