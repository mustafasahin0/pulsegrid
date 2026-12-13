"""Issue #153: migration 0060 deletes duplicate pair losers before constraining.

Migration 0059 (#151) *renamed* duplicate-slug losers because those tables
hold catalog rows whose inbound FK data deletion would destroy. Neither of
the two tables here has that problem: no table anywhere references
``service_monitors.id`` or ``service_dependencies.id`` — the only
references in the backend are read-side joins through the pair columns
themselves (``cost_profiles.py`` and ``deployments.py`` map monitors to
their services via these link rows). A duplicate link/edge carries no data
of its own — the pair IS its identity — so the loser holds nothing the
survivor does not. Migration 0060 therefore DELETEs each loser and keeps
the oldest row of every duplicate group (first come, first served).

The properties pinned down here, beyond "the migration runs":

* the delete rule is deterministic — a row is a loser exactly when an
  older row (smaller ``id``) holds the same pair, and for edges the oldest
  row's ``relationship_type`` wins because the survivor keeps its own value;
* the documented residual holds: opposite edges (A→B and B→A) are distinct
  pairs, so a pre-existing committed cycle survives dedupe untouched —
  closing that window is the handlers' row-lock + cycle-re-check job, not
  the migration's;
* the constraint step still works afterwards — the dedupe must make every
  pair unique or ``create_unique_constraint`` fails on a populated database.

Teeth: at the unfixed base this file fails at import — the revision module
``0060_unique_service_links.py`` does not exist there, so
``_load_migration()`` raises before any test runs. The behavioural teeth
(the race losers' 409 translation, the persisted-cycle rejection) live in
``tests/test_issue153_unique_service_links.py``, proven red at the base by
direct-state inserts and blinded-session races.

Every test here executes the migration's own ``dedupe_table_pairs`` and
replays its constraint step through Alembic's real batch-mode
implementation (the revision file's name starts with a digit, so it is
imported via ``importlib``). The models' unique constraints are stripped
for the duration of the fixture — a duplicate group cannot exist
underneath them — and restored afterwards.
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
from app.models import (
    Base,
    Monitor,
    Organization,
    Service,
    ServiceDependency,
    ServiceMonitor,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0060_unique_service_links.py"

#: The two affected tables, by SQLAlchemy table object.
TABLES: dict[str, Any] = {
    "service_monitors": ServiceMonitor.__table__,
    "service_dependencies": ServiceDependency.__table__,
}


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location(
        "pulsegrid_migration_0060", MIGRATION_PATH
    )
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


#: Loaded once: importing a revision module executes its constants and
#: ``from alembic import op`` (a proxy object), neither of which touches a DB.
MIGRATION = _load_migration()

_REVISION_RE = re.compile(
    r'^revision(?::\s*[^=]+)?\s*=\s*["\']([^"\']+)["\']', re.MULTILINE
)
DOWN_REVISION_RE = re.compile(
    r'^down_revision(?::\s*[^=]+)?\s*=\s*(?:["\']([^"\']+)["\']|None)',
    re.MULTILINE,
)


@pytest_asyncio.fixture
async def pre_0060() -> dict[str, list[int]]:
    """Rebuild the schema without the 0060 constraints; seed parent rows.

    This is the state ``upgrade()`` actually receives on a populated
    database: the pre-0060 tables, duplicates includable, with the real
    parent rows (orgs, services, monitors) the link tables' foreign keys
    point at. Yields ``{"orgs", "services", "monitors"}`` id lists. The
    constraints are restored in ``finally`` so a failure here cannot leak
    into the rest of the suite (the ``client`` fixture recreates the
    schema from the models for every other test).
    """
    stripped: list[tuple[Any, UniqueConstraint]] = []
    for table in TABLES.values():
        uniques = [
            c for c in table.constraints if isinstance(c, UniqueConstraint)
        ]
        for constraint in uniques:
            table.constraints.discard(constraint)
        stripped.extend((table, constraint) for constraint in uniques)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        ids: dict[str, list[int]] = {"orgs": [], "services": [], "monitors": []}
        async with AsyncSessionLocal() as db:
            for name, slug in (
                ("Dedupe Org", "dedupe-org"),
                ("Second Dedupe Org", "dedupe-org-2"),
            ):
                org = Organization(name=name, slug=slug, plan="free", max_monitors=3)
                db.add(org)
                await db.commit()
                ids["orgs"].append(org.id)
            for org_id, name, slug in (
                (ids["orgs"][0], "Keeper Service", "keeper-service"),
                (ids["orgs"][0], "Dependent Service", "dependent-service"),
                (ids["orgs"][1], "Foreign Service", "foreign-service"),
            ):
                service = Service(org_id=org_id, name=name, slug=slug, tier="tier1")
                db.add(service)
                await db.commit()
                ids["services"].append(service.id)
            for name, url in (
                ("Link Monitor A", "https://a.example.com"),
                ("Link Monitor B", "https://b.example.com"),
            ):
                monitor = Monitor(
                    org_id=ids["orgs"][0], name=name, url=url, monitor_type="http"
                )
                db.add(monitor)
                await db.commit()
                ids["monitors"].append(monitor.id)
        yield ids
    finally:
        for table, constraint in stripped:
            table.constraints.add(constraint)


async def _seed(rows: list[dict[str, Any]]) -> None:
    """Insert raw rows (``table`` key selects the target) with explicit ids.

    Explicit ids keep the "oldest row wins" assertions deterministic — the
    migration's ``id <`` comparison reads as "seed order".
    """
    async with engine.begin() as conn:
        for row in rows:
            table_name: str = row.pop("table")
            await conn.execute(TABLES[table_name].insert().values(**row))


async def _run_dedupe(table_name: str) -> list[int]:
    """Execute the migration's own dedupe function against the live schema."""

    def _dedupe(sync_conn: Any) -> list[int]:
        return MIGRATION.dedupe_table_pairs(sync_conn, table_name)

    async with engine.begin() as conn:
        return await conn.run_sync(_dedupe)


