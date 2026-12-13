"""Issue #164: one in-flight remediation fire per action (reservation mutex).

``_apply_action`` checked an action's cooldown against the last committed
run and persisted its own run row only AFTER the outbound HTTP call
completed. ``run_cycle`` gathers ``_process_monitor`` for every due
monitor and each fires the org's remediation actions in its own fresh
session — so two monitors of one org going down in the same cycle
interleaved at the pinning/HTTP awaits: both read the same pre-existing
last attempt, both passed the cooldown check, and both POSTed the action.
The cooldown that throttles repeat automated side effects during
flapping was bypassed, and the second fire was not even recorded as
skipped. Five entry points reach this code (worker monitor cycles,
heartbeats, incident creation, inbound ingest, agent polling) across two
processes, so an in-process lock cannot cover it — the mutex has to live
in the database.

The fix reserves the attempt before sending: a ``pending`` run row is
committed BEFORE the outbound call, and this migration's partial unique
index makes the reservation atomic — the loser of a same-instant reserve
race gets IntegrityError (``_reserve_attempt`` records it as a skip)
instead of firing twice. Same check-then-act class as #137 (subscribers)
and #154 (SLA policies): the app-level guard is the probe, the DB
constraint is the backstop.

Why a *partial* unique index (``WHERE status = 'pending'``) rather than a
plain unique on ``action_id``: run rows are history — an action's log
keeps every success/failed/skipped row forever — and only the in-flight
reservation is mutually exclusive. The partial index covers exactly the
rows that must not duplicate.

No dedupe step is needed before creating the index, unlike 0057/0059/
0060/0061: ``pending`` is a status value no row can hold before this fix
ships (nothing wrote it before ``RUN_PENDING`` existed), so the table
cannot already contain two ``pending`` rows for one action and
``create_index`` cannot fail on populated data. A fire that died between
the reserve commit and the outcome update leaves one stale ``pending``
row behind; ``_expire_stale_reservations`` (app-side TTL) deletes those
before each new reserve, so a crash degrades to a bounded delay, not a
permanently wedged action.

``downgrade()`` drops the index and keeps every row. The reservation
mutex is only in effect while this index exists: if the new code runs
against a downgraded schema, reserves stop being mutually exclusive and
the #164 race returns (degraded to the old behaviour, never a crash).
"""


import sqlalchemy as sa

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "0062"
down_revision: str | None = "0061"
branch_labels = None
depends_on = None

#: Index name, columns and WHERE predicate — asserted equal to the model's
#: ``__table_args__`` by ``tests/test_issue164_migration_reservation.py`` so
#: the schema built by ``create_all`` (dev/test) and by this migration
#: (production) cannot drift into silently losing the backstop.
INDEX_NAME = "uq_remediation_runs_one_pending_per_action"
INDEX_COLUMNS: tuple[str, ...] = ("action_id",)
INDEX_WHERE = "status = 'pending'"


def upgrade() -> None:
    op.create_index(
        INDEX_NAME,
        "remediation_runs",
        list(INDEX_COLUMNS),
        unique=True,
        postgresql_where=sa.text(INDEX_WHERE),
        sqlite_where=sa.text(INDEX_WHERE),
    )


def downgrade() -> None:
    op.drop_index(INDEX_NAME, table_name="remediation_runs")
