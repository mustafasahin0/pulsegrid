"""V10.3 tests: downtime cost & business impact calculator.

Covers:
- Profile CRUD: create (explicit + defaults $100/min, $0/hr, 0 users),
  alphabetical list, get-by-id, patch in place, delete → 404 after,
  audit trail (cost_profile.create/update/delete)
- Service linking: valid link round-trip, explicit null detaches
  (org-wide), unknown / other-org service_id → 404
- Validation: bad names/rates/users 422; patch rejects explicit nulls
  on NOT NULL columns but accepts null service_id
- Impact: empty org → zero report with all three severity rows;
  org-wide profile pricing (minutes × $/min + hours × $/hr penalty);
  service-specific profiles win via monitor→service links, highest
  $/min wins when a monitor spans several profiled services; open
  incidents accrue up to now; incidents without any profile count
  minutes but add $0
- Window: days filter (5d in / 45d out at days=30; both in at 60);
  days bounds (0 and 366 → 422)
- Breakdown: fixed critical/major/minor order, per-severity counts
- RBAC: member reads (list/get/impact) 200, writes 403; anonymous 401
- Org isolation: other org sees no profiles (list/get/patch/delete),
  its impact ignores our incidents, and it cannot link our services
"""
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Incident,
    Organization,
)

BASE = "/api/v1/cost-profiles"


# --- Helpers ---------------------------------------------------------------------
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


