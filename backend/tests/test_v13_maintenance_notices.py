"""V13.2 maintenance notices & public upcoming maintenance: the planner's
horizon/grace/idempotency rules, the due-notice sender's lifecycle
(sent/failed/skipped, one email per subscriber), the authenticated notices
endpoint (member reads, org scoping) and the public maintenance listings."""
import uuid
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import MaintenanceNotice, MaintenanceWindow, StatusSubscriber
from tests.conftest import captured_confirmation_mails, confirm_token_in

NOTICES_URL = "/api/v1/maintenance-windows/notices"
MAINTENANCE_URL = "/api/v1/public/status/test-org/maintenance"
STATUS_PAGE_URL = "/api/v1/status/test-org"
SUBSCRIBE_URL = "/api/v1/status/test-org/subscribe"
CONFIRM_URL = "/api/v1/status/test-org/subscribe/confirm"


# --- helpers -------------------------------------------------------------------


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


async def _create_monitor(client, name="DB Cluster"):
    resp = await client.post(
        "/api/v1/monitors", json={"name": name, "url": "https://example.com"}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_window(client, now: datetime, **overrides):
    payload = {
        "title": "Patch Tuesday",
        "starts_at": (now + timedelta(hours=1)).isoformat(),
        "ends_at": (now + timedelta(hours=3)).isoformat(),
    }
    payload.update(overrides)
    resp = await client.post("/api/v1/maintenance-windows", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _subscribe(client, email):
    """Subscribe an email address through the public status-page endpoint
    and confirm it. Issue #98 made brand-new email subscriptions pending
    until the address owner clicks the emailed confirm link — these tests
    are about maintenance-notice delivery, not the confirmation flow.

    The link is taken out of the captured mail (#403: the row stores only its
    digest), and the capture is scoped to this helper's own POST so none of the
    callers has to know about it."""
    with captured_confirmation_mails() as mails:
        resp = await client.post(SUBSCRIBE_URL, json={"email": email})
    assert resp.status_code == 201, resp.text
    async with AsyncSessionLocal() as db:
        sub = await db.scalar(
            select(StatusSubscriber).where(
                StatusSubscriber.endpoint == email.lower()
            )
        )
    assert sub is not None
    confirm = await client.get(
        CONFIRM_URL, params={"token": confirm_token_in(mails, email.lower())}
    )
    assert confirm.status_code == 200, confirm.text
    return resp


async def _add_webhook_subscriber(endpoint):
    """A webhook subscriber straight into the DB — the public subscribe
    endpoint is email-only."""
    async with AsyncSessionLocal() as db:
        db.add(
            StatusSubscriber(
                org_id=1,
                channel="webhook",
                endpoint=endpoint,
                unsubscribe_token=uuid.uuid4().hex,
            )
        )
        await db.commit()


async def _plan(now: datetime | None = None, **kwargs) -> int:
    """Run the planner in its own session, exactly like the worker does."""
    async with AsyncSessionLocal() as db:
        return await worker.plan_maintenance_notices(db, now=now, **kwargs)


async def _send(now: datetime | None = None, **kwargs) -> int:
    async with AsyncSessionLocal() as db:
        return await worker.send_due_maintenance_notices(db, now=now, **kwargs)


async def _notices(window_id: int | None = None) -> list[dict]:
    """Notice rows (detached), soonest-scheduled first."""
    async with AsyncSessionLocal() as db:
        stmt = select(MaintenanceNotice)
        if window_id is not None:
            stmt = stmt.where(MaintenanceNotice.window_id == window_id)
        rows = (
            await db.scalars(
                stmt.order_by(MaintenanceNotice.scheduled_for, MaintenanceNotice.id)
            )
        ).all()
    return [
        {
            "id": r.id,
            "org_id": r.org_id,
            "window_id": r.window_id,
            "kind": r.kind,
            "scheduled_for": r.scheduled_for,
            "status": r.status,
            "sent_at": r.sent_at,
            "error_message": r.error_message,
        }
        for r in rows
    ]


async def _insert_notice(window_id: int, scheduled_for: datetime) -> int:
    """A pending notice row, as the planner would have created it."""
    async with AsyncSessionLocal() as db:
        notice = MaintenanceNotice(
            org_id=1, window_id=window_id, kind="started", scheduled_for=scheduled_for
        )
        db.add(notice)
        await db.commit()
        return notice.id


def _naive(value: datetime) -> datetime:
    """SQLite hands back naive UTC datetimes; normalize for comparisons."""
    return value if value.tzinfo is None else value.replace(tzinfo=None)


# --- planning ------------------------------------------------------------------


async def test_plan_inserts_three_kinds(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    async with AsyncSessionLocal() as db:
        window = MaintenanceWindow(
            org_id=1,
            title="Planned Work",
            starts_at=start,
            ends_at=start + timedelta(hours=2),
            recurrence="none",
            notify_subscribers=True,
        )
        db.add(window)
        await db.commit()
        window_id = window.id

    assert await _plan(now, horizon_days=7) == 3
    rows = await _notices(window_id)
    by_kind = {r["kind"]: r for r in rows}
    assert set(by_kind) == {"reminder_24h", "starting_1h", "started"}
    assert by_kind["reminder_24h"]["scheduled_for"] == _naive(start) - timedelta(hours=24)
    assert by_kind["starting_1h"]["scheduled_for"] == _naive(start) - timedelta(hours=1)
    assert by_kind["started"]["scheduled_for"] == _naive(start)
    assert all(r["status"] == "pending" for r in rows)
    assert all(r["sent_at"] is None and r["error_message"] is None for r in rows)
    assert all(r["org_id"] == 1 for r in rows)


async def test_plan_is_idempotent(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    async with AsyncSessionLocal() as db:
        window = MaintenanceWindow(
            org_id=1,
            title="Planned Work",
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            recurrence="none",
            notify_subscribers=True,
        )
        db.add(window)
        await db.commit()
        window_id = window.id

    assert await _plan(now) == 3
    # The (window_id, kind) existence check keeps the second run a no-op.
    assert await _plan(now) == 0
    assert await _plan(now + timedelta(hours=1)) == 0
    assert len(await _notices(window_id)) == 3


async def test_plan_only_notify_subscribers_windows(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    async with AsyncSessionLocal() as db:
        opted_in = MaintenanceWindow(
            org_id=1,
            title="Opted In",
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            recurrence="none",
            notify_subscribers=True,
        )
        opted_out = MaintenanceWindow(
            org_id=1,
            title="Opted Out",
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            recurrence="none",
        )
        db.add_all([opted_in, opted_out])
        await db.commit()
        in_id, out_id = opted_in.id, opted_out.id

    assert await _plan(now) == 3
    assert len(await _notices(in_id)) == 3
    assert await _notices(out_id) == []


async def test_plan_skips_past_kinds(auth_client):
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        soon = MaintenanceWindow(
            org_id=1,
            title="Starting Soon",
            starts_at=now + timedelta(minutes=30),
            ends_at=now + timedelta(minutes=90),
            recurrence="none",
            notify_subscribers=True,
        )
        stale = MaintenanceWindow(
            org_id=1,
            title="Already Started",
            starts_at=now - timedelta(days=2),
            ends_at=now - timedelta(days=1),
            recurrence="none",
            notify_subscribers=True,
        )
        db.add_all([soon, stale])
        await db.commit()
        soon_id, stale_id = soon.id, stale.id

    # The 24 h / 1 h reminders are more than the 5-minute grace in the past;
    # only the "started" notice is still worth planning. The window that
    # started two days ago produces nothing at all.
    assert await _plan(now) == 1
    assert [r["kind"] for r in await _notices(soon_id)] == ["started"]
    assert await _notices(stale_id) == []


async def test_plan_respects_horizon(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=10)
    async with AsyncSessionLocal() as db:
        window = MaintenanceWindow(
            org_id=1,
            title="Far Off",
            starts_at=start,
            ends_at=start + timedelta(hours=1),
            recurrence="none",
            notify_subscribers=True,
        )
        db.add(window)
        await db.commit()
        window_id = window.id

    assert await _plan(now, horizon_days=7) == 0
    assert await _notices(window_id) == []
    assert await _plan(now, horizon_days=14) == 3
    assert len(await _notices(window_id)) == 3


# --- sending -------------------------------------------------------------------


async def test_send_marks_sent_on_success(auth_client, monkeypatch):
    now = datetime.now(UTC)
    start = now + timedelta(hours=2)
    window = await _create_window(
        auth_client,
        now,
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=2)).isoformat(),
    )
    await _subscribe(auth_client, "ops@test.io")
    await _insert_notice(window["id"], scheduled_for=now - timedelta(hours=1))

    calls = []

    async def fake_send(to_addrs, subject, body):
        calls.append((to_addrs, subject, body))
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)
    assert await _send(now) == 1

    row = (await _notices(window["id"]))[0]
    assert row["status"] == "sent"
    assert _naive(row["sent_at"]) == _naive(now)
    assert row["error_message"] is None

    assert len(calls) == 1
    to_addrs, subject, body = calls[0]
    assert to_addrs == ["ops@test.io"]
    assert subject == "[PulseGrid] Scheduled maintenance: Patch Tuesday"
    assert "Patch Tuesday" in body
    assert "All monitors" in body
    # Window start/end in both UTC ISO and human-readable form.
    assert start.isoformat() in body
    assert f"{start:%Y-%m-%d %H:%M} UTC" in body
    assert f"{start + timedelta(hours=2):%Y-%m-%d %H:%M} UTC" in body


async def test_send_body_uses_monitor_scope(auth_client, monkeypatch):
    now = datetime.now(UTC)
    monitor = await _create_monitor(auth_client, "DB Cluster")
    start = now + timedelta(hours=1)
    window = await _create_window(
        auth_client,
        now,
        monitor_id=monitor["id"],
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=1)).isoformat(),
    )
    await _subscribe(auth_client, "ops@test.io")
    await _insert_notice(window["id"], scheduled_for=now - timedelta(minutes=5))

    bodies = []

    async def fake_send(to_addrs, subject, body):
        bodies.append(body)
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)
    assert await _send(now) == 1
    assert "Scope: DB Cluster" in bodies[0]
    assert "All monitors" not in bodies[0]


