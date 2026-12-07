"""V12.1: auto-remediation — webhook actions fired when incidents open.

Covers the CRUD API (defaults, scoping, wholesale header replacement,
monitor FK validation), RBAC (member reads / cannot mutate, anonymous
401), org isolation (404s on every endpoint + worker cross-org no-op),
the audit trail, template rendering (unit + end-to-end body capture),
cooldown skip/expire semantics, run recording with a faked HTTP client
(success / non-2xx / transport error), monitor-scoped vs org-wide firing
(incl. heartbeat incidents) and the worker event entry point.

Outbound HTTP is faked via the ``app.core.remediation._make_client``
seam — no real sockets are touched (the ASGI test client stays intact).
"""
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.remediation import (
    execute_remediation_action,
    maybe_run_remediation,
    render_remediation_template,
    run_remediation_from_events,
)
from app.main import app
from app.models import (
    AuditLog,
    Incident,
    Organization,
    RemediationAction,
    RemediationRun,
)

BASE = "/api/v1/remediation-actions"
HOOK_URL = "https://remediate.test.io/hook"


# --- Faked HTTP client ------------------------------------------------------------


class _FakeResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code


class _FakeClient:
    """Stand-in for httpx.AsyncClient; records every ``request`` call.

    Class-level knobs (``status_code`` / ``error``) let each test decide
    the outcome; ``calls`` captures method/url/body/headers for
    template-rendering assertions.
    """

    calls: list[dict] = []
    status_code = 200
    error: Exception | None = None

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def request(self, method, url, content=None, headers=None):
        type(self).calls.append(
            {"method": method, "url": url, "content": content, "headers": headers}
        )
        if type(self).error is not None:
            raise type(self).error
        return _FakeResponse(type(self).status_code)


@pytest.fixture()
def fake_http(monkeypatch):
    _FakeClient.calls = []
    _FakeClient.status_code = 200
    _FakeClient.error = None
    monkeypatch.setattr("app.core.remediation._make_client", _FakeClient)
    return _FakeClient


# --- Helpers ---------------------------------------------------------------------


async def _create_action(auth_client, url: str = HOOK_URL, **overrides) -> dict:
    payload = {"name": "Restart web tier", "url": url}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name, "url": f"https://{name.lower()}.test.io/health"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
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


async def _org_id(name: str = "Test Org") -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(Organization.id).where(Organization.name == name)
        )


async def _seed_incident(
    org_name: str = "Test Org",
    monitor_id: int | None = None,
) -> int:
    """Insert an incident row directly (no monitor required for scoping
    tests; ``monitor_id=None`` behaves like a heartbeat incident)."""
    async with AsyncSessionLocal() as db:
        oid = await db.scalar(
            select(Organization.id).where(Organization.name == org_name)
        )
        incident = Incident(
            org_id=oid,
            monitor_id=monitor_id,
            title="Seeded outage",
            severity="major",
            status="investigating",
        )
        db.add(incident)
        await db.commit()
        await db.refresh(incident)
        return incident.id


async def _seed_run(
    action_id: int,
    status: str = "success",
    *,
    created_at: datetime | None = None,
    incident_id: int | None = None,
) -> int:
    async with AsyncSessionLocal() as db:
        run = RemediationRun(
            action_id=action_id,
            incident_id=incident_id,
            status=status,
            created_at=created_at or datetime.now(UTC),
            response_code=200 if status == "success" else None,
        )
        db.add(run)
        await db.commit()
        await db.refresh(run)
        return run.id


async def _runs_for(action_id: int) -> list[RemediationRun]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(RemediationRun)
                    .where(RemediationRun.action_id == action_id)
                    .order_by(RemediationRun.id)
                )
            ).all()
        )


# --- CRUD & validation ------------------------------------------------------------


async def test_create_defaults_and_list(auth_client):
    action = await _create_action(auth_client)
    assert action["name"] == "Restart web tier"
    assert action["url"] == HOOK_URL
    assert action["monitor_id"] is None
    assert action["monitor_name"] is None
    assert action["trigger"] == "incident_opened"
    assert action["action_type"] == "webhook"
    assert action["method"] == "POST"
    assert action["headers"] == {}
    assert action["body_template"] is None
    assert action["cooldown_seconds"] == 0
    assert action["enabled"] is True
    assert action["org_id"] == await _org_id()

    resp = await auth_client.get(BASE)
    assert resp.status_code == 200, resp.text
    assert [a["id"] for a in resp.json()] == [action["id"]]


