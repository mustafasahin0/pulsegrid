"""Issue #151: per-org slug uniqueness is enforced by the database, not just probes.

All four slug routers — monitor groups, runbooks, services and incident
templates — gated writes with the same check-then-act probe (``_slug_taken``
SELECTs, then INSERT/UPDATE only when it comes back empty) and no unique
constraint behind it. Two concurrent creates (a double-clicked dialog, a
retrying client, two tabs) can each observe "no row" and both commit,
leaving the org with two rows sharing one handle; a later PATCH can then
rename a row onto a slug another row already holds. Migration 0059 adds
``UniqueConstraint(org_id, slug)`` to the four tables (the models mirror
it) and the handlers translate the resulting ``IntegrityError`` into the
same 409 the probe raises.

SQLite serializes writes (``tests/conftest.py`` forces in-memory SQLite), so
a "two concurrent creates race" test would pass at the unfixed head and
prove nothing. These tests instead FORCE the state the race leaves behind:
the winner's row is committed up front (directly, bypassing the API) and the
handler's ``_slug_taken`` probe is blinded (monkeypatched to miss the
committed winner) — exactly what the losing racer sees. The unique
constraint must then turn the duplicate INSERT/UPDATE into a 409. At the
unfixed head (no constraint, no translation) the blinded probe lets the
duplicate through with a 201/200, so every race test below fails there.

The migration's dedupe-first rule lives in
``tests/test_issue151_migration_dedup.py``.
"""

from __future__ import annotations

import importlib
from typing import Any

import pytest
import pytest_asyncio
from sqlalchemy import UniqueConstraint, select, text
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal, engine
from app.models import (
    IncidentTemplate,
    MonitorGroup,
    Organization,
    Runbook,
    Service,
)

#: One entry per affected router. ``create_body``/``second_body`` are valid
#: create payloads; ``seed_*`` describe the winner row inserted directly.
RESOURCES: tuple[dict[str, Any], ...] = (
    {
        "key": "monitor_group",
        "module": "app.api.v1.monitor_groups",
        "model": MonitorGroup,
        "table": "monitor_groups",
        "constraint": "uq_monitor_groups_org_slug",
        "create_path": "/api/v1/monitor-groups",
        "create_body": {"name": "Web Crew", "slug": "web"},
        "second_body": {"name": "Api Crew", "slug": "api"},
        "seed_body": {"name": "Existing Crew"},
    },
    {
        "key": "runbook",
        "module": "app.api.v1.runbooks",
        "model": Runbook,
        "table": "runbooks",
        "constraint": "uq_runbooks_org_slug",
        "create_path": "/api/v1/runbooks",
        "create_body": {"name": "Web Runbook", "slug": "web"},
        "second_body": {"name": "Api Runbook", "slug": "api"},
        "seed_body": {"name": "Existing Runbook"},
    },
    {
        "key": "service",
        "module": "app.api.v1.services",
        "model": Service,
        "table": "services",
        "constraint": "uq_services_org_slug",
        "create_path": "/api/v1/services",
        "create_body": {"name": "Web Service", "slug": "web"},
        "second_body": {"name": "Api Service", "slug": "api"},
        "seed_body": {"name": "Existing Service"},
    },
    {
        "key": "incident_template",
        "module": "app.api.v1.incident_templates",
        "model": IncidentTemplate,
        "table": "incident_templates",
        "constraint": "uq_incident_templates_org_slug",
        "create_path": "/api/v1/incident-templates",
        "create_body": {
            "name": "Web Template",
            "slug": "web",
            "default_title": "Web is down",
        },
        "second_body": {"name": "Api Template", "slug": "api", "default_title": "Api is down"},
        "seed_body": {"name": "Existing Template", "default_title": "Existing is down"},
    },
)

RESOURCE_IDS = [resource["key"] for resource in RESOURCES]


