"""Issue #116: refresh tokens become single-use with server-side rotation state.

Additive new table ``refresh_tokens``: one row per issued refresh token, keyed
by the JWT's ``jti``, carrying the rotation chain (``family_id``) and the
``consumed_at`` / ``revoked_at`` state that ``POST /auth/refresh`` needs to
spend a token exactly once and to revoke a whole replayed lineage.

The token string itself is never stored — only its ``jti`` — so a database
read cannot hand out a replayable credential.

No existing table or column changes and no backfill: refresh tokens minted
before this migration carry no ``jti`` and so have no row here, which makes
them unspendable. That is the intended fail-closed cost of the fix — every
currently signed-in session re-authenticates once after deploy, replacing the
previous behaviour where such a token stayed replayable for its full 7-day
window and could not be revoked short of rotating ``SECRET_KEY``.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0056"
down_revision: str | None = "0055"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "refresh_tokens",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("jti", sa.String(length=36), nullable=False),
        sa.Column("family_id", sa.String(length=36), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        # Mirrors the model's UniqueConstraint name so create_all and the
        # migration agree on the constraint this table depends on.
        sa.UniqueConstraint("jti", name="uq_refresh_tokens_jti"),
    )
    op.create_index("ix_refresh_tokens_user_id", "refresh_tokens", ["user_id"])
    op.create_index("ix_refresh_tokens_expires_at", "refresh_tokens", ["expires_at"])
    op.create_index("ix_refresh_tokens_family_id", "refresh_tokens", ["family_id"])


def downgrade() -> None:
    op.drop_index("ix_refresh_tokens_family_id", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_expires_at", table_name="refresh_tokens")
    op.drop_index("ix_refresh_tokens_user_id", table_name="refresh_tokens")
    op.drop_table("refresh_tokens")