async def _rows(table_name: str) -> list[tuple[int, ...]]:
    """``(id, <constraint columns...>)`` for every row, ordered by id."""
    cols = ", ".join(MIGRATION.CONSTRAINT_COLUMNS[table_name])
    async with engine.begin() as conn:
        result = await conn.execute(
            text(f"SELECT id, {cols} FROM {table_name} ORDER BY id")
        )
        return [tuple(row) for row in result.all()]


def _duplicate_rows(
    table_name: str, first_id: int, second_id: int, ids: dict[str, list[int]]
) -> list[dict[str, Any]]:
    """One keeper + one loser sharing the same pair on ``table_name``.

    ``ids`` supplies the parent-row ids (services/monitors/orgs) so every
    table's rows satisfy its foreign keys.
    """
    if table_name == "service_monitors":
        return [
            {
                "table": table_name,
                "id": first_id,
                "service_id": ids["services"][0],
                "monitor_id": ids["monitors"][0],
            },
            {
                "table": table_name,
                "id": second_id,
                "service_id": ids["services"][0],
                "monitor_id": ids["monitors"][0],
            },
        ]
    return [
        {
            "table": table_name,
            "id": first_id,
            "org_id": ids["orgs"][0],
            "service_id": ids["services"][0],
            "depends_on_service_id": ids["services"][1],
            "relationship_type": "hard",
        },
        {
            "table": table_name,
            "id": second_id,
            "org_id": ids["orgs"][0],
            "service_id": ids["services"][0],
            "depends_on_service_id": ids["services"][1],
            "relationship_type": "hard",
        },
    ]


# ---------------------------------------------------------------------------
# the revision chain and the models it has to agree with
# ---------------------------------------------------------------------------


