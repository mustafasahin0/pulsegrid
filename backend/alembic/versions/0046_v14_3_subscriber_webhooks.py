"""V14.3: status-subscriber webhook delivery.

Additive changes to ``subscriber_notifications`` so the worker sweep can
deliver webhook-channel rows (previously stuck in ``queued`` forever):

* ``attempts`` int, default 0 — POST attempts made by the sweep.
* ``next_attempt_at`` timestamptz nullable — when a ``retry_scheduled``
  row is next due.
* ``last_error`` text nullable — last failure summary.
* ``delivered_at`` timestamptz nullable — set on ``sent``.
* ``event_type`` str(64), default ``incident.opened`` — the fan-out
  path that queued the row (``incident.updated`` for public-update
  fan-out), so the row-keyed sweep emits the correct event without
  guessing from timestamps. Pre-existing rows backfill to
  ``incident.opened`` via the server default.

Status vocabulary extends ``queued`` → ``sent`` | ``failed`` (existing
terminal names kept; ``failed`` remains the single terminal failure
name — no ``dead`` here) | ``retry_scheduled``.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0046"
down_revision: str | None = "0045"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "subscriber_notifications",
        sa.Column(
            "attempts",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "subscriber_notifications",
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "subscriber_notifications",
        sa.Column("last_error", sa.Text(), nullable=True),
    )
    op.add_column(
        "subscriber_notifications",
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "subscriber_notifications",
        sa.Column(
            "event_type",
            sa.String(length=64),
            nullable=False,
            server_default="incident.opened",
        ),
    )


def downgrade() -> None:
    op.drop_column("subscriber_notifications", "event_type")
    op.drop_column("subscriber_notifications", "delivered_at")
    op.drop_column("subscriber_notifications", "last_error")
    op.drop_column("subscriber_notifications", "next_attempt_at")
    op.drop_column("subscriber_notifications", "attempts")
