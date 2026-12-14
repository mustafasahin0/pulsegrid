"""Issue #292: a recovered upstream must release the escalation hold.

``Incident.suppressed_by_dependency`` records why an incident opened, not
that the monitor is still collateral. It is stamped once at incident
creation (``apply_check_results``) and never cleared, while the V4.2
escalation sweep (#152) read it as a live hold condition. A downstream
monitor that stayed down after its upstream recovered was therefore held
forever — and because the initial alert/webhook was suppressed at creation,
the escalation page was the incident's only remaining notification. A
still-down monitor was permanently un-paged.

The fix makes the escalation dependency leg evaluate CURRENT state
(:func:`worker._down_dependencies`) on every sweep, mirroring how the
silence and maintenance legs are re-evaluated. The creation-time stamp keeps
its meaning for the dispatch/webhook/remediation legs; it is not cleared.

The main case below is written from the issue's failure sequence and the
V12.2 dependency feature, not from the implementation: upstream U down +
downstream D down → D's incident opens suppressed → U recovers while D stays
down → the sweep must page. It fails on the unfixed base (which trusts the
stale stamp) and passes on the fixed head.
"""
from datetime import UTC, datetime

from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import CheckResult, Incident, IncidentUpdate, Monitor

NOW = datetime.now(UTC)


# --- Helpers ---------------------------------------------------------------------
async def _create_channel(client, emails=("oncall@test.io",)) -> dict:
    resp = await client.post(
        "/api/v1/alert-channels",
        json={"type": "email", "config": {"emails": list(emails)}},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_policy(client, channel_id: int, delays=(0,)) -> dict:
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


async def _create_monitor(
    client, name: str, policy_id: int | None = None, **overrides
) -> dict:
    payload = {
        "name": name,
        "url": f"https://{name.lower().replace(' ', '-')}.test.io/health",
    }
    if policy_id is not None:
        payload["escalation_policy_id"] = policy_id
    payload.update(overrides)
    resp = await client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _link(client, monitor_id: int, upstream_id: int) -> None:
    resp = await client.post(
        f"/api/v1/monitors/{monitor_id}/dependencies",
        json={"depends_on_monitor_id": upstream_id},
    )
    assert resp.status_code == 201, resp.text


async def _set_monitor_status(
    monitor_id: int, status: str, is_active: bool | None = None
) -> None:
    """Pin a monitor's cached state (the worker normally writes it)."""
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        monitor.last_status = status
        if is_active is not None:
            monitor.is_active = is_active
        await db.commit()


async def _run_cycle(monitor_id: int, status: str):
    """One synthetic check cycle straight through the worker (no HTTP)."""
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


async def _open_incident(client, monitor_id: int, title="API down") -> dict:
    resp = await client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "critical"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _open_incident_row(monitor_id: int) -> Incident | None:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(Incident)
            .where(
                Incident.monitor_id == monitor_id,
                Incident.status != "resolved",
            )
            .order_by(Incident.id.desc())
        )


async def _incident_row(incident_id: int) -> Incident:
    async with AsyncSessionLocal() as db:
        return await db.get(Incident, incident_id)


async def _set_incident_flag(incident_id: int, value: bool | None) -> None:
    async with AsyncSessionLocal() as db:
        incident = await db.get(Incident, incident_id)
        incident.suppressed_by_dependency = value
        await db.commit()


async def _current_down_dependencies(monitor_id: int) -> list[str]:
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        return await worker._down_dependencies(db, monitor)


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


async def _sweep() -> list:
    async with AsyncSessionLocal() as db:
        return await worker.escalate_incidents(db)


def _capture_dispatch(monkeypatch) -> list[tuple[str, int | None]]:
    """Record escalation dispatches at the sweep's own boundary.

    ``sent == []`` proves no page left the sweep; a contained incident id
    proves the held step finally paged.
    """
    sent: list[tuple[str, int | None]] = []

    async def fake_send(db, channel, subject, body, incident_id=None):
        sent.append((channel.type, incident_id))

    monkeypatch.setattr(worker, "_send_channel_message", fake_send)
    return sent


async def _downstream_incident_open_while_upstream_down(
    auth_client,
) -> tuple[dict, dict, dict, dict, object]:
    """The issue's opening sequence, driven by the real worker.

    U down + D down → ``apply_check_results`` opens D's incident with the
    collateral stamp. The initial alert/webhook is suppressed at creation,
    which is what makes the later escalation page the only notification.
    """
    channel = await _create_channel(auth_client)
    policy = await _create_policy(auth_client, channel["id"], delays=(0,))
    upstream = await _create_monitor(auth_client, "Upstream DB")
    downstream = await _create_monitor(
        auth_client, "Downstream API", policy_id=policy["id"]
    )
    await _link(auth_client, downstream["id"], upstream["id"])

    await _set_monitor_status(upstream["id"], "down")
    events = await _run_cycle(downstream["id"], "down")

    incident = await _open_incident_row(downstream["id"])
    assert incident is not None
    assert incident.suppressed_by_dependency is True
    # The creation-time suppression is real: no webhook events at all, so
    # no alert, outbound webhook, subscriber fan-out or remediation fired.
    assert [name for name, _ in events.webhook_events] == []
    assert any(name == "incident.opened" for name, _ in events.live_events)
    return channel, policy, upstream, downstream, incident


