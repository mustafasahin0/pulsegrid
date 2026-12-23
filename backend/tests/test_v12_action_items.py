"""V12.4: structured action items.

Covers the CRUD lifecycle, defaults, filter behaviour (status / owner /
overdue incl. the strictly-before-today boundary), the ``completed_at``
done-transition stamping and reopen clearing, the summary counters, the
incident-scoped listing, link validation (foreign incident/postmortem and
non-member owner are 404s), org isolation and the incidents-style RBAC
(members read, owner/admin mutate).

Incidents and postmortems are inserted directly via ``AsyncSessionLocal``
— they are fixtures for the link validation, not the subject under test.
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Incident, Postmortem

TODAY = datetime.now(UTC).date()
YESTERDAY = TODAY - timedelta(days=1)
TOMORROW = TODAY + timedelta(days=1)


# --- Helpers ---------------------------------------------------------------------


async def _ids(auth_client) -> tuple[int, int]:
    """(org_id, user_id) of the authenticated org owner."""
    resp = await auth_client.get("/api/v1/auth/me")
    assert resp.status_code == 200, resp.text
    data = resp.json()
    return data["organization"]["id"], data["user"]["id"]


async def _create(auth_client, **overrides) -> dict:
    payload = {"title": "Rotate the DB credentials"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/action-items", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _add_incident(org_id: int, title: str = "Test incident") -> int:
    """Direct incident insert (monitor_id/heartbeat_id are nullable)."""
    async with AsyncSessionLocal() as session:
        incident = Incident(org_id=org_id, title=title, status="resolved")
        session.add(incident)
        await session.commit()
        await session.refresh(incident)
        return incident.id


async def _add_postmortem(org_id: int, incident_id: int) -> int:
    async with AsyncSessionLocal() as session:
        postmortem = Postmortem(org_id=org_id, incident_id=incident_id, summary="s")
        session.add(postmortem)
        await session.commit()
        await session.refresh(postmortem)
        return postmortem.id


async def _register_extra(email: str, org_name: str) -> tuple[AsyncClient, int, int]:
    """A second org; returns (client, org_id, owner_user_id)."""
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
    me = await ac.get("/api/v1/auth/me")
    data = me.json()
    return ac, data["organization"]["id"], data["user"]["id"]


async def _make_teammate(auth_client, email: str, name: str, role: str) -> AsyncClient:
    """Invite + accept as the given role; returns the client."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": name},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


# --- CRUD & defaults ----------------------------------------------------------------


async def test_create_defaults_and_reads(auth_client):
    org_id, user_id = await _ids(auth_client)
    item = await _create(auth_client)
    assert item["org_id"] == org_id
    assert item["priority"] == "medium"
    assert item["status"] == "open"
    assert item["completed_at"] is None
    assert item["incident_id"] is None
    assert item["postmortem_id"] is None
    assert item["owner_user_id"] is None
    assert item["owner_name"] is None
    assert item["due_date"] is None
    assert item["description"] is None

    listing = await auth_client.get("/api/v1/action-items")
    assert listing.status_code == 200
    assert [row["id"] for row in listing.json()] == [item["id"]]

    single = await auth_client.get(f"/api/v1/action-items/{item['id']}")
    assert single.status_code == 200
    assert single.json()["title"] == "Rotate the DB credentials"
    assert user_id > 0


async def test_create_validation_rejects_bad_payloads(auth_client):
    for payload in (
        {"title": ""},  # empty title
        {"title": "x", "priority": "urgent"},  # unknown priority
        {"title": "x", "status": "closed"},  # unknown status
        {"title": "x" * 256},  # title over 255 chars
    ):
        resp = await auth_client.post("/api/v1/action-items", json=payload)
        assert resp.status_code == 422, payload


async def test_patch_partial_update_keeps_other_fields(auth_client):
    item = await _create(
        auth_client,
        description="Old creds leak in logs",
        priority="high",
        due_date=YESTERDAY.isoformat(),
    )
    resp = await auth_client.patch(
        f"/api/v1/action-items/{item['id']}", json={"title": "New title"}
    )
    assert resp.status_code == 200, resp.text
    patched = resp.json()
    assert patched["title"] == "New title"
    assert patched["description"] == "Old creds leak in logs"
    assert patched["priority"] == "high"
    assert patched["due_date"] == YESTERDAY.isoformat()


async def test_patch_rejects_explicit_nulls_for_required_fields(auth_client):
    item = await _create(auth_client)
    for payload in ({"status": None}, {"title": None}, {"priority": None}):
        resp = await auth_client.patch(f"/api/v1/action-items/{item['id']}", json=payload)
        assert resp.status_code == 422, payload


async def test_delete_removes_item(auth_client):
    item = await _create(auth_client)
    resp = await auth_client.delete(f"/api/v1/action-items/{item['id']}")
    assert resp.status_code == 204
    gone = await auth_client.get(f"/api/v1/action-items/{item['id']}")
    assert gone.status_code == 404
    listing = await auth_client.get("/api/v1/action-items")
    assert listing.json() == []


