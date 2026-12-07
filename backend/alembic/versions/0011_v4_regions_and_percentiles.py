"""V4.3: multi-region probes & latency percentiles

Adds monitors.regions_json (JSON list of probe regions, default ["us-east"]),
monitors.failure_threshold (consecutive failed checks required before an
incident opens, default 1), and check_results.region (which region produced
the check, default "us-east").

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # SQLite-compatible ALTERs: region probing config on monitors and the
    # per-result region tag on check_results.
    with op.batch_alter_table("monitors") as batch_op:
        batch_op.add_column(
            sa.Column(
                "regions_json",
                sa.Text(),
                nullable=True,
                server_default='["us-east"]',
            )
        )
        batch_op.add_column(
            sa.Column(
                "failure_threshold",
                sa.Integer(),
                nullable=False,
                server_default="1",
            )
        )

    with op.batch_alter_table("check_results") as batch_op:
        batch_op.add_column(
            sa.Column(
                "region",
                sa.String(length=20),
                nullable=False,
                server_default="us-east",
            )
        )


def downgrade() -> None:
    with op.batch_alter_table("check_results") as batch_op:
        batch_op.drop_column("region")

    with op.batch_alter_table("monitors") as batch_op:
        batch_op.drop_column("failure_threshold")
        batch_op.drop_column("regions_json")
