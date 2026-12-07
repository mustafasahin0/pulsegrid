"""V6.4: custom dashboards & shareable views

Adds custom_dashboards — user-built dashboard definitions: a name and
optional description, an ordered ``widgets_json`` array of widget specs
(default '[]'), an ``is_public`` flag plus a unique ``share_token`` that
together expose a read-only public view, and the creating user reference.

The ``is_public`` server default is dialect-aware ("false" on PostgreSQL,
"0" on SQLite — the pattern from migrations 0002/0004/0007/0013/0017).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-07

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0020"
down_revision: str | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # "false" is the literal PostgreSQL prefers; "0" is what SQLite accepts
    # (the dialect-aware pattern from migrations 0002/0004/0007/0013/0017).
    bool_default = (
        sa.text("false")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("0")
    )
    op.create_table(
        "custom_dashboards",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "widgets_json", sa.Text(), nullable=False, server_default="[]"
        ),
        sa.Column(
            "is_public",
            sa.Boolean(),
            nullable=False,
            server_default=bool_default,
        ),
        # Read-only share handle — unique so the public endpoint can resolve
        # a dashboard from the token alone.
        sa.Column("share_token", sa.String(length=64), nullable=False),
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_custom_dashboards_org_id", "custom_dashboards", ["org_id"]
    )
    op.create_index(
        "ix_custom_dashboards_share_token",
        "custom_dashboards",
        ["share_token"],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_custom_dashboards_share_token", table_name="custom_dashboards"
    )
    op.drop_index("ix_custom_dashboards_org_id", table_name="custom_dashboards")
    op.drop_table("custom_dashboards")
