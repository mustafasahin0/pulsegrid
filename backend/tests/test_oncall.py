"""V5.4 tests: on-call schedules & rotation overrides.

Covers:
- rotation slot math (pure helpers): daily/weekly first-handoff anchoring,
  slot index arithmetic, wrap-around, naive-UTC handling
- GET /current: rotation source, override precedence (incl. latest-wins
  and expiry), "none" when the schedule has no usable participants
- CRUD round trips (schedules + overrides), validation 422s, org
  isolation, audit trail (oncall.create / oncall.delete), cascade delete

Seed convention: created_at is backdated via AsyncSessionLocal with naive
UTC datetimes (SQLite strips tz on bind/read — the _utc helper treats
naive as UTC), so slot assertions are deterministic.
"""
from datetime import UTC, datetime, time, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.v1.oncall import _current_slot, _first_handoff
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, OnCallOverride, OnCallSchedule


def _now() -> datetime:
    # Evaluate "now" at call time: the suite can span a UTC midnight, and
    # an import-time constant would go stale and flip rotation/override
    # boundary expectations.
    return datetime.now(UTC)

PARTICIPANTS = [
    {"name": "Alice", "email": "alice@test.io"},
    {"name": "Bob", "email": "bob@test.io"},
    {"name": "Carol", "email": "carol@test.io"},
]


# --- Helpers ---------------------------------------------------------------------
async def _create_schedule(auth_client, **overrides):
    payload = {"name": "Primary", "participants": PARTICIPANTS}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/oncall-schedules", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_override(auth_client, schedule_id: int, **overrides):
    payload = {
        "responder_name": "Dave",
        "responder_email": "dave@test.io",
        "starts_at": (_now() - timedelta(hours=1)).isoformat(),
        "ends_at": (_now() + timedelta(hours=1)).isoformat(),
    }
    payload.update(overrides)
    resp = await auth_client.post(
        f"/api/v1/oncall-schedules/{schedule_id}/overrides", json=payload
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_created_at(schedule_id: int, when: datetime) -> None:
    """Backdate a schedule's created_at (naive UTC — SQLite strips tz)."""
    async with AsyncSessionLocal() as db:
        row = await db.get(OnCallSchedule, schedule_id)
        row.created_at = when.replace(tzinfo=None)
        await db.commit()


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


# --- Rotation math (pure helpers) -------------------------------------------------
def test_first_handoff_daily():
    created = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)  # Monday
    assert _first_handoff(created, 9, weekly=False) == datetime(
        2026, 1, 5, 9, 0, tzinfo=UTC
    )
    # Strictly after: a creation exactly at the boundary rolls to the next day.
    exact = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
    assert _first_handoff(exact, 9, weekly=False) == datetime(
        2026, 1, 6, 9, 0, tzinfo=UTC
    )


def test_first_handoff_weekly():
    # Wednesday 2026-01-07 10:00, hour 9 -> first Wednesday 09:00 is a week out.
    created = datetime(2026, 1, 7, 10, 0, tzinfo=UTC)
    assert _first_handoff(created, 9, weekly=True) == datetime(
        2026, 1, 14, 9, 0, tzinfo=UTC
    )
    # Created before the hour on the rotation weekday -> same-day boundary.
    early = datetime(2026, 1, 7, 8, 0, tzinfo=UTC)
    assert _first_handoff(early, 9, weekly=True) == datetime(
        2026, 1, 7, 9, 0, tzinfo=UTC
    )


def test_current_slot_daily():
    created = datetime(2026, 1, 5, 8, 0, tzinfo=UTC)
    first = datetime(2026, 1, 5, 9, 0, tzinfo=UTC)
    # Before the first handoff: slot 0, next handoff is the first boundary.
    assert _current_slot(created, "daily", 9, 3, datetime(2026, 1, 5, 8, 30, tzinfo=UTC)) == (
        0,
        first,
    )
    # One hour into slot 0.
    assert _current_slot(created, "daily", 9, 3, datetime(2026, 1, 5, 10, 0, tzinfo=UTC)) == (
        0,
        datetime(2026, 1, 6, 9, 0, tzinfo=UTC),
    )
    # 2 days + 3h in -> participant 2 of 3.
    assert _current_slot(created, "daily", 9, 3, datetime(2026, 1, 7, 12, 0, tzinfo=UTC)) == (
        2,
        datetime(2026, 1, 8, 9, 0, tzinfo=UTC),
    )
    # Wraps around the participant list (handoff #3 -> participant 0).
    assert _current_slot(created, "daily", 9, 3, datetime(2026, 1, 8, 9, 0, tzinfo=UTC)) == (
        0,
        datetime(2026, 1, 9, 9, 0, tzinfo=UTC),
    )


