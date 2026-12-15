"""Agentic incident triage & investigation (V17): three new tables.

Adds the persistence layer for the human-in-the-loop triage agent
(``app/core/agent_triage.py`` + ``app/api/v1/agent_triage.py``):

* ``agent_investigations`` — one bounded triage run per incident, carrying
  the synthesized summary, root-cause hypothesis, confidence score, the
  synthesizer ``provider`` (``deterministic`` | ``llm``) and a sanitized
  ``fallback_reason`` for an LLM run that degraded to the heuristic engine;
* ``agent_investigation_steps`` — the per-tool-step audit trace (tool name,
  status, summary, bounded **redacted** evidence JSON, duration);
* ``agent_proposed_actions`` — the proposals an ``owner``/``admin`` approves
  or rejects. The agent writes only here; it never mutates production state
  itself, so this table is the human-in-the-loop boundary.

**Additive only.** Three new tables, no column changed, dropped or renamed
on any existing table, so the migration is safe to apply at any point in the
release and leaves every pre-existing row untouched. ``downgrade()`` drops
the three tables in reverse dependency order; the data they hold (investigation
traces and their proposals) is agent-generated and is not referenced by any
foreign key from a pre-existing table, so nothing is orphaned either way.

**No ``create_all`` collision risk beyond the usual ordering rule.** These are
new tables, so the backend's startup ``Base.metadata.create_all`` would create
them itself on an empty database — the collision this migration exists to
prevent is the *reverse* one: containers starting before
``alembic upgrade head`` creates the tables first and the migration then fails
with ``DuplicateTableError``. The safe deploy order in ``CLAUDE.md`` /
``Makefile`` (build -> ``alembic upgrade head`` -> ``up -d`` -> restart nginx)
and ``scripts/e2e-smoke.sh`` both run the migration before any container
starts, which is what keeps the two paths from meeting.

**Index naming mirrors ``create_all``.** Every ``index=True`` column in the
models gets an explicitly created ``ix_<table>_<column>`` index here, and the
``AgentInvestigation`` composite index is created under the same name the
model declares (``ix_agent_investigations_org_incident``), so a database
built by this migration and one built by ``create_all`` agree on index names
and a later ``create_all`` cannot add a duplicate under a different name.

The composite index backs the dashboard's primary access path — "this
incident's investigations, newest first, within one org" — covering the
``org_id`` + ``incident_id`` filter and the ``created_at`` ordering in one
scan instead of filtering and then sorting.
"""

import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0068"
down_revision: str | None = "0067"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "agent_investigations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "incident_id",
            sa.Integer(),
            sa.ForeignKey("incidents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # NULL for API-key principals (the synthetic key user has no id,
        # issue #64) — same attribution rule as AuditLog.actor_user_id.
        sa.Column(
            "triggered_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="completed",
        ),  # running | completed | failed
        sa.Column(
            "provider",
            sa.String(length=32),
            nullable=False,
            server_default="deterministic",
        ),  # deterministic | llm
        sa.Column("model_name", sa.String(length=128), nullable=True),
        # Sanitized fallback explanation only: never the API key, never a
        # raw exception string that could embed the configured destination.
        sa.Column("fallback_reason", sa.String(length=255), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "root_cause_hypothesis", sa.Text(), nullable=False, server_default=""
        ),
        sa.Column(
            "confidence_score",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_agent_investigations_org_id", "agent_investigations", ["org_id"]
    )
    op.create_index(
        "ix_agent_investigations_incident_id",
        "agent_investigations",
        ["incident_id"],
    )
    op.create_index(
        "ix_agent_investigations_org_incident",
        "agent_investigations",
        ["org_id", "incident_id", "created_at"],
    )

    op.create_table(
        "agent_investigation_steps",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "investigation_id",
            sa.Integer(),
            sa.ForeignKey("agent_investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        # Denormalised from the parent so a step is org-scopable in one
        # predicate, without joining (and so a guessed investigation id can
        # never read another org's trace).
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("step_order", sa.Integer(), nullable=False),
        sa.Column("tool_name", sa.String(length=64), nullable=False),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="completed",
        ),  # completed | skipped | failed
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        # Bounded, redacted JSON. '{}' when the step produced no evidence.
        sa.Column(
            "evidence_json", sa.Text(), nullable=False, server_default="{}"
        ),
        sa.Column(
            "duration_ms", sa.Integer(), nullable=False, server_default="0"
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_agent_investigation_steps_investigation_id",
        "agent_investigation_steps",
        ["investigation_id"],
    )
    op.create_index(
        "ix_agent_investigation_steps_org_id",
        "agent_investigation_steps",
        ["org_id"],
    )

    op.create_table(
        "agent_proposed_actions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "investigation_id",
            sa.Integer(),
            sa.ForeignKey("agent_investigations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "org_id",
            sa.Integer(),
            sa.ForeignKey("organizations.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("action_type", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column(
            "payload_json", sa.Text(), nullable=False, server_default="{}"
        ),
        sa.Column(
            "status",
            sa.String(length=32),
            nullable=False,
            server_default="pending",
        ),  # pending | approved | rejected | failed
        sa.Column(
            "decided_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        # Execution outcome or reject reason; sanitized like fallback_reason.
        sa.Column("execution_result", sa.Text(), nullable=True),
        sa.Column("executed_resource_id", sa.Integer(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
    )
    op.create_index(
        "ix_agent_proposed_actions_investigation_id",
        "agent_proposed_actions",
        ["investigation_id"],
    )
    op.create_index(
        "ix_agent_proposed_actions_org_id",
        "agent_proposed_actions",
        ["org_id"],
    )


def downgrade() -> None:
    # Reverse dependency order: the two child tables first, then the parent.
    op.drop_index(
        "ix_agent_proposed_actions_org_id", table_name="agent_proposed_actions"
    )
    op.drop_index(
        "ix_agent_proposed_actions_investigation_id",
        table_name="agent_proposed_actions",
    )
    op.drop_table("agent_proposed_actions")

    op.drop_index(
        "ix_agent_investigation_steps_org_id",
        table_name="agent_investigation_steps",
    )
    op.drop_index(
        "ix_agent_investigation_steps_investigation_id",
        table_name="agent_investigation_steps",
    )
    op.drop_table("agent_investigation_steps")

    op.drop_index(
        "ix_agent_investigations_org_incident", table_name="agent_investigations"
    )
    op.drop_index(
        "ix_agent_investigations_incident_id", table_name="agent_investigations"
    )
    op.drop_index(
        "ix_agent_investigations_org_id", table_name="agent_investigations"
    )
    op.drop_table("agent_investigations")
