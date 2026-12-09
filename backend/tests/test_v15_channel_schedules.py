"""V15.3: alert-channel active-hours schedules.

Covers schedule validation (422s) on create/PATCH, clearing via
explicit null, the ``channel_active_now`` window logic (in/out of
window, overnight spill, timezone conversion, boundary minutes,
null = always), and the dispatch gating contract: new dispatches
inside ``deliver_alert_notification`` are skipped outside the
windows *before* any ledger row exists, while retries of
already-ledgered notifications and manual replays are not
re-gated (mirroring silence semantics). Also foreign-org isolation
and anonymous 401s.
"""
import json
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AlertChannel, NotificationDelivery
from app.worker import channel_active_now, deliver_alert_notification, retry_due_notifications

CHANNELS = "/api/v1/alert-channels"
DISCORD_URL = "https://discord.com/api/webhooks/1234567890/SECRET-not-in-ledger"
NOW = datetime.now(UTC)
WEEKDAY_WINDOW = {"days": [0, 1, 2, 3, 4], "start": "09:00", "end": "17:00", "timezone": "Europe/Berlin"}


def _window(**overrides) -> dict:
    window = dict(WEEKDAY_WINDOW)
    window.update(overrides)
    return window


def _channel(active_hours_json=None, channel_type="discord") -> AlertChannel:
    """A transient AlertChannel row for direct channel_active_now tests."""
    return AlertChannel(
        id=1,
        org_id=1,
        type=channel_type,
        config_json=json.dumps(
            {"webhook_url": DISCORD_URL}
            if channel_type == "discord"
            else {"emails": ["oncall@test.io"]}
        ),
        active_hours_json=(
            json.dumps(active_hours_json) if active_hours_json is not None else None
        ),
    )


def _at(day: int, hour: int, minute: int = 0) -> datetime:
    """2026-06-0<day> at <hour>:<minute> UTC (2026-06-01 is a Monday)."""
    return datetime(2026, 6, day, hour, minute, tzinfo=UTC)


# --- channel_active_now: window logic ------------------------------------------------


def test_null_and_empty_schedules_always_active():
    assert channel_active_now(_channel(None), _at(1, 3)) is True
    assert channel_active_now(_channel([]), _at(1, 3)) is True
    assert channel_active_now(_channel("not json"), _at(1, 3)) is True


def test_in_and_out_of_window_weekday_schedule():
    channel = _channel([WEEKDAY_WINDOW])
    # Monday 2026-06-01 08:00 UTC = 10:00 Europe/Berlin → inside 09:00–17:00.
    assert channel_active_now(channel, _at(1, 8)) is True
    # Monday 05:00 UTC = 07:00 Berlin → before the window.
    assert channel_active_now(channel, _at(1, 5)) is False
    # Monday 16:00 UTC = 18:00 Berlin → after the window.
    assert channel_active_now(channel, _at(1, 16)) is False
    # Saturday 2026-06-06 08:00 UTC = 10:00 Berlin Saturday → wrong day.
    assert channel_active_now(channel, _at(6, 8)) is False


def test_window_boundaries_start_inclusive_end_exclusive():
    channel = _channel([_window(days=[0])])
    # Berlin = UTC+2 in June: 07:00 UTC = 09:00 Berlin (start, inclusive).
    assert channel_active_now(channel, _at(1, 7, 0)) is True
    # 15:00 UTC = 17:00 Berlin (end, exclusive).
    assert channel_active_now(channel, _at(1, 15, 0)) is False
    # 06:59 UTC = 08:59 Berlin → just before start.
    assert channel_active_now(channel, _at(1, 6, 59)) is False


