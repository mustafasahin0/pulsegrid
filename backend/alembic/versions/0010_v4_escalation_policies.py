"""V4.2: on-call escalation policies & alert routing

Adds the escalation_policies / escalation_steps tables (ordered alert-routing
steps bound to monitors), the monitors.escalation_policy_id link, and the
escalation state on incidents (current_escalation_step / last_escalated_at).

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "escalation_policies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_escalation_policies_org_id", "escalation_policies", ["org_id"]
    )

    op.create_table(
        "escalation_steps",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "policy_id",
            sa.Integer(),
            sa.ForeignKey("escalation_policies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column(
            "delay_minutes", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "alert_channel_id",
            sa.Integer(),
            sa.ForeignKey("alert_channels.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_escalation_steps_policy_id", "escalation_steps", ["policy_id"]
    )
    op.create_index(
        "ix_escalation_steps_alert_channel_id",
        "escalation_steps",
        ["alert_channel_id"],
    )

    # SQLite-compatible ALTERs: add the monitor -> policy link and the
    # incident escalation state.
    with op.batch_alter_table("monitors") as batch_op:
        batch_op.add_column(
            sa.Column("escalation_policy_id", sa.Integer(), nullable=True)
        )
        # Named constraint: batch mode (SQLite copy-and-move) requires it;
        # on PostgreSQL this renders as ALTER TABLE ADD CONSTRAINT.
        batch_op.create_foreign_key(
            "fk_monitors_escalation_policy_id",
            "escalation_policies",
            ["escalation_policy_id"],
            ["id"],
            ondelete="SET NULL",
        )
        batch_op.create_index(
            "ix_monitors_escalation_policy_id", ["escalation_policy_id"]
        )

    with op.batch_alter_table("incidents") as batch_op:
        batch_op.add_column(
            sa.Column(
                "current_escalation_step",
                sa.Integer(),
                nullable=False,
                server_default="0",
            )
        )
        batch_op.add_column(
            sa.Column(
                "last_escalated_at", sa.DateTime(timezone=True), nullable=True
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("incidents") as batch_op:
        batch_op.drop_column("last_escalated_at")
        batch_op.drop_column("current_escalation_step")

    with op.batch_alter_table("monitors") as batch_op:
        batch_op.drop_index("ix_monitors_escalation_policy_id")
        batch_op.drop_column("escalation_policy_id")

    op.drop_index(
        "ix_escalation_steps_alert_channel_id", table_name="escalation_steps"
    )
    op.drop_index("ix_escalation_steps_policy_id", table_name="escalation_steps")
    op.drop_table("escalation_steps")

    op.drop_index(
        "ix_escalation_policies_org_id", table_name="escalation_policies"
    )
    op.drop_table("escalation_policies")
