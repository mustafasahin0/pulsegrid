"""Issue #152: the escalation sweep must not page through suppressed incidents.

``worker.escalate_incidents`` advances open, unacknowledged incidents through
their escalation policy and notifies the step's alert channel. Before this fix
it consulted none of the three suppression mechanisms the rest of the worker
honours, so an incident covered by

* an active :class:`~app.models.AlertSilence` (``worker.is_alert_silenced`` —
  previously called only from ``dispatch_alerts``),
* an active maintenance window (``worker._maintenance_suppresses`` — previously
  called only from ``apply_check_results``), or
* the V12.2 ``suppressed_by_dependency`` collateral flag (documented in
  ``models.Incident`` as "skipped by alert/webhook dispatch, subscriber
  notifications, and V12.1 remediation")

still escalated to its channel. Each suppressed incident must instead be HELD
at its current step — ``current_escalation_step`` / ``last_escalated_at``
untouched and no ``IncidentUpdate`` written, mirroring the existing
inactive-channel hold — so escalation resumes once the suppression lifts.

Because this is an alerting path, the suppression check FAILS OPEN: a check
that raises is logged and the page still goes out. Under-delivery is a missed
page, which is worse than a noisy one.

Seed convention mirrors ``test_v6_silences.py``: windows straddle
``datetime.now(UTC)`` (SQLite returns naive UTC on read; the helpers treat
naive as UTC).
"""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import AlertSilence, Incident, IncidentUpdate, Monitor