def test_overnight_window_spills_into_next_day():
    channel = _channel([_window(days=[0], start="22:00", end="06:00")])
    # Monday 21:00 UTC = 23:00 Berlin Monday → inside.
    assert channel_active_now(channel, _at(1, 21)) is True
    # Tuesday 03:00 UTC = 05:00 Berlin Tuesday → Monday's window spills over.
    assert channel_active_now(channel, _at(2, 3)) is True
    # Tuesday 06:00 UTC = 08:00 Berlin Tuesday → past the spill end.
    assert channel_active_now(channel, _at(2, 6)) is False
    # Monday 19:00 UTC = 21:00 Berlin Monday → before start.
    assert channel_active_now(channel, _at(1, 19)) is False
    # Wednesday 03:00 UTC = 05:00 Berlin Wednesday → Tuesday not listed.
    assert channel_active_now(channel, _at(3, 3)) is False


def test_timezone_conversion_window_day_uses_local_weekday():
    sydney = _channel([_window(days=[0], timezone="Australia/Sydney")])
    utc = _channel([_window(days=[0], timezone="UTC")])
    # Sunday 2026-06-07 23:00 UTC = Monday 09:00 in Sydney (UTC+10 in
    # June) → active for Sydney, but still Sunday night in UTC.
    moment = _at(7, 23)
    assert channel_active_now(sydney, moment) is True
    assert channel_active_now(utc, moment) is False


def test_multiple_windows_any_match():
    channel = _channel(
        [
            _window(days=[0], start="09:00", end="12:00", timezone="UTC"),
            _window(days=[0], start="13:00", end="17:00", timezone="UTC"),
        ]
    )
    assert channel_active_now(channel, _at(1, 10)) is True
    assert channel_active_now(channel, _at(1, 12, 30)) is False
    assert channel_active_now(channel, _at(1, 14)) is True


# --- API validation ---------------------------------------------------------------------


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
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


async def _create_channel(auth_client, active_hours="absent") -> dict:
    payload: dict = {"type": "discord", "config": {"webhook_url": DISCORD_URL}}
    if active_hours != "absent":
        payload["active_hours"] = active_hours
    resp = await auth_client.post(CHANNELS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


@pytest.mark.parametrize(
    "active_hours",
    [
        "always",  # not a list
        {"days": [0]},  # not a list
        ["not-a-window"],  # window not an object
        [_window(days=[])],  # empty days
        [_window(days=[7])],  # weekday out of range
        [_window(days=[-1])],
        [_window(days=["Mon"])],  # non-integer day
        [_window(days=[True])],  # bool is not an int day
        [_window(start="9am")],  # not HH:MM
        [_window(start="9:00")],  # hour must be two digits
        [_window(start="24:00")],  # hour out of range
        [_window(end="17:60")],  # minute out of range
        [_window(end=None)],  # missing end
        [{"days": [0], "start": "09:00", "end": "17:00"}],  # missing timezone
        [_window(timezone="")],
        [_window(timezone="Not/AZone")],
        [_window(timezone="Mars/Olympus")],
    ],
)
async def test_create_channel_invalid_schedule_422(auth_client, active_hours):
    resp = await auth_client.post(
        CHANNELS,
        json={
            "type": "discord",
            "config": {"webhook_url": DISCORD_URL},
            "active_hours": active_hours,
        },
    )
    assert resp.status_code == 422, resp.text


async def test_create_channel_schedule_roundtrip_and_normalization(auth_client):
    channel = await _create_channel(
        auth_client,
        # days are deduplicated/sorted by the schema validator.
        active_hours=[_window(days=[4, 0, 2, 0])],
    )
    assert channel["active_hours"] == [
        {"days": [0, 2, 4], "start": "09:00", "end": "17:00", "timezone": "Europe/Berlin"}
    ]

    # Omitted and empty both mean always-active (read back as null).
    assert (await _create_channel(auth_client))["active_hours"] is None
    assert (await _create_channel(auth_client, active_hours=[]))["active_hours"] is None
    assert (await _create_channel(auth_client, active_hours=None))["active_hours"] is None


async def test_patch_schedule_set_clear_and_preserve(auth_client):
    channel = await _create_channel(auth_client)
    cid = channel["id"]

    set_resp = await auth_client.patch(
        f"{CHANNELS}/{cid}", json={"active_hours": [WEEKDAY_WINDOW]}
    )
    assert set_resp.status_code == 200, set_resp.text
    assert set_resp.json()["active_hours"] == [WEEKDAY_WINDOW]

    # Omitting the field leaves the schedule untouched.
    paused = await auth_client.patch(f"{CHANNELS}/{cid}", json={"is_active": False})
    assert paused.json()["active_hours"] == [WEEKDAY_WINDOW]

    # Invalid replacement is 422 and preserves the stored schedule.
    bad = await auth_client.patch(
        f"{CHANNELS}/{cid}", json={"active_hours": [_window(timezone="Nope/Zone")]}
    )
    assert bad.status_code == 422, bad.text
    listed = await auth_client.get(CHANNELS)
    stored = [c for c in listed.json() if c["id"] == cid][0]
    assert stored["active_hours"] == [WEEKDAY_WINDOW]

    # Explicit null clears back to always-active.
    cleared = await auth_client.patch(f"{CHANNELS}/{cid}", json={"active_hours": None})
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["active_hours"] is None


# --- Dispatch gating ----------------------------------------------------------------------


async def _channel_row(channel_id: int) -> AlertChannel:
    async with AsyncSessionLocal() as db:
        return await db.get(AlertChannel, channel_id)


async def _rows(channel_id: int) -> list[NotificationDelivery]:
    async with AsyncSessionLocal() as db:
        stmt = (
            select(NotificationDelivery)
            .where(NotificationDelivery.channel_id == channel_id)
            .order_by(NotificationDelivery.id)
        )
        return list((await db.scalars(stmt)).all())


async def _make_due() -> None:
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(NotificationDelivery).where(
                    NotificationDelivery.next_attempt_at.is_not(None)
                )
            )
        ).all()
        for row in rows:
            row.next_attempt_at = (NOW - timedelta(seconds=1)).replace(tzinfo=None)
        await db.commit()