async def test_create_monitor_scoping_returns_monitor_name(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    action = await _create_action(auth_client, monitor_id=monitor["id"])
    assert action["monitor_id"] == monitor["id"]
    assert action["monitor_name"] == "API"

    got = await auth_client.get(f"{BASE}/{action['id']}")
    assert got.status_code == 200, got.text
    assert got.json()["monitor_name"] == "API"


async def test_create_foreign_monitor_400(auth_client):
    other = await _register_extra_client("other@test.io", "Other Org")
    other_monitor = await _create_monitor(other, "Foreign")
    resp = await auth_client.post(
        BASE, json={"name": "Bad scope", "url": HOOK_URL, "monitor_id": other_monitor["id"]}
    )
    assert resp.status_code == 400


async def test_patch_updates_fields(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    action = await _create_action(
        auth_client,
        monitor_id=monitor["id"],
        headers={"X-Team": "sre"},
        body_template='{"m": "{{monitor.name}}"}',
        cooldown_seconds=300,
    )
    resp = await auth_client.patch(
        f"{BASE}/{action['id']}",
        json={
            "name": "Scale web tier",
            "method": "PUT",
            "headers": {"X-Team": "platform"},
            "body_template": None,
            "cooldown_seconds": 60,
            "enabled": False,
            "monitor_id": None,  # explicit null => org-wide
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Scale web tier"
    assert body["method"] == "PUT"
    # Headers replaced wholesale, not merged.
    assert body["headers"] == {"X-Team": "platform"}
    assert body["body_template"] is None
    assert body["cooldown_seconds"] == 60
    assert body["enabled"] is False
    assert body["monitor_id"] is None
    assert body["monitor_name"] is None


async def test_patch_foreign_monitor_400(auth_client):
    other = await _register_extra_client("other2@test.io", "Other Org 2")
    other_monitor = await _create_monitor(other, "Foreign2")
    action = await _create_action(auth_client)
    resp = await auth_client.patch(
        f"{BASE}/{action['id']}", json={"monitor_id": other_monitor["id"]}
    )
    assert resp.status_code == 400


async def test_validation_422s(auth_client):
    for payload in (
        {"name": "", "url": HOOK_URL},  # empty name
        {"name": "x", "url": "short"},  # url too short
        {"name": "x", "url": HOOK_URL, "method": "BREW"},  # bad method
        {"name": "x", "url": HOOK_URL, "cooldown_seconds": -1},
        {"name": "x", "url": HOOK_URL, "cooldown_seconds": 604801},
        {"name": "x", "url": HOOK_URL, "trigger": "incident_resolved"},
    ):
        resp = await auth_client.post(BASE, json=payload)
        assert resp.status_code == 422, payload


# --- RBAC & auth ------------------------------------------------------------------


async def test_rbac_member_reads_but_cannot_mutate(auth_client):
    member = await _make_teammate(auth_client, "mem@test.io", "Mem", "member")
    admin = await _make_teammate(auth_client, "adm@test.io", "Adm", "admin")

    assert (await member.get(BASE)).status_code == 200
    assert (
        await member.post(BASE, json={"name": "Nope", "url": HOOK_URL})
    ).status_code == 403
    action = await _create_action(auth_client)
    assert (
        await member.patch(f"{BASE}/{action['id']}", json={"name": "Nope"})
    ).status_code == 403
    assert (await member.delete(f"{BASE}/{action['id']}")).status_code == 403
    assert (await member.post(f"{BASE}/{action['id']}/test")).status_code == 403

    # Admin (writer) can mutate.
    assert (
        await admin.patch(f"{BASE}/{action['id']}", json={"name": "Renamed"})
    ).status_code == 200


async def test_anonymous_unauthorized(client):
    assert (await client.get(BASE)).status_code == 401
    assert (
        await client.post(BASE, json={"name": "x", "url": HOOK_URL})
    ).status_code == 401


# --- Org isolation -----------------------------------------------------------------


async def test_org_isolation_api(auth_client):
    action = await _create_action(auth_client)
    other = await _register_extra_client("other3@test.io", "Other Org 3")

    for method, path in (
        ("get", f"{BASE}/{action['id']}"),
        ("patch", f"{BASE}/{action['id']}"),
        ("delete", f"{BASE}/{action['id']}"),
        ("post", f"{BASE}/{action['id']}/test"),
        ("get", f"{BASE}/{action['id']}/runs"),
    ):
        # PATCH needs a (empty) JSON body or request validation 422s first.
        kwargs = {"json": {}} if method == "patch" else {}
        resp = await other.request(method, path, **kwargs)
        assert resp.status_code == 404, (method, path, resp.status_code)

    # The other org's own list is empty; the original action is intact.
    assert (await other.get(BASE)).json() == []
    assert (await auth_client.get(f"{BASE}/{action['id']}")).status_code == 200


async def test_delete_and_audit_trail(auth_client):
    action = await _create_action(auth_client)
    resp = await auth_client.delete(f"{BASE}/{action['id']}")
    assert resp.status_code == 204

    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.action.in_(["remediation.create", "remediation.delete"])
                )
            )
        ).all()
    by_action = {row.action: row for row in rows}
    assert set(by_action) == {"remediation.create", "remediation.delete"}
    assert by_action["remediation.create"].resource_type == "remediation_action"
    # resource_id is a string column on AuditLog.
    assert by_action["remediation.delete"].resource_id == str(action["id"])


# --- Runs log ----------------------------------------------------------------------


async def test_runs_listing(auth_client):
    action = await _create_action(auth_client)
    now = datetime.now(UTC)
    first = await _seed_run(action["id"], "success", created_at=now - timedelta(hours=2))
    second = await _seed_run(action["id"], "failed", created_at=now - timedelta(hours=1))

    resp = await auth_client.get(f"{BASE}/{action['id']}/runs")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert [r["id"] for r in body] == [second, first]  # newest first
    assert body[0]["status"] == "failed"

    limited = await auth_client.get(f"{BASE}/{action['id']}/runs?limit=1")
    assert [r["id"] for r in limited.json()] == [second]


# --- Template rendering -------------------------------------------------------------


def test_render_template_unit():
    assert (
        render_remediation_template("{{monitor.name}} down #{{incident.id}}", "API", 42)
        == "API down #42"
    )
    # Whitespace inside the braces is tolerated.
    assert render_remediation_template("{{ monitor.name }}/{{incident.id}}", "API", 7) == "API/7"
    # Unknown placeholders are left untouched.
    assert render_remediation_template("{{other.var}} {{monitor.name}}", "API", 1) == "{{other.var}} API"
    # Missing monitor name (heartbeat incident) / missing incident (manual test).
    assert render_remediation_template("[{{monitor.name}}]", None, 3) == "[]"
    assert render_remediation_template("#{{incident.id}}", "API", None) == "#0"


async def test_render_template_end_to_end_body(auth_client, fake_http):
    monitor = await _create_monitor(auth_client, "Payments")
    action = await _create_action(
        auth_client,
        monitor_id=monitor["id"],
        body_template='{"monitor": "{{monitor.name}}", "incident": {{incident.id}}, "op": "restart"}',
        headers={"X-Token": "abc"},
    )
    incident_id = await _seed_incident(monitor_id=monitor["id"])
    async with AsyncSessionLocal() as db:
        await maybe_run_remediation(db, await _org_id(), incident_id)

    assert len(fake_http.calls) == 1
    call = fake_http.calls[0]
    assert call["method"] == "POST"
    assert call["url"] == HOOK_URL
    assert call["content"] == (
        f'{{"monitor": "Payments", "incident": {incident_id}, "op": "restart"}}'
    )
    # JSON content-type default + custom header.
    assert call["headers"]["Content-Type"] == "application/json"
    assert call["headers"]["X-Token"] == "abc"

    runs = await _runs_for(action["id"])
    assert len(runs) == 1
    assert runs[0].status == "success"
    assert runs[0].incident_id == incident_id
    assert runs[0].response_code == 200
    assert runs[0].duration_ms is not None


# --- Cooldown ------------------------------------------------------------------------


async def test_cooldown_skips_then_fires_after_window(auth_client, fake_http):
    now = datetime.now(UTC)
    action = await _create_action(auth_client, cooldown_seconds=3600)
    incident_id = await _seed_incident()
    oid = await _org_id()

    # Recent successful attempt => blocked, recorded as skipped, no HTTP call.
    recent = await _seed_run(action["id"], "success", created_at=now - timedelta(seconds=60))
    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, oid, incident_id)
    assert fake_http.calls == []
    assert len(runs) == 1
    assert runs[0].status == "skipped"
    assert runs[0].incident_id == incident_id
    assert "cooldown" in (runs[0].error or "")
    assert runs[0].response_code is None

    # The skip must not extend the window: with the old attempt still the
    # last real one, a second call is skipped again without any HTTP call.
    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, oid, incident_id)
    assert fake_http.calls == []
    assert [r.status for r in runs] == ["skipped"]

    # Window elapsed => fires for real.
    async with AsyncSessionLocal() as db:
        run = await db.get(RemediationRun, recent)
        run.created_at = now - timedelta(hours=2)
        await db.commit()
    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, oid, incident_id)
    assert len(fake_http.calls) == 1
    assert runs[0].status == "success"

    # A skipped run never counts as an attempt: right after the success the
    # next fire is blocked by the (fresh) success, not by the skips.
    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, oid, incident_id)
    assert runs[0].status == "skipped"
    assert len(fake_http.calls) == 1


