"""phase E: marwanaos share — documents, versions, shares, links, events

Revision ID: 0005_share
Revises: 0004_notifications
Create Date: 2026-11-28
"""

from alembic import op
import sqlalchemy as sa

revision = "0005_share"
down_revision = "0004_notifications"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "shared_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("owner_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("doc_type", sa.String(32), nullable=False),
        sa.Column("filename", sa.String(255), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=False),
        sa.Column("mime_type", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("current_version", sa.Integer(), nullable=False,
                  server_default="1"),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="active"),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
    )
    op.create_index("ix_shared_documents_owner_user_id",
                    "shared_documents", ["owner_user_id"])

    op.create_table(
        "document_versions",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36),
                  sa.ForeignKey("shared_documents.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("storage_key", sa.String(120), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.String(64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("document_id", "version_no",
                            name="uq_doc_version"),
    )
    op.create_index("ix_document_versions_document_id",
                    "document_versions", ["document_id"])

    op.create_table(
        "document_shares",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36),
                  sa.ForeignKey("shared_documents.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("recipient_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("permission", sa.String(16), nullable=False,
                  server_default="viewer"),
        sa.Column("created_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("revoked_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("document_id", "recipient_user_id",
                            name="uq_doc_share_pair"),
    )
    op.create_index("ix_document_shares_document_id",
                    "document_shares", ["document_id"])
    op.create_index("ix_document_shares_recipient_user_id",
                    "document_shares", ["recipient_user_id"])

    op.create_table(
        "share_links",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36),
                  sa.ForeignKey("shared_documents.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("token_hash", sa.String(64), unique=True,
                  nullable=False),
        sa.Column("permission", sa.String(16), nullable=False,
                  server_default="viewer"),
        sa.Column("password_hash", sa.String(256), nullable=True),
        sa.Column("created_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("access_count", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
    )
    op.create_index("ix_share_links_document_id", "share_links",
                    ["document_id"])
    op.create_index("ix_share_links_token_hash", "share_links",
                    ["token_hash"], unique=True)

    op.create_table(
        "document_events",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36),
                  sa.ForeignKey("shared_documents.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("actor_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("share_link_id", sa.String(36),
                  sa.ForeignKey("share_links.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
    )
    op.create_index("ix_document_events_document_id",
                    "document_events", ["document_id"])
    op.create_index("ix_document_events_action", "document_events",
                    ["action"])
    op.create_index("ix_document_events_created_at",
                    "document_events", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_document_events_created_at",
                  table_name="document_events")
    op.drop_index("ix_document_events_action", table_name="document_events")
    op.drop_index("ix_document_events_document_id",
                  table_name="document_events")
    op.drop_table("document_events")
    op.drop_index("ix_share_links_token_hash", table_name="share_links")
    op.drop_index("ix_share_links_document_id", table_name="share_links")
    op.drop_table("share_links")
    op.drop_index("ix_document_shares_recipient_user_id",
                  table_name="document_shares")
    op.drop_index("ix_document_shares_document_id",
                  table_name="document_shares")
    op.drop_table("document_shares")
    op.drop_index("ix_document_versions_document_id",
                  table_name="document_versions")
    op.drop_table("document_versions")
    op.drop_index("ix_shared_documents_owner_user_id",
                  table_name="shared_documents")
    op.drop_table("shared_documents")
