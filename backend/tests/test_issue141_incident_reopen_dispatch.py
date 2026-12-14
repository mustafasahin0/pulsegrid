"""Regression tests for #141: a manual reopen (``resolved`` -> open PATCH)
dispatched nothing and kept the first lifecycle's acknowledgement.

``patch_incident`` captured ``was_resolved``, applied the new status, cleared
``resolved_at`` for non-resolved statuses, committed, and dispatched
``_dispatch_incident_event`` **only** when transitioning *into* ``resolved``.
A ``resolved`` -> ``investigating``/``identified``/``monitoring`` transition —
reachable from the dashboard's ``STATUS_FLOW`` buttons, which offer every
status — therefore:

* notified nobody: no alert channel, no notification routing rule, no public
  status subscriber, no outbound webhook, no remediation action and no live
  dashboard event (``dispatch_alerts`` only ever saw ``incident.resolved``);
* left the incident escalation-dead: ``acknowledged_at`` / ``acknowledged_by``
  from the first lifecycle were retained, and the worker's
  ``escalate_incidents`` sweep filters on ``Incident.acknowledged_at.is_(None)``;
* and made it permanently un-acknowledgeable: ``POST /{id}/acknowledge``
  answers 409 "Incident already acknowledged" forever.

No worker cycle compensates. ``apply_check_results`` opens an incident only
when the monitor has none open (``Incident.status != "resolved"``), and the
reopened row is no longer ``resolved``, so it is skipped; when the monitor is
healthy nothing re-opens it either. The manual reopen was the one open
transition that notified nobody.

The fix treats the transition as a fresh open lifecycle: it clears the
acknowledgement and dispatches ``incident.opened`` through the same helper
manual creation uses (``publish_live=True`` mirrors the worker's open path and
the inbound-ingest path #125 added).

These tests are written from an *alerting-path* standpoint in both directions.
The original defect is **under**-delivery, so the interesting regression is the
opposite one: the dispatch must fire **exactly once** per resolved -> open
transition. Every delivery assertion below is a delta over a snapshot taken
immediately before the reopen PATCH, and the suite pins that a later PATCH of
an already-open incident, a title-only edit of a resolved incident, a
re-resolve, and a subsequent check cycle all add nothing.

Outbound HTTP is faked through the seams the rest of the suite already uses
(``app.worker.send_slack_alert``, ``app.core.remediation._make_client``); the
webhook test binds a throwaway loopback receiver, exactly as
``test_issue125_inbound_incident_dispatch.py`` does.
"""
import json
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from sqlalchemy import select

from app import worker
from app.core import events as events_mod
from app.core.database import AsyncSessionLocal
from app.models import (
    CheckResult,
    Incident,
    IncidentUpdate,
    Monitor,
    NotificationDelivery,
    RemediationRun,
    SubscriberNotification,
    WebhookDelivery,
)

REMEDIATION_URL = "https://remediate.test.io/hook"
SLACK_URL = "https://hooks.slack.com/services/T000TEST/SECRET-not-in-ledger"
HOOK_SECRET = "whsec_test_issue141"
SUBSCRIBER_ENDPOINT = "https://hooks.test.io/p"

# A distinct, monotonically increasing stamp per synthetic cycle:
# ``_consecutive_down_cycles`` groups recent rows on distinct ``checked_at``
# values, so reusing one stamp would collapse several cycles into one.
_BASE = datetime.now(UTC) - timedelta(minutes=30)

REOPEN_NOTE = "Incident reopened; acknowledgement cleared."


def _at(minutes: int) -> datetime:
    return _BASE + timedelta(minutes=minutes)


# --- Faked outbound HTTP (same seams as test_issue125 / test_issue115) ------------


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
def fake_remediation_http(monkeypatch):
    """Capture remediation action HTTP without touching a socket."""
    _FakeClient.calls = []
    monkeypatch.setattr("app.core.remediation._make_client", _FakeClient)
    return _FakeClient


@pytest.fixture()
def slack(monkeypatch):
    """Capture alert-channel sends; records ``(url, payload)`` per attempt."""
    calls: list[tuple[str, dict]] = []

    async def fake_send(url, payload):
        calls.append((url, payload))
        return 200

    monkeypatch.setattr(worker, "send_slack_alert", fake_send)
    return calls


