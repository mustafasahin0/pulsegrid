"""API tests against in-memory SQLite: health, auth, monitors, incidents,
webhooks, orgs and the public status page."""
from tests.conftest import REGISTER_PAYLOAD


# --- Ops endpoints -------------------------------------------------------------
async def test_health(client):
    resp = await client.get("/api/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


async def test_ready_reports_components(client):
    # Redis is not running in the test environment; DB must be up.
    resp = await client.get("/api/ready")
    assert resp.status_code in (200, 503)
    body = resp.json()
    assert body["components"]["database"] == "up"
    if resp.status_code == 200:
        assert body["status"] == "ready"


async def test_metrics_prometheus(client):
    resp = await client.get("/api/metrics")
    assert resp.status_code == 200
    assert "text/plain" in resp.headers["content-type"]


# --- Auth ------------------------------------------------------------------------
async def test_register_login_me_refresh(client):
    resp = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert resp.status_code == 201, resp.text
    tokens = resp.json()
    assert tokens["token_type"] == "bearer"
    assert tokens["access_token"] and tokens["refresh_token"]

    client.headers["Authorization"] = f"Bearer {tokens['access_token']}"
    me = await client.get("/api/v1/auth/me")
    assert me.status_code == 200
    body = me.json()
    assert body["user"]["email"] == REGISTER_PAYLOAD["email"]
    assert body["organization"]["slug"] == "test-org"
    assert body["role"] == "owner"

    login = await client.post(
        "/api/v1/auth/login",
        json={"email": REGISTER_PAYLOAD["email"], "password": REGISTER_PAYLOAD["password"]},
    )
    assert login.status_code == 200
    assert login.json()["access_token"]

    refreshed = await client.post(
        "/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]}
    )
    assert refreshed.status_code == 200
    assert refreshed.json()["access_token"]


async def test_register_duplicate_email_conflict(client):
    resp = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert resp.status_code == 201
    again = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert again.status_code == 409


async def test_login_wrong_password(client):
    await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": REGISTER_PAYLOAD["email"], "password": "wrong-password"},
    )
    assert resp.status_code == 401


async def test_unauthenticated_monitors_rejected(client):
    resp = await client.get("/api/v1/monitors")
    assert resp.status_code == 401


# --- Orgs -------------------------------------------------------------------------
async def test_org_current_and_update_plan(auth_client):
    resp = await auth_client.get("/api/v1/orgs/current")
    assert resp.status_code == 200
    assert resp.json()["plan"] == "free"

    updated = await auth_client.patch(
        "/api/v1/orgs/current", json={"plan": "pro", "max_monitors": 10}
    )
    assert updated.status_code == 200
    body = updated.json()
    assert body["plan"] == "pro"
    assert body["max_monitors"] == 10


