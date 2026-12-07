"""V10.1: chaos / GameDay drills & fault injection exercises.

Adds one table:

* ``chaos_drills`` — a planned (or run) resilience exercise per org: the
  drill name, its ``drill_type`` (failover / latency / error_injection /
  resource_exhaustion / network_partition / dependency_failure), an
  optional catalog service it targets, the hypothesis under test, and
  the exercise lifecycle ``planned`` → ``running`` → ``completed`` with
  ``started_at`` / ``ended_at`` stamps and the ``passed`` verdict plus
  ``outcome_notes`` recorded at completion. ``service_id`` is SET NULL —
  deleting a service keeps the drill history, it just clears the link.

Defaults are dialect-aware where it matters: ``CURRENT_TIMESTAMP`` is
valid on both PostgreSQL and SQLite (the in-memory pytest DB), and the
string column defaults (``failover`` / ``planned``) are plain literals,
so the migration runs cleanly on either. ``passed`` is nullable with no
server default — the verdict only exists once a drill completes.
Strictly additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0033"
down_revision: str | None = "0032"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chaos_drills",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        # SET NULL — deleting a service keeps the drill history, it just
        # clears the service link. Mirrors deployments.service_id (V9.1).
        sa.Column(
            "service_id",
            sa.Integer(),
            sa.ForeignKey("services.id", ondelete="SET NULL"),
            nullable=True,
        ),
        # failover | latency | error_injection | resource_exhaustion |
        # network_partition | dependency_failure
        sa.Column(
            "drill_type",
            sa.String(length=20),
            nullable=False,
            server_default="failover",
        ),
        # The resilience hypothesis under test ("if X fails, Y absorbs it").
        sa.Column("hypothesis", sa.Text(), nullable=True),
        # planned | running | completed
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="planned",
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("outcome_notes", sa.Text(), nullable=True),
        # Verdict recorded at completion — null until then.
        sa.Column("passed", sa.Boolean(), nullable=True),
        sa.Column(
            "created_by_id",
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
    op.create_index("ix_chaos_drills_org_id", "chaos_drills", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_chaos_drills_org_id", table_name="chaos_drills")
    op.drop_table("chaos_drills")
