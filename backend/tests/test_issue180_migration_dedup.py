"""Issue #180: migration 0063 renames duplicate-name losers before constraining.

The config-as-code importer resolves monitors by name (``{name: Monitor}``)
and SLOs by ``(monitor_id, name)``. Duplicate names in one org (or on one
monitor) collapse those dicts, so an import silently updates an *arbitrary*
row. The API guards added with this fix (409 probes in ``monitors.py`` /
``slos.py``) translate ``IntegrityError`` into 409 — but only if the
database actually holds the unique constraint, and ``create_unique_constraint``
fails on a populated database that still contains duplicates. Migration 0063
therefore renames every duplicate loser to a collision-safe ``<name>-dup-<id>``
variant and deletes nothing (monitors carry inbound FK history; the loser may
be the only row an alerting path still references).

Two properties are worth pinning down beyond "the migration runs":

* the keeper rule — **monitors** keep the name on the lowest-id *active* row
  (a silently deactivated monitor keeping the name would leave the importer
  updating a row that is not being checked; under-delivery is a missed page),
  falling back to oldest-first when no row is active; **slo_targets** have no
  ``is_active`` column, so oldest-first applies there (same as 0059);
* the rename rule is deterministic and collision-safe — a renamed row can
  never steal a name another row legitimately holds (even ``web-dup-42``),
  never exceeds the column's 120 characters, and the constraint step still
  works afterwards.

Every test here executes the migration's own ``dedupe_table_names`` and
replays its constraint step through Alembic's real batch-mode implementation
(the revision file's name starts with a digit, so it is imported via
``importlib``). The models' unique constraints are stripped for the duration
of the fixture — a duplicate group cannot exist underneath them — and
restored afterwards.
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
from app.models import Base, Monitor, Organization, SloTarget

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0063_unique_monitor_slo_names.py"

#: The two affected tables, by SQLAlchemy table object (insert helpers below).
TABLES: dict[str, Any] = {
    "monitors": Monitor.__table__,
    "slo_targets": SloTarget.__table__,
}

#: (table, constraint name) — the exact 0063 constraints the fixture strips.
_CONSTRAINTS: tuple[tuple[Any, str], ...] = (
    (Monitor.__table__, "uq_monitors_org_name"),
    (SloTarget.__table__, "uq_slo_targets_monitor_name"),
)


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location("pulsegrid_migration_0063", MIGRATION_PATH)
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
async def pre_0063() -> list[int]:
    """Rebuild the schema without the 0063 constraints; yield two org ids.

    This is the state ``upgrade()`` actually receives on a populated
    database: the pre-0063 tables, duplicates includable. The constraints
    are restored in ``finally`` so a failure here cannot leak into the rest
    of the suite (the ``client`` fixture recreates the schema from the
    models for every other test).
    """
    stripped: list[tuple[Any, UniqueConstraint]] = []
    for table, constraint_name in _CONSTRAINTS:
        for constraint in list(table.constraints):
            if isinstance(constraint, UniqueConstraint) and constraint.name == constraint_name:
                table.constraints.discard(constraint)
                stripped.append((table, constraint))
    assert len(stripped) == len(_CONSTRAINTS), "expected exactly the two 0063 constraints to strip"
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        org_ids: list[int] = []
        async with AsyncSessionLocal() as db:
            for name, slug in (
                ("Dedupe Org", "dedupe-org-180"),
                ("Second Dedupe Org", "dedupe-org-180-2"),
            ):
                org = Organization(name=name, slug=slug, plan="free", max_monitors=3)
                db.add(org)
                await db.commit()
                org_ids.append(org.id)
        yield org_ids
    finally:
        for table, constraint in stripped:
            table.constraints.add(constraint)


async def _seed(rows: list[dict[str, Any]]) -> None:
    """Insert raw rows (``table`` key selects the target) with explicit ids.

    Explicit ids keep the keeper/collision assertions deterministic — the
    migration's ``ORDER BY id`` reads as "seed order".
    """
    async with engine.begin() as conn:
        for row in rows:
            table_name: str = row.pop("table")
            await conn.execute(TABLES[table_name].insert().values(**row))


async def _run_dedupe(table_name: str) -> list[tuple[int, str, str]]:
    """Execute the migration's own dedupe function exactly as ``upgrade()`` does."""
    key_columns = MIGRATION.CONSTRAINTS[table_name][1]
    active_column = "is_active" if table_name in MIGRATION.ACTIVE_AWARE_TABLES else None

    def _dedupe(sync_conn: Any) -> list[tuple[int, str, str]]:
        return MIGRATION.dedupe_table_names(
            sync_conn,
            table_name,
            key_columns=key_columns,
            active_column=active_column,
        )

    async with engine.begin() as conn:
        return await conn.run_sync(_dedupe)


