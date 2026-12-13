"""V13.3 maintenance calendar & public ICS feed: the authenticated
``/maintenance-windows/calendar`` endpoint (range validation, current-month
defaults, one-off and recurring occurrences — materialized *and* virtual —
deduped and enriched with monitor names, lifecycle statuses, org isolation,
range-overlap filtering) plus the RFC 5545 renderer and the public
``text/calendar`` endpoint (headers, public-only filter, stable UIDs,
lookback/lookahead window)."""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.maintenance import IcsEvent, to_ics
from app.main import app
from app.models import MaintenanceWindow, Organization

CALENDAR_URL = "/api/v1/maintenance-windows/calendar"
ICS_URL = "/api/v1/public/status/test-org/maintenance.ics"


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


async def _org_id(slug: str = "test-org") -> int:
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(select(Organization.id).where(Organization.slug == slug))
    assert org_id is not None
    return org_id


async def _insert_template_directly(
    org_id: int, starts_at: datetime, *, recurrence: str = "daily", interval: int = 1
) -> int:
    """A recurring template row straight into the DB — *without* the API's
    materialization step, so only virtual expansion can surface it."""
    async with AsyncSessionLocal() as db:
        window = MaintenanceWindow(
            org_id=org_id,
            title="Nightly rebuild",
            starts_at=starts_at,
            ends_at=starts_at + timedelta(hours=2),
            recurrence=recurrence,
            recurrence_interval=interval,
        )
        db.add(window)
        await db.commit()
        return window.id


def _parse(value: str) -> datetime:
    """API timestamps (``...Z`` or ``...+00:00``) -> aware UTC datetime."""
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# --- calendar: range validation & defaults --------------------------------------


async def test_calendar_range_validation(auth_client):
    now = datetime.now(UTC)
    # end == start, and end before start, are both invalid.
    for end in (now, now - timedelta(hours=1)):
        resp = await auth_client.get(
            CALENDAR_URL, params={"start": now.isoformat(), "end": end.isoformat()}
        )
        assert resp.status_code == 422, resp.text
    # More than 366 days is rejected; exactly 366 is fine.
    resp = await auth_client.get(
        CALENDAR_URL,
        params={"start": now.isoformat(), "end": (now + timedelta(days=367)).isoformat()},
    )
    assert resp.status_code == 422
    resp = await auth_client.get(
        CALENDAR_URL,
        params={"start": now.isoformat(), "end": (now + timedelta(days=366)).isoformat()},
    )
    assert resp.status_code == 200, resp.text


async def test_calendar_defaults_to_current_month(auth_client):
    now = datetime.now(UTC)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    next_month = (
        month_start.replace(year=month_start.year + 1, month=1)
        if month_start.month == 12
        else month_start.replace(month=month_start.month + 1)
    )
    mid_month = month_start + timedelta(days=14)
    await _create_window(
        auth_client,
        now,
        title="Mid month",
        starts_at=mid_month.isoformat(),
        ends_at=(mid_month + timedelta(hours=2)).isoformat(),
    )
    await _create_window(
        auth_client,
        now,
        title="Next month",
        starts_at=(next_month + timedelta(hours=1)).isoformat(),
        ends_at=(next_month + timedelta(hours=3)).isoformat(),
    )
    resp = await auth_client.get(CALENDAR_URL)
    assert resp.status_code == 200, resp.text
    titles = {event["title"] for event in resp.json()}
    # The default range is the current calendar month — inside it or
    # outside it, whichever side of the boundary the window falls on.
    assert "Mid month" in titles
    assert "Next month" not in titles


