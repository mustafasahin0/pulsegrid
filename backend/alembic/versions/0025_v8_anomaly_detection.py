"""V8.1: anomaly detection & latency baseline alerts.

Adds two tables:

* ``anomaly_rules`` — a statistical baseline rule for one monitor: which
  metric to watch, the z-score threshold that flags an anomaly and the
  trailing window (hours) used to compute the baseline mean/stddev.
* ``anomaly_events`` — one row per detected anomaly: the observed value,
  the baseline statistics it was compared against, the computed z-score
  and an ``open`` / ``acknowledged`` status.

Strictly additive; safe on both PostgreSQL and SQLite.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0025"
down_revision: str | None = "0024"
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
        "anomaly_rules",
        sa.Column(
            "id", sa.Integer(), primary_key=True, autoincrement=True
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "monitor_id",
            sa.Integer(),
            sa.ForeignKey("monitors.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # latency_ms (only metric implemented in V8.1).
        sa.Column(
            "metric",
            sa.String(length=30),
            nullable=False,
            server_default="latency_ms",
        ),
        sa.Column(
            "z_score_threshold",
            sa.Float(),
            nullable=False,
            server_default="3.0",
        ),
        sa.Column(
            "baseline_window_hours",
            sa.Integer(),
            nullable=False,
            server_default="24",
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=bool_default,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_anomaly_rules_org_id", "anomaly_rules", ["org_id"])
    op.create_index(
        "ix_anomaly_rules_monitor_id", "anomaly_rules", ["monitor_id"]
    )

    op.create_table(
        "anomaly_events",
        sa.Column(
            "id", sa.Integer(), primary_key=True, autoincrement=True
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "rule_id",
            sa.Integer(),
            sa.ForeignKey("anomaly_rules.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "monitor_id",
            sa.Integer(),
            sa.ForeignKey("monitors.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("observed_value", sa.Float(), nullable=False),
        sa.Column("baseline_mean", sa.Float(), nullable=False),
        sa.Column("baseline_stddev", sa.Float(), nullable=False),
        sa.Column("z_score", sa.Float(), nullable=False),
        # open | acknowledged
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="open",
        ),
        sa.Column(
            "detected_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_anomaly_events_org_id", "anomaly_events", ["org_id"])
    op.create_index(
        "ix_anomaly_events_rule_id", "anomaly_events", ["rule_id"]
    )
    op.create_index(
        "ix_anomaly_events_monitor_id", "anomaly_events", ["monitor_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_anomaly_events_monitor_id", table_name="anomaly_events")
    op.drop_index("ix_anomaly_events_rule_id", table_name="anomaly_events")
    op.drop_index("ix_anomaly_events_org_id", table_name="anomaly_events")
    op.drop_table("anomaly_events")
    op.drop_index("ix_anomaly_rules_monitor_id", table_name="anomaly_rules")
    op.drop_index("ix_anomaly_rules_org_id", table_name="anomaly_rules")
    op.drop_table("anomaly_rules")
