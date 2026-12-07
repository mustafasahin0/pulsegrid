"""V3.3: public status page v2 — subscribers, branding & badge embed

Adds the status_subscribers table (public email subscriptions per status
page, with a unique unsubscribe token) and branding columns on
organizations (brand_color / logo_url / announcement_banner) that the
public status page and the SVG uptime badge render.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-06

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # "true" is the literal PostgreSQL prefers; "1" is what SQLite accepts
    # (matching the dialect-aware pattern used in migrations 0002/0004). A
    # bare sa.text("1") renders as an integer literal, which PostgreSQL
    # rejects for BOOLEAN columns.
    bool_default = (
        sa.text("true")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("1")
    )
    op.create_table(
        "status_subscribers",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column(
            "unsubscribe_token", sa.String(length=64), nullable=False, unique=True
        ),
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=bool_default
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_status_subscribers_org_id", "status_subscribers", ["org_id"]
    )
    op.create_index(
        "ix_status_subscribers_email", "status_subscribers", ["email"]
    )

    op.add_column(
        "organizations",
        sa.Column(
            "brand_color",
            sa.String(length=32),
            nullable=True,
            server_default="#10b981",
        ),
    )
    op.add_column(
        "organizations",
        sa.Column("logo_url", sa.String(length=2048), nullable=True),
    )
    op.add_column(
        "organizations",
        sa.Column("announcement_banner", sa.String(length=280), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("organizations", "announcement_banner")
    op.drop_column("organizations", "logo_url")
    op.drop_column("organizations", "brand_color")
    op.drop_index("ix_status_subscribers_email", table_name="status_subscribers")
    op.drop_index("ix_status_subscribers_org_id", table_name="status_subscribers")
    op.drop_table("status_subscribers")
