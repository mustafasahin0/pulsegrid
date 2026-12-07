"""V5.3: signed outbound webhooks & delivery logs

Extends the pre-existing webhook_endpoints table with a display name and a
JSON list of subscribed event types (NULL = receive every event, preserving
the pre-V5.3 dispatch behaviour for endpoints created before this release),
and adds webhook_deliveries — one row per signed outbound delivery attempt,
carrying the response status, success flag and error message that back the
delivery log UI.

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "webhook_endpoints",
        sa.Column("name", sa.String(length=120), nullable=True),
    )
    op.add_column(
        "webhook_endpoints",
        sa.Column("events_json", sa.Text(), nullable=True),
    )
    op.create_table(
        "webhook_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "endpoint_id",
            sa.Integer(),
            sa.ForeignKey("webhook_endpoints.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("success", sa.Boolean(), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "delivered_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_webhook_deliveries_endpoint_id",
        "webhook_deliveries",
        ["endpoint_id"],
    )
    op.create_index(
        "ix_webhook_deliveries_event_type",
        "webhook_deliveries",
        ["event_type"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_webhook_deliveries_event_type", table_name="webhook_deliveries"
    )
    op.drop_index(
        "ix_webhook_deliveries_endpoint_id", table_name="webhook_deliveries"
    )
    op.drop_table("webhook_deliveries")
    # batch mode keeps the column drops working on SQLite too.
    with op.batch_alter_table("webhook_endpoints") as batch_op:
        batch_op.drop_column("events_json")
        batch_op.drop_column("name")