async def test_calendar_overlap_bounds(auth_client):
    now = datetime.now(UTC)
    range_start = now + timedelta(hours=10)
    range_end = now + timedelta(days=1)
    # Straddles the start of the range (begins before, ends inside).
    await _create_window(
        auth_client,
        now,
        title="Straddles start",
        starts_at=(range_start - timedelta(hours=2)).isoformat(),
        ends_at=(range_start + timedelta(hours=1)).isoformat(),
    )
    # Straddles the end of the range (begins inside, ends after).
    await _create_window(
        auth_client,
        now,
        title="Straddles end",
        starts_at=(range_end - timedelta(hours=1)).isoformat(),
        ends_at=(range_end + timedelta(hours=2)).isoformat(),
    )
    # Entirely before / after the range.
    await _create_window(
        auth_client,
        now,
        title="Before",
        starts_at=(range_start - timedelta(hours=5)).isoformat(),
        ends_at=(range_start - timedelta(hours=3)).isoformat(),
    )
    await _create_window(
        auth_client,
        now,
        title="After",
        starts_at=(range_end + timedelta(hours=1)).isoformat(),
        ends_at=(range_end + timedelta(hours=3)).isoformat(),
    )
    resp = await auth_client.get(
        CALENDAR_URL,
        params={"start": range_start.isoformat(), "end": range_end.isoformat()},
    )
    assert resp.status_code == 200, resp.text
    assert {event["title"] for event in resp.json()} == {"Straddles start", "Straddles end"}


# --- calendar: occurrences --------------------------------------------------------


async def test_calendar_one_off_event_fields(auth_client):
    monitor = await _create_monitor(auth_client, name="API Gateway")
    now = datetime.now(UTC)
    starts = now + timedelta(hours=5)
    await _create_window(
        auth_client,
        now,
        title="Switch upgrade",
        monitor_id=monitor["id"],
        starts_at=starts.isoformat(),
        ends_at=(starts + timedelta(hours=2)).isoformat(),
    )
    await _create_window(auth_client, now, title="Org-wide drill")
    resp = await auth_client.get(
        CALENDAR_URL,
        params={"start": now.isoformat(), "end": (now + timedelta(days=1)).isoformat()},
    )
    assert resp.status_code == 200, resp.text
    events = {event["title"]: event for event in resp.json()}
    scoped = events["Switch upgrade"]
    assert scoped["monitor_id"] == monitor["id"]
    assert scoped["monitor_name"] == "API Gateway"
    assert scoped["is_recurring"] is False
    assert _parse(scoped["occurrence_start"]) == starts
    assert _parse(scoped["starts_at"]) == starts
    assert _parse(scoped["ends_at"]) == starts + timedelta(hours=2)
    assert scoped["status"] == "upcoming"
    wide = events["Org-wide drill"]
    assert wide["monitor_id"] is None
    assert wide["monitor_name"] is None


async def test_calendar_event_statuses(auth_client):
    now = datetime.now(UTC)
    await _create_window(
        auth_client,
        now,
        title="Ended",
        starts_at=(now - timedelta(hours=3)).isoformat(),
        ends_at=(now - timedelta(hours=1)).isoformat(),
    )
    await _create_window(
        auth_client,
        now,
        title="Active",
        starts_at=(now - timedelta(hours=1)).isoformat(),
        ends_at=(now + timedelta(hours=1)).isoformat(),
    )
    await _create_window(
        auth_client,
        now,
        title="Upcoming",
        starts_at=(now + timedelta(hours=2)).isoformat(),
        ends_at=(now + timedelta(hours=4)).isoformat(),
    )
    resp = await auth_client.get(
        CALENDAR_URL,
        params={
            "start": (now - timedelta(hours=4)).isoformat(),
            "end": (now + timedelta(days=1)).isoformat(),
        },
    )
    assert resp.status_code == 200, resp.text
    by_title = {event["title"]: event["status"] for event in resp.json()}
    assert by_title == {"Ended": "ended", "Active": "active", "Upcoming": "upcoming"}


