"""Migration tests for #154's 0061: dedupe-then-constrain on
``sla_policies`` and ``incident_roles``.

``create_unique_constraint`` alone **fails** on a populated database that
already holds duplicates — and the race #154 describes is exactly what puts
duplicates there. So 0061 deletes the losers (oldest row per pair survives)
and only then adds ``uq_sla_policies_pair`` / ``uq_incident_roles_pair``.
These tests execute the migration's own functions against the live schema,
in the order ``upgrade()`` runs them, and pin:

* the revision chain (``0061`` directly off ``0060``, still exactly one
  head — a second head would leave ``alembic upgrade head`` ambiguous);
* models ↔ migration agreement (``create_all`` and the migration must build
  the same invariant, or a schema created one way and migrated the other
  silently loses the backstop the handlers' 409 translation depends on);
* the delete rule, including the two documented residuals (a duplicate
  policy group's disagreeing targets, and a duplicate role group's
  different assignee — the oldest row's values win);
* the **under-delivery guarantee**: the rule deletes a row only when a
  strictly older row already holds the same pair, so no org ever loses its
  only policy for a severity and no incident ever loses its only assignment
  for a role (an alerting path that silently drops its only target is a
  missed page — this migration structurally cannot do that);
* idempotence (a clean or already-deduped database is untouched);
* the constraint step replayed through Alembic's ``batch_alter_table`` —
  the real implementation, not a hand-written ``CREATE UNIQUE INDEX`` —
  which can only succeed because the dedupe ran first.

Mirrors ``tests/test_issue153_migration_dedup.py``; every test here fails at
the unfixed head (no ``0061`` file to load, no ``CONSTRAINTS``/
``CONSTRAINT_COLUMNS``/``dedupe_table_pairs`` to execute, and no constraint
for the replay step to prove).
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
    Incident,
    IncidentRole,
    Organization,
    SlaPolicy,
    User,
)

BACKEND_DIR = Path(__file__).resolve().parents[1]
VERSIONS_DIR = BACKEND_DIR / "alembic" / "versions"
MIGRATION_PATH = VERSIONS_DIR / "0061_unique_sla_incident_roles.py"

#: The two affected tables, by SQLAlchemy table object.
TABLES: dict[str, Any] = {
    "sla_policies": SlaPolicy.__table__,
    "incident_roles": IncidentRole.__table__,
}


def _load_migration() -> Any:
    """Import the revision module (module-level statements only, no DB)."""
    spec = importlib.util.spec_from_file_location(
        "pulsegrid_migration_0061", MIGRATION_PATH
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
async def pre_0061() -> dict[str, list[int]]:
    """Rebuild the schema without the 0061 constraints; seed parent rows.

    This is the state ``upgrade()`` actually receives on a populated
    database: the pre-0061 tables, duplicates includable, with the real
    parent rows (orgs, users, incidents) the two tables' foreign keys point
    at. Yields ``{"orgs", "users", "incidents"}`` id lists. The constraints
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
        ids: dict[str, list[int]] = {"orgs": [], "users": [], "incidents": []}
        async with AsyncSessionLocal() as db:
            for name, slug in (
                ("Dedupe Org", "dedupe-org-154"),
                ("Second Dedupe Org", "dedupe-org-2-154"),
            ):
                org = Organization(name=name, slug=slug, plan="free", max_monitors=3)
                db.add(org)
                await db.commit()
                ids["orgs"].append(org.id)
            # Users are global in this schema (``memberships`` link them to
            # orgs), so the fixture's two users need no org of their own.
            for email in ("keeper-154@test.io", "second-154@test.io"):
                user = User(
                    email=email, hashed_password="not-a-real-hash", full_name=email
                )
                db.add(user)
                await db.commit()
                ids["users"].append(user.id)
            for org_id, title in (
                (ids["orgs"][0], "Dedupe Incident 154"),
                (ids["orgs"][1], "Second Dedupe Incident 154"),
            ):
                incident = Incident(org_id=org_id, title=title)
                db.add(incident)
                await db.commit()
                ids["incidents"].append(incident.id)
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

    ``ids`` supplies the parent-row ids (orgs/incidents/users) so every
    table's rows satisfy its foreign keys.
    """
    if table_name == "sla_policies":
        return [
            {
                "table": table_name,
                "id": first_id,
                "org_id": ids["orgs"][0],
                "severity": "critical",
            },
            {
                "table": table_name,
                "id": second_id,
                "org_id": ids["orgs"][0],
                "severity": "critical",
            },
        ]
    return [
        {
            "table": table_name,
            "id": first_id,
            "incident_id": ids["incidents"][0],
            "user_id": ids["users"][0],
            "role": "commander",
        },
        {
            "table": table_name,
            "id": second_id,
            "incident_id": ids["incidents"][0],
            "user_id": ids["users"][0],
            "role": "commander",
        },
    ]


# ---------------------------------------------------------------------------
# the revision chain and the models it has to agree with
# ---------------------------------------------------------------------------


def test_0061_chains_off_0060_and_is_the_sole_head() -> None:
    """A second head would leave ``alembic upgrade head`` ambiguous.

    Stated against the chain's *shape* (same rationale as the 0057/0059/0060
    tests): every migration added later legitimately moves the head, so what
    must stay true is a single linear list with exactly one head — and that
    ``0061`` sits directly on ``0060``.
    """
    assert MIGRATION.revision == "0061"
    assert MIGRATION.down_revision == "0060"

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
    assert "0060" in revision_ids, "0061's parent is missing from the chain"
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
    silently loses the backstop the API handlers' 409 translation depends
    on.
    """
    assert set(MIGRATION.CONSTRAINTS) == set(TABLES), (
        "the migration must cover exactly the SLA-policy and incident-role tables"
    )
    for table_name, model_table in (
        ("sla_policies", SlaPolicy.__table__),
        ("incident_roles", IncidentRole.__table__),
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


async def test_dedupe_deletes_losers_and_keeps_oldest_policy(
    pre_0061: dict[str, list[int]],
) -> None:
    """Three policy rows over two (org, severity) pairs: each pair's oldest
    row survives.

    Deletion (not a rename) is the whole point: renaming is unavailable
    because the constraint is on the pair itself — a duplicate ``critical``
    policy has no distinct second value to become — and nothing in the
    schema references these tables' row ids.
    """
    ids = pre_0061
    org1, org2 = ids["orgs"][0], ids["orgs"][1]
    await _seed(
        [
            {"table": "sla_policies", "id": 11, "org_id": org1, "severity": "critical"},
            {"table": "sla_policies", "id": 12, "org_id": org1, "severity": "critical"},
            {"table": "sla_policies", "id": 13, "org_id": org1, "severity": "major"},
            {"table": "sla_policies", "id": 14, "org_id": org2, "severity": "critical"},
        ]
    )

    deleted = await _run_dedupe("sla_policies")

    assert deleted == [12]
    # Same org, different severity, and the same severity under another org,
    # are distinct pairs and all survive.
    assert await _rows("sla_policies") == [
        (11, org1, "critical"),
        (13, org1, "major"),
        (14, org2, "critical"),
    ]


async def test_dedupe_keeps_oldest_role_and_its_pair(
    pre_0061: dict[str, list[int]],
) -> None:
    """Three role rows over two (incident, role) pairs: each pair's oldest
    row survives, including a different role on the same incident and the
    same role on another incident."""
    ids = pre_0061
    inc1, inc2 = ids["incidents"][0], ids["incidents"][1]
    user1 = ids["users"][0]
    await _seed(
        [
            {
                "table": "incident_roles",
                "id": 21,
                "incident_id": inc1,
                "user_id": user1,
                "role": "commander",
            },
            {
                "table": "incident_roles",
                "id": 22,
                "incident_id": inc1,
                "user_id": user1,
                "role": "commander",
            },
            {
                "table": "incident_roles",
                "id": 23,
                "incident_id": inc1,
                "user_id": user1,
                "role": "comms",
            },
            {
                "table": "incident_roles",
                "id": 24,
                "incident_id": inc2,
                "user_id": user1,
                "role": "commander",
            },
        ]
    )

    deleted = await _run_dedupe("incident_roles")

    assert deleted == [22]
    assert await _rows("incident_roles") == [
        (21, inc1, "commander"),
        (23, inc1, "comms"),
        (24, inc2, "commander"),
    ]


async def test_dedupe_keeps_oldest_policy_and_its_targets(
    pre_0061: dict[str, list[int]],
) -> None:
    """A duplicate policy group with disagreeing targets: the oldest wins.

    Pins the documented residual — the loser's ``ack_target_minutes`` /
    ``resolve_target_minutes`` are real data that deletion loses, so the
    rule is stated rather than implied. The survivor keeps its own values
    (first come, first served, the same rule the delete itself applies); the
    org recovers its intended numbers with a PATCH, no migration.
    """
    ids = pre_0061
    org1 = ids["orgs"][0]
    await _seed(
        [
            {
                "table": "sla_policies",
                "id": 31,
                "org_id": org1,
                "severity": "critical",
                "ack_target_minutes": 15,
                "resolve_target_minutes": 120,
            },
            {
                "table": "sla_policies",
                "id": 32,
                "org_id": org1,
                "severity": "critical",
                "ack_target_minutes": 5,
                "resolve_target_minutes": 30,
            },
        ]
    )

    deleted = await _run_dedupe("sla_policies")

    assert deleted == [32]
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT id, org_id, severity, ack_target_minutes, "
                "resolve_target_minutes FROM sla_policies ORDER BY id"
            )
        )
        assert result.all() == [(31, org1, "critical", 15, 120)]


