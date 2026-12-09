"""V16.2: monitor → probe agent assignment.

Additive nullable column on ``monitors``:

* ``probe_agent_id`` — FK ``probe_agents.id`` ON DELETE SET NULL,
  indexed. NULL (every pre-existing row, via the nullable add)
  means the PulseGrid cloud worker executes the monitor; a set
  value means the named self-hosted agent executes it instead.
  Deleting or disabling an agent never deletes its monitors:
  SET NULL returns them to the cloud worker.

Like 0018, the FK + index run inside ``batch_alter_table`` — SQLite
cannot alter constraints in place, while PostgreSQL renders the
same ops as plain ALTER TABLE statements.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0051"
down_revision: str | None = "0050"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("monitors") as batch_op:
        batch_op.add_column(
            sa.Column("probe_agent_id", sa.Integer(), nullable=True)
        )
        # Named constraint: batch mode (SQLite copy-and-move) requires it;
        # on PostgreSQL this renders as ALTER TABLE ADD CONSTRAINT.
        batch_op.create_foreign_key(
            "fk_monitors_probe_agent_id",
            "probe_agents",
            ["probe_agent_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index("ix_monitors_probe_agent_id", ["probe_agent_id"])


def downgrade() -> None:
    op.drop_index("ix_monitors_probe_agent_id", table_name="monitors")
    with op.batch_alter_table("monitors") as batch_op:
        batch_op.drop_column("probe_agent_id")