# --- Run recording outcomes ------------------------------------------------------------


async def _fire_once(auth_client, fake_http, **action_overrides) -> RemediationRun:
    """Create an action + incident and fire it once; returns the run."""
    action = await _create_action(auth_client, **action_overrides)
    incident_id = await _seed_incident()
    async with AsyncSessionLocal() as db:
        await maybe_run_remediation(db, await _org_id(), incident_id)
    runs = await _runs_for(action["id"])
    assert len(runs) == 1
    return runs[0]


async def test_run_records_success(auth_client, fake_http):
    fake_http.status_code = 204
    run = await _fire_once(auth_client, fake_http)
    assert run.status == "success"
    assert run.response_code == 204
    assert run.error is None


async def test_run_records_non_2xx_failure(auth_client, fake_http):
    fake_http.status_code = 503
    run = await _fire_once(auth_client, fake_http)
    assert run.status == "failed"
    assert run.response_code == 503
    assert run.error == "HTTP 503"


async def test_run_records_transport_error(auth_client, fake_http):
    fake_http.error = httpx.ConnectError("connection refused")
    run = await _fire_once(auth_client, fake_http)
    assert run.status == "failed"
    assert run.response_code is None
    assert run.error.startswith("ConnectError:")


async def test_execute_direct_no_body_sends_no_content_type(auth_client, fake_http):
    action = await _create_action(auth_client)  # no body_template
    async with AsyncSessionLocal() as db:
        model = await db.get(RemediationAction, action["id"])
        run = await execute_remediation_action(db, model, incident_id=None, monitor_name=None)
    assert run.status == "success"
    call = fake_http.calls[0]
    assert call["content"] is None
    assert "Content-Type" not in (call["headers"] or {})


