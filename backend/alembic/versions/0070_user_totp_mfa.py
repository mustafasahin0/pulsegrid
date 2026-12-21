"""TOTP MFA: per-user TOTP secrets, backup-code digests, login challenges.

Additive only — three new tables, no changes to existing tables, so the
deploy order in ``scripts/e2e-smoke.sh`` (``alembic upgrade head`` before
``up -d``) keeps ``Base.metadata.create_all`` from colliding. Index names
mirror the ORM ``index=True`` declarations (``ix_<table>_<column>``) so a
migration-built and a ``create_all``-built database agree.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0070"
down_revision: str | None = "0069"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "user_totp_secrets",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("secret_encrypted", sa.Text(), nullable=False),
        sa.Column("confirmed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_verified_step", sa.BigInteger(), nullable=True),
        sa.Column(
            "failed_attempts",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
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
        sa.UniqueConstraint(
            "user_id", name="uq_user_totp_secrets_user"
        ),
    )
    op.create_index(
        "ix_user_totp_secrets_user_id",
        "user_totp_secrets",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "user_mfa_backup_codes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("code_hash", sa.String(length=64), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint(
            "user_id", "code_hash", name="uq_mfa_backup_codes_user_hash"
        ),
    )
    op.create_index(
        "ix_user_mfa_backup_codes_user_id",
        "user_mfa_backup_codes",
        ["user_id"],
        unique=False,
    )

    op.create_table(
        "mfa_login_challenges",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("jti", sa.String(length=36), nullable=False),
        sa.Column(
            "expires_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "failed_attempts",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint(
            "jti", name="uq_mfa_login_challenges_jti"
        ),
    )
    op.create_index(
        "ix_mfa_login_challenges_user_id",
        "mfa_login_challenges",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_mfa_login_challenges_expires_at",
        "mfa_login_challenges",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_mfa_login_challenges_expires_at", table_name="mfa_login_challenges"
    )
    op.drop_index(
        "ix_mfa_login_challenges_user_id", table_name="mfa_login_challenges"
    )
    op.drop_table("mfa_login_challenges")
    op.drop_index(
        "ix_user_mfa_backup_codes_user_id", table_name="user_mfa_backup_codes"
    )
    op.drop_table("user_mfa_backup_codes")
    op.drop_index(
        "ix_user_totp_secrets_user_id", table_name="user_totp_secrets"
    )
    op.drop_table("user_totp_secrets")
