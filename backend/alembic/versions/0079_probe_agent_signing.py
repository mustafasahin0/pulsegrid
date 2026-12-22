"""Signed probe agents: HMAC signing keys, one-time enrollment, nonces.

Additive only — new nullable columns (plus ``auth_mode`` with a
``"legacy"`` server default) on ``probe_agents`` and a new
``probe_agent_nonces`` table for replay protection. Pre-existing
agents read as ``auth_mode="legacy"``; ``Base.metadata.create_all``
creates the identical columns and table, so a migration-built and a
``create_all``-built database agree. The deploy order in
``scripts/e2e-smoke.sh`` (``alembic upgrade head`` before ``up -d``)
keeps ``create_all`` from colliding.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0079"
down_revision: str | None = "0078"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("probe_agents") as batch:
        batch.add_column(
            sa.Column(
                "auth_mode",
                sa.String(length=16),
                server_default="legacy",
                nullable=False,
            )
        )
        batch.add_column(
            sa.Column("key_id", sa.String(length=32), nullable=True)
        )
        batch.create_index("ix_probe_agents_key_id", ["key_id"], unique=False)
        batch.add_column(
            sa.Column("signing_secret_encrypted", sa.Text(), nullable=True)
        )
        batch.add_column(
            sa.Column("signing_secret_prefix", sa.String(length=16), nullable=True)
        )
        batch.add_column(
            sa.Column("previous_key_id", sa.String(length=32), nullable=True)
        )
        batch.add_column(
            sa.Column(
                "previous_signing_secret_encrypted", sa.Text(), nullable=True
            )
        )
        batch.add_column(
            sa.Column(
                "previous_key_expires_at", sa.DateTime(timezone=True), nullable=True
            )
        )
        batch.add_column(
            sa.Column("enrollment_token_hash", sa.String(length=64), nullable=True)
        )
        batch.create_index(
            "ix_probe_agents_enrollment_token_hash",
            ["enrollment_token_hash"],
            unique=True,
        )
        batch.add_column(
            sa.Column(
                "enrollment_expires_at", sa.DateTime(timezone=True), nullable=True
            )
        )
        batch.add_column(
            sa.Column(
                "enrollment_used_at", sa.DateTime(timezone=True), nullable=True
            )
        )

    op.create_table(
        "probe_agent_nonces",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("agent_id", sa.Integer(), nullable=False),
        sa.Column("nonce_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(
            ["agent_id"], ["probe_agents.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "agent_id", "nonce_hash", name="uq_probe_agent_nonce_agent_hash"
        ),
    )
    op.create_index(
        "ix_probe_agent_nonces_agent_id", "probe_agent_nonces", ["agent_id"]
    )
    op.create_index(
        "ix_probe_agent_nonces_agent_expires",
        "probe_agent_nonces",
        ["agent_id", "expires_at"],
    )


def downgrade() -> None:
    op.drop_index(
        "ix_probe_agent_nonces_agent_expires", table_name="probe_agent_nonces"
    )
    op.drop_index("ix_probe_agent_nonces_agent_id", table_name="probe_agent_nonces")
    op.drop_table("probe_agent_nonces")
    with op.batch_alter_table("probe_agents") as batch:
        batch.drop_column("enrollment_used_at")
        batch.drop_column("enrollment_expires_at")
        batch.drop_index("ix_probe_agents_enrollment_token_hash")
        batch.drop_column("enrollment_token_hash")
        batch.drop_column("previous_key_expires_at")
        batch.drop_column("previous_signing_secret_encrypted")
        batch.drop_column("previous_key_id")
        batch.drop_column("signing_secret_prefix")
        batch.drop_column("signing_secret_encrypted")
        batch.drop_index("ix_probe_agents_key_id")
        batch.drop_column("key_id")
        batch.drop_column("auth_mode")
