"""V14.1: webhook retries & dead-letter queue.

Additive changes:

* ``webhook_endpoints.max_attempts`` — total attempts per logical delivery
  (python+server default 5, API-bounded 1-10; 1 = legacy single-shot).
* ``webhook_deliveries.attempt`` — 1-based attempt number (default 1).
* ``webhook_deliveries.status`` — ``delivered`` / ``retry_scheduled`` /
  ``failed`` / ``dead``; backfilled from the legacy ``success`` flag
  (``delivered`` for successes, ``failed`` otherwise) so no old row is
  left null.
* ``webhook_deliveries.group_id`` — uuid shared by every attempt of one
  logical delivery (indexed); each pre-existing row gets its own group.
* ``webhook_deliveries.next_attempt_at`` — when the worker sweep should
  re-POST a ``retry_scheduled`` row (null for terminal/legacy rows).
"""

import uuid

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0044"
down_revision: str | None = "0043"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "webhook_endpoints",
        sa.Column(
            "max_attempts",
            sa.Integer(),
            nullable=False,
            server_default="5",
        ),
    )
    op.add_column(
        "webhook_deliveries",
        sa.Column(
            "attempt",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
    )
    op.add_column(
        "webhook_deliveries",
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default="failed",
        ),
    )
    op.add_column(
        "webhook_deliveries",
        sa.Column("group_id", sa.String(length=36), nullable=True),
    )
    op.add_column(
        "webhook_deliveries",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "webhook_deliveries",
        sa.Column("duration_ms", sa.Integer(), nullable=True),
    )
    # Backfill status from the legacy success flag ("true" is the literal
    # PostgreSQL prefers; SQLite stores booleans as 1/0).
    is_postgres = op.get_bind().dialect.name == "postgresql"
    if is_postgres:
        op.execute(
            "UPDATE webhook_deliveries SET status = 'delivered' "
            "WHERE success IS TRUE"
        )
    else:
        op.execute(
            "UPDATE webhook_deliveries SET status = 'delivered' WHERE success = 1"
        )
    # Backfill a group id per pre-existing row: each legacy row was a
    # single-shot logical delivery of its own.
    bind = op.get_bind()
    legacy_ids = bind.execute(
        sa.text("SELECT id FROM webhook_deliveries WHERE group_id IS NULL")
    ).scalars().all()
    for row_id in legacy_ids:
        bind.execute(
            sa.text(
                "UPDATE webhook_deliveries SET group_id = :group_id WHERE id = :id"
            ),
            {"group_id": str(uuid.uuid4()), "id": row_id},
        )
    op.create_index(
        "ix_webhook_deliveries_group_id", "webhook_deliveries", ["group_id"]
    )
    op.create_index(
        "ix_webhook_deliveries_status_retry",
        "webhook_deliveries",
        ["status", "next_attempt_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_webhook_deliveries_status_retry", table_name="webhook_deliveries"
    )
    op.drop_index("ix_webhook_deliveries_group_id", table_name="webhook_deliveries")
    op.drop_column("webhook_deliveries", "duration_ms")
    op.drop_column("webhook_deliveries", "next_attempt_at")
    op.drop_column("webhook_deliveries", "group_id")
    op.drop_column("webhook_deliveries", "status")
    op.drop_column("webhook_deliveries", "attempt")
    op.drop_column("webhook_endpoints", "max_attempts")