async def test_send_failed_on_exception(auth_client, monkeypatch):
    now = datetime.now(UTC)
    window = await _create_window(auth_client, now)
    await _subscribe(auth_client, "ops@test.io")
    await _insert_notice(window["id"], scheduled_for=now - timedelta(hours=1))

    async def fake_send(to_addrs, subject, body):
        raise RuntimeError("smtp down")

    monkeypatch.setattr(worker, "send_email_alert", fake_send)
    assert await _send(now) == 1

    row = (await _notices(window["id"]))[0]
    assert row["status"] == "failed"
    assert "smtp down" in row["error_message"]
    assert row["sent_at"] is None


async def test_send_failed_on_false_return(auth_client, monkeypatch):
    now = datetime.now(UTC)
    window = await _create_window(auth_client, now)
    await _subscribe(auth_client, "ops@test.io")
    await _insert_notice(window["id"], scheduled_for=now - timedelta(hours=1))

    async def fake_send(to_addrs, subject, body):
        return False

    monkeypatch.setattr(worker, "send_email_alert", fake_send)
    assert await _send(now) == 1

    row = (await _notices(window["id"]))[0]
    assert row["status"] == "failed"
    assert row["error_message"] == "email delivery failed"


async def test_send_skipped_without_subscribers(auth_client, monkeypatch):
    now = datetime.now(UTC)
    window = await _create_window(auth_client, now)
    await _insert_notice(window["id"], scheduled_for=now - timedelta(hours=1))

    calls = []

    async def fake_send(to_addrs, subject, body):
        calls.append(to_addrs)
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)
    assert await _send(now) == 1

    row = (await _notices(window["id"]))[0]
    assert row["status"] == "skipped"
    assert row["sent_at"] is None
    assert row["error_message"] is None
    assert calls == []


