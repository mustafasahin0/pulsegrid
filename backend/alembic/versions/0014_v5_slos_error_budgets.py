"""V5.2: SLOs & error budgets

Adds the slo_targets table — per-monitor service-level objectives defining
an availability target over a rolling window, plus the burn-rate threshold
that flips an SLO to "warning". Live error-budget metrics (uptime, remaining
budget minutes, burn rate, status) are computed from check_results at
request time; this table only stores the configuration.

Revision ID: 0014
Revises: 0013
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0014"
down_revision: str | None = "0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "slo_targets",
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
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("target_pct", sa.Float(), nullable=False),
        sa.Column(
            "window_days",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("30"),
        ),
        sa.Column(
            "burn_rate_threshold",
            sa.Float(),
            nullable=False,
            server_default=sa.text("2.0"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_slo_targets_org_id", "slo_targets", ["org_id"])
    op.create_index("ix_slo_targets_monitor_id", "slo_targets", ["monitor_id"])


def downgrade() -> None:
    op.drop_index("ix_slo_targets_monitor_id", table_name="slo_targets")
    op.drop_index("ix_slo_targets_org_id", table_name="slo_targets")
    op.drop_table("slo_targets")