def test_0060_chains_off_0059_and_is_the_sole_head() -> None:
    """A second head would leave ``alembic upgrade head`` ambiguous.

    Stated against the chain's *shape* (same rationale as the 0057/0059
    tests): every migration added later legitimately moves the head, so
    what must stay true is a single linear list with exactly one head —
    and that ``0060`` sits directly on ``0059``.
    """
    assert MIGRATION.revision == "0060"
    assert MIGRATION.down_revision == "0059"

    revision_ids: list[str] = []
    parents: set[str] = set()
    parent_of: dict[str, str | None] = {}
    for path in sorted(VERSIONS_DIR.glob("*.py")):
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
    assert "0059" in revision_ids, "0060's parent is missing from the chain"
    heads = set(revision_ids) - parents
    assert len(heads) == 1, f"expected exactly one head, got {sorted(heads)}"

    head = heads.pop()
    seen: set[str] = set()
    current: str | None = head
    while current is not None:
        assert current not in seen, f"cycle in the revision chain at {current}"
        seen.add(current)
        parent = parent_of.get(current)
        if parent is not None:
            assert parent in revision_ids, (
                f"{current} declares parent {parent!r}, which is not in the "
                "versions directory — 'alembic upgrade head' cannot reach it"
            )
        current = parent
    assert len(seen) == len(revision_ids), (
        f"chain from {head} covers {len(seen)} of {len(revision_ids)} revisions; "
        f"orphans: {sorted(set(revision_ids) - seen)}"
    )


def test_models_declare_exactly_the_constraints_the_migration_adds() -> None:
    """The models and the migration must not drift apart.

    ``create_all`` (dev/test) and the migration (production) build the same
    invariant; if a name or the columns diverge — or a table is missing
    from ``CONSTRAINTS`` — a schema created one way and migrated the other
    silently loses the backstop the API handlers' 409 translation depends
    on. The two tables' column tuples differ here (unlike 0059's shared
    pair), so the comparison is per-table against ``CONSTRAINT_COLUMNS``.
    """
    assert set(MIGRATION.CONSTRAINTS) == set(TABLES), (
        "the migration must cover exactly the two service-link tables"
    )
    for table_name, model_table in (
        ("service_monitors", ServiceMonitor.__table__),
        ("service_dependencies", ServiceDependency.__table__),
    ):
        uniques = [
            constraint
            for constraint in model_table.constraints
            if isinstance(constraint, UniqueConstraint)
        ]
        assert [
            (c.name, sorted(col.name for col in c.columns)) for c in uniques
        ] == [
            (
                MIGRATION.CONSTRAINTS[table_name],
                sorted(MIGRATION.CONSTRAINT_COLUMNS[table_name]),
            )
        ], f"{table_name} disagrees with the migration"


# ---------------------------------------------------------------------------
# the delete rule, executed as the migration executes it
# ---------------------------------------------------------------------------


async def test_dedupe_deletes_losers_and_keeps_oldest_link(
    pre_0060: dict[str, list[int]],
) -> None:
    """Three rows over two pairs: each pair's oldest row survives.

    Deletion (not a rename) is the whole point: the loser holds nothing
    the survivor does not — the pair IS its identity — and nothing in the
    schema references these tables' row ids.
    """
    ids = pre_0060
    s1, s2 = ids["services"][0], ids["services"][1]
    m1, m2 = ids["monitors"][0], ids["monitors"][1]
    await _seed(
        [
            {"table": "service_monitors", "id": 11, "service_id": s1, "monitor_id": m1},
            {"table": "service_monitors", "id": 12, "service_id": s1, "monitor_id": m1},
            {"table": "service_monitors", "id": 13, "service_id": s1, "monitor_id": m2},
            {"table": "service_monitors", "id": 14, "service_id": s2, "monitor_id": m1},
        ]
    )

    deleted = await _run_dedupe("service_monitors")

    assert deleted == [12]
    # Same service, different monitors, and the same monitor under another
    # service, are distinct pairs and all survive.
    assert await _rows("service_monitors") == [
        (11, s1, m1),
        (13, s1, m2),
        (14, s2, m1),
    ]


