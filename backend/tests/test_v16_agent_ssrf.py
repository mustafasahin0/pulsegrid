"""V16.4 fix: agent-assigned monitors are exempt from the save-time
SSRF guard (#62), because the trusted probe agent — never the cloud
worker — executes them and reaching internal targets is the point.

Covers: assigned HTTP/TCP private targets save (201), unassigned
private targets still 422 (both types), PATCH assignment transitions
(assign+private same payload, private-url patch while assigned,
clearing assignment on a private monitor 422s, private-url patch
while unassigned 422s), foreign-agent + private URL still 404,
cloud check-now rejected (422) for assigned monitors while still
working unassigned, and revision restore applying the same
effective-assignment rule (hand-edited snapshot private+unassigned
422; assigned+private restores fine). The production SSRF posture
is forced on per-test (conftest enables the operator opt-in for
legacy loopback fixtures); literal IPs/hostnames keep DNS out of it.
"""
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import MonitorRevision

AGENTS = "/api/v1/probe-agents"
MONITORS = "/api/v1/monitors"
PUBLIC_URL = "https://example.com/health"
PRIVATE_HTTP = "http://127.0.0.1:9000/health"
PRIVATE_TCP = "127.0.0.1:5432"


@pytest.fixture()
def ssrf_strict(monkeypatch):
    """Production posture: private targets blocked, no allowlist hosts."""
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")
    return settings


def _anon_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    ac = _anon_client()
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


async def _create_agent(auth_client, name: str = "Office runner") -> dict:
    resp = await auth_client.post(AGENTS, json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, **overrides):
    payload = {"name": "Probe", "url": PUBLIC_URL}
    payload.update(overrides)
    return await auth_client.post(MONITORS, json=payload)


# --- Create: exemption scoped to assignment ------------------------------------------