async def test_send_one_email_per_subscriber(auth_client, monkeypatch):
    now = datetime.now(UTC)
    window = await _create_window(auth_client, now)
    await _subscribe(auth_client, "b@test.io")
    await _subscribe(auth_client, "a@test.io")
    # Webhook subscribers are not emailed.
    await _add_webhook_subscriber("https://hooks.test.io/x")
    await _insert_notice(window["id"], scheduled_for=now - timedelta(hours=1))

    calls = []

    async def fake_send(to_addrs, subject, body):
        calls.append(to_addrs)
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)
    assert await _send(now) == 1

    # One email per subscriber (sorted, single-address lists), webhook untouched.
    assert calls == [["a@test.io"], ["b@test.io"]]
    assert (await _notices(window["id"]))[0]["status"] == "sent"


async def test_send_skipped_when_window_gone(auth_client, monkeypatch):
    now = datetime.now(UTC)
    await _subscribe(auth_client, "ops@test.io")
    # A notice whose window was deleted after planning (SQLite does not
    # enforce the FK cascade in tests): nothing left to announce.
    await _insert_notice(999999, scheduled_for=now - timedelta(hours=1))

    calls = []

    async def fake_send(to_addrs, subject, body):
        calls.append(to_addrs)
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)
    assert await _send(now) == 1

    row = (await _notices(999999))[0]
    assert row["status"] == "skipped"
    assert calls == []


