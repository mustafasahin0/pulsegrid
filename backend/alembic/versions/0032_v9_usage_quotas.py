"""V9.4: organization quotas & usage metering.

Adds one table:

* ``org_quotas`` — one row per org (``org_id`` is UNIQUE) holding the
  org's plan tier and its resource limits: ``max_monitors``,
  ``max_members``, ``max_webhooks``, ``max_status_subscribers``.
  ``GET /usage/summary`` auto-provisions the default row for an org the
  first time it is read, and reports live counts against these limits.

Defaults are dialect-aware where it matters: ``CURRENT_TIMESTAMP`` is
valid on both PostgreSQL and SQLite (the in-memory pytest DB). The
numeric/string defaults are plain literals, which render as quoted SQL
string literals on both dialects. Strictly additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0032"
down_revision: str | None = "0031"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "org_quotas",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        # One quotas row per org — the unique constraint doubles as the
        # lock that makes auto-provisioning race-safe.
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "plan_tier",
            sa.String(length=20),
            nullable=False,
            server_default="pro",
        ),
        sa.Column(
            "max_monitors",
            sa.Integer(),
            nullable=False,
            server_default="50",
        ),
        sa.Column(
            "max_members",
            sa.Integer(),
            nullable=False,
            server_default="20",
        ),
        sa.Column(
            "max_webhooks",
            sa.Integer(),
            nullable=False,
            server_default="25",
        ),
        sa.Column(
            "max_status_subscribers",
            sa.Integer(),
            nullable=False,
            server_default="500",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )


def downgrade() -> None:
    op.drop_table("org_quotas")
