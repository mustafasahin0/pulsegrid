"""Regression tests for #115: incidents opened via check-now and the
manual / template paths never fire remediation actions.

``run_remediation_from_events`` is the entry point that fires every enabled
``incident_opened`` action for a freshly opened incident. The worker cycle
(``_process_monitor``) and probe-agent result ingestion both call it right
after dispatching alerts and webhooks, so an incident opened through either
of those paths triggers its configured auto-remediation.

The check-now endpoint (``app.api.v1.monitors.check_now``) and
``_dispatch_incident_event`` — shared by manual ``POST /incidents`` and
``POST /incident-templates/{id}/declare`` — emitted the very same
``incident.opened`` event to alert channels and outbound webhooks, but never
called it: no ``RemediationRun`` was recorded and the action URL was never
hit. The loss is permanent for that incident, because
``apply_check_results`` only opens an incident when none is already open, so
later worker cycles see the existing incident and never re-emit
``incident.opened``.

Every test follows the issue's repro — configure an enabled action, then open
an incident through one of the three entry points — and asserts the action
fired exactly once (one outbound HTTP call, one ``RemediationRun`` bound to
the incident that was opened). Outbound HTTP is faked through the
``app.core.remediation._make_client`` seam, as in ``test_v12_remediation.py``;
no real socket is touched.
"""
import socket

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import Incident, RemediationRun

HOOK_URL = "https://remediate.test.io/hook"


# --- Faked HTTP client (same seam as test_v12_remediation.py) ------------------


class _FakeResponse:
    def __init__(self, status_code: int):
        self.status_code = status_code


class _FakeClient:
    """Stand-in for httpx.AsyncClient; records every ``request`` call."""

    calls: list[dict] = []

    async def __aenter__(self):
        return self

    async def __aexit__(self, *args):
        return False

    async def request(self, method, url, content=None, headers=None):
        type(self).calls.append({"method": method, "url": url, "content": content})
        return _FakeResponse(200)


@pytest.fixture()
def fake_http(monkeypatch):
    _FakeClient.calls = []
    monkeypatch.setattr("app.core.remediation._make_client", _FakeClient)
    return _FakeClient


# --- Helpers ---------------------------------------------------------------------


def _closed_port() -> int:
    """A TCP port nothing listens on — an instant connection refused."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


async def _create_down_monitor(auth_client, name: str) -> dict:
    """A TCP monitor whose check-now probe fails instantly (issue #82 pattern)."""
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": name,
            "url": f"127.0.0.1:{_closed_port()}",
            "monitor_type": "tcp",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_action(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name, "url": HOOK_URL}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/remediation-actions", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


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


async def _open_incidents(monitor_id: int) -> list[Incident]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Incident).where(
                        Incident.monitor_id == monitor_id,
                        Incident.status != "resolved",
                    )
                )
            ).all()
        )


async def _check_now(auth_client, monitor_id: int):
    resp = await auth_client.post(f"/api/v1/monitors/{monitor_id}/check-now")
    assert resp.status_code == 200, resp.text
    return resp.json()


# --- The issue's repro: check-now ------------------------------------------------


async def test_check_now_opened_incident_fires_scoped_action(
    auth_client, fake_http
):
    """The issue's exact repro: an enabled action scoped to a monitor, then
    check-now against a down target until ``failure_threshold`` (default 1)
    is reached. The incident opens — and now fires the action exactly once.

    On the buggy code the incident opened and alerts/webhooks fired, but no
    ``RemediationRun`` was recorded and the action URL was never called.
    """
    monitor = await _create_down_monitor(auth_client, "CheckNowDown")
    action = await _create_action(
        auth_client, "Restart check-now target", monitor_id=monitor["id"]
    )

    result = await _check_now(auth_client, monitor["id"])
    assert result["status"] == "down"

    incidents = await _open_incidents(monitor["id"])
    assert len(incidents) == 1, [i.title for i in incidents]

    assert len(fake_http.calls) == 1, fake_http.calls
    assert fake_http.calls[0]["url"] == HOOK_URL

    runs = await _runs_for(action["id"])
    assert len(runs) == 1
    assert runs[0].status == "success"
    assert runs[0].incident_id == incidents[0].id
    assert runs[0].response_code == 200


async def test_check_now_org_wide_action_fires(auth_client, fake_http):
    """Parity for the org-wide (``monitor_id`` NULL) action shape too."""
    monitor = await _create_down_monitor(auth_client, "OrgWideDown")
    action = await _create_action(auth_client, "Org wide responder")

    await _check_now(auth_client, monitor["id"])

    incidents = await _open_incidents(monitor["id"])
    assert len(incidents) == 1
    assert len(fake_http.calls) == 1
    runs = await _runs_for(action["id"])
    assert len(runs) == 1
    assert runs[0].incident_id == incidents[0].id


