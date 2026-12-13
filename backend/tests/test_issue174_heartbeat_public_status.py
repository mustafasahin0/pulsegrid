"""Issue #174: heartbeat incidents must not vanish from the main public
status page while the badge, RSS feed and history archive still show them.

The main page's open/recent incident query inner-joined ``Monitor`` on
``Incident.monitor_id``, which silently excludes every heartbeat incident
(``monitor_id`` NULL, ``heartbeat_id`` set — V4.1). The badge counts org
incidents regardless of source, the feed selects them with no join at all,
and the history archive outer-joins deliberately, so a public page could
under-report a current outage while its own badge read Major Outage for the
missing incident.

Covers:
- An open heartbeat incident appears in ``open_incidents`` with null
  ``monitor_id``/``monitor_name`` and the heartbeat-derived ``heartbeat_name``
- A monitor incident is still listed with its resolved name (the outer join
  must not regress the normal path), newest-first ordering intact
- A recovery ping auto-resolves the incident and it then appears in
  ``recently_resolved_incidents`` with the same null-monitor shape
- Cross-surface consistency: main page, badge, RSS feed and history archive
  all carry the same incident
- Robustness: an anomalous row carrying neither ``monitor_id`` nor
  ``heartbeat_id`` still renders (null names, no 500, not dropped)
"""
from datetime import UTC, datetime, timedelta

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import Heartbeat, Incident

BASE = "/api/v1"


