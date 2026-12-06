"""V2.2: monitor protocols (http/tcp) and SSL certificate expiry tracking

Adds Monitor.monitor_type ('http' | 'tcp'), Monitor.ssl_expiry_warn_days
(the per-monitor warning threshold) and CheckResult.ssl_expiry_days (days
until the peer TLS certificate expires, recorded by https checks).

Existing monitors backfill to monitor_type 'http' and a 14-day warning
threshold via server defaults, matching the new model defaults.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "monitors",
        sa.Column(
            "monitor_type",
            sa.String(length=8),
            nullable=False,
            server_default="http",
        ),
    )
    op.add_column(
        "monitors",
        sa.Column(
            "ssl_expiry_warn_days", sa.Integer(), nullable=True, server_default="14"
        ),
    )
    op.add_column(
        "check_results",
        sa.Column("ssl_expiry_days", sa.Integer(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("check_results", "ssl_expiry_days")
    op.drop_column("monitors", "ssl_expiry_warn_days")
    op.drop_column("monitors", "monitor_type")
