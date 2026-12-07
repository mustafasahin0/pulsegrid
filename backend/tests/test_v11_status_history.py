"""V11.4 tests: public status history archive & uptime calendar.

Covers:
- Month grouping: incidents bucket into calendar months newest-first, empty
  months omitted, the window filter drops older incidents, months=1 narrows
  the window, and window_start reflects the oldest month
- Private updates excluded: is_public=False timeline notes never leave the
  API; the pretty /status/{slug}/history.json mirror serves the same payload
  with a short cache header
- Calendar math: per-day checks/downs/worst-status and the house uptime
  convention (degraded counts as good), fixed-width window oldest-first
  ending today, window-wide component percent, null when no checks
- Tenant isolation: a second org sees no monitors or incidents from the first
- Unknown slug -> 404 on all three public endpoints (no auth needed)
- Empty org: empty months/components; out-of-range months/days -> 422
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import CheckResult, Incident

BASE = "/api/v1"


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str) -> dict:
    resp = await auth_client.post(
        f"{BASE}/monitors",
        json={"name": name, "url": f"https://{name.lower()}.test.io/health"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id: int, title: str) -> dict:
    resp = await auth_client.post(
        f"{BASE}/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _months_ago(months_back: int) -> datetime:
    """Noon on the 15th, ``months_back`` calendar months before now (UTC)."""
    now = datetime.now(UTC)
    total = now.year * 12 + (now.month - 1) - months_back
    year, month0 = divmod(total, 12)
    return datetime(year, month0 + 1, 15, 12, 0, tzinfo=UTC)


async def _set_incident(incident_id: int, **fields) -> None:
    """Patch incident columns straight in the DB (time-travel helper)."""
    async with AsyncSessionLocal() as session:
        incident = await session.get(Incident, incident_id)
        assert incident is not None
        for key, value in fields.items():
            setattr(incident, key, value)
        await session.commit()


async def _add_checks_on_day(monitor_id: int, day, statuses: list[str]) -> None:
    """Insert check results spread over one minute at midday of ``day``."""
    noon = datetime(day.year, day.month, day.day, 12, 0, tzinfo=UTC)
    async with AsyncSessionLocal() as session:
        for i, status in enumerate(statuses):
            session.add(
                CheckResult(
                    monitor_id=monitor_id,
                    status=status,
                    checked_at=noon + timedelta(seconds=i),
                )
            )
        await session.commit()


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


# --- Month grouping ----------------------------------------------------------------
async def test_history_groups_incidents_by_month(auth_client, client):
    monitor = await _create_monitor(auth_client, "API Gateway")
    await _create_incident(auth_client, monitor["id"], "Current month outage")
    older = await _create_incident(auth_client, monitor["id"], "Two months ago outage")
    stale = await _create_incident(auth_client, monitor["id"], "Five months ago outage")
    await _set_incident(older["id"], started_at=_months_ago(2))
    await _set_incident(stale["id"], started_at=_months_ago(5))

    # Public endpoints need no credentials — drop the auth header.
    client.headers.pop("Authorization", None)

    resp = await client.get(f"{BASE}/public/status/test-org/history")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["org_slug"] == "test-org"
    assert body["months_returned"] == 3
    # Two months in the window have incidents, newest first; the empty month
    # between them is omitted entirely.
    assert [m["month"] for m in body["months"]] == [
        _months_ago(0).strftime("%Y-%m"),
        _months_ago(2).strftime("%Y-%m"),
    ]
    newest, middle = body["months"]
    assert [i["title"] for i in newest["incidents"]] == ["Current month outage"]
    assert [i["title"] for i in middle["incidents"]] == ["Two months ago outage"]
    assert newest["incidents"][0]["monitor_name"] == "API Gateway"
    # window_start is the first day of the oldest month in the window.
    assert body["window_start"] == _months_ago(2).strftime("%Y-%m-01")
    # Incidents older than the window never appear.
    assert "Five months ago outage" not in resp.text
    assert stale["id"] not in [i["id"] for m in body["months"] for i in m["incidents"]]

    # months=1 narrows the window to the current month only.
    resp1 = await client.get(f"{BASE}/public/status/test-org/history", params={"months": 1})
    assert resp1.status_code == 200, resp1.text
    body1 = resp1.json()
    assert body1["months_returned"] == 1
    assert [m["month"] for m in body1["months"]] == [_months_ago(0).strftime("%Y-%m")]
    assert "Two months ago outage" not in resp1.text


# --- Private updates ----------------------------------------------------------------
async def test_private_updates_excluded_and_json_mirror(auth_client, client):
    monitor = await _create_monitor(auth_client, "Web App")
    incident = await _create_incident(auth_client, monitor["id"], "Slow response times")

    resp = await auth_client.post(
        f"{BASE}/incidents/{incident['id']}/updates",
        json={"message": "Public note: rolling back deploy", "is_public": True},
    )
    assert resp.status_code == 201, resp.text
    resp = await auth_client.post(
        f"{BASE}/incidents/{incident['id']}/updates",
        json={"message": "SECRET internal note: db failover in progress", "is_public": False},
    )
    assert resp.status_code == 201, resp.text

    client.headers.pop("Authorization", None)

    resp = await client.get(f"{BASE}/public/status/test-org/history")
    assert resp.status_code == 200, resp.text
    assert "Public note: rolling back deploy" in resp.text
    assert "SECRET internal note" not in resp.text
    body = resp.json()
    updates = body["months"][0]["incidents"][0]["updates"]
    # The API also writes a public "Incident opened..." update on creation.
    messages = [u["message"] for u in updates]
    assert "Public note: rolling back deploy" in messages
    assert not any("SECRET" in m for m in messages)

    # The pretty-URL JSON mirror (nginx-mapped) serves the same payload.
    resp2 = await client.get(f"{BASE}/status/test-org/history.json")
    assert resp2.status_code == 200, resp2.text
    body2 = resp2.json()
    assert body2["months"] == body["months"]
    assert body2["window_start"] == body["window_start"]
    assert body2["org_slug"] == "test-org"
    assert resp2.headers.get("cache-control") == "max-age=60"


# --- Calendar math --------------------------------------------------------------------
async def test_calendar_per_day_math_and_window(auth_client, client):
    monitor = await _create_monitor(auth_client, "API")
    today = datetime.now(UTC).date()
    # degraded counts as good: 2 checks, 0 downs -> 100%, worst "degraded"
    await _add_checks_on_day(monitor["id"], today - timedelta(days=3), ["up", "degraded"])
    # 6 checks, 1 down -> 83.33%, worst "down"
    await _add_checks_on_day(
        monitor["id"],
        today - timedelta(days=2),
        ["up", "up", "up", "up", "down", "degraded"],
    )
    # clean day -> 100%, worst "up"
    await _add_checks_on_day(monitor["id"], today - timedelta(days=1), ["up", "up"])
    # today has no checks -> "none", null percent

    client.headers.pop("Authorization", None)

    resp = await client.get(f"{BASE}/public/status/test-org/calendar")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["days"] == 90
    assert body["window_start"] == str(today - timedelta(days=89))
    assert body["window_end"] == str(today)
    assert len(body["components"]) == 1
    comp = body["components"][0]
    assert comp["name"] == "API"
    # Fixed-width window: oldest first, always exactly `days` entries.
    assert len(comp["days"]) == 90
    assert comp["days"][0]["date"] == str(today - timedelta(days=89))
    assert comp["days"][-1]["date"] == str(today)
    by_date = {d["date"]: d for d in comp["days"]}

    d3 = by_date[str(today - timedelta(days=3))]
    assert (d3["status"], d3["checks"], d3["downs"], d3["uptime_percent"]) == (
        "degraded",
        2,
        0,
        100.0,
    )
    d2 = by_date[str(today - timedelta(days=2))]
    assert (d2["status"], d2["checks"], d2["downs"], d2["uptime_percent"]) == (
        "down",
        6,
        1,
        83.33,
    )
    d1 = by_date[str(today - timedelta(days=1))]
    assert (d1["status"], d1["checks"], d1["downs"], d1["uptime_percent"]) == (
        "up",
        2,
        0,
        100.0,
    )
    d0 = by_date[str(today)]
    assert (d0["status"], d0["checks"], d0["downs"], d0["uptime_percent"]) == (
        "none",
        0,
        0,
        None,
    )
    # Window-wide: 9 good of 10 checks -> 90.0%
    assert comp["uptime_percent"] == 90.0

    # Shorter window still contains the seeded days and shifts its bounds.
    resp7 = await client.get(
        f"{BASE}/public/status/test-org/calendar", params={"days": 7}
    )
    assert resp7.status_code == 200, resp7.text
    body7 = resp7.json()
    assert body7["days"] == 7
    assert body7["window_start"] == str(today - timedelta(days=6))
    assert len(body7["components"][0]["days"]) == 7


# --- Tenant isolation ------------------------------------------------------------------
async def test_calendar_is_tenant_scoped(auth_client, client):
    await _create_monitor(auth_client, "Secret API")
    await _create_monitor(auth_client, "Idle Service")  # never checked
    extra = await _register_extra_client("other-history@test.io", "Other History Org")
    extra.headers.pop("Authorization", None)

    resp = await extra.get(f"{BASE}/public/status/other-history-org/calendar")
    assert resp.status_code == 200, resp.text
    assert resp.json()["components"] == []
    resp = await extra.get(f"{BASE}/public/status/other-history-org/history")
    assert resp.status_code == 200, resp.text
    assert resp.json()["months"] == []

    # The owning org sees both monitors; the unchecked one is all "none".
    resp = await client.get(f"{BASE}/public/status/test-org/calendar")
    assert resp.status_code == 200, resp.text
    comps = {c["name"]: c for c in resp.json()["components"]}
    assert set(comps) == {"Secret API", "Idle Service"}
    idle = comps["Idle Service"]
    assert idle["uptime_percent"] is None
    assert all(d["status"] == "none" and d["uptime_percent"] is None for d in idle["days"])


# --- Unknown slug & validation -------------------------------------------------------------
async def test_unknown_slug_returns_404(client):
    for url in (
        f"{BASE}/public/status/nope/history",
        f"{BASE}/public/status/nope/calendar",
        f"{BASE}/status/nope/history.json",
    ):
        resp = await client.get(url)
        assert resp.status_code == 404, url


async def test_empty_org_and_param_validation(client):
    # Register without keeping the token: all following calls are anonymous.
    resp = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "empty-history@test.io",
            "password": "supersecret1",
            "full_name": "Empty Owner",
            "org_name": "Empty History Org",
        },
    )
    assert resp.status_code == 201, resp.text

    resp = await client.get(f"{BASE}/public/status/empty-history-org/history")
    assert resp.status_code == 200, resp.text
    assert resp.json()["months"] == []
    resp = await client.get(f"{BASE}/public/status/empty-history-org/calendar")
    assert resp.status_code == 200, resp.text
    assert resp.json()["components"] == []

    # Out-of-range windows are rejected before hitting the DB.
    base = f"{BASE}/public/status/empty-history-org"
    for url, params in (
        (f"{base}/history", {"months": 0}),
        (f"{base}/history", {"months": 13}),
        (f"{base}/calendar", {"days": 0}),
        (f"{base}/calendar", {"days": 366}),
    ):
        resp = await client.get(url, params=params)
        assert resp.status_code == 422, f"{url} {params}"