async def test_calendar_recurring_expansion_deduped(auth_client):
    """A weekly template created through the API is materialized right away;
    the calendar must merge the materialized children with its virtual
    expansion so every occurrence appears exactly once."""
    now = datetime.now(UTC)
    # Anchor the template on the next Monday 02:00 UTC so every occurrence
    # (the template row included) lands on a Monday or Wednesday.
    days_ahead = (7 - now.weekday()) % 7
    template_start = (now + timedelta(days=days_ahead)).replace(
        hour=2, minute=0, second=0, microsecond=0
    )
    if template_start <= now:
        template_start += timedelta(days=7)
    window = await _create_window(
        auth_client,
        now,
        title="Weekly patching",
        starts_at=template_start.isoformat(),
        ends_at=(template_start + timedelta(hours=2)).isoformat(),
        recurrence="weekly",
        recurrence_days="mon,wed",
    )
    end = template_start + timedelta(days=21)
    resp = await auth_client.get(
        CALENDAR_URL, params={"start": now.isoformat(), "end": end.isoformat()}
    )
    assert resp.status_code == 200, resp.text
    events = resp.json()
    # Template + Mon/Wed occurrences through +21d (inclusive), each once.
    expected = {
        template_start + timedelta(days=offset)
        for offset in (0, 2, 7, 9, 14, 16, 21)
    }
    starts = [_parse(event["occurrence_start"]) for event in events]
    assert len(events) == 7
    assert set(starts) == expected
    assert starts == sorted(starts)  # chronological
    assert all(event["is_recurring"] for event in events)
    assert all(event["id"] == window["id"] for event in events)
    assert all(start.weekday() in (0, 2) for start in starts)  # Mon or Wed


async def test_calendar_virtual_expansion_without_materialization(auth_client):
    """Templates the worker has not materialized yet still expand — the
    endpoint computes virtual occurrences on the fly."""
    org_id = await _org_id()
    now = datetime.now(UTC)
    template_start = now + timedelta(days=2)
    template_id = await _insert_template_directly(org_id, template_start)
    resp = await auth_client.get(
        CALENDAR_URL,
        params={"start": now.isoformat(), "end": (now + timedelta(days=5)).isoformat()},
    )
    assert resp.status_code == 200, resp.text
    events = resp.json()
    # Template (now+2d) plus virtual daily occurrences on the three following
    # days — no child rows exist in the database at all.
    assert len(events) == 4
    assert {_parse(event["occurrence_start"]) for event in events} == {
        template_start + timedelta(days=offset) for offset in (0, 1, 2, 3)
    }
    assert all(event["is_recurring"] for event in events)
    async with AsyncSessionLocal() as db:
        children = (
            await db.scalars(
                select(MaintenanceWindow).where(
                    MaintenanceWindow.parent_id == template_id
                )
            )
        ).all()
    assert children == []


async def test_calendar_anchors_expansion_at_range_for_ancient_series(auth_client):
    """Issue #160: the calendar's 500-occurrence expansion cap used to
    count from the template's start, so a daily series older than the cap
    vanished from the calendar view — the virtual expansion returned only
    its first 500 (past) occurrences, all outside any recent range.
    Anchored at the requested range, an ancient series still shows its
    occurrences inside the range."""
    org_id = await _org_id()
    now = datetime.now(UTC)
    template_start = now - timedelta(days=600)
    await _insert_template_directly(org_id, template_start)
    range_start = now + timedelta(days=100)
    range_end = now + timedelta(days=130)
    resp = await auth_client.get(
        CALENDAR_URL,
        params={"start": range_start.isoformat(), "end": range_end.isoformat()},
    )
    assert resp.status_code == 200, resp.text
    events = resp.json()
    # Daily occurrences now+100d .. now+130d — past the template's first
    # 500 lifetime occurrences (which ended at now-100d).
    assert len(events) == 31
    assert {_parse(event["occurrence_start"]) for event in events} == {
        template_start + timedelta(days=d) for d in range(700, 731)
    }
    assert all(event["title"] == "Nightly rebuild" for event in events)


