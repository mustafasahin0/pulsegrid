"""Issue #180: config import fails closed on ambiguous stored names.

The importer resolves monitors by name (``{name: Monitor}``) and SLOs by
``(monitor_id, name)``. On a database that predates migration 0063 (or was
seeded around the API guards) those dicts collapse duplicate names and the
import silently updates whichever row the unordered query kept last — the
arbitrary-row bug this issue reports.

Fix: the importer computes the ambiguous names/keys from the STORED rows up
front, drops them from the lookups, and reports every spec that resolves
against one as a per-item ``error`` — the row(s) stay unchanged and the rest
of the payload still applies (the #157 error-item pattern). Dry runs preview
the plan identically. Payload-internal duplicates (#144 — the same name twice
in one payload) are unaffected: they resolve against the row an earlier spec
created, which is exactly one row.

The duplicate rows cannot exist under the new constraints, so the fixture
strips them from the model metadata BEFORE the ``client`` fixture's
``create_all`` runs — that fixture recreates the schema from the metadata
for every test, so requesting ``legacy_schema`` first in the signature
materializes the constraint-free (pre-0063) schema the importer must handle.
The constraints are restored in ``finally`` so a failure cannot leak into
the rest of the suite.

Covers:
- apply: ambiguous monitor name → error item, BOTH rows unchanged, the rest
  of the payload still applies
- dry run: the same plan previews identically (error item, nothing written)
- apply: ambiguous SLO name on one monitor → error item, both SLOs unchanged
- apply: an SLO spec referencing an ambiguous monitor name → error item
  (not a misleading "not found")
- control: a unique name still updates its row (the guard does not over-reach)
- control: payload-internal duplicate names still resolve (#144 preserved)
"""

from typing import Any

import pytest_asyncio
from sqlalchemy import UniqueConstraint, select, text

from app.core.database import AsyncSessionLocal, engine
from app.models import Monitor, Organization, SloTarget

IMPORT = "/api/v1/config/import"

AMBIGUOUS_MONITOR_DETAIL = (
    "Multiple existing monitors share this name — "
    "rename or delete the duplicates before importing"
)
AMBIGUOUS_SLO_DETAIL = (
    "Multiple SLOs with this name already exist on this monitor — "
    "rename or delete the duplicates before importing"
)
AMBIGUOUS_MONITOR_REF_DETAIL = (
    "Multiple existing monitors share the name 'web' — "
    "rename or delete the duplicates before importing"
)

#: The two constraints migration 0063 adds, by table object and name.
_CONSTRAINTS: tuple[tuple[Any, str], ...] = (
    (Monitor.__table__, "uq_monitors_org_name"),
    (SloTarget.__table__, "uq_slo_targets_monitor_name"),
)


@pytest_asyncio.fixture
async def legacy_schema():
    """Strip the 0063 unique constraints from the model metadata.

    Request this fixture BEFORE ``auth_client``/``org_id`` in the test
    signature: the ``client`` fixture (a dependency of ``auth_client``)
    recreates the schema from the metadata, so the strip must land before
    that ``create_all`` for the constraint-free — i.e. pre-0063 — schema to
    materialize. If the order ever changes, seeding the duplicate rows below
    raises ``IntegrityError`` loudly instead of passing silently.

    This is the state ``import_config`` actually receives on a database that
    predates migration 0063: duplicate names are legal underneath. The
    constraints are restored in ``finally`` so a failure here cannot leak
    into the rest of the suite.
    """
    stripped: list[tuple[Any, UniqueConstraint]] = []
    for table, constraint_name in _CONSTRAINTS:
        for constraint in list(table.constraints):
            if (
                isinstance(constraint, UniqueConstraint)
                and constraint.name == constraint_name
            ):
                table.constraints.discard(constraint)
                stripped.append((table, constraint))
    assert len(stripped) == len(_CONSTRAINTS), (
        "expected exactly the two 0063 constraints to strip"
    )
    try:
        yield
    finally:
        for table, constraint in stripped:
            table.constraints.add(constraint)


@pytest_asyncio.fixture
async def org_id(auth_client: Any) -> int:
    """The id of the org ``auth_client`` registered (fixture order matters)."""
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )


async def _seed_monitor(org_id: int, name: str, url: str) -> int:
    """Insert a monitor row directly (pre-0063: duplicates are legal).

    Returns the inserted row's own primary key — never a re-select by name:
    duplicate names are the whole point of this fixture, so a name-keyed
    select would return the FIRST match for every call.
    """
    async with engine.begin() as conn:
        result = await conn.execute(
            Monitor.__table__.insert().values(org_id=org_id, name=name, url=url)
        )
        return result.inserted_primary_key[0]


