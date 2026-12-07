"""V4.2 escalation policy tests: policy CRUD + monitor binding, and the
worker escalation sweep (step-by-step advancement, delay gating, halt on
acknowledgement)."""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import Incident, IncidentUpdate


# --- Helpers ---------------------------------------------------------------------
async def _create_channel(client, emails=("oncall@test.io",)):
    resp = await client.post(
        "/api/v1/alert-channels",
        json={"type": "email", "config": {"emails": list(emails)}},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_policy(client, channel_id, delays, name="Primary on-call", **kw):
    resp = await client.post(
        "/api/v1/escalation-policies",
        json={
            "name": name,
            "steps": [
                {"alert_channel_id": channel_id, "delay_minutes": d} for d in delays
            ],
            **kw,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(client, policy_id=None, name="API"):
    payload = {"name": name, "url": "https://example.com/health"}
    if policy_id is not None:
        payload["escalation_policy_id"] = policy_id
    resp = await client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _open_incident(client, monitor_id, title="API down"):
    resp = await client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "critical"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _get_incident(incident_id: int) -> Incident | None:
    async with AsyncSessionLocal() as db:
        return await db.get(Incident, incident_id)


async def _escalation_updates(incident_id: int) -> list[IncidentUpdate]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(IncidentUpdate).where(
                        IncidentUpdate.incident_id == incident_id,
                        IncidentUpdate.message.like("Escalation step%"),
                    )
                )
            ).all()
        )


async def _rewind_last_escalated(incident_id: int, minutes: int) -> None:
    """Push last_escalated_at into the past (naive UTC — SQLite strips tz)."""
    async with AsyncSessionLocal() as db:
        incident = await db.get(Incident, incident_id)
        incident.last_escalated_at = (
            datetime.now(UTC) - timedelta(minutes=minutes)
        ).replace(tzinfo=None)
        await db.commit()


async def _sweep() -> list:
    async with AsyncSessionLocal() as db:
        return await worker.escalate_incidents(db)


# --- Policy CRUD ------------------------------------------------------------------
async def test_policy_crud(auth_client):
    ch1 = await _create_channel(auth_client, ("one@test.io",))
    ch2 = await _create_channel(auth_client, ("two@test.io",))

    policy = await _create_policy(
        auth_client, ch1["id"], [0, 15], description="Follow the runbook"
    )
    assert policy["name"] == "Primary on-call"
    assert policy["description"] == "Follow the runbook"
    assert [s["step_order"] for s in policy["steps"]] == [1, 2]
    assert [s["delay_minutes"] for s in policy["steps"]] == [0, 15]
    assert all(s["alert_channel_id"] == ch1["id"] for s in policy["steps"])

    listed = (await auth_client.get("/api/v1/escalation-policies")).json()
    assert [p["id"] for p in listed] == [policy["id"]]
    assert len(listed[0]["steps"]) == 2

    # Patch: rename + replace the steps wholesale (re-numbered from 1).
    resp = await auth_client.patch(
        f"/api/v1/escalation-policies/{policy['id']}",
        json={"name": "Renamed", "steps": [{"alert_channel_id": ch2["id"], "delay_minutes": 5}]},
    )
    assert resp.status_code == 200, resp.text
    updated = resp.json()
    assert updated["name"] == "Renamed"
    assert len(updated["steps"]) == 1
    assert updated["steps"][0]["step_order"] == 1
    assert updated["steps"][0]["alert_channel_id"] == ch2["id"]

    resp = await auth_client.delete(f"/api/v1/escalation-policies/{policy['id']}")
    assert resp.status_code == 204
    assert (await auth_client.get("/api/v1/escalation-policies")).json() == []

    # Unknown id 404s everywhere.
    assert (
        await auth_client.get(f"/api/v1/escalation-policies/{policy['id']}")
    ).status_code == 404


async def test_policy_validation(auth_client):
    # Empty step list is rejected.
    resp = await auth_client.post(
        "/api/v1/escalation-policies", json={"name": "Empty", "steps": []}
    )
    assert resp.status_code == 422
    # Unknown / foreign alert channel is rejected with 400.
    resp = await auth_client.post(
        "/api/v1/escalation-policies",
        json={
            "name": "Bad channel",
            "steps": [{"alert_channel_id": 99999, "delay_minutes": 0}],
        },
    )
    assert resp.status_code == 400