@pytest.fixture()
def no_email(monkeypatch):
    """Subscriber email delivery is not under test; never open a socket."""
    calls: list[tuple[list[str], str]] = []

    async def fake_send(to_addrs, subject, body):
        calls.append((list(to_addrs), subject))
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)
    return calls


# --- Loopback webhook receiver (same pattern as test_issue125) --------------------

_webhook_posts: list[dict] = []


class _Receiver(BaseHTTPRequestHandler):
    """Captures signed POSTs and replies 200."""

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        _webhook_posts.append(
            {
                "headers": {k.lower(): v for k, v in self.headers.items()},
                "body": self.rfile.read(length),
            }
        )
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"ok")

    def log_message(self, *args):  # keep pytest output clean
        pass


@pytest.fixture()
def receiver():
    server = HTTPServer(("127.0.0.1", 0), _Receiver)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    _webhook_posts.clear()
    yield f"http://127.0.0.1:{server.server_address[1]}/hook"
    server.shutdown()
    server.server_close()
    thread.join(timeout=2)


@pytest.fixture()
def live(monkeypatch):
    """Capture ``publish_org_event`` writes; records ``(channel, json)``."""
    published: list[tuple[str, str]] = []

    class _FakeRedis:
        async def publish(self, channel, data):
            published.append((channel, data))
            return 1

    # conftest points REDIS_URL at a dead port, so the real publish would
    # silently degrade to False; patching the client seam keeps the real
    # ``publish_org_event`` (and its LIVE_EVENTS filter) in the path.
    monkeypatch.setattr(events_mod, "get_redis", lambda: _FakeRedis())
    return published


# --- Setup helpers -----------------------------------------------------------------


async def _create_monitor(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "127.0.0.1:1", "monitor_type": "tcp"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_channel(auth_client) -> dict:
    resp = await auth_client.post(
        "/api/v1/alert-channels",
        json={"type": "slack", "config": {"webhook_url": SLACK_URL}},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_hook(auth_client, url: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/webhooks",
        json={"url": url, "secret": HOOK_SECRET, "events": ["incident.opened"]},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_action(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/remediation-actions",
        json={"name": name, "url": REMEDIATION_URL},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_subscriber(auth_client) -> None:
    """A webhook-channel status subscriber activates immediately (#98's
    double opt-in only gates email addresses)."""
    resp = await auth_client.post(
        "/api/v1/public/status/test-org/subscribe",
        json={"endpoint": SUBSCRIBER_ENDPOINT, "channel": "webhook"},
    )
    assert resp.status_code in (200, 201), resp.text


async def _create_incident(auth_client, monitor_id: int, title: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _patch_status(auth_client, incident_id: int, status: str):
    resp = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"status": status}
    )
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _incident(incident_id: int) -> Incident:
    async with AsyncSessionLocal() as db:
        row = await db.get(Incident, incident_id)
        assert row is not None
        return row


async def _timeline(incident_id: int) -> list[IncidentUpdate]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(IncidentUpdate)
                    .where(IncidentUpdate.incident_id == incident_id)
                    .order_by(IncidentUpdate.id)
                )
            ).all()
        )


async def _counts(channel_id: int, hook_id: int, action_id: int, incident_id: int,
                 slack_calls, live_calls) -> dict:
    """Every observable delivery surface, as one comparable snapshot."""
    async with AsyncSessionLocal() as db:
        ledger = list(
            await db.scalars(
                select(NotificationDelivery).where(
                    NotificationDelivery.channel_id == channel_id
                )
            )
        )
        hooks = list(
            await db.scalars(
                select(WebhookDelivery).where(WebhookDelivery.endpoint_id == hook_id)
            )
        )
        runs = list(
            await db.scalars(
                select(RemediationRun).where(RemediationRun.action_id == action_id)
            )
        )
        subs = list(
            await db.scalars(
                select(SubscriberNotification).where(
                    SubscriberNotification.incident_id == incident_id
                )
            )
        )
    return {
        "slack": len(slack_calls),
        "alert_ledger": len(ledger),
        "alert_opened_ledger": sum(
            1 for d in ledger if d.event_type == "incident.opened"
        ),
        "webhook_posts": len(_webhook_posts),
        "webhook_ledger": len(hooks),
        "remediation_runs": len(runs),
        "remediation_success": sum(1 for r in runs if r.status == "success"),
        "subscriber_rows": len(subs),
        "subscriber_opened_rows": sum(
            1 for s in subs if s.event_type == "incident.opened"
        ),
        "live": len(live_calls),
        "live_opened": sum(
            1 for _, body in live_calls
            if json.loads(body).get("event") == "incident.opened"
        ),
    }