async def test_calendar_org_isolation(auth_client):
    other = await _register_extra_client("other-calendar@test.io", "Other Org")
    now = datetime.now(UTC)
    await _create_window(
        other,
        now,
        title="Secret drill",
        starts_at=(now + timedelta(hours=2)).isoformat(),
        ends_at=(now + timedelta(hours=4)).isoformat(),
    )
    resp = await auth_client.get(
        CALENDAR_URL,
        params={"start": now.isoformat(), "end": (now + timedelta(days=1)).isoformat()},
    )
    assert resp.status_code == 200, resp.text
    assert all(event["title"] != "Secret drill" for event in resp.json())
    # The other org sees its own window.
    resp = await other.get(
        CALENDAR_URL,
        params={"start": now.isoformat(), "end": (now + timedelta(days=1)).isoformat()},
    )
    assert resp.status_code == 200, resp.text
    assert [event["title"] for event in resp.json()] == ["Secret drill"]


# --- ICS renderer (pure functions) --------------------------------------------------


def _ics_event(**overrides) -> IcsEvent:
    base = {
        "uid": "pulsegrid-1-1-20260301T100000Z@pulsegrid",
        "dtstart": datetime(2026, 3, 1, 10, 0, tzinfo=UTC),
        "dtend": datetime(2026, 3, 1, 12, 0, tzinfo=UTC),
        "summary": "Maintenance",
        "description": "Scope: all monitors.",
    }
    base.update(overrides)
    return IcsEvent(**base)


def test_to_ics_structure():
    body = to_ics([_ics_event()], "Acme", dtstamp=datetime(2026, 1, 1, tzinfo=UTC))
    lines = body.split("\r\n")
    assert lines[0] == "BEGIN:VCALENDAR"
    assert "VERSION:2.0" in lines
    assert "PRODID:-//PulseGrid//Maintenance//EN" in lines
    assert "CALSCALE:GREGORIAN" in lines
    assert "X-WR-CALNAME:Acme maintenance" in lines
    assert "UID:pulsegrid-1-1-20260301T100000Z@pulsegrid" in lines
    assert "DTSTAMP:20260101T000000Z" in lines
    assert "DTSTART:20260301T100000Z" in lines
    assert "DTEND:20260301T120000Z" in lines
    assert "SUMMARY:Maintenance" in lines
    assert "STATUS:CONFIRMED" in lines
    assert body.count("BEGIN:VEVENT") == 1
    assert body.count("END:VEVENT") == 1
    assert lines[-2] == "END:VCALENDAR"
    # Event count scales with the input; an empty feed is still a valid calendar.
    assert to_ics([_ics_event(uid="a"), _ics_event(uid="b")], "Acme").count(
        "BEGIN:VEVENT"
    ) == 2
    assert to_ics([], "Acme").count("BEGIN:VEVENT") == 0


def test_to_ics_naive_datetimes_are_utc():
    body = to_ics(
        [
            _ics_event(
                dtstart=datetime(2026, 3, 1, 10, 0),
                dtend=datetime(2026, 3, 1, 12, 0),
            )
        ],
        "Acme",
    )
    assert "DTSTART:20260301T100000Z" in body
    assert "DTEND:20260301T120000Z" in body


def test_to_ics_escaping():
    body = to_ics(
        [
            _ics_event(
                summary='DB, "migration"; v2\\nightly\nplan',
                description="line1\r\nline2",
            )
        ],
        "Acme",
    )
    # Raw newlines only ever appear as line endings — never inside a value.
    for line in body.split("\r\n"):
        assert "\n" not in line and "\r" not in line
    # Backslash, comma, semicolon and newlines are escaped; quotes are not.
    assert r'DB\, "migration"\; v2\\nightly\nplan' in body
    assert r"line1\nline2" in body


def test_to_ics_crlf_line_endings():
    body = to_ics([_ics_event(summary="x" * 200)], "Acme")
    assert body.endswith("\r\n")
    assert body.count("\n") == body.count("\r\n")
    assert "\r\r" not in body


def test_to_ics_folding():
    long_summary = "word " * 60  # 299 chars — far beyond the 75-octet limit
    body = to_ics([_ics_event(summary=long_summary.rstrip())], "Acme")
    for line in body.split("\r\n"):
        assert len(line.encode("utf-8")) <= 75, line
    # Unfolding (drop CRLF + the single fold space) restores the original line.
    unfolded = body.replace("\r\n ", "")
    assert f"SUMMARY:{long_summary.rstrip()}" in unfolded