async def test_dedupe_keeps_oldest_edge_and_its_relationship_type(
    pre_0060: dict[str, list[int]],
) -> None:
    """A duplicate edge group with disagreeing types: the oldest wins.

    ``relationship_type`` (``hard``/``soft``) is set at create time and
    never updated afterwards, so a raced duplicate can disagree with the
    survivor. The oldest row keeps its own value — first come, first
    served, the same rule the delete itself applies.
    """
    ids = pre_0060
    s1, s2 = ids["services"][0], ids["services"][1]
    await _seed(
        [
            {
                "table": "service_dependencies",
                "id": 21,
                "org_id": ids["orgs"][0],
                "service_id": s1,
                "depends_on_service_id": s2,
                "relationship_type": "hard",
            },
            {
                "table": "service_dependencies",
                "id": 22,
                "org_id": ids["orgs"][0],
                "service_id": s1,
                "depends_on_service_id": s2,
                "relationship_type": "soft",
            },
        ]
    )

    deleted = await _run_dedupe("service_dependencies")

    assert deleted == [22]
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT id, service_id, depends_on_service_id, relationship_type "
                "FROM service_dependencies ORDER BY id"
            )
        )
        assert result.all() == [(21, s1, s2, "hard")]


async def test_dedupe_keeps_opposite_edges_documented_residual(
    pre_0060: dict[str, list[int]],
) -> None:
    """Opposite edges are distinct pairs: a committed cycle survives dedupe.

    This pins the migration's documented out-of-scope residual (module
    docstring): dedupe never deletes one edge of a live cycle — choosing
    which direction the org meant would be a guess. Preventing NEW cycles
    is the handlers' job (#153's row lock plus post-flush cycle re-check);
    the graph walks already survive a persisted cycle via their visited
    sets.
    """
    ids = pre_0060
    s1, s2 = ids["services"][0], ids["services"][1]
    await _seed(
        [
            {
                "table": "service_dependencies",
                "id": 31,
                "org_id": ids["orgs"][0],
                "service_id": s1,
                "depends_on_service_id": s2,
                "relationship_type": "hard",
            },
            {
                "table": "service_dependencies",
                "id": 32,
                "org_id": ids["orgs"][0],
                "service_id": s2,
                "depends_on_service_id": s1,
                "relationship_type": "soft",
            },
        ]
    )

    deleted = await _run_dedupe("service_dependencies")

    assert deleted == []
    assert await _rows("service_dependencies") == [
        (31, s1, s2),
        (32, s2, s1),
    ]


async def test_dedupe_is_a_noop_when_unique_and_idempotent(
    pre_0060: dict[str, list[int]],
) -> None:
    """Clean tables are untouched, and a second pass changes nothing.

    The migration may be re-run against a database another node already
    deduped (or simply hold no duplicates); neither may delete a row.
    """
    ids = pre_0060
    s1, s2 = ids["services"][0], ids["services"][1]
    m1, m2 = ids["monitors"][0], ids["monitors"][1]
    await _seed(
        [
            {"table": "service_monitors", "id": 41, "service_id": s1, "monitor_id": m1},
            {"table": "service_monitors", "id": 42, "service_id": s1, "monitor_id": m2},
            {"table": "service_monitors", "id": 43, "service_id": s2, "monitor_id": m1},
        ]
    )

    assert await _run_dedupe("service_monitors") == []
    before = await _rows("service_monitors")
    assert await _run_dedupe("service_monitors") == []
    assert await _rows("service_monitors") == before
    assert before == [(41, s1, m1), (42, s1, m2), (43, s2, m1)]


