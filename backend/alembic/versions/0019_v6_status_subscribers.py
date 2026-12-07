"""V6.3: status page subscribers & incident broadcasts

Evolves the V3.3 email-only ``status_subscribers`` table into a
channel-based one: ``channel`` ('email' | 'webhook', existing rows default
to 'email') and ``endpoint`` — the legacy ``email`` column is renamed to
``endpoint`` so every existing subscriber keeps its address. Adds
``subscriber_notifications``: one broadcast row per (subscriber, incident)
queued when a public incident or public incident update is created.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # Drop the email index first: after the rename it would keep a stale
    # name, and batch mode (SQLite table rebuild) reflects whatever indexes
    # exist at rebuild time. Re-created on ``endpoint`` below.
    op.drop_index("ix_status_subscribers_email", table_name="status_subscribers")
    with op.batch_alter_table("status_subscribers") as batch_op:
        batch_op.add_column(
            sa.Column(
                "channel",
                sa.String(length=16),
                nullable=False,
                # server_default backfills every existing row with 'email'
                # on both dialects (SQLite ALTER TABLE ADD COLUMN and
                # PostgreSQL ALTER TABLE ADD COLUMN both honour it).
                server_default="email",
            )
        )
        # email -> endpoint: keeps the address data, widens for webhook URLs.
        batch_op.alter_column(
            "email",
            new_column_name="endpoint",
            existing_type=sa.String(length=255),
            type_=sa.String(length=500),
            existing_nullable=False,
        )
    op.create_index(
        "ix_status_subscribers_endpoint", "status_subscribers", ["endpoint"]
    )

    op.create_table(
        "subscriber_notifications",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "subscriber_id",
            sa.Integer(),
            sa.ForeignKey("status_subscribers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "incident_id",
            sa.Integer(),
            sa.ForeignKey("incidents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default="queued",  # 'queued' | 'sent' | 'failed'
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_subscriber_notifications_subscriber_id",
        "subscriber_notifications",
        ["subscriber_id"],
    )
    op.create_index(
        "ix_subscriber_notifications_incident_id",
        "subscriber_notifications",
        ["incident_id"],
    )


def downgrade() -> None:
    op.drop_table("subscriber_notifications")
    op.drop_index(
        "ix_status_subscribers_endpoint", table_name="status_subscribers"
    )
    # Webhook subscribers have no email representation — remove them so the
    # legacy NOT NULL ``email`` column stays honest. Email rows keep their
    # address in ``endpoint`` through the rename below.
    op.execute("DELETE FROM status_subscribers WHERE channel = 'webhook'")
    with op.batch_alter_table("status_subscribers") as batch_op:
        batch_op.alter_column(
            "endpoint",
            new_column_name="email",
            existing_type=sa.String(length=500),
            type_=sa.String(length=255),
            existing_nullable=False,
        )
        batch_op.drop_column("channel")
    op.create_index(
        "ix_status_subscribers_email", "status_subscribers", ["email"]
    )