async def _names(table_name: str, columns: tuple[str, ...]) -> list[tuple[Any, ...]]:
    """``(id, *columns)`` for every row of ``table_name``, ordered by id."""
    cols = ", ".join(["id", *columns])
    async with engine.begin() as conn:
        result = await conn.execute(text(f"SELECT {cols} FROM {table_name} ORDER BY id"))
        return [tuple(row) for row in result.all()]


def _monitor_row(
    row_id: int, org_id: int, name: str, *, is_active: bool = True
) -> dict[str, Any]:
    """One ``monitors`` seed row (``url`` defaults to a per-id placeholder)."""
    return {
        "table": "monitors",
        "id": row_id,
        "org_id": org_id,
        "name": name,
        "url": f"https://{row_id}.example.com",
        "is_active": is_active,
    }


def _slo_row(
    row_id: int, org_id: int, monitor_id: int, name: str, target_pct: float = 99.9
) -> dict[str, Any]:
    """One ``slo_targets`` seed row (the other columns have defaults)."""
    return {
        "table": "slo_targets",
        "id": row_id,
        "org_id": org_id,
        "monitor_id": monitor_id,
        "name": name,
        "target_pct": target_pct,
    }


# ---------------------------------------------------------------------------
# the revision chain and the models it has to agree with
# ---------------------------------------------------------------------------


