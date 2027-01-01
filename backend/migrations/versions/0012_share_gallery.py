"""wp-share-26: community gallery opt-in op share_links

Revision ID: 0012_share_gallery
Revises: 0011_client_token
Create Date: 2027-01-01
"""

from alembic import op
import sqlalchemy as sa

revision = "0012_share_gallery"
down_revision = "0011_client_token"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "share_links",
        sa.Column("gallery_listed", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
    )
    op.add_column(
        "share_links",
        sa.Column("gallery_ref", sa.String(64), nullable=True),
    )
    op.create_index(
        "ix_share_links_gallery_ref",
        "share_links",
        ["gallery_ref"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("ix_share_links_gallery_ref", table_name="share_links")
    op.drop_column("share_links", "gallery_ref")
    op.drop_column("share_links", "gallery_listed")
