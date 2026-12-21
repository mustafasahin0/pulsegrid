"""Web Push subscriptions (RFC 8291 / RFC 8292).

Additive only — one new table (``push_subscriptions``). A row is one
browser's Web Push subscription for one user in one organization; the
worker fans ``webpush`` alert-channel dispatches out to every live
subscription in the org. ``endpoint`` is globally UNIQUE (a push-service
endpoint belongs to exactly one browser registration). ``p256dh`` is a
public key stored plain; the shared ``auth`` secret is Fernet-encrypted
at rest in ``auth_encrypted`` (see ``app/core/channel_secrets.py``) and
is never returned by any read endpoint. Rows are pruned when the push
service answers 410/404, or deleted by the owning user.

``Base.metadata.create_all`` creates the identical table, so a
migration-built and a ``create_all``-built database agree; the deploy
order in ``scripts/e2e-smoke.sh`` (``alembic upgrade head`` before
``up -d``) keeps ``create_all`` from colliding.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0074"
down_revision: str | None = "0073"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "push_subscriptions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("endpoint", sa.Text(), nullable=False, unique=True),
        sa.Column("p256dh", sa.Text(), nullable=False),
        sa.Column("auth_encrypted", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    op.drop_table("push_subscriptions")
