"""Issue #137: migration 0057 collapses duplicates before adding the constraint.

The issue's suggested fix direction — "add a ``UniqueConstraint`` on
``(org_id, channel, endpoint)``" — is not directly applicable. The race it
describes has already populated the table with duplicate groups by the time
the migration runs, and ``op.create_unique_constraint`` fails on a populated
database rather than fixing it. Migration 0057 therefore has to choose a
survivor per group and delete the rest, and it must never delete the only
*active* row: that silently unsubscribes a real subscriber, and this is an
alerting path (over-delivery is noisy, under-delivery is a missed page).

Two properties are worth pinning down here beyond "the SQL runs":

* which row survives — the rule is deliberate (oldest active, else newest
  pending double opt-in, else oldest opted-out) and the survivor's
  ``confirm_token`` must not be rotated, because rotating it invalidates the
  very link rule 2 exists to preserve;
* that the children are deleted *first* — ``subscriber_notifications``
  references ``status_subscribers.id`` with ``ON DELETE CASCADE``, but SQLite
  only enforces foreign keys when a connection opts in and this repo's engine
  does not, so the cascade cannot be assumed.

Every test here executes the migration's own SQL, imported from the revision
file (its name starts with a digit, so it cannot be imported normally), rather
than asserting on the rule in prose. The model's unique constraint is stripped
for the duration of a test — a duplicate group cannot exist underneath it —
and restored afterwards; the constraint step is replayed through Alembic's
real batch-mode implementation, which is what ``upgrade()`` calls.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path
from typing import Any

import pytest
import pytest_asyncio
from alembic.migration import MigrationContext
from alembic.operations import Operations
from sqlalchemy import UniqueConstraint, text
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal, engine
from app.models import Base, Organization, StatusSubscriber, SubscriberNotification

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0057_status_subscriber_unique_endpoint.py"

#: Constraint columns asserted against the model's ``__table_args__``.
CONSTRAINT_COLUMNS = ["org_id", "channel", "endpoint"]


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location("pulsegrid_migration_0057", MIGRATION_PATH)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Loaded once: importing a revision module executes its constants and
#: ``from alembic import op`` (a proxy object), neither of which touches a DB.
MIGRATION = _load_migration()

_REVISION_RE = re.compile(r'^revision(?::\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE)
DOWN_REVISION_RE = re.compile(
    r'^down_revision(?::\s*[^=]+)?\s*=\s*(?:["\']([^"\']+)["\']|None)', re.MULTILINE
)


@pytest_asyncio.fixture
async def pre_0057_org() -> Any:
    """Rebuild the schema without the 0057 constraint; yield a real org id.

    This is the state ``upgrade()`` actually receives on a populated database:
    the pre-0057 table, duplicates included. The constraint is restored in
    ``finally`` so a failure here cannot leak into the rest of the suite.
    """
    table = StatusSubscriber.__table__
    stripped = [c for c in table.constraints if isinstance(c, UniqueConstraint)]
    for constraint in stripped:
        table.constraints.discard(constraint)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)

        async with AsyncSessionLocal() as db:
            org = Organization(
                name="Migration Org", slug="migration-org", plan="free", max_monitors=3
            )
            db.add(org)
            await db.commit()
            yield org.id
    finally:
        for constraint in stripped:
            table.constraints.add(constraint)


def _row(
    row_id: int,
    channel: str,
    endpoint: str,
    *,
    active: bool,
    confirm_token: str | None = None,
) -> dict[str, Any]:
    """One raw ``status_subscribers`` row.

    ``id`` is explicit so the survivor assertions are deterministic and the
    ``ORDER BY id`` in the rule reads as "oldest first".
    """
    return {
        "id": row_id,
        "channel": channel,
        "endpoint": endpoint,
        "unsubscribe_token": f"utok-{row_id}",
        "confirm_token": confirm_token,
        "is_active": active,
    }


async def _seed(
    org_id: int, rows: list[dict[str, Any]], *, notifications: bool = False
) -> None:
    """Insert subscribers (and optionally one broadcast row each).

    A row may carry its own ``org_id`` to override the fixture's tenant.
    """
    subscriber_table = StatusSubscriber.__table__
    async with engine.begin() as conn:
        for row in rows:
            values = {"org_id": org_id, **row}
            await conn.execute(subscriber_table.insert().values(**values))
        if notifications:
            for row in rows:
                await conn.execute(
                    SubscriberNotification.__table__.insert().values(
                        subscriber_id=row["id"], incident_id=1, status="queued"
                    )
                )


async def _run_dedup() -> None:
    """Execute the migration's own dedup statements, in ``upgrade()`` order."""
    async with engine.begin() as conn:
        await conn.execute(text(MIGRATION._DELETE_LOSER_NOTIFICATIONS_SQL))
        await conn.execute(text(MIGRATION._DELETE_DUPLICATE_SUBSCRIBERS_SQL))


