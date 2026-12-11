"""Issue #93: the org plan/monitor limit gets a single source of truth.

``org_quotas`` shipped in 0032 with a ``plan_tier`` / ``max_monitors``
mirror of the billing-owned ``organizations.plan`` / ``organizations.
max_monitors`` columns — and the two diverged: registration creates orgs
as ``free`` / 3 monitors (the columns monitor creation and config import
enforce), while the mirror auto-provisioned as ``pro`` / 50, so the usage
summary advertised limits nothing enforced and ``PATCH /usage/quotas``
made the mirror tenant-writable (#61 had made plan/quota billing-owned).

The fix derives the summary's plan tier and monitors limit from the
Organization row directly and rejects both fields on PATCH, so the mirror
columns are now dead data: dropping them removes the divergent copy
instead of resyncing it. ``drop_column`` renders as plain ALTER TABLE on
PostgreSQL and as ALTER TABLE ... DROP COLUMN on SQLite (3.35+); the
tables here are small (one row per org).

Downgrade re-adds the columns with the historical 0032 defaults; any
values they held before the drop are not recoverable (nothing read them
after the fix, so no live data is lost going forward).
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0054"
down_revision: str | None = "0053"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_column("org_quotas", "plan_tier")
    op.drop_column("org_quotas", "max_monitors")


def downgrade() -> None:
    op.add_column(
        "org_quotas",
        sa.Column(
            "plan_tier", sa.String(length=20), nullable=False, server_default="pro"
        ),
    )
    op.add_column(
        "org_quotas",
        sa.Column("max_monitors", sa.Integer(), nullable=False, server_default="50"),
    )
