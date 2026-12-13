"""Issue #151: migration 0059 renames duplicate-slug losers before constraining.

Migration 0057 (#137) could *delete* duplicate subscribers because the
table has an ``is_active`` column making the loser choice safe. None of the
four tables in #151 has one — monitor groups, runbooks, services and incident
templates are catalog/config entities where every row is live, and the losers
carry inbound FK data deletion would destroy (``incident_runbook_runs``
CASCADEs off runbooks, ``service_monitors``/``service_dependencies``/cost
items CASCADE off services, ``monitors.group_id`` is SET NULL off monitor
groups). Migration 0059 therefore *renames* each loser to a collision-safe
``<slug>-dup-<id>`` variant and deletes nothing; the oldest row of each
duplicate group keeps the original slug (first come, first served — the
handle anyone who linked it already resolves to).

Two properties are worth pinning down beyond "the migration runs":

* the rename rule is deterministic and collision-safe — a renamed row can
  never steal a slug another row legitimately holds (even ``web-dup-42``),
  never exceeds the column's 120 characters, and stays inside the API's
  slug charset (no ``--`` from truncation);
* the constraint step still works afterwards — the dedupe must make every
  ``(org_id, slug)`` pair unique or ``create_unique_constraint`` fails on a
  populated database.

Every test here executes the migration's own ``dedupe_table_slugs`` and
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
from app.models import (
    Base,
    IncidentTemplate,
    MonitorGroup,
    Organization,
    Runbook,
    Service,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0059_unique_org_slugs.py"

#: The four affected tables, by SQLAlchemy table object (insert helpers below).
TABLES: dict[str, Any] = {
    "monitor_groups": MonitorGroup.__table__,
    "runbooks": Runbook.__table__,
    "services": Service.__table__,
    "incident_templates": IncidentTemplate.__table__,
}


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location("pulsegrid_migration_0059", MIGRATION_PATH)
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
async def pre_0059() -> list[int]:
    """Rebuild the schema without the 0059 constraints; yield two org ids.

    This is the state ``upgrade()`` actually receives on a populated
    database: the pre-0059 tables, duplicates includable. The constraints
    are restored in ``finally`` so a failure here cannot leak into the rest
    of the suite (the ``client`` fixture recreates the schema from the
    models for every other test).
    """
    stripped: list[tuple[Any, UniqueConstraint]] = []
    for table in TABLES.values():
        uniques = [c for c in table.constraints if isinstance(c, UniqueConstraint)]
        for constraint in uniques:
            table.constraints.discard(constraint)
        stripped.extend((table, constraint) for constraint in uniques)
    try:
        async with engine.begin() as conn:
            await conn.run_sync(Base.metadata.drop_all)
            await conn.run_sync(Base.metadata.create_all)
        org_ids: list[int] = []
        async with AsyncSessionLocal() as db:
            for name, slug in (
                ("Dedupe Org", "dedupe-org"),
                ("Second Dedupe Org", "dedupe-org-2"),
            ):
                org = Organization(
                    name=name, slug=slug, plan="free", max_monitors=3
                )
                db.add(org)
                await db.commit()
                org_ids.append(org.id)
        yield org_ids
    finally:
        for table, constraint in stripped:
            table.constraints.add(constraint)


async def _seed(rows: list[dict[str, Any]]) -> None:
    """Insert raw rows (``table`` key selects the target) with explicit ids.

    Explicit ids keep the "oldest row wins" assertions deterministic — the
    migration's ``ORDER BY id`` reads as "seed order".
    """
    async with engine.begin() as conn:
        for row in rows:
            table_name: str = row.pop("table")
            await conn.execute(TABLES[table_name].insert().values(**row))


async def _run_dedupe(table_name: str) -> list[tuple[int, str, str]]:
    """Execute the migration's own dedupe function against the live schema."""

    def _dedupe(sync_conn: Any) -> list[tuple[int, str, str]]:
        return MIGRATION.dedupe_table_slugs(sync_conn, table_name)

    async with engine.begin() as conn:
        return await conn.run_sync(_dedupe)


async def _slugs(table_name: str) -> list[tuple[int, str]]:
    """``(id, slug)`` for every row of ``table_name``, ordered by id."""
    async with engine.begin() as conn:
        result = await conn.execute(
            text(f"SELECT id, slug FROM {table_name} ORDER BY id")
        )
        return [(row_id, slug) for row_id, slug in result.all()]


def _row(table_name: str, row_id: int, org_id: int, slug: str, name: str) -> dict[str, Any]:
    """One seed row, with the target table's extra NOT NULL column filled."""
    row: dict[str, Any] = {
        "table": table_name,
        "id": row_id,
        "org_id": org_id,
        "name": name,
        "slug": slug,
    }
    if table_name == "incident_templates":
        row["default_title"] = f"{slug} down"
    return row


# ---------------------------------------------------------------------------
# the revision chain and the models it has to agree with
# ---------------------------------------------------------------------------


