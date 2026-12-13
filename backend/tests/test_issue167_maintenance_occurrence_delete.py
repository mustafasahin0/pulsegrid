"""Issue #167 regression tests: DELETE on a materialized maintenance occurrence.

``DELETE /api/v1/maintenance-windows/{id}`` had no guard for materialized
occurrence rows (``parent_id`` set), while PATCH rejected them with 400
("Edit the series, not an occurrence") and the module docstring states that
"PATCH/DELETE operate on the series". Deleting an occurrence id answered
204 but removed only the child row: the template and every sibling
occurrence survived, and the next ``materialize_maintenance_occurrences``
sweep re-inserted the deleted ``(parent_id, starts_at)`` pair with a fresh
id — so the 204 silently did nothing observable, and there was no working
way to cancel a single occurrence.

The fix mirrors PATCH: the delete handler rejects occurrence rows with 400
("Delete the series, not an occurrence") before touching anything; the
series is deleted through the template id, as documented.

These tests pin:

1. DELETE on a materialized occurrence id answers 400 with a detail that
   names the series (red at the unfixed head, which answered 204).
2. The rejected delete changes nothing: the occurrence row and the template
   survive, and a following materializer sweep inserts 0 — the series is
   stable, with no lost rows and no resurrect-with-a-fresh-id churn.
3. The guard is not over-broad: DELETE on the template id still removes the
   whole series with 204, and a one-off window (``recurrence='none'``,
   ``parent_id`` NULL) still deletes with 204.
4. Org scoping still wins: another org's DELETE on the occurrence id is 404,
   not 400 — the guard runs after ``_get_org_window``, so it is not a
   cross-org existence oracle.

Seed conventions follow ``test_v13_recurring_maintenance.py``.
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import MaintenanceWindow


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for RBAC tests."""
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await ac.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    ac.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    return ac


async def _create_window(client, now: datetime, **overrides):
    payload = {
        "title": "Patch Tuesday",
        "starts_at": (now + timedelta(hours=1)).isoformat(),
        "ends_at": (now + timedelta(hours=3)).isoformat(),
    }
    payload.update(overrides)
    resp = await client.post("/api/v1/maintenance-windows", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _occurrences(template_id: int) -> list[tuple]:
    """Materialized occurrence rows pointing at ``template_id`` (detached)."""
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == template_id
                )
            )
        ).all()
    return [(row.id, row.starts_at) for row in rows]


async def _window_exists(window_id: int) -> bool:
    async with AsyncSessionLocal() as db:
        return (await db.get(MaintenanceWindow, window_id)) is not None


# --- API: DELETE on an occurrence row is rejected --------------------------------------
async def test_delete_occurrence_row_rejected(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    children = await _occurrences(created["id"])
    assert children, "API creation materializes the series"
    resp = await auth_client.delete(f"/api/v1/maintenance-windows/{children[0][0]}")
    assert resp.status_code == 400
    assert "series" in resp.json()["detail"].lower()


async def test_rejected_delete_leaves_series_intact(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    children = await _occurrences(created["id"])
    resp = await auth_client.delete(f"/api/v1/maintenance-windows/{children[0][0]}")
    assert resp.status_code == 400
    # The occurrence row and the template both survive the rejected delete...
    assert await _window_exists(children[0][0])
    assert await _window_exists(created["id"])
    # ...and a following materializer sweep is a no-op: nothing was removed,
    # so nothing is resurrected (the unfixed head deleted the row and
    # re-inserted it with a fresh id on the next sweep).
    async with AsyncSessionLocal() as db:
        inserted = await worker.materialize_maintenance_occurrences(db, now=now)
    assert inserted == 0
    assert await _occurrences(created["id"]) == children


# --- the guard is not over-broad -------------------------------------------------------
async def test_delete_template_still_removes_whole_series(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    assert await _occurrences(created["id"])
    resp = await auth_client.delete(f"/api/v1/maintenance-windows/{created['id']}")
    assert resp.status_code == 204
    assert await _occurrences(created["id"]) == []
    assert not await _window_exists(created["id"])


async def test_delete_one_off_window_still_works(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now)  # recurrence defaults to none
    resp = await auth_client.delete(f"/api/v1/maintenance-windows/{created['id']}")
    assert resp.status_code == 204
    assert not await _window_exists(created["id"])


# --- org scoping wins over the guard ---------------------------------------------------
async def test_cross_org_delete_of_occurrence_is_404(auth_client):
    now = datetime.now(UTC)
    created = await _create_window(auth_client, now, recurrence="daily")
    children = await _occurrences(created["id"])
    other = await _register_extra_client("recur167-other@test.io", "Recur 167 Other")
    try:
        resp = await other.delete(f"/api/v1/maintenance-windows/{children[0][0]}")
        # 404 from the org check, not 400 from the occurrence guard: the
        # guard must not confirm existence across orgs.
        assert resp.status_code == 404
        assert await _window_exists(children[0][0])
    finally:
        await other.aclose()
