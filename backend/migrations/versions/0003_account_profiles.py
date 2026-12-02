"""phase C.1: account profiles — username, age, email-change, completion

Revision ID: 0003_account_profiles
Revises: 0002_admin_lifecycle
Create Date: 2026-11-28
"""

from alembic import op
import sqlalchemy as sa

revision = "0003_account_profiles"
down_revision = "0002_admin_lifecycle"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # --- users: profile fields -----------------------------------------
    op.add_column(
        "users",
        sa.Column("username", sa.String(32), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("age", sa.Integer(), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("age_confirmed_at", sa.DateTime(timezone=True),
                  nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("pending_email", sa.String(320), nullable=True),
    )
    op.add_column(
        "users",
        sa.Column("profile_completed", sa.Boolean(), nullable=False,
                  server_default=sa.false()),
    )
    # Case-insensitive uniqueness is enforced by storing the normalized
    # (lowercase) form; the unique index makes races fail atomically.
    # Multiple NULLs are allowed by both SQLite and PostgreSQL, so
    # pre-C.1 accounts coexist until they pick a username.
    op.create_index("ix_users_username", "users", ["username"],
                    unique=True)

    # --- email_tokens: bind CHANGE_EMAIL tokens to a target address ---
    op.add_column(
        "email_tokens",
        sa.Column("new_email", sa.String(320), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("email_tokens", "new_email")
    op.drop_index("ix_users_username", table_name="users")
    op.drop_column("users", "profile_completed")
    op.drop_column("users", "pending_email")
    op.drop_column("users", "age_confirmed_at")
    op.drop_column("users", "age")
    op.drop_column("users", "username")
