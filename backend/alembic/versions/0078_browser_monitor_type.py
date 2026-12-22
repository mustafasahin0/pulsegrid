"""Synthetics Phase 2a: browser monitor type.

Additive only — one nullable column on ``monitors``
(``browser_steps_json``, the ordered multi-step browser check as JSON)
and a new ``browser_runs`` table recording each browser-service
execution (per-step results and, on failure, a screenshot blob).

Pre-existing monitors get NULL, which the API treats as "not a browser
monitor". ``monitor_type`` is ``String(8)`` already, so ``browser`` (7
characters) fits without widening. ``Base.metadata.create_all`` creates
the identical column and table, so a migration-built and a
``create_all``-built database agree; the deploy order in
``scripts/e2e-smoke.sh`` (``alembic upgrade head`` before ``up -d``)
keeps ``create_all`` from colliding.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0078"
down_revision: str | None = "0077"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "monitors",
        sa.Column("browser_steps_json", sa.Text(), nullable=True),
    )
    op.create_table(
        "browser_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("monitor_id", sa.Integer(), nullable=False),
        sa.Column("org_id", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column(
            "total_duration_ms",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "step_results_json",
            sa.Text(),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("screenshot_png", sa.LargeBinary(), nullable=True),
        sa.Column(
            "ran_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["monitor_id"], ["monitors.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["org_id"], ["organizations.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_browser_runs_monitor_id",
        "browser_runs",
        ["monitor_id"],
        unique=False,
    )
    op.create_index("ix_browser_runs_org_id", "browser_runs", ["org_id"], unique=False)
    op.create_index("ix_browser_runs_ran_at", "browser_runs", ["ran_at"], unique=False)
    op.create_index(
        "ix_browser_runs_monitor_ran",
        "browser_runs",
        ["monitor_id", "ran_at", "id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_browser_runs_monitor_ran", table_name="browser_runs")
    op.drop_index("ix_browser_runs_ran_at", table_name="browser_runs")
    op.drop_index("ix_browser_runs_org_id", table_name="browser_runs")
    op.drop_index("ix_browser_runs_monitor_id", table_name="browser_runs")
    op.drop_table("browser_runs")
    op.drop_column("monitors", "browser_steps_json")
