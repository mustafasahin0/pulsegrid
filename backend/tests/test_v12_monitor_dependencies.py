"""V12.2: monitor dependencies & cascade suppression.

Covers the edge API contract (create/list both directions, duplicate
409, self-dependency 422, direct + transitive cycle rejection, foreign
monitor 404s), RBAC (member reads / cannot mutate, admin creates), org
isolation on every endpoint including the graph, DELETE + audit trail,
graph output shape, and the worker suppression semantics: a monitor
that goes down while an upstream dependency is down opens a
``suppressed_by_dependency`` incident with no webhook events (so alerts,
outbound webhooks and remediation are skipped), a paused dependency does
not suppress, suppressed incidents resolve silently, and
``IncidentRead`` exposes the flag.

Outbound HTTP for the remediation control is faked via the
``app.core.remediation._make_client`` seam — no real sockets are touched.
"""
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.core.remediation import run_remediation_from_events
from app.main import app
from app.models import (
    AuditLog,
    CheckResult,
    Incident,
    IncidentUpdate,
    Monitor,
    Organization,
    RemediationRun,
)

NOW = datetime.now(UTC)


# --- Faked HTTP client (remediation control) -------------------------------------


class _FakeResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code


class _FakeClient:
    """Stand-in for httpx.AsyncClient; every request succeeds with 200."""

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def request(self, method, url, content=None, headers=None):
        return _FakeResponse(200)


@pytest.fixture()
def fake_http(monkeypatch):
    monkeypatch.setattr("app.core.remediation._make_client", _FakeClient)
    return _FakeClient


# --- Helpers ---------------------------------------------------------------------


def _deps(mid: int) -> str:
    return f"/api/v1/monitors/{mid}/dependencies"


async def _create(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name, "url": f"https://{name.lower()}.test.io/health"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _link(auth_client, mid: int, depends_on: int) -> object:
    resp = await auth_client.post(_deps(mid), json={"depends_on_monitor_id": depends_on})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _bump_monitor_limit(auth_client, count: int = 20) -> None:
    """Raise the org's monitor quota (free plan caps at 3).

    Direct DB write (#61): quota is no longer tenant-writable via
    PATCH /orgs/current, so tests raise it the way billing would.
    """
    org_id = (await auth_client.get("/api/v1/orgs/current")).json()["id"]
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        org.max_monitors = count
        await db.commit()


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


async def _run_cycle(monitor_id: int, status: str):
    """One synthetic cycle straight through the worker (no HTTP involved)."""
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        result = CheckResult(
            monitor_id=monitor_id,
            status=status,
            latency_ms=10,
            error_message="connection refused" if status == "down" else None,
            checked_at=NOW,
        )
        events = await worker.apply_check_results(db, monitor, [result])
        await db.commit()
        return events


async def _set_monitor_field(
    monitor_id: int, status: str | None, is_active: bool | None = None
) -> None:
    """Pin a monitor's cached status (and paused flag) from the test."""
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        monitor.last_status = status
        if is_active is not None:
            monitor.is_active = is_active
        await db.commit()


async def _open_incidents() -> list[Incident]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Incident).where(Incident.status != "resolved")
                )
            ).all()
        )


async def _org_of(monitor_id: int) -> int:
    async with AsyncSessionLocal() as db:
        return (await db.get(Monitor, monitor_id)).org_id


# --- Edge API contract -------------------------------------------------------------


async def test_create_and_list_both_directions(auth_client):
    """GET returns depends_on (upstream) and used_by (downstream), enriched."""
    a = await _create(auth_client, "Web Frontend")
    b = await _create(auth_client, "Primary DB")
    c = await _create(auth_client, "Checkout API")
    await _link(auth_client, a["id"], b["id"])  # frontend -> db
    await _link(auth_client, c["id"], a["id"])  # checkout -> frontend

    body = (await auth_client.get(_deps(a["id"]))).json()
    assert [e["depends_on_monitor_name"] for e in body["depends_on"]] == ["Primary DB"]
    assert [e["monitor_name"] for e in body["used_by"]] == ["Checkout API"]
    edge = body["depends_on"][0]
    assert edge["monitor_id"] == a["id"]
    assert edge["depends_on_monitor_id"] == b["id"]
    assert edge["depends_on_monitor_status"] is None  # never checked
    assert edge["created_at"]

    # The reverse view of the checkout -> frontend edge.
    body = (await auth_client.get(_deps(c["id"]))).json()
    assert [e["depends_on_monitor_name"] for e in body["depends_on"]] == ["Web Frontend"]
    assert body["used_by"] == []


