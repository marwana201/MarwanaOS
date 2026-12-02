"""phase G: marwanaos chat — conversations, members, messages, reactions,
blocks, reports, audit events + users.show_presence

Revision ID: 0007_chat
Revises: 0006_invitations
Create Date: 2026-11-28
"""

from alembic import op
import sqlalchemy as sa

revision = "0007_chat"
down_revision = "0006_invitations"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("show_presence", sa.Boolean(), nullable=False,
                  server_default=sa.true()))

    op.create_table(
        "chat_conversations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("conv_type", sa.String(16), nullable=False),
        sa.Column("title", sa.String(200), nullable=True),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="active"),
        sa.Column("created_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("direct_key", sa.String(80), nullable=True),
        sa.Column("last_message_id", sa.String(36), nullable=True),
        sa.Column("last_message_seq", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("last_message_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("seq_counter", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.CheckConstraint("conv_type IN ('direct','group')",
                           name="ck_chat_conv_type"),
        sa.CheckConstraint("status IN ('active','closed')",
                           name="ck_chat_conv_status"),
    )
    op.create_index("ix_chat_conv_created_by", "chat_conversations",
                    ["created_by_user_id"])
    op.create_index("ix_chat_conv_direct_key", "chat_conversations",
                    ["direct_key"], unique=True)

    op.create_table(
        "chat_conversation_members",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("conversation_id", sa.String(36),
                  sa.ForeignKey("chat_conversations.id",
                                ondelete="CASCADE"),
                  nullable=False),
        sa.Column("user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("role", sa.String(16), nullable=False,
                  server_default="member"),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="active"),
        sa.Column("joined_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("joined_seq", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("left_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_read_seq", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("last_read_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("notify_pref", sa.String(16), nullable=False,
                  server_default="all"),
        sa.Column("muted_until", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("archived_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("pinned", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("conversation_id", "user_id",
                            name="uq_chat_member_conv_user"),
        sa.CheckConstraint("role IN ('owner','admin','member')",
                           name="ck_chat_role"),
        sa.CheckConstraint(
            "status IN ('active','left','removed')",
            name="ck_chat_member_status"),
        sa.CheckConstraint("notify_pref IN ('all','none')",
                           name="ck_chat_notify_pref"),
    )
    op.create_index("ix_chat_member_conv", "chat_conversation_members",
                    ["conversation_id"])
    op.create_index("ix_chat_member_user", "chat_conversation_members",
                    ["user_id"])

    op.create_table(
        "chat_messages",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("conversation_id", sa.String(36),
                  sa.ForeignKey("chat_conversations.id",
                                ondelete="CASCADE"),
                  nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("sender_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("msg_type", sa.String(16), nullable=False,
                  server_default="text"),
        sa.Column("content", sa.Text(), nullable=False,
                  server_default=""),
        sa.Column("client_key", sa.String(80), nullable=True),
        sa.Column("reply_to_id", sa.String(36),
                  sa.ForeignKey("chat_messages.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("edited_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("deleted_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("deleted_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("conversation_id", "seq",
                            name="uq_chat_msg_conv_seq"),
        sa.UniqueConstraint("conversation_id", "sender_user_id",
                            "client_key", name="uq_chat_msg_idem"),
        sa.CheckConstraint("msg_type IN ('text','system')",
                           name="ck_chat_msg_type"),
    )
    op.create_index("ix_chat_msg_conv", "chat_messages",
                    ["conversation_id"])
    op.create_index("ix_chat_msg_sender", "chat_messages",
                    ["sender_user_id"])
    op.create_index("ix_chat_msg_created", "chat_messages",
                    ["created_at"])

    op.create_table(
        "chat_message_reactions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("message_id", sa.String(36),
                  sa.ForeignKey("chat_messages.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("emoji", sa.String(16), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("message_id", "user_id", "emoji",
                            name="uq_chat_reaction"),
    )
    op.create_index("ix_chat_reaction_msg", "chat_message_reactions",
                    ["message_id"])
    op.create_index("ix_chat_reaction_user", "chat_message_reactions",
                    ["user_id"])

    op.create_table(
        "chat_blocks",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("blocker_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("blocked_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("blocker_user_id", "blocked_user_id",
                            name="uq_chat_block"),
        sa.CheckConstraint("blocker_user_id != blocked_user_id",
                           name="ck_chat_block_self"),
    )
    op.create_index("ix_chat_block_blocker", "chat_blocks",
                    ["blocker_user_id"])
    op.create_index("ix_chat_block_blocked", "chat_blocks",
                    ["blocked_user_id"])

    op.create_table(
        "chat_reports",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("reporter_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("target_type", sa.String(16), nullable=False),
        sa.Column("target_id", sa.String(80), nullable=False),
        sa.Column("reason", sa.String(32), nullable=False),
        sa.Column("details", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="open"),
        sa.Column("resolved_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("resolved_by_admin_id", sa.String(36),
                  sa.ForeignKey("admins.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.CheckConstraint(
            "target_type IN ('user','message','group')",
            name="ck_chat_report_target"),
        sa.CheckConstraint(
            "status IN ('open','resolved','dismissed')",
            name="ck_chat_report_status"),
    )
    op.create_index("ix_chat_report_reporter", "chat_reports",
                    ["reporter_user_id"])
    op.create_index("ix_chat_report_status", "chat_reports", ["status"])

    op.create_table(
        "chat_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("conversation_id", sa.String(36),
                  sa.ForeignKey("chat_conversations.id",
                                ondelete="CASCADE"),
                  nullable=True),
        sa.Column("actor_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("target_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("detail_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
    )
    op.create_index("ix_chat_event_conv", "chat_events",
                    ["conversation_id"])
    op.create_index("ix_chat_event_created", "chat_events",
                    ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_chat_event_created", table_name="chat_events")
    op.drop_index("ix_chat_event_conv", table_name="chat_events")
    op.drop_table("chat_events")
    op.drop_index("ix_chat_report_status", table_name="chat_reports")
    op.drop_index("ix_chat_report_reporter", table_name="chat_reports")
    op.drop_table("chat_reports")
    op.drop_index("ix_chat_block_blocked", table_name="chat_blocks")
    op.drop_index("ix_chat_block_blocker", table_name="chat_blocks")
    op.drop_table("chat_blocks")
    op.drop_index("ix_chat_reaction_user",
                  table_name="chat_message_reactions")
    op.drop_index("ix_chat_reaction_msg",
                  table_name="chat_message_reactions")
    op.drop_table("chat_message_reactions")
    op.drop_index("ix_chat_msg_created", table_name="chat_messages")
    op.drop_index("ix_chat_msg_sender", table_name="chat_messages")
    op.drop_index("ix_chat_msg_conv", table_name="chat_messages")
    op.drop_table("chat_messages")
    op.drop_index("ix_chat_member_user", table_name="chat_conversation_members")
    op.drop_index("ix_chat_member_conv", table_name="chat_conversation_members")
    op.drop_table("chat_conversation_members")
    op.drop_index("ix_chat_conv_direct_key", table_name="chat_conversations")
    op.drop_index("ix_chat_conv_created_by", table_name="chat_conversations")
    op.drop_table("chat_conversations")
    op.drop_column("users", "show_presence")