# --- authenticated notices endpoint ----------------------------------------------


async def test_notices_endpoint_lists_and_orders(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    window = await _create_window(
        auth_client,
        now,
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=2)).isoformat(),
        notify_subscribers=True,
    )
    resp = await auth_client.get(NOTICES_URL)
    assert resp.status_code == 200, resp.text
    rows = resp.json()
    # Newest schedule first.
    assert [r["kind"] for r in rows] == ["started", "starting_1h", "reminder_24h"]
    assert all(r["window_id"] == window["id"] for r in rows)
    assert all(r["org_id"] == 1 for r in rows)
    assert all(r["status"] == "pending" for r in rows)
    assert all(r["sent_at"] is None and r["error_message"] is None for r in rows)
    assert set(rows[0]) == {
        "id",
        "org_id",
        "window_id",
        "kind",
        "scheduled_for",
        "status",
        "sent_at",
        "error_message",
        "created_at",
    }


async def test_notices_endpoint_filters(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    # +2d so all three kinds are still inside the grace window at creation.
    w1 = await _create_window(
        auth_client,
        now,
        title="One",
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=1)).isoformat(),
        notify_subscribers=True,
    )
    await _create_window(
        auth_client,
        now,
        title="Two",
        starts_at=(start + timedelta(hours=3)).isoformat(),
        ends_at=(start + timedelta(hours=4)).isoformat(),
        notify_subscribers=True,
    )

    resp = await auth_client.get(NOTICES_URL, params={"window_id": w1["id"]})
    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == 3
    assert all(r["window_id"] == w1["id"] for r in resp.json())

    resp = await auth_client.get(NOTICES_URL, params={"status": "pending"})
    assert len(resp.json()) == 6
    resp = await auth_client.get(NOTICES_URL, params={"status": "sent"})
    assert resp.json() == []

    resp = await auth_client.get(NOTICES_URL, params={"limit": 2})
    assert len(resp.json()) == 2
    assert (await auth_client.get(NOTICES_URL, params={"limit": 0})).status_code == 422


