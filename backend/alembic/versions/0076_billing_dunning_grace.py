"""Billing dunning / grace periods (Phase 3).

Additive only — three nullable columns on ``org_billing``:
``grace_until`` (dunning deadline, first-failure-wins), and the
one-time reminder stamps ``grace_reminder_sent_at`` /
``trial_reminder_sent_at``. Pre-existing rows get NULL, which the
worker sweep treats as "no grace episode yet" (backfill fallback).

``Base.metadata.create_all`` creates the identical columns, so a
migration-built and a ``create_all``-built database agree; the deploy
order in ``scripts/e2e-smoke.sh`` (``alembic upgrade head`` before
``up -d``) keeps ``create_all`` from colliding.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0076"
down_revision: str | None = "0075"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "org_billing",
        sa.Column(
            "grace_until", sa.DateTime(timezone=True), nullable=True, index=True
        ),
    )
    op.add_column(
        "org_billing",
        sa.Column(
            "grace_reminder_sent_at", sa.DateTime(timezone=True), nullable=True
        ),
    )
    op.add_column(
        "org_billing",
        sa.Column(
            "trial_reminder_sent_at", sa.DateTime(timezone=True), nullable=True
        ),
    )


def downgrade() -> None:
    op.drop_column("org_billing", "trial_reminder_sent_at")
    op.drop_column("org_billing", "grace_reminder_sent_at")
    op.drop_column("org_billing", "grace_until")