# --- Helpers ---------------------------------------------------------------------
async def _create_heartbeat(client, name: str = "Nightly backup", **kwargs) -> dict:
    resp = await client.post(f"{BASE}/heartbeats", json={"name": name, **kwargs})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(client, name: str) -> dict:
    resp = await client.post(
        f"{BASE}/monitors",
        json={
            "name": name,
            "url": f"https://{name.lower().replace(' ', '-')}.test.io/health",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _set_last_ping(heartbeat_id: int, when: datetime) -> None:
    """Push a heartbeat's last ping into the past (naive UTC — SQLite strips tz)."""
    async with AsyncSessionLocal() as db:
        hb = await db.get(Heartbeat, heartbeat_id)
        hb.last_ping_at = when.replace(tzinfo=None)
        await db.commit()


async def _open_heartbeat_incident(client, name: str) -> dict:
    """Create a heartbeat, push its last ping out of the window and run the
    worker's heartbeat scan so a real open heartbeat incident exists
    (``monitor_id`` NULL, ``heartbeat_id`` set)."""
    hb = await _create_heartbeat(client, name=name)
    # Last ping two hours ago: past the default interval + grace.
    await _set_last_ping(hb["id"], datetime.now(UTC) - timedelta(hours=2))
    async with AsyncSessionLocal() as db:
        results = await worker.check_heartbeats(db)
    assert [org_id for org_id, _ in results], "expected the scan to open an incident"
    return hb


async def _public_get(client, path: str):
    """GET a public status surface with credentials dropped, like a visitor."""
    client.headers.pop("Authorization", None)
    resp = await client.get(path)
    assert resp.status_code == 200, resp.text
    return resp


# --- The main status page -----------------------------------------------------------
async def test_open_heartbeat_incident_listed_with_null_monitor(auth_client, client):
    await _open_heartbeat_incident(auth_client, "Nightly backup")

    # A monitor incident for contrast: the outer join must not regress the
    # normal path (its name stays resolved). Time-travel its start one hour
    # into the past so the newest-first ordering assertion is deterministic.
    monitor = await _create_monitor(auth_client, "API Gateway")
    created = await auth_client.post(
        f"{BASE}/incidents",
        json={"monitor_id": monitor["id"], "title": "Gateway 502s", "severity": "major"},
    )
    assert created.status_code == 201, created.text
    monitor_incident = created.json()
    async with AsyncSessionLocal() as db:
        row = await db.get(Incident, monitor_incident["id"])
        row.started_at = (datetime.now(UTC) - timedelta(hours=1)).replace(tzinfo=None)
        await db.commit()

    resp = await _public_get(client, f"{BASE}/status/test-org")
    body = resp.json()
    by_title = {i["title"]: i for i in body["open_incidents"]}

    # The heartbeat incident is no longer dropped by the monitor join.
    assert "Nightly backup missed its check-in" in by_title
    inc = by_title["Nightly backup missed its check-in"]
    assert inc["monitor_id"] is None
    assert inc["monitor_name"] is None
    assert inc["heartbeat_name"] == "Nightly backup"
    assert inc["status"] == "investigating"
    assert inc["severity"] == "major"

    # The monitor incident keeps its resolved name and id.
    mon = by_title["Gateway 502s"]
    assert mon["monitor_id"] == monitor["id"]
    assert mon["monitor_name"] == "API Gateway"
    assert mon["heartbeat_name"] is None

    # Newest first: the heartbeat incident (now) above the time-travelled one.
    assert [i["id"] for i in body["open_incidents"]] == [inc["id"], monitor_incident["id"]]


async def test_resolved_heartbeat_incident_listed_after_recovery_ping(auth_client, client):
    hb = await _open_heartbeat_incident(auth_client, "Weekly report")

    # The recovery ping auto-resolves the open heartbeat incident.
    pinged = await client.get(f"{BASE}/ping/{hb['token']}")
    assert pinged.status_code == 200, pinged.text

    resp = await _public_get(client, f"{BASE}/status/test-org")
    body = resp.json()
    assert body["open_incidents"] == []
    resolved = body["recently_resolved_incidents"]
    assert len(resolved) == 1
    inc = resolved[0]
    assert inc["title"] == "Weekly report missed its check-in"
    assert inc["monitor_id"] is None
    assert inc["monitor_name"] is None
    assert inc["heartbeat_name"] == "Weekly report"
    assert inc["status"] == "resolved"
    assert inc["resolved_at"] is not None


async def test_heartbeat_incident_consistent_across_public_surfaces(auth_client, client):
    """The issue's core complaint: badge/feed/history showed the heartbeat
    incident while the main page did not. After the fix all four agree."""
    await _open_heartbeat_incident(auth_client, "ETL run")
    # The badge needs at least one monitor or it short-circuits to "No Data".
    await _create_monitor(auth_client, "Warehouse")

    resp = await _public_get(client, f"{BASE}/status/test-org")
    body = resp.json()
    assert any(
        i["title"] == "ETL run missed its check-in" for i in body["open_incidents"]
    ), "main page must list the heartbeat incident"

    badge = await client.get(f"{BASE}/status/test-org/badge.svg")
    assert badge.status_code == 200
    assert "Major Outage" in badge.text

    feed = await client.get(f"{BASE}/status/test-org/feed.xml")
    assert feed.status_code == 200
    assert "ETL run missed its check-in" in feed.text

    history = await client.get(f"{BASE}/public/status/test-org/history")
    assert history.status_code == 200
    assert "ETL run missed its check-in" in history.text


async def test_incident_without_monitor_or_heartbeat_still_listed(auth_client, client):
    """Outer-join robustness: a row carrying neither source id (legacy or
    anomalous data) must still render — null names, no 500, not dropped."""
    monitor = await _create_monitor(auth_client, "Legacy API")
    created = await auth_client.post(
        f"{BASE}/incidents",
        json={"monitor_id": monitor["id"], "title": "Orphan incident", "severity": "minor"},
    )
    assert created.status_code == 201, created.text
    async with AsyncSessionLocal() as db:
        row = await db.get(Incident, created.json()["id"])
        row.monitor_id = None  # simulate a row with neither source id set
        await db.commit()

    resp = await _public_get(client, f"{BASE}/status/test-org")
    body = resp.json()
    orphan = next(
        (i for i in body["open_incidents"] if i["title"] == "Orphan incident"), None
    )
    assert orphan is not None, "an incident with no monitor join must not vanish"
    assert orphan["monitor_id"] is None
    assert orphan["monitor_name"] is None
    assert orphan["heartbeat_name"] is None
