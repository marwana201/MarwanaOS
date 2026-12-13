"""wp-share-02c: publish_mode on shared_documents

Revision ID: 0010_publish_mode
Revises: 0009_collaboration
Create Date: 2026-12-20
"""

from alembic import op
import sqlalchemy as sa

revision = "0010_publish_mode"
down_revision = "0009_collaboration"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "shared_documents",
        sa.Column("publish_mode", sa.String(16), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("shared_documents", "publish_mode")
