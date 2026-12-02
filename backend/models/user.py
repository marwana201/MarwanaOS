"""MarwanaOS Account user model.

Identity layer 2 of 3 (local Owner / online Account / workspace roles).
An account row grants NO local-owner privileges — authorization is
server-side only and workspace roles arrive in a later phase.
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin, new_uuid


class AccountStatus(str, enum.Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"
    PENDING_VERIFICATION = "pending_verification"
    # Phase C lifecycle states (soft-delete model):
    PENDING_DELETION = "pending_deletion"  # reserved for grace-period flow
    DELETED = "deleted"


class User(TimestampMixin, Base):
    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid
    )
    # Normalized (lowercased, stripped) — uniqueness enforced by DB index.
    email: Mapped[str] = mapped_column(
        String(320), unique=True, index=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32),
        default=AccountStatus.PENDING_VERIFICATION.value,
        nullable=False,
        index=True,
    )
    email_verified: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # Soft-delete timestamp (Phase C). Row + audit history are preserved;
    # status="deleted" blocks all authentication.
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # ---- Phase C.1 profile fields -------------------------------------
    # Unique public handle. Stored NORMALIZED (lowercase); uniqueness is
    # therefore case-insensitive. NULL for pre-C.1 accounts until they
    # complete their profile.
    username: Mapped[str | None] = mapped_column(
        String(32), unique=True, index=True, nullable=True
    )
    # Self-reported age (integer, never a birth date). Private: exposed
    # only through the owner's own profile endpoint and admin detail.
    age: Mapped[int | None] = mapped_column(nullable=True)
    age_confirmed_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    # New email awaiting verification (email-change flow). The CURRENT
    # email is never replaced until the new address is verified.
    pending_email: Mapped[str | None] = mapped_column(
        String(320), nullable=True
    )
    # True once username + display_name + age are all present. Existing
    # accounts start False and complete via the profile flow.
    profile_completed: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False, server_default="0"
    )
    # Phase G: whether the account's chat presence (online/last-seen)
    # is visible to conversation members. Privacy opt-out.
    show_presence: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False, server_default="1"
    )
    metadata_json: Mapped[dict | None] = mapped_column(
        "metadata", JSON, nullable=True
    )
