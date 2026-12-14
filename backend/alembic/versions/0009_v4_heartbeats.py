"""V4.1: heartbeat / cron-job monitoring — heartbeats table + incident link

Adds the heartbeats table (cron jobs that ping a tokenized URL on their own
schedule) and links incidents to them: ``incidents.monitor_id`` becomes
nullable and a new nullable ``incidents.heartbeat_id`` is added, so heartbeat
incidents carry ``heartbeat_id`` while monitor incidents are unchanged.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # "true" is the literal PostgreSQL prefers; "1" is what SQLite accepts
    # (matching the dialect-aware pattern used in migrations 0002/0004/0007).
    bool_default = (
        sa.text("true")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("1")
    )
    op.create_table(
        "heartbeats",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("token", sa.String(length=64), nullable=False, unique=True),
        sa.Column(
            "expected_interval_seconds",
            sa.Integer(),
            nullable=False,
            server_default="3600",
        ),
        sa.Column(
            "grace_seconds", sa.Integer(), nullable=False, server_default="60"
        ),
        sa.Column(
            "status", sa.String(length=10), nullable=False, server_default="pending"
        ),
        sa.Column("last_ping_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_ping_ip", sa.String(length=64), nullable=True),
        sa.Column("last_payload", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=bool_default),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_heartbeats_org_id", "heartbeats", ["org_id"])
    op.create_index("ix_heartbeats_token", "heartbeats", ["token"])

    with op.batch_alter_table("incidents") as batch_op:
        batch_op.add_column(
            sa.Column("heartbeat_id", sa.Integer(), nullable=True)
        )
        # Named constraint: batch mode (SQLite copy-and-move) requires it;
        # on PostgreSQL this renders as ALTER TABLE ADD CONSTRAINT.
        batch_op.create_foreign_key(
            "fk_incidents_heartbeat_id",
            "heartbeats",
            ["heartbeat_id"],
            ["id"],
            ondelete="CASCADE",
        )
        batch_op.create_index("ix_incidents_heartbeat_id", ["heartbeat_id"])
        batch_op.alter_column("monitor_id", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    with op.batch_alter_table("incidents") as batch_op:
        batch_op.drop_index("ix_incidents_heartbeat_id")
        batch_op.drop_column("heartbeat_id")
        # Fails if heartbeat incidents exist — delete/resolve them first.
        batch_op.alter_column("monitor_id", existing_type=sa.Integer(), nullable=False)
    op.drop_index("ix_heartbeats_token", table_name="heartbeats")
    op.drop_index("ix_heartbeats_org_id", table_name="heartbeats")
    op.drop_table("heartbeats")
