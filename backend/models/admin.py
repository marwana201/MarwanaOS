"""Online Owner Administrator identity (identity layer C).

Deliberately separate from ``users`` (normal MarwanaOS Accounts) and from
the local desktop Owner (``core/owner_auth.py``). Admin rows can never be
created through public registration — only via the local provisioning
command (``scripts/provision_admin.py``).
"""

from __future__ import annotations

import enum
from datetime import datetime

from sqlalchemy import JSON, Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from models.base import Base, TimestampMixin, new_uuid


class AdminStatus(str, enum.Enum):
    ACTIVE = "active"
    SUSPENDED = "suspended"


class Admin(TimestampMixin, Base):
    __tablename__ = "admins"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=new_uuid
    )
    # Normalized (lowercased, stripped) — unique across admins.
    email: Mapped[str] = mapped_column(
        String(320), unique=True, index=True, nullable=False
    )
    display_name: Mapped[str] = mapped_column(String(80), nullable=False)
    password_hash: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), default=AdminStatus.ACTIVE.value, nullable=False, index=True
    )
    email_verified: Mapped[bool] = mapped_column(
        Boolean, default=True, nullable=False
    )  # admins are provisioned locally — email verify N/A, default True
    last_login_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    metadata_json: Mapped[dict | None] = mapped_column(
        "metadata", JSON, nullable=True
    )