def _delta(before: dict, after: dict) -> dict:
    return {key: after[key] - before[key] for key in before}


async def _run_cycle(monitor_id: int, status: str, minute: int):
    """One synthetic check cycle straight through the worker (no HTTP)."""
    async with AsyncSessionLocal() as db:
        monitor = await db.get(Monitor, monitor_id)
        result = CheckResult(
            monitor_id=monitor_id,
            status=status,
            latency_ms=10,
            error_message="connection refused" if status == "down" else None,
            checked_at=_at(minute),
        )
        events = await worker.apply_check_results(db, monitor, [result])
        await db.commit()
        return events


def _lifecycle(events) -> list[str]:
    return [name for name, _ in events.webhook_events if name.startswith("incident.")]


# --- The issue's repro: the reopen notifies every channel, exactly once -------------


async def test_reopen_notifies_every_channel_exactly_once(
    auth_client, receiver, fake_remediation_http, slack, live, no_email
):
    """The issue's exact repro: open -> acknowledge -> resolve -> reopen.

    On the buggy code the reopen PATCH answered 200 with ``status ==
    "investigating"`` and ``resolved_at is None``, and *nothing* below moved:
    every delta is zero, the acknowledgement survives, and the incident can
    never page again.
    """
    monitor = await _create_monitor(auth_client, "ReopenFanout")
    channel = await _create_channel(auth_client)
    hook = await _create_hook(auth_client, receiver)
    action = await _create_action(auth_client, "Page on-call")
    await _create_subscriber(auth_client)

    incident = await _create_incident(auth_client, monitor["id"], "API error spike")
    incident_id = incident["id"]

    acked = await auth_client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
    assert acked.status_code == 200, acked.text
    assert acked.json()["acknowledged_at"] is not None

    resolved = await _patch_status(auth_client, incident_id, "resolved")
    assert resolved["resolved_at"] is not None

    before = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )

    reopened = await _patch_status(auth_client, incident_id, "investigating")

    assert reopened["status"] == "investigating"
    assert reopened["resolved_at"] is None
    # The acknowledgement belonged to the closed lifecycle.
    assert reopened["acknowledged_at"] is None
    assert reopened["acknowledged_by"] is None

    after = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )
    delta = _delta(before, after)

    # Exactly one delivery per surface — never zero (the bug), never two
    # (the over-delivery this fix must not introduce).
    assert delta["slack"] == 1, delta
    assert slack[-1][0] == SLACK_URL
    assert "API error spike" in slack[-1][1]["text"]
    assert delta["alert_ledger"] == 1, delta
    assert delta["alert_opened_ledger"] == 1, delta
    assert delta["webhook_posts"] == 1, delta
    assert delta["webhook_ledger"] == 1, delta
    assert _webhook_posts[-1]["headers"]["x-pulsegrid-event"] == "incident.opened"
    assert delta["remediation_runs"] == 1, delta
    assert delta["remediation_success"] == 1, delta
    assert delta["subscriber_rows"] == 1, delta
    assert delta["subscriber_opened_rows"] == 1, delta
    # The live stream rides the worker's open path (#125 precedent): the
    # reopen is the only event in this test that publishes.
    assert delta["live"] == 1, delta
    assert delta["live_opened"] == 1, delta
    published = json.loads(live[-1][1])
    assert published["event"] == "incident.opened"
    assert published["incident"]["id"] == incident_id
    assert published["incident"]["status"] == "investigating"

    # The timeline records both the status change and the acknowledgement reset.
    messages = [u.message for u in await _timeline(incident_id)]
    assert any("status changed to investigating" in m for m in messages)
    assert REOPEN_NOTE in messages


