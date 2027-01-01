"""wp-collab-d: guest actors op collab_operations

Anonieme share-link-deelnemers hebben geen User — actor_user_id mag
NULL zijn en actor_label bewaart de guest-naam.

Revision ID: 0013_collab_guest_actor
Revises: 0012_share_gallery
Create Date: 2027-01-02
"""

from alembic import op
import sqlalchemy as sa

revision = "0013_collab_guest_actor"
down_revision = "0012_share_gallery"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "collab_operations", "actor_user_id",
        existing_type=sa.String(36), nullable=True)
    op.add_column(
        "collab_operations",
        sa.Column("actor_label", sa.String(80), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("collab_operations", "actor_label")
    op.alter_column(
        "collab_operations", "actor_user_id",
        existing_type=sa.String(36), nullable=False)
