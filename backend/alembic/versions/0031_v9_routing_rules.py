"""V9.3: notification routing rules & route simulator.

Adds one table:

* ``routing_rules`` — an org's ordered notification-routing table. Each
  rule names a destination (``target_channel`` plus the channel-specific
  ``target_config_json`` object) and an optional match filter:
  ``match_severity`` (NULL matches any severity) and ``match_tag`` (NULL
  matches regardless of tags). Active rules fire in ``priority``
  ascending order, which is what
  ``POST /routing-rules/simulate`` evaluates a candidate alert payload
  (``{severity, tags}``) against.

Defaults are dialect-aware where it matters: ``CURRENT_TIMESTAMP`` is
valid on both PostgreSQL and SQLite (the in-memory pytest DB), the
boolean default is ``true`` on PostgreSQL and ``1`` on SQLite, and the
JSON default is an explicit SQL string literal so both dialects see the
same ``'{}'``. Numeric/string defaults are plain literals. Strictly
additive.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0031"
down_revision: str | None = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # SQLite stores booleans as integers; PostgreSQL accepts the literal.
    bool_default = (
        sa.text("true")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("1")
    )

    op.create_table(
        "routing_rules",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        # Lower fires first; ties break on id ascending.
        sa.Column(
            "priority",
            sa.Integer(),
            nullable=False,
            server_default="100",
        ),
        # NULL matches any severity; otherwise it must equal the payload's.
        sa.Column("match_severity", sa.String(length=20), nullable=True),
        # NULL matches any tag set; otherwise it must be one of the tags.
        sa.Column("match_tag", sa.String(length=120), nullable=True),
        # email | slack | webhook | ... (channel the rule routes to).
        sa.Column(
            "target_channel",
            sa.String(length=40),
            nullable=False,
            server_default="email",
        ),
        # Channel-specific config as a JSON object, e.g.
        # {"emails": [...]} for email or {"webhook_url": ...} for a hook.
        sa.Column(
            "target_config_json",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'{}'"),
        ),
        sa.Column(
            "is_active",
            sa.Boolean(),
            nullable=False,
            server_default=bool_default,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index("ix_routing_rules_org_id", "routing_rules", ["org_id"])


def downgrade() -> None:
    op.drop_index("ix_routing_rules_org_id", table_name="routing_rules")
    op.drop_table("routing_rules")