async def test_self_dependency_rejected(auth_client):
    a = await _create(auth_client, "Solo")
    resp = await auth_client.post(_deps(a["id"]), json={"depends_on_monitor_id": a["id"]})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "A monitor cannot depend on itself"


async def test_duplicate_dependency_rejected(auth_client):
    a = await _create(auth_client, "Dup A")
    b = await _create(auth_client, "Dup B")
    await _link(auth_client, a["id"], b["id"])
    resp = await auth_client.post(_deps(a["id"]), json={"depends_on_monitor_id": b["id"]})
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Dependency already exists"


async def test_foreign_monitor_rejected(auth_client):
    other = await _register_extra_client("other-deps@test.io", "Other Deps Org")
    their_monitor = await _create(other, "Theirs")
    mine = await _create(auth_client, "Mine")

    # Targeting another org's monitor as the dependency → 404.
    resp = await auth_client.post(
        _deps(mine["id"]), json={"depends_on_monitor_id": their_monitor["id"]}
    )
    assert resp.status_code == 404
    assert resp.json()["detail"] == "Monitor not found"
    # Reading another org's monitor's dependencies → 404.
    assert (await auth_client.get(_deps(their_monitor["id"]))).status_code == 404


async def test_direct_cycle_rejected(auth_client):
    a = await _create(auth_client, "Cyc A")
    b = await _create(auth_client, "Cyc B")
    await _link(auth_client, a["id"], b["id"])
    resp = await auth_client.post(_deps(b["id"]), json={"depends_on_monitor_id": a["id"]})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "This dependency would create a cycle"


async def test_transitive_cycle_rejected(auth_client):
    a = await _create(auth_client, "Tri A")
    b = await _create(auth_client, "Tri B")
    c = await _create(auth_client, "Tri C")
    await _link(auth_client, a["id"], b["id"])  # A -> B
    await _link(auth_client, b["id"], c["id"])  # B -> C
    # C -> A would close the 3-cycle.
    resp = await auth_client.post(_deps(c["id"]), json={"depends_on_monitor_id": a["id"]})
    assert resp.status_code == 422
    assert resp.json()["detail"] == "This dependency would create a cycle"
    # A shortcut edge that does NOT close a cycle is fine.
    await _link(auth_client, a["id"], c["id"])


# --- RBAC & audit ------------------------------------------------------------------


async def test_rbac_member_reads_cannot_mutate(auth_client):
    a = await _create(auth_client, "Rbac A")
    b = await _create(auth_client, "Rbac B")
    member = await _make_teammate(auth_client, "dep-mem@test.io", "Dep Mem", "member")
    admin = await _make_teammate(auth_client, "dep-adm@test.io", "Dep Adm", "admin")

    assert (await member.get(_deps(a["id"]))).status_code == 200
    assert (
        await member.post(_deps(a["id"]), json={"depends_on_monitor_id": b["id"]})
    ).status_code == 403
    assert (
        await member.delete(f"{_deps(a['id'])}?depends_on_monitor_id={b['id']}")
    ).status_code == 403
    # Admins may create and delete.
    created = await admin.post(
        _deps(a["id"]), json={"depends_on_monitor_id": b["id"]}
    )
    assert created.status_code == 201, created.text
    removed = await admin.delete(f"{_deps(a['id'])}?depends_on_monitor_id={b['id']}")
    assert removed.status_code == 204


async def test_delete_and_audit_trail(auth_client):
    a = await _create(auth_client, "Aud A")
    b = await _create(auth_client, "Aud B")
    await _link(auth_client, a["id"], b["id"])

    resp = await auth_client.delete(f"{_deps(a['id'])}?depends_on_monitor_id={b['id']}")
    assert resp.status_code == 204
    body = (await auth_client.get(_deps(a["id"]))).json()
    assert body["depends_on"] == [] and body["used_by"] == []

    # Deleting a missing edge (or a foreign monitor) → 404.
    again = await auth_client.delete(
        f"{_deps(a['id'])}?depends_on_monitor_id={b['id']}"
    )
    assert again.status_code == 404
    assert again.json()["detail"] == "Dependency not found"

    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.action.in_(
                        ["monitor.dependency.create", "monitor.dependency.delete"]
                    )
                )
            )
        ).all()
    by_action = {row.action: row for row in rows}
    assert set(by_action) == {"monitor.dependency.create", "monitor.dependency.delete"}
    assert by_action["monitor.dependency.create"].resource_type == "monitor"
    # resource_id is a string column on AuditLog.
    assert by_action["monitor.dependency.delete"].resource_id == str(a["id"])