# --- completed_at lifecycle -----------------------------------------------------------


async def test_completed_at_set_on_done_and_cleared_on_reopen(auth_client):
    item = await _create(auth_client)
    url = f"/api/v1/action-items/{item['id']}"

    resp = await auth_client.patch(url, json={"status": "in_progress"})
    assert resp.status_code == 200
    assert resp.json()["completed_at"] is None

    resp = await auth_client.patch(url, json={"status": "done"})
    assert resp.status_code == 200
    assert resp.json()["completed_at"] is not None
    completed = resp.json()["completed_at"]

    # Unrelated patches must not touch the stamp.
    resp = await auth_client.patch(url, json={"title": "Renamed"})
    assert resp.status_code == 200
    assert resp.json()["completed_at"] == completed

    # Reopening clears it…
    resp = await auth_client.patch(url, json={"status": "open"})
    assert resp.status_code == 200
    assert resp.json()["completed_at"] is None

    # …and re-completing stamps a fresh one.
    resp = await auth_client.patch(url, json={"status": "done"})
    assert resp.status_code == 200
    assert resp.json()["completed_at"] is not None


async def test_create_with_done_status_stamps_completed_at(auth_client):
    item = await _create(auth_client, status="done")
    assert item["status"] == "done"
    assert item["completed_at"] is not None


# --- Filters ---------------------------------------------------------------------------


async def test_filter_by_status(auth_client):
    await _create(auth_client, title="a")
    await _create(auth_client, title="b", status="in_progress")
    await _create(auth_client, title="c", status="done")

    resp = await auth_client.get("/api/v1/action-items?status=open")
    assert [row["title"] for row in resp.json()] == ["a"]
    resp = await auth_client.get("/api/v1/action-items?status=in_progress")
    assert [row["title"] for row in resp.json()] == ["b"]
    resp = await auth_client.get("/api/v1/action-items?status=done")
    assert [row["title"] for row in resp.json()] == ["c"]
    resp = await auth_client.get("/api/v1/action-items")
    assert len(resp.json()) == 3


async def test_filter_by_owner(auth_client):
    teammate = await _make_teammate(auth_client, "owner-filter@test.io", "Tea Mate", "member")
    me_resp = await teammate.get("/api/v1/auth/me")
    teammate_id = me_resp.json()["user"]["id"]

    await _create(auth_client, title="theirs", owner_user_id=teammate_id)
    await _create(auth_client, title="mine")

    resp = await auth_client.get(f"/api/v1/action-items?owner={teammate_id}")
    rows = resp.json()
    assert [row["title"] for row in rows] == ["theirs"]
    assert rows[0]["owner_name"] == "Tea Mate"

    resp = await auth_client.get("/api/v1/action-items?owner=999999")
    assert resp.json() == []


async def test_overdue_filter_uses_strict_before_today(auth_client):
    # Evaluate "today" at test time, not import time: the suite can span a
    # UTC midnight, and import-time TODAY would make "due-today" overdue.
    today = datetime.now(UTC).date()
    yesterday = today - timedelta(days=1)
    tomorrow = today + timedelta(days=1)
    await _create(auth_client, title="overdue", due_date=yesterday.isoformat())
    await _create(
        auth_client, title="done-past-due", status="done", due_date=yesterday.isoformat()
    )
    await _create(auth_client, title="future", due_date=tomorrow.isoformat())
    await _create(auth_client, title="due-today", due_date=today.isoformat())
    await _create(auth_client, title="no-due-date")

    resp = await auth_client.get("/api/v1/action-items?overdue=true")
    assert [row["title"] for row in resp.json()] == ["overdue"]

    resp = await auth_client.get("/api/v1/action-items?overdue=false")
    titles = {row["title"] for row in resp.json()}
    assert titles == {"done-past-due", "future", "due-today", "no-due-date"}


async def test_summary_counts(auth_client):
    await _create(auth_client, title="open-1")
    await _create(auth_client, title="open-2-overdue", due_date=YESTERDAY.isoformat())
    await _create(auth_client, title="wip", status="in_progress")
    await _create(
        auth_client, title="done-overdue", status="done", due_date=YESTERDAY.isoformat()
    )
    resp = await auth_client.get("/api/v1/action-items/summary")
    assert resp.status_code == 200
    assert resp.json() == {"open": 2, "in_progress": 1, "done": 1, "overdue": 1}

    # Summary is not shadowed by the /{item_id} route.
    empty = await _register_extra("summary-empty@test.io", "Summary Empty Org")
    resp = await empty[0].get("/api/v1/action-items/summary")
    assert resp.json() == {"open": 0, "in_progress": 0, "done": 0, "overdue": 0}


# --- Incident scope & link validation -----------------------------------------------------


