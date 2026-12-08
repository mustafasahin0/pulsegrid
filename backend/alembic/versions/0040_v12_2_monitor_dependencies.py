"""V12.2: monitor dependencies & cascade suppression.

Two strictly additive changes:

* ``monitor_dependencies`` — directed monitor-to-monitor edges:
  ``monitor_id`` depends on ``depends_on_monitor_id``. A unique
  constraint blocks duplicate pairs; cycles and self-dependencies are
  rejected at the API layer (same pattern as ``service_dependencies``).
  Deleting either monitor CASCADEs its edges, so the graph can never
  reference a dead monitor.
* ``incidents.suppressed_by_dependency`` — nullable boolean. The worker
  sets it TRUE when it opens an incident for a monitor that went down
  while one of its upstream dependencies was already down (the failure
  is collateral; alerts, webhooks, subscriber notifications and
  remediation are skipped for that incident). NULL/False on every other
  incident, including all rows created before V12.2.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "monitor_dependencies",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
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
            nullable=False,
        ),
        sa.Column(
            "depends_on_monitor_id",
            sa.Integer(),
            sa.ForeignKey("monitors.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint(
            "monitor_id",
            "depends_on_monitor_id",
            name="uq_monitor_dependencies_pair",
        ),
    )
    op.create_index(
        "ix_monitor_dependencies_org_id", "monitor_dependencies", ["org_id"]
    )
    op.create_index(
        "ix_monitor_dependencies_monitor_id",
        "monitor_dependencies",
        ["monitor_id"],
    )
    op.create_index(
        "ix_monitor_dependencies_depends_on_monitor_id",
        "monitor_dependencies",
        ["depends_on_monitor_id"],
    )
    # Nullable: incidents created before V12.2 (and every non-suppressed
    # incident) keep NULL — only dependency-suppressed opens set TRUE.
    op.add_column(
        "incidents",
        sa.Column("suppressed_by_dependency", sa.Boolean(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("incidents", "suppressed_by_dependency")
    op.drop_index(
        "ix_monitor_dependencies_depends_on_monitor_id",
        table_name="monitor_dependencies",
    )
    op.drop_index(
        "ix_monitor_dependencies_monitor_id", table_name="monitor_dependencies"
    )
    op.drop_index(
        "ix_monitor_dependencies_org_id", table_name="monitor_dependencies"
    )
    op.drop_table("monitor_dependencies")
