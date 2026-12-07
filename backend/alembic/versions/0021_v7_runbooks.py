"""V7.1: incident runbooks & checklist execution

Two strictly additive tables:

* ``runbooks`` — org-scoped reusable response runbooks: an ordered JSON
  checklist (``steps_json``), an optional trigger monitor and an
  ``auto_attach`` flag that starts a run when a manual incident is opened
  for that monitor.
* ``incident_runbook_runs`` — one runbook execution attached to an
  incident: the JSON array of completed step indices (into the runbook's
  current step list), an ``in_progress``/``completed``/``abandoned``
  status and start/complete timestamps.

Boolean server defaults are dialect-aware (PostgreSQL ``false`` vs SQLite
``0``) so the migration applies cleanly on both — same pattern as 0002,
0004, 0007, 0013, 0017 and 0020.
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bool_default = (
        sa.text("false")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("0")
    )
    op.create_table(
        "runbooks",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        # Ordered JSON array of step dicts ({"title": ..., "description": ...}).
        sa.Column("steps_json", sa.Text(), nullable=False, server_default="[]"),
        # When set together with auto_attach, opening a manual incident for
        # this monitor starts a runbook run automatically.
        sa.Column(
            "trigger_monitor_id",
            sa.Integer(),
            sa.ForeignKey("monitors.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("auto_attach", sa.Boolean(), nullable=False, server_default=bool_default),
        sa.Column(
            "created_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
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
    )
    op.create_index("ix_runbooks_org_id", "runbooks", ["org_id"])
    op.create_index("ix_runbooks_trigger_monitor_id", "runbooks", ["trigger_monitor_id"])

    op.create_table(
        "incident_runbook_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "incident_id",
            sa.Integer(),
            sa.ForeignKey("incidents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "runbook_id",
            sa.Integer(),
            sa.ForeignKey("runbooks.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # JSON array of completed step indices into the runbook's steps.
        sa.Column(
            "completed_steps_json", sa.Text(), nullable=False, server_default="[]"
        ),
        sa.Column(
            "status",
            sa.String(length=20),
            nullable=False,
            server_default="in_progress",
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_incident_runbook_runs_incident_id", "incident_runbook_runs", ["incident_id"]
    )
    op.create_index(
        "ix_incident_runbook_runs_runbook_id", "incident_runbook_runs", ["runbook_id"]
    )


def downgrade() -> None:
    op.drop_index(
        "ix_incident_runbook_runs_runbook_id", table_name="incident_runbook_runs"
    )
    op.drop_index(
        "ix_incident_runbook_runs_incident_id", table_name="incident_runbook_runs"
    )
    op.drop_table("incident_runbook_runs")
    op.drop_index("ix_runbooks_trigger_monitor_id", table_name="runbooks")
    op.drop_index("ix_runbooks_org_id", table_name="runbooks")
    op.drop_table("runbooks")