async def test_notices_endpoint_org_scoped(auth_client):
    now = datetime.now(UTC)
    await _create_window(auth_client, now, notify_subscribers=True)

    other = await _register_extra_client("other@test.io", "Other Org")
    resp = await other.get(NOTICES_URL)
    assert resp.status_code == 200, resp.text
    assert resp.json() == []

    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    assert (await anon.get(NOTICES_URL)).status_code == 401


async def test_notices_endpoint_readable_by_member(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    await _create_window(
        auth_client,
        now,
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=1)).isoformat(),
        notify_subscribers=True,
    )
    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "teammate@test.io", "role": "member"}
    )
    assert invite.status_code == 201, invite.text

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as teammate:
        accept = await teammate.post(
            "/api/v1/auth/accept-invite",
            json={
                "token": invite.json()["token"],
                "password": "teammatepass1",
                "name": "Teammate T",
            },
        )
        assert accept.status_code == 200, accept.text
        teammate.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"

        # Members (readers) can list the notices…
        resp = await teammate.get(NOTICES_URL)
        assert resp.status_code == 200, resp.text
        assert len(resp.json()) == 3
        # …but cannot create windows (mutations stay writer-only).
        resp = await teammate.post(
            "/api/v1/maintenance-windows",
            json={
                "title": "Nope",
                "starts_at": (now + timedelta(hours=1)).isoformat(),
                "ends_at": (now + timedelta(hours=2)).isoformat(),
            },
        )
        assert resp.status_code == 403


# --- public endpoints --------------------------------------------------------------


async def test_public_maintenance_endpoint(auth_client):
    now = datetime.now(UTC)
    monitor = await _create_monitor(auth_client, "DB Cluster")
    await _create_window(
        auth_client,
        now,
        title="Public Soon",
        starts_at=(now + timedelta(days=3)).isoformat(),
        ends_at=(now + timedelta(days=3, hours=2)).isoformat(),
        monitor_id=monitor["id"],
    )
    await _create_window(
        auth_client,
        now,
        title="Private Soon",
        starts_at=(now + timedelta(days=3)).isoformat(),
        ends_at=(now + timedelta(days=3, hours=2)).isoformat(),
        is_public=False,
    )
    await _create_window(
        auth_client,
        now,
        title="Active Now",
        starts_at=(now - timedelta(hours=1)).isoformat(),
        ends_at=(now + timedelta(hours=2)).isoformat(),
    )
    await _create_window(
        auth_client,
        now,
        title="Long Ago",
        starts_at=(now - timedelta(days=5)).isoformat(),
        ends_at=(now - timedelta(days=4)).isoformat(),
    )
    await _create_window(
        auth_client,
        now,
        title="Far Future",
        starts_at=(now + timedelta(days=45)).isoformat(),
        ends_at=(now + timedelta(days=45, hours=1)).isoformat(),
    )

    resp = await auth_client.get(MAINTENANCE_URL, params={"days": 30})
    assert resp.status_code == 200, resp.text
    rows = resp.json()
    # Soonest first; active windows are included, ended/private/far ones are not.
    assert [r["title"] for r in rows] == ["Active Now", "Public Soon"]
    soon = rows[1]
    assert set(soon) == {
        "id",
        "title",
        "starts_at",
        "ends_at",
        "monitor_name",
        "is_recurring",
    }
    assert soon["monitor_name"] == "DB Cluster"
    assert soon["is_recurring"] is False
    assert rows[0]["monitor_name"] is None

    # The default horizon is 30 days.
    resp = await auth_client.get(MAINTENANCE_URL)
    assert [r["title"] for r in resp.json()] == ["Active Now", "Public Soon"]

    # A wider horizon picks up the far window.
    resp = await auth_client.get(MAINTENANCE_URL, params={"days": 60})
    assert [r["title"] for r in resp.json()] == ["Active Now", "Public Soon", "Far Future"]


