"""Issue #129 regression tests: routing rules actually dispatch.

The bug: ``RoutingRule`` rows and the ``POST /routing-rules/simulate``
route simulator existed (V9.3) and the dashboard advertised them, but
``worker.dispatch_alerts`` never read the routing table — every incident
went to every active ``AlertChannel`` and a rule's ``target_config``
destinations received nothing at all. The simulator promised a routing
dispatch that did not happen.

Covers, through the real dispatch path (``POST /api/v1/incidents`` ->
``_dispatch_incident_event`` -> ``dispatch_alerts``):

- a matching rule delivers its event to the ``target_config`` destination
  exactly once — webhook URL, email list, and a rule holding both
- rules that do not match (severity, tag, inactive) deliver nothing
- ``match_tag`` is resolved from the monitor's own tags (the incident
  payload carries no tags), including the cross-org / monitor-less cases
  via ``worker._monitor_tags`` directly
- rules fire in ``priority`` ascending order — the order the simulator
  reports — regardless of insertion order
- **the AlertChannel fan-out stays unconditional**: an org with zero
  rules, and an org whose rules do not match, still gets its channel
  alert. This is the fail-open guard; routing is additive, never a gate
- a silenced incident is never rule-routed (silences gate *both* paths)
- a rule whose ``target_config`` addresses nothing is skipped without
  raising, and the incident still opens
- cross-org rule isolation: another tenant's catch-all rule never fires
- no destination (webhook URL or email address) reaches the logs

Seed conventions follow ``test_v6_silences.py`` / ``test_v9_routing_rules.py``.
"""
import logging
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Membership, User
from app.worker import _monitor_tags

BASE = "/api/v1/routing-rules"

HOOK_A = "https://hooks.example-a.test/services/T1/BBBB"
HOOK_B = "https://hooks.example-b.test/services/T2/CCCC"
ONCALL = "oncall@example.test"
STANDBY = "standby@example.test"


# --- Helpers ---------------------------------------------------------------------
async def _create_rule(auth_client, name: str = "Route", **overrides):
    payload = {"name": name}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(
    auth_client, name: str = "Primary DB", tags: list[str] | None = None
):
    payload = {
        "name": name,
        "url": "https://example.com",
        "monitor_type": "http",
    }
    if tags is not None:
        payload["tags"] = tags
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _open_incident(auth_client, monitor_id: int, severity: str = "major"):
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": "DB on fire", "severity": severity},
    )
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


def _capture_sends(monkeypatch) -> dict[str, list]:
    """Record every outbound destination the dispatch path can reach.

    ``webhooks`` / ``emails`` are the routing-rule destinations (#129);
    ``slack`` is the AlertChannel fan-out (the fail-open assertion).
    """
    seen: dict[str, list] = {"webhooks": [], "emails": [], "slack": []}

    async def fake_post(url, payload, label):
        seen["webhooks"].append((url, payload, label))
        return 200

    async def fake_email(to_addrs, subject, body):
        seen["emails"].append((list(to_addrs), subject, body))
        return True

    async def fake_slack(url, payload):
        seen["slack"].append((url, payload))
        return 200

    monkeypatch.setattr(worker, "_post_json_alert", fake_post)
    monkeypatch.setattr(worker, "send_email_alert", fake_email)
    monkeypatch.setattr(worker, "send_slack_alert", fake_slack)
    return seen


def _rule_webhooks(seen: dict[str, list]) -> list[str]:
    return [url for url, _payload, label in seen["webhooks"] if label == "routing-rule"]


async def _owner_org_id() -> int:
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "owner@test.io"))
        member = await db.scalar(
            select(Membership).where(Membership.user_id == user.id)
        )
        return member.org_id


async def _add_slack_channel(auth_client) -> None:
    resp = await auth_client.post(
        "/api/v1/alert-channels",
        json={
            "type": "slack",
            "config": {"webhook_url": "https://hooks.slack.com/services/TEST"},
        },
    )
    assert resp.status_code == 201, resp.text


# --- A matching rule delivers ------------------------------------------------------
async def test_matching_rule_delivers_to_webhook_target(auth_client, monkeypatch):
    """The core of #129: a catch-all rule's webhook target gets the event."""
    seen = _capture_sends(monkeypatch)
    monitor = await _create_monitor(auth_client)
    await _create_rule(
        auth_client,
        name="PagerDuty hook",
        target_channel="webhook",
        target_config={"webhook_url": HOOK_A},
    )

    opened = await _open_incident(auth_client, monitor["id"], "critical")

    assert _rule_webhooks(seen) == [HOOK_A]
    payload = seen["webhooks"][0][1]
    assert payload["incident"]["id"] == opened["id"]
    assert payload["incident"]["severity"] == "critical"
    # No AlertChannel exists, so the fan-out contributed nothing.
    assert seen["slack"] == []
    assert seen["emails"] == []