async def test_check_now_fires_remediation_exactly_once(auth_client, fake_http):
    """A still-down monitor must not re-fire on the next check-now.

    ``apply_check_results`` opens an incident only when none is open, so the
    second cycle emits no ``incident.opened`` and must not trigger another
    action run — the fix fires on the *event*, not on every check.
    """
    monitor = await _create_down_monitor(auth_client, "OnceDown")
    action = await _create_action(
        auth_client, "Fire once", monitor_id=monitor["id"]
    )

    await _check_now(auth_client, monitor["id"])
    assert len(fake_http.calls) == 1
    incidents = await _open_incidents(monitor["id"])
    assert len(incidents) == 1

    # Second cycle: still down, incident already open.
    second = await _check_now(auth_client, monitor["id"])
    assert second["status"] == "down"
    assert len(await _open_incidents(monitor["id"])) == 1
    assert len(fake_http.calls) == 1, fake_http.calls
    assert len(await _runs_for(action["id"])) == 1


async def test_check_now_action_scoped_to_other_monitor_does_not_fire(
    auth_client, fake_http
):
    """Tenant/scoping guard: an action scoped to a *different* monitor of the
    same org must not fire for this incident."""
    monitor = await _create_down_monitor(auth_client, "ScopedA")
    other = await _create_down_monitor(auth_client, "ScopedB")
    action = await _create_action(
        auth_client, "Only for ScopedB", monitor_id=other["id"]
    )

    await _check_now(auth_client, monitor["id"])

    assert len(await _open_incidents(monitor["id"])) == 1
    assert fake_http.calls == []
    assert await _runs_for(action["id"]) == []


# --- The issue's repro: manual create and template declare -----------------------


async def test_manual_incident_create_fires_scoped_action(auth_client, fake_http):
    """``POST /incidents`` shares ``_dispatch_incident_event`` with the
    template path, so a manually declared incident fires its action too."""
    monitor = await _create_down_monitor(auth_client, "ManualDown")
    action = await _create_action(
        auth_client, "Manual responder", monitor_id=monitor["id"]
    )

    resp = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "Declared by hand", "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    incident_id = resp.json()["id"]

    assert len(fake_http.calls) == 1, fake_http.calls
    assert fake_http.calls[0]["url"] == HOOK_URL
    runs = await _runs_for(action["id"])
    assert len(runs) == 1
    assert runs[0].status == "success"
    assert runs[0].incident_id == incident_id


async def test_template_declare_fires_scoped_action(auth_client, fake_http):
    """``POST /incident-templates/{id}/declare`` — the third entry point the
    issue names — fires the action for the incident it opens."""
    monitor = await _create_down_monitor(auth_client, "TemplateDown")
    action = await _create_action(
        auth_client, "Template responder", monitor_id=monitor["id"]
    )
    tpl = await auth_client.post(
        "/api/v1/incident-templates",
        json={"name": "Outage runbook", "default_title": "Declared outage"},
    )
    assert tpl.status_code == 201, tpl.text

    declared = await auth_client.post(
        f"/api/v1/incident-templates/{tpl.json()['id']}/declare",
        json={"monitor_id": monitor["id"]},
    )
    assert declared.status_code == 201, declared.text
    incident_id = declared.json()["incident"]["id"]

    assert len(fake_http.calls) == 1, fake_http.calls
    runs = await _runs_for(action["id"])
    assert len(runs) == 1
    assert runs[0].status == "success"
    assert runs[0].incident_id == incident_id


async def test_manual_resolve_does_not_fire_remediation(auth_client, fake_http):
    """Guard on the shared dispatch helper: ``incident.resolved`` must stay a
    no-op for remediation (only ``incident_opened`` is a supported trigger),
    so resolving the manually opened incident adds no second run."""
    monitor = await _create_down_monitor(auth_client, "ResolveGuard")
    action = await _create_action(
        auth_client, "Open-only responder", monitor_id=monitor["id"]
    )

    created = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "To resolve", "severity": "major"},
    )
    assert created.status_code == 201, created.text
    assert len(fake_http.calls) == 1

    patched = await auth_client.patch(
        f"/api/v1/incidents/{created.json()['id']}", json={"status": "resolved"}
    )
    assert patched.status_code == 200, patched.text

    assert len(fake_http.calls) == 1, fake_http.calls
    assert len(await _runs_for(action["id"])) == 1