# --- Graph -------------------------------------------------------------------------


async def test_graph_nodes_and_edges(auth_client):
    await _bump_monitor_limit(auth_client)
    a = await _create(auth_client, "Graph A")
    b = await _create(auth_client, "Graph B")
    c = await _create(auth_client, "Graph C")
    d = await _create(auth_client, "Graph D")  # uninvolved → excluded
    await _link(auth_client, a["id"], b["id"])
    await _link(auth_client, c["id"], b["id"])
    await _set_monitor_field(b["id"], "down")

    body = (await auth_client.get("/api/v1/monitor-dependencies/graph")).json()
    assert {n["id"] for n in body["nodes"]} == {a["id"], b["id"], c["id"]}
    by_id = {n["id"]: n for n in body["nodes"]}
    assert d["id"] not in by_id  # uninvolved monitor excluded
    assert by_id[b["id"]]["last_status"] == "down"
    assert by_id[a["id"]]["last_status"] is None
    assert by_id[a["id"]]["is_active"] is True
    assert {
        (e["monitor_id"], e["depends_on_monitor_id"]) for e in body["edges"]
    } == {(a["id"], b["id"]), (c["id"], b["id"])}


async def test_graph_org_isolation(auth_client):
    other = await _register_extra_client("other-graph@test.io", "Other Graph Org")
    mine = await _create(auth_client, "Iso A")
    mine2 = await _create(auth_client, "Iso B")
    theirs = await _create(other, "Iso C")
    theirs2 = await _create(other, "Iso D")
    await _link(auth_client, mine["id"], mine2["id"])
    await _link(other, theirs["id"], theirs2["id"])

    body = (await auth_client.get("/api/v1/monitor-dependencies/graph")).json()
    assert {n["id"] for n in body["nodes"]} == {mine["id"], mine2["id"]}
    assert [(e["monitor_id"], e["depends_on_monitor_id"]) for e in body["edges"]] == [
        (mine["id"], mine2["id"])
    ]
    body = (await other.get("/api/v1/monitor-dependencies/graph")).json()
    assert {n["id"] for n in body["nodes"]} == {theirs["id"], theirs2["id"]}


# --- Worker cascade suppression ----------------------------------------------------


async def test_suppressed_open_when_dependency_down(auth_client):
    """Dep down + monitor down → incident opens suppressed, no webhook events."""
    dependent = await _create(auth_client, "Sup Dependent")
    dependency = await _create(auth_client, "Sup Dependency")
    await _link(auth_client, dependent["id"], dependency["id"])
    await _set_monitor_field(dependency["id"], "down")

    events = await _run_cycle(dependent["id"], "down")

    incidents = await _open_incidents()
    assert len(incidents) == 1
    assert incidents[0].title == "Sup Dependent is down"
    assert incidents[0].suppressed_by_dependency is True
    # No webhook events at all: no incident.opened, no check.status_changed.
    assert [name for name, _ in events.webhook_events] == []
    # The live stream still shows the incident.
    assert any(name == "incident.opened" for name, _ in events.live_events)
    # The update message explains the suppression.
    async with AsyncSessionLocal() as db:
        updates = (
            await db.scalars(
                select(IncidentUpdate).where(
                    IncidentUpdate.incident_id == incidents[0].id
                )
            )
        ).all()
    assert any("suppressed" in u.message and "Sup Dependency" in u.message for u in updates)


