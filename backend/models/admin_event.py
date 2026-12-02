"""Administrative audit events — the owner-facing audit trail.

Every administrative action (login, account inspection, suspension,
reactivation, deletion, session revocation, failed authorization, …)
is recorded here. Never stores passwords, tokens or secrets.

Distinct from ``auth_events`` (end-user auth telemetry): this table is
the authoritative record for *who did what to which account*.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, new_uuid, utcnow


class AdminEventType:
    """Stable action codes (strings, not enum, for forward compatibility)."""
    ADMIN_LOGIN_SUCCESS = "admin_login_success"
    ADMIN_LOGIN_FAILED = "admin_login_failed"
    ADMIN_LOGOUT = "admin_logout"
    ADMIN_LOGOUT_ALL = "admin_logout_all"
    ADMIN_PASSWORD_CHANGE = "admin_password_change"
    ADMIN_SESSION_REVOKED = "admin_session_revoked"
    AUTHORIZATION_DENIED = "authorization_denied"
    ACCOUNT_VIEWED = "account_viewed"
    ACCOUNT_LISTED = "account_listed"
    ACCOUNT_SUSPENDED = "account_suspended"
    ACCOUNT_REACTIVATED = "account_reactivated"
    ACCOUNT_DELETED = "account_deleted"
    ACCOUNT_SESSIONS_REVOKED = "account_sessions_revoked"
    ACCOUNT_PROFILE_UPDATED = "account_profile_updated"
    ADMIN_STATS_VIEWED = "admin_stats_viewed"
    ADMIN_AUDIT_VIEWED = "admin_audit_viewed"
    # Phase D — notification management
    NOTIFICATION_DRAFT_CREATED = "notification_draft_created"
    NOTIFICATION_DRAFT_UPDATED = "notification_draft_updated"
    NOTIFICATION_DRAFT_DELETED = "notification_draft_deleted"
    NOTIFICATION_PUBLISHED = "notification_published"
    NOTIFICATION_RETRACTED = "notification_retracted"
    NOTIFICATION_CANCELLED = "notification_cancelled"
    NOTIFICATION_PREVIEWED = "notification_previewed"


class AdminEvent(Base):
    __tablename__ = "admin_events"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid
    )
    # Nullable: failed logins / denied requests may have no resolved admin.
    admin_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("admins.id", ondelete="SET NULL"),
        index=True, nullable=True,
    )
    action: Mapped[str] = mapped_column(String(48), index=True, nullable=False)
    # What was acted upon, e.g. ("user", "<uuid>") or ("admin", "<uuid>").
    target_type: Mapped[str | None] = mapped_column(String(32), nullable=True)
    target_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    result: Mapped[str] = mapped_column(
        String(16), default="ok", nullable=False
    )  # ok | denied | failed
    reason: Mapped[str | None] = mapped_column(String(256), nullable=True)
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(256), nullable=True)
    detail: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False, index=True
    )
