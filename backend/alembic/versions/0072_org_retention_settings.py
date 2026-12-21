"""Data retention: per-org retention settings + purge indexes.

Additive only — one new table (``org_retention_settings``, all window
columns nullable: NULL = inherit the global ``RETENTION_*_DAYS``
default) and 12 composite indexes supporting the worker purge job's
candidate scans. No data backfill: existing orgs get no row until the
settings API provisions one lazily. The deploy order in
``scripts/e2e-smoke.sh`` (``alembic upgrade head`` before ``up -d``)
keeps ``Base.metadata.create_all`` from colliding. Index names mirror
the ORM ``__table_args__`` declarations so a migration-built and a
``create_all``-built database agree.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0072"
down_revision: str | None = "0071"
branch_labels = None
depends_on = None

_PURGE_INDEXES = (
    (
        "ix_webhook_deliveries_status_delivered_at",
        "webhook_deliveries",
        ["status", "delivered_at", "id"],
    ),
    (
        "ix_notification_deliveries_org_status_created",
        "notification_deliveries",
        ["org_id", "status", "created_at", "id"],
    ),
    (
        "ix_subscriber_notifications_status_created",
        "subscriber_notifications",
        ["status", "created_at", "id"],
    ),
    (
        "ix_anomaly_events_org_status_detected",
        "anomaly_events",
        ["org_id", "status", "detected_at", "id"],
    ),
    (
        "ix_audit_logs_org_created",
        "audit_logs",
        ["org_id", "created_at", "id"],
    ),
    (
        "ix_report_runs_report_created",
        "report_runs",
        ["report_id", "created_at", "id"],
    ),
    (
        "ix_inbound_events_org_received",
        "inbound_events",
        ["org_id", "received_at", "id"],
    ),
    (
        "ix_external_dependency_events_dep_recorded",
        "external_dependency_events",
        ["dependency_id", "recorded_at", "id"],
    ),
    (
        "ix_remediation_runs_action_status_created",
        "remediation_runs",
        ["action_id", "status", "created_at", "id"],
    ),
    (
        "ix_agent_investigations_org_status_started",
        "agent_investigations",
        ["org_id", "status", "started_at", "id"],
    ),
    (
        "ix_synthetic_runs_workflow_ran",
        "synthetic_runs",
        ["workflow_id", "ran_at", "id"],
    ),
    (
        "ix_monitor_revisions_monitor_created",
        "monitor_revisions",
        ["monitor_id", "created_at", "id"],
    ),
)


def upgrade() -> None:
    op.create_table(
        "org_retention_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("check_results_days", sa.Integer(), nullable=True),
        sa.Column("synthetic_runs_days", sa.Integer(), nullable=True),
        sa.Column("webhook_deliveries_days", sa.Integer(), nullable=True),
        sa.Column("notification_deliveries_days", sa.Integer(), nullable=True),
        sa.Column("subscriber_notifications_days", sa.Integer(), nullable=True),
        sa.Column("anomaly_events_days", sa.Integer(), nullable=True),
        sa.Column("audit_logs_days", sa.Integer(), nullable=True),
        sa.Column("report_runs_days", sa.Integer(), nullable=True),
        sa.Column("inbound_events_days", sa.Integer(), nullable=True),
        sa.Column("external_dependency_events_days", sa.Integer(), nullable=True),
        sa.Column("remediation_runs_days", sa.Integer(), nullable=True),
        sa.Column("agent_investigations_days", sa.Integer(), nullable=True),
        sa.Column("monitor_revisions_days", sa.Integer(), nullable=True),
        sa.Column("last_purged_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint("org_id", name="uq_org_retention_settings_org_id"),
    )
    for name, table, columns in _PURGE_INDEXES:
        op.create_index(name, table, columns)


def downgrade() -> None:
    for name, table, _columns in reversed(_PURGE_INDEXES):
        op.drop_index(name, table_name=table)
    op.drop_table("org_retention_settings")
