"""V3.1: rich HTTP assertions and degraded latency thresholds

Adds to monitors:
- request_headers_json: custom request headers as a JSON object
- request_body: raw request body sent with the check
- json_path_assertion: dot-notation assertion (e.g. "status=ok", "data.healthy=true")
- degraded_threshold_ms: latency above this marks an otherwise-passing check "degraded"

Adds to check_results:
- assertion_error: why a JSON-path assertion failed (mismatch or invalid JSON)

The ``up``/``down``/``degraded`` states live in the plain-string
``monitors.last_status`` and ``check_results.status`` columns, so the new
"degraded" value needs no DDL — only a comment.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "monitors", sa.Column("request_headers_json", sa.Text(), nullable=True)
    )
    op.add_column("monitors", sa.Column("request_body", sa.Text(), nullable=True))
    op.add_column(
        "monitors",
        sa.Column("json_path_assertion", sa.String(length=255), nullable=True),
    )
    op.add_column(
        "monitors", sa.Column("degraded_threshold_ms", sa.Integer(), nullable=True)
    )
    op.add_column(
        "check_results",
        sa.Column("assertion_error", sa.String(length=500), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("check_results", "assertion_error")
    op.drop_column("monitors", "degraded_threshold_ms")
    op.drop_column("monitors", "json_path_assertion")
    op.drop_column("monitors", "request_body")
    op.drop_column("monitors", "request_headers_json")