def _today_window() -> dict:
    """A UTC window covering the current moment (all days, 00:00–00:00
    overnight = the full day, so no minute-of-day flake)."""
    return {"days": [0, 1, 2, 3, 4, 5, 6], "start": "00:00", "end": "00:00", "timezone": "UTC"}


def _other_day_window() -> dict:
    """A UTC window that never covers 'now' (a weekday other than today's)."""
    today = datetime.now(UTC).weekday()
    return {"days": [(today + 1) % 7], "start": "00:00", "end": "23:59", "timezone": "UTC"}


async def test_deliver_in_window_sends_and_ledgers(auth_client, monkeypatch):
    calls: list = []

    async def fake_send(url, text):
        calls.append((url, text))
        return 200

    monkeypatch.setattr(worker, "send_discord_alert", fake_send)
    channel = await _create_channel(auth_client, active_hours=[_today_window()])
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        delivery = await deliver_alert_notification(
            db, row, "incident.opened", {"text": "hi"}
        )
    assert delivery is not None
    assert delivery.status == "delivered"
    assert len(calls) == 1
    assert len(await _rows(channel["id"])) == 1


async def test_deliver_out_of_window_skips_without_ledger_row(auth_client, monkeypatch):
    calls: list = []

    async def fake_send(url, text):
        calls.append((url, text))
        return 200

    monkeypatch.setattr(worker, "send_discord_alert", fake_send)
    channel = await _create_channel(auth_client, active_hours=[_other_day_window()])
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        delivery = await deliver_alert_notification(
            db, row, "incident.opened", {"text": "hi"}
        )
    # Skipped before any ledger row exists — same contract as an
    # invalid config / silenced dispatch.
    assert delivery is None
    assert calls == []
    assert await _rows(channel["id"]) == []


async def test_escalation_sender_respects_active_hours(auth_client, monkeypatch):
    calls: list = []

    async def fake_send(url, text):
        calls.append((url, text))
        return 200

    monkeypatch.setattr(worker, "send_discord_alert", fake_send)
    channel = await _create_channel(auth_client, active_hours=[_other_day_window()])
    row = await _channel_row(channel["id"])
    async with AsyncSessionLocal() as db:
        await worker._send_channel_message(db, row, "subject", "body", incident_id=7)
    assert calls == []
    assert await _rows(channel["id"]) == []