async def _seed_slo(org_id: int, monitor_id: int, name: str, target_pct: float) -> int:
    """Insert an SLO row directly (pre-0063: duplicates are legal).

    Same primary-key caveat as :func:`_seed_monitor`.
    """
    async with engine.begin() as conn:
        result = await conn.execute(
            SloTarget.__table__.insert().values(
                org_id=org_id,
                monitor_id=monitor_id,
                name=name,
                target_pct=target_pct,
            )
        )
        return result.inserted_primary_key[0]


async def _monitor_snapshot(org_id: int) -> list[tuple[int, str, str]]:
    """``(id, name, url)`` for every monitor of the org, ordered by id."""
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT id, name, url FROM monitors WHERE org_id = :org_id ORDER BY id"
            ),
            {"org_id": org_id},
        )
        return [(row_id, name, url) for row_id, name, url in result.all()]


async def _slo_snapshot(monitor_id: int) -> list[tuple[int, str, float]]:
    """``(id, name, target_pct)`` for every SLO of a monitor, ordered by id."""
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                "SELECT id, name, target_pct FROM slo_targets "
                "WHERE monitor_id = :mid ORDER BY id"
            ),
            {"mid": monitor_id},
        )
        return [(row_id, name, pct) for row_id, name, pct in result.all()]


async def _import_cfg(auth_client: Any, payload: dict) -> dict:
    resp = await auth_client.post(IMPORT, json=payload)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _item(result: dict, kind: str, name: str) -> dict | None:
    for item in result["items"]:
        if item["kind"] == kind and item["name"] == name:
            return item
    return None


# ---------------------------------------------------------------------------
# monitor-level ambiguity
# ---------------------------------------------------------------------------


async def test_apply_ambiguous_monitor_name_is_error_rows_unchanged(
    legacy_schema, auth_client, org_id: int
) -> None:
    """Two stored "web" monitors: the spec errors, neither row is touched.

    At the unfixed head the dict comprehension keeps whichever row the
    unordered query returns last and the import rewrites THAT row — silent
    data corruption on an arbitrary monitor. The fix reports the spec and
    leaves both rows exactly as they were.
    """
    first_id = await _seed_monitor(org_id, "web", "https://first.example.com")
    second_id = await _seed_monitor(org_id, "web", "https://second.example.com")

    result = await _import_cfg(
        auth_client,
        {
            "dry_run": False,
            "name": "ambiguity",
            "monitors": [
                {"name": "web", "url": "https://rewritten.example.com"},
                {"name": "fresh", "url": "https://fresh.example.com"},
            ],
            "slos": [],
        },
    )

    item = _item(result, "monitor", "web")
    assert item is not None
    assert item["action"] == "error"
    assert item["detail"] == AMBIGUOUS_MONITOR_DETAIL
    # The rest of the payload still applies.
    assert _item(result, "monitor", "fresh")["action"] == "create"
    # Neither ambiguous row was rewritten; only the new one was added.
    after = await _monitor_snapshot(org_id)
    assert (first_id, "web", "https://first.example.com") in after
    assert (second_id, "web", "https://second.example.com") in after
    assert len(after) == 3


async def test_dry_run_previews_ambiguity_identically(
    legacy_schema, auth_client, org_id: int
) -> None:
    """A dry run reports the same error item and writes nothing."""
    await _seed_monitor(org_id, "web", "https://first.example.com")
    await _seed_monitor(org_id, "web", "https://second.example.com")
    before = await _monitor_snapshot(org_id)

    result = await _import_cfg(
        auth_client,
        {
            "dry_run": True,
            "name": "ambiguity-preview",
            "monitors": [{"name": "web", "url": "https://rewritten.example.com"}],
            "slos": [],
        },
    )

    item = _item(result, "monitor", "web")
    assert item is not None
    assert item["action"] == "error"
    assert item["detail"] == AMBIGUOUS_MONITOR_DETAIL
    assert result["dry_run"] is True
    assert result["snapshot_id"] is None
    assert await _monitor_snapshot(org_id) == before