async def _survivor_ids() -> list[int]:
    async with engine.begin() as conn:
        result = await conn.execute(text("SELECT id FROM status_subscribers ORDER BY id"))
        return [row_id for (row_id,) in result.all()]


async def _broadcast_subscriber_ids() -> list[int]:
    async with engine.begin() as conn:
        result = await conn.execute(
            text("SELECT subscriber_id FROM subscriber_notifications ORDER BY subscriber_id")
        )
        return [subscriber_id for (subscriber_id,) in result.all()]


async def _confirm_tokens() -> list[tuple[int, str | None]]:
    async with engine.begin() as conn:
        result = await conn.execute(
            text("SELECT id, confirm_token FROM status_subscribers ORDER BY id")
        )
        return [(row_id, token) for row_id, token in result.all()]


# ---------------------------------------------------------------------------
# the revision chain and the model it has to agree with
# ---------------------------------------------------------------------------


def test_0057_chains_off_0056_and_is_the_sole_head() -> None:
    """A second head would leave ``alembic upgrade head`` ambiguous.

    ``0057`` must sit directly on the previous head and nothing else may
    branch off it, or a deploy running ``upgrade head`` picks one revision and
    silently skips the constraint.

    The head assertion is stated against the chain's *shape*, not a hardcoded
    tip: every migration added after this one legitimately moves the head, and
    pinning ``{"0057"}`` made this test fail for the next revision chained on
    (0058 from #142 hit exactly that). What must stay true is that the chain is
    a single linear list with exactly one head — which is stronger than the old
    literal, since it also rules out an orphan or a cycle.
    """
    assert MIGRATION.revision == "0057"
    assert MIGRATION.down_revision == "0056"

    revision_ids: list[str] = []
    parents: set[str] = set()
    parent_of: dict[str, str | None] = {}
    migration_files = sorted(VERSIONS_DIR.glob("*.py"))
    for path in migration_files:
        source = path.read_text(encoding="utf-8")
        revision_match = _REVISION_RE.search(source)
        down_match = DOWN_REVISION_RE.search(source)
        assert revision_match is not None, f"{path.name} declares no revision"
        assert down_match is not None, f"{path.name} declares no down_revision"
        revision_ids.append(revision_match.group(1))
        parent_of[revision_match.group(1)] = down_match.group(1)
        parent = down_match.group(1)
        if parent is not None:
            parents.add(parent)

    assert len(revision_ids) == len(set(revision_ids)), "duplicate revision id"
    assert "0056" in revision_ids, "0057's parent is missing from the chain"
    heads = set(revision_ids) - parents
    assert len(heads) == 1, f"expected exactly one head, got {sorted(heads)}"

    # Walk down_revision from the head: it must reach the root having visited
    # every revision exactly once. A fork, an orphan or a cycle all break this
    # and none of them changes the head count.
    head = heads.pop()
    seen: set[str] = set()
    current: str | None = head
    while current is not None:
        assert current not in seen, f"cycle in the revision chain at {current}"
        seen.add(current)
        parent = parent_of.get(current)
        if parent is not None:
            # A parent that is not a file in the directory means
            # ``alembic upgrade head`` cannot reach this revision at all.
            assert parent in revision_ids, (
                f"{current} declares parent {parent!r}, which is not in the "
                "versions directory — 'alembic upgrade head' cannot reach it"
            )
        current = parent
    assert len(seen) == len(revision_ids), (
        f"chain from {head} covers {len(seen)} of {len(revision_ids)} revisions; "
        f"orphans: {sorted(set(revision_ids) - seen)}"
    )


