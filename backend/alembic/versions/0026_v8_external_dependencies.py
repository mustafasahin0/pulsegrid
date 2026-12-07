"""V8.2: external dependencies & third-party status tracking.

Adds two tables:

* ``external_dependencies`` — a third-party provider the org tracks
  (AWS, Cloudflare, Stripe, GitHub, custom …): the provider name, an
  optional public status URL, the current status, when it was last
  checked and an optional note.
* ``external_dependency_events`` — one row per status transition, so a
  dependency keeps an auditable history of its status changes.

Strictly additive; safe on both PostgreSQL and SQLite.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0026"
down_revision: str | None = "0025"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "external_dependencies",
        sa.Column(
            "id", sa.Integer(), primary_key=True, autoincrement=True
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        # custom (only provider implemented as a default in V8.2).
        sa.Column(
            "provider", sa.String(length=30), nullable=False, server_default="custom"
        ),
        # Public status page URL, if any.
        sa.Column("status_url", sa.String(length=500), nullable=True),
        # operational | degraded | outage | maintenance
        sa.Column(
            "current_status",
            sa.String(length=20),
            nullable=False,
            server_default="operational",
        ),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_note", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_external_dependencies_org_id", "external_dependencies", ["org_id"]
    )

    op.create_table(
        "external_dependency_events",
        sa.Column(
            "id", sa.Integer(), primary_key=True, autoincrement=True
        ),
        sa.Column(
            "dependency_id",
            sa.Integer(),
            sa.ForeignKey("external_dependencies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("previous_status", sa.String(length=20), nullable=False),
        sa.Column("new_status", sa.String(length=20), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_external_dependency_events_dependency_id",
        "external_dependency_events",
        ["dependency_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_external_dependency_events_dependency_id",
        table_name="external_dependency_events",
    )
    op.drop_table("external_dependency_events")
    op.drop_index("ix_external_dependencies_org_id", table_name="external_dependencies")
    op.drop_table("external_dependencies")
