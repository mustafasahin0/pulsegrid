"""V5.4: on-call schedules & rotation overrides

Adds oncall_schedules — ordered participant rotations ('daily' / 'weekly')
with a UTC handoff hour — and oncall_overrides, ad-hoc responder swaps that
take precedence over the rotation while active.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "oncall_schedules",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "timezone", sa.String(length=64), nullable=False, server_default="UTC"
        ),
        sa.Column(
            "rotation_type",
            sa.String(length=16),
            nullable=False,
            server_default="weekly",
        ),
        sa.Column(
            "handoff_hour_utc",
            sa.Integer(),
            nullable=False,
            server_default="9",
        ),
        # Ordered JSON list of {name, email} participants.
        sa.Column("participants_json", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_oncall_schedules_org_id", "oncall_schedules", ["org_id"])
    op.create_table(
        "oncall_overrides",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "schedule_id",
            sa.Integer(),
            sa.ForeignKey("oncall_schedules.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("responder_name", sa.String(length=120), nullable=False),
        sa.Column("responder_email", sa.String(length=255), nullable=False),
        sa.Column(
            "starts_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_oncall_overrides_schedule_id", "oncall_overrides", ["schedule_id"]
    )
    op.create_index(
        "ix_oncall_overrides_starts_at", "oncall_overrides", ["starts_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_oncall_overrides_starts_at", table_name="oncall_overrides")
    op.drop_index("ix_oncall_overrides_schedule_id", table_name="oncall_overrides")
    op.drop_table("oncall_overrides")
    op.drop_index("ix_oncall_schedules_org_id", table_name="oncall_schedules")
    op.drop_table("oncall_schedules")
