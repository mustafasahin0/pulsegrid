"""V8.3: inbound alert integrations & webhook ingestion.

Adds two tables:

* ``inbound_integrations`` — an inbound webhook endpoint an org can hand
  to an external alert source (Grafana, Sentry, a cron job …): a unique
  ``ingest_token`` forms the public ingest URL, plus the default
  severity, whether ingested alerts auto-create incidents, an active
  flag and a received-events counter.
* ``inbound_events`` — one row per ingested alert: the extracted
  title/severity/external_id, the raw payload (truncated JSON text), and
  a link to the incident it created (if any).

Strictly additive; safe on both PostgreSQL and SQLite.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0027"
down_revision: str | None = "0026"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite stores booleans as integers; PostgreSQL accepts the literal.
    bool_default = (
        sa.text("true")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("1")
    )

    op.create_table(
        "inbound_integrations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        # generic | grafana | sentry | pagerduty | custom …
        sa.Column(
            "source_type",
            sa.String(length=30),
            nullable=False,
            server_default="generic",
        ),
        # The secret: forms the public /api/v1/ingest/{token} URL.
        sa.Column(
            "ingest_token", sa.String(length=64), nullable=False, unique=True
        ),
        # info | warning | critical — fallback when the payload omits one.
        sa.Column(
            "default_severity",
            sa.String(length=20),
            nullable=False,
            server_default="warning",
        ),
        sa.Column(
            "auto_create_incident",
            sa.Boolean(),
            nullable=False,
            server_default=bool_default,
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=bool_default,
        ),
        sa.Column(
            "events_received",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_inbound_integrations_org_id", "inbound_integrations", ["org_id"])

    op.create_table(
        "inbound_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "integration_id",
            sa.Integer(),
            sa.ForeignKey("inbound_integrations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Source-system identifier (dedup/correlation), if provided.
        sa.Column("external_id", sa.String(length=120), nullable=True),
        sa.Column("title", sa.String(length=255), nullable=False),
        # info | warning | critical
        sa.Column("severity", sa.String(length=20), nullable=False),
        # Raw ingest body (truncated) for debugging/replay.
        sa.Column("payload_json", sa.Text(), nullable=False),
        # Set when the event auto-created an incident.
        sa.Column(
            "incident_id",
            sa.Integer(),
            sa.ForeignKey("incidents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_inbound_events_integration_id", "inbound_events", ["integration_id"]
    )
    op.create_index("ix_inbound_events_org_id", "inbound_events", ["org_id"])
    op.create_index("ix_inbound_events_incident_id", "inbound_events", ["incident_id"])


def downgrade() -> None:
    op.drop_index("ix_inbound_events_incident_id", table_name="inbound_events")
    op.drop_index("ix_inbound_events_org_id", table_name="inbound_events")
    op.drop_index(
        "ix_inbound_events_integration_id", table_name="inbound_events"
    )
    op.drop_table("inbound_events")
    op.drop_index("ix_inbound_integrations_org_id", table_name="inbound_integrations")
    op.drop_table("inbound_integrations")
