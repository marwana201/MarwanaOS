"""phase I: marwanaos real-time collaboration — collab documents,
sequenced operation log, snapshots

Revision ID: 0009_collaboration
Revises: 0008_workspaces
Create Date: 2026-11-28
"""

from alembic import op
import sqlalchemy as sa

revision = "0009_collaboration"
down_revision = "0008_workspaces"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "collab_documents",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("resource_type", sa.String(24), nullable=False),
        sa.Column("resource_id", sa.String(64), nullable=False),
        sa.Column("workspace_id", sa.String(36),
                  sa.ForeignKey("workspaces.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("project_id", sa.String(36),
                  sa.ForeignKey("workspace_projects.id",
                                ondelete="SET NULL"),
                  nullable=True),
        sa.Column("title", sa.String(200), nullable=False,
                  server_default=""),
        sa.Column("format_version", sa.Integer(), nullable=False,
                  server_default="1"),
        sa.Column("current_revision", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("snapshot_revision", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("snapshot_key", sa.String(160), nullable=True),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="active"),
        sa.Column("created_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("resource_type", "resource_id",
                            name="uq_collab_doc_resource"),
    )
    op.create_index("ix_collab_documents_workspace_id",
                    "collab_documents", ["workspace_id"])
    op.create_index("ix_collab_documents_project_id",
                    "collab_documents", ["project_id"])
    op.create_index("ix_collab_documents_created_by_user_id",
                    "collab_documents", ["created_by_user_id"])

    op.create_table(
        "collab_operations",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36),
                  sa.ForeignKey("collab_documents.id",
                                ondelete="CASCADE"),
                  nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("client_op_id", sa.String(64), nullable=False),
        sa.Column("actor_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("op_type", sa.String(48), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("base_revision", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("document_id", "seq",
                            name="uq_collab_op_seq"),
        sa.UniqueConstraint("document_id", "client_op_id",
                            name="uq_collab_op_client"),
    )
    op.create_index("ix_collab_operations_document_id",
                    "collab_operations", ["document_id"])
    op.create_index("ix_collab_operations_actor_user_id",
                    "collab_operations", ["actor_user_id"])
    op.create_index("ix_collab_operations_created_at",
                    "collab_operations", ["created_at"])

    op.create_table(
        "collab_snapshots",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("document_id", sa.String(36),
                  sa.ForeignKey("collab_documents.id",
                                ondelete="CASCADE"),
                  nullable=False),
        sa.Column("revision", sa.Integer(), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False,
                  server_default="auto"),
        sa.Column("storage_key", sa.String(160), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False,
                  server_default="0"),
        sa.Column("label", sa.String(120), nullable=True),
        sa.Column("created_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
    )
    op.create_index("ix_collab_snapshots_document_id",
                    "collab_snapshots", ["document_id"])
    op.create_index("ix_collab_snapshots_created_at",
                    "collab_snapshots", ["created_at"])


def downgrade() -> None:
    op.drop_table("collab_snapshots")
    op.drop_table("collab_operations")
    op.drop_table("collab_documents")
