"""V13.1: recurring maintenance windows.

Adds recurrence-rule columns to ``maintenance_windows`` plus a self-FK
``parent_id`` so materialized occurrences can point back at their
template:

* ``recurrence`` — ``none`` (default) | ``daily`` | ``weekly`` | ``monthly``.
* ``recurrence_interval`` — stride of the rule (1-12); days for daily,
  weeks for weekly, months for monthly.
* ``recurrence_days`` — CSV of lowercase weekday tokens for weekly rules
  (``mon,tue,wed,thu,fri,sat,sun``); NULL/ignored otherwise.
* ``recurrence_until`` — inclusive last occurrence start; NULL = open-ended.
* ``parent_id`` — NULL = template or one-off; set = materialized occurrence
  of the template row it names (CASCADE on delete).

The first occurrence is the template row itself; later occurrences are
materialized as ordinary rows (same org/monitor/title/duration) so the
existing suppression query keeps working unchanged. The unique index
``uq_maintenance_occurrence_parent_start`` on ``(parent_id, starts_at)``
is the idempotency guard for materialization (SQLite/Postgres both treat
NULL ``parent_id`` values as distinct, so templates never collide).
Strictly additive.

The ``parent_id`` self-FK is added inside ``batch_alter_table`` with an
explicitly named constraint (the 0018/0051 pattern): SQLite cannot ALTER a
constraint in place — an ADD COLUMN carrying an inline FK raises
NotImplementedError — so batch mode copy-and-moves the table there, while
PostgreSQL renders the same ops as plain ALTER TABLE statements.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0042"
down_revision: str | None = "0041"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "maintenance_windows",
        sa.Column(
            "recurrence",
            sa.String(length=16),
            nullable=False,
            server_default="none",
        ),
    )
    op.add_column(
        "maintenance_windows",
        sa.Column(
            "recurrence_interval",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
    )
    op.add_column(
        "maintenance_windows",
        sa.Column("recurrence_days", sa.String(length=64), nullable=True),
    )
    op.add_column(
        "maintenance_windows",
        sa.Column("recurrence_until", sa.DateTime(timezone=True), nullable=True),
    )
    with op.batch_alter_table("maintenance_windows") as batch_op:
        batch_op.add_column(
            sa.Column("parent_id", sa.Integer(), nullable=True)
        )
        # Named constraint: batch mode (SQLite copy-and-move) requires it;
        # on PostgreSQL this renders as ALTER TABLE ADD CONSTRAINT.
        batch_op.create_foreign_key(
            "fk_maintenance_windows_parent_id",
            "maintenance_windows",
            ["parent_id"],
            ["id"],
            ondelete="CASCADE",
        )
    op.create_index(
        "ix_maintenance_windows_parent_id", "maintenance_windows", ["parent_id"]
    )
    op.create_index(
        "uq_maintenance_occurrence_parent_start",
        "maintenance_windows",
        ["parent_id", "starts_at"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "uq_maintenance_occurrence_parent_start", table_name="maintenance_windows"
    )
    op.drop_index("ix_maintenance_windows_parent_id", table_name="maintenance_windows")
    with op.batch_alter_table("maintenance_windows") as batch_op:
        batch_op.drop_column("parent_id")
    op.drop_column("maintenance_windows", "recurrence_until")
    op.drop_column("maintenance_windows", "recurrence_days")
    op.drop_column("maintenance_windows", "recurrence_interval")
    op.drop_column("maintenance_windows", "recurrence")