async def _blinded_slug_taken(
    db: Any, org: Any, slug: str, *, exclude_id: int | None = None
) -> bool:
    """Stand-in for a probe that missed a concurrently committed winner.

    The signature mirrors every router's ``_slug_taken`` so it can be
    monkeypatched over the real one; returning ``False`` reproduces the
    losing racer's view of the database at probe time.
    """
    return False


@pytest_asyncio.fixture
async def org_id(auth_client: Any) -> Any:
    """The id of the org ``auth_client`` registered (fixture order matters)."""
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )


async def _seed_winner(resource: dict[str, Any], org_id: int) -> int:
    """Insert the race winner's row directly; return its id.

    Bypassing the API matters: the row must exist *before* the request and
    be committed, so the handler's transaction cannot see it at probe time
    even unblinded, and a rollback in the handler cannot erase it.
    """
    model = resource["model"]
    async with engine.begin() as conn:
        await conn.execute(
            model.__table__.insert().values(
                org_id=org_id, slug="web", **resource["seed_body"]
            )
        )
    async with engine.begin() as conn:
        return await conn.scalar(
            select(model.id).where(model.org_id == org_id, model.slug == "web")
        )


async def _rows(resource: dict[str, Any], org_id: int) -> list[tuple[int, str]]:
    """``(id, slug)`` for every row of the resource's table, ordered by id."""
    async with engine.begin() as conn:
        result = await conn.execute(
            text(
                f"SELECT id, slug FROM {resource['table']} "
                "WHERE org_id = :org_id ORDER BY id"
            ),
            {"org_id": org_id},
        )
        return [(row_id, slug) for row_id, slug in result.all()]


# ---------------------------------------------------------------------------
# the constraint itself (create_all in tests, migration 0059 in production)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("resource", RESOURCES, ids=RESOURCE_IDS)
def test_model_declares_the_unique_constraint(resource: dict[str, Any]) -> None:
    """The slug uniqueness must be a real table constraint, not just a probe.

    Without it the handlers' ``IntegrityError`` translation can never fire —
    the race commits two rows and nothing notices. Fails at the unfixed
    head, where none of the four tables carries a constraint.
    """
    uniques = [
        constraint
        for constraint in resource["model"].__table__.constraints
        if isinstance(constraint, UniqueConstraint)
    ]
    assert [(c.name, [col.name for col in c.columns]) for c in uniques] == [
        (resource["constraint"], ["org_id", "slug"])
    ]


@pytest.mark.parametrize("resource", RESOURCES, ids=RESOURCE_IDS)
async def test_direct_duplicate_insert_raises(
    resource: dict[str, Any], org_id: int
) -> None:
    """The DB backstop, proven directly: a second row for (org, slug) fails.

    This is the state the race leaves behind if nothing intervenes — and
    the state migration 0059's dedupe must make impossible. Fails at the
    unfixed head (the insert succeeds: no constraint exists).

    The values carry the table's other NOT NULL columns (``seed_body``,
    with ``name`` overridden): without them ``incident_templates`` would
    raise ``IntegrityError`` for its missing ``default_title`` instead of
    the duplicate slug, and the test would pass at the unfixed head for
    the wrong reason.
    """
    model = resource["model"]
    await _seed_winner(resource, org_id)
    duplicate = {"org_id": org_id, "slug": "web", **resource["seed_body"]}
    duplicate["name"] = "Duplicate"
    with pytest.raises(IntegrityError):
        async with engine.begin() as conn:
            await conn.execute(model.__table__.insert().values(**duplicate))


