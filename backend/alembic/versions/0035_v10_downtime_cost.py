"""V10.3: downtime cost & business impact calculator.

Adds one table:

* ``service_cost_profiles`` — what an org's downtime costs, per profile.
  ``cost_per_minute_usd`` prices each minute of downtime,
  ``sla_penalty_per_hour_usd`` adds an SLA penalty per downtime hour
  (0 by default — no penalty unless configured), and
  ``affected_users_estimate`` records the blast radius. ``service_id``
  is optional: a profile linked to a service prices incidents on that
  service's monitors, while an org-wide profile (``service_id`` NULL)
  is the fallback for everything else. Deleting a service deletes its
  profiles (CASCADE — same convention as the other ``services.id`` FKs).

Defaults are dialect-aware where it matters: ``CURRENT_TIMESTAMP`` is
valid on both PostgreSQL and SQLite (the in-memory pytest DB), and the
numeric defaults (``100.0`` / ``0.0`` / ``0``) are plain literals, so
the migration runs cleanly on either. Strictly additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0035"
down_revision: str | None = "0034"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "service_cost_profiles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # NULL = org-wide profile (the fallback for incidents whose
        # monitors are not linked to a profiled service).
        sa.Column(
            "service_id",
            sa.Integer(),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column(
            "cost_per_minute_usd",
            sa.Float(),
            nullable=False,
            server_default="100.0",
        ),
        sa.Column(
            "sla_penalty_per_hour_usd",
            sa.Float(),
            nullable=False,
            server_default="0.0",
        ),
        sa.Column(
            "affected_users_estimate",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_service_cost_profiles_org_id", "service_cost_profiles", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_service_cost_profiles_org_id", table_name="service_cost_profiles")
    op.drop_table("service_cost_profiles")
