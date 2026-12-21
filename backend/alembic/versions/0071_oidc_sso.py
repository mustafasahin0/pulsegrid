"""OIDC SSO: per-org providers, linked identities, login flows, pending links.

Additive only — four new tables, no changes to existing tables, so the
deploy order in ``scripts/e2e-smoke.sh`` (``alembic upgrade head`` before
``up -d``) keeps ``Base.metadata.create_all`` from colliding. Index names
mirror the ORM ``index=True`` declarations (``ix_<table>_<column>``) so a
migration-built and a ``create_all``-built database agree.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0071"
down_revision: str | None = "0070"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "oidc_providers",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("slug", sa.String(length=64), nullable=False),
        sa.Column("display_name", sa.String(length=120), nullable=False),
        sa.Column("issuer_url", sa.String(length=2048), nullable=False),
        sa.Column("client_id", sa.String(length=255), nullable=False),
        sa.Column("client_secret_encrypted", sa.Text(), nullable=False),
        sa.Column(
            "enabled", sa.Boolean(), nullable=False, server_default="1"
        ),
        sa.Column(
            "scopes",
            sa.String(length=255),
            nullable=False,
            server_default="openid email profile",
        ),
        sa.Column(
            "discovery_verified_at",
            sa.DateTime(timezone=True),
            nullable=True,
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
            "org_id", "slug", name="uq_oidc_providers_org_slug"
        ),
    )
    op.create_index(
        "ix_oidc_providers_org_id", "oidc_providers", ["org_id"], unique=False
    )
    op.create_index(
        "ix_oidc_providers_slug", "oidc_providers", ["slug"], unique=False
    )

    op.create_table(
        "user_oidc_identities",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "provider_id",
            sa.Integer(),
            sa.ForeignKey("oidc_providers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("issuer", sa.String(length=2048), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("email_at_link", sa.String(length=255), nullable=True),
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
            "provider_id", "subject", name="uq_oidc_identities_provider_subject"
        ),
        sa.UniqueConstraint(
            "user_id", "provider_id", name="uq_oidc_identities_user_provider"
        ),
    )
    op.create_index(
        "ix_user_oidc_identities_user_id",
        "user_oidc_identities",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_user_oidc_identities_provider_id",
        "user_oidc_identities",
        ["provider_id"],
        unique=False,
    )

    op.create_table(
        "oidc_login_flows",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "provider_id",
            sa.Integer(),
            sa.ForeignKey("oidc_providers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "purpose", sa.String(length=16), nullable=False, server_default="login"
        ),
        sa.Column("state_hash", sa.String(length=64), nullable=False),
        sa.Column("code_verifier_encrypted", sa.Text(), nullable=False),
        sa.Column("nonce_hash", sa.String(length=64), nullable=False),
        sa.Column(
            "expires_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.Column(
            "consumed_at", sa.DateTime(timezone=True), nullable=True
        ),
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
            "state_hash", name="uq_oidc_login_flows_state_hash"
        ),
    )
    op.create_index(
        "ix_oidc_login_flows_provider_id",
        "oidc_login_flows",
        ["provider_id"],
        unique=False,
    )
    op.create_index(
        "ix_oidc_login_flows_expires_at",
        "oidc_login_flows",
        ["expires_at"],
        unique=False,
    )

    op.create_table(
        "oidc_pending_links",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "provider_id",
            sa.Integer(),
            sa.ForeignKey("oidc_providers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("subject", sa.String(length=255), nullable=False),
        sa.Column("issuer", sa.String(length=2048), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("full_name", sa.String(length=120), nullable=False, server_default=""),
        sa.Column(
            "expires_at", sa.DateTime(timezone=True), nullable=False
        ),
        sa.Column(
            "consumed_at", sa.DateTime(timezone=True), nullable=True
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.UniqueConstraint(
            "token_hash", name="uq_oidc_pending_links_token_hash"
        ),
    )
    op.create_index(
        "ix_oidc_pending_links_provider_id",
        "oidc_pending_links",
        ["provider_id"],
        unique=False,
    )
    op.create_index(
        "ix_oidc_pending_links_expires_at",
        "oidc_pending_links",
        ["expires_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index(
        "ix_oidc_pending_links_expires_at", table_name="oidc_pending_links"
    )
    op.drop_index(
        "ix_oidc_pending_links_provider_id", table_name="oidc_pending_links"
    )
    op.drop_table("oidc_pending_links")
    op.drop_index(
        "ix_oidc_login_flows_expires_at", table_name="oidc_login_flows"
    )
    op.drop_index(
        "ix_oidc_login_flows_provider_id", table_name="oidc_login_flows"
    )
    op.drop_table("oidc_login_flows")
    op.drop_index(
        "ix_user_oidc_identities_provider_id",
        table_name="user_oidc_identities",
    )
    op.drop_index(
        "ix_user_oidc_identities_user_id", table_name="user_oidc_identities"
    )
    op.drop_table("user_oidc_identities")
    op.drop_index("ix_oidc_providers_slug", table_name="oidc_providers")
    op.drop_index("ix_oidc_providers_org_id", table_name="oidc_providers")
    op.drop_table("oidc_providers")