def test_model_declares_exactly_the_constraint_the_migration_adds() -> None:
    """The model and the migration must not drift apart.

    ``create_all`` (dev/test) and the migration (production) build the same
    invariant; if the name or columns diverge, a schema created one way and
    migrated the other silently loses the backstop.
    """
    uniques = [
        constraint
        for constraint in StatusSubscriber.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    assert [(c.name, [col.name for col in c.columns]) for c in uniques] == [
        (MIGRATION.CONSTRAINT_NAME, CONSTRAINT_COLUMNS)
    ]


# ---------------------------------------------------------------------------
# the survivor rule, executed as SQL
# ---------------------------------------------------------------------------


async def test_dedup_keeps_the_oldest_active_row(pre_0057_org: int) -> None:
    """Two *active* rows for one address: the older copy survives.

    The survivor's ``unsubscribe_token`` is the link printed in every past
    incident email; keeping the younger copy would unsubscribe a real
    subscriber through a link they never see.
    """
    endpoint = "https://hooks.test.io/status"
    await _seed(
        pre_0057_org,
        [
            _row(11, "webhook", endpoint, active=True),
            _row(12, "webhook", endpoint, active=True),
        ],
        notifications=True,
    )

    await _run_dedup()

    assert await _survivor_ids() == [11]


async def test_dedup_prefers_a_pending_row_over_an_opted_out_one(pre_0057_org: int) -> None:
    """A row still awaiting double opt-in outranks one the owner cancelled.

    The pending row is an opt-in in flight (#98); the opted-out row is a
    deliberate no. Deleting the pending row would discard a confirmation the
    owner is waiting on, and the opted-out row is the one whose token no
    longer leads anywhere.
    """
    endpoint = "pending-over-opted-out@test.io"
    await _seed(
        pre_0057_org,
        [
            _row(21, "email", endpoint, active=False, confirm_token="cfm-21"),
            _row(22, "email", endpoint, active=False),
        ],
    )

    await _run_dedup()

    assert await _survivor_ids() == [21]
    assert await _confirm_tokens() == [(21, "cfm-21")]


async def test_dedup_keeps_the_newest_pending_token(pre_0057_org: int) -> None:
    """Among pending duplicates the *newest* row survives, token intact.

    Re-subscribing rotates ``confirm_token``, so the newest row's token is the
    one in the most recent confirmation email — the only link the owner can
    still act on. The migration deliberately does not rotate the survivor's
    token, which would invalidate exactly that link.
    """
    endpoint = "double-pending@test.io"
    await _seed(
        pre_0057_org,
        [
            _row(31, "email", endpoint, active=False, confirm_token="cfm-31"),
            _row(32, "email", endpoint, active=False, confirm_token="cfm-32"),
        ],
    )

    await _run_dedup()

    assert await _survivor_ids() == [32]
    assert await _confirm_tokens() == [(32, "cfm-32")]


async def test_dedup_keeps_the_oldest_row_when_everyone_opted_out(pre_0057_org: int) -> None:
    """All copies cancelled: keep the oldest record, not an arbitrary one.

    No delivery is at stake, so the rule falls back to preserving
    ``created_at`` and the original ``unsubscribe_token`` — the record a
    support answer or a re-subscribe lookup would expect to find.
    """
    endpoint = "all-opted-out@test.io"
    await _seed(
        pre_0057_org,
        [
            _row(41, "email", endpoint, active=False),
            _row(42, "email", endpoint, active=False),
            _row(43, "email", endpoint, active=False),
        ],
    )

    await _run_dedup()

    assert await _survivor_ids() == [41]


async def test_dedup_leaves_unique_rows_and_neighbouring_groups_alone(
    pre_0057_org: int,
) -> None:
    """The rule partitions by the full key — nothing else is collapsed.

    A singleton group must be untouched, and the same address under a
    different org or a different channel is a *different* subscription: two
    orgs sharing an inbox, or one address subscribed by both email and
    webhook, are both legitimate.
    """
    endpoint = "shared@test.io"
    other_org_endpoint = "https://other-org.test.io/status"
    await _seed(
        pre_0057_org,
        [
            _row(51, "email", "singleton@test.io", active=True),
            _row(52, "email", endpoint, active=False, confirm_token="cfm-52"),
            _row(53, "email", other_org_endpoint, active=True),
            _row(54, "webhook", endpoint, active=True),
        ],
    )

    await _run_dedup()

    assert await _survivor_ids() == [51, 52, 53, 54]


async def test_dedup_partition_is_per_org(pre_0057_org: int) -> None:
    """One org's duplicate group must not touch another org's rows.

    Tenant isolation on a destructive statement: a window function that forgot
    ``org_id`` would delete a second tenant's subscriber while collapsing the
    first one's duplicates.
    """
    async with AsyncSessionLocal() as db:
        second = Organization(
            name="Second Migration Org",
            slug="migration-org-2",
            plan="free",
            max_monitors=3,
        )
        db.add(second)
        await db.commit()
        second_org_id = second.id

    endpoint = "https://shared-hook.test.io/status"
    await _seed(
        pre_0057_org,
        [
            _row(61, "webhook", endpoint, active=True),
            _row(62, "webhook", endpoint, active=True),
            {**_row(71, "webhook", endpoint, active=True), "org_id": second_org_id},
            {**_row(72, "webhook", endpoint, active=True), "org_id": second_org_id},
        ],
    )

    await _run_dedup()

    async with engine.begin() as conn:
        result = await conn.execute(text("SELECT org_id, id FROM status_subscribers ORDER BY id"))
        assert [(row_org_id, row_id) for row_org_id, row_id in result.all()] == [
            (pre_0057_org, 61),
            (second_org_id, 71),
        ]


# ---------------------------------------------------------------------------
# why the children are deleted first, and that the constraint then works
# ---------------------------------------------------------------------------


async def test_deleting_subscribers_first_orphans_their_broadcast_rows(
    pre_0057_org: int,
) -> None:
    """Pins the defect the statement order in ``upgrade()`` prevents.

    ``subscriber_notifications`` declares ``ON DELETE CASCADE``, but SQLite
    only enforces foreign keys when a connection opts in and this repo's
    engine does not, so a raw ``DELETE`` of the duplicate parents leaves their
    queued deliveries pointing at ids that no longer exist — rows the worker
    sweep would then try to deliver for a subscriber that is gone.
    """
    endpoint = "https://orphan.test.io/status"
    await _seed(
        pre_0057_org,
        [
            _row(81, "webhook", endpoint, active=True),
            _row(82, "webhook", endpoint, active=True),
        ],
        notifications=True,
    )

    async with engine.begin() as conn:
        await conn.execute(text(MIGRATION._DELETE_DUPLICATE_SUBSCRIBERS_SQL))

    assert await _survivor_ids() == [81]
    assert await _broadcast_subscriber_ids() == [81, 82], (
        "expected the loser's broadcast row to be orphaned when parents are "
        "deleted first, which is why upgrade() deletes the children earlier"
    )


async def test_migration_order_leaves_no_orphan_broadcast_rows(pre_0057_org: int) -> None:
    """With the children deleted first, no delivery row is left behind.

    The survivors keep their queued broadcasts (deleting those would drop a
    pending delivery to a real subscriber) and the loser's go with it.
    """
    endpoint = "https://ordered.test.io/status"
    await _seed(
        pre_0057_org,
        [
            _row(91, "webhook", endpoint, active=True),
            _row(92, "webhook", endpoint, active=True),
        ],
        notifications=True,
    )

    await _run_dedup()

    assert await _survivor_ids() == [91]
    assert await _broadcast_subscriber_ids() == [91]


async def test_constraint_step_rejects_a_second_duplicate(pre_0057_org: int) -> None:
    """Replay step 3 of ``upgrade()`` and prove the constraint is enforced.

    ``batch_alter_table`` is a pass-through on PostgreSQL and a
    copy-and-rebuild on SQLite, so this exercises the real Alembic
    implementation rather than a hand-written ``CREATE UNIQUE INDEX`` — and it
    can only succeed because the dedup ran first.
    """
    endpoint = "https://constrained.test.io/status"
    await _seed(pre_0057_org, [_row(101, "webhook", endpoint, active=True)])
    await _run_dedup()

    def _add_constraint(sync_conn: Any) -> None:
        context = MigrationContext.configure(sync_conn)
        operations = Operations(context)
        with operations.batch_alter_table("status_subscribers") as batch_op:
            batch_op.create_unique_constraint(
                MIGRATION.CONSTRAINT_NAME, CONSTRAINT_COLUMNS
            )

    async with engine.begin() as conn:
        await conn.run_sync(_add_constraint)

    insert_sql = text(
        "INSERT INTO status_subscribers "
        "(id, org_id, channel, endpoint, unsubscribe_token, is_active) "
        "VALUES (:id, :org_id, :channel, :endpoint, :token, 1)"
    )
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                insert_sql,
                {
                    "id": 102,
                    "org_id": pre_0057_org,
                    "channel": "webhook",
                    "endpoint": endpoint,
                    "token": "utok-102",
                },
            )

    # a different address for the same org and channel is still allowed
    async with engine.begin() as conn:
        await conn.execute(
            insert_sql,
            {
                "id": 103,
                "org_id": pre_0057_org,
                "channel": "webhook",
                "endpoint": "https://constrained-distinct.test.io/status",
                "token": "utok-103",
            },
        )

    assert await _survivor_ids() == [101, 103]