async def test_reopen_dispatch_is_not_repeated_by_later_patches(
    auth_client, receiver, fake_remediation_http, slack, live, no_email
):
    """Over-delivery guard: the dispatch keys off the *transition*.

    Once the incident is open again, further PATCHes (status
    investigating -> monitoring, a severity edit) and a re-resolve must add
    nothing; only the next resolved -> open transition may fire.
    """
    monitor = await _create_monitor(auth_client, "ReopenOnce")
    channel = await _create_channel(auth_client)
    hook = await _create_hook(auth_client, receiver)
    action = await _create_action(auth_client, "Page once")
    await _create_subscriber(auth_client)

    incident = await _create_incident(auth_client, monitor["id"], "Only once")
    incident_id = incident["id"]
    await auth_client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
    await _patch_status(auth_client, incident_id, "resolved")

    before = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )
    await _patch_status(auth_client, incident_id, "investigating")
    after_reopen = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )
    assert _delta(before, after_reopen)["slack"] == 1

    # Still open: a status walk and a severity edit add nothing.
    await _patch_status(auth_client, incident_id, "monitoring")
    resp = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"severity": "critical"}
    )
    assert resp.status_code == 200, resp.text
    still_open = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )
    assert _delta(after_reopen, still_open) == {key: 0 for key in before}, (
        "a PATCH of an already-open incident re-notified the org"
    )

    # Re-resolving fires the resolved event once (pre-existing behaviour)...
    await _patch_status(auth_client, incident_id, "resolved")
    after_resolve = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )
    resolve_delta = _delta(still_open, after_resolve)
    assert resolve_delta["slack"] == 1
    assert resolve_delta["alert_opened_ledger"] == 0
    assert resolve_delta["webhook_posts"] == 0  # hook subscribes to opened only
    assert resolve_delta["subscriber_rows"] == 0  # only incident.opened fans out
    assert resolve_delta["live"] == 0  # the resolve path does not publish live
    assert resolve_delta["remediation_runs"] == 0  # resolved is not a trigger

    # ...and a second reopen fires the opened event exactly once more.
    await _patch_status(auth_client, incident_id, "identified")
    after_second = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )
    second_delta = _delta(after_resolve, after_second)
    assert second_delta["slack"] == 1, second_delta
    assert second_delta["alert_opened_ledger"] == 1, second_delta
    assert second_delta["subscriber_opened_rows"] == 1, second_delta
    assert second_delta["live_opened"] == 1, second_delta
    assert second_delta["remediation_runs"] == 1, second_delta


# --- Guard: the reopen detection must not over-match --------------------------------


async def test_title_only_patch_on_a_resolved_incident_keeps_its_acknowledgement(
    auth_client, receiver, fake_remediation_http, slack, live, no_email
):
    """Guard on ``is_reopen``: it is ``was_resolved AND status != resolved``.

    A title/severity edit of a *resolved* incident is not a reopen. Wiping the
    acknowledgement there would silently un-acknowledge a closed incident and
    re-arm its escalation policy — and dispatching ``incident.opened`` would
    re-page the org for an outage that is over.
    """
    monitor = await _create_monitor(auth_client, "TitleEdit")
    channel = await _create_channel(auth_client)
    hook = await _create_hook(auth_client, receiver)
    action = await _create_action(auth_client, "No re-page")
    await _create_subscriber(auth_client)

    incident = await _create_incident(auth_client, monitor["id"], "Typo in title")
    incident_id = incident["id"]
    acked = await auth_client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
    assert acked.status_code == 200, acked.text
    ack_at = acked.json()["acknowledged_at"]
    await _patch_status(auth_client, incident_id, "resolved")

    before = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )
    resp = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"title": "Typo fixed in title"}
    )
    assert resp.status_code == 200, resp.text
    after = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )

    assert _delta(before, after) == {key: 0 for key in before}
    row = await _incident(incident_id)
    assert row.status == "resolved"
    assert row.acknowledged_at is not None
    assert row.acknowledged_at.replace(tzinfo=None) == datetime.fromisoformat(
        ack_at.replace("Z", "+00:00")
    ).replace(tzinfo=None)
    assert [u.message for u in await _timeline(incident_id)].count(REOPEN_NOTE) == 0


async def test_re_resolving_an_already_resolved_incident_dispatches_nothing(
    auth_client, receiver, fake_remediation_http, slack, live, no_email
):
    """Guard on the transition, not the state: ``resolved`` -> ``resolved``.

    A client that re-sends the resolve (or walks status -> resolved twice) must
    not re-notify, and must not clear the acknowledgement of a closed incident.
    """
    monitor = await _create_monitor(auth_client, "DoubleResolve")
    channel = await _create_channel(auth_client)
    hook = await _create_hook(auth_client, receiver)
    action = await _create_action(auth_client, "No double resolve")
    await _create_subscriber(auth_client)

    incident = await _create_incident(auth_client, monitor["id"], "Already over")
    incident_id = incident["id"]
    await auth_client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
    await _patch_status(auth_client, incident_id, "resolved")

    before = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )
    again = await _patch_status(auth_client, incident_id, "resolved")
    after = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )

    assert again["status"] == "resolved"
    assert _delta(before, after) == {key: 0 for key in before}
    row = await _incident(incident_id)
    assert row.acknowledged_at is not None
    assert [u.message for u in await _timeline(incident_id)].count(REOPEN_NOTE) == 0


