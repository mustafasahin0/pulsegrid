"""Issue #180: monitor names (per org) and SLO names (per monitor) are unique.

The config-as-code importer resolves monitors by name (``{name: Monitor}``)
and SLOs by ``(monitor_id, name)``. Duplicate names make those lookups hit an
*arbitrary* row — the unordered query result decides which monitor gets
rewritten on import. The routers now gate name writes with the same
check-then-act probe as the #151 slug guards (``_monitor_name_taken`` /
``_slo_name_taken``) and translate the resulting ``IntegrityError`` into a
409; migration 0063 adds ``UniqueConstraint(org_id, name)`` to ``monitors``
and ``UniqueConstraint(monitor_id, name)`` to ``slo_targets`` (the models
mirror both) as the real gate.

SQLite serializes writes (``tests/conftest.py`` forces in-memory SQLite), so
a "two concurrent creates race" test would pass at the unfixed head and prove
nothing. These tests instead FORCE the state the race leaves behind: the
winner's row is committed up front (directly, bypassing the API) and the
handler's probe is blinded (monkeypatched to miss the committed winner) —
exactly what the losing racer sees. The unique constraint must then turn the
duplicate INSERT/UPDATE into a 409. At the unfixed head (no constraint, no
translation) the blinded probe lets the duplicate through with a 201/200, so
every race test below fails there.

The migration's dedupe-first rule lives in
``tests/test_issue180_migration_dedup.py``; the importer's ambiguity handling
lives in ``tests/test_issue180_config_import_ambiguity.py``.
"""

from __future__ import annotations

import importlib
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import UniqueConstraint, select, text
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal, engine
from app.models import Monitor, Organization, SloTarget

MONITOR_CONFLICT = "A monitor with this name already exists in your organization"
SLO_CONFLICT = "An SLO with this name already exists on this monitor"


async def _blinded_monitor_name_taken(
    db: Any, org_id: int, name: str, *, exclude_id: int | None = None
) -> bool:
    """Stand-in for a probe that missed a concurrently committed winner.

    The signature mirrors ``monitors._monitor_name_taken`` so it can be
    monkeypatched over the real one; returning ``False`` reproduces the
    losing racer's view of the database at probe time.
    """
    return False


async def _blinded_slo_name_taken(
    db: Any, monitor_id: int, name: str, *, exclude_id: int | None = None
) -> bool:
    """Blinded stand-in for ``slos._slo_name_taken`` (see above)."""
    return False


@pytest_asyncio.fixture
async def org_id(auth_client: Any) -> Any:
    """The id of the org ``auth_client`` registered (fixture order matters)."""
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )


async def _seed_monitor(
    org_id: int, name: str, *, url: str = "https://example.com", is_active: bool = True
) -> int:
    """Insert a monitor row directly; return its id (the race winner)."""
    async with engine.begin() as conn:
        await conn.execute(
            Monitor.__table__.insert().values(
                org_id=org_id, name=name, url=url, is_active=is_active
            )
        )
        return await conn.scalar(
            select(Monitor.id).where(Monitor.org_id == org_id, Monitor.name == name)
        )


async def _seed_slo(org_id: int, monitor_id: int, name: str) -> int:
    """Insert an SLO row directly; return its id (the race winner)."""
    async with engine.begin() as conn:
        await conn.execute(
            SloTarget.__table__.insert().values(
                org_id=org_id,
                monitor_id=monitor_id,
                name=name,
                target_pct=99.9,
            )
        )
        return await conn.scalar(
            select(SloTarget.id).where(
                SloTarget.monitor_id == monitor_id, SloTarget.name == name
            )
        )


