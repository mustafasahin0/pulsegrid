"""V15.4: on-call calendar (.ics) token feed.

Covers token mint-or-return stability, revoke + rotation, owner/admin
RBAC (member 403), the public unauthenticated feed (content-type,
90-day bound, stable UIDs across fetches, rotation + override
naming), unknown/revoked token 404s, schedules never leaking the
token in reads, foreign-org isolation on mint/revoke, and anonymous
401s. Pure expansion logic is tested deterministically against
``_calendar_events`` with a fixed ``created_at`` anchor.
"""
import json
import re
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.api.v1.oncall import _calendar_events
from app.main import app
from app.models import OnCallOverride, OnCallSchedule

SCHEDULES = "/api/v1/oncall-schedules"
TOKEN_API = "/api/v1/oncall/schedules/{schedule_id}/calendar-token"
PARTICIPANTS = [
    {"name": "Alice", "email": "alice@test.io"},
    {"name": "Bob", "email": "bob@test.io"},
]


# --- Helpers ---------------------------------------------------------------------


def _anon_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    ac = _anon_client()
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


async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = _anon_client()
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _create_schedule(auth_client, **overrides) -> dict:
    payload = {
        "name": "Primary on-call",
        "rotation_type": "daily",
        "handoff_hour_utc": 9,
        "participants": PARTICIPANTS,
    }
    payload.update(overrides)
    resp = await auth_client.post(SCHEDULES, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _mint(auth_client, schedule_id: int) -> dict:
    resp = await auth_client.post(TOKEN_API.format(schedule_id=schedule_id))
    assert resp.status_code == 200, resp.text
    return resp.json()


def _events(body: str) -> list[dict]:
    """Parse VEVENT blocks into {uid, dtstart, summary} dicts."""
    out = []
    for block in body.split("BEGIN:VEVENT")[1:]:
        fields = {}
        for line in block.split("\r\n"):
            if ":" in line:
                key, _, value = line.partition(":")
                fields[key] = value
        out.append(fields)
    return out


async def _fetch_feed(path: str):
    async with _anon_client() as ac:
        return await ac.get(path)


# --- Pure expansion logic ----------------------------------------------------------


def _schedule(created_at: datetime, **overrides) -> OnCallSchedule:
    base = dict(
        id=7,
        org_id=1,
        name="Primary",
        timezone="UTC",
        rotation_type="daily",
        handoff_hour_utc=9,
        participants_json=json.dumps(PARTICIPANTS),
        created_at=created_at,
    )
    base.update(overrides)
    return OnCallSchedule(**base)


def test_calendar_events_rotation_alternates_daily():
    # Created Monday 2026-06-01 08:00 UTC → first handoff that day 09:00.
    schedule = _schedule(datetime(2026, 6, 1, 8, tzinfo=UTC))
    now = datetime(2026, 6, 1, 12, tzinfo=UTC)
    events = _calendar_events(schedule, [], now)
    assert len(events) == 90
    summaries = [e.summary for e in events[:4]]
    assert summaries == [
        "On call: Alice",
        "On call: Bob",
        "On call: Alice",
        "On call: Bob",
    ]
    first = events[0]
    assert first.uid == "7-20260601@pulsegrid"
    assert first.dtstart == datetime(2026, 6, 1, tzinfo=UTC)
    assert first.dtend == datetime(2026, 6, 2, tzinfo=UTC)
    assert first.all_day is True
    assert events[-1].uid == "7-20260829@pulsegrid"


def test_calendar_events_override_wins_on_covered_day():
    schedule = _schedule(datetime(2026, 6, 1, 8, tzinfo=UTC))
    now = datetime(2026, 6, 1, 12, tzinfo=UTC)
    override = OnCallOverride(
        id=1,
        schedule_id=7,
        responder_name="Carol",
        responder_email="carol@test.io",
        starts_at=datetime(2026, 6, 3, tzinfo=UTC),
        ends_at=datetime(2026, 6, 4, tzinfo=UTC),
        reason="holiday cover",
    )
    events = _calendar_events(schedule, [override], now)
    by_uid = {e.uid: e for e in events}
    assert by_uid["7-20260603@pulsegrid"].summary == "On call: Carol"
    assert "carol@test.io" in by_uid["7-20260603@pulsegrid"].description
    # Neighbouring days keep the rotation (Alice is k=0 on Jun 1).
    assert by_uid["7-20260602@pulsegrid"].summary == "On call: Bob"
    assert by_uid["7-20260604@pulsegrid"].summary == "On call: Bob"
    # Wait: Jun 4 is k=3 → Bob. Jun 5 is k=4 → Alice.
    assert by_uid["7-20260605@pulsegrid"].summary == "On call: Alice"


def test_calendar_events_weekly_rotation_stays_a_week():
    schedule = _schedule(
        datetime(2026, 6, 1, 8, tzinfo=UTC), rotation_type="weekly"
    )
    now = datetime(2026, 6, 1, 12, tzinfo=UTC)
    events = _calendar_events(schedule, [], now)
    # Jun 1..7 Alice (first weekly slot), Jun 8 flips to Bob.
    assert [e.summary for e in events[:7]] == ["On call: Alice"] * 7
    assert events[7].summary == "On call: Bob"


def test_calendar_events_no_participants_skips_days():
    schedule = _schedule(
        datetime(2026, 6, 1, 8, tzinfo=UTC), participants_json="[]"
    )
    now = datetime(2026, 6, 1, 12, tzinfo=UTC)
    assert _calendar_events(schedule, [], now) == []


# --- Mint / revoke / RBAC -------------------------------------------------------------


async def test_mint_or_return_is_stable_and_not_leaked_in_reads(auth_client):
    schedule = await _create_schedule(auth_client)
    assert schedule["has_calendar_token"] is False

    first = await _mint(auth_client, schedule["id"])
    assert first["schedule_id"] == schedule["id"]
    assert first["token"]
    assert len(first["token"]) <= 64
    assert first["feed_path"] == f"/api/v1/oncall/calendar/{first['token']}.ics"

    second = await _mint(auth_client, schedule["id"])
    assert second["token"] == first["token"]

    listed = await auth_client.get(SCHEDULES)
    stored = [s for s in listed.json() if s["id"] == schedule["id"]][0]
    assert stored["has_calendar_token"] is True
    # The token itself never appears in schedule reads.
    assert first["token"] not in listed.text
    assert "calendar_token" not in stored


async def test_revoke_then_remint_rotates_token(auth_client):
    schedule = await _create_schedule(auth_client)
    first = await _mint(auth_client, schedule["id"])

    revoked = await auth_client.delete(
        TOKEN_API.format(schedule_id=schedule["id"])
    )
    assert revoked.status_code == 204, revoked.text

    listed = await auth_client.get(SCHEDULES)
    stored = [s for s in listed.json() if s["id"] == schedule["id"]][0]
    assert stored["has_calendar_token"] is False

    gone = await _fetch_feed(first["feed_path"])
    assert gone.status_code == 404

    second = await _mint(auth_client, schedule["id"])
    assert second["token"] != first["token"]
    assert (await _fetch_feed(second["feed_path"])).status_code == 200

    # Revoking again is idempotent.
    again = await auth_client.delete(
        TOKEN_API.format(schedule_id=schedule["id"])
    )
    assert again.status_code == 204
    assert (await _fetch_feed(second["feed_path"])).status_code == 404


async def test_mint_revoke_member_forbidden(auth_client):
    schedule = await _create_schedule(auth_client)
    member = await _make_teammate(auth_client, "member151@test.io")

    # The member can read schedules (any-member GET) but cannot mint.
    listed = await member.get(SCHEDULES)
    assert listed.status_code == 200
    assert (await member.post(TOKEN_API.format(schedule_id=schedule["id"]))).status_code == 403
    assert (
        await member.delete(TOKEN_API.format(schedule_id=schedule["id"]))
    ).status_code == 403


# --- Public feed ------------------------------------------------------------------------


async def test_public_feed_content_and_uid_stability(auth_client):
    schedule = await _create_schedule(auth_client)
    minted = await _mint(auth_client, schedule["id"])

    resp = await _fetch_feed(minted["feed_path"])
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/calendar")
    body = resp.text
    assert body.startswith("BEGIN:VCALENDAR")
    assert "VERSION:2.0" in body
    assert f"X-WR-CALNAME:{schedule['name']} on-call" in body

    events = _events(body)
    assert len(events) == 90
    today = datetime.now(UTC).date()
    expected_first = f"DTSTART;VALUE=DATE:{today:%Y%m%d}"
    assert body.count(expected_first) == 1
    last_day = today + timedelta(days=89)
    assert f"DTSTART;VALUE=DATE:{last_day:%Y%m%d}" in body

    uids = [e["UID"] for e in events]
    assert uids[0] == f"{schedule['id']}-{today:%Y%m%d}@pulsegrid"
    assert len(set(uids)) == 90

    summaries = {e.get("SUMMARY", "") for e in events}
    assert any("Alice" in s for s in summaries)
    assert any("Bob" in s for s in summaries)

    # Repeat fetch: same UIDs (clients de-duplicate on them).
    again = await _fetch_feed(minted["feed_path"])
    assert [e["UID"] for e in _events(again.text)] == uids


async def test_public_feed_applies_override_day(auth_client):
    schedule = await _create_schedule(auth_client)
    minted = await _mint(auth_client, schedule["id"])

    today = datetime.now(UTC).date()
    tomorrow = today + timedelta(days=1)
    day_after = today + timedelta(days=2)
    override = await auth_client.post(
        f"{SCHEDULES}/{schedule['id']}/overrides",
        json={
            "responder_name": "Carol Cover",
            "responder_email": "carol@test.io",
            "starts_at": datetime(tomorrow.year, tomorrow.month, tomorrow.day, tzinfo=UTC).isoformat(),
            "ends_at": datetime(day_after.year, day_after.month, day_after.day, tzinfo=UTC).isoformat(),
        },
    )
    assert override.status_code == 201, override.text

    resp = await _fetch_feed(minted["feed_path"])
    assert resp.status_code == 200
    events = {e["UID"]: e for e in _events(resp.text)}
    tomorrow_event = events[f"{schedule['id']}-{tomorrow:%Y%m%d}@pulsegrid"]
    assert "Carol Cover" in tomorrow_event["SUMMARY"]
    # The day after the override falls back to the rotation.
    rotation_event = events[f"{schedule['id']}-{day_after:%Y%m%d}@pulsegrid"]
    assert "Carol Cover" not in rotation_event["SUMMARY"]


async def test_public_feed_unknown_token_404(auth_client):
    resp = await _fetch_feed("/api/v1/oncall/calendar/no-such-token.ics")
    assert resp.status_code == 404


# --- Isolation & auth ---------------------------------------------------------------------


async def test_calendar_token_foreign_org_isolated(auth_client):
    schedule = await _create_schedule(auth_client)
    minted = await _mint(auth_client, schedule["id"])
    other = await _register_extra_client("v154-foreign@test.io", "V154 Foreign")

    assert (
        await other.post(TOKEN_API.format(schedule_id=schedule["id"]))
    ).status_code == 404
    assert (
        await other.delete(TOKEN_API.format(schedule_id=schedule["id"]))
    ).status_code == 404

    # The owner's token is unaffected by the foreign attempts.
    assert (await _fetch_feed(minted["feed_path"])).status_code == 200
    listed = await auth_client.get(SCHEDULES)
    stored = [s for s in listed.json() if s["id"] == schedule["id"]][0]
    assert stored["has_calendar_token"] is True


async def test_calendar_token_anonymous_401(auth_client):
    schedule = await _create_schedule(auth_client)
    async with _anon_client() as anon:
        assert (
            await anon.post(TOKEN_API.format(schedule_id=schedule["id"]))
        ).status_code == 401
        assert (
            await anon.delete(TOKEN_API.format(schedule_id=schedule["id"]))
        ).status_code == 401
        # The (tokenless) schedule endpoints stay authenticated too.
        assert (await anon.get(SCHEDULES)).status_code == 401


def test_feed_event_uids_match_created_schedule_id():
    # Guard the documented UID shape without HTTP: <id>-<YYYYMMDD>@pulsegrid.
    schedule = _schedule(datetime(2026, 6, 1, 8, tzinfo=UTC))
    events = _calendar_events(schedule, [], datetime(2026, 6, 1, 12, tzinfo=UTC))
    assert all(re.fullmatch(r"7-\d{8}@pulsegrid", e.uid) for e in events)
