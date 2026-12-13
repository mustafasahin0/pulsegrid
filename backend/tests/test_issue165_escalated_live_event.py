"""Issue #165: ``incident.escalated`` was dropped by the publish allow-list.

``worker.escalate_incidents`` appends an ``incident.escalated`` frame to
``CheckEvents.live_events`` (and *only* to ``live_events`` — it never touches
``webhook_events``), and ``run_cycle`` hands every live event to
``publish_org_event``. But ``publish_org_event`` returns ``False`` for any
name outside ``core.events.LIVE_EVENTS``, and that set listed only
``check.completed``, ``incident.opened``, ``incident.resolved``,
``incident.updated``, ``heartbeat.down`` and ``heartbeat.up``.

So the escalation frame had exactly one delivery path — the allow-list — and
it was never on it. The sweep still did its real work (the step advanced, an
internal ``IncidentUpdate`` was written, the alert channel was paged), which is
why nothing looked broken from the backend side: only connected dashboards
silently never learned that an incident had escalated.

The return value is what hid it. ``publish_org_event`` signals "skipped, not a
live event" with ``False``, and every caller in the tree ignores that return,
so a dropped event leaves no log line, no exception and no trace.

These tests cover the defect from three angles:

* the allow-list itself, at the unit boundary (``publish_org_event`` must
  accept and write the frame);
* the real sweep end to end — ``escalate_incidents`` output dispatched exactly
  the way ``run_cycle`` dispatches it, asserting the frame that actually
  reaches ``org:{id}:events`` and matches the frontend's declared
  ``IncidentEscalatedEvent`` shape;
* a source-level completeness scan proving no *other* producer emits a name
  the allow-list drops, which is the generalization of this bug class.

The scan is deliberately narrow: it only reads literal event names out of
``backend/app`` (tuple appends to ``live_events``, ``CheckEvents(live_events=
[...])`` literals, and literal ``publish_org_event`` calls). Names built at
runtime are not statically visible and are out of scope here.
"""
import ast
import json
from pathlib import Path

from app import worker
from app.core import events as events_mod
from app.core.database import AsyncSessionLocal
from app.models import Incident

APP_ROOT = Path(__file__).resolve().parents[1] / "app"

# Webhook-only by design (``events.py`` comment + ``worker.py``'s
# "Webhook-only — the dashboard live stream consumes heartbeat.down"). Pinned
# so the completeness scan below can never be "fixed" by allow-listing
# everything, which would spam dashboards with high-frequency events.
WEBHOOK_ONLY_EVENTS = frozenset({"check.status_changed", "heartbeat.missed"})


# --- Redis capture seam -------------------------------------------------------------
def _install_fake_redis(monkeypatch, published: list[tuple[str, str]]) -> None:
    """Capture ``publish_org_event`` writes; records ``(channel, json)``.

    conftest points REDIS_URL at a dead port, so the real publish would
    silently degrade to ``False``; patching the client seam keeps the real
    ``publish_org_event`` — and therefore its ``LIVE_EVENTS`` filter — in the
    path. Same seam ``test_issue141_incident_reopen_dispatch.py`` uses.
    """

    class _FakeRedis:
        async def publish(self, channel, data):
            published.append((channel, data))
            return 1

    monkeypatch.setattr(events_mod, "get_redis", lambda: _FakeRedis())


def _escalated_payload(incident_id: int = 7) -> dict:
    """The frame shape ``escalate_incidents`` actually emits."""
    return {
        "event": "incident.escalated",
        "incident": {
            "id": incident_id,
            "title": "API down",
            "severity": "critical",
            "status": "investigating",
            "monitor": {"id": 3, "name": "API"},
            "heartbeat": None,
        },
        "escalation_step": 1,
        "timestamp": "2026-12-10T00:00:00+00:00",
    }


# --- Unit boundary: the allow-list gate itself --------------------------------------
async def test_publish_accepts_incident_escalated(monkeypatch):
    """``incident.escalated`` must pass the filter and reach the org channel.

    Pre-fix this asserted ``False`` and wrote nothing: the frame was skipped
    before Redis was ever touched.
    """
    published: list[tuple[str, str]] = []
    _install_fake_redis(monkeypatch, published)

    payload = _escalated_payload()
    assert await events_mod.publish_org_event(1, "incident.escalated", payload) is True
    assert len(published) == 1, published
    channel, data = published[0]
    assert channel == events_mod.org_channel(1)
    assert json.loads(data) == payload