# --- Monitors -----------------------------------------------------------------------
async def _create_monitor(client, name="Website", url="https://example.com"):
    resp = await client.post(
        "/api/v1/monitors", json={"name": name, "url": url}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def test_monitor_crud(auth_client):
    created = await _create_monitor(auth_client)
    assert created["name"] == "Website"
    assert created["last_status"] is None
    monitor_id = created["id"]

    listed = await auth_client.get("/api/v1/monitors")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    fetched = await auth_client.get(f"/api/v1/monitors/{monitor_id}")
    assert fetched.status_code == 200

    patched = await auth_client.patch(
        f"/api/v1/monitors/{monitor_id}",
        json={"name": "Renamed", "interval_seconds": 120, "keyword": "ok"},
    )
    assert patched.status_code == 200
    assert patched.json()["name"] == "Renamed"
    assert patched.json()["interval_seconds"] == 120

    deleted = await auth_client.delete(f"/api/v1/monitors/{monitor_id}")
    assert deleted.status_code == 204

    gone = await auth_client.get(f"/api/v1/monitors/{monitor_id}")
    assert gone.status_code == 404


async def test_monitor_limit_enforced(auth_client):
    for i in range(3):  # free plan default max_monitors = 3
        await _create_monitor(auth_client, name=f"M{i}")
    overflow = await auth_client.post(
        "/api/v1/monitors", json={"name": "M4", "url": "https://example.com"}
    )
    assert overflow.status_code == 400
    assert "limit" in overflow.json()["detail"].lower()


async def test_monitor_check_now_history_stats(auth_client):
    created = await _create_monitor(auth_client)
    monitor_id = created["id"]

    # check-now performs a real HTTP request; the endpoint must succeed either
    # way (up result, or down result with an error message).
    resp = await auth_client.post(f"/api/v1/monitors/{monitor_id}/check-now")
    assert resp.status_code == 200, resp.text
    result = resp.json()
    assert result["status"] in ("up", "down")
    assert result["monitor_id"] == monitor_id

    history = await auth_client.get(f"/api/v1/monitors/{monitor_id}/history")
    assert history.status_code == 200
    assert len(history.json()) == 1

    stats = await auth_client.get(f"/api/v1/monitors/{monitor_id}/stats")
    assert stats.status_code == 200
    body = stats.json()
    assert body["total_checks"] == 1
    assert 0.0 <= body["uptime_percent"] <= 100.0


async def test_monitor_cross_org_isolation(client, auth_client):
    created = await _create_monitor(auth_client)

    other = await client.post(
        "/api/v1/auth/register",
        json={
            "email": "other@test.io",
            "password": "supersecret2",
            "full_name": "Other User",
            "org_name": "Other Org",
        },
    )
    assert other.status_code == 201
    client.headers["Authorization"] = f"Bearer {other.json()['access_token']}"

    resp = await client.get(f"/api/v1/monitors/{created['id']}")
    assert resp.status_code == 404


# --- Incidents ---------------------------------------------------------------------
async def test_incident_lifecycle(auth_client):
    monitor = await _create_monitor(auth_client)

    created = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "Website unreachable", "severity": "critical"},
    )
    assert created.status_code == 201, created.text
    incident = created.json()
    assert incident["status"] == "investigating"
    assert incident["severity"] == "critical"
    assert incident["resolved_at"] is None

    updated = await auth_client.patch(
        f"/api/v1/incidents/{incident['id']}", json={"status": "identified"}
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "identified"

    note = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/updates",
        json={"message": "Upstream provider degradation suspected."},
    )
    assert note.status_code == 201
    assert note.json()["is_public"] is True  # defaults to public

    resolved = await auth_client.patch(
        f"/api/v1/incidents/{incident['id']}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200
    assert resolved.json()["resolved_at"] is not None

    timeline = await auth_client.get(f"/api/v1/incidents/{incident['id']}/updates")
    assert timeline.status_code == 200
    updates = timeline.json()
    # manual open + status change (identified) + manual note + status change (resolved)
    assert len(updates) == 4
    assert updates[0]["message"] == "Incident opened manually."
    assert updates[-1]["status"] == "resolved"
    assert all(u["is_public"] for u in updates)  # auto notes are public too

    listed = await auth_client.get("/api/v1/incidents", params={"status": "resolved"})
    assert listed.status_code == 200
    assert len(listed.json()) == 1


async def test_incident_update_visibility(auth_client, client):
    monitor = await _create_monitor(auth_client)
    created = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "API errors spiking", "severity": "major"},
    )
    assert created.status_code == 201
    incident = created.json()

    internal = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/updates",
        json={"message": "db-7.internal:5432 replica lag, ticket INFRA-421", "is_public": False},
    )
    assert internal.status_code == 201
    assert internal.json()["is_public"] is False

    # The public status endpoint must filter internal notes server-side.
    status_resp = await client.get("/api/v1/status/test-org")
    assert status_resp.status_code == 200
    body = status_resp.json()
    assert len(body["open_incidents"]) == 1
    public_messages = [u["message"] for u in body["open_incidents"][0]["updates"]]
    assert "Incident opened manually." in public_messages
    assert not any("INFRA-421" in m for m in public_messages)
    assert "is_public" not in body["open_incidents"][0]["updates"][0]

    # The dashboard endpoint still lists everything for the org.
    timeline = await auth_client.get(f"/api/v1/incidents/{incident['id']}/updates")
    assert timeline.status_code == 200
    assert any(u["message"].find("INFRA-421") != -1 for u in timeline.json())


async def test_public_status_page_recently_resolved(auth_client, client):
    monitor = await _create_monitor(auth_client)
    created = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "Brief outage", "severity": "minor"},
    )
    assert created.status_code == 201
    incident = created.json()

    resolved = await auth_client.patch(
        f"/api/v1/incidents/{incident['id']}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200

    resp = await client.get("/api/v1/status/test-org")
    assert resp.status_code == 200
    body = resp.json()
    assert body["open_incidents"] == []
    assert len(body["recently_resolved_incidents"]) == 1
    inc = body["recently_resolved_incidents"][0]
    assert inc["status"] == "resolved"
    assert inc["resolved_at"] is not None
    # manual open + resolved status-change note (went straight to resolved)
    assert len(inc["updates"]) == 2
    assert inc["updates"][-1]["status"] == "resolved"


# --- Webhooks ------------------------------------------------------------------------
async def test_webhook_crud_and_test(auth_client):
    created = await auth_client.post(
        "/api/v1/webhooks", json={"url": "https://hooks.example.com/pulsegrid"}
    )
    assert created.status_code == 201, created.text
    hook = created.json()
    assert hook["secret_hint"]
    assert "secret" not in hook  # full secret never returned

    listed = await auth_client.get("/api/v1/webhooks")
    assert listed.status_code == 200
    assert len(listed.json()) == 1

    patched = await auth_client.patch(
        f"/api/v1/webhooks/{hook['id']}", json={"is_active": False}
    )
    assert patched.status_code == 200
    assert patched.json()["is_active"] is False

    tested = await auth_client.post(f"/api/v1/webhooks/{hook['id']}/test")
    assert tested.status_code == 200
    body = tested.json()
    assert "delivered" in body  # network may be unavailable in CI

    deleted = await auth_client.delete(f"/api/v1/webhooks/{hook['id']}")
    assert deleted.status_code == 204


# --- Public status page ----------------------------------------------------------------
async def test_public_status_page(auth_client):
    await _create_monitor(auth_client)
    await auth_client.post(f"/api/v1/monitors/1/check-now")

    resp = await auth_client.get("/api/v1/status/test-org")
    assert resp.status_code == 200
    body = resp.json()
    assert body["org_name"] == "Test Org"
    assert body["org_slug"] == "test-org"
    assert len(body["monitors"]) == 1
    assert body["monitors"][0]["name"] == "Website"
    assert body["recent_checks"]  # at least the check-now result
    assert body["open_incidents"] == []
    assert body["recently_resolved_incidents"] == []


async def test_public_status_page_unknown_slug(client):
    resp = await client.get("/api/v1/status/does-not-exist")
    assert resp.status_code == 404