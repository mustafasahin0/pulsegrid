"""V3.2: maintenance windows and incident acknowledgement

Adds the maintenance_windows table (planned-maintenance periods during which
the worker suppresses incident opening and alert dispatch; a NULL monitor_id
means the window covers the whole organization) and adds the acknowledgement
columns to incidents (acknowledged_at / acknowledged_by) that feed the
MTTA/MTTR dashboard stats.

The ``acknowledged_by`` FK is added inside ``batch_alter_table`` with an
explicitly named constraint (the 0018/0051 pattern): SQLite cannot ALTER a
constraint in place — an ADD COLUMN carrying an inline FK raises
NotImplementedError — so batch mode copy-and-moves the table there, while
PostgreSQL renders the same ops as plain ALTER TABLE statements.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "maintenance_windows",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "monitor_id",
            sa.Integer(),
            sa.ForeignKey("monitors.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_by",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_maintenance_windows_org_id", "maintenance_windows", ["org_id"]
    )
    op.create_index(
        "ix_maintenance_windows_monitor_id",
        "maintenance_windows",
        ["monitor_id"],
    )

    op.add_column(
        "incidents",
        sa.Column("acknowledged_at", sa.DateTime(timezone=True), nullable=True),
    )
    with op.batch_alter_table("incidents") as batch_op:
        batch_op.add_column(
            sa.Column("acknowledged_by", sa.Integer(), nullable=True)
        )
        # Named constraint: batch mode (SQLite copy-and-move) requires it;
        # on PostgreSQL this renders as ALTER TABLE ADD CONSTRAINT.
        batch_op.create_foreign_key(
            "fk_incidents_acknowledged_by",
            "users",
            ["acknowledged_by"],
            ["id"],
            ondelete="SET NULL",
        )


def downgrade() -> None:
    with op.batch_alter_table("incidents") as batch_op:
        batch_op.drop_column("acknowledged_by")
        batch_op.drop_column("acknowledged_at")
    op.drop_index(
        "ix_maintenance_windows_monitor_id", table_name="maintenance_windows"
    )
    op.drop_index(
        "ix_maintenance_windows_org_id", table_name="maintenance_windows"
    )
    op.drop_table("maintenance_windows")
