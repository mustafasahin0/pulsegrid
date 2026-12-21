"""Alert channels: encrypted secrets storage for PagerDuty / Opsgenie.

Additive only — one new nullable column (``alert_channels.secrets_json``).
Native incident-system channels (PagerDuty routing keys, Opsgenie API
keys) need usable bearer credentials at send time, so they are
Fernet-encrypted at rest (see ``app/core/channel_secrets.py``) rather
than hashed or left in plaintext ``config_json``. Existing rows keep
``secrets_json = NULL``; the nullable column is created by
``Base.metadata.create_all`` too, so a migration-built and a
``create_all``-built database agree. The deploy order in
``scripts/e2e-smoke.sh`` (``alembic upgrade head`` before ``up -d``)
keeps ``create_all`` from colliding.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0073"
down_revision: str | None = "0072"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "alert_channels", sa.Column("secrets_json", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("alert_channels", "secrets_json")
