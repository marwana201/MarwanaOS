"""phase D: notification center — notifications, recipients, preferences

Revision ID: 0004_notifications
Revises: 0003_account_profiles
Create Date: 2026-11-28
"""

from alembic import op
import sqlalchemy as sa

revision = "0004_notifications"
down_revision = "0003_account_profiles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notifications",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False,
                  server_default="normal"),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="draft"),
        sa.Column("targeting_mode", sa.String(16), nullable=False,
                  server_default="all"),
        sa.Column("target_user_ids", sa.JSON(), nullable=True),
        sa.Column("created_by_admin_id", sa.String(36),
                  sa.ForeignKey("admins.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("scheduled_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("retracted_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("retract_reason", sa.String(300), nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
    )
    op.create_index("ix_notifications_category", "notifications",
                    ["category"])
    op.create_index("ix_notifications_status", "notifications", ["status"])
    op.create_index("ix_notifications_created_by_admin_id",
                    "notifications", ["created_by_admin_id"])
    op.create_index("ix_notifications_scheduled_at", "notifications",
                    ["scheduled_at"])
    op.create_index("ix_notifications_expires_at", "notifications",
                    ["expires_at"])

    op.create_table(
        "notification_recipients",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("notification_id", sa.String(36),
                  sa.ForeignKey("notifications.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("delivery_status", sa.String(16), nullable=False,
                  server_default="delivered"),
        sa.Column("delivered_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("attempt_count", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("last_error_code", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("notification_id", "user_id",
                            name="uq_notif_recipient"),
    )
    op.create_index("ix_notification_recipients_notification_id",
                    "notification_recipients", ["notification_id"])
    op.create_index("ix_notification_recipients_user_id",
                    "notification_recipients", ["user_id"])
    op.create_index("ix_notification_recipients_next_attempt_at",
                    "notification_recipients", ["next_attempt_at"])

    op.create_table(
        "notification_preferences",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("category", sa.String(32), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False,
                  server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("user_id", "category", name="uq_notif_pref"),
    )
    op.create_index("ix_notification_preferences_user_id",
                    "notification_preferences", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_notification_preferences_user_id",
                  table_name="notification_preferences")
    op.drop_table("notification_preferences")
    op.drop_index("ix_notification_recipients_next_attempt_at",
                  table_name="notification_recipients")
    op.drop_index("ix_notification_recipients_user_id",
                  table_name="notification_recipients")
    op.drop_index("ix_notification_recipients_notification_id",
                  table_name="notification_recipients")
    op.drop_table("notification_recipients")
    op.drop_index("ix_notifications_expires_at", table_name="notifications")
    op.drop_index("ix_notifications_scheduled_at", table_name="notifications")
    op.drop_index("ix_notifications_created_by_admin_id",
                  table_name="notifications")
    op.drop_index("ix_notifications_status", table_name="notifications")
    op.drop_index("ix_notifications_category", table_name="notifications")
    op.drop_table("notifications")