async def test_matching_rule_delivers_to_email_target(auth_client, monkeypatch):
    seen = _capture_sends(monkeypatch)
    monitor = await _create_monitor(auth_client)
    await _create_rule(
        auth_client,
        name="Email oncall",
        target_channel="email",
        target_config={"emails": [ONCALL, STANDBY]},
    )

    await _open_incident(auth_client, monitor["id"], "major")

    assert len(seen["emails"]) == 1
    addrs, subject, _body = seen["emails"][0]
    assert addrs == [ONCALL, STANDBY]
    assert "OPENED" in subject
    assert seen["webhooks"] == []


async def test_rule_holding_both_keys_delivers_both_exactly_once(
    auth_client, monkeypatch
):
    """A rule with both an ``emails`` list and a ``webhook_url`` sends both —
    once each. Silently dropping one destination is the failure mode #129
    is about; duplicating is preferred over an unrouted page."""
    seen = _capture_sends(monkeypatch)
    monitor = await _create_monitor(auth_client)
    await _create_rule(
        auth_client,
        name="Both",
        target_config={"emails": [ONCALL], "webhook_url": HOOK_A},
    )

    await _open_incident(auth_client, monitor["id"], "critical")

    assert _rule_webhooks(seen) == [HOOK_A]
    assert [addrs for addrs, _s, _b in seen["emails"]] == [[ONCALL]]


