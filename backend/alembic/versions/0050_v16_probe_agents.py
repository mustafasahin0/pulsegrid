"""V16.1: probe agent registry.

Additive new table ``probe_agents`` mirroring the ``api_keys`` pattern:
only the SHA-256 hash of the ``pg_agent_...`` token is stored (raw
token shown once at creation); ``token_prefix`` is a non-secret
display hint. ``last_seen_at`` is stamped by agent-authenticated
requests; ``created_by_user_id`` is SET NULL so deleting a user
never deletes their agents.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0050"
down_revision: str | None = "0049"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # "true" is the literal PostgreSQL prefers; "1" is what SQLite accepts.
    bool_default = (
        sa.text("true")
        if op.get_bind().dialect.name == "postgresql"
        else sa.text("1")
    )
    op.create_table(
        "probe_agents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("token_prefix", sa.String(length=32), nullable=False),
        sa.Column("hashed_token", sa.String(length=64), nullable=False, unique=True),
        sa.Column(
            "is_active", sa.Boolean(), nullable=False, server_default=bool_default
        ),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_by_user_id",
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
    op.create_index("ix_probe_agents_org_id", "probe_agents", ["org_id"])
    op.create_index("ix_probe_agents_token_prefix", "probe_agents", ["token_prefix"])
    op.create_index("ix_probe_agents_hashed_token", "probe_agents", ["hashed_token"])


def downgrade() -> None:
    op.drop_index("ix_probe_agents_hashed_token", table_name="probe_agents")
    op.drop_index("ix_probe_agents_token_prefix", table_name="probe_agents")
    op.drop_index("ix_probe_agents_org_id", table_name="probe_agents")
    op.drop_table("probe_agents")