# --- Firing rules: scoping, enabled flag, event entry point ----------------------------


async def test_scoped_and_org_wide_actions_both_fire(auth_client, fake_http):
    m1 = await _create_monitor(auth_client, "One")
    m2 = await _create_monitor(auth_client, "Two")
    org_wide = await _create_action(auth_client, name="Org wide")
    scoped = await _create_action(auth_client, name="Scoped", monitor_id=m1["id"])

    # Incident on the scoped monitor: both qualify.
    incident = await _seed_incident(monitor_id=m1["id"])
    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, await _org_id(), incident)
    fired_ids = {r.action_id for r in runs}
    assert fired_ids == {org_wide["id"], scoped["id"]}

    # Incident on the other monitor: org-wide only.
    fake_http.calls.clear()
    incident2 = await _seed_incident(monitor_id=m2["id"])
    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, await _org_id(), incident2)
    assert {r.action_id for r in runs} == {org_wide["id"]}

    # Heartbeat-style incident (no monitor): org-wide only.
    fake_http.calls.clear()
    incident3 = await _seed_incident()
    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, await _org_id(), incident3)
    assert {r.action_id for r in runs} == {org_wide["id"]}


async def test_disabled_action_never_fires(auth_client, fake_http):
    await _create_action(auth_client, enabled=False)
    incident_id = await _seed_incident()
    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, await _org_id(), incident_id)
    assert runs == []
    assert fake_http.calls == []


async def test_worker_cross_org_incident_is_noop(auth_client, fake_http):
    await _create_action(auth_client)
    await _register_extra_client("other4@test.io", "Other Org 4")  # creates the org
    other_incident = await _seed_incident(org_name="Other Org 4")

    # Passing the incident's own org: the action belongs to Test Org only,
    # so nothing fires for it... (the incident's org has no actions).
    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, await _org_id("Other Org 4"), other_incident)
    assert runs == []

    # Passing a mismatched org for the incident: rejected outright.
    async with AsyncSessionLocal() as db:
        runs = await maybe_run_remediation(db, await _org_id("Test Org"), other_incident)
    assert runs == []
    assert fake_http.calls == []


async def test_run_remediation_from_events_entry_point(auth_client, fake_http):
    await _create_action(auth_client)
    incident_id = await _seed_incident()
    events = [
        ("check.status_changed", {"monitor": {"id": 999}}),  # ignored
        ("incident.opened", {"incident": {"id": incident_id}}),  # fires
        ("incident.opened", {"incident": {}}),  # malformed: ignored
        ("incident.opened", {}),  # malformed: ignored
    ]
    async with AsyncSessionLocal() as db:
        await run_remediation_from_events(db, await _org_id(), events)
    assert len(fake_http.calls) == 1
