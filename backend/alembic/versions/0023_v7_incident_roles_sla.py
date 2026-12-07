"""V7.3: incident roles & SLA policies

Two strictly additive tables:

* ``incident_roles`` — assigns an org member a role (``commander`` /
  ``comms`` / ``scribe`` / ``responder``) on an incident. One row per
  (incident, role); the same user may hold several roles. Rows die with
  their incident.
* ``sla_policies`` — org-scoped response-time targets per severity:
  ``ack_target_minutes`` (default 15) and ``resolve_target_minutes``
  (default 120). The metrics endpoint joins these against incident
  timestamps to compute the SLA compliance rate by severity.

All defaults are plain strings/integer literals, so the migration applies
identically on PostgreSQL and SQLite — no dialect-aware branch needed
(unlike the boolean-default migrations 0002–0021).
"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0023"
down_revision: str | None = "0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "incident_roles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "incident_id",
            sa.Integer(),
            sa.ForeignKey("incidents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # commander | comms | scribe | responder — plain string column,
        # portable across dialects.
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_incident_roles_incident_id", "incident_roles", ["incident_id"]
    )
    op.create_index("ix_incident_roles_user_id", "incident_roles", ["user_id"])

    op.create_table(
        "sla_policies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # critical | major | minor — one policy per severity per org
        # (enforced at the API layer).
        sa.Column("severity", sa.String(length=20), nullable=False),
        sa.Column(
            "ack_target_minutes",
            sa.Integer(),
            nullable=False,
            server_default="15",
        ),
        sa.Column(
            "resolve_target_minutes",
            sa.Integer(),
            nullable=False,
            server_default="120",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_sla_policies_org_id", "sla_policies", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_sla_policies_org_id", table_name="sla_policies")
    op.drop_table("sla_policies")
    op.drop_index("ix_incident_roles_user_id", table_name="incident_roles")
    op.drop_index("ix_incident_roles_incident_id", table_name="incident_roles")
    op.drop_table("incident_roles")