async def test_incident_scoped_list(auth_client):
    org_id, _ = await _ids(auth_client)
    incident_id = await _add_incident(org_id)
    other_incident_id = await _add_incident(org_id, title="Other incident")

    await _create(auth_client, title="fix-1", incident_id=incident_id)
    await _create(auth_client, title="fix-2", incident_id=incident_id)
    await _create(auth_client, title="standalone")
    await _create(auth_client, title="elsewhere", incident_id=other_incident_id)

    resp = await auth_client.get(f"/api/v1/incidents/{incident_id}/action-items")
    assert resp.status_code == 200
    assert [row["title"] for row in resp.json()] == ["fix-1", "fix-2"]
    assert all(row["incident_id"] == incident_id for row in resp.json())

    missing = await auth_client.get("/api/v1/incidents/999999/action-items")
    assert missing.status_code == 404


async def test_link_validation_rejects_foreign_rows(auth_client):
    _, other_org_id, other_owner_id = await _register_extra(
        "links-other@test.io", "Links Other Org"
    )
    foreign_incident = await _add_incident(other_org_id, title="Foreign incident")
    foreign_pm = await _add_postmortem(other_org_id, foreign_incident)

    for payload in (
        {"title": "x", "incident_id": foreign_incident},
        {"title": "x", "postmortem_id": foreign_pm},
        {"title": "x", "owner_user_id": other_owner_id},
        {"title": "x", "incident_id": 999999},
        {"title": "x", "owner_user_id": 999999},
    ):
        resp = await auth_client.post("/api/v1/action-items", json=payload)
        assert resp.status_code == 404, payload


async def test_postmortem_link_roundtrip_and_clearing(auth_client):
    org_id, _ = await _ids(auth_client)
    incident_id = await _add_incident(org_id)
    pm_id = await _add_postmortem(org_id, incident_id)

    item = await _create(
        auth_client, title="write the postmortem", incident_id=incident_id, postmortem_id=pm_id
    )
    assert item["incident_id"] == incident_id
    assert item["postmortem_id"] == pm_id

    # Explicit null clears the incident link (postmortem stays).
    resp = await auth_client.patch(
        f"/api/v1/action-items/{item['id']}", json={"incident_id": None}
    )
    assert resp.status_code == 200
    assert resp.json()["incident_id"] is None
    assert resp.json()["postmortem_id"] == pm_id

    scoped = await auth_client.get(f"/api/v1/incidents/{incident_id}/action-items")
    assert scoped.json() == []


async def test_patch_link_validation(auth_client):
    _, other_org_id, _ = await _register_extra("patch-other@test.io", "Patch Other Org")
    foreign_incident = await _add_incident(other_org_id, title="Foreign incident")
    item = await _create(auth_client)
    resp = await auth_client.patch(
        f"/api/v1/action-items/{item['id']}", json={"incident_id": foreign_incident}
    )
    assert resp.status_code == 404


# --- Isolation & RBAC -----------------------------------------------------------------------


async def test_org_isolation(auth_client):
    item = await _create(auth_client)
    other, _, _ = await _register_extra("iso-other@test.io", "Iso Other Org")
    url = f"/api/v1/action-items/{item['id']}"

    listing = await other.get("/api/v1/action-items")
    assert listing.json() == []
    assert (await other.get(url)).status_code == 404
    assert (await other.patch(url, json={"title": "hijacked"})).status_code == 404
    assert (await other.delete(url)).status_code == 404
    # The original is untouched.
    intact = await auth_client.get(url)
    assert intact.json()["title"] == "Rotate the DB credentials"


async def test_rbac_member_reads_writer_mutates(auth_client):
    member = await _make_teammate(auth_client, "rbac-member@test.io", "R B Member", "member")
    admin = await _make_teammate(auth_client, "rbac-admin@test.io", "R B Admin", "admin")
    item = await _create(auth_client)
    url = f"/api/v1/action-items/{item['id']}"

    # Members can read (list, single, summary, incident scope).
    assert (await member.get("/api/v1/action-items")).status_code == 200
    assert (await member.get(url)).status_code == 200
    assert (await member.get("/api/v1/action-items/summary")).status_code == 200
    # …but cannot mutate.
    assert (
        await member.post("/api/v1/action-items", json={"title": "nope"})
    ).status_code == 403
    assert (await member.patch(url, json={"title": "nope"})).status_code == 403
    assert (await member.delete(url)).status_code == 403

    # Admins can.
    created = await admin.post("/api/v1/action-items", json={"title": "admin item"})
    assert created.status_code == 201
    assert (await admin.patch(url, json={"priority": "low"})).status_code == 200
    assert (await admin.delete(url)).status_code == 204


async def test_incident_scoped_list_member_can_read(auth_client):
    org_id, _ = await _ids(auth_client)
    incident_id = await _add_incident(org_id)
    await _create(auth_client, title="fix", incident_id=incident_id)
    member = await _make_teammate(
        auth_client, "scoped-member@test.io", "Scoped Member", "member"
    )
    resp = await member.get(f"/api/v1/incidents/{incident_id}/action-items")
    assert resp.status_code == 200
    assert [row["title"] for row in resp.json()] == ["fix"]