async def test_dedupe_keeps_oldest_role_and_its_assignee(
    pre_0061: dict[str, list[int]],
) -> None:
    """A duplicate role group naming DIFFERENT users: the oldest assignee
    keeps the role.

    The second documented residual, and the reason this migration deletes
    rather than "merges": two live ``commander`` rows are precisely the
    contract violation (#154 — a later DELETE of one leaves the other
    standing), so the loser's assignee is recovered through the documented
    reassign flow (delete-then-assign) instead of by keeping both rows.
    """
    ids = pre_0061
    inc1 = ids["incidents"][0]
    user1, user2 = ids["users"][0], ids["users"][1]
    await _seed(
        [
            {
                "table": "incident_roles",
                "id": 41,
                "incident_id": inc1,
                "user_id": user1,
                "role": "commander",
            },
            {
                "table": "incident_roles",
                "id": 42,
                "incident_id": inc1,
                "user_id": user2,
                "role": "commander",
            },
        ]
    )

    deleted = await _run_dedupe("incident_roles")

    assert deleted == [42]
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT id, incident_id, user_id, role FROM incident_roles "
                "ORDER BY id"
            )
        )
        assert result.all() == [(41, inc1, user1, "commander")]


async def test_dedupe_never_deletes_the_only_row_of_a_pair(
    pre_0061: dict[str, list[int]],
) -> None:
    """The under-delivery guarantee: a clean pair is never a loser.

    A row is deleted only when a strictly older row already holds the same
    pair, so every group keeps at least one survivor. Neither table has an
    ``is_active`` flag, and this is the property that matters for an
    alerting path: after the migration an org still has a policy for every
    severity it had one for, and an incident still has an assignment for
    every role it had one for — the metrics sweep keeps finding a target and
    keeps paging. (Contrast a dedupe that dropped the only ACTIVE row: that
    is a silently missed page.)
    """
    ids = pre_0061
    org1, org2 = ids["orgs"][0], ids["orgs"][1]
    inc1, inc2 = ids["incidents"][0], ids["incidents"][1]
    user1 = ids["users"][0]
    await _seed(
        [
            {"table": "sla_policies", "id": 51, "org_id": org1, "severity": "critical"},
            {"table": "sla_policies", "id": 52, "org_id": org1, "severity": "major"},
            {"table": "sla_policies", "id": 53, "org_id": org2, "severity": "critical"},
            {
                "table": "incident_roles",
                "id": 61,
                "incident_id": inc1,
                "user_id": user1,
                "role": "commander",
            },
            {
                "table": "incident_roles",
                "id": 62,
                "incident_id": inc1,
                "user_id": user1,
                "role": "comms",
            },
            {
                "table": "incident_roles",
                "id": 63,
                "incident_id": inc2,
                "user_id": user1,
                "role": "commander",
            },
        ]
    )

    assert await _run_dedupe("sla_policies") == []
    assert await _run_dedupe("incident_roles") == []
    assert len(await _rows("sla_policies")) == 3
    assert len(await _rows("incident_roles")) == 3