def test_current_slot_weekly():
    created = datetime(2026, 1, 7, 10, 0, tzinfo=UTC)  # Wednesday
    first = datetime(2026, 1, 14, 9, 0, tzinfo=UTC)
    # Before the first handoff.
    assert _current_slot(created, "weekly", 9, 3, datetime(2026, 1, 10, 12, 0, tzinfo=UTC)) == (
        0,
        first,
    )
    # Second week -> participant 1, next handoff two weeks after the first.
    assert _current_slot(created, "weekly", 9, 3, datetime(2026, 1, 22, 12, 0, tzinfo=UTC)) == (
        1,
        datetime(2026, 1, 28, 9, 0, tzinfo=UTC),
    )


def test_current_slot_treats_naive_created_as_utc():
    # SQLite hands back naive datetimes; the helper must not blow up.
    created_naive = datetime(2026, 1, 5, 8, 0)
    assert _current_slot(
        created_naive, "daily", 9, 3, datetime(2026, 1, 5, 10, 0, tzinfo=UTC)
    ) == (0, datetime(2026, 1, 6, 9, 0, tzinfo=UTC))


# --- CRUD ------------------------------------------------------------------------
async def test_schedule_crud_round_trip(auth_client):
    created = await _create_schedule(auth_client)
    assert created["name"] == "Primary"
    # Schema defaults.
    assert created["timezone"] == "UTC"
    assert created["rotation_type"] == "weekly"
    assert created["handoff_hour_utc"] == 9
    assert created["participants"] == PARTICIPANTS

    listed = await auth_client.get("/api/v1/oncall-schedules")
    assert listed.status_code == 200
    assert [s["id"] for s in listed.json()] == [created["id"]]

    patched = await auth_client.patch(
        f"/api/v1/oncall-schedules/{created['id']}",
        json={
            "rotation_type": "daily",
            "handoff_hour_utc": 12,
            "participants": [PARTICIPANTS[1], PARTICIPANTS[0]],
        },
    )
    assert patched.status_code == 200
    body = patched.json()
    assert body["rotation_type"] == "daily"
    assert body["handoff_hour_utc"] == 12
    # Participants replaced wholesale, order preserved.
    assert body["participants"] == [PARTICIPANTS[1], PARTICIPANTS[0]]

    assert (
        await auth_client.delete(f"/api/v1/oncall-schedules/{created['id']}")
    ).status_code == 204
    assert (
        await auth_client.get(
            f"/api/v1/oncall-schedules/{created['id']}/current"
        )
    ).status_code == 404


async def test_override_crud(auth_client):
    schedule = await _create_schedule(auth_client)
    created = await _create_override(auth_client, schedule["id"], reason="vacation")
    assert created["schedule_id"] == schedule["id"]
    assert created["responder_name"] == "Dave"
    assert created["reason"] == "vacation"

    listed = await auth_client.get(
        f"/api/v1/oncall-schedules/{schedule['id']}/overrides"
    )
    assert listed.status_code == 200
    assert [o["id"] for o in listed.json()] == [created["id"]]

    assert (
        await auth_client.delete(
            f"/api/v1/oncall-schedules/{schedule['id']}/overrides/{created['id']}"
        )
    ).status_code == 204
    listed = await auth_client.get(
        f"/api/v1/oncall-schedules/{schedule['id']}/overrides"
    )
    assert listed.json() == []
    # Deleting again 404s.
    assert (
        await auth_client.delete(
            f"/api/v1/oncall-schedules/{schedule['id']}/overrides/{created['id']}"
        )
    ).status_code == 404


async def test_delete_schedule_cascades_overrides(auth_client):
    schedule = await _create_schedule(auth_client)
    await _create_override(auth_client, schedule["id"])
    await _create_override(
        auth_client,
        schedule["id"],
        responder_name="Eve",
        responder_email="eve@test.io",
        starts_at=(_now() - timedelta(hours=3)).isoformat(),
        ends_at=(_now() + timedelta(hours=3)).isoformat(),
    )
    assert (
        await auth_client.delete(f"/api/v1/oncall-schedules/{schedule['id']}")
    ).status_code == 204
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(OnCallOverride).where(
                    OnCallOverride.schedule_id == schedule["id"]
                )
            )
        ).all()
    assert rows == []