def test_0059_chains_off_0058_and_is_the_sole_head() -> None:
    """A second head would leave ``alembic upgrade head`` ambiguous.

    Stated against the chain's *shape* (same rationale as the 0057 test):
    every migration added later legitimately moves the head, so what must
    stay true is a single linear list with exactly one head — and that
    ``0059`` sits directly on ``0058``.
    """
    assert MIGRATION.revision == "0059"
    assert MIGRATION.down_revision == "0058"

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
    assert "0058" in revision_ids, "0059's parent is missing from the chain"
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
        "the migration must cover exactly the four slug tables"
    )
    for table_name, model_table in (
        ("monitor_groups", MonitorGroup.__table__),
        ("runbooks", Runbook.__table__),
        ("services", Service.__table__),
        ("incident_templates", IncidentTemplate.__table__),
    ):
        uniques = [
            constraint
            for constraint in model_table.constraints
            if isinstance(constraint, UniqueConstraint)
        ]
        assert [(c.name, [col.name for col in c.columns]) for c in uniques] == [
            (MIGRATION.CONSTRAINTS[table_name], list(MIGRATION.CONSTRAINT_COLUMNS))
        ], f"{table_name} disagrees with the migration"


# ---------------------------------------------------------------------------
# the rename rule, executed as the migration executes it
# ---------------------------------------------------------------------------


async def test_dedupe_keeps_oldest_row_and_renames_every_loser(
    pre_0059: list[int],
) -> None:
    """Three rows sharing one slug: the oldest keeps it, the rest are renamed.

    Renames (not deletes) are the whole point: every row survives with its
    inbound links intact, and the contended handle stays with the row that
    existed first — the one anything already linking to it resolves to.
    """
    org_id = pre_0059[0]
    await _seed(
        [
            _row("monitor_groups", 11, org_id, "web", "Oldest Crew"),
            _row("monitor_groups", 12, org_id, "web", "Raced Crew"),
            _row("monitor_groups", 13, org_id, "web", "Raced Crew Again"),
            _row("monitor_groups", 14, org_id, "api", "Untouched Crew"),
        ]
    )

    renames = await _run_dedupe("monitor_groups")

    assert renames == [
        (12, "web", "web-dup-12"),
        (13, "web", "web-dup-13"),
    ]
    assert await _slugs("monitor_groups") == [
        (11, "web"),
        (12, "web-dup-12"),
        (13, "web-dup-13"),
        (14, "api"),
    ]


async def test_dedupe_partition_is_per_org(pre_0059: list[int]) -> None:
    """The same slug under two orgs is two independent groups.

    Tenant isolation on the rename rule: neither org's duplicate group may
    touch the other's rows, and each group's oldest row keeps the handle.
    """
    first_org, second_org = pre_0059
    await _seed(
        [
            _row("runbooks", 21, first_org, "shared", "First One"),
            _row("runbooks", 22, first_org, "shared", "Raced One"),
            _row("runbooks", 31, second_org, "shared", "Second One"),
            _row("runbooks", 32, second_org, "shared", "Raced Two"),
        ]
    )

    renames = await _run_dedupe("runbooks")

    assert renames == [
        (22, "shared", "shared-dup-22"),
        (32, "shared", "shared-dup-32"),
    ]
    assert await _slugs("runbooks") == [
        (21, "shared"),
        (22, "shared-dup-22"),
        (31, "shared"),
        (32, "shared-dup-32"),
    ]


async def test_dedupe_never_steals_another_rows_slug(pre_0059: list[int]) -> None:
    """A loser whose ``-dup-<id>`` candidate is taken gets a counter tail.

    Row 42 collides with row 30's *legitimate* slug ``web-dup-42`` (itself
    not a duplicate of anything): the rename must fall through to
    ``web-dup-42-2`` rather than evicting row 30 — every original pair is
    reserved before any rename is assigned.
    """
    org_id = pre_0059[0]
    await _seed(
        [
            _row("services", 20, org_id, "web", "First Web"),
            _row("services", 30, org_id, "web-dup-42", "Legacy Rename"),
            _row("services", 42, org_id, "web", "Raced Web"),
            _row("services", 43, org_id, "web", "Raced Web Again"),
        ]
    )

    renames = await _run_dedupe("services")

    assert renames == [
        (42, "web", "web-dup-42-2"),
        (43, "web", "web-dup-43"),
    ]
    assert await _slugs("services") == [
        (20, "web"),
        (30, "web-dup-42"),
        (42, "web-dup-42-2"),
        (43, "web-dup-43"),
    ]