async def test_resolve_event_delivers_to_rule_target(auth_client, monkeypatch):
    """Both lifecycle events route, not just ``incident.opened``."""
    seen = _capture_sends(monkeypatch)
    monitor = await _create_monitor(auth_client)
    await _create_rule(
        auth_client, name="Hook", target_config={"webhook_url": HOOK_A}
    )
    opened = await _open_incident(auth_client, monitor["id"], "critical")

    resolved = await auth_client.patch(
        f"/api/v1/incidents/{opened['id']}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200, resolved.text

    assert _rule_webhooks(seen) == [HOOK_A, HOOK_A]


# --- Non-matching rules deliver nothing ---------------------------------------------
async def test_severity_mismatch_delivers_nothing(auth_client, monkeypatch):
    seen = _capture_sends(monkeypatch)
    monitor = await _create_monitor(auth_client)
    await _create_rule(
        auth_client,
        name="Critical only",
        match_severity="critical",
        target_config={"webhook_url": HOOK_A},
    )

    await _open_incident(auth_client, monitor["id"], "major")

    assert seen["webhooks"] == []
    assert seen["emails"] == []


async def test_inactive_rule_never_fires(auth_client, monkeypatch):
    seen = _capture_sends(monkeypatch)
    monitor = await _create_monitor(auth_client)
    await _create_rule(
        auth_client,
        name="Disabled route",
        is_active=False,
        target_config={"webhook_url": HOOK_A},
    )

    await _open_incident(auth_client, monitor["id"], "critical")

    assert seen["webhooks"] == []


async def test_priority_order_is_the_fire_order(auth_client, monkeypatch):
    """Fire order is ``priority`` ascending, ties on id — the order the route
    simulator reports. Insertion order is deliberately the reverse."""
    seen = _capture_sends(monkeypatch)
    monitor = await _create_monitor(auth_client)
    # Insertion order is the REVERSE of fire order: the priority-900 rule is
    # created first and so holds the lower id. A dispatch that walked the
    # rules by id instead of by priority would deliver HOOK_B before HOOK_A
    # and fail the assertion below — which is the point of the ordering.
    await _create_rule(
        auth_client,
        name="High priority number",
        priority=900,
        target_config={"webhook_url": HOOK_B},
    )
    await _create_rule(
        auth_client,
        name="Low priority number",
        priority=10,
        target_config={"webhook_url": HOOK_A},
    )
    # A rule that would fire first (priority 1) but does not match is ignored:
    # its target must stay silent even though it outranks both rules above.
    await _create_rule(
        auth_client,
        name="No match",
        priority=1,
        match_severity="critical",
        target_config={"webhook_url": "https://hooks.example-c.test/nope"},
    )

    await _open_incident(auth_client, monitor["id"], "major")

    assert _rule_webhooks(seen) == [HOOK_A, HOOK_B]


# --- match_tag comes from the monitor's own tags ------------------------------------
async def test_match_tag_fires_for_tagged_monitor_only(auth_client, monkeypatch):
    seen = _capture_sends(monkeypatch)
    tagged = await _create_monitor(auth_client, name="Tagged DB", tags=["db", "prod"])
    untagged = await _create_monitor(auth_client, name="Plain DB")
    await _create_rule(
        auth_client,
        name="DB team",
        match_tag="db",
        target_config={"webhook_url": HOOK_A},
    )

    await _open_incident(auth_client, tagged["id"], "major")
    assert _rule_webhooks(seen) == [HOOK_A]

    seen["webhooks"].clear()
    await _open_incident(auth_client, untagged["id"], "major")
    assert seen["webhooks"] == []


async def test_match_tag_absent_from_monitor_delivers_nothing(
    auth_client, monkeypatch
):
    """A rule filtered on a tag the monitor does not carry is inert — the
    monitor's tags are read from the Monitor row, not invented."""
    seen = _capture_sends(monkeypatch)
    monitor = await _create_monitor(auth_client, name="Cache", tags=["cache"])
    await _create_rule(
        auth_client,
        name="DB team",
        match_tag="db",
        target_config={"webhook_url": HOOK_A},
    )

    await _open_incident(auth_client, monitor["id"], "major")

    assert seen["webhooks"] == []


async def test_monitor_tags_lookup_is_org_scoped_and_defensive(auth_client):
    """``_monitor_tags`` re-reads the Monitor row because the event payload
    carries no tags. It must stay inside the tenant and tolerate a
    monitor-less incident (heartbeat / inbound ingest).

    The argument is the event's ``incident`` object — exactly what
    ``_dispatch_routing_rules`` hands it.
    """
    org_id = await _owner_org_id()
    monitor = await _create_monitor(auth_client, name="Tagged DB", tags=["db", "prod"])
    other = await _register_extra_client("tags-iso@test.io", "Tags Iso Org")
    other_monitor = await _create_monitor(other, name="Other DB", tags=["secret"])

    async with AsyncSessionLocal() as db:
        # The monitor's own tags.
        assert await _monitor_tags(
            db, org_id, {"monitor": {"id": monitor["id"]}}
        ) == ["db", "prod"]
        # Another tenant's monitor id yields no tags, not their tag set.
        assert (
            await _monitor_tags(db, org_id, {"monitor": {"id": other_monitor["id"]}})
            == []
        )
        # Monitor-less incidents (heartbeat, inbound ingest) and malformed
        # payloads degrade to [] rather than raising.
        assert await _monitor_tags(db, org_id, {}) == []
        assert await _monitor_tags(db, org_id, {"monitor": None}) == []
        assert await _monitor_tags(db, org_id, {"monitor": {"id": "7"}}) == []
        assert await _monitor_tags(db, org_id, {"monitor": {"id": None}}) == []


# --- The AlertChannel fan-out stays unconditional (fail-open guard) ------------------
async def test_channel_fan_out_survives_zero_routing_rules(
    auth_client, monkeypatch
):
    """**Fail-open guard.** An org with no routing rules at all must keep
    today's delivery exactly: the AlertChannel fan-out is not gated on a
    rule matching. Making rules a gate would turn "no rule fired" into a
    silently dropped page."""
    seen = _capture_sends(monkeypatch)
    await _add_slack_channel(auth_client)
    monitor = await _create_monitor(auth_client)
    assert (await auth_client.get(BASE)).json() == []

    await _open_incident(auth_client, monitor["id"], "critical")

    assert len(seen["slack"]) == 1
    assert seen["webhooks"] == []
    assert seen["emails"] == []


async def test_channel_fan_out_survives_non_matching_rules(
    auth_client, monkeypatch
):
    """Same guard with rules present but none matching: the channel still
    fires, and only the rule targets stay quiet."""
    seen = _capture_sends(monkeypatch)
    await _add_slack_channel(auth_client)
    monitor = await _create_monitor(auth_client, name="Tagged DB", tags=["db"])
    await _create_rule(
        auth_client,
        name="Critical DB pages",
        match_severity="critical",
        match_tag="db",
        target_config={"webhook_url": HOOK_A},
    )

    # Severity does not match -> rule inert, channel still alerts.
    await _open_incident(auth_client, monitor["id"], "minor")
    assert len(seen["slack"]) == 1
    assert seen["webhooks"] == []

    seen["slack"].clear()
    # Both filters match -> rule fires *in addition* to the channel.
    await _open_incident(auth_client, monitor["id"], "critical")
    assert len(seen["slack"]) == 1
    assert _rule_webhooks(seen) == [HOOK_A]


# --- Silences gate both paths -------------------------------------------------------
async def test_silenced_incident_is_never_rule_routed(auth_client, monkeypatch):
    """A silence drops the event before any notification goes out, so the
    rule targets are quiet too — and the suppressed_count still climbs."""
    seen = _capture_sends(monkeypatch)
    await _add_slack_channel(auth_client)
    monitor = await _create_monitor(auth_client)
    await _create_rule(
        auth_client, name="Catch-all", target_config={"webhook_url": HOOK_A}
    )
    now = datetime.now(UTC)
    silence = await auth_client.post(
        "/api/v1/silences",
        json={
            "name": "Deploy freeze",
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
        },
    )
    assert silence.status_code == 201, silence.text

    await _open_incident(auth_client, monitor["id"], "critical")

    assert seen["webhooks"] == []
    assert seen["slack"] == []
    assert seen["emails"] == []
    rows = (await auth_client.get("/api/v1/silences")).json()
    assert rows[0]["suppressed_count"] == 1

    # Expiring the silence resumes both paths.
    expired = await auth_client.post(f"/api/v1/silences/{silence.json()['id']}/expire")
    assert expired.status_code == 200
    await _open_incident(auth_client, monitor["id"], "critical")
    assert _rule_webhooks(seen) == [HOOK_A]
    assert len(seen["slack"]) == 1


# --- Unusable target_config is skipped, never raised ---------------------------------
async def test_unusable_target_config_is_skipped_without_raising(
    auth_client, monkeypatch
):
    """A rule that addresses nothing is skipped with a warning; the incident
    still opens and no other rule is affected."""
    seen = _capture_sends(monkeypatch)
    monitor = await _create_monitor(auth_client)
    for name, config in (
        ("Empty", {}),
        ("Non-string url", {"webhook_url": 123}),
        ("Blank url", {"webhook_url": "   "}),
        ("Empty emails", {"emails": []}),
        ("Blank emails", {"emails": ["", "  "]}),
        ("Non-list emails", {"emails": ONCALL}),
        ("Wrong types", {"webhook_url": None, "emails": 5}),
    ):
        await _create_rule(auth_client, name=name, target_config=config)
    await _create_rule(
        auth_client, name="Good one", target_config={"webhook_url": HOOK_A}
    )

    opened = await _open_incident(auth_client, monitor["id"], "critical")

    assert opened["status"] == "investigating"
    assert _rule_webhooks(seen) == [HOOK_A]
    assert seen["emails"] == []


# --- Tenant isolation ----------------------------------------------------------------
async def test_other_org_rule_never_fires(auth_client, monkeypatch):
    seen = _capture_sends(monkeypatch)
    other = await _register_extra_client("rules-iso@test.io", "Rules Iso Org")
    await _create_rule(
        other,
        name="Other tenant catch-all",
        target_config={"webhook_url": HOOK_B},
    )
    monitor = await _create_monitor(auth_client)

    await _open_incident(auth_client, monitor["id"], "critical")

    assert seen["webhooks"] == []
    # The other org's own rule still works for its own incidents.
    other_monitor = await _create_monitor(other, name="Other DB")
    await _open_incident(other, other_monitor["id"], "critical")
    assert _rule_webhooks(seen) == [HOOK_B]


# --- No destination leaks into the logs ----------------------------------------------
async def test_rule_delivery_logs_no_destination(auth_client, monkeypatch, caplog):
    """#87/#89: ``target_config`` holds a webhook capability URL and an email
    list, and the routing reads are member-open, so the dispatch log lines
    name the rule by id and never quote a destination."""
    seen = _capture_sends(monkeypatch)
    monitor = await _create_monitor(auth_client)
    await _create_rule(
        auth_client,
        name="Email + hook",
        target_channel="email",
        target_config={"emails": [ONCALL], "webhook_url": HOOK_A},
    )
    # A rule that addresses nothing exercises the warning branch too.
    await _create_rule(auth_client, name="Empty", target_config={})

    with caplog.at_level(logging.INFO, logger="pulsegrid.worker"):
        await _open_incident(auth_client, monitor["id"], "critical")

    assert _rule_webhooks(seen) == [HOOK_A]
    logged = "\n".join(record.getMessage() for record in caplog.records)
    assert HOOK_A not in logged
    assert ONCALL not in logged
    assert "hooks.example" not in logged
    # The rule is still identifiable in the log by id / target_channel.
    assert "routing rule" in logged