async def _create_monitor(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name, "url": f"https://{name.lower()}.test.io/health"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_service(auth_client, name: str) -> dict:
    resp = await auth_client.post("/api/v1/services", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _link_monitor(auth_client, service_id: int, monitor_id: int) -> None:
    resp = await auth_client.post(f"/api/v1/services/{service_id}/monitors/{monitor_id}")
    assert resp.status_code == 201, resp.text


async def _create_profile(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _profiles(auth_client) -> list[dict]:
    resp = await auth_client.get(BASE)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _impact(auth_client, days: int = 30) -> dict:
    resp = await auth_client.get(f"{BASE}/impact", params={"days": days})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _seed_incident(
    *,
    org_name: str = "Test Org",
    monitor_id: int | None = None,
    title: str = "Seed outage",
    severity: str = "major",
    incident_status: str = "resolved",
    started_minutes_ago: float = 60.0,
    duration_minutes: float | None = 60.0,
) -> int:
    """Insert an incident row directly with exact timestamps.

    ``duration_minutes`` is only stamped for resolved incidents; open
    incidents (``incident_status != "resolved"``) keep ``resolved_at``
    NULL so the endpoint accrues them up to now.
    """
    started = datetime.now(UTC) - timedelta(minutes=started_minutes_ago)
    resolved = (
        started + timedelta(minutes=duration_minutes)
        if incident_status == "resolved" and duration_minutes is not None
        else None
    )
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == org_name)
        )
        incident = Incident(
            org_id=org_id,
            monitor_id=monitor_id,
            title=title,
            severity=severity,
            status=incident_status,
            started_at=started,
            resolved_at=resolved,
        )
        db.add(incident)
        await db.commit()
        await db.refresh(incident)
        return incident.id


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


# --- CRUD ------------------------------------------------------------------------
async def test_profile_crud_roundtrip(auth_client):
    created = await _create_profile(
        auth_client,
        "Checkout",
        cost_per_minute_usd=250.5,
        sla_penalty_per_hour_usd=600.0,
        affected_users_estimate=1200,
    )
    assert created["org_id"] > 0
    assert created["service_id"] is None
    assert created["name"] == "Checkout"
    assert created["cost_per_minute_usd"] == 250.5
    assert created["sla_penalty_per_hour_usd"] == 600.0
    assert created["affected_users_estimate"] == 1200
    assert created["created_at"]

    # Defaults: $100/min, no penalty, no users estimate.
    defaults = await _create_profile(auth_client, "Baseline")
    assert defaults["cost_per_minute_usd"] == 100.0
    assert defaults["sla_penalty_per_hour_usd"] == 0.0
    assert defaults["affected_users_estimate"] == 0

    # List is alphabetical by name.
    listed = await _profiles(auth_client)
    assert [p["name"] for p in listed] == ["Baseline", "Checkout"]

    # Get by id.
    fetched = await auth_client.get(f"{BASE}/{created['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["name"] == "Checkout"

    # Patch in place.
    patched = await auth_client.patch(
        f"{BASE}/{created['id']}",
        json={"cost_per_minute_usd": 300.0, "affected_users_estimate": 2000},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["cost_per_minute_usd"] == 300.0
    assert patched.json()["affected_users_estimate"] == 2000
    # Untouched fields survive.
    assert patched.json()["sla_penalty_per_hour_usd"] == 600.0
    assert patched.json()["name"] == "Checkout"

    # Delete → gone.
    deleted = await auth_client.delete(f"{BASE}/{created['id']}")
    assert deleted.status_code == 204, deleted.text
    gone = await auth_client.get(f"{BASE}/{created['id']}")
    assert gone.status_code == 404

    assert await _audit_actions("cost_profile") == [
        "cost_profile.create",
        "cost_profile.create",
        "cost_profile.update",
        "cost_profile.delete",
    ]


async def test_profile_service_link(auth_client):
    payments = await _create_service(auth_client, "Payments")
    search = await _create_service(auth_client, "Search")

    linked = await _create_profile(
        auth_client, "Payments downtime", service_id=payments["id"]
    )
    assert linked["service_id"] == payments["id"]

    # Re-link to another service.
    relinked = await auth_client.patch(
        f"{BASE}/{linked['id']}", json={"service_id": search["id"]}
    )
    assert relinked.status_code == 200, relinked.text
    assert relinked.json()["service_id"] == search["id"]

    # Explicit null detaches → org-wide profile.
    detached = await auth_client.patch(f"{BASE}/{linked['id']}", json={"service_id": None})
    assert detached.status_code == 200, detached.text
    assert detached.json()["service_id"] is None

    # Unknown service, and another org's service → 404.
    missing = await auth_client.post(BASE, json={"name": "Nope", "service_id": 999999})
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Service not found"

    other = await _register_extra_client("iso-links@test.io", "Link Isolation Org")
    stolen_resp = await auth_client.post(f"{BASE}", json={"name": "X"})  # sanity: ours works
    assert stolen_resp.status_code == 201
    stolen = stolen_resp.json()
    foreign = await other.post("/api/v1/services", json={"name": "Theirs"})
    assert foreign.status_code == 201
    cross = await auth_client.post(
        BASE, json={"name": "Cross", "service_id": foreign.json()["id"]}
    )
    assert cross.status_code == 404
    cross_patch = await auth_client.patch(
        f"{BASE}/{stolen['id']}", json={"service_id": foreign.json()["id"]}
    )
    assert cross_patch.status_code == 404


async def test_profile_validation(auth_client):
    # Bad create payloads.
    for payload in (
        {"name": ""},
        {"name": "x" * 121},
        {"name": "Neg", "cost_per_minute_usd": -1.0},
        {"name": "Big", "cost_per_minute_usd": 2_000_000.0},
        {"name": "NegPen", "sla_penalty_per_hour_usd": -5.0},
        {"name": "NegUsers", "affected_users_estimate": -1},
        {"name": "NoSvc", "service_id": "abc"},
    ):
        resp = await auth_client.post(BASE, json=payload)
        assert resp.status_code == 422, (payload, resp.text)

    # Patch rejects explicit nulls on NOT NULL columns...
    profile = await _create_profile(auth_client, "Patchable")
    for field in ("name", "cost_per_minute_usd", "sla_penalty_per_hour_usd",
                  "affected_users_estimate"):
        resp = await auth_client.patch(f"{BASE}/{profile['id']}", json={field: None})
        assert resp.status_code == 422, (field, resp.text)
    # ...but bounds still apply on patch.
    resp = await auth_client.patch(
        f"{BASE}/{profile['id']}", json={"cost_per_minute_usd": -0.01}
    )
    assert resp.status_code == 422, resp.text

    # Zero is a valid rate (free-tier bookkeeping) and users 0 too.
    ok = await auth_client.post(
        BASE,
        json={"name": "Free", "cost_per_minute_usd": 0.0, "affected_users_estimate": 0},
    )
    assert ok.status_code == 201, ok.text
    assert ok.json()["cost_per_minute_usd"] == 0.0


# --- Impact ----------------------------------------------------------------------
async def test_impact_empty_org(auth_client):
    report = await _impact(auth_client)
    assert report["days"] == 30
    assert report["window_start"]
    assert report["incident_count"] == 0
    assert report["total_downtime_minutes"] == 0
    assert report["total_cost_usd"] == 0
    assert report["total_sla_penalty_usd"] == 0
    assert report["total_impact_usd"] == 0
    # The three severity rows are always present, critical first, all zero.
    assert [row["severity"] for row in report["by_severity"]] == [
        "critical",
        "major",
        "minor",
    ]
    for row in report["by_severity"]:
        assert row["incident_count"] == 0
        assert row["downtime_minutes"] == 0
        assert row["total_usd"] == 0


async def test_impact_org_wide_profile(auth_client):
    await _create_profile(
        auth_client, "Org-wide", cost_per_minute_usd=100.0, sla_penalty_per_hour_usd=600.0
    )
    # Resolved: 60 min of downtime (started 120 min ago, lasted 60 min).
    await _seed_incident(title="Major outage", started_minutes_ago=120, duration_minutes=60)
    # Resolved critical: 30 min.
    await _seed_incident(
        title="Critical outage", severity="critical", started_minutes_ago=30, duration_minutes=30
    )

    report = await _impact(auth_client)
    assert report["incident_count"] == 2
    assert report["total_downtime_minutes"] == 90.0
    # 90 min × $100/min = $9,000 + 1.5 h × $600/h = $900 penalty.
    assert report["total_cost_usd"] == 9000.0
    assert report["total_sla_penalty_usd"] == 900.0
    assert report["total_impact_usd"] == 9900.0

    rows = {row["severity"]: row for row in report["by_severity"]}
    assert rows["critical"]["incident_count"] == 1
    assert rows["critical"]["downtime_minutes"] == 30.0
    assert rows["critical"]["cost_usd"] == 3000.0
    assert rows["critical"]["sla_penalty_usd"] == 300.0
    assert rows["critical"]["total_usd"] == 3300.0
    assert rows["major"]["incident_count"] == 1
    assert rows["major"]["downtime_minutes"] == 60.0
    assert rows["major"]["total_usd"] == 6600.0
    assert rows["minor"]["incident_count"] == 0
    assert rows["minor"]["total_usd"] == 0


async def test_impact_service_specific_profile(auth_client):
    # Org-wide fallback: cheap.
    await _create_profile(auth_client, "Fallback", cost_per_minute_usd=5.0)
    # Two services share monitor M1; the pricier profile wins (worst case).
    svc_a = await _create_service(auth_client, "Payments")
    svc_b = await _create_service(auth_client, "Ledger")
    await _create_profile(auth_client, "A profile", service_id=svc_a["id"], cost_per_minute_usd=10.0)
    await _create_profile(auth_client, "B profile", service_id=svc_b["id"], cost_per_minute_usd=50.0)
    m1 = await _create_monitor(auth_client, "Shared")
    m2 = await _create_monitor(auth_client, "Unlinked")
    await _link_monitor(auth_client, svc_a["id"], m1["id"])
    await _link_monitor(auth_client, svc_b["id"], m1["id"])

    # Incident on the shared monitor → B's $50/min wins.
    await _seed_incident(monitor_id=m1["id"], started_minutes_ago=20, duration_minutes=10)
    # Incident on an unlinked monitor → org-wide fallback $5/min.
    await _seed_incident(monitor_id=m2["id"], started_minutes_ago=20, duration_minutes=10)
    # Incident with no monitor at all and... still org-wide $5/min.
    await _seed_incident(title="No monitor", started_minutes_ago=20, duration_minutes=10)

    report = await _impact(auth_client)
    assert report["incident_count"] == 3
    assert report["total_downtime_minutes"] == 30.0
    # 10×50 + 10×5 + 10×5 = 600.
    assert report["total_cost_usd"] == 600.0
    assert report["total_sla_penalty_usd"] == 0.0


async def test_impact_unprofiled_incidents_count_minutes_only(auth_client):
    # No profiles at all: incidents still count, $0 impact.
    await _seed_incident(title="Cheap outage", started_minutes_ago=30, duration_minutes=45)
    report = await _impact(auth_client)
    assert report["incident_count"] == 1
    assert report["total_downtime_minutes"] == 45.0
    assert report["total_cost_usd"] == 0
    assert report["total_impact_usd"] == 0

    # With a profile that has no penalty configured, penalties stay 0.
    await _create_profile(auth_client, "No penalty", cost_per_minute_usd=10.0)
    report = await _impact(auth_client)
    assert report["total_cost_usd"] == 450.0
    assert report["total_sla_penalty_usd"] == 0.0


async def test_impact_open_incident_accrues_up_to_now(auth_client):
    await _create_profile(auth_client, "Org-wide", cost_per_minute_usd=100.0)
    # Open incident (still investigating) started 45 min ago.
    await _seed_incident(
        incident_status="investigating", started_minutes_ago=45, duration_minutes=None
    )
    report = await _impact(auth_client)
    assert report["incident_count"] == 1
    assert report["total_downtime_minutes"] == pytest.approx(45.0, abs=0.5)
    # Cost accrues on the exact minute count (drift-tolerant).
    assert report["total_cost_usd"] == pytest.approx(
        report["total_downtime_minutes"] * 100.0, abs=1.0
    )


async def test_impact_days_window(auth_client):
    await _create_profile(auth_client, "Org-wide", cost_per_minute_usd=10.0)
    # Recent: 5 days ago, 60 min.
    await _seed_incident(title="Recent", started_minutes_ago=5 * 24 * 60, duration_minutes=60)
    # Old: 45 days ago, 60 min.
    await _seed_incident(title="Ancient", started_minutes_ago=45 * 24 * 60, duration_minutes=60)

    recent = await _impact(auth_client, days=30)
    assert recent["days"] == 30
    assert recent["incident_count"] == 1
    assert recent["total_downtime_minutes"] == 60.0
    assert recent["total_cost_usd"] == 600.0

    both = await _impact(auth_client, days=60)
    assert both["incident_count"] == 2
    assert both["total_downtime_minutes"] == 120.0
    assert both["total_cost_usd"] == 1200.0

    # Window bounds.
    for bad in (0, 366, -5):
        resp = await auth_client.get(f"{BASE}/impact", params={"days": bad})
        assert resp.status_code == 422, (bad, resp.text)


async def test_impact_severity_breakdown_fixed_order(auth_client):
    await _create_profile(auth_client, "Org-wide", cost_per_minute_usd=1.0)
    # Insert minor first — the report order must still be critical/major/minor.
    await _seed_incident(title="Minor", severity="minor", started_minutes_ago=10, duration_minutes=5)
    await _seed_incident(title="Critical", severity="critical", started_minutes_ago=10, duration_minutes=15)
    await _seed_incident(title="Major", severity="major", started_minutes_ago=10, duration_minutes=10)

    report = await _impact(auth_client)
    assert [row["severity"] for row in report["by_severity"]] == [
        "critical",
        "major",
        "minor",
    ]
    rows = {row["severity"]: row for row in report["by_severity"]}
    assert rows["critical"]["downtime_minutes"] == 15.0
    assert rows["critical"]["cost_usd"] == 15.0
    assert rows["major"]["downtime_minutes"] == 10.0
    assert rows["minor"]["incident_count"] == 1
    assert report["total_downtime_minutes"] == 30.0
    assert report["total_impact_usd"] == 30.0


# --- RBAC & isolation --------------------------------------------------------------
async def test_cost_profile_rbac(auth_client):
    profile = await _create_profile(auth_client, "Readable")
    member = await _make_member(auth_client, "viewer@test.io", "Viewer")

    # Reads are open to members.
    assert (await member.get(BASE)).status_code == 200
    assert (await member.get(f"{BASE}/{profile['id']}")).status_code == 200
    assert (await member.get(f"{BASE}/impact")).status_code == 200

    # Writes are owner/admin only — even on someone else's readable row.
    assert (await member.post(BASE, json={"name": "Nope"})).status_code == 403
    assert (
        await member.patch(f"{BASE}/{profile['id']}", json={"name": "Nope"})
    ).status_code == 403
    assert (await member.delete(f"{BASE}/{profile['id']}")).status_code == 403

    # Anonymous is rejected everywhere.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    assert (await anon.get(BASE)).status_code == 401
    assert (await anon.get(f"{BASE}/impact")).status_code == 401
    assert (await anon.post(BASE, json={"name": "Nope"})).status_code == 401


async def test_cost_profile_org_isolation(auth_client):
    mine = await _create_profile(auth_client, "Mine", cost_per_minute_usd=999.0)
    await _seed_incident(title="Our outage", started_minutes_ago=10, duration_minutes=10)

    other = await _register_extra_client("iso-cost@test.io", "Cost Isolation Org")

    # The other org sees nothing of ours.
    assert (await other.get(BASE)).json() == []
    assert (await other.get(f"{BASE}/{mine['id']}")).status_code == 404
    assert (
        await other.patch(f"{BASE}/{mine['id']}", json={"name": "Stolen"})
    ).status_code == 404
    assert (await other.delete(f"{BASE}/{mine['id']}")).status_code == 404

    # Its impact report ignores our incidents (and it has no profiles).
    report = await _impact(other)
    assert report["incident_count"] == 0
    assert report["total_impact_usd"] == 0

    # Our profile is untouched and still prices our incidents.
    untouched = await auth_client.get(f"{BASE}/{mine['id']}")
    assert untouched.json()["name"] == "Mine"
    report = await _impact(auth_client)
    assert report["incident_count"] == 1
    assert report["total_cost_usd"] == 9990.0  # 10 min × $999/min
