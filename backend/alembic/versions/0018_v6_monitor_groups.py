"""V6.2: monitor groups, tags & bulk operations

Adds monitor_groups — named, colored groups that organize an org's
monitors — and two columns on monitors:

- group_id: nullable FK to monitor_groups.id with ON DELETE SET NULL —
  deleting a group ungroups its monitors, it never deletes them
- tags: JSON array string of free-form tags (server default '[]')

The monitors changes run inside ``batch_alter_table``: SQLite cannot
alter constraints in place (an ADD COLUMN carrying an inline FK raises
NotImplementedError), so batch mode copy-and-moves the table there,
while PostgreSQL renders the same ops as plain ALTER TABLE statements.
The literal server defaults ('#3b82f6', '[]') are plain strings both
dialects accept identically.

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-07

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "monitor_groups",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "color",
            sa.String(length=32),
            nullable=False,
            server_default="#3b82f6",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_monitor_groups_org_id", "monitor_groups", ["org_id"])
    with op.batch_alter_table("monitors") as batch_op:
        batch_op.add_column(
            sa.Column("group_id", sa.Integer(), nullable=True)
        )
        # Named constraint: batch mode (SQLite copy-and-move) requires it;
        # on PostgreSQL this renders as ALTER TABLE ADD CONSTRAINT.
        batch_op.create_foreign_key(
            "fk_monitors_group_id",
            "monitor_groups",
            ["group_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_monitors_group_id", ["group_id"])
        batch_op.add_column(
            sa.Column("tags", sa.Text(), nullable=False, server_default="[]")
        )


def downgrade() -> None:
    op.drop_index("ix_monitors_group_id", table_name="monitors")
    with op.batch_alter_table("monitors") as batch_op:
        batch_op.drop_column("tags")
        batch_op.drop_column("group_id")
    op.drop_index("ix_monitor_groups_org_id", table_name="monitor_groups")
    op.drop_table("monitor_groups")
