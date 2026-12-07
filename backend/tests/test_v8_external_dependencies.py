"""V8.2 tests: external dependencies & third-party status tracking.

Covers:
- CRUD: create 201 (defaults: provider custom, status operational,
  last_checked_at/last_note null), list ordering, get, patch (name /
  provider / status_url / last_note, explicit null clears nullable
  fields, 422 on null name/provider), delete 204 + 404s, audit trail
  (external_dependency.create/update/delete)
- Validation: bad name / status 422; RBAC: member 403 on mutations but
  200 on reads, anonymous 401
- Org isolation: fresh org sees [] and an all-zero summary, cross-org
  404s on every endpoint
- Status transitions: update stamps last_checked_at/last_note, records
  the transition (previous → new + note) in the event history, repeated
  same-status checks still record, history lists newest first
- Summary: org-wide counts by status, shifting with transitions
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    ExternalDependencyEvent,
    Organization,
)

BASE = "/api/v1/external-dependencies"


# --- Helpers ---------------------------------------------------------------------
async def _create_dependency(
    auth_client,
    name: str = "Stripe",
    *,
    provider: str = "stripe",
    status_url: str | None = "https://status.stripe.com",
):
    resp = await auth_client.post(
        BASE, json={"name": name, "provider": provider, "status_url": status_url}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for isolation tests."""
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


