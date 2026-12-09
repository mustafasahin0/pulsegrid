"""V15.4: on-call calendar (.ics) token feed.

Additive nullable column on ``oncall_schedules``:

* ``calendar_token`` str(64) nullable, indexed — the public feed
  token minted via ``POST /oncall/schedules/{id}/calendar-token``
  (stable until revoked; revocation sets it back to NULL). All
  pre-existing rows backfill to NULL.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0049"
down_revision: str | None = "0048"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "oncall_schedules",
        sa.Column("calendar_token", sa.String(length=64), nullable=True),
    )
    op.create_index(
        "ix_oncall_schedules_calendar_token",
        "oncall_schedules",
        ["calendar_token"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_oncall_schedules_calendar_token", table_name="oncall_schedules"
    )
    op.drop_column("oncall_schedules", "calendar_token")
