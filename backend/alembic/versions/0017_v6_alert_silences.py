"""V6.1: alert silences & notification suppression

Adds alert_silences — time-bounded silences that suppress incident alert
dispatch (alert channels + status-page subscribers) while active. A NULL
monitor_id is org-wide scope; a set monitor_id scopes to one monitor. A
NULL match_severity covers every severity. ``suppressed_count`` tallies
the alerts dropped by each silence.

Revision ID: 0017
Revises: 0016
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # "true" is the literal PostgreSQL prefers; "1" is what SQLite accepts
    # (the dialect-aware pattern from migrations 0002/0004/0007/0013).
    bool_default = (
        sa.text("true")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("1")
    )
    op.create_table(
        "alert_silences",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        # NULL = org-wide scope (every monitor); set = that monitor only.
        sa.Column(
            "monitor_id",
            sa.Integer(),
            sa.ForeignKey("monitors.id", ondelete="CASCADE"),
            nullable=True,
        ),
        # NULL = any severity; otherwise one of critical | major | minor.
        sa.Column("match_severity", sa.String(length=20), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column(
            "starts_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=bool_default,
        ),
        sa.Column(
            "suppressed_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "created_by_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_alert_silences_org_id", "alert_silences", ["org_id"])
    op.create_index(
        "ix_alert_silences_monitor_id", "alert_silences", ["monitor_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_alert_silences_monitor_id", table_name="alert_silences")
    op.drop_index("ix_alert_silences_org_id", table_name="alert_silences")
    op.drop_table("alert_silences")