# --- The two consequences the issue names: acknowledgeable and escalatable ----------


async def test_reopened_incident_can_be_acknowledged_again(auth_client):
    """``POST /acknowledge`` 409s forever while a stale acknowledgement stands."""
    monitor = await _create_monitor(auth_client, "Reack")
    incident = await _create_incident(auth_client, monitor["id"], "Ack me again")
    incident_id = incident["id"]
    assert (
        await auth_client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
    ).status_code == 200

    await _patch_status(auth_client, incident_id, "resolved")
    reopened = await _patch_status(auth_client, incident_id, "investigating")
    assert reopened["acknowledged_at"] is None

    again = await auth_client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
    assert again.status_code == 200, (
        "reopened incident is permanently un-acknowledgeable: the first "
        "lifecycle's acknowledged_at was never cleared"
    )
    assert again.json()["acknowledged_at"] is not None


async def test_reopened_incident_escalates_again(auth_client):
    """The escalation sweep filters on ``acknowledged_at IS NULL``.

    A retained acknowledgement made the reopened incident escalation-dead
    forever. With the acknowledgement cleared the sweep sees it again — and the
    policy's first step (delay 0, measured from ``started_at``) fires.
    """
    channel_resp = await auth_client.post(
        "/api/v1/alert-channels",
        json={"type": "email", "config": {"emails": ["oncall@test.io"]}},
    )
    assert channel_resp.status_code == 201, channel_resp.text
    channel_id = channel_resp.json()["id"]
    policy_resp = await auth_client.post(
        "/api/v1/escalation-policies",
        json={
            "name": "Primary on-call",
            "steps": [{"alert_channel_id": channel_id, "delay_minutes": 0}],
        },
    )
    assert policy_resp.status_code == 201, policy_resp.text
    policy_id = policy_resp.json()["id"]

    monitor = await _create_monitor(auth_client, "EscalateReopen")
    bound = await auth_client.patch(
        f"/api/v1/monitors/{monitor['id']}", json={"escalation_policy_id": policy_id}
    )
    assert bound.status_code == 200, bound.text

    incident = await _create_incident(auth_client, monitor["id"], "Needs paging")
    incident_id = incident["id"]
    await auth_client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
    await _patch_status(auth_client, incident_id, "resolved")

    # While resolved the sweep skips it (status filter) — and would skip it
    # anyway on the stale acknowledgement.
    assert await _sweep() == []

    await _patch_status(auth_client, incident_id, "investigating")
    results = await _sweep()

    assert len(results) == 1, (
        "reopened incident is escalation-dead: the first lifecycle's "
        "acknowledged_at kept it out of the sweep's IS NULL filter"
    )
    row = await _incident(incident_id)
    assert row.current_escalation_step == 1
    assert row.acknowledged_at is None
    updates = [
        u
        for u in await _timeline(incident_id)
        if u.message.startswith("Escalation step")
    ]
    assert len(updates) == 1


async def _sweep() -> list:
    async with AsyncSessionLocal() as db:
        return await worker.escalate_incidents(db)


# --- No worker cycle re-emits the reopen (the issue's "nothing compensates") --------


async def test_worker_does_not_re_emit_opened_after_a_manual_reopen(
    auth_client, receiver, fake_remediation_http, slack, live, no_email
):
    """Exactly-once across check cycles, not just across PATCHes.

    The issue notes the worker never compensates for the silent reopen. The
    same fact is what keeps this fix from becoming per-cycle spam: the reopened
    row is no longer ``resolved``, so ``apply_check_results``' "no incident
    open" query skips it and emits no second ``incident.opened``.
    """
    monitor = await _create_monitor(auth_client, "NoReEmit")
    channel = await _create_channel(auth_client)
    hook = await _create_hook(auth_client, receiver)
    action = await _create_action(auth_client, "Fire once")
    await _create_subscriber(auth_client)

    incident = await _create_incident(auth_client, monitor["id"], "Opened by hand")
    incident_id = incident["id"]
    await auth_client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
    await _patch_status(auth_client, incident_id, "resolved")
    await _patch_status(auth_client, incident_id, "investigating")

    before = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )

    cycle = await _run_cycle(monitor["id"], "down", 0)

    assert _lifecycle(cycle) == [], (
        "the worker re-opened an incident that was already open"
    )
    after = await _counts(
        channel["id"], hook["id"], action["id"], incident_id, slack, live
    )
    assert _delta(before, after) == {key: 0 for key in before}, (
        "a healthy-or-down check cycle re-notified the org for the same reopen"
    )
    rows = await _incidents(monitor["id"])
    assert len(rows) == 1
    assert rows[0].status == "investigating"


