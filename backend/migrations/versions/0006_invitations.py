"""phase F: invitations & membership foundation — invitations + events

Revision ID: 0006_invitations
Revises: 0005_share
Create Date: 2026-11-28
"""

from alembic import op
import sqlalchemy as sa

revision = "0006_invitations"
down_revision = "0005_share"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "invitations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("invitation_type", sa.String(32), nullable=False),
        sa.Column("inviter_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("inviter_admin_id", sa.String(36),
                  sa.ForeignKey("admins.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("recipient_email", sa.String(320), nullable=False),
        sa.Column("recipient_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("target_type", sa.String(32), nullable=True),
        sa.Column("target_id", sa.String(36), nullable=True),
        sa.Column("permission", sa.String(16), nullable=True),
        sa.Column("token_hash", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="pending"),
        sa.Column("expires_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("accepted_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("accepted_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("declined_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("revoked_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("metadata", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
    )
    op.create_index("ix_invitations_invitation_type",
                    "invitations", ["invitation_type"])
    op.create_index("ix_invitations_inviter_user_id",
                    "invitations", ["inviter_user_id"])
    op.create_index("ix_invitations_inviter_admin_id",
                    "invitations", ["inviter_admin_id"])
    op.create_index("ix_invitations_recipient_email",
                    "invitations", ["recipient_email"])
    op.create_index("ix_invitations_recipient_user_id",
                    "invitations", ["recipient_user_id"])
    op.create_index("ix_invitations_target_id",
                    "invitations", ["target_id"])
    op.create_index("ix_invitations_status", "invitations", ["status"])
    op.create_index("ix_invitations_expires_at",
                    "invitations", ["expires_at"])
    op.create_index("ix_invitations_token_hash", "invitations",
                    ["token_hash"], unique=True)

    op.create_table(
        "invitation_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("invitation_id", sa.String(36),
                  sa.ForeignKey("invitations.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("actor_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("actor_admin_id", sa.String(36),
                  sa.ForeignKey("admins.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("result", sa.String(16), nullable=False,
                  server_default="ok"),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
    )
    op.create_index("ix_invitation_events_invitation_id",
                    "invitation_events", ["invitation_id"])
    op.create_index("ix_invitation_events_action",
                    "invitation_events", ["action"])
    op.create_index("ix_invitation_events_created_at",
                    "invitation_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_invitation_events_created_at",
                  table_name="invitation_events")
    op.drop_index("ix_invitation_events_action",
                  table_name="invitation_events")
    op.drop_index("ix_invitation_events_invitation_id",
                  table_name="invitation_events")
    op.drop_table("invitation_events")
    op.drop_index("ix_invitations_token_hash", table_name="invitations")
    op.drop_index("ix_invitations_expires_at", table_name="invitations")
    op.drop_index("ix_invitations_status", table_name="invitations")
    op.drop_index("ix_invitations_target_id", table_name="invitations")
    op.drop_index("ix_invitations_recipient_user_id",
                  table_name="invitations")
    op.drop_index("ix_invitations_recipient_email",
                  table_name="invitations")
    op.drop_index("ix_invitations_inviter_admin_id",
                  table_name="invitations")
    op.drop_index("ix_invitations_inviter_user_id",
                  table_name="invitations")
    op.drop_index("ix_invitations_invitation_type",
                  table_name="invitations")
    op.drop_table("invitations")