async def test_assigned_http_private_target_creates(auth_client, ssrf_strict):
    agent = await _create_agent(auth_client)
    resp = await _create_monitor(
        auth_client, url=PRIVATE_HTTP, probe_agent_id=agent["id"]
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["probe_agent_id"] == agent["id"]
    assert resp.json()["url"] == PRIVATE_HTTP


async def test_assigned_tcp_private_target_creates(auth_client, ssrf_strict):
    agent = await _create_agent(auth_client)
    resp = await _create_monitor(
        auth_client,
        url=PRIVATE_TCP,
        monitor_type="tcp",
        probe_agent_id=agent["id"],
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["probe_agent_id"] == agent["id"]


async def test_unassigned_private_targets_still_422(auth_client, ssrf_strict):
    http = await _create_monitor(auth_client, url=PRIVATE_HTTP)
    assert http.status_code == 422, http.text
    tcp = await _create_monitor(auth_client, url=PRIVATE_TCP, monitor_type="tcp")
    assert tcp.status_code == 422, tcp.text


async def test_foreign_agent_with_private_url_is_404(auth_client, ssrf_strict):
    # The exemption must never bypass ownership validation: a foreign
    # agent id + private URL is 404 (agent check), not 201/422.
    foreign = await _register_extra_client("v164-ssrf@test.io", "V164 SSRF")
    foreign_agent = await _create_agent(foreign, name="Foreign runner")
    resp = await _create_monitor(
        auth_client, url=PRIVATE_HTTP, probe_agent_id=foreign_agent["id"]
    )
    assert resp.status_code == 404, resp.text


# --- Update: effective-assignment transitions -------------------------------------------


async def test_patch_assign_agent_with_private_url_same_payload(
    auth_client, ssrf_strict
):
    agent = await _create_agent(auth_client)
    created = await _create_monitor(auth_client)
    assert created.status_code == 201, created.text

    resp = await auth_client.patch(
        f"{MONITORS}/{created.json()['id']}",
        json={"url": PRIVATE_HTTP, "probe_agent_id": agent["id"]},
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["url"] == PRIVATE_HTTP
    assert resp.json()["probe_agent_id"] == agent["id"]


async def test_patch_private_url_while_assigned(auth_client, ssrf_strict):
    agent = await _create_agent(auth_client)
    created = await _create_monitor(auth_client, probe_agent_id=agent["id"])
    assert created.status_code == 201, created.text

    resp = await auth_client.patch(
        f"{MONITORS}/{created.json()['id']}", json={"url": PRIVATE_HTTP}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["url"] == PRIVATE_HTTP


async def test_patch_clear_assignment_on_private_monitor_422(
    auth_client, ssrf_strict
):
    agent = await _create_agent(auth_client)
    created = await _create_monitor(
        auth_client, url=PRIVATE_HTTP, probe_agent_id=agent["id"]
    )
    assert created.status_code == 201, created.text
    monitor_id = created.json()["id"]

    # Clearing returns the monitor to cloud execution — its private
    # target must be rejected, and the assignment must survive.
    resp = await auth_client.patch(
        f"{MONITORS}/{monitor_id}", json={"probe_agent_id": None}
    )
    assert resp.status_code == 422, resp.text
    current = await auth_client.get(f"{MONITORS}/{monitor_id}")
    assert current.json()["probe_agent_id"] == agent["id"]
    assert current.json()["url"] == PRIVATE_HTTP


async def test_patch_private_url_while_unassigned_422(auth_client, ssrf_strict):
    created = await _create_monitor(auth_client)
    assert created.status_code == 201, created.text

    resp = await auth_client.patch(
        f"{MONITORS}/{created.json()['id']}", json={"url": PRIVATE_HTTP}
    )
    assert resp.status_code == 422, resp.text
    current = await auth_client.get(f"{MONITORS}/{created.json()['id']}")
    assert current.json()["url"] == PUBLIC_URL


# --- Check-now: no cloud-side execution for assigned monitors ----------------------------


async def test_check_now_rejected_for_assigned_monitors(auth_client, ssrf_strict):
    agent = await _create_agent(auth_client)
    # Issue #180: monitor names are unique per org now, and this loop
    # creates two monitors — hand each one a distinct name.
    for index, url in enumerate((PRIVATE_HTTP, PUBLIC_URL)):
        created = await _create_monitor(
            auth_client, name=f"Probe {index}", url=url, probe_agent_id=agent["id"]
        )
        assert created.status_code == 201, created.text
        resp = await auth_client.post(
            f"{MONITORS}/{created.json()['id']}/check-now"
        )
        assert resp.status_code == 422, resp.text
        assert "probe agent" in resp.json()["detail"]


async def test_check_now_still_works_unassigned(auth_client, ssrf_strict):
    created = await _create_monitor(auth_client)
    assert created.status_code == 201, created.text
    # Real request either way (up, or down with an error) — mirrors
    # test_api's check-now tolerance; the endpoint must succeed.
    resp = await auth_client.post(f"{MONITORS}/{created.json()['id']}/check-now")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] in ("up", "down")


# --- Revision restore: same effective rule ---------------------------------------------------


async def _latest_revision_id(auth_client, monitor_id: int) -> int:
    resp = await auth_client.get(f"{MONITORS}/{monitor_id}/revisions")
    assert resp.status_code == 200, resp.text
    return resp.json()[0]["id"]


async def _edit_snapshot_url(revision_id: int, url: str) -> None:
    """Simulate a pre-guard/hand-edited snapshot carrying a private url."""
    async with AsyncSessionLocal() as db:
        row = await db.get(MonitorRevision, revision_id)
        assert row is not None
        snapshot = dict(row.snapshot)
        snapshot["url"] = url
        row.snapshot_json = json.dumps(snapshot)
        await db.commit()


async def test_restore_unassigned_private_snapshot_rejected(auth_client, ssrf_strict):
    created = await _create_monitor(auth_client)
    assert created.status_code == 201, created.text
    monitor_id = created.json()["id"]
    patched = await auth_client.patch(
        f"{MONITORS}/{monitor_id}", json={"name": "Renamed"}
    )
    assert patched.status_code == 200, patched.text

    revision_id = await _latest_revision_id(auth_client, monitor_id)
    await _edit_snapshot_url(revision_id, PRIVATE_HTTP)

    resp = await auth_client.post(
        f"{MONITORS}/{monitor_id}/revisions/{revision_id}/restore"
    )
    assert resp.status_code == 422, resp.text
    current = await auth_client.get(f"{MONITORS}/{monitor_id}")
    assert current.json()["url"] == PUBLIC_URL
    assert current.json()["probe_agent_id"] is None


async def test_restore_assigned_private_snapshot_ok(auth_client, ssrf_strict):
    agent = await _create_agent(auth_client)
    created = await _create_monitor(auth_client, probe_agent_id=agent["id"])
    assert created.status_code == 201, created.text
    monitor_id = created.json()["id"]
    patched = await auth_client.patch(
        f"{MONITORS}/{monitor_id}", json={"name": "Renamed"}
    )
    assert patched.status_code == 200, patched.text
    # Sanity: the recorded snapshot carries the assignment.
    revisions = await auth_client.get(f"{MONITORS}/{monitor_id}/revisions")
    assert revisions.json()[0]["snapshot"]["probe_agent_id"] == agent["id"]

    revision_id = revisions.json()[0]["id"]
    await _edit_snapshot_url(revision_id, PRIVATE_HTTP)

    resp = await auth_client.post(
        f"{MONITORS}/{monitor_id}/revisions/{revision_id}/restore"
    )
    assert resp.status_code == 200, resp.text
    current = await auth_client.get(f"{MONITORS}/{monitor_id}")
    assert current.json()["url"] == PRIVATE_HTTP
    assert current.json()["probe_agent_id"] == agent["id"]
    assert current.json()["probe_agent_name"] == "Office runner"