async def test_control_unique_name_still_updates(
    legacy_schema, auth_client, org_id: int
) -> None:
    """A unique stored name is still resolved and updated (no over-reach)."""
    monitor_id = await _seed_monitor(org_id, "web", "https://first.example.com")

    result = await _import_cfg(
        auth_client,
        {
            "dry_run": False,
            "name": "control",
            "monitors": [{"name": "web", "url": "https://rewritten.example.com"}],
            "slos": [],
        },
    )

    assert _item(result, "monitor", "web")["action"] == "update"
    async with engine.begin() as conn:
        url = await conn.scalar(
            text("SELECT url FROM monitors WHERE id = :mid"), {"mid": monitor_id}
        )
    assert url == "https://rewritten.example.com"


async def test_payload_internal_duplicates_still_resolve(
    legacy_schema, auth_client, org_id: int
) -> None:
    """#144 preserved: the same name twice in one payload is NOT ambiguity.

    Both specs resolve against the single row the first spec creates — the
    pre-existing intended behavior. The ambiguity guard only looks at STORED
    rows, so a clean database with a self-duplicated payload imports fine.
    """
    result = await _import_cfg(
        auth_client,
        {
            "dry_run": False,
            "name": "payload-dup",
            "monitors": [
                {"name": "web", "url": "https://first.example.com"},
                {"name": "web", "url": "https://second.example.com"},
            ],
            "slos": [],
        },
    )

    # First spec creates, second updates the row it created.
    actions = [
        item["action"] for item in result["items"] if item["kind"] == "monitor"
    ]
    assert actions == ["create", "update"]
    async with engine.begin() as conn:
        rows = await conn.execute(
            text("SELECT name, url FROM monitors WHERE org_id = :oid ORDER BY id"),
            {"oid": org_id},
        )
        assert rows.all() == [("web", "https://second.example.com")]


# ---------------------------------------------------------------------------
# SLO-level ambiguity
# ---------------------------------------------------------------------------


async def test_apply_ambiguous_slo_name_is_error_rows_unchanged(
    legacy_schema, auth_client, org_id: int
) -> None:
    """Two stored SLOs named "availability" on one monitor: error, untouched.

    Without the guard the ``(monitor_id, name)`` dict collapses them and the
    import updates an arbitrary SLO; with it, every spec for the ambiguous
    name errors and both rows keep their values.
    """
    monitor_id = await _seed_monitor(org_id, "web", "https://web.example.com")
    first_slo = await _seed_slo(org_id, monitor_id, "availability", 99.9)
    second_slo = await _seed_slo(org_id, monitor_id, "availability", 99.5)

    result = await _import_cfg(
        auth_client,
        {
            "dry_run": False,
            "name": "slo-ambiguity",
            "monitors": [],
            "slos": [
                {"monitor": "web", "name": "availability", "target_pct": 99.0},
            ],
        },
    )

    item = _item(result, "slo", "availability")
    assert item is not None
    assert item["action"] == "error"
    assert item["detail"] == AMBIGUOUS_SLO_DETAIL
    assert await _slo_snapshot(monitor_id) == [
        (first_slo, "availability", 99.9),
        (second_slo, "availability", 99.5),
    ]


async def test_apply_ambiguous_monitor_reference_is_error(
    legacy_schema, auth_client, org_id: int
) -> None:
    """An SLO spec naming an ambiguous monitor errors (not "not found").

    The ambiguous name was dropped from the lookup, so without the dedicated
    branch it would masquerade as ``Monitor 'web' not found`` — a misleading
    message for rows that plainly exist.
    """
    await _seed_monitor(org_id, "web", "https://first.example.com")
    await _seed_monitor(org_id, "web", "https://second.example.com")

    result = await _import_cfg(
        auth_client,
        {
            "dry_run": False,
            "name": "slo-ref-ambiguity",
            "monitors": [],
            "slos": [
                {"monitor": "web", "name": "availability", "target_pct": 99.9},
            ],
        },
    )

    item = _item(result, "slo", "availability")
    assert item is not None
    assert item["action"] == "error"
    assert item["detail"] == AMBIGUOUS_MONITOR_REF_DETAIL


async def test_control_unique_slo_name_still_updates(
    legacy_schema, auth_client, org_id: int
) -> None:
    """A unique (monitor, name) pair is still resolved and updated."""
    monitor_id = await _seed_monitor(org_id, "web", "https://web.example.com")
    slo_id = await _seed_slo(org_id, monitor_id, "availability", 99.9)

    result = await _import_cfg(
        auth_client,
        {
            "dry_run": False,
            "name": "slo-control",
            "monitors": [],
            "slos": [
                {"monitor": "web", "name": "availability", "target_pct": 99.5},
            ],
        },
    )

    assert _item(result, "slo", "availability")["action"] == "update"
    assert await _slo_snapshot(monitor_id) == [(slo_id, "availability", 99.5)]