async def test_dedupe_truncates_to_the_column_width(pre_0059: list[int]) -> None:
    """Renames never exceed ``String(120)`` and never emit ``--``.

    The stem is truncated to fit the tail within 120 characters, and
    trailing hyphens are stripped from the truncated part so the join with
    ``-dup-<id>`` cannot produce a double hyphen (outside the API's slug
    pattern) — the renamed row stays a well-formed handle.
    """
    org_id = pre_0059[0]
    plain_stem = "z" * 119
    hyphen_stem = "y" * 113 + "-" + "w" * 6  # exactly 120 chars, ends mid-word
    assert len(hyphen_stem) == 120
    await _seed(
        [
            _row("incident_templates", 6, org_id, plain_stem, "Keeper Plain"),
            _row("incident_templates", 7, org_id, plain_stem, "Loser Plain"),
            _row("incident_templates", 8, org_id, hyphen_stem, "Keeper Hyphen"),
            _row("incident_templates", 9, org_id, hyphen_stem, "Loser Hyphen"),
        ]
    )

    renames = await _run_dedupe("incident_templates")

    assert renames == [
        (7, plain_stem, "z" * 114 + "-dup-7"),
        (9, hyphen_stem, "y" * 113 + "-dup-9"),
    ]
    # 120 is a maximum (String(120)), not a target: stripping the truncated
    # part's trailing hyphen to avoid ``--`` can leave the result one
    # character short.
    assert len(renames[0][2]) == 120
    assert len(renames[1][2]) == 119
    for _, _, new_slug in renames:
        assert len(new_slug) <= 120
        assert "--" not in new_slug
    assert await _slugs("incident_templates") == [
        (6, plain_stem),
        (7, "z" * 114 + "-dup-7"),
        (8, hyphen_stem),
        (9, "y" * 113 + "-dup-9"),
    ]


async def test_dedupe_is_a_noop_when_unique_and_idempotent(
    pre_0059: list[int],
) -> None:
    """Clean tables are untouched, and a second pass changes nothing.

    The migration may be re-run against a database another node already
    deduped (or simply hold no duplicates); neither may rewrite a slug.
    """
    first_org, second_org = pre_0059
    await _seed(
        [
            _row("monitor_groups", 51, first_org, "web", "Web Crew"),
            _row("monitor_groups", 52, second_org, "web", "Same Handle, Other Org"),
            _row("monitor_groups", 53, first_org, "api", "Api Crew"),
        ]
    )

    assert await _run_dedupe("monitor_groups") == []
    before = await _slugs("monitor_groups")
    assert await _run_dedupe("monitor_groups") == []
    assert await _slugs("monitor_groups") == before
    assert before == [(51, "web"), (52, "web"), (53, "api")]


async def test_dedupe_runs_for_every_table_the_migration_names(
    pre_0059: list[int],
) -> None:
    """One duplicate pair per table, deduped through ``CONSTRAINTS`` itself.

    Pins the migration's table names to real tables (a typo would raise
    "no such table" here) and proves the rename rule is not
    table-specific.
    """
    org_id = pre_0059[0]
    for table_name in MIGRATION.CONSTRAINTS:
        await _seed(
            [
                _row(table_name, 61, org_id, "shared", f"Keeper {table_name}"),
                _row(table_name, 62, org_id, "shared", f"Loser {table_name}"),
            ]
        )

        renames = await _run_dedupe(table_name)

        assert renames == [(62, "shared", "shared-dup-62")], table_name
        assert await _slugs(table_name) == [(61, "shared"), (62, "shared-dup-62")]


# ---------------------------------------------------------------------------
# the constraint step, replayed through Alembic after the dedupe
# ---------------------------------------------------------------------------


async def test_constraint_step_rejects_duplicates_after_dedupe(
    pre_0059: list[int],
) -> None:
    """Replay ``upgrade()``'s constraint step and prove it is enforced.

    ``batch_alter_table`` is a pass-through on PostgreSQL and a
    copy-and-rebuild on SQLite, so this exercises the real Alembic
    implementation rather than a hand-written ``CREATE UNIQUE INDEX`` — and
    it can only succeed because the dedupe ran first. After it, a second row
    for an existing ``(org_id, slug)`` fails at the database level (the
    backstop the API handlers translate into 409s) while a different slug
    and the same slug under another org still succeed.
    """
    first_org, second_org = pre_0059
    for table_name in MIGRATION.CONSTRAINTS:
        await _seed(
            [
                _row(table_name, 101, first_org, "web", f"Keeper {table_name}"),
                _row(table_name, 102, first_org, "web", f"Loser {table_name}"),
            ]
        )
        await _run_dedupe(table_name)

    def _add_constraints(sync_conn: Any) -> None:
        context = MigrationContext.configure(sync_conn)
        operations = Operations(context)
        for table_name, constraint_name in MIGRATION.CONSTRAINTS.items():
            with operations.batch_alter_table(table_name) as batch_op:
                batch_op.create_unique_constraint(
                    constraint_name, list(MIGRATION.CONSTRAINT_COLUMNS)
                )

    async with engine.begin() as conn:
        await conn.run_sync(_add_constraints)

    table = MonitorGroup.__table__
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                table.insert().values(
                    org_id=first_org, name="Duplicate", slug="web"
                )
            )

    # A different slug for the same org, and the same slug for another org,
    # are both still allowed — the constraint covers the pair, not the slug.
    async with engine.begin() as conn:
        await conn.execute(
            table.insert().values(org_id=first_org, name="Other", slug="api")
        )
        await conn.execute(
            table.insert().values(org_id=second_org, name="Foreign", slug="web")
        )

    assert await _slugs("monitor_groups") == [
        (101, "web"),
        (102, "web-dup-102"),
        (103, "api"),
        (104, "web"),
    ]