# --- GET /current -----------------------------------------------------------------
async def test_current_rotation_daily(auth_client):
    # Evaluate "now" at test time, not import time: the suite can span a
    # UTC midnight, and a stale import-time _now() flips the daily slot.
    now = datetime.now(UTC)
    schedule = await _create_schedule(
        auth_client, rotation_type="daily", handoff_hour_utc=0
    )
    # Backdate creation 3 days: handoffs at 00:00 UTC daily => slot 2 of 3
    # (handoff #2 happened 2 days ago), next is tomorrow midnight.
    await _seed_created_at(schedule["id"], now - timedelta(hours=72))
    resp = await auth_client.get(
        f"/api/v1/oncall-schedules/{schedule['id']}/current"
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["schedule_id"] == schedule["id"]
    assert body["source"] == "rotation"
    assert body["responder"] == PARTICIPANTS[2]
    assert body["active_override"] is None
    expected_next = datetime.combine(
        (now + timedelta(days=1)).date(), time.min, tzinfo=UTC
    )
    assert datetime.fromisoformat(body["next_handoff_at"]) == expected_next


async def test_current_rotation_before_first_handoff(auth_client):
    schedule = await _create_schedule(auth_client, handoff_hour_utc=0)
    # Created yesterday (weekly default): the first handoff lands 6 days
    # out at 00:00 UTC, so slot 0 covers "now".
    await _seed_created_at(schedule["id"], _now() - timedelta(hours=24))
    body = (
        await auth_client.get(
            f"/api/v1/oncall-schedules/{schedule['id']}/current"
        )
    ).json()
    assert body["source"] == "rotation"
    assert body["responder"] == PARTICIPANTS[0]
    expected_next = datetime.combine(
        (_now() + timedelta(days=6)).date(), time.min, tzinfo=UTC
    )
    assert datetime.fromisoformat(body["next_handoff_at"]) == expected_next


async def test_current_none_without_participants(auth_client):
    me = await auth_client.get("/api/v1/auth/me")
    org_id = me.json()["organization"]["id"]
    async with AsyncSessionLocal() as db:
        schedule = OnCallSchedule(
            org_id=org_id,
            name="Hollow",
            rotation_type="weekly",
            handoff_hour_utc=9,
        )
        # participants_json stays NULL (hand-edited / legacy row).
        db.add(schedule)
        await db.commit()
        schedule_id = schedule.id
    body = (
        await auth_client.get(
            f"/api/v1/oncall-schedules/{schedule_id}/current"
        )
    ).json()
    assert body == {
        "schedule_id": schedule_id,
        "responder": None,
        "source": "none",
        "active_override": None,
        "next_handoff_at": None,
    }


# --- Override precedence -----------------------------------------------------------
async def test_override_precedence(auth_client):
    schedule = await _create_schedule(auth_client)
    base = (
        await auth_client.get(
            f"/api/v1/oncall-schedules/{schedule['id']}/current"
        )
    ).json()
    assert base["source"] == "rotation"

    override = await _create_override(auth_client, schedule["id"], reason="vacation")
    body = (
        await auth_client.get(
            f"/api/v1/oncall-schedules/{schedule['id']}/current"
        )
    ).json()
    assert body["source"] == "override"
    assert body["responder"] == {"name": "Dave", "email": "dave@test.io"}
    assert body["active_override"]["id"] == override["id"]
    # While an override is active, the next handoff is its end.
    assert datetime.fromisoformat(body["next_handoff_at"]) == datetime.fromisoformat(
        override["ends_at"]
    )

    assert (
        await auth_client.delete(
            f"/api/v1/oncall-schedules/{schedule['id']}/overrides/{override['id']}"
        )
    ).status_code == 204
    body = (
        await auth_client.get(
            f"/api/v1/oncall-schedules/{schedule['id']}/current"
        )
    ).json()
    assert body["source"] == "rotation"
    assert body["active_override"] is None


async def test_latest_override_wins(auth_client):
    schedule = await _create_schedule(auth_client)
    first = await _create_override(
        auth_client,
        schedule["id"],
        responder_name="First",
        responder_email="first@test.io",
        starts_at=(_now() - timedelta(hours=2)).isoformat(),
        ends_at=(_now() + timedelta(hours=3)).isoformat(),
    )
    second = await _create_override(
        auth_client,
        schedule["id"],
        responder_name="Second",
        responder_email="second@test.io",
        starts_at=(_now() - timedelta(hours=1)).isoformat(),
        ends_at=(_now() + timedelta(hours=1)).isoformat(),
    )
    body = (
        await auth_client.get(
            f"/api/v1/oncall-schedules/{schedule['id']}/current"
        )
    ).json()
    assert body["responder"]["name"] == "Second"
    assert body["active_override"]["id"] == second["id"]

    # Overrides list newest-first by window start.
    listed = (
        await auth_client.get(
            f"/api/v1/oncall-schedules/{schedule['id']}/overrides"
        )
    ).json()
    assert [o["id"] for o in listed] == [second["id"], first["id"]]

    # Removing the newer override falls back to the older, still-active one.
    assert (
        await auth_client.delete(
            f"/api/v1/oncall-schedules/{schedule['id']}/overrides/{second['id']}"
        )
    ).status_code == 204
    body = (
        await auth_client.get(
            f"/api/v1/oncall-schedules/{schedule['id']}/current"
        )
    ).json()
    assert body["responder"]["name"] == "First"
    assert body["active_override"]["id"] == first["id"]


async def test_inactive_override_ignored(auth_client):
    schedule = await _create_schedule(auth_client)
    await _create_override(
        auth_client,
        schedule["id"],
        starts_at=(_now() - timedelta(hours=5)).isoformat(),
        ends_at=(_now() - timedelta(hours=2)).isoformat(),
    )
    body = (
        await auth_client.get(
            f"/api/v1/oncall-schedules/{schedule['id']}/current"
        )
    ).json()
    assert body["source"] == "rotation"
    assert body["active_override"] is None


# --- Validation ---------------------------------------------------------------------
async def test_schedule_validation(auth_client):
    resp = await auth_client.post(
        "/api/v1/oncall-schedules",
        json={"name": "X", "rotation_type": "monthly", "participants": PARTICIPANTS},
    )
    assert resp.status_code == 422
    resp = await auth_client.post(
        "/api/v1/oncall-schedules", json={"name": "X", "participants": []}
    )
    assert resp.status_code == 422
    resp = await auth_client.post(
        "/api/v1/oncall-schedules",
        json={"name": "X", "handoff_hour_utc": 24, "participants": PARTICIPANTS},
    )
    assert resp.status_code == 422
    resp = await auth_client.post(
        "/api/v1/oncall-schedules", json={"name": "", "participants": PARTICIPANTS}
    )
    assert resp.status_code == 422


async def test_override_validation(auth_client):
    schedule = await _create_schedule(auth_client)
    boundary = (_now() + timedelta(hours=1)).isoformat()
    resp = await auth_client.post(
        f"/api/v1/oncall-schedules/{schedule['id']}/overrides",
        json={
            "responder_name": "Dave",
            "responder_email": "dave@test.io",
            "starts_at": boundary,
            "ends_at": boundary,  # equal -> invalid
        },
    )
    assert resp.status_code == 422


async def test_unauthenticated_requests_rejected(client):
    assert (await client.get("/api/v1/oncall-schedules")).status_code == 401
    assert (
        await client.post(
            "/api/v1/oncall-schedules",
            json={"name": "X", "participants": PARTICIPANTS},
        )
    ).status_code == 401


# --- Isolation & audit ----------------------------------------------------------------
async def test_org_isolation(auth_client):
    schedule = await _create_schedule(auth_client)
    other = await _register_extra_client("other-oncall@test.io", "Other Org")
    try:
        assert (await other.get("/api/v1/oncall-schedules")).json() == []
        assert (
            await other.get(
                f"/api/v1/oncall-schedules/{schedule['id']}/current"
            )
        ).status_code == 404
        resp = await other.post(
            f"/api/v1/oncall-schedules/{schedule['id']}/overrides",
            json={
                "responder_name": "X",
                "responder_email": "x@x.io",
                "starts_at": _now().isoformat(),
                "ends_at": (_now() + timedelta(hours=1)).isoformat(),
            },
        )
        assert resp.status_code == 404
        assert (
            await other.delete(
                f"/api/v1/oncall-schedules/{schedule['id']}/overrides/1"
            )
        ).status_code == 404
        assert (
            await other.delete(f"/api/v1/oncall-schedules/{schedule['id']}")
        ).status_code == 404
    finally:
        await other.aclose()


async def test_audit_trail(auth_client):
    schedule = await _create_schedule(auth_client, name="Audited")
    assert (
        await auth_client.delete(f"/api/v1/oncall-schedules/{schedule['id']}")
    ).status_code == 204

    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.action.in_(["oncall.create", "oncall.delete"])
                )
            )
        ).all()
    by_action = {row.action: row for row in rows}
    assert set(by_action) == {"oncall.create", "oncall.delete"}
    assert by_action["oncall.create"].resource_type == "oncall_schedule"
    assert by_action["oncall.delete"].resource_type == "oncall_schedule"