async def test_dedupe_is_a_noop_when_unique_and_idempotent(
    pre_0061: dict[str, list[int]],
) -> None:
    """Clean tables are untouched, and a second pass changes nothing.

    The migration may be re-run against a database another node already
    deduped (or simply hold no duplicates); neither may delete a row.
    """
    ids = pre_0061
    org1 = ids["orgs"][0]
    await _seed(
        [
            {"table": "sla_policies", "id": 71, "org_id": org1, "severity": "critical"},
            {"table": "sla_policies", "id": 72, "org_id": org1, "severity": "major"},
        ]
    )

    assert await _run_dedupe("sla_policies") == []
    before = await _rows("sla_policies")
    assert await _run_dedupe("sla_policies") == []
    assert await _rows("sla_policies") == before
    assert before == [(71, org1, "critical"), (72, org1, "major")]


async def test_dedupe_runs_for_every_table_the_migration_names(
    pre_0061: dict[str, list[int]],
) -> None:
    """One duplicate pair per table, deduped through ``CONSTRAINTS`` itself.

    Pins the migration's table names to real tables (a typo would raise
    "no such table" here) and proves the delete rule is not
    table-specific.
    """
    ids = pre_0061
    for table_name in MIGRATION.CONSTRAINTS:
        await _seed(_duplicate_rows(table_name, 81, 82, ids))

        deleted = await _run_dedupe(table_name)

        assert deleted == [82], table_name
        assert len(await _rows(table_name)) == 1, table_name