async def test_policy_audit_actions_recorded(auth_client):
    ch = await _create_channel(auth_client)
    policy = await _create_policy(auth_client, ch["id"], [0])
    await auth_client.delete(f"/api/v1/escalation-policies/{policy['id']}")
    resp = await auth_client.get(
        "/api/v1/audit-logs?action=escalation_policy.create"
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["resource_type"] == "escalation_policy"
    resp = await auth_client.get(
        "/api/v1/audit-logs?action=escalation_policy.delete"
    )
    assert resp.json()["total"] == 1


# --- Monitor binding ----------------------------------------------------------------
async def test_monitor_escalation_policy_binding(auth_client):
    ch = await _create_channel(auth_client)
    policy = await _create_policy(auth_client, ch["id"], [0])

    monitor = await _create_monitor(auth_client, policy_id=policy["id"])
    assert monitor["escalation_policy_id"] == policy["id"]

    # Unbinding via null is allowed.
    resp = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}", json={"escalation_policy_id": None}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["escalation_policy_id"] is None

    # Rebinding to a nonexistent policy is rejected.
    resp = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}", json={"escalation_policy_id": 99999}
    )
    assert resp.status_code == 400

    # Deleting the policy unbinds the monitor (SQLite has no ON DELETE SET NULL).
    resp = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}", json={"escalation_policy_id": policy["id"]}
    )
    assert resp.status_code == 200
    await auth_client.delete(f"/api/v1/escalation-policies/{policy['id']}")
    resp = await auth_client.get(f"/api/v1/monitors/{monitor['id']}")
    assert resp.json()["escalation_policy_id"] is None


# --- Worker escalation sweep ----------------------------------------------------------
async def test_worker_escalates_step_by_step(auth_client):
    ch = await _create_channel(auth_client)
    policy = await _create_policy(auth_client, ch["id"], [0, 60])
    monitor = await _create_monitor(auth_client, policy_id=policy["id"])
    incident = await _open_incident(auth_client, monitor["id"])

    # Sweep 1: step 1 (delay 0, measured from started_at) fires immediately.
    results = await _sweep()
    assert len(results) == 1
    row = await _get_incident(incident["id"])
    assert row.current_escalation_step == 1
    assert row.last_escalated_at is not None
    updates = await _escalation_updates(incident["id"])
    assert len(updates) == 1
    assert "step 1/2" in updates[0].message
    assert updates[0].is_public is False

    # Immediate re-sweep: step 2 (delay 60) is not due yet.
    assert await _sweep() == []
    row = await _get_incident(incident["id"])
    assert row.current_escalation_step == 1

    # Rewind last_escalated_at so step 2's delay has elapsed.
    await _rewind_last_escalated(incident["id"], minutes=120)
    results = await _sweep()
    assert len(results) == 1
    row = await _get_incident(incident["id"])
    assert row.current_escalation_step == 2
    updates = await _escalation_updates(incident["id"])
    assert len(updates) == 2
    assert "step 2/2" in updates[1].message

    # Steps exhausted: no further escalation.
    assert await _sweep() == []


async def test_worker_halts_escalation_once_acknowledged(auth_client):
    ch = await _create_channel(auth_client)
    policy = await _create_policy(auth_client, ch["id"], [0])
    monitor = await _create_monitor(auth_client, policy_id=policy["id"])
    incident = await _open_incident(auth_client, monitor["id"])

    resp = await auth_client.post(f"/api/v1/incidents/{incident['id']}/acknowledge")
    assert resp.status_code == 200, resp.text

    assert await _sweep() == []
    row = await _get_incident(incident["id"])
    assert row.current_escalation_step == 0
    assert row.last_escalated_at is None
    assert await _escalation_updates(incident["id"]) == []


async def test_worker_ignores_incidents_without_policy(auth_client):
    # Monitor with no policy bound: its incidents never escalate.
    monitor = await _create_monitor(auth_client)
    incident = await _open_incident(auth_client, monitor["id"])
    assert await _sweep() == []
    row = await _get_incident(incident["id"])
    assert row.current_escalation_step == 0
