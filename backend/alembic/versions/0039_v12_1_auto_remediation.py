"""V12.1: auto-remediation — webhook actions fired when incidents open.

Adds two strictly additive tables:

* ``remediation_actions`` — org-scoped webhook actions. ``monitor_id``
  NULL means "org-wide" (fires for every incident in the org); a set
  ``monitor_id`` narrows the action to that monitor's incidents.
  Deleting a monitor CASCADEs its actions — fail-safe, so a scoped
  action never silently broadens to the whole org. ``headers`` stores
  a JSON object of string headers; ``body_template`` supports the
  ``{{monitor.name}}`` and ``{{incident.id}}`` placeholders, rendered
  at fire time (see ``app/core/remediation.py``). ``cooldown_seconds``
  throttles repeat fires (0 = no throttle); a fire blocked by cooldown
  is recorded as a ``skipped`` run instead of an HTTP call.
* ``remediation_runs`` — one row per execution attempt: ``status``
  success | failed | skipped, plus response code, duration and error.
  ``incident_id`` is SET NULL so the run log survives incident
  deletion (monitor deletes cascade to incidents); runs die with
  their action (CASCADE).

``org_id`` is indexed like every other org-scoped table.
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    # "true" is the literal PostgreSQL prefers; "1" is what SQLite accepts
    # (the dialect-aware pattern from migrations 0002/0004/0007/0013/0017).
    bool_default = (
        sa.text("true")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("1")
    )
    op.create_table(
        "remediation_actions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        # NULL => org-wide; a set monitor scopes the action to that
        # monitor's incidents. Deleting the monitor deletes the action.
        sa.Column(
            "monitor_id",
            sa.Integer(),
            sa.ForeignKey("monitors.id", ondelete="CASCADE"),
            nullable=True,
        ),
        # Only "incident_opened" exists today; kept as a string column so
        # future triggers (e.g. "incident_resolved") need no DDL.
        sa.Column(
            "trigger",
            sa.String(length=40),
            nullable=False,
            server_default="incident_opened",
        ),
        # Only "webhook" exists today (same reasoning as ``trigger``).
        sa.Column(
            "action_type",
            sa.String(length=20),
            nullable=False,
            server_default="webhook",
        ),
        sa.Column("url", sa.String(length=2048), nullable=False),
        sa.Column(
            "method", sa.String(length=10), nullable=False, server_default="POST"
        ),
        # JSON object of string headers (nullable; NULL/empty = none).
        sa.Column("headers", sa.Text(), nullable=True),
        # Optional request body with {{monitor.name}} / {{incident.id}}
        # placeholders; NULL = send without a body.
        sa.Column("body_template", sa.Text(), nullable=True),
        sa.Column(
            "cooldown_seconds",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=bool_default),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_remediation_actions_org_id", "remediation_actions", ["org_id"]
    )
    op.create_index(
        "ix_remediation_actions_monitor_id",
        "remediation_actions",
        ["monitor_id"],
    )
    op.create_table(
        "remediation_runs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "action_id",
            sa.Integer(),
            sa.ForeignKey("remediation_actions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # SET NULL: deleting an incident (e.g. via its monitor) keeps the
        # run as part of the action's history, unattributed.
        sa.Column(
            "incident_id",
            sa.Integer(),
            sa.ForeignKey("incidents.id", ondelete="SET NULL"),
            nullable=True,
        ),
        # success | failed | skipped (skipped = blocked by cooldown).
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("response_code", sa.Integer(), nullable=True),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_remediation_runs_action_id", "remediation_runs", ["action_id"]
    )
    op.create_index(
        "ix_remediation_runs_incident_id", "remediation_runs", ["incident_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_remediation_runs_incident_id", table_name="remediation_runs")
    op.drop_index("ix_remediation_runs_action_id", table_name="remediation_runs")
    op.drop_table("remediation_runs")
    op.drop_index(
        "ix_remediation_actions_monitor_id", table_name="remediation_actions"
    )
    op.drop_index("ix_remediation_actions_org_id", table_name="remediation_actions")
    op.drop_table("remediation_actions")
