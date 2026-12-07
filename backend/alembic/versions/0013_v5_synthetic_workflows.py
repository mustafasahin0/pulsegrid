"""V5.1: synthetic multi-step API workflows

Adds the synthetic_workflows table — user-defined ordered HTTP flows whose
steps can extract values from earlier responses and substitute them into
later requests via ``{{var}}`` placeholders — and the synthetic_runs table
holding one row per execution with per-step results, for the run history
drawer on /dashboard/workflows.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # "true" is the literal PostgreSQL prefers; "1" is what SQLite accepts
    # (the dialect-aware pattern from migrations 0002/0004/0007).
    bool_default = (
        sa.text("true")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("1")
    )
    op.create_table(
        "synthetic_workflows",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "interval_seconds",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("300"),
        ),
        sa.Column(
            "steps_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=bool_default
        ),
        sa.Column("last_status", sa.String(length=10), nullable=True),
        sa.Column("last_duration_ms", sa.Integer(), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_synthetic_workflows_org_id", "synthetic_workflows", ["org_id"]
    )

    op.create_table(
        "synthetic_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "workflow_id",
            sa.Integer(),
            sa.ForeignKey("synthetic_workflows.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column(
            "total_duration_ms",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "step_results_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "ran_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_synthetic_runs_workflow_id", "synthetic_runs", ["workflow_id"])


def downgrade() -> None:
    op.drop_index("ix_synthetic_runs_workflow_id", table_name="synthetic_runs")
    op.drop_table("synthetic_runs")
    op.drop_index("ix_synthetic_workflows_org_id", table_name="synthetic_workflows")
    op.drop_table("synthetic_workflows")
