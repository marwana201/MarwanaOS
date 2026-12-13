"""wp-share-07: client_token on shared_documents (publish idempotency)

Revision ID: 0011_client_token
Revises: 0010_publish_mode
Create Date: 2026-12-21
"""

from alembic import op
import sqlalchemy as sa

revision = "0011_client_token"
down_revision = "0010_publish_mode"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "shared_documents",
        sa.Column("client_token", sa.String(128), nullable=True),
    )
    op.create_index(
        "uq_shared_doc_client_token",
        "shared_documents",
        ["owner_user_id", "client_token"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_shared_doc_client_token",
        table_name="shared_documents",
    )
    op.drop_column("shared_documents", "client_token")
