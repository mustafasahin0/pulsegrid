"""V14.2: alert notification ledger & retries.

Creates the ``notification_deliveries`` table — one row per Slack/email
attempt to an alert channel, mirroring the V14.1 webhook vocabulary:

* ``org_id`` FK organizations CASCADE, indexed.
* ``channel_id`` FK alert_channels ON DELETE SET NULL, nullable, indexed
  (the ledger survives channel deletion).
* ``incident_id`` FK incidents ON DELETE SET NULL, nullable, indexed.
* ``channel_type`` (slack|email), ``event_type``.
* ``status`` delivered|retry_scheduled|failed|dead (default failed).
* ``attempt`` (default 1), ``group_id`` uuid shared by all attempts of
  one logical notification (indexed), ``next_attempt_at`` nullable.
* ``error_message`` / ``response_status`` (Slack HTTP) nullable.
* ``payload_json`` — sanitized retry payload: the Slack message payload
  only (NEVER the webhook URL/secret — re-read from channel config at
  retry); for email ``{to, subject, body}`` as sent.
* ``created_at``.

Strictly additive — no changes to existing tables.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0045"
down_revision: str | None = "0044"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "notification_deliveries",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "channel_id",
            sa.Integer(),
            sa.ForeignKey("alert_channels.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "incident_id",
            sa.Integer(),
            sa.ForeignKey("incidents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("channel_type", sa.String(length=10), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default="failed",
        ),
        sa.Column(
            "attempt",
            sa.Integer(),
            nullable=False,
            server_default="1",
        ),
        sa.Column("group_id", sa.String(length=36), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_notification_deliveries_org_id", "notification_deliveries", ["org_id"]
    )
    op.create_index(
        "ix_notification_deliveries_channel_id",
        "notification_deliveries",
        ["channel_id"],
    )
    op.create_index(
        "ix_notification_deliveries_incident_id",
        "notification_deliveries",
        ["incident_id"],
    )
    op.create_index(
        "ix_notification_deliveries_event_type",
        "notification_deliveries",
        ["event_type"],
    )
    op.create_index(
        "ix_notification_deliveries_group_id",
        "notification_deliveries",
        ["group_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_notification_deliveries_group_id", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_event_type", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_incident_id", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_channel_id", table_name="notification_deliveries")
    op.drop_index("ix_notification_deliveries_org_id", table_name="notification_deliveries")
    op.drop_table("notification_deliveries")
