"""phase H: marwanaos workspaces — workspaces, members, projects,
resources, activity + chat_conversations workspace/project linkage

Revision ID: 0008_workspaces
Revises: 0007_chat
Create Date: 2026-11-28
"""

from alembic import op
import sqlalchemy as sa

revision = "0008_workspaces"
down_revision = "0007_chat"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "workspaces",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("name", sa.String(120), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("owner_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="active"),
        sa.Column("visibility", sa.String(16), nullable=False,
                  server_default="invite_only"),
        sa.Column("archived_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.CheckConstraint(
            "status IN ('active','archived','suspended','deleted')",
            name="ck_ws_status"),
        sa.CheckConstraint(
            "visibility IN ('private','invite_only')",
            name="ck_ws_visibility"),
    )
    op.create_index("ix_workspaces_slug", "workspaces", ["slug"],
                    unique=True)
    op.create_index("ix_workspaces_owner", "workspaces",
                    ["owner_user_id"])
    op.create_index("ix_workspaces_status", "workspaces", ["status"])

    op.create_table(
        "workspace_members",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36),
                  sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("role", sa.String(16), nullable=False),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="active"),
        sa.Column("invited_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("invited_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("joined_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("left_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("last_active_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("workspace_id", "user_id",
                            name="uq_ws_member"),
        sa.CheckConstraint(
            "role IN ('owner','admin','member','viewer')",
            name="ck_wsm_role"),
        sa.CheckConstraint(
            "status IN ('active','left','removed')",
            name="ck_wsm_status"),
    )
    op.create_index("ix_ws_members_ws", "workspace_members",
                    ["workspace_id"])
    op.create_index("ix_ws_members_user", "workspace_members",
                    ["user_id"])

    op.create_table(
        "workspace_projects",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36),
                  sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("slug", sa.String(80), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("status", sa.String(16), nullable=False,
                  server_default="active"),
        sa.Column("created_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("archived_at", sa.DateTime(timezone=True),
                  nullable=True),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("workspace_id", "slug",
                            name="uq_project_slug"),
        sa.CheckConstraint(
            "status IN ('active','archived','completed')",
            name="ck_proj_status"),
    )
    op.create_index("ix_projects_ws", "workspace_projects",
                    ["workspace_id"])

    op.create_table(
        "workspace_resources",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("workspace_id", sa.String(36),
                  sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", sa.String(36),
                  sa.ForeignKey("workspace_projects.id",
                                ondelete="CASCADE"),
                  nullable=True),
        sa.Column("resource_type", sa.String(32), nullable=False),
        sa.Column("resource_id", sa.String(64), nullable=False),
        sa.Column("display_name", sa.String(200), nullable=True),
        sa.Column("linked_by_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="RESTRICT"),
                  nullable=False),
        sa.Column("metadata_json", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True),
                  nullable=False),
        sa.UniqueConstraint("workspace_id", "resource_type",
                            "resource_id", "project_id",
                            name="uq_ws_resource"),
        sa.CheckConstraint(
            "resource_type IN ('document')",
            name="ck_wsr_type"),
    )
    op.create_index("ix_ws_resources_ws", "workspace_resources",
                    ["workspace_id"])
    op.create_index("ix_ws_resources_project", "workspace_resources",
                    ["project_id"])

    op.create_table(
        "workspace_activity",
        sa.Column("id", sa.Integer(), primary_key=True,
                  autoincrement=True),
        sa.Column("workspace_id", sa.String(36),
                  sa.ForeignKey("workspaces.id", ondelete="CASCADE"),
                  nullable=False),
        sa.Column("project_id", sa.String(36), nullable=True),
        sa.Column("actor_user_id", sa.String(36),
                  sa.ForeignKey("users.id", ondelete="SET NULL"),
                  nullable=True),
        sa.Column("action", sa.String(48), nullable=False),
        sa.Column("target_type", sa.String(32), nullable=True),
        sa.Column("target_id", sa.String(64), nullable=True),
        sa.Column("detail", sa.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True),
                  nullable=False),
    )
    op.create_index("ix_ws_activity_ws", "workspace_activity",
                    ["workspace_id"])
    op.create_index("ix_ws_activity_created", "workspace_activity",
                    ["created_at"])

    # Phase H chat linkage — additive, nullable, backward compatible.
    op.add_column(
        "chat_conversations",
        sa.Column("workspace_id", sa.String(36), nullable=True))
    op.add_column(
        "chat_conversations",
        sa.Column("project_id", sa.String(36), nullable=True))
    op.create_index("ix_chat_conv_workspace", "chat_conversations",
                    ["workspace_id"])
    op.create_index("ix_chat_conv_project", "chat_conversations",
                    ["project_id"])


def downgrade() -> None:
    op.drop_index("ix_chat_conv_project", "chat_conversations")
    op.drop_index("ix_chat_conv_workspace", "chat_conversations")
    op.drop_column("chat_conversations", "project_id")
    op.drop_column("chat_conversations", "workspace_id")
    op.drop_table("workspace_activity")
    op.drop_table("workspace_resources")
    op.drop_table("workspace_projects")
    op.drop_table("workspace_members")
    op.drop_table("workspaces")