# ---------------------------------------------------------------------------
# the constraint step, replayed through Alembic after the dedupe
# ---------------------------------------------------------------------------


async def test_constraint_step_rejects_duplicates_after_dedupe(
    pre_0061: dict[str, list[int]],
) -> None:
    """Replay ``upgrade()``'s constraint step and prove it is enforced.

    ``batch_alter_table`` is a pass-through on PostgreSQL and a
    copy-and-rebuild on SQLite, so this exercises the real Alembic
    implementation rather than a hand-written ``CREATE UNIQUE INDEX`` — and
    it can only succeed because the dedupe ran first. After it, a second row
    for an existing pair fails at the database level (the backstop the API
    handlers translate into 409s) while a genuinely distinct pair still
    succeeds: another severity in the same org, and another role on the same
    incident (plus the same role on a different incident).
    """
    ids = pre_0061
    for table_name in MIGRATION.CONSTRAINTS:
        await _seed(_duplicate_rows(table_name, 91, 92, ids))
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

    org1, org2 = ids["orgs"][0], ids["orgs"][1]
    inc1, inc2 = ids["incidents"][0], ids["incidents"][1]
    user1 = ids["users"][0]

    # sla_policies: the raced duplicate is now rejected at the database
    # level; another severity in the same org, and the same severity in
    # another org, are not.
    policy_table = SlaPolicy.__table__
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                policy_table.insert().values(org_id=org1, severity="critical")
            )
    async with engine.begin() as conn:
        await conn.execute(
            policy_table.insert().values(org_id=org1, severity="minor")
        )
        await conn.execute(
            policy_table.insert().values(org_id=org2, severity="critical")
        )

    # incident_roles: same for the raced assignment; a different role on the
    # same incident and the same role on another incident are distinct pairs.
    role_table = IncidentRole.__table__
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                role_table.insert().values(
                    incident_id=inc1, user_id=user1, role="commander"
                )
            )
    async with engine.begin() as conn:
        await conn.execute(
            role_table.insert().values(
                incident_id=inc1, user_id=user1, role="scribe"
            )
        )
        await conn.execute(
            role_table.insert().values(
                incident_id=inc2, user_id=user1, role="commander"
            )
        )

    # The deduped-oldest row (id 91) still holds its pair, and the new
    # distinct-pair rows were added. Their ids are the allocator's choice
    # (batch mode's copy-and-rebuild frees 92 for reuse), so the assertions
    # pin pair content, not the id.
    policy_by_id = {
        row_id: (org, severity) for row_id, org, severity in await _rows("sla_policies")
    }
    assert policy_by_id[91] == (org1, "critical")
    assert (org1, "minor") in policy_by_id.values()
    assert (org2, "critical") in policy_by_id.values()

    role_by_id = {
        row_id: (incident, role)
        for row_id, incident, role in await _rows("incident_roles")
    }
    assert role_by_id[91] == (inc1, "commander")
    assert (inc1, "scribe") in role_by_id.values()
    assert (inc2, "commander") in role_by_id.values()
