"""V11.1: monitor configuration revisions (history & restore).

Adds one table:

* ``monitor_revisions`` — an append-only, per-monitor config history.
  Every monitor create/update/restore records one row: ``version`` is
  the 1-based revision number within the monitor (1 = the initial
  create), ``snapshot`` holds the monitor's configurable fields as a
  JSON document (Text column — the same dialect-safe convention as
  ``monitors.tags`` / ``config_snapshots.payload_json``), and
  ``change_summary`` is a short human-readable note ("Changed:
  interval_seconds, tags"). ``changed_by_id`` attributes the change to
  a user (SET NULL — deleting the user keeps the history, it just
  clears the attribution); API-key-driven writes leave it NULL. Rows
  die with their monitor (CASCADE) and their org (CASCADE).

The composite index on ``(monitor_id, version)`` serves the list and
diff lookups (always scoped to one monitor, ordered/compared by
version); ``org_id`` is indexed like every other org-scoped table.
Strictly additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0037"
down_revision: str | None = "0036"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "monitor_revisions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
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
        sa.Column("version", sa.Integer(), nullable=False),
        # The monitor config at this point in time, as a JSON object.
        sa.Column("snapshot", sa.Text(), nullable=False),
        sa.Column(
            "changed_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("change_summary", sa.String(length=500), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_monitor_revisions_monitor_version",
        "monitor_revisions",
        ["monitor_id", "version"],
    )
    op.create_index("ix_monitor_revisions_org_id", "monitor_revisions", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_monitor_revisions_org_id", table_name="monitor_revisions")
    op.drop_index(
        "ix_monitor_revisions_monitor_version", table_name="monitor_revisions"
    )
    op.drop_table("monitor_revisions")