async def test_normal_open_without_down_dependency(auth_client):
    """No dependency (or dependency up) → normal incident with webhook events."""
    dependent = await _create(auth_client, "Norm Dependent")
    dependency = await _create(auth_client, "Norm Dependency")
    await _link(auth_client, dependent["id"], dependency["id"])
    # Dependency stays "up" (default) — no suppression.
    events = await _run_cycle(dependent["id"], "down")

    incidents = await _open_incidents()
    assert len(incidents) == 1
    assert incidents[0].suppressed_by_dependency is None
    names = [name for name, _ in events.webhook_events]
    assert "incident.opened" in names
    assert "check.status_changed" in names

    # A monitor with no dependency edges at all behaves the same.
    lonely = await _create(auth_client, "Norm Lonely")
    events = await _run_cycle(lonely["id"], "down")
    assert any(name == "incident.opened" for name, _ in events.webhook_events)
    incidents = await _open_incidents()
    assert all(i.suppressed_by_dependency is None for i in incidents)


async def test_paused_dependency_does_not_suppress(auth_client):
    """A paused monitor's stale 'down' status must not suppress anything."""
    dependent = await _create(auth_client, "Pause Dependent")
    dependency = await _create(auth_client, "Pause Dependency")
    await _link(auth_client, dependent["id"], dependency["id"])
    await _set_monitor_field(dependency["id"], "down", is_active=False)

    events = await _run_cycle(dependent["id"], "down")

    incidents = await _open_incidents()
    assert len(incidents) == 1
    assert incidents[0].suppressed_by_dependency is None
    assert any(name == "incident.opened" for name, _ in events.webhook_events)


async def test_suppressed_resolution_is_silent(auth_client):
    """A suppressed incident resolves without webhook events; live still flows."""
    dependent = await _create(auth_client, "Res Dependent")
    dependency = await _create(auth_client, "Res Dependency")
    await _link(auth_client, dependent["id"], dependency["id"])
    await _set_monitor_field(dependency["id"], "down")

    await _run_cycle(dependent["id"], "down")
    events = await _run_cycle(dependent["id"], "up")

    incidents = await _open_incidents()
    assert incidents == []  # resolved
    assert [name for name, _ in events.webhook_events] == []
    assert any(name == "incident.resolved" for name, _ in events.live_events)


async def test_remediation_skipped_for_suppressed_incident(auth_client, fake_http):
    """Suppressed opens emit no incident.opened → remediation never fires.

    The control (normal open) does fire, proving the event stream — not a
    broken action — is the difference.
    """
    # Suppressed path: dependency down.
    dependent = await _create(auth_client, "Rem Suppressed")
    dependency = await _create(auth_client, "Rem Dependency")
    await _link(auth_client, dependent["id"], dependency["id"])
    # Org-wide action (matches every monitor's incidents), no cooldown.
    action = await auth_client.post(
        "/api/v1/remediation-actions",
        json={"name": "Restart web tier", "url": "https://remediate.test.io/hook"},
    )
    assert action.status_code == 201, action.text
    action = action.json()

    await _set_monitor_field(dependency["id"], "down")
    events = await _run_cycle(dependent["id"], "down")
    org_id = await _org_of(dependent["id"])
    async with AsyncSessionLocal() as db:
        await run_remediation_from_events(db, org_id, events.webhook_events)
        suppressed_runs = (
            await db.scalars(
                select(RemediationRun).where(
                    RemediationRun.action_id == action["id"]
                )
            )
        ).all()
    assert list(suppressed_runs) == []

    # Control: a monitor without dependencies fires the action normally.
    normal = await _create(auth_client, "Rem Normal")
    events = await _run_cycle(normal["id"], "down")
    async with AsyncSessionLocal() as db:
        await run_remediation_from_events(db, org_id, events.webhook_events)
        runs = (
            await db.scalars(select(RemediationRun).order_by(RemediationRun.id))
        ).all()
    assert [r.action_id for r in runs] == [action["id"]]
    assert runs[0].status == "success"


async def test_incident_read_exposes_flag(auth_client):
    """GET /incidents surfaces suppressed_by_dependency (True / null)."""
    dependent = await _create(auth_client, "Flag Dependent")
    dependency = await _create(auth_client, "Flag Dependency")
    await _link(auth_client, dependent["id"], dependency["id"])
    lonely = await _create(auth_client, "Flag Lonely")
    await _set_monitor_field(dependency["id"], "down")

    await _run_cycle(dependent["id"], "down")
    await _run_cycle(lonely["id"], "down")

    body = (await auth_client.get("/api/v1/incidents")).json()
    by_title = {i["title"]: i for i in body}
    assert by_title["Flag Dependent is down"]["suppressed_by_dependency"] is True
    assert by_title["Flag Lonely is down"]["suppressed_by_dependency"] is None