# --- public ICS endpoint ---------------------------------------------------------------


async def test_ics_endpoint_headers_and_shape(auth_client, client):
    now = datetime.now(UTC)
    await _create_window(
        auth_client,
        now,
        title="Firmware upgrade",
        starts_at=(now + timedelta(days=1)).isoformat(),
        ends_at=(now + timedelta(days=1, hours=2)).isoformat(),
    )
    # Public — the unauthenticated client gets the feed.
    resp = await client.get(ICS_URL)
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/calendar")
    assert (
        resp.headers["content-disposition"]
        == 'attachment; filename="pulsegrid-maintenance.ics"'
    )
    body = resp.text
    assert body.startswith("BEGIN:VCALENDAR\r\n")
    assert "VERSION:2.0" in body
    assert "PRODID:-//PulseGrid//Maintenance//EN" in body
    assert "X-WR-CALNAME:Test Org maintenance" in body
    assert "Firmware upgrade" in body
    assert body.endswith("END:VCALENDAR\r\n")


async def test_ics_public_only(auth_client, client):
    now = datetime.now(UTC)
    await _create_window(
        auth_client,
        now,
        title="Public window",
        starts_at=(now + timedelta(days=1)).isoformat(),
        ends_at=(now + timedelta(days=1, hours=2)).isoformat(),
    )
    await _create_window(
        auth_client,
        now,
        title="Private window",
        is_public=False,
        starts_at=(now + timedelta(days=2)).isoformat(),
        ends_at=(now + timedelta(days=2, hours=2)).isoformat(),
    )
    resp = await client.get(ICS_URL)
    assert resp.status_code == 200, resp.text
    assert "Public window" in resp.text
    assert "Private window" not in resp.text


async def test_ics_unknown_slug(client):
    resp = await client.get("/api/v1/public/status/no-such-org/maintenance.ics")
    assert resp.status_code == 404


async def test_ics_uid_stable_across_calls(auth_client, client):
    now = datetime.now(UTC)
    window = await _create_window(
        auth_client,
        now,
        title="Stable UID",
        starts_at=(now + timedelta(days=2)).isoformat(),
        ends_at=(now + timedelta(days=2, hours=2)).isoformat(),
    )
    first = (await client.get(ICS_URL)).text
    second = (await client.get(ICS_URL)).text

    def uids(body: str) -> list[str]:
        return [line for line in body.split("\r\n") if line.startswith("UID:")]

    assert len(uids(first)) == 1
    assert uids(first) == uids(second)
    assert uids(first)[0].endswith("@pulsegrid")
    assert f"-{window['id']}-" in uids(first)[0]


async def test_ics_lookback_and_lookahead(auth_client, client):
    now = datetime.now(UTC)
    # Ended 45 days ago — outside the 30-day lookback.
    await _create_window(
        auth_client,
        now,
        title="Ancient",
        starts_at=(now - timedelta(days=47)).isoformat(),
        ends_at=(now - timedelta(days=45)).isoformat(),
    )
    # Starts in 100 days — inside the 180-day lookahead.
    await _create_window(
        auth_client,
        now,
        title="Near horizon",
        starts_at=(now + timedelta(days=100)).isoformat(),
        ends_at=(now + timedelta(days=100, hours=2)).isoformat(),
    )
    # Starts in 200 days — outside the lookahead.
    await _create_window(
        auth_client,
        now,
        title="Far horizon",
        starts_at=(now + timedelta(days=200)).isoformat(),
        ends_at=(now + timedelta(days=200, hours=2)).isoformat(),
    )
    resp = await client.get(ICS_URL)
    assert resp.status_code == 200, resp.text
    assert "Near horizon" in resp.text
    assert "Ancient" not in resp.text
    assert "Far horizon" not in resp.text