async def _create_monitor(auth_client: Any, name: str, **overrides) -> dict:
    payload = {"name": name, "url": f"https://{name.lower().replace(' ', '-')}.test.io/health"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _monitor_rows(org_id: int) -> list[tuple[int, str]]:
    """``(id, name)`` for every monitor of the org, ordered by id."""
    async with engine.begin() as conn:
        result = await conn.execute(
            text("SELECT id, name FROM monitors WHERE org_id = :org_id ORDER BY id"),
            {"org_id": org_id},
        )
        return [(row_id, name) for row_id, name in result.all()]


async def _slo_rows(monitor_id: int) -> list[tuple[int, str]]:
    """``(id, name)`` for every SLO of a monitor, ordered by id."""
    async with engine.begin() as conn:
        result = await conn.execute(
            text("SELECT id, name FROM slo_targets WHERE monitor_id = :mid ORDER BY id"),
            {"mid": monitor_id},
        )
        return [(row_id, name) for row_id, name in result.all()]


# ---------------------------------------------------------------------------
# the constraints themselves (create_all in tests, migration 0063 in production)
# ---------------------------------------------------------------------------


def test_models_declare_the_unique_constraints() -> None:
    """Name uniqueness must be real table constraints, not just probes.

    Without them the handlers' ``IntegrityError`` translation can never fire —
    the race commits two rows and nothing notices. Fails at the unfixed head,
    where neither table carries a constraint.
    """
    monitor_uniques = [
        constraint
        for constraint in Monitor.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    assert [(c.name, [col.name for col in c.columns]) for c in monitor_uniques] == [
        ("uq_monitors_org_name", ["org_id", "name"])
    ]
    slo_uniques = [
        constraint
        for constraint in SloTarget.__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    assert [(c.name, [col.name for col in c.columns]) for c in slo_uniques] == [
        ("uq_slo_targets_monitor_name", ["monitor_id", "name"])
    ]


async def test_direct_duplicate_monitor_insert_raises(org_id: int) -> None:
    """The DB backstop, proven directly: a second (org, name) row fails.

    This is the state the race leaves behind if nothing intervenes — and the
    state migration 0063's dedupe must make impossible. Fails at the unfixed
    head (the insert succeeds: no constraint exists).
    """
    await _seed_monitor(org_id, "web")
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                Monitor.__table__.insert().values(
                    org_id=org_id, name="web", url="https://other.example.com"
                )
            )


async def test_direct_duplicate_slo_insert_raises(org_id: int) -> None:
    """The DB backstop for SLOs: a second (monitor, name) row fails."""
    monitor_id = await _seed_monitor(org_id, "web")
    await _seed_slo(org_id, monitor_id, "availability")
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(
                SloTarget.__table__.insert().values(
                    org_id=org_id,
                    monitor_id=monitor_id,
                    name="availability",
                    target_pct=99.5,
                )
            )


async def test_same_monitor_name_under_another_org_is_allowed(org_id: int) -> None:
    """The constraint covers the (org, name) pair, not the name alone.

    Tenant isolation: a second org may name its monitor "web" exactly like
    the first — the duplicate the importer cannot disambiguate only exists
    *within* one org.
    """
    await _seed_monitor(org_id, "web")
    async with AsyncSessionLocal() as db:
        other = Organization(name="Other Org", slug="other-org", plan="free")
        db.add(other)
        await db.commit()
        other_id = other.id
    async with engine.begin() as conn:
        await conn.execute(
            Monitor.__table__.insert().values(
                org_id=other_id, name="web", url="https://example.com"
            )
        )
    async with engine.begin() as conn:
        rows = await conn.execute(
            text("SELECT org_id, name FROM monitors WHERE name = 'web' ORDER BY org_id")
        )
        assert rows.all() == [(org_id, "web"), (other_id, "web")]


# ---------------------------------------------------------------------------
# monitor create: sequential duplicate and the blinded-probe race
# ---------------------------------------------------------------------------


async def test_sequential_duplicate_monitor_create_409(auth_client) -> None:
    """Regression guard: a plain duplicate create returns 409 via the probe.

    The fix must not change what a plain (non-racing) duplicate create
    returns — this is the issue's headline scenario (two monitors named
    "Website" in one org), now rejected instead of silently creating the
    duplicate that breaks name-keyed imports.
    """
    first = await _create_monitor(auth_client, "Website")
    resp = await auth_client.post(
        "/api/v1/monitors", json={"name": "Website", "url": "https://example.com"}
    )
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MONITOR_CONFLICT
    assert await _monitor_rows(first["org_id"]) == [(first["id"], "Website")]


async def test_create_race_blinded_probe_returns_409(
    auth_client, monkeypatch: pytest.MonkeyPatch, org_id: int
) -> None:
    """Concurrent create lost the name race: the handler must 409, not 201.

    The winner is committed and the probe is blinded (it misses the winner,
    exactly as the real check-then-act probe would in the race window), so
    only the unique constraint can stop the duplicate INSERT. At the unfixed
    head the POST succeeds with 201 and the org ends up with two "web" rows.
    """
    module = importlib.import_module("app.api.v1.monitors")
    winner_id = await _seed_monitor(org_id, "web")
    monkeypatch.setattr(module, "_monitor_name_taken", _blinded_monitor_name_taken)

    resp = await auth_client.post(
        "/api/v1/monitors", json={"name": "web", "url": "https://example.com"}
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MONITOR_CONFLICT
    # The loser was never committed: the winner's row is untouched and no
    # second row with the contended name exists.
    assert await _monitor_rows(org_id) == [(winner_id, "web")]


# ---------------------------------------------------------------------------
# monitor rename: onto a taken name (409) and onto a free name (200)
# ---------------------------------------------------------------------------


async def test_rename_onto_taken_name_409(auth_client) -> None:
    """Renaming a monitor onto a sibling's name is rejected with 409.

    Both rows exist (created sequentially through the API), then the probe
    sees the contention: the PATCH must 409 and the row keeps its original
    name — a half-applied rename would be silent data corruption.
    """
    await _create_monitor(auth_client, "web")
    second = await _create_monitor(auth_client, "api")

    resp = await auth_client.patch(
        f"/api/v1/monitors/{second['id']}", json={"name": "web"}
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MONITOR_CONFLICT
    checked = await auth_client.get(f"/api/v1/monitors/{second['id']}")
    assert checked.status_code == 200
    assert checked.json()["name"] == "api"


async def test_rename_race_blinded_probe_returns_409(
    auth_client, monkeypatch: pytest.MonkeyPatch, org_id: int
) -> None:
    """Concurrent rename onto a taken name: 409, and the row keeps its name.

    The probe is blinded and row B is renamed onto row A's name. The
    constraint fires at commit (the ``record_revision`` autoflush or the
    commit itself); the handler must roll back and answer 409. At the unfixed
    head the PATCH succeeds with 200 and both rows end up on "web".
    """
    module = importlib.import_module("app.api.v1.monitors")
    first = await _create_monitor(auth_client, "web")
    second = await _create_monitor(auth_client, "api")

    monkeypatch.setattr(module, "_monitor_name_taken", _blinded_monitor_name_taken)
    resp = await auth_client.patch(
        f"/api/v1/monitors/{second['id']}", json={"name": "web"}
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == MONITOR_CONFLICT
    checked = await auth_client.get(f"/api/v1/monitors/{second['id']}")
    assert checked.status_code == 200
    assert checked.json()["name"] == "api"
    assert await _monitor_rows(org_id) == [
        (first["id"], "web"),
        (second["id"], "api"),
    ]


async def test_rename_to_free_name_still_succeeds(auth_client) -> None:
    """Regression guard: a legitimate rename is unaffected by the new gate.

    The ``IntegrityError`` translation must not swallow ordinary PATCHes — a
    free name still commits and reads back.
    """
    first = await _create_monitor(auth_client, "web")
    second = await _create_monitor(auth_client, "api")

    resp = await auth_client.patch(
        f"/api/v1/monitors/{second['id']}", json={"name": "platform"}
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "platform"
    assert await _monitor_rows(first["org_id"]) == [
        (first["id"], "web"),
        (second["id"], "platform"),
    ]


async def test_rename_to_same_name_is_a_noop_200(auth_client) -> None:
    """A PATCH that keeps the row's own name is not a duplicate.

    The probe excludes the row itself, so re-setting a monitor's current
    name (a no-op patch) must not 409 — only a *different* row holding the
    name is a conflict.
    """
    monitor = await _create_monitor(auth_client, "web")

    resp = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}", json={"name": "web"}
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "web"


# ---------------------------------------------------------------------------
# SLO create: sequential duplicate and the blinded-probe race
# ---------------------------------------------------------------------------


async def test_sequential_duplicate_slo_create_409(auth_client) -> None:
    """Two SLOs with one name on one monitor: the second is rejected."""
    monitor = await _create_monitor(auth_client, "web")
    first = await auth_client.post(
        "/api/v1/slos",
        json={"name": "availability", "monitor_id": monitor["id"], "target_pct": 99.9},
    )
    assert first.status_code == 201, first.text

    resp = await auth_client.post(
        "/api/v1/slos",
        json={"name": "availability", "monitor_id": monitor["id"], "target_pct": 99.5},
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == SLO_CONFLICT
    assert await _slo_rows(monitor["id"]) == [(first.json()["id"], "availability")]


async def test_slo_create_race_blinded_probe_returns_409(
    auth_client, monkeypatch: pytest.MonkeyPatch, org_id: int
) -> None:
    """Concurrent SLO create lost the name race: 409, not 201."""
    module = importlib.import_module("app.api.v1.slos")
    monitor_id = await _seed_monitor(org_id, "web")
    winner_id = await _seed_slo(org_id, monitor_id, "availability")
    monkeypatch.setattr(module, "_slo_name_taken", _blinded_slo_name_taken)

    resp = await auth_client.post(
        "/api/v1/slos",
        json={"name": "availability", "monitor_id": monitor_id, "target_pct": 99.9},
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == SLO_CONFLICT
    assert await _slo_rows(monitor_id) == [(winner_id, "availability")]


async def test_same_slo_name_on_another_monitor_is_allowed(auth_client) -> None:
    """The SLO constraint covers (monitor, name), not the name alone.

    Two monitors may each carry an SLO named "availability" — the duplicate
    the importer cannot disambiguate only exists within one monitor.
    """
    first = await _create_monitor(auth_client, "web")
    second = await _create_monitor(auth_client, "api")
    resp_first = await auth_client.post(
        "/api/v1/slos",
        json={"name": "availability", "monitor_id": first["id"], "target_pct": 99.9},
    )
    resp_second = await auth_client.post(
        "/api/v1/slos",
        json={"name": "availability", "monitor_id": second["id"], "target_pct": 99.9},
    )
    assert resp_first.status_code == 201, resp_first.text
    assert resp_second.status_code == 201, resp_second.text


# ---------------------------------------------------------------------------
# SLO update: rename-onto-sibling, move-onto-collision, and free changes
# ---------------------------------------------------------------------------


async def test_slo_rename_onto_sibling_409(auth_client) -> None:
    """Renaming an SLO onto a sibling's name on the same monitor: 409."""
    monitor = await _create_monitor(auth_client, "web")
    first = await auth_client.post(
        "/api/v1/slos",
        json={"name": "availability", "monitor_id": monitor["id"], "target_pct": 99.9},
    )
    second = await auth_client.post(
        "/api/v1/slos",
        json={"name": "latency", "monitor_id": monitor["id"], "target_pct": 99.5},
    )
    assert first.status_code == 201 and second.status_code == 201

    resp = await auth_client.patch(
        f"/api/v1/slos/{second.json()['id']}", json={"name": "availability"}
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == SLO_CONFLICT
    # The SLO list is the read side (there is no GET-by-id route): the row
    # kept its original name.
    listed = await auth_client.get("/api/v1/slos")
    assert listed.status_code == 200
    row = next(item for item in listed.json() if item["id"] == second.json()["id"])
    assert row["name"] == "latency"


async def test_slo_move_onto_collision_409(auth_client) -> None:
    """Moving an SLO onto a monitor that already has one with this name: 409.

    The rename is not in the patch — only ``monitor_id`` — but the move
    would still create a (monitor, name) duplicate, so the guard must cover
    it too.
    """
    first_monitor = await _create_monitor(auth_client, "web")
    second_monitor = await _create_monitor(auth_client, "api")
    existing = await auth_client.post(
        "/api/v1/slos",
        json={"name": "availability", "monitor_id": second_monitor["id"], "target_pct": 99.9},
    )
    movable = await auth_client.post(
        "/api/v1/slos",
        json={"name": "availability", "monitor_id": first_monitor["id"], "target_pct": 99.9},
    )
    assert existing.status_code == 201 and movable.status_code == 201

    resp = await auth_client.patch(
        f"/api/v1/slos/{movable.json()['id']}",
        json={"monitor_id": second_monitor["id"]},
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == SLO_CONFLICT
    # The SLO stayed on its original monitor (read via the list route —
    # there is no GET-by-id route).
    listed = await auth_client.get("/api/v1/slos")
    assert listed.status_code == 200
    row = next(item for item in listed.json() if item["id"] == movable.json()["id"])
    assert row["monitor_id"] == first_monitor["id"]


async def test_slo_update_to_free_name_still_succeeds(auth_client) -> None:
    """Regression guard: an ordinary SLO patch (free name, other fields)."""
    monitor = await _create_monitor(auth_client, "web")
    slo = await auth_client.post(
        "/api/v1/slos",
        json={"name": "availability", "monitor_id": monitor["id"], "target_pct": 99.9},
    )
    assert slo.status_code == 201, slo.text

    resp = await auth_client.patch(
        f"/api/v1/slos/{slo.json()['id']}",
        json={"name": "availability-v2", "target_pct": 99.5},
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "availability-v2"
    assert resp.json()["target_pct"] == 99.5