async def test_webhook_only_events_stay_out_of_the_live_stream(monkeypatch):
    """The fix must not widen the stream to webhook-only events."""
    published: list[tuple[str, str]] = []
    _install_fake_redis(monkeypatch, published)

    for name in sorted(WEBHOOK_ONLY_EVENTS):
        assert name not in events_mod.LIVE_EVENTS
        assert await events_mod.publish_org_event(1, name, {"event": name}) is False
    assert published == []


# --- End to end: the real sweep, dispatched the way run_cycle dispatches it ----------
async def _create_channel(client) -> dict:
    resp = await client.post(
        "/api/v1/alert-channels",
        json={"type": "email", "config": {"emails": ["oncall@test.io"]}},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_policy(client, channel_id: int) -> dict:
    resp = await client.post(
        "/api/v1/escalation-policies",
        json={
            "name": "Primary on-call",
            "steps": [{"alert_channel_id": channel_id, "delay_minutes": 0}],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _armed(auth_client):
    """A monitor bound to one immediate escalation step, with an open incident."""
    channel = await _create_channel(auth_client)
    policy = await _create_policy(auth_client, channel["id"])
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": "API",
            "url": "https://example.com/health",
            "escalation_policy_id": policy["id"],
        },
    )
    assert resp.status_code == 201, resp.text
    monitor = resp.json()
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor["id"],
            "title": "API down",
            "severity": "critical",
        },
    )
    assert resp.status_code == 201, resp.text
    return monitor, resp.json()


async def test_escalation_sweep_frame_reaches_the_org_channel(
    auth_client, monkeypatch
):
    """A fired escalation step must actually be published to the dashboard bus.

    Drives the real ``escalate_incidents`` and dispatches its ``live_events``
    through the real ``publish_org_event`` exactly as ``run_cycle`` does, so
    the assertion is on the frame that lands on ``org:{id}:events`` — not on
    an internal list the sweep could fill and still never deliver.
    """
    published: list[tuple[str, str]] = []
    _install_fake_redis(monkeypatch, published)

    # Spy on the sweep's dispatch boundary so no real email is attempted; the
    # channel page is not what this test is about.
    sent: list[tuple[str, int | None]] = []

    async def fake_send(db, channel, subject, body, incident_id=None):
        sent.append((channel.type, incident_id))

    monkeypatch.setattr(worker, "_send_channel_message", fake_send)

    monitor, incident = await _armed(auth_client)

    async with AsyncSessionLocal() as db:
        results = await worker.escalate_incidents(db)

    # The sweep really fired (otherwise everything below passes vacuously).
    assert len(results) == 1, results
    assert sent == [("email", incident["id"])], sent

    # Mirror run_cycle's escalation dispatch loop verbatim.
    for org_id, check_events in results:
        for event_name, payload in check_events.live_events:
            await events_mod.publish_org_event(org_id, event_name, payload)

    assert len(published) == 1, f"escalation frame was dropped: {published}"
    channel, data = published[0]
    async with AsyncSessionLocal() as db:
        row = await db.get(Incident, incident["id"])
        org_id = row.org_id
    assert channel == events_mod.org_channel(org_id)

    frame = json.loads(data)
    # Matches frontend/src/hooks/useOrgEvents.ts IncidentEscalatedEvent.
    assert frame["event"] == "incident.escalated"
    assert frame["escalation_step"] == 1
    body = frame["incident"]
    assert body["id"] == incident["id"]
    assert body["title"] == "API down"
    assert body["severity"] == "critical"
    assert body["status"] == "investigating"
    assert body["monitor"]["id"] == monitor["id"]
    assert body["heartbeat"] is None
    assert frame["timestamp"]