# ---------------------------------------------------------------------------
# the create race: blinded probe + committed winner must still 409
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("resource", RESOURCES, ids=RESOURCE_IDS)
async def test_create_race_blinded_probe_returns_409(
    resource: dict[str, Any],
    auth_client: Any,
    monkeypatch: pytest.MonkeyPatch,
    org_id: int,
) -> None:
    """Concurrent create lost the slug race: the handler must 409, not 201.

    The winner is committed and the probe is blinded (it misses the winner,
    exactly as the real check-then-act probe would in the race window), so
    only the unique constraint can stop the duplicate INSERT. At the unfixed
    head the POST succeeds with 201 and the org ends up with two "web" rows.
    """
    module = importlib.import_module(resource["module"])
    winner_id = await _seed_winner(resource, org_id)
    monkeypatch.setattr(module, "_slug_taken", _blinded_slug_taken)

    resp = await auth_client.post(resource["create_path"], json=resource["create_body"])

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Slug already in use"
    # The loser was never committed: the winner's row is untouched and no
    # second row with the contended slug exists.
    assert await _rows(resource, org_id) == [(winner_id, "web")]


@pytest.mark.parametrize("resource", RESOURCES, ids=RESOURCE_IDS)
async def test_sequential_duplicate_create_still_409(
    resource: dict[str, Any], auth_client: Any, org_id: int
) -> None:
    """Regression guard: the unblinded probe path keeps its original 409.

    The fix must not change what a plain (non-racing) duplicate create
    returns — this passed before and must pass after, through the probe
    rather than the constraint.
    """
    await _seed_winner(resource, org_id)
    resp = await auth_client.post(resource["create_path"], json=resource["create_body"])
    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Slug already in use"


# ---------------------------------------------------------------------------
# the rename race: PATCH onto a concurrently taken slug must 409 and roll back
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("resource", RESOURCES, ids=RESOURCE_IDS)
async def test_rename_race_blinded_probe_returns_409(
    resource: dict[str, Any],
    auth_client: Any,
    monkeypatch: pytest.MonkeyPatch,
    org_id: int,
) -> None:
    """Concurrent rename onto a taken slug: 409, and the row keeps its slug.

    Two rows exist (created sequentially through the API), then the probe is
    blinded and row B is renamed onto row A's slug. The constraint fires at
    commit; the handler must roll back (B keeps "api" — a half-applied rename
    would be silent data corruption) and answer 409. At the unfixed head the
    PATCH succeeds with 200 and both rows end up on "web".
    """
    module = importlib.import_module(resource["module"])
    first = await auth_client.post(
        resource["create_path"], json=resource["create_body"]
    )
    second = await auth_client.post(
        resource["create_path"], json=resource["second_body"]
    )
    assert first.status_code == 201 and second.status_code == 201, first.text
    first_id, second_id = first.json()["id"], second.json()["id"]

    monkeypatch.setattr(module, "_slug_taken", _blinded_slug_taken)
    resp = await auth_client.patch(
        f"{resource['create_path']}/{second_id}", json={"slug": "web"}
    )

    assert resp.status_code == 409, resp.text
    assert resp.json()["detail"] == "Slug already in use"
    # Rollback preserved the loser's original slug; the winner is untouched.
    checked = await auth_client.get(f"{resource['create_path']}/{second_id}")
    assert checked.status_code == 200
    assert checked.json()["slug"] == "api"
    assert await _rows(resource, org_id) == [(first_id, "web"), (second_id, "api")]


@pytest.mark.parametrize("resource", RESOURCES, ids=RESOURCE_IDS)
async def test_rename_to_free_slug_still_succeeds(
    resource: dict[str, Any], auth_client: Any, org_id: int
) -> None:
    """Regression guard: a legitimate rename is unaffected by the new gate.

    The ``IntegrityError`` translation must not swallow ordinary PATCHes —
    a free slug still commits and reads back.
    """
    first = await auth_client.post(
        resource["create_path"], json=resource["create_body"]
    )
    second = await auth_client.post(
        resource["create_path"], json=resource["second_body"]
    )
    assert first.status_code == 201 and second.status_code == 201, first.text
    second_id = second.json()["id"]

    resp = await auth_client.patch(
        f"{resource['create_path']}/{second_id}", json={"slug": "platform"}
    )

    assert resp.status_code == 200, resp.text
    assert resp.json()["slug"] == "platform"
    assert await _rows(resource, org_id) == [
        (first.json()["id"], "web"),
        (second_id, "platform"),
    ]