async def test_public_maintenance_days_bounds(auth_client):
    assert (await auth_client.get(MAINTENANCE_URL, params={"days": 0})).status_code == 422
    assert (await auth_client.get(MAINTENANCE_URL, params={"days": 91})).status_code == 422
    assert (await auth_client.get(MAINTENANCE_URL, params={"days": 90})).status_code == 200
    assert (
        await auth_client.get("/api/v1/public/status/no-such-org/maintenance")
    ).status_code == 404


async def test_public_maintenance_org_isolated(auth_client):
    now = datetime.now(UTC)
    starts = (now + timedelta(days=2)).isoformat()
    ends = (now + timedelta(days=2, hours=1)).isoformat()
    await _create_window(auth_client, now, title="Ours", starts_at=starts, ends_at=ends)

    other = await _register_extra_client("other2@test.io", "Second Org")
    their_slug = (await other.get("/api/v1/orgs/current")).json()["slug"]
    await _create_window(other, now, title="Theirs", starts_at=starts, ends_at=ends)

    resp = await auth_client.get(MAINTENANCE_URL, params={"days": 30})
    assert [r["title"] for r in resp.json()] == ["Ours"]
    resp = await other.get(
        f"/api/v1/public/status/{their_slug}/maintenance", params={"days": 30}
    )
    assert resp.status_code == 200, resp.text
    assert [r["title"] for r in resp.json()] == ["Theirs"]


async def test_public_maintenance_is_recurring_flag(auth_client):
    now = datetime.now(UTC)
    await _create_window(
        auth_client,
        now,
        title="Daily Job",
        recurrence="daily",
        starts_at=(now + timedelta(days=3)).isoformat(),
        ends_at=(now + timedelta(days=3, hours=1)).isoformat(),
    )
    resp = await auth_client.get(MAINTENANCE_URL, params={"days": 30})
    rows = resp.json()
    # The template plus its materialized occurrences inside the horizon.
    assert len(rows) > 2
    assert all(r["is_recurring"] is True for r in rows)
    assert all(r["title"] == "Daily Job" for r in rows)


async def test_status_page_upcoming_maintenance(auth_client):
    now = datetime.now(UTC)
    await _create_window(
        auth_client,
        now,
        title="Soon",
        starts_at=(now + timedelta(days=3)).isoformat(),
        ends_at=(now + timedelta(days=3, hours=1)).isoformat(),
    )
    await _create_window(
        auth_client,
        now,
        title="Hidden",
        is_public=False,
        starts_at=(now + timedelta(days=3)).isoformat(),
        ends_at=(now + timedelta(days=3, hours=1)).isoformat(),
    )
    await _create_window(
        auth_client,
        now,
        title="Beyond",
        starts_at=(now + timedelta(days=20)).isoformat(),
        ends_at=(now + timedelta(days=20, hours=1)).isoformat(),
    )
    await _create_window(
        auth_client,
        now,
        title="Running",
        starts_at=(now - timedelta(hours=1)).isoformat(),
        ends_at=(now + timedelta(hours=1)).isoformat(),
    )

    resp = await auth_client.get(STATUS_PAGE_URL)
    assert resp.status_code == 200, resp.text
    rows = resp.json()["upcoming_maintenance"]
    # 14-day horizon; private windows excluded; active included.
    assert [r["title"] for r in rows] == ["Running", "Soon"]
    assert set(rows[1]) == {
        "id",
        "title",
        "starts_at",
        "ends_at",
        "monitor_name",
        "is_recurring",
    }
    assert rows[1]["monitor_name"] is None
    assert rows[1]["is_recurring"] is False


# --- flags & series lifecycle --------------------------------------------------------