async def _make_member(auth_client, email: str, name: str) -> AsyncClient:
    """Invite + accept as a plain member; returns the client."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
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


async def _audit_actions(resource_type: str) -> list[str]:
    """Audit actions for the test org only (extra-org rows are ignored)."""
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        rows = (
            await db.scalars(
                select(AuditLog.action)
                .where(
                    AuditLog.resource_type == resource_type,
                    AuditLog.org_id == org_id,
                )
                .order_by(AuditLog.id)
            )
        ).all()
    return list(rows)


# --- CRUD + audit ------------------------------------------------------------------
async def test_dependency_crud_and_audit(auth_client):
    created = await _create_dependency(auth_client, "Stripe")
    assert created["id"] > 0
    assert created["org_id"] > 0
    assert created["name"] == "Stripe"
    assert created["provider"] == "stripe"
    assert created["status_url"] == "https://status.stripe.com"
    assert created["current_status"] == "operational"
    assert created["last_checked_at"] is None
    assert created["last_note"] is None
    assert created["created_at"] is not None

    # Defaults when omitted.
    defaulted = await auth_client.post(
        BASE, json={"name": "Homemade"}
    )
    assert defaulted.status_code == 201, defaulted.text
    body = defaulted.json()
    assert body["provider"] == "custom"
    assert body["status_url"] is None
    assert body["current_status"] == "operational"

    listing = await auth_client.get(BASE)
    assert listing.status_code == 200, listing.text
    assert [d["id"] for d in listing.json()] == [created["id"], body["id"]]

    single = await auth_client.get(f"{BASE}/{created['id']}")
    assert single.status_code == 200, single.text
    assert single.json()["name"] == "Stripe"

    # Patch: rename, re-provide, set/clear the note and the status URL.
    patched = await auth_client.patch(
        f"{BASE}/{created['id']}",
        json={"name": "Stripe Payments", "provider": "custom", "last_note": "watching"},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["name"] == "Stripe Payments"
    assert body["provider"] == "custom"
    assert body["last_note"] == "watching"

    # Nullable columns accept an explicit null (clear).
    cleared = await auth_client.patch(
        f"{BASE}/{created['id']}", json={"status_url": None, "last_note": None}
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["status_url"] is None
    assert cleared.json()["last_note"] is None

    # NOT NULL columns reject an explicit null.
    null_resp = await auth_client.patch(f"{BASE}/{created['id']}", json={"name": None})
    assert null_resp.status_code == 422, null_resp.text

    # Delete: 204 then 404.
    deleted = await auth_client.delete(f"{BASE}/{body['id']}")
    assert deleted.status_code == 204, deleted.text
    gone = await auth_client.get(f"{BASE}/{body['id']}")
    assert gone.status_code == 404

    actions = await _audit_actions("external_dependency")
    assert actions.count("external_dependency.create") == 2
    assert "external_dependency.update" in actions
    assert "external_dependency.delete" in actions


async def test_dependency_validation_and_rbac(auth_client):
    # Bad payloads.
    for payload in (
        {"name": ""},
        {"name": "x" * 121},
        {"name": "Ok", "provider": ""},
        {"name": "Ok", "status_url": "x" * 501},
    ):
        resp = await auth_client.post(BASE, json=payload)
        assert resp.status_code == 422, (payload, resp.text)

    dependency = await _create_dependency(auth_client)
    bad_status = await auth_client.post(
        f"{BASE}/{dependency['id']}/status", json={"status": "exploded"}
    )
    assert bad_status.status_code == 422, bad_status.text

    member = await _make_member(auth_client, "member82@test.io", "Member")

    # Members may read but not mutate (create / patch / delete / status).
    assert (await member.get(BASE)).status_code == 200
    assert (await member.get(f"{BASE}/{dependency['id']}")).status_code == 200
    assert (await member.get(f"{BASE}/{dependency['id']}/events")).status_code == 200
    assert (await member.get(f"{BASE}/summary")).status_code == 200
    assert (
        await member.post(BASE, json={"name": "Nope"})
    ).status_code == 403
    assert (
        await member.patch(f"{BASE}/{dependency['id']}", json={"name": "Nope"})
    ).status_code == 403
    assert (
        await member.delete(f"{BASE}/{dependency['id']}")
    ).status_code == 403
    assert (
        await member.post(
            f"{BASE}/{dependency['id']}/status", json={"status": "degraded"}
        )
    ).status_code == 403

    # Anonymous: 401 across the board.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    assert (await anon.get(BASE)).status_code == 401
    assert (await anon.get(f"{BASE}/summary")).status_code == 401
    assert (
        await anon.post(f"{BASE}/{dependency['id']}/status", json={"status": "down"})
    ).status_code == 401


async def test_dependency_org_isolation(auth_client):
    dependency = await _create_dependency(auth_client, "Stripe")
    other = await _register_extra_client("other82@test.io", "Other Org V82")

    empty = await other.get(BASE)
    assert empty.status_code == 200
    assert empty.json() == []
    zero = await other.get(f"{BASE}/summary")
    assert zero.status_code == 200
    assert zero.json() == {
        "total": 0,
        "operational": 0,
        "degraded": 0,
        "outage": 0,
        "maintenance": 0,
    }

    foreign_id = dependency["id"]
    assert (await other.get(f"{BASE}/{foreign_id}")).status_code == 404
    assert (
        await other.patch(f"{BASE}/{foreign_id}", json={"name": "Stolen"})
    ).status_code == 404
    assert (
        await other.delete(f"{BASE}/{foreign_id}")
    ).status_code == 404
    assert (
        await other.post(f"{BASE}/{foreign_id}/status", json={"status": "outage"})
    ).status_code == 404
    assert (
        await other.get(f"{BASE}/{foreign_id}/events")
    ).status_code == 404

    # The owning org's dependency is untouched.
    intact = await auth_client.get(f"{BASE}/{foreign_id}")
    assert intact.status_code == 200
    assert intact.json()["name"] == "Stripe"


# --- Status transitions + history ---------------------------------------------------
async def test_status_transitions_and_history(auth_client):
    dependency = await _create_dependency(auth_client, "Stripe")
    dep_id = dependency["id"]

    # operational → degraded with a note.
    resp = await auth_client.post(
        f"{BASE}/{dep_id}/status",
        json={"status": "degraded", "note": "API latency elevated"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["current_status"] == "degraded"
    assert body["last_checked_at"] is not None
    assert body["last_note"] == "API latency elevated"

    # degraded → outage without a note.
    resp = await auth_client.post(
        f"{BASE}/{dep_id}/status", json={"status": "outage"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["current_status"] == "outage"
    assert resp.json()["last_note"] is None

    # A repeated same-status check still records a history entry.
    resp = await auth_client.post(
        f"{BASE}/{dep_id}/status",
        json={"status": "outage", "note": "still down"},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["current_status"] == "outage"

    # History: newest first, each transition captured.
    events = await auth_client.get(f"{BASE}/{dep_id}/events")
    assert events.status_code == 200, events.text
    listed = events.json()
    assert len(listed) == 3
    assert [(e["previous_status"], e["new_status"]) for e in listed] == [
        ("outage", "outage"),
        ("degraded", "outage"),
        ("operational", "degraded"),
    ]
    assert listed[0]["note"] == "still down"
    assert listed[1]["note"] is None
    assert listed[2]["note"] == "API latency elevated"
    assert all(e["dependency_id"] == dep_id for e in listed)
    assert all(e["recorded_at"] is not None for e in listed)

    # Persisted rows match the API view.
    async with AsyncSessionLocal() as db:
        stored = await db.get(ExternalDependencyEvent, listed[0]["id"])
        assert isinstance(stored, ExternalDependencyEvent)
        assert stored.dependency_id == dep_id
        assert stored.previous_status == "outage"
        assert stored.new_status == "outage"

    # The dependency itself still reflects the latest status.
    single = await auth_client.get(f"{BASE}/{dep_id}")
    assert single.status_code == 200
    assert single.json()["current_status"] == "outage"

    actions = await _audit_actions("external_dependency")
    assert actions.count("external_dependency.status_update") == 3

    # Deleting the dependency cascades its history away.
    deleted = await auth_client.delete(f"{BASE}/{dep_id}")
    assert deleted.status_code == 204, deleted.text
    async with AsyncSessionLocal() as db:
        leftovers = (
            await db.scalars(
                select(ExternalDependencyEvent).where(
                    ExternalDependencyEvent.dependency_id == dep_id
                )
            )
        ).all()
        assert list(leftovers) == []


# --- Summary -------------------------------------------------------------------------
async def test_summary_counts(auth_client):
    aws = await _create_dependency(auth_client, "AWS", provider="aws", status_url=None)
    await _create_dependency(auth_client, "Cloudflare", provider="cloudflare")
    stripe = await _create_dependency(auth_client, "Stripe")
    github = await _create_dependency(auth_client, "GitHub", provider="github")

    # Fresh org: everything operational.
    summary = await auth_client.get(f"{BASE}/summary")
    assert summary.status_code == 200, summary.text
    assert summary.json() == {
        "total": 4,
        "operational": 4,
        "degraded": 0,
        "outage": 0,
        "maintenance": 0,
    }

    # Spread the dependencies across every status.
    transitions = [
        (aws["id"], "degraded"),
        (stripe["id"], "outage"),
        (github["id"], "maintenance"),
    ]
    for dep_id, new_status in transitions:
        resp = await auth_client.post(
            f"{BASE}/{dep_id}/status", json={"status": new_status}
        )
        assert resp.status_code == 200, resp.text

    summary = await auth_client.get(f"{BASE}/summary")
    assert summary.status_code == 200
    assert summary.json() == {
        "total": 4,
        "operational": 1,  # Cloudflare
        "degraded": 1,  # AWS
        "outage": 1,  # Stripe
        "maintenance": 1,  # GitHub
    }

    # Counts shift as statuses change.
    resp = await auth_client.post(
        f"{BASE}/{aws['id']}/status", json={"status": "operational"}
    )
    assert resp.status_code == 200
    summary = await auth_client.get(f"{BASE}/summary")
    assert summary.json() == {
        "total": 4,
        "operational": 2,
        "degraded": 0,
        "outage": 1,
        "maintenance": 1,
    }

    # Deleting a dependency drops it from the totals.
    deleted = await auth_client.delete(f"{BASE}/{github['id']}")
    assert deleted.status_code == 204
    summary = await auth_client.get(f"{BASE}/summary")
    assert summary.json()["total"] == 3
