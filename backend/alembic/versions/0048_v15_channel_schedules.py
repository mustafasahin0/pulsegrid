"""V15.3: alert-channel active-hours schedules.

Additive nullable column on ``alert_channels``:

* ``active_hours_json`` text nullable — JSON list of receiving
  windows ``{"days": [0..6], "start": "HH:MM", "end": "HH:MM",
  "timezone": "Area/City"}`` (0 = Monday; ``end <= start`` crosses
  midnight). NULL (all pre-existing rows) means the channel is
  always active — the worker only gates new dispatches when a
  schedule is present.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0048"
down_revision: str | None = "0047"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "alert_channels",
        sa.Column("active_hours_json", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("alert_channels", "active_hours_json")