# --- Completeness: no producer emits a name the allow-list drops ---------------------
def _literal_event_names(list_attr: str = "live_events") -> dict[str, list[str]]:
    """Map every statically-visible event name on *list_attr* to its emit sites.

    Scans ``backend/app`` for three producer forms:

    * ``x.<list_attr>.append(("name", {...}))``
    * ``CheckEvents(<list_attr>=[("name", {...})])``
    * ``publish_org_event(org_id, "name", {...})`` (direct, literal name —
      only meaningful for ``live_events``, since the live bus is the only
      place an allow-list gate applies)

    Plus the indirect append form ``x.<list_attr>.append(var)``, resolved
    through same-file assignments of the shape
    ``var: WorkerEvent = ("name", {...})`` — which is how the worker's
    open/resolve frames are built, since one tuple rides both
    ``webhook_events`` and ``live_events``.

    Parameterized on the list so the webhook-only exclusions can be shown to
    be *seen* by the scan rather than invisible to it (see
    :func:`test_scan_covers_the_webhook_only_exclusions`).
    """
    found: dict[str, list[str]] = {}
    direct_publish = list_attr == "live_events"

    def record(name: str, site: str) -> None:
        found.setdefault(name, []).append(site)

    for path in sorted(APP_ROOT.rglob("*.py")):
        tree = ast.parse(path.read_text(), filename=str(path))
        rel = path.relative_to(APP_ROOT.parent)

        # var -> literal first element, for resolving indirect appends.
        assigned: dict[str, str] = {}
        for node in ast.walk(tree):
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                value = node.value
                if not isinstance(value, ast.Tuple) or not value.elts:
                    continue
                first = value.elts[0]
                if not isinstance(first, ast.Constant) or not isinstance(
                    first.value, str
                ):
                    continue
                targets = node.targets if isinstance(node, ast.Assign) else [node.target]
                for target in targets:
                    if isinstance(target, ast.Name):
                        assigned[target.id] = first.value

        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            callee = (
                func.attr
                if isinstance(func, ast.Attribute)
                else func.id
                if isinstance(func, ast.Name)
                else None
            )
            site = f"{rel}:{node.lineno}"

            if (
                callee == "append"
                and isinstance(func, ast.Attribute)
                and isinstance(func.value, ast.Attribute)
                and func.value.attr == list_attr
                and node.args
            ):
                arg = node.args[0]
                if isinstance(arg, ast.Tuple) and arg.elts:
                    first = arg.elts[0]
                    if isinstance(first, ast.Constant) and isinstance(first.value, str):
                        record(first.value, site)
                elif isinstance(arg, ast.Name) and arg.id in assigned:
                    record(assigned[arg.id], site)

            elif callee == "CheckEvents":
                for kw in node.keywords:
                    if kw.arg != list_attr or not isinstance(kw.value, ast.List):
                        continue
                    for element in kw.value.elts:
                        if (
                            isinstance(element, ast.Tuple)
                            and element.elts
                            and isinstance(element.elts[0], ast.Constant)
                            and isinstance(element.elts[0].value, str)
                        ):
                            record(element.elts[0].value, site)

            elif direct_publish and callee == "publish_org_event" and len(node.args) >= 2:
                name = node.args[1]
                if isinstance(name, ast.Constant) and isinstance(name.value, str):
                    record(name.value, site)

    return found


def test_every_produced_live_event_is_allow_listed():
    """Every statically-visible live event name must be in ``LIVE_EVENTS``.

    This is the generalization of #165: the bug was not "one event is
    missing" but "a producer can emit a name the gate drops, silently, with
    no caller checking the return value". A future producer that forgets the
    allow-list fails here instead of shipping a dead event.
    """
    produced = _literal_event_names("live_events")

    # Guard against the scan itself silently finding nothing (e.g. after a
    # refactor changes the producer shape), which would pass vacuously.
    assert produced, "event-name scan found no producers — the scan is broken"
    assert "incident.escalated" in produced, produced
    assert "check.completed" in produced, produced

    dropped = {
        name: sites
        for name, sites in produced.items()
        if name not in events_mod.LIVE_EVENTS
    }
    assert not dropped, (
        "live event(s) are emitted but dropped by the LIVE_EVENTS allow-list, "
        f"so they never reach a dashboard: {dropped}"
    )


def test_scan_covers_the_webhook_only_exclusions():
    """The webhook-only names are visible to the scan and stay excluded.

    Proves the completeness assertion above is a real two-sided subset check
    rather than a tautology: ``check.status_changed`` and ``heartbeat.missed``
    are produced into ``webhook_events``, the same scan sees them, and they
    are deliberately *not* allow-listed — so "add everything the scan finds"
    is not a way to make it pass.
    """
    live = _literal_event_names("live_events")
    webhook = _literal_event_names("webhook_events")

    for name in sorted(WEBHOOK_ONLY_EVENTS):
        assert name in webhook, f"scan no longer sees {name} in webhook_events"
        assert name not in live, f"{name} is webhook-only but reaches live_events"
        assert name not in events_mod.LIVE_EVENTS