# --- Helpers ---------------------------------------------------------------------
async def _create_channel(client, emails=("oncall@test.io",)):
    resp = await client.post(
        "/api/v1/alert-channels",
        json={"type": "email", "config": {"emails": list(emails)}},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_policy(client, channel_id, delays=(0,)):
    resp = await client.post(
        "/api/v1/escalation-policies",
        json={
            "name": "Primary on-call",
            "steps": [
                {"alert_channel_id": channel_id, "delay_minutes": d} for d in delays
            ],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(client, policy_id, name="API"):
    resp = await client.post(
        "/api/v1/monitors",
        json={
            "name": name,
            "url": "https://example.com/health",
            "escalation_policy_id": policy_id,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _open_incident(client, monitor_id, title="API down"):
    resp = await client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "critical"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _armed(client):
    """A monitor bound to a single immediate escalation step, with one incident."""
    channel = await _create_channel(client)
    policy = await _create_policy(client, channel["id"], (0,))
    monitor = await _create_monitor(client, policy["id"])
    incident = await _open_incident(client, monitor["id"])
    return channel, policy, monitor, incident


async def _create_silence(client, monitor_id=None, **overrides):
    now = datetime.now(UTC)
    payload = {
        "name": "Deploy freeze",
        "starts_at": (now - timedelta(hours=1)).isoformat(),
        "ends_at": (now + timedelta(hours=1)).isoformat(),
    }
    if monitor_id is not None:
        payload["monitor_id"] = monitor_id
    payload.update(overrides)
    resp = await client.post("/api/v1/silences", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_window(client, monitor_id=None, **overrides):
    now = datetime.now(UTC)
    payload = {
        "title": "Patch Tuesday",
        "starts_at": (now - timedelta(hours=1)).isoformat(),
        "ends_at": (now + timedelta(hours=1)).isoformat(),
    }
    if monitor_id is not None:
        payload["monitor_id"] = monitor_id
    payload.update(overrides)
    resp = await client.post("/api/v1/maintenance-windows", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _capture_dispatch(monkeypatch):
    """Record escalation channel dispatches instead of really sending them.

    Spies on the sweep's own dispatch boundary, so ``sent == []`` proves the
    sweep never reached the channel and ``len(sent) == 1`` proves a page went
    out — independent of any transport configuration.
    """
    sent: list[tuple[str, int | None]] = []

    async def fake_send(db, channel, subject, body, incident_id=None):
        sent.append((channel.type, incident_id))

    monkeypatch.setattr(worker, "_send_channel_message", fake_send)
    return sent


async def _sweep() -> list:
    async with AsyncSessionLocal() as db:
        return await worker.escalate_incidents(db)


async def _incident_row(incident_id: int) -> Incident:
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


async def _set_suppressed_by_dependency(incident_id: int) -> None:
    """Stamp the V12.2 collateral flag the worker sets on its own."""
    async with AsyncSessionLocal() as db:
        incident = await db.get(Incident, incident_id)
        incident.suppressed_by_dependency = True
        await db.commit()


async def _link_dependency(client, monitor_id: int, upstream_id: int) -> None:
    resp = await client.post(
        f"/api/v1/monitors/{monitor_id}/dependencies",
        json={"depends_on_monitor_id": upstream_id},
    )
    assert resp.status_code == 201, resp.text


async def _set_monitor_status(monitor_id: int, status: str) -> None:
    """Pin a monitor's cached status (the worker normally writes it)."""
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        monitor.last_status = status
        await db.commit()


async def _silence_row(silence_id: int) -> AlertSilence:
    async with AsyncSessionLocal() as db:
        return await db.get(AlertSilence, silence_id)


def _held(incident: Incident) -> None:
    """Assert the incident was held: nothing advanced, nothing recorded."""
    assert incident.current_escalation_step == 0
    assert incident.last_escalated_at is None


# --- Baseline: the spy sees a real page when nothing suppresses -------------------
async def test_baseline_escalation_pages_when_unsuppressed(auth_client, monkeypatch):
    """Proves the dispatch spy is wired and the sweep would page at all.

    Without this the suppression tests below could pass vacuously.
    """
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)

    results = await _sweep()

    assert len(results) == 1
    assert sent == [("email", incident["id"])], sent
    row = await _incident_row(incident["id"])
    assert row.current_escalation_step == 1
    assert row.last_escalated_at is not None
    updates = await _escalation_updates(incident["id"])
    assert len(updates) == 1
    assert "step 1/1" in updates[0].message


# --- Silence ----------------------------------------------------------------------
async def test_active_silence_holds_escalation(auth_client, monkeypatch):
    """An org-wide active silence suppresses the escalation page (issue #152)."""
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)
    silence = await _create_silence(auth_client, monitor_id=None)

    results = await _sweep()

    assert sent == [], f"silenced incident was still paged: {sent}"
    assert results == []
    _held(await _incident_row(incident["id"]))
    assert await _escalation_updates(incident["id"]) == []
    # Mirrors dispatch_alerts: the silence tallies the suppressed alert.
    row = await _silence_row(silence["id"])
    assert row.suppressed_count == 1


async def test_monitor_scoped_silence_holds_escalation(auth_client, monkeypatch):
    """A silence scoped to the incident's own monitor holds the page too."""
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)
    await _create_silence(auth_client, monitor_id=monitor["id"])

    results = await _sweep()

    assert sent == [], f"silenced incident was still paged: {sent}"
    assert results == []
    _held(await _incident_row(incident["id"]))


async def test_silence_for_other_monitor_does_not_hold(auth_client, monkeypatch):
    """Over-suppression guard: another monitor's silence must not page-block."""
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)
    other = await _create_monitor(auth_client, policy["id"], name="Other")
    await _create_silence(auth_client, monitor_id=other["id"])

    results = await _sweep()

    assert len(results) == 1
    assert sent == [("email", incident["id"])], sent
    assert (await _incident_row(incident["id"])).current_escalation_step == 1


async def test_escalation_resumes_when_silence_expires(auth_client, monkeypatch):
    """The hold is a hold, not a drop: expiring the silence resumes paging."""
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)
    silence = await _create_silence(auth_client)

    assert await _sweep() == []
    assert sent == []
    _held(await _incident_row(incident["id"]))

    resp = await auth_client.post(f"/api/v1/silences/{silence['id']}/expire")
    assert resp.status_code == 200, resp.text

    results = await _sweep()

    assert len(results) == 1
    assert sent == [("email", incident["id"])], sent
    row = await _incident_row(incident["id"])
    assert row.current_escalation_step == 1
    assert len(await _escalation_updates(incident["id"])) == 1


# --- Maintenance window ------------------------------------------------------------
async def test_monitor_maintenance_window_holds_escalation(
    auth_client, monkeypatch
):
    """An active window covering the monitor suppresses the escalation page."""
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)
    await _create_window(auth_client, monitor_id=monitor["id"])

    results = await _sweep()

    assert sent == [], f"incident under maintenance was still paged: {sent}"
    assert results == []
    _held(await _incident_row(incident["id"]))
    assert await _escalation_updates(incident["id"]) == []


async def test_org_wide_maintenance_window_holds_escalation(auth_client, monkeypatch):
    """A NULL-monitor (org-wide) window covers every monitor, too."""
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)
    await _create_window(auth_client, monitor_id=None)

    results = await _sweep()

    assert sent == [], f"incident under org-wide maintenance was still paged: {sent}"
    assert results == []
    _held(await _incident_row(incident["id"]))