async def test_retry_of_ledgered_notification_is_not_regated(auth_client, monkeypatch):
    outcomes = [500, 200]
    calls: list = []

    async def fake_send(url, text):
        calls.append(url)
        return outcomes.pop(0)

    monkeypatch.setattr(worker, "send_discord_alert", fake_send)
    channel = await _create_channel(auth_client, active_hours=[_today_window()])
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        first = await deliver_alert_notification(
            db, row, "incident.opened", {"text": "hi"}
        )
    assert first.status == "retry_scheduled"

    # The schedule is tightened *after* the notification was accepted:
    # the queued retry still completes (it is not a new dispatch).
    tightened = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}",
        json={"active_hours": [_other_day_window()]},
    )
    assert tightened.status_code == 200, tightened.text

    await _make_due()
    async with AsyncSessionLocal() as db:
        assert await retry_due_notifications(db, now=NOW) == 1
    rows = await _rows(channel["id"])
    assert [r.status for r in rows] == ["retry_scheduled", "delivered"]
    assert len(calls) == 2


async def test_manual_replay_is_not_regated_by_active_hours(auth_client, monkeypatch):
    outcomes = [400, 200]
    calls: list = []

    async def fake_send(url, text):
        calls.append(url)
        return outcomes.pop(0)

    monkeypatch.setattr(worker, "send_discord_alert", fake_send)
    channel = await _create_channel(auth_client, active_hours=[_today_window()])
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        first = await deliver_alert_notification(
            db, row, "incident.opened", {"text": "hi"}
        )
    assert first.status == "failed"  # terminal — replayable

    tightened = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}",
        json={"active_hours": [_other_day_window()]},
    )
    assert tightened.status_code == 200, tightened.text

    replayed = await auth_client.post(f"{CHANNELS}/deliveries/{first.id}/retry")
    assert replayed.status_code == 200, replayed.text
    assert replayed.json()["status"] == "delivered"
    assert replayed.json()["attempt"] == 2
    assert len(calls) == 2


async def test_no_schedule_channel_always_delivers(auth_client, monkeypatch):
    calls: list = []

    async def fake_send(url, text):
        calls.append(url)
        return 200

    monkeypatch.setattr(worker, "send_discord_alert", fake_send)
    channel = await _create_channel(auth_client)  # no active_hours at all
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        delivery = await deliver_alert_notification(
            db, row, "incident.opened", {"text": "hi"}
        )
    assert delivery is not None and delivery.status == "delivered"
    assert len(calls) == 1


# --- Isolation & auth ------------------------------------------------------------------------


async def test_schedule_foreign_org_isolated(auth_client):
    channel = await _create_channel(auth_client, active_hours=[WEEKDAY_WINDOW])
    cid = channel["id"]
    other = await _register_extra_client("v153-foreign@test.io", "V153 Foreign")

    listed = await other.get(CHANNELS)
    assert listed.status_code == 200
    assert all(c["id"] != cid for c in listed.json())
    assert (
        await other.patch(f"{CHANNELS}/{cid}", json={"active_hours": None})
    ).status_code == 404
    assert (await other.delete(f"{CHANNELS}/{cid}")).status_code == 404
    assert (await other.get(f"{CHANNELS}/{cid}/deliveries")).status_code == 404

    mine = await auth_client.get(CHANNELS)
    stored = [c for c in mine.json() if c["id"] == cid][0]
    assert stored["active_hours"] == [WEEKDAY_WINDOW]


async def test_schedule_anonymous_401(client):
    assert (await client.get(CHANNELS)).status_code == 401
    assert (
        await client.post(
            CHANNELS,
            json={
                "type": "discord",
                "config": {"webhook_url": DISCORD_URL},
                "active_hours": [WEEKDAY_WINDOW],
            },
        )
    ).status_code == 401
    assert (await client.patch(f"{CHANNELS}/1", json={"active_hours": None})).status_code == 401