async def test_window_flags_roundtrip(auth_client):
    now = datetime.now(UTC)
    # Defaults: public on, subscriber notices off.
    plain = await _create_window(auth_client, now)
    assert plain["is_public"] is True
    assert plain["notify_subscribers"] is False

    quiet = await _create_window(
        auth_client, now, title="Quiet", is_public=False, notify_subscribers=True
    )
    assert quiet["is_public"] is False
    assert quiet["notify_subscribers"] is True

    # PATCH flips one flag without touching the schedule (no replan involved).
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{quiet['id']}", json={"is_public": True}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["is_public"] is True
    assert resp.json()["notify_subscribers"] is True
    listed = (await auth_client.get("/api/v1/maintenance-windows")).json()
    by_id = {row["id"]: row for row in listed}
    assert by_id[quiet["id"]]["is_public"] is True


async def test_create_plans_notices_immediately(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    window = await _create_window(
        auth_client,
        now,
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=1)).isoformat(),
        notify_subscribers=True,
    )
    # Creation plans the notices right away — no worker cycle needed.
    rows = await _notices(window["id"])
    assert {r["kind"] for r in rows} == {"reminder_24h", "starting_1h", "started"}
    assert all(r["status"] == "pending" for r in rows)

    # A window that did not opt in gets nothing.
    quiet = await _create_window(auth_client, now, title="Quiet")
    assert await _notices(quiet["id"]) == []


async def test_patch_reschedule_replans_notices(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    window = await _create_window(
        auth_client,
        now,
        title="Move Me",
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=1)).isoformat(),
        notify_subscribers=True,
    )
    before = {r["kind"]: r["scheduled_for"] for r in await _notices(window["id"])}
    assert len(before) == 3

    new_start = now + timedelta(days=5)
    resp = await auth_client.patch(
        f"/api/v1/maintenance-windows/{window['id']}",
        json={
            "starts_at": new_start.isoformat(),
            "ends_at": (new_start + timedelta(hours=1)).isoformat(),
        },
    )
    assert resp.status_code == 200, resp.text

    # The rows scheduled against the old start are gone; the planner
    # re-created them from the new schedule.
    after = {r["kind"]: r["scheduled_for"] for r in await _notices(window["id"])}
    assert after == {
        "reminder_24h": _naive(new_start) - timedelta(hours=24),
        "starting_1h": _naive(new_start) - timedelta(hours=1),
        "started": _naive(new_start),
    }
    assert after["started"] != before["started"]


async def test_delete_series_removes_notices(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    window = await _create_window(
        auth_client,
        now,
        title="Daily Notify",
        recurrence="daily",
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=1)).isoformat(),
        notify_subscribers=True,
    )
    assert len(await _notices()) > 0
    resp = await auth_client.delete(f"/api/v1/maintenance-windows/{window['id']}")
    assert resp.status_code == 204, resp.text
    # The whole series went — template and occurrences alike.
    assert await _notices() == []


async def test_private_series_stays_off_public_status(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    await _create_window(
        auth_client,
        now,
        title="Private Daily",
        recurrence="daily",
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=1)).isoformat(),
        is_public=False,
    )
    # Materialized occurrences inherit is_public=False — nothing leaks.
    resp = await auth_client.get(MAINTENANCE_URL, params={"days": 90})
    assert resp.json() == []


async def test_notify_series_plans_notices_for_occurrences(auth_client):
    now = datetime.now(UTC)
    start = now + timedelta(days=2)
    window = await _create_window(
        auth_client,
        now,
        title="Daily Notify",
        recurrence="daily",
        starts_at=start.isoformat(),
        ends_at=(start + timedelta(hours=1)).isoformat(),
        notify_subscribers=True,
    )
    async with AsyncSessionLocal() as db:
        occ_ids = set(
            (
                await db.scalars(
                    select(MaintenanceWindow.id).where(
                        MaintenanceWindow.parent_id == window["id"]
                    )
                )
            ).all()
        )

    rows = await _notices()
    planned_windows = {r["window_id"] for r in rows}
    # The template plus every occurrence starting within the 7-day planning
    # horizon (+3d .. +7d for a template starting at +2d) — three kinds each.
    assert len(rows) == 18
    assert window["id"] in planned_windows
    assert len(planned_windows) == 6
    assert planned_windows - {window["id"]} <= occ_ids