# --- The defect: a recovered upstream must release the hold -----------------------
async def test_recovered_upstream_releases_held_escalation(
    auth_client, monkeypatch
):
    """Issue #292's exact sequence: U recovers, D stays down → page sent.

    Fails on the unfixed base (the stale stamp holds forever) and passes on
    the fixed head (current state says no dependency is down).
    """
    sent = _capture_dispatch(monkeypatch)
    (
        _channel,
        _policy,
        upstream,
        downstream,
        incident,
    ) = await _downstream_incident_open_while_upstream_down(auth_client)

    # U recovers; D stays down and its incident stays open.
    await _set_monitor_status(upstream["id"], "up")
    assert await _current_down_dependencies(downstream["id"]) == []
    assert (await _incident_row(incident.id)).status != "resolved"

    results = await _sweep()

    assert sent == [("email", incident.id)], (
        "a recovered upstream left the still-down monitor un-paged"
    )
    assert len(results) == 1
    row = await _incident_row(incident.id)
    assert row.current_escalation_step == 1
    assert row.last_escalated_at is not None
    updates = await _escalation_updates(incident.id)
    assert len(updates) == 1
    assert "Escalation step 1/1" in updates[0].message
    # The creation-time stamp is deliberately NOT cleared: it still records
    # why the incident opened for the dispatch/webhook/remediation legs.
    assert row.suppressed_by_dependency is True


# --- Control: the sweep mechanics are fine ----------------------------------------
async def test_cleared_stamp_control_pages_like_the_fix(auth_client, monkeypatch):
    """With the stamp cleared to None and everything else identical, the
    page is sent. This isolates the defect to the stale stamp rather than
    the sweep mechanics (and passes at both heads)."""
    sent = _capture_dispatch(monkeypatch)
    (
        _channel,
        _policy,
        upstream,
        _downstream,
        incident,
    ) = await _downstream_incident_open_while_upstream_down(auth_client)
    await _set_monitor_status(upstream["id"], "up")
    await _set_incident_flag(incident.id, None)

    results = await _sweep()

    assert len(results) == 1
    assert sent == [("email", incident.id)], sent
    assert (await _incident_row(incident.id)).current_escalation_step == 1


# --- Current state is the hold condition (the chosen direction) --------------------
async def test_current_down_dependency_holds_even_without_the_stamp(
    auth_client, monkeypatch
):
    """The escalation leg evaluates current state, not the opening stamp.

    An operator-declared incident (flag None) on a monitor whose upstream is
    currently down is collateral NOW, so its step is held. This pins the
    chosen direction (issue #292's "current state" option) and proves the
    hold still exists while it is justified.
    """
    sent = _capture_dispatch(monkeypatch)
    channel = await _create_channel(auth_client)
    policy = await _create_policy(auth_client, channel["id"], delays=(0,))
    upstream = await _create_monitor(auth_client, "Held Upstream")
    downstream = await _create_monitor(
        auth_client, "Held Downstream", policy_id=policy["id"]
    )
    await _link(auth_client, downstream["id"], upstream["id"])
    incident = await _open_incident(auth_client, downstream["id"])
    assert (await _incident_row(incident["id"])).suppressed_by_dependency is None

    await _set_monitor_status(upstream["id"], "down")

    results = await _sweep()

    assert sent == [], "a currently-collateral incident was paged"
    assert results == []
    row = await _incident_row(incident["id"])
    assert row.current_escalation_step == 0
    assert row.last_escalated_at is None
    assert await _escalation_updates(incident["id"]) == []


async def test_paused_dependency_does_not_hold_escalation(
    auth_client, monkeypatch
):
    """A paused monitor's stale 'down' status must not suppress a page.

    ``_down_dependencies`` already excludes paused monitors for exactly this
    reason; the new escalation leg inherits that guard instead of
    over-suppressing.
    """
    sent = _capture_dispatch(monkeypatch)
    channel = await _create_channel(auth_client)
    policy = await _create_policy(auth_client, channel["id"], delays=(0,))
    upstream = await _create_monitor(auth_client, "Paused Upstream")
    downstream = await _create_monitor(
        auth_client, "Paused Downstream", policy_id=policy["id"]
    )
    await _link(auth_client, downstream["id"], upstream["id"])
    incident = await _open_incident(auth_client, downstream["id"])

    await _set_monitor_status(upstream["id"], "down", is_active=False)

    results = await _sweep()

    assert len(results) == 1
    assert sent == [("email", incident["id"])], sent
    assert (await _incident_row(incident["id"])).current_escalation_step == 1


async def test_fail_open_when_current_dependency_check_raises(
    auth_client, monkeypatch
):
    """The new dependency leg stays fail-open: a raising check pages.

    Directly exercises the #292 call path — before the fix the escalation
    sweep never called ``_down_dependencies``, so this failure mode did not
    exist.
    """
    sent = _capture_dispatch(monkeypatch)
    channel = await _create_channel(auth_client)
    policy = await _create_policy(auth_client, channel["id"], delays=(0,))
    downstream = await _create_monitor(
        auth_client, "Fail Open Downstream", policy_id=policy["id"]
    )
    incident = await _open_incident(auth_client, downstream["id"])

    async def boom(db, monitor):
        raise RuntimeError("dependency lookup exploded")

    monkeypatch.setattr(worker, "_down_dependencies", boom)

    results = await _sweep()

    assert len(results) == 1
    assert sent == [("email", incident["id"])], (
        "a failing current-state dependency check silently dropped the page"
    )
    assert (await _incident_row(incident["id"])).current_escalation_step == 1
