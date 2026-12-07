"""V7.4: scheduled reports & executive digests.

Adds two tables:

* ``scheduled_reports`` — a recurring report definition (cadence, type,
  recipients, active flag) owned by an organization.
* ``report_runs`` — one row per generated digest: the period it covers
  and the rendered summary payload (JSON text).

Strictly additive; safe on both PostgreSQL and SQLite.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0024"
down_revision: str | None = "0023"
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
        "scheduled_reports",
        sa.Column(
            "id", sa.Integer(), primary_key=True, autoincrement=True
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        # daily | weekly | monthly
        sa.Column("cadence", sa.String(length=20), nullable=False),
        # uptime_summary | slo_compliance | incident_digest
        sa.Column("report_type", sa.String(length=30), nullable=False),
        # JSON array of recipient email addresses.
        sa.Column(
            "recipients_json", sa.Text(), nullable=False, server_default="[]"
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=bool_default,
        ),
        sa.Column("last_sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_scheduled_reports_org_id", "scheduled_reports", ["org_id"]
    )

    op.create_table(
        "report_runs",
        sa.Column(
            "id", sa.Integer(), primary_key=True, autoincrement=True
        ),
        sa.Column(
            "report_id",
            sa.Integer(),
            sa.ForeignKey("scheduled_reports.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        # Rendered digest payload (JSON text).
        sa.Column(
            "summary_json", sa.Text(), nullable=False, server_default="{}"
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="completed",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_report_runs_report_id", "report_runs", ["report_id"])


def downgrade() -> None:
    op.drop_index("ix_report_runs_report_id", table_name="report_runs")
    op.drop_table("report_runs")
    op.drop_index("ix_scheduled_reports_org_id", table_name="scheduled_reports")
    op.drop_table("scheduled_reports")
