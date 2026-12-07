"""V11.2: incident recurrence — fingerprints & clusters.

Adds a nullable, indexed ``fingerprint`` column to ``incidents`` and one
new table:

* ``incident_clusters`` — one row per (org, fingerprint): a recurring
  incident pattern. Every incident whose fingerprint matches (same
  monitor/heartbeat target + the same normalized title tokens — computed
  in the application, see ``app/core/recurrence.py``) increments
  ``occurrence_count`` and advances ``last_seen``; ``first_seen`` keeps
  the first sighting. ``fingerprint`` is unique per org
  (``uq_incident_clusters_org_fingerprint``) — that constraint is the
  upsert guard. Rows die with their org (CASCADE).

The ``incidents.fingerprint`` column is nullable: incidents created
before V11.2 (and the dev seed) simply carry no fingerprint and are
matched by title-token similarity alone. ``org_id`` is indexed like
every other org-scoped table. Strictly additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0038"
down_revision: str | None = "0037"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "incidents",
        sa.Column("fingerprint", sa.String(length=64), nullable=True),
    )
    op.create_index("ix_incidents_fingerprint", "incidents", ["fingerprint"])
    op.create_table(
        "incident_clusters",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("fingerprint", sa.String(length=64), nullable=False),
        # Title of the first occurrence — display label for the cluster.
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column(
            "occurrence_count",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("1"),
        ),
        sa.Column(
            "first_seen",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "last_seen",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint(
            "org_id", "fingerprint", name="uq_incident_clusters_org_fingerprint"
        ),
    )
    op.create_index(
        "ix_incident_clusters_org_id", "incident_clusters", ["org_id"]
    )


def downgrade() -> None:
    op.drop_index("ix_incident_clusters_org_id", table_name="incident_clusters")
    op.drop_table("incident_clusters")
    op.drop_index("ix_incidents_fingerprint", table_name="incidents")
    op.drop_column("incidents", "fingerprint")