def test_0063_chains_off_0062_and_is_the_sole_head() -> None:
    """A second head would leave ``alembic upgrade head`` ambiguous.

    Stated against the chain's *shape* (same rationale as the 0059 test):
    every migration added later legitimately moves the head, so what must
    stay true is a single linear list with exactly one head — and that
    ``0063`` sits directly on ``0062``.
    """
    assert MIGRATION.revision == "0063"
    assert MIGRATION.down_revision == "0062"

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
    assert "0062" in revision_ids, "0063's parent is missing from the chain"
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
    invariant; if a name or the columns diverge — or a table is missing from
    ``CONSTRAINTS`` — a schema created one way and migrated the other
    silently loses the backstop the API handlers' 409 translation depends on.
    """
    assert set(MIGRATION.CONSTRAINTS) == set(TABLES), (
        "the migration must cover exactly the monitor-name and SLO-name tables"
    )
    for table_name, model_table in (
        ("monitors", Monitor.__table__),
        ("slo_targets", SloTarget.__table__),
    ):
        constraint_name, key_columns = MIGRATION.CONSTRAINTS[table_name]
        uniques = [
            constraint
            for constraint in model_table.constraints
            if isinstance(constraint, UniqueConstraint)
        ]
        assert [(c.name, [col.name for col in c.columns]) for c in uniques] == [
            (constraint_name, list(key_columns))
        ], f"{table_name} disagrees with the migration"


# ---------------------------------------------------------------------------
# the keeper rule, executed as the migration executes it
# ---------------------------------------------------------------------------


async def test_dedupe_monitor_keeps_name_on_lowest_id_active_row(
    pre_0063: list[int],
) -> None:
    """The deactivated oldest row does NOT keep the name.

    This is the deliberate deviation from 0059's oldest-first rule: a
    silently deactivated monitor that kept the name would leave the config
    importer updating a row that is not being checked, while the live
    monitor loses its identity — the under-delivery analog from #137 (a
    missed page is worse than a noisy one). Row 11 (lowest-id active) keeps
    ``web``; rows 10 and 12 are renamed.
    """
    org_id = pre_0063[0]
    await _seed(
        [
            _monitor_row(10, org_id, "web", is_active=False),
            _monitor_row(11, org_id, "web", is_active=True),
            _monitor_row(12, org_id, "web", is_active=True),
            _monitor_row(13, org_id, "api", is_active=True),
        ]
    )

    renames = await _run_dedupe("monitors")

    assert renames == [
        (10, "web", "web-dup-10"),
        (12, "web", "web-dup-12"),
    ]
    # Names changed; urls (and everything else) untouched.
    assert await _names("monitors", ("name", "url")) == [
        (10, "web-dup-10", "https://10.example.com"),
        (11, "web", "https://11.example.com"),
        (12, "web-dup-12", "https://12.example.com"),
        (13, "api", "https://13.example.com"),
    ]
    # is_active is read for the keeper rule but never written by the dedupe.
    async with engine.begin() as conn:
        result = await conn.execute(text("SELECT id, is_active FROM monitors ORDER BY id"))
        assert [(row_id, bool(active)) for row_id, active in result.all()] == [
            (10, False),
            (11, True),
            (12, True),
            (13, True),
        ]


async def test_dedupe_monitor_all_inactive_group_keeps_oldest(
    pre_0063: list[int],
) -> None:
    """With no active row in the group, the lowest-id row keeps the name.

    The active-first preference has nothing to prefer here, so the rule
    falls back to 0059's oldest-first behaviour — deterministic either way.
    """
    org_id = pre_0063[0]
    await _seed(
        [
            _monitor_row(20, org_id, "web", is_active=False),
            _monitor_row(21, org_id, "web", is_active=False),
        ]
    )

    renames = await _run_dedupe("monitors")

    assert renames == [(21, "web", "web-dup-21")]
    assert await _names("monitors", ("name",)) == [(20, "web"), (21, "web-dup-21")]


async def test_dedupe_slo_oldest_first_keeps_lowest_id(pre_0063: list[int]) -> None:
    """``slo_targets`` has no ``is_active`` column: oldest-first, like 0059."""
    org_id = pre_0063[0]
    await _seed(
        [
            _monitor_row(30, org_id, "web"),
            _slo_row(40, org_id, 30, "availability"),
            _slo_row(41, org_id, 30, "availability"),
            _slo_row(42, org_id, 30, "availability"),
        ]
    )

    renames = await _run_dedupe("slo_targets")

    assert renames == [
        (41, "availability", "availability-dup-41"),
        (42, "availability", "availability-dup-42"),
    ]
    assert await _names("slo_targets", ("name", "monitor_id")) == [
        (40, "availability", 30),
        (41, "availability-dup-41", 30),
        (42, "availability-dup-42", 30),
    ]


async def test_dedupe_monitor_partition_is_per_org(pre_0063: list[int]) -> None:
    """The same name under two orgs is two independent groups.

    Tenant isolation on the rename rule: neither org's duplicate group may
    touch the other's rows, and each group's keeper keeps the name.
    """
    first_org, second_org = pre_0063
    await _seed(
        [
            _monitor_row(50, first_org, "web"),
            _monitor_row(51, first_org, "web"),
            _monitor_row(60, second_org, "web"),
            _monitor_row(61, second_org, "web"),
        ]
    )

    renames = await _run_dedupe("monitors")

    assert renames == [
        (51, "web", "web-dup-51"),
        (61, "web", "web-dup-61"),
    ]
    assert await _names("monitors", ("name",)) == [
        (50, "web"),
        (51, "web-dup-51"),
        (60, "web"),
        (61, "web-dup-61"),
    ]


async def test_dedupe_slo_partition_is_per_monitor(pre_0063: list[int]) -> None:
    """The same SLO name on two monitors is two independent groups."""
    org_id = pre_0063[0]
    await _seed(
        [
            _monitor_row(70, org_id, "web"),
            _monitor_row(71, org_id, "api"),
            _slo_row(80, org_id, 70, "availability"),
            _slo_row(81, org_id, 70, "availability"),
            _slo_row(82, org_id, 71, "availability"),
            _slo_row(83, org_id, 71, "availability"),
        ]
    )

    renames = await _run_dedupe("slo_targets")

    assert renames == [
        (81, "availability", "availability-dup-81"),
        (83, "availability", "availability-dup-83"),
    ]


async def test_dedupe_never_steals_another_rows_name(pre_0063: list[int]) -> None:
    """A loser whose ``-dup-<id>`` candidate is taken gets a counter tail.

    Row 42 collides with row 30's *legitimate* name ``web-dup-42`` (itself
    not a duplicate of anything): the rename must fall through to
    ``web-dup-42-2`` rather than evicting row 30 — every original pair is
    reserved before any rename is assigned. Without that reservation the
    later ``create_unique_constraint`` would fail on the two rows that then
    share ``web-dup-42``.
    """
    org_id = pre_0063[0]
    await _seed(
        [
            _monitor_row(20, org_id, "web"),
            _monitor_row(30, org_id, "web-dup-42"),
            _monitor_row(42, org_id, "web"),
            _monitor_row(43, org_id, "web"),
        ]
    )

    renames = await _run_dedupe("monitors")

    assert renames == [
        (42, "web", "web-dup-42-2"),
        (43, "web", "web-dup-43"),
    ]
    assert await _names("monitors", ("name",)) == [
        (20, "web"),
        (30, "web-dup-42"),
        (42, "web-dup-42-2"),
        (43, "web-dup-43"),
    ]


async def test_dedupe_truncates_to_the_column_width(pre_0063: list[int]) -> None:
    """Renames never exceed ``String(120)`` and never emit ``--``.

    The stem is truncated to fit the tail within 120 characters, and
    trailing hyphens are stripped from the truncated part so the join with
    ``-dup-<id>`` cannot produce a double hyphen — the result always fits
    the column width.
    """
    org_id = pre_0063[0]
    plain_stem = "z" * 119
    hyphen_stem = "y" * 113 + "-" + "w" * 6  # exactly 120 chars, hyphen mid-word
    assert len(hyphen_stem) == 120
    await _seed(
        [
            _monitor_row(6, org_id, plain_stem),
            _monitor_row(7, org_id, plain_stem),
            _monitor_row(8, org_id, hyphen_stem),
            _monitor_row(9, org_id, hyphen_stem),
        ]
    )

    renames = await _run_dedupe("monitors")

    assert renames == [
        (7, plain_stem, "z" * 114 + "-dup-7"),
        (9, hyphen_stem, "y" * 113 + "-dup-9"),
    ]
    # 120 is a maximum (String(120)), not a target: stripping the truncated
    # part's trailing hyphen can leave the result one character short.
    assert len(renames[0][2]) == 120
    assert len(renames[1][2]) == 119
    for _, _, new_name in renames:
        assert len(new_name) <= 120
        assert "--" not in new_name


async def test_dedupe_is_a_noop_when_unique_and_idempotent(
    pre_0063: list[int],
) -> None:
    """Clean tables are untouched, and a second pass changes nothing.

    The migration may be re-run against a database another node already
    deduped (or simply hold no duplicates); neither may rewrite a name.
    """
    first_org, second_org = pre_0063
    await _seed(
        [
            _monitor_row(90, first_org, "web"),
            _monitor_row(91, second_org, "web"),
            _monitor_row(92, first_org, "api"),
        ]
    )

    assert await _run_dedupe("monitors") == []
    before = await _names("monitors", ("name",))
    assert await _run_dedupe("monitors") == []
    assert await _names("monitors", ("name",)) == before
    assert before == [(90, "web"), (91, "web"), (92, "api")]


async def test_dedupe_runs_for_every_table_the_migration_names(
    pre_0063: list[int],
) -> None:
    """One duplicate pair per table, deduped through ``CONSTRAINTS`` itself.

    Pins the migration's table names to real tables (a typo would raise
    "no such table" here) and proves the rename rule is not table-specific.
    """
    org_id = pre_0063[0]
    # An anchor monitor for the slo_targets rows to point at (FK target).
    await _seed([_monitor_row(60, org_id, "anchor")])

    for table_name in MIGRATION.CONSTRAINTS:
        if table_name == "monitors":
            await _seed(
                [
                    _monitor_row(61, org_id, "shared"),
                    _monitor_row(62, org_id, "shared"),
                ]
            )
        else:
            await _seed(
                [
                    _slo_row(61, org_id, 60, "shared"),
                    _slo_row(62, org_id, 60, "shared"),
                ]
            )

        renames = await _run_dedupe(table_name)

        assert renames == [(62, "shared", "shared-dup-62")], table_name
        if table_name == "monitors":
            assert await _names(table_name, ("name",)) == [
                (60, "anchor"),
                (61, "shared"),
                (62, "shared-dup-62"),
            ]
        else:
            assert await _names(table_name, ("name", "monitor_id")) == [
                (61, "shared", 60),
                (62, "shared-dup-62", 60),
            ]


# ---------------------------------------------------------------------------
# the constraint step, replayed through Alembic after the dedupe
# ---------------------------------------------------------------------------


async def test_constraint_step_rejects_duplicates_after_dedupe(
    pre_0063: list[int],
) -> None:
    """Replay ``upgrade()``'s constraint step and prove it is enforced.

    ``batch_alter_table`` is a pass-through on PostgreSQL and a
    copy-and-rebuild on SQLite, so this exercises the real Alembic
    implementation rather than a hand-written ``CREATE UNIQUE INDEX`` — and
    it can only succeed because the dedupe ran first. After it, a second row
    for an existing ``(org_id, name)`` / ``(monitor_id, name)`` pair fails at
    the database level (the backstop the API handlers translate into 409s)
    while a different name — and the same name under another org / on another
    monitor — still succeeds.
    """
    first_org, second_org = pre_0063
    async with AsyncSessionLocal() as db:
        third_org = Organization(
            name="Third Dedupe Org", slug="third-dedupe-org-180", plan="free", max_monitors=3
        )
        db.add(third_org)
        await db.commit()

    await _seed(
        [
            _monitor_row(101, first_org, "web"),
            _monitor_row(102, first_org, "web"),
            _monitor_row(103, second_org, "web"),
            _slo_row(111, first_org, 101, "availability"),
            _slo_row(112, first_org, 101, "availability"),
        ]
    )
    for table_name in MIGRATION.CONSTRAINTS:
        await _run_dedupe(table_name)

    def _add_constraints(sync_conn: Any) -> None:
        context = MigrationContext.configure(sync_conn)
        operations = Operations(context)
        for table_name, (constraint_name, key_columns) in MIGRATION.CONSTRAINTS.items():
            with operations.batch_alter_table(table_name) as batch_op:
                batch_op.create_unique_constraint(constraint_name, list(key_columns))

    async with engine.begin() as conn:
        await conn.run_sync(_add_constraints)

    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                Monitor.__table__.insert().values(
                    org_id=first_org, name="web", url="https://dup.example.com"
                )
            )

    # A different name for the same org, and the same name for another org,
    # are both still allowed — the constraint covers the pair, not the name.
    async with engine.begin() as conn:
        await conn.execute(
            Monitor.__table__.insert().values(
                org_id=first_org, name="api", url="https://api.example.com"
            )
        )
        await conn.execute(
            Monitor.__table__.insert().values(
                org_id=third_org.id, name="web", url="https://third.example.com"
            )
        )

    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                SloTarget.__table__.insert().values(
                    org_id=first_org, monitor_id=101, name="availability", target_pct=99.9
                )
            )

    # The same SLO name on another monitor is still allowed.
    async with engine.begin() as conn:
        await conn.execute(
            SloTarget.__table__.insert().values(
                org_id=first_org, monitor_id=102, name="availability", target_pct=99.5
            )
        )

    assert await _names("monitors", ("name",)) == [
        (101, "web"),
        (102, "web-dup-102"),
        (103, "web"),
        (104, "api"),
        (105, "web"),
    ]
    assert await _names("slo_targets", ("name", "monitor_id")) == [
        (111, "availability", 101),
        (112, "availability-dup-112", 101),
        (113, "availability", 102),
    ]
