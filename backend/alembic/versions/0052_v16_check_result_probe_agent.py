"""V16.3: agent-ingested check results carry their probe agent.

Additive nullable column on ``check_results``:

* ``probe_agent_id`` — FK ``probe_agents.id`` ON DELETE SET NULL,
  indexed. Set only on results posted by a probe agent (whose
  ``region`` is ``agent:<agent_id>``); NULL on cloud-worker results
  and on every pre-existing row. Deleting an agent keeps its
  historical results, simply unattributed.

Like 0018/0051, the FK + index run inside ``batch_alter_table`` —
SQLite cannot alter constraints in place, while PostgreSQL renders
the same ops as plain ALTER TABLE statements.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0052"
down_revision: str | None = "0051"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("check_results") as batch_op:
        batch_op.add_column(
            sa.Column("probe_agent_id", sa.Integer(), nullable=True)
        )
        # Named constraint: batch mode (SQLite copy-and-move) requires it;
        # on PostgreSQL this renders as ALTER TABLE ADD CONSTRAINT.
        batch_op.create_foreign_key(
            "fk_check_results_probe_agent_id",
            "probe_agents",
            ["probe_agent_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_check_results_probe_agent_id", ["probe_agent_id"]
        )


def downgrade() -> None:
    op.drop_index("ix_check_results_probe_agent_id", table_name="check_results")
    with op.batch_alter_table("check_results") as batch_op:
        batch_op.drop_column("probe_agent_id")