async def test_dedupe_runs_for_every_table_the_migration_names(
    pre_0060: dict[str, list[int]],
) -> None:
    """One duplicate pair per table, deduped through ``CONSTRAINTS`` itself.

    Pins the migration's table names to real tables (a typo would raise
    "no such table" here) and proves the delete rule is not
    table-specific.
    """
    ids = pre_0060
    for table_name in MIGRATION.CONSTRAINTS:
        await _seed(
            _duplicate_rows(table_name, 61, 62, ids)
        )

        deleted = await _run_dedupe(table_name)

        assert deleted == [62], table_name
        assert len(await _rows(table_name)) == 1, table_name


# ---------------------------------------------------------------------------
# the constraint step, replayed through Alembic after the dedupe
# ---------------------------------------------------------------------------


async def test_constraint_step_rejects_duplicates_after_dedupe(
    pre_0060: dict[str, list[int]],
) -> None:
    """Replay ``upgrade()``'s constraint step and prove it is enforced.

    ``batch_alter_table`` is a pass-through on PostgreSQL and a
    copy-and-rebuild on SQLite, so this exercises the real Alembic
    implementation rather than a hand-written ``CREATE UNIQUE INDEX`` — and
    it can only succeed because the dedupe ran first. After it, a second
    row for an existing pair fails at the database level (the backstop the
    API handlers translate into 409s) while a different pair — including
    the reverse direction of an edge — still succeeds.
    """
    ids = pre_0060
    for table_name in MIGRATION.CONSTRAINTS:
        await _seed(_duplicate_rows(table_name, 101, 102, ids))
        await _run_dedupe(table_name)

    def _add_constraints(sync_conn: Any) -> None:
        context = MigrationContext.configure(sync_conn)
        operations = Operations(context)
        for table_name, constraint_name in MIGRATION.CONSTRAINTS.items():
            with operations.batch_alter_table(table_name) as batch_op:
                batch_op.create_unique_constraint(
                    constraint_name, list(MIGRATION.CONSTRAINT_COLUMNS[table_name])
                )

    async with engine.begin() as conn:
        await conn.run_sync(_add_constraints)

    s1, s2 = ids["services"][0], ids["services"][1]
    m1, m2 = ids["monitors"][0], ids["monitors"][1]

    # service_monitors: the raced duplicate is now rejected at the
    # database level; a different monitor under the same service is not.
    link_table = ServiceMonitor.__table__
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                link_table.insert().values(service_id=s1, monitor_id=m1)
            )
    async with engine.begin() as conn:
        await conn.execute(
            link_table.insert().values(service_id=s1, monitor_id=m2)
        )

    # service_dependencies: same for the raced edge; the reverse direction
    # is a distinct pair the constraint cannot see (documented residual —
    # the handlers' lock and cycle re-check are what stop it).
    edge_table = ServiceDependency.__table__
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                edge_table.insert().values(
                    org_id=ids["orgs"][0],
                    service_id=s1,
                    depends_on_service_id=s2,
                    relationship_type="hard",
                )
            )
    async with engine.begin() as conn:
        await conn.execute(
            edge_table.insert().values(
                org_id=ids["orgs"][0],
                service_id=s2,
                depends_on_service_id=s1,
                relationship_type="soft",
            )
        )

    # The deduped-oldest row (id 101) still holds its pair, and exactly one
    # new distinct-pair row was added per table. The new row's id is the
    # allocator's choice (batch mode's copy-and-rebuild frees 102 for
    # reuse), so the assertions pin pair content, not the id.
    link_by_id = {row_id: (svc, mon) for row_id, svc, mon in await _rows("service_monitors")}
    assert len(link_by_id) == 2
    assert link_by_id[101] == (s1, m1)
    assert (s1, m2) in link_by_id.values()

    edge_by_id = {
        row_id: (svc, dep) for row_id, svc, dep in await _rows("service_dependencies")
    }
    assert len(edge_by_id) == 2
    assert edge_by_id[101] == (s1, s2)
    assert (s2, s1) in edge_by_id.values()
