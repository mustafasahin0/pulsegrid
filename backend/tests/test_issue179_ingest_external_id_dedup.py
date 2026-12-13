"""Regression tests for #179: inbound ingest opened a duplicate incident for
every sequential repeat of the same external_id.

The issue's repro, in its own words: *"Every such repeat POST to
/ingest/{token} with auto_create_incident enabled opens another incident with
the same title - there is no dedupe on (integration_id, external_id) and no
link to the still-open incident from the first delivery. One firing external
alert therefore accumulates an unbounded series of duplicate open incidents
(each also inflating recurrence cluster counts) instead of repeated events on
one incident."*

``ingest_alert`` (``app.api.v1.inbound``) stored the ``InboundEvent`` and,
when ``auto_create_incident`` was set, always inserted a brand-new
``Incident`` — ``external_id`` (documented by migration 0027 as the
source-system identifier for dedup/correlation) was never read back for
comparison, so a retrying sender or an Alertmanager re-notify interval
multiplied incidents.

The fix looks up the most recent still-open incident this integration opened
for a prior event carrying the same ``external_id`` and links the repeat event
to it (returning that incident's id) instead of creating a new one.
Deliberately unchanged: repeats *without* an ``external_id`` keep opening
incidents — every event of an id-less integration falls back to the same
"<name> alert" title, so title-fingerprint dedupe would collapse distinct
alerts into one incident forever (silent under-delivery on an alerting path) —
and a repeat arriving *after* the prior incident was resolved opens a new
incident (a re-fired alert is a new occurrence; the V11.2 recurrence cluster
still groups them).

Distinct from #125 (ingest incidents never dispatched alerts — fixed) and
#147 (concurrent same-fingerprint creation failing on the cluster unique
constraint — fixed): this bug is sequential repeats succeeding silently.
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.v1 import inbound as inbound_mod
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import IncidentCluster

BASE = "/api/v1/inbound-integrations"
INGEST = "/api/v1/ingest"


# --- Helpers ---------------------------------------------------------------------
async def _create_integration(auth_client, name: str = "Alertmanager", **overrides):
    resp = await auth_client.post(BASE, json={"name": name, **overrides})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _ingest(token: str, json_body: dict):
    """POST to the public ingest URL (anonymous — the token is the auth)."""
    ac = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    return await ac.post(f"{INGEST}/{token}", json=json_body)


# --- Core regression: sequential repeats collapse onto one incident ----------------
async def test_sequential_repeat_links_to_one_incident(auth_client):
    integration = await _create_integration(auth_client)
    token = integration["ingest_token"]
    body = {
        "title": "Disk usage > 90%",
        "severity": "critical",
        "external_id": "amgr-alert-7f3",
    }

    first = await _ingest(token, body)
    assert first.status_code == 200, first.text
    # The sender retries / Alertmanager re-notifies: same body, same id.
    second = await _ingest(token, body)
    assert second.status_code == 200, second.text

    first_id = first.json()["incident_id"]
    second_id = second.json()["incident_id"]
    assert first_id is not None
    # The repeat returned the SAME incident id instead of a new one.
    assert second_id == first_id

    # Exactly one incident exists for the org.
    incidents = (await auth_client.get("/api/v1/incidents")).json()
    assert [inc["id"] for inc in incidents] == [first_id]

    # Both deliveries are stored as events, linked to that one incident.
    events = (await auth_client.get(f"{BASE}/{integration['id']}/events")).json()
    assert len(events) == 2
    assert all(event["incident_id"] == first_id for event in events)
    assert all(event["external_id"] == "amgr-alert-7f3" for event in events)

    # The counter advanced for every delivery.
    fetched = (await auth_client.get(f"{BASE}/{integration['id']}")).json()
    assert fetched["events_received"] == 2

    # The opening transition did not re-fire: still exactly one timeline row.
    updates = (
        await auth_client.get(f"/api/v1/incidents/{first_id}/updates")
    ).json()
    assert len(updates) == 1
    assert "opened by inbound integration" in updates[0]["message"]

    # The recurrence cluster was not inflated by the repeat (the issue's
    # "each also inflating recurrence cluster counts" complaint).
    async with AsyncSessionLocal() as db:
        clusters = (await db.scalars(select(IncidentCluster))).all()
    assert len(clusters) == 1
    assert clusters[0].occurrence_count == 1


async def test_repeat_does_not_redeliver_incident_opened(auth_client, monkeypatch):
    """A linked repeat must not re-dispatch the opening transition.

    ``incident.opened`` already fired on the first delivery and nothing
    downstream would re-emit it later; re-firing it per retry would spam
    every channel on the sender's repeat interval.
    """
    calls: list[tuple[int, int]] = []

    async def fake_dispatch(db, org_id, incident):
        calls.append((org_id, incident.id))

    monkeypatch.setattr(inbound_mod, "_dispatch_incident_opened", fake_dispatch)

    integration = await _create_integration(auth_client)
    token = integration["ingest_token"]
    body = {"title": "CPU saturation", "external_id": "amgr-cpu-1"}

    first = await _ingest(token, body)
    assert first.status_code == 200, first.text
    repeat = await _ingest(token, body)
    assert repeat.status_code == 200, repeat.text

    # Dispatched exactly once — for the opening delivery only.
    assert calls == [(integration["org_id"], first.json()["incident_id"])]


# --- Scope boundaries: the dedupe must not over-reach -------------------------------
async def test_distinct_external_ids_open_separate_incidents(auth_client):
    integration = await _create_integration(auth_client)
    token = integration["ingest_token"]

    first = await _ingest(token, {"title": "Alert A", "external_id": "ext-a"})
    second = await _ingest(token, {"title": "Alert B", "external_id": "ext-b"})
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["incident_id"] is not None
    assert second.json()["incident_id"] is not None
    assert second.json()["incident_id"] != first.json()["incident_id"]

    incidents = (await auth_client.get("/api/v1/incidents")).json()
    assert len(incidents) == 2


async def test_idless_repeats_still_open_incidents(auth_client):
    """No external_id → no dedupe (the fallback title is shared by every
    event of an id-less integration, so collapsing on it would silently
    suppress all of its future alerts)."""
    integration = await _create_integration(auth_client, "Cron Watcher")
    token = integration["ingest_token"]
    body = {"title": "Job late"}  # deliberately identical, no external_id

    first = await _ingest(token, body)
    second = await _ingest(token, body)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["incident_id"] is not None
    assert second.json()["incident_id"] is not None
    assert second.json()["incident_id"] != first.json()["incident_id"]

    incidents = (await auth_client.get("/api/v1/incidents")).json()
    assert len(incidents) == 2


async def test_same_external_id_other_integration_isolated(auth_client):
    """The lookup is scoped to the integration: one sender's external_id
    must never correlate onto another integration's incidents."""
    one = await _create_integration(auth_client, "Grafana")
    two = await _create_integration(auth_client, "PagerDuty")
    body = {"title": "Shared id", "external_id": "shared-1"}

    first = await _ingest(one["ingest_token"], body)
    second = await _ingest(two["ingest_token"], body)
    assert first.status_code == 200, first.text
    assert second.status_code == 200, second.text
    assert first.json()["incident_id"] is not None
    assert second.json()["incident_id"] is not None
    assert second.json()["incident_id"] != first.json()["incident_id"]

    incidents = (await auth_client.get("/api/v1/incidents")).json()
    assert len(incidents) == 2


async def test_repeat_after_resolution_opens_new_incident(auth_client):
    """A re-fired alert after the incident was resolved is a new occurrence:
    only a STILL-OPEN incident absorbs a repeat."""
    integration = await _create_integration(auth_client)
    token = integration["ingest_token"]
    body = {"title": "Flapping disk", "external_id": "amgr-flap-9"}

    first = await _ingest(token, body)
    assert first.status_code == 200, first.text
    incident_id = first.json()["incident_id"]

    resolved = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200, resolved.text
    assert resolved.json()["status"] == "resolved"

    again = await _ingest(token, body)
    assert again.status_code == 200, again.text
    new_id = again.json()["incident_id"]
    assert new_id is not None
    assert new_id != incident_id

    incidents = (await auth_client.get("/api/v1/incidents")).json()
    assert len(incidents) == 2

    # Newest event links to the NEW incident; the original stays linked to
    # the resolved one.
    events = (await auth_client.get(f"{BASE}/{integration['id']}/events")).json()
    assert events[0]["incident_id"] == new_id
    assert events[1]["incident_id"] == incident_id