async def _incidents(monitor_id: int) -> list[Incident]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(Incident).where(Incident.monitor_id == monitor_id)
                )
            ).all()
        )


# --- The #140 auto-resolve interaction (pre-existing, deliberately unchanged) -------


async def test_reopen_of_an_operator_declared_incident_survives_a_healthy_cycle(
    auth_client,
):
    """The fix is not a no-op for an operator-declared incident.

    #140's auto-resolve branch only admits the worker's own down incident —
    since #280 identified by its ``Incident.kind`` marker rather than by the
    ``"<monitor> is down"`` title it used to compare against — when the previous
    cycle was not a down one, so a declared incident reopened by hand stays open
    across healthy cycles and stays notifyable, acknowledgeable and escalatable.
    """
    monitor = await _create_monitor(auth_client, "DeclaredReopen")
    # previous_status becomes "up", so the steady-healthy guard is live.
    await _run_cycle(monitor["id"], "up", 0)

    incident = await _create_incident(
        auth_client, monitor["id"], "Payment provider outage (declared)"
    )
    incident_id = incident["id"]
    await auth_client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
    await _patch_status(auth_client, incident_id, "resolved")
    reopened = await _patch_status(auth_client, incident_id, "investigating")
    assert reopened["acknowledged_at"] is None

    await _run_cycle(monitor["id"], "up", 1)

    rows = await _incidents(monitor["id"])
    assert len(rows) == 1
    assert rows[0].status == "investigating", (
        "#140 closed an operator-declared incident on an unrelated healthy check"
    )
    assert rows[0].resolved_at is None
    assert rows[0].acknowledged_at is None


async def test_reopen_of_a_worker_titled_incident_is_still_auto_resolved_by_140(
    auth_client,
):
    """Pins the KNOWN interaction this fix deliberately does not change.

    Sequence: the worker opens ``"<monitor> is down"``, the monitor recovers
    (#140 auto-resolves it), an operator acknowledges and then reopens the
    resolved incident by hand. #141 makes that reopen notify once and clear
    the acknowledgement — but on the *next* healthy cycle #140's auto-resolve
    branch is marker-eligible for the worker's own down incident and closes it
    again, so the reopen still does not hold.

    This test is a characterisation pin, not an endorsement: #280 gave the
    worker-opened down incident a stable ``Incident.kind`` marker, but a manual
    reopen neither clears nor re-stamps it, so "worker-opened" and
    "operator-reopened" remain indistinguishable on a reopened row. Closing
    that gap needs a transition hook or a new column, not just the marker. If
    the auto-resolve semantics ever change, this test must change with them.
    """
    monitor = await _create_monitor(auth_client, "WorkerTitled")

    down = await _run_cycle(monitor["id"], "down", 0)
    assert "incident.opened" in _lifecycle(down)
    incident = (await _incidents(monitor["id"]))[0]
    assert incident.title == f"{monitor['name']} is down"
    await auth_client.post(f"/api/v1/incidents/{incident.id}/acknowledge")

    # Recovery: #140 auto-resolves the worker's own incident.
    await _run_cycle(monitor["id"], "up", 1)
    assert (await _incidents(monitor["id"]))[0].status == "resolved"

    # The operator disagrees and reopens it by hand. #141's dispatch fires
    # here (asserted in detail by test_reopen_notifies_every_channel_exactly_once).
    reopened = await _patch_status(auth_client, incident.id, "investigating")
    assert reopened["status"] == "investigating"
    assert reopened["acknowledged_at"] is None

    # ...and the next healthy cycle closes it again, per #140.
    cycle = await _run_cycle(monitor["id"], "up", 2)
    assert _lifecycle(cycle) == ["incident.resolved"]
    rows = await _incidents(monitor["id"])
    assert len(rows) == 1
    assert rows[0].status == "resolved"
