"""phase C: admin identities + account deletion lifecycle

Revision ID: 0002_admin_lifecycle
Revises: 0001_initial
Create Date: 2026-11-28
"""

from alembic import op
import sqlalchemy as sa

revision = "0002_admin_lifecycle"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- account soft-delete lifecycle ---------------------------------
    op.add_column(
        "users",
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )

    # --- administrator identity ----------------------------------------
    op.create_table(
        "admins",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("display_name", sa.String(80), nullable=False),
        sa.Column("password_hash", sa.String(256), nullable=False),
        sa.Column("status", sa.String(32), nullable=False,
                  server_default="active"),
        sa.Column("email_verified", sa.Boolean(), nullable=False,
                  server_default=sa.true()),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_admins_email", "admins", ["email"], unique=True)
    op.create_index("ix_admins_status", "admins", ["status"])

    op.create_table(
        "admin_sessions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("admin_id", sa.String(36),
                  sa.ForeignKey("admins.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("refresh_hash", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_activity_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_reason", sa.String(32), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(256), nullable=True),
    )
    op.create_index("ix_admin_sessions_admin_id", "admin_sessions",
                    ["admin_id"])
    op.create_index("ix_admin_sessions_refresh_hash", "admin_sessions",
                    ["refresh_hash"], unique=True)

    op.create_table(
        "admin_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("admin_id", sa.String(36),
                  sa.ForeignKey("admins.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=True),
        sa.Column("target_id", sa.String(36), nullable=True),
        sa.Column("result", sa.String(16), nullable=False,
                  server_default="ok"),
        sa.Column("reason", sa.String(256), nullable=True),
        sa.Column("ip_address", sa.String(64), nullable=True),
        sa.Column("user_agent", sa.String(256), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_admin_events_admin_id", "admin_events", ["admin_id"])
    op.create_index("ix_admin_events_action", "admin_events", ["action"])
    op.create_index("ix_admin_events_created_at", "admin_events",
                    ["created_at"])


def downgrade() -> None:
    op.drop_table("admin_events")
    op.drop_table("admin_sessions")
    op.drop_table("admins")
    op.drop_column("users", "deleted_at")
