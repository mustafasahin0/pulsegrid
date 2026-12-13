"""Issue #199: a concurrent resolve PATCH must dispatch incident.resolved once.

``PATCH /incidents/{id}`` to ``resolved`` guarded the resolve transition with
a read-check-write: ``was_resolved`` was snapshotted from the handler's own
read, then the row was committed and ``incident.resolved`` dispatched off the
stale snapshot. Two responders closing out the same open incident at the same
moment (common when an incident channel splits) both observed
``was_resolved=False``, both committed 200, both appended a status-changed
note, the second commit overwrote ``resolved_at``, and both dispatched
``incident.resolved`` — duplicate Slack/email + webhook deliveries for one
transition. A sequential re-PATCH of an already-resolved incident correctly
dispatched nothing; the race is the defect.

The fix claims the transition atomically: a single conditional UPDATE that
only matches while the row is not resolved. Only the rowcount-1 winner
dispatches, notes and keeps its ``resolved_at``. Unlike #172's acknowledge
endpoint (whose loser 409s), a resolve loser keeps this endpoint's existing
sequential contract: re-PATCHing an already-resolved incident is an idempotent
200 with no dispatch — so the loser rolls back, re-reads the fresh row and
falls through to that idempotent path.

The race is reproduced deterministically by gating the first request between
loading the incident and claiming it, then letting the second run to
completion while the first is paused — the same technique #172's test uses.
The suite forces SQLite, whose serialized writes make a naive concurrent pair
miss the window entirely, so the gate — not real parallelism — is what
exposes it: at the unfixed head the paused request then dispatches a second
``incident.resolved``, appends a second note and overwrites ``resolved_at``
(both answers 200), while with the fix its claim matches 0 rows and it falls
through to the idempotent path.
"""
import asyncio

import pytest
from httpx import ASGITransport, AsyncClient

from app.api.v1 import incidents as incidents_api
from app.main import app

#: Upper bound for each stage of the gated race. Generous for a loaded CI
#: box, small enough that a wedged gate fails the test instead of hanging
#: the suite (same rationale as #172's).
RACE_TIMEOUT = 15

RESOLVE_NOTE = "Incident status changed to resolved."


async def _create_open_incident(auth_client, title: str) -> dict:
    monitor_resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": f"mon-{title}", "url": "127.0.0.1:1", "monitor_type": "tcp"},
    )
    assert monitor_resp.status_code == 201, monitor_resp.text
    created = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_resp.json()["id"], "title": title, "severity": "major"},
    )
    assert created.status_code == 201, created.text
    return created.json()


async def _join_admin(auth_client, email: str, name: str) -> AsyncClient:
    """Invite a second org ADMIN and accept it; returns a ready client.

    PATCH /incidents is WriterRole-gated (owner/admin only), so — unlike
    #172's member acknowledge racer — this one must be an admin to exercise
    the handler at all.
    """
    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "admin"}
    )
    assert invite.status_code == 201, invite.text
    teammate = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    accept = await teammate.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": invite.json()["token"],
            "password": "racepass123",
            "name": name,
        },
    )
    assert accept.status_code == 200, accept.text
    teammate.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return teammate


@pytest.fixture()
def dispatch_spy(monkeypatch):
    """Count incident lifecycle dispatches at the handler seam.

    Delegates to the real ``_dispatch_incident_event`` so the delivery path
    still runs (no alert channels or webhooks are configured for the test
    org, so it opens no sockets). Keying the race assertions on the dispatch
    count pins the exact over-delivery the issue describes — one transition,
    one ``incident.resolved`` — and the under-delivery guard that the winner's
    legitimate delivery is never suppressed.
    """
    calls: list[str] = []
    original = incidents_api._dispatch_incident_event

    async def spy(db, org, incident, event_name, **kwargs):
        calls.append(event_name)
        return await original(db, org, incident, event_name, **kwargs)

    monkeypatch.setattr(incidents_api, "_dispatch_incident_event", spy)
    return calls


