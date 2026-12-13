"""Issue #172: a concurrent acknowledge race must yield one winner, one 409.

``POST /incidents/{id}/acknowledge`` guarded the repeat-acknowledge 409 with
a read-check-write on ``acknowledged_at`` — no lock, no conditional update.
Two org members acknowledging the same incident at the same moment (common
in an incident channel) both read ``acknowledged_at=None``, both pass the
check, and both commit: two "Incident acknowledged by ..." timeline notes
are appended and the second commit overwrites ``acknowledged_by`` /
``acknowledged_at``, corrupting the MTTA attribution the stamp exists for.
A sequential double-ack correctly 409s; the race is the defect.

The fix claims the acknowledgement atomically: a single conditional UPDATE
that only matches while ``acknowledged_at IS NULL``. The rowcount-0 loser
gets the 409 the endpoint always promised, and only the winner appends the
timeline note and publishes ``incident.updated``.

The race is reproduced deterministically by gating the first request
between loading the incident and claiming it, then letting the second run
to completion while the first is paused. The suite forces SQLite, whose
serialized writes make a naive concurrent pair miss the window entirely,
so the gate — not real parallelism — is what exposes it: at the unfixed
head the paused request then stamps over the winner (both answers 200),
while with the fix its claim matches 0 rows and it 409s.
"""
import asyncio

from httpx import ASGITransport, AsyncClient

from app.api.v1 import incidents as incidents_api
from app.main import app

#: Upper bound for each stage of the gated race. Generous for a loaded CI
#: box, small enough that a wedged gate fails the test instead of hanging
#: the suite.
RACE_TIMEOUT = 15


async def _create_monitor(client, name):
    resp = await client.post(
        "/api/v1/monitors", json={"name": name, "url": "https://racer.example.com"}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _join_teammate(auth_client, email, name):
    """Invite a second org member and accept it; returns (client, user_id)."""
    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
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
    members = await auth_client.get("/api/v1/orgs/members")
    assert members.status_code == 200, members.text
    user_id = next(m["id"] for m in members.json()["members"] if m["email"] == email)
    return teammate, user_id


async def test_concurrent_acknowledge_has_one_winner(auth_client):
    monitor = await _create_monitor(auth_client, "Race Target")
    created = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "Ack race", "severity": "major"},
    )
    assert created.status_code == 201, created.text
    incident_id = created.json()["id"]
    ack_url = f"/api/v1/incidents/{incident_id}/acknowledge"

    teammate, teammate_id = await _join_teammate(
        auth_client, "racer@test.io", "Racer R"
    )

    # Gate the owner's acknowledge between loading the incident and
    # claiming it; the teammate's acknowledge then runs to completion
    # while the owner's request is paused inside the read.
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
    first_task = asyncio.create_task(auth_client.post(ack_url))
    try:
        await asyncio.wait_for(first_read.wait(), timeout=RACE_TIMEOUT)
        second_resp = await asyncio.wait_for(
            teammate.post(ack_url), timeout=RACE_TIMEOUT
        )
        release_first.set()
        first_resp = await asyncio.wait_for(first_task, timeout=RACE_TIMEOUT)
    finally:
        incidents_api._get_org_incident = original_get
        if not first_task.done():
            first_task.cancel()

    # Exactly one winner: whoever completed the claim gets 200; the paused
    # racer gets the promised 409 — not a second 200 that overwrites the
    # winner's attribution.
    assert second_resp.status_code == 200, second_resp.text
    assert first_resp.status_code == 409, (
        "concurrent acknowledge raced: expected 409 for the loser, got "
        f"{first_resp.status_code} ({first_resp.text})"
    )
    assert first_resp.json()["detail"] == "Incident already acknowledged"

    # The winner's stamp survives: attribution is the teammate who claimed,
    # and the timestamp is the winner's — not overwritten by the loser.
    fetched = await auth_client.get(f"/api/v1/incidents/{incident_id}")
    assert fetched.status_code == 200, fetched.text
    body = fetched.json()
    assert body["acknowledged_by"] == teammate_id
    assert body["acknowledged_at"] == second_resp.json()["acknowledged_at"]

    # A single timeline note, naming the winner — not one per racer.
    updates = await auth_client.get(f"/api/v1/incidents/{incident_id}/updates")
    assert updates.status_code == 200
    ack_notes = [u for u in updates.json() if "acknowledged by" in u["message"]]
    assert len(ack_notes) == 1, [u["message"] for u in ack_notes]
    assert "Racer R" in ack_notes[0]["message"]
