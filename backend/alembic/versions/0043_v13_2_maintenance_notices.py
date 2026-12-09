"""V13.2: maintenance notices & public upcoming maintenance.

Adds two flags to ``maintenance_windows``:

* ``is_public`` — surface the window on the org's public status page
  (default on).
* ``notify_subscribers`` — the worker plans email notices for the window
  24 h / 1 h before it starts and at its start (default off).

And the new ``maintenance_notices`` table holding the planned notices: one
row per ``(window_id, kind)`` with ``kind`` in ``reminder_24h`` /
``starting_1h`` / ``started``, a ``scheduled_for`` timestamp and a
``status`` lifecycle (``pending`` -> ``sent`` / ``failed`` / ``skipped``)
with ``sent_at`` / ``error_message`` delivery details. The unique
constraint ``uq_maintenance_notice_kind`` on ``(window_id, kind)`` is the
idempotency guard for the planner. Strictly additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0043"
down_revision: str | None = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # "true"/"false" is the literal PostgreSQL prefers; "1"/"0" is what
    # SQLite accepts (matching the dialect-aware pattern in 0004).
    is_postgres = op.get_bind().dialect.name == "postgresql"
    true_default = sa.text("true") if is_postgres else sa.text("1")
    false_default = sa.text("false") if is_postgres else sa.text("0")
    op.add_column(
        "maintenance_windows",
        sa.Column(
            "is_public",
            sa.Boolean(),
            nullable=False,
            server_default=true_default,
        ),
    )
    op.add_column(
        "maintenance_windows",
        sa.Column(
            "notify_subscribers",
            sa.Boolean(),
            nullable=False,
            server_default=false_default,
        ),
    )
    op.create_table(
        "maintenance_notices",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "window_id",
            sa.Integer(),
            sa.ForeignKey("maintenance_windows.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("kind", sa.String(length=20), nullable=False),
        sa.Column("scheduled_for", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status",
            sa.String(length=16),
            nullable=False,
            server_default="pending",
        ),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint("window_id", "kind", name="uq_maintenance_notice_kind"),
    )
    op.create_index(
        "ix_maintenance_notices_org_id", "maintenance_notices", ["org_id"]
    )
    op.create_index(
        "ix_maintenance_notices_window_id", "maintenance_notices", ["window_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_maintenance_notices_window_id", table_name="maintenance_notices")
    op.drop_index("ix_maintenance_notices_org_id", table_name="maintenance_notices")
    op.drop_table("maintenance_notices")
    op.drop_column("maintenance_windows", "notify_subscribers")
    op.drop_column("maintenance_windows", "is_public")