async def test_concurrent_resolve_has_one_dispatch_and_one_note(
    auth_client, dispatch_spy
):
    incident = await _create_open_incident(auth_client, "Resolve race")
    incident_id = incident["id"]
    url = f"/api/v1/incidents/{incident_id}"
    teammate = await _join_admin(auth_client, "racer199@test.io", "Racer R")

    # Gate the owner's PATCH between loading the incident and claiming it;
    # the teammate's PATCH then runs to completion while the owner's request
    # is paused inside the read.
    original_get = incidents_api._get_org_incident
    first_read = asyncio.Event()
    release_first = asyncio.Event()
    calls = 0

    async def gated_get(db, org, inc_id):
        nonlocal calls
        calls += 1
        result = await original_get(db, org, inc_id)
        if calls == 1:
            first_read.set()
            await asyncio.wait_for(release_first.wait(), timeout=RACE_TIMEOUT)
        return result

    incidents_api._get_org_incident = gated_get
    # The paused racer also carries a title edit: sequentially, a re-PATCH of
    # an already-resolved incident still applies field edits, and the
    # idempotent fall-through must preserve that.
    first_task = asyncio.create_task(
        auth_client.patch(
            url, json={"status": "resolved", "title": "Resolved by owner"}
        )
    )
    try:
        await asyncio.wait_for(first_read.wait(), timeout=RACE_TIMEOUT)
        second_resp = await asyncio.wait_for(
            teammate.patch(url, json={"status": "resolved"}), timeout=RACE_TIMEOUT
        )
        # Capture the winner's stamp from a DB read *before* releasing the
        # paused racer: if the loser overwrites resolved_at (the unfixed
        # behaviour), the value captured after release differs. Both sides of
        # the comparison come from DB reads, so the SQLite naive-vs-aware
        # serialization artifact (in-memory stamps serialize with a "Z"
        # suffix, re-reads without one) cannot produce a false verdict.
        mid = await asyncio.wait_for(auth_client.get(url), timeout=RACE_TIMEOUT)
        assert mid.status_code == 200, mid.text
        winner_stamp = mid.json()["resolved_at"]
        release_first.set()
        first_resp = await asyncio.wait_for(first_task, timeout=RACE_TIMEOUT)
    finally:
        incidents_api._get_org_incident = original_get
        if not first_task.done():
            first_task.cancel()

    # Both 200: a resolve loser is NOT #172's 409 — idempotent close-out is
    # this endpoint's existing sequential contract.
    assert second_resp.status_code == 200, second_resp.text
    assert first_resp.status_code == 200, (
        f"resolve loser regressed to {first_resp.status_code} "
        f"({first_resp.text})"
    )

    # Exactly one incident.resolved dispatch. At the unfixed head both racers
    # dispatched off their stale snapshots (count == 2).
    resolved_dispatches = [e for e in dispatch_spy if e == "incident.resolved"]
    assert len(resolved_dispatches) == 1, (
        f"expected exactly one incident.resolved dispatch, got "
        f"{len(resolved_dispatches)}: {dispatch_spy}"
    )

    # One status-changed note for the single transition — not one per racer.
    updates = await auth_client.get(f"{url}/updates")
    assert updates.status_code == 200
    notes = [u for u in updates.json() if u["message"] == RESOLVE_NOTE]
    assert len(notes) == 1, [u["message"] for u in notes]

    # The winner's resolved_at survives: the loser neither stamped a second
    # timestamp over it nor cleared it. The teammate completed first, so its
    # claim won; the value captured before releasing the paused racer must be
    # the value stored after it.
    fetched = await auth_client.get(url)
    assert fetched.status_code == 200
    body = fetched.json()
    assert body["status"] == "resolved"
    assert body["resolved_at"] == winner_stamp, (
        f"resolved_at drifted: winner {winner_stamp} vs stored "
        f"{body['resolved_at']}"
    )
    assert first_resp.json()["resolved_at"] == body["resolved_at"]

    # The loser's non-status edit still applies, exactly as the sequential
    # re-PATCH would.
    assert body["title"] == "Resolved by owner"


async def test_sequential_resolve_is_idempotent(auth_client, dispatch_spy):
    """The preserved sequential contract, pinned against regressions.

    The first resolve dispatches exactly once; a later re-PATCH of the
    resolved incident is a 200 with no dispatch, no second note and no
    ``resolved_at`` drift. This passes at the unfixed head too — it guards
    the behaviour #199's loser fall-through must not change (and that a
    blanket 409 would regress).
    """
    incident = await _create_open_incident(auth_client, "Sequential resolve")
    url = f"/api/v1/incidents/{incident['id']}"

    first = await auth_client.patch(url, json={"status": "resolved"})
    assert first.status_code == 200, first.text
    assert [e for e in dispatch_spy if e == "incident.resolved"] == [
        "incident.resolved"
    ]
    # DB-read stamps on both sides: the winner's in-memory stamp serializes
    # timezone-aware while re-reads from SQLite do not (a harness artifact
    # that predates #199), so compare like with like.
    after_first = await auth_client.get(url)
    assert after_first.status_code == 200
    first_stamp = after_first.json()["resolved_at"]

    second = await auth_client.patch(url, json={"status": "resolved"})
    assert second.status_code == 200, second.text

    after_second = await auth_client.get(url)
    assert after_second.status_code == 200
    assert after_second.json()["resolved_at"] == first_stamp

    updates = await auth_client.get(f"{url}/updates")
    assert updates.status_code == 200
    notes = [u for u in updates.json() if u["message"] == RESOLVE_NOTE]
    assert len(notes) == 1, [u["message"] for u in notes]

    assert [e for e in dispatch_spy if e == "incident.resolved"] == [
        "incident.resolved"
    ]