async def test_window_for_other_monitor_does_not_hold(auth_client, monkeypatch):
    """Over-suppression guard: another monitor's window must not page-block."""
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)
    other = await _create_monitor(auth_client, policy["id"], name="Other")
    await _create_window(auth_client, monitor_id=other["id"])

    assert len(await _sweep()) == 1
    assert sent == [("email", incident["id"])], sent
    assert (await _incident_row(incident["id"])).current_escalation_step == 1


# --- Dependency suppression ---------------------------------------------------------
async def test_suppressed_by_dependency_holds_escalation(auth_client, monkeypatch):
    """A V12.2 collateral incident is held while its upstream is still down.

    Issue #292: the escalation hold is now evaluated from the monitor's
    CURRENT dependency state, not from the creation-time stamp alone — a
    recovered upstream releases it (see
    ``test_issue292_dependency_escalation_hold.py``). This case keeps the
    collateral incident and the still-down upstream, so the hold applies.
    """
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)
    upstream = await _create_monitor(auth_client, policy["id"], name="Upstream")
    await _link_dependency(auth_client, monitor["id"], upstream["id"])
    await _set_monitor_status(upstream["id"], "down")
    await _set_suppressed_by_dependency(incident["id"])

    results = await _sweep()

    assert sent == [], f"dependency-suppressed incident was still paged: {sent}"
    assert results == []
    _held(await _incident_row(incident["id"]))
    assert await _escalation_updates(incident["id"]) == []


async def test_unsuppressed_dependency_flag_still_pages(auth_client, monkeypatch):
    """Guard against over-suppression: False / NULL flags page as before."""
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)
    assert (await _incident_row(incident["id"])).suppressed_by_dependency is None

    assert len(await _sweep()) == 1
    assert sent == [("email", incident["id"])], sent


# --- Fail-open: an erroring suppression check must never drop a page -----------------
async def test_fail_open_when_silence_check_raises(auth_client, monkeypatch):
    """A raising silence check pages rather than silently dropping the alert."""

    async def boom(db, org_id, monitor_id, severity):
        raise RuntimeError("silence lookup exploded")

    monkeypatch.setattr(worker, "is_alert_silenced", boom)
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)

    results = await _sweep()

    assert len(results) == 1
    assert sent == [("email", incident["id"])], (
        "a failing suppression check silently dropped the escalation page"
    )
    row = await _incident_row(incident["id"])
    assert row.current_escalation_step == 1


async def test_fail_open_when_maintenance_check_raises(auth_client, monkeypatch):
    """A raising maintenance check pages rather than silently dropping."""

    async def boom(db, monitor):
        raise RuntimeError("maintenance lookup exploded")

    monkeypatch.setattr(worker, "_maintenance_suppresses", boom)
    sent = await _capture_dispatch(monkeypatch)
    channel, policy, monitor, incident = await _armed(auth_client)

    assert len(await _sweep()) == 1
    assert sent == [("email", incident["id"])], (
        "a failing suppression check silently dropped the escalation page"
    )
    assert (await _incident_row(incident["id"])).current_escalation_step == 1


async def test_fail_open_when_dependency_check_raises(auth_client, monkeypatch):
    """The dependency leg fails open too: a raising check must not hold.

    Issue #292: the escalation leg now reads the monitor's current
    dependency state, so this stubs the two query checks before it and
    makes ``_down_dependencies`` itself raise.
    """

    async def no_silence(db, org_id, monitor_id, severity):
        return None

    async def no_window(db, monitor):
        return False

    async def boom(db, monitor):
        raise RuntimeError("dependency lookup exploded")

    monkeypatch.setattr(worker, "is_alert_silenced", no_silence)
    monkeypatch.setattr(worker, "_maintenance_suppresses", no_window)
    monkeypatch.setattr(worker, "_down_dependencies", boom)

    class FakeRow:
        id = 999
        org_id = 1
        severity = "critical"

    async with AsyncSessionLocal() as db:
        reason, silence = await worker._escalation_suppression(
            db, FakeRow(), FakeRow()
        )

    assert reason is None, "a failing dependency check was treated as a suppression"
    assert silence is None
