"""Billing subscriptions (Stripe, Phase 1).

Additive only — two new tables. ``org_billing`` is the one-row-per-org
Stripe linkage (customer / subscription / status / last-applied plan)
written by the webhook state machine in ``app.core.billing``;
``stripe_webhook_events`` is the idempotency ledger keyed by the UNIQUE
Stripe event id. No columns are added to ``Organization`` — the
billing-owned ``plan`` / ``max_monitors`` mirror stays a single write
path — and no secrets or raw event payloads are stored.

``Base.metadata.create_all`` creates the identical tables, so a
migration-built and a ``create_all``-built database agree; the deploy
order in ``scripts/e2e-smoke.sh`` (``alembic upgrade head`` before
``up -d``) keeps ``create_all`` from colliding.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0075"
down_revision: str | None = "0074"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "org_billing",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
            index=True,
        ),
        sa.Column(
            "stripe_customer_id", sa.String(64), nullable=True, unique=True, index=True
        ),
        sa.Column(
            "stripe_subscription_id",
            sa.String(64),
            nullable=True,
            unique=True,
            index=True,
        ),
        sa.Column("status", sa.String(30), nullable=True),
        sa.Column("price_id", sa.String(64), nullable=True),
        sa.Column("plan_tier", sa.String(20), nullable=True),
        sa.Column("current_period_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("trial_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "cancel_at_period_end",
            sa.Boolean(),
            nullable=False,
            default=False,
            server_default="0",
        ),
        sa.Column("seat_limit", sa.Integer(), nullable=True),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("last_event_created", sa.Integer(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            onupdate=sa.func.now(),
            nullable=True,
        ),
    )
    op.create_table(
        "stripe_webhook_events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "stripe_event_id", sa.String(64), nullable=False, unique=True, index=True
        ),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=True,
            index=True,
        ),
        sa.Column(
            "processed_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("stripe_webhook_events")
    op.drop_table("org_billing")
