"""V4.4: postmortems & public RSS feed

Adds the postmortems table — one blameless postmortem per incident with
summary / root-cause / impact text, a JSON action-items list, and a public
toggle whose first flip to true stamps ``published_at`` (drives the public
status page section and the RSS 2.0 feed at /status/{slug}/feed.xml).

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-07

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # "false" is the literal PostgreSQL prefers; "0" is what SQLite accepts
    # (the dialect-aware pattern from migrations 0002/0004/0007). A bare
    # sa.text("0") renders as an integer literal, which PostgreSQL rejects
    # for BOOLEAN columns.
    bool_default = (
        sa.text("false")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("0")
    )
    op.create_table(
        "postmortems",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "incident_id",
            sa.Integer(),
            sa.ForeignKey("incidents.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("root_cause", sa.Text(), nullable=True),
        sa.Column("impact", sa.Text(), nullable=True),
        sa.Column(
            "action_items_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'[]'"),
        ),
        sa.Column(
            "is_public", sa.Boolean(), nullable=False, server_default=bool_default
        ),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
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
        "ix_postmortems_org_id", "postmortems", ["org_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_postmortems_org_id", table_name="postmortems")
    op.drop_table("postmortems")
