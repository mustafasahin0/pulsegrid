"""V7.2: service catalog & dependency graph

Three strictly additive tables:

* ``services`` — org-scoped catalog entries for logical services: name +
  unique-per-org slug, a ``tier`` (``tier1``/``tier2``/``tier3``, default
  ``tier2``), optional owner email / repo URL / description.
* ``service_monitors`` — link table between a service and the monitors
  that watch it (a service's health is computed from these).
* ``service_dependencies`` — directed edges ``service_id`` depends on
  ``depends_on_service_id`` with a ``relationship_type`` (``hard``/
  ``soft``, default ``hard``); the graph endpoint walks these to compute
  impact. Cycles are prevented at the API layer.

All defaults are plain strings, so the migration applies identically on
PostgreSQL and SQLite — no dialect-aware branch needed (unlike the
boolean-default migrations 0002–0021).
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "services",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("slug", sa.String(length=120), nullable=False),
        # tier1 | tier2 | tier3 — plain string column, portable across dialects.
        sa.Column(
            "tier", sa.String(length=20), nullable=False, server_default="tier2"
        ),
        sa.Column("owner_email", sa.String(length=255), nullable=True),
        sa.Column("repo_url", sa.String(length=2048), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_services_org_id", "services", ["org_id"])

    op.create_table(
        "service_monitors",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "service_id",
            sa.Integer(),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "monitor_id",
            sa.Integer(),
            sa.ForeignKey("monitors.id", ondelete="CASCADE"),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_service_monitors_service_id", "service_monitors", ["service_id"]
    )
    op.create_index(
        "ix_service_monitors_monitor_id", "service_monitors", ["monitor_id"]
    )

    op.create_table(
        "service_dependencies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "service_id",
            sa.Integer(),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "depends_on_service_id",
            sa.Integer(),
            sa.ForeignKey("services.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # hard | soft — whether a failure of the target propagates firmly.
        sa.Column(
            "relationship_type",
            sa.String(length=20),
            nullable=False,
            server_default="hard",
        ),
    )
    op.create_index(
        "ix_service_dependencies_org_id", "service_dependencies", ["org_id"]
    )
    op.create_index(
        "ix_service_dependencies_service_id", "service_dependencies", ["service_id"]
    )
    op.create_index(
        "ix_service_dependencies_depends_on_service_id",
        "service_dependencies",
        ["depends_on_service_id"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_service_dependencies_depends_on_service_id",
        table_name="service_dependencies",
    )
    op.drop_index("ix_service_dependencies_service_id", table_name="service_dependencies")
    op.drop_index("ix_service_dependencies_org_id", table_name="service_dependencies")
    op.drop_table("service_dependencies")
    op.drop_index("ix_service_monitors_monitor_id", table_name="service_monitors")
    op.drop_index("ix_service_monitors_service_id", table_name="service_monitors")
    op.drop_table("service_monitors")
    op.drop_index("ix_services_org_id", table_name="services")
    op.drop_table("services")
