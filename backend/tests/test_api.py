"""API tests against in-memory SQLite: health, auth, monitors, incidents,
webhooks, orgs, the public status page, the realtime WebSocket stream, TCP
monitor checks, SSL certificate expiry warnings, team invites, API keys and
alert channel dispatch."""
import asyncio
import json
import socket
import threading
from datetime import UTC, datetime, timedelta

import httpx
from httpx import ASGITransport, AsyncClient
from starlette.testclient import TestClient

from app import worker
from app.core import events as events_mod
from app.core.config import settings
from app.main import app
from app.models import Monitor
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


async def test_metrics_prometheus(client, monkeypatch):
    # Issue #94: the scrape endpoint is gated by METRICS_TOKEN, so the
    # sanctioned caller presents it as a bearer token (anonymous scrapes are
    # covered by tests/test_issue94_metrics_endpoint_auth.py).
    monkeypatch.setattr(
        settings, "metrics_token", "test-metrics-scrape-token", raising=False
    )
    resp = await client.get(
        "/api/metrics",
        headers={"Authorization": "Bearer test-metrics-scrape-token"},
    )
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
    """Regression (#61): tenants must not self-upgrade plan/quota via PATCH.

    ``plan``/``max_monitors`` are billing-owned and no longer writable on
    the tenant org-update schema (``extra="forbid"`` → 422). Legitimate
    fields (e.g. ``name``) still update, leaving plan/quota untouched.
    Covers both the owner and a non-owner admin (the original exploit
    path — ``WriterRole`` admits owner+admin).
    """
    resp = await auth_client.get("/api/v1/orgs/current")
    assert resp.status_code == 200
    assert resp.json()["plan"] == "free"
    assert resp.json()["max_monitors"] == 3

    # Self-upgrade attempt as owner → 422, and nothing changes.
    updated = await auth_client.patch(
        "/api/v1/orgs/current", json={"plan": "enterprise", "max_monitors": 1000}
    )
    assert updated.status_code == 422, updated.text

    resp = await auth_client.get("/api/v1/orgs/current")
    assert resp.json()["plan"] == "free"
    assert resp.json()["max_monitors"] == 3

    # A non-owner admin hits the same schema rejection.
    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "admin-upgrade@test.io", "role": "admin"}
    )
    assert invite.status_code == 201, invite.text
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as admin:
        accept = await admin.post(
            "/api/v1/auth/accept-invite",
            json={"token": invite.json()["token"], "password": "adminpass123"},
        )
        assert accept.status_code == 200, accept.text
        admin.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
        attempt = await admin.patch(
            "/api/v1/orgs/current",
            json={"plan": "enterprise", "max_monitors": 1000},
        )
        assert attempt.status_code == 422, attempt.text

    resp = await auth_client.get("/api/v1/orgs/current")
    assert resp.json()["plan"] == "free"
    assert resp.json()["max_monitors"] == 3

    # Legitimate updates still work and leave plan/quota unchanged.
    renamed = await auth_client.patch(
        "/api/v1/orgs/current", json={"name": "Renamed"}
    )
    assert renamed.status_code == 200, renamed.text
    body = renamed.json()
    assert body["name"] == "Renamed"
    assert body["plan"] == "free"
    assert body["max_monitors"] == 3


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
    await auth_client.post("/api/v1/monitors/1/check-now")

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


# --- Realtime WebSocket (/api/ws) ---------------------------------------------------
class FakePubSub:
    """Minimal stand-in for redis.asyncio PubSub (tests run without Redis)."""

    def __init__(self, messages: list[dict]):
        self._messages = list(messages)
        self.subscribed: list[str] = []

    async def subscribe(self, *channels: str) -> None:
        self.subscribed.extend(channels)

    async def get_message(self, ignore_subscribe_messages: bool = False, timeout=None):
        if self._messages:
            return self._messages.pop(0)
        await asyncio.sleep(3600)  # block like a real pubsub until cancelled
        return None

    async def unsubscribe(self, *channels: str) -> None:
        pass

    async def aclose(self) -> None:
        pass


def _receive_close(ws) -> dict:
    msg = ws.receive()
    assert msg["type"] == "websocket.close"
    return msg


async def test_ws_missing_token_rejected_1008(client):
    with TestClient(app).websocket_connect("/api/ws") as ws:
        assert _receive_close(ws)["code"] == 1008


async def test_ws_invalid_token_rejected_1008(client):
    with TestClient(app).websocket_connect("/api/ws", subprotocols=["not-a-jwt"]) as ws:
        assert _receive_close(ws)["code"] == 1008


async def test_ws_query_token_rejected_1008(client):
    """Issue #79 regression: the access JWT is never accepted as a
    ``?token=`` query parameter — URLs land in nginx/uvicorn access logs,
    so the credential must ride in the Sec-WebSocket-Protocol header only.
    """
    resp = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert resp.status_code == 201
    token = resp.json()["access_token"]
    with TestClient(app).websocket_connect(f"/api/ws?token={token}") as ws:
        assert _receive_close(ws)["code"] == 1008


async def test_ws_refresh_token_rejected_1008(client):
    resp = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert resp.status_code == 201
    refresh = resp.json()["refresh_token"]
    with TestClient(app).websocket_connect("/api/ws", subprotocols=[refresh]) as ws:
        assert _receive_close(ws)["code"] == 1008


async def test_ws_streams_org_events(client, monkeypatch):
    resp = await client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert resp.status_code == 201
    token = resp.json()["access_token"]

    payload = {
        "event": "check.completed",
        "monitor": {
            "id": 1,
            "name": "Website",
            "url": "https://example.com",
            "method": "GET",
        },
        "status": "up",
        "latency_ms": 42,
        "status_code": 200,
        "error": None,
        "timestamp": "2026-12-06T00:00:00+00:00",
    }
    fake = FakePubSub(
        [{"type": "message", "channel": "org:1:events", "data": json.dumps(payload)}]
    )
    monkeypatch.setattr(events_mod, "create_pubsub", lambda: fake)

    # Issue #79: the JWT is offered as the WebSocket subprotocol (handshake
    # header) and echoed back on accept — never in the URL query string.
    with TestClient(app).websocket_connect("/api/ws", subprotocols=[token]) as ws:
        assert ws.accepted_subprotocol == token
        assert ws.receive_json() == {"event": "connected", "org_id": 1}
        assert ws.receive_json() == payload

    assert fake.subscribed == ["org:1:events"]


async def test_publish_event_degrades_without_redis():
    # conftest points REDIS_URL at a dead port: publishing must not raise.
    assert (
        await events_mod.publish_org_event(
            1, "check.completed", {"event": "check.completed"}
        )
        is False
    )
    # Non-live events are filtered out before Redis is touched.
    assert await events_mod.publish_org_event(1, "check.status_changed", {}) is False


# --- TCP monitors & SSL certificate expiry (V2.2) -----------------------------------
def _start_tcp_listener():
    """Bind a throwaway TCP listener on 127.0.0.1; returns (port, stop).

    Accepted connections are closed immediately — the check only needs a
    successful connect, not a protocol.
    """
    srv = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    srv.bind(("127.0.0.1", 0))
    srv.listen(64)
    stopping = threading.Event()

    def _accept_loop():
        while not stopping.is_set():
            try:
                conn, _ = srv.accept()
            except OSError:
                return  # server socket closed by stop()
            conn.close()

    thread = threading.Thread(target=_accept_loop, daemon=True)
    thread.start()

    def stop():
        stopping.set()
        srv.close()
        thread.join(timeout=2)

    return srv.getsockname()[1], stop


def test_ssl_days_remaining_calculation():
    now = datetime.now(UTC)
    # Truncates toward zero: 5d1h -> 5, 12h -> 0, expired 2 days -> -2.
    assert worker.ssl_days_remaining(now + timedelta(days=5, hours=1)) == 5
    assert worker.ssl_days_remaining(now + timedelta(hours=12)) == 0
    assert worker.ssl_days_remaining(now - timedelta(days=2)) == -2
    # Naive datetimes are assumed UTC (margin absorbs the elapsed microseconds).
    naive_now = datetime.now(UTC).replace(tzinfo=None)
    assert worker.ssl_days_remaining(naive_now + timedelta(days=3, minutes=5)) == 3


async def test_tcp_monitor_check_up(auth_client):
    port, stop = _start_tcp_listener()
    try:
        created = await auth_client.post(
            "/api/v1/monitors",
            json={
                "name": "Postgres",
                "url": f"127.0.0.1:{port}",
                "monitor_type": "tcp",
            },
        )
        assert created.status_code == 201, created.text
        monitor = created.json()
        assert monitor["monitor_type"] == "tcp"
        assert monitor["ssl_expiry_warn_days"] == 14  # default threshold

        resp = await auth_client.post(f"/api/v1/monitors/{monitor['id']}/check-now")
        assert resp.status_code == 200, resp.text
        result = resp.json()
        assert result["status"] == "up"
        assert result["latency_ms"] is not None and result["latency_ms"] >= 0
        assert result["status_code"] is None  # TCP checks have no HTTP status
        assert result["ssl_expiry_days"] is None  # no TLS probe for tcp

        listed = await auth_client.get("/api/v1/monitors")
        match = [m for m in listed.json() if m["id"] == monitor["id"]][0]
        assert match["monitor_type"] == "tcp"
        assert match["ssl_expiry_days"] is None
    finally:
        stop()


async def test_tcp_monitor_check_down_closed_port(auth_client):
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()  # nothing listens on that port anymore

    created = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Closed", "url": f"127.0.0.1:{port}", "monitor_type": "tcp"},
    )
    assert created.status_code == 201
    resp = await auth_client.post(f"/api/v1/monitors/{created.json()['id']}/check-now")
    assert resp.status_code == 200
    result = resp.json()
    assert result["status"] == "down"
    assert result["error_message"]


async def test_tcp_monitor_invalid_target_rejected(auth_client):
    # The create/update schema validates host:port up front.
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Bad", "url": "not-a-target", "monitor_type": "tcp"},
    )
    assert resp.status_code == 422
    assert "host:port" in resp.text


async def test_tcp_monitor_invalid_target_rejected_on_type_switch(auth_client):
    # Issue #90: flipping an existing https monitor to tcp without a
    # host:port target is refused (422) against the *effective* row, so
    # a monitor can no longer be left holding a target the worker would
    # report as "Invalid TCP target" on every cycle. The worker still
    # degrades gracefully on rows written before the fix — that path is
    # covered at worker level in
    # tests/test_issue90_tcp_effective_target_validation.py.
    created = await _create_monitor(
        auth_client, name="BadTcp", url="https://example.com"
    )
    patched = await auth_client.patch(
        f"/api/v1/monitors/{created['id']}", json={"monitor_type": "tcp"}
    )
    assert patched.status_code == 422, patched.text
    assert "host:port" in patched.text

    # The refused patch left the monitor untouched.
    stored = await auth_client.get(f"/api/v1/monitors/{created['id']}")
    assert stored.status_code == 200
    assert stored.json()["monitor_type"] == "http"
    assert stored.json()["url"] == "https://example.com"


async def test_ssl_expiry_warning_lifecycle(auth_client, monkeypatch):
    state = {"days": 5}
    monkeypatch.setattr(
        worker, "tls_cert_expiry_days", lambda host, port, timeout: state["days"]
    )

    created = await _create_monitor(
        auth_client, name="Secure Site", url="https://example.com"
    )
    monitor_id = created["id"]
    assert created["monitor_type"] == "http"
    assert created["ssl_expiry_warn_days"] == 14

    async def _check():
        resp = await auth_client.post(f"/api/v1/monitors/{monitor_id}/check-now")
        assert resp.status_code == 200, resp.text
        return resp.json()

    async def _open_ssl_incidents():
        resp = await auth_client.get("/api/v1/incidents")
        assert resp.status_code == 200
        return [
            i
            for i in resp.json()
            if "SSL" in i["title"] and i["status"] != "resolved"
        ]

    result = await _check()
    # The real GET to example.com may fail in the sandbox; the TLS probe is
    # independent of the request outcome, so expiry is recorded either way.
    assert result["status"] in ("up", "down")
    assert result["ssl_expiry_days"] == 5

    history = await auth_client.get(f"/api/v1/monitors/{monitor_id}/history")
    assert history.status_code == 200
    assert history.json()[0]["ssl_expiry_days"] == 5

    # 5 days < 14-day threshold: a minor warning incident is opened...
    opened = await _open_ssl_incidents()
    assert len(opened) == 1
    assert opened[0]["severity"] == "minor"
    assert opened[0]["title"] == "Secure Site: SSL certificate expiring soon"

    # ...and repeated checks below the threshold never duplicate it.
    await _check()
    assert len(await _open_ssl_incidents()) == 1

    # Certificate renewed (30 days >= threshold): the warning auto-resolves.
    state["days"] = 30
    result = await _check()
    assert result["ssl_expiry_days"] == 30
    assert await _open_ssl_incidents() == []

    resp = await auth_client.get("/api/v1/incidents")
    ssl_incidents = [i for i in resp.json() if "SSL" in i["title"]]
    assert len(ssl_incidents) == 1
    assert ssl_incidents[0]["status"] == "resolved"
    assert ssl_incidents[0]["resolved_at"] is not None


# --- V3.1: rich HTTP assertions & degraded thresholds ----------------------------
def _v3_monitor(**overrides) -> Monitor:
    """An unattached Monitor row for direct worker-level tests."""
    base = dict(
        id=1,
        org_id=1,
        name="V3 Test",
        url="http://example.com/api",  # http: skips the TLS expiry probe
        method="GET",
        expected_status=200,
        keyword=None,
        monitor_type="http",
        timeout_ms=10000,
    )
    base.update(overrides)
    return Monitor(**base)


async def _check_with_response(
    monitor: Monitor, response: httpx.Response, captured: dict | None = None
):
    """Run worker._http_check against a canned response via MockTransport."""

    def handler(request: httpx.Request) -> httpx.Response:
        if captured is not None:
            captured["headers"] = dict(request.headers)
            captured["content"] = request.content
        return response

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        return await worker._http_check(client, monitor)


async def test_http_check_sends_custom_headers_and_body():
    captured: dict = {}
    monitor = _v3_monitor(
        method="POST",
        request_headers_json=json.dumps(
            {"X-API-Key": "secret123", "Accept": "application/json"}
        ),
        request_body='{"query": "ping"}',
    )
    result = await _check_with_response(
        monitor, httpx.Response(200, json={"status": "ok"}), captured
    )
    assert result.status == "up"
    assert result.assertion_error is None
    # Custom headers and body reached the wire (httpx lowercases header names).
    assert captured["headers"]["x-api-key"] == "secret123"
    assert captured["headers"]["accept"] == "application/json"
    assert captured["content"] == b'{"query": "ping"}'


def test_redact_headers_masks_sensitive_values():
    redacted = worker._redact_headers(
        {"Authorization": "Bearer abc", "X-API-Key": "k", "Accept": "text/html"}
    )
    assert redacted["Authorization"] == "***"
    assert redacted["X-API-Key"] == "***"
    assert redacted["Accept"] == "text/html"


def test_evaluate_json_assertion_units():
    # Passes: simple, nested, boolean, list index.
    assert worker.evaluate_json_assertion('{"status": "ok"}', "status=ok") is None
    assert (
        worker.evaluate_json_assertion('{"data": {"healthy": true}}', "data.healthy=true")
        is None
    )
    assert (
        worker.evaluate_json_assertion('{"items": [{"id": 7}]}', "items.0.id=7") is None
    )
    # Mismatch reports expected vs actual.
    err = worker.evaluate_json_assertion('{"status": "error"}', "status=ok")
    assert err is not None and "status=ok" in err and "error" in err
    # Missing path.
    err = worker.evaluate_json_assertion('{"a": 1}', "b.c=1")
    assert err is not None and "not found" in err
    # Invalid assertion syntax / invalid JSON body.
    assert worker.evaluate_json_assertion("{}", "status") is not None
    assert "not valid JSON" in worker.evaluate_json_assertion("nope", "status=ok")


async def test_json_assertion_pass_and_fail_via_worker():
    ok = _v3_monitor(json_path_assertion="data.healthy=true")
    result = await _check_with_response(
        ok, httpx.Response(200, json={"data": {"healthy": True}})
    )
    assert result.status == "up"
    assert result.assertion_error is None
    assert result.error_message is None

    bad = _v3_monitor(json_path_assertion="data.healthy=true")
    result = await _check_with_response(
        bad, httpx.Response(200, json={"data": {"healthy": False}})
    )
    assert result.status == "down"
    assert result.assertion_error is not None
    assert "data.healthy=true" in result.assertion_error
    assert "false" in result.assertion_error
    assert result.error_message == result.assertion_error

    invalid_json = _v3_monitor(json_path_assertion="status=ok")
    result = await _check_with_response(
        invalid_json, httpx.Response(200, text="<html>not json</html>")
    )
    assert result.status == "down"
    assert result.assertion_error is not None
    assert "not valid JSON" in result.assertion_error


async def test_degraded_threshold_classification(monkeypatch):
    class FakeTime:
        """Deterministic perf_counter values: latency = (end - start) * 1000."""

        def __init__(self, start: float, end: float):
            self._values = iter([start, end])

        def perf_counter(self) -> float:
            return next(self._values)

    slow = _v3_monitor(degraded_threshold_ms=50)
    monkeypatch.setattr(worker, "time", FakeTime(1000.0, 1000.12))  # 120 ms
    result = await _check_with_response(slow, httpx.Response(200, json={}))
    assert result.status == "degraded"
    assert result.latency_ms == 120
    assert result.error_message is None

    fast = _v3_monitor(degraded_threshold_ms=500)
    monkeypatch.setattr(worker, "time", FakeTime(1000.0, 1000.12))
    result = await _check_with_response(fast, httpx.Response(200, json={}))
    assert result.status == "up"

    # No threshold configured: slow responses stay "up".
    unchecked = _v3_monitor(degraded_threshold_ms=None)
    monkeypatch.setattr(worker, "time", FakeTime(1000.0, 1000.5))
    result = await _check_with_response(unchecked, httpx.Response(200, json={}))
    assert result.status == "up"

    # Assertion failure beats degradation: still down even when slow.
    failing = _v3_monitor(json_path_assertion="status=ok", degraded_threshold_ms=50)
    monkeypatch.setattr(worker, "time", FakeTime(1000.0, 1000.12))
    result = await _check_with_response(
        failing, httpx.Response(200, json={"status": "error"})
    )
    assert result.status == "down"
    assert result.assertion_error is not None


async def test_monitor_v3_fields_roundtrip_and_validation(auth_client):
    created = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": "Assertions API",
            "url": "https://example.com/health",
            "request_headers_json": '{"X-API-Key": "s3cret"}',
            "request_body": '{"a": 1}',
            "json_path_assertion": "data.healthy=true",
            "degraded_threshold_ms": 1500,
        },
    )
    assert created.status_code == 201, created.text
    body = created.json()
    assert body["request_headers_json"] == '{"X-API-Key": "s3cret"}'
    assert body["request_body"] == '{"a": 1}'
    assert body["json_path_assertion"] == "data.healthy=true"
    assert body["degraded_threshold_ms"] == 1500

    # Patch: clear the assertion, tighten the threshold.
    patched = await auth_client.patch(
        f"/api/v1/monitors/{body['id']}",
        json={"json_path_assertion": None, "degraded_threshold_ms": 800},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["json_path_assertion"] is None
    assert patched.json()["degraded_threshold_ms"] == 800

    # Non-JSON / non-object headers are rejected up front.
    bad = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Bad", "url": "https://example.com", "request_headers_json": "nope"},
    )
    assert bad.status_code == 422
    assert "request_headers_json" in bad.text

    # Check results expose assertion_error.
    history = await auth_client.get(f"/api/v1/monitors/{body['id']}/history")
    assert history.status_code == 200
    assert history.json() == []


# --- Maintenance windows & incident acknowledgement (V3.2) ---------------------------
async def _closed_port() -> int:
    """A port nothing listens on (bind then close) for deterministic down checks."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()
    return port


async def test_maintenance_window_crud(auth_client):
    monitor = await _create_monitor(auth_client, name="Window Target")
    now = datetime.now(UTC)

    # Org-wide window (monitor_id omitted).
    resp = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": "Datacenter migration",
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    org_wide = resp.json()
    assert org_wide["monitor_id"] is None
    assert org_wide["title"] == "Datacenter migration"

    # Monitor-scoped window.
    resp = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": "DB failover drill",
            "monitor_id": monitor["id"],
            "starts_at": (now + timedelta(hours=2)).isoformat(),
            "ends_at": (now + timedelta(hours=3)).isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    scoped = resp.json()
    assert scoped["monitor_id"] == monitor["id"]

    listed = await auth_client.get("/api/v1/maintenance-windows")
    assert listed.status_code == 200
    assert len(listed.json()) == 2

    # ends_at must be after starts_at.
    bad = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={"title": "Broken", "starts_at": now.isoformat(), "ends_at": now.isoformat()},
    )
    assert bad.status_code == 422

    # A monitor from another org cannot be referenced.
    other = await _register_extra_client("window-other@test.io", "Window Other Org")
    try:
        assert (await other.get("/api/v1/maintenance-windows")).json() == []
        cross = await other.post(
            "/api/v1/maintenance-windows",
            json={
                "title": "Cross-org",
                "monitor_id": monitor["id"],
                "starts_at": now.isoformat(),
                "ends_at": (now + timedelta(hours=1)).isoformat(),
            },
        )
        assert cross.status_code == 404
        assert (
            await other.delete(f"/api/v1/maintenance-windows/{org_wide['id']}")
        ).status_code == 404
    finally:
        await other.aclose()

    # Unauthenticated requests are rejected.
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as anon:
        assert (await anon.get("/api/v1/maintenance-windows")).status_code == 401
        denied = await anon.post(
            "/api/v1/maintenance-windows",
            json={
                "title": "Anon",
                "starts_at": now.isoformat(),
                "ends_at": (now + timedelta(hours=1)).isoformat(),
            },
        )
        assert denied.status_code == 401

    # Cancel both windows.
    assert (
        await auth_client.delete(f"/api/v1/maintenance-windows/{org_wide['id']}")
    ).status_code == 204
    assert (
        await auth_client.delete(f"/api/v1/maintenance-windows/{scoped['id']}")
    ).status_code == 204
    assert (await auth_client.get("/api/v1/maintenance-windows")).json() == []


async def test_maintenance_window_suppresses_incidents(auth_client):
    covered = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": "Covered",
            "url": f"127.0.0.1:{await _closed_port()}",
            "monitor_type": "tcp",
        },
    )
    assert covered.status_code == 201
    exposed = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": "Exposed",
            "url": f"127.0.0.1:{await _closed_port()}",
            "monitor_type": "tcp",
        },
    )
    assert exposed.status_code == 201
    late = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": "Late",
            "url": f"127.0.0.1:{await _closed_port()}",
            "monitor_type": "tcp",
        },
    )
    assert late.status_code == 201

    now = datetime.now(UTC)
    # Active window covering only the "Covered" monitor.
    resp = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": "Covered maintenance",
            "monitor_id": covered.json()["id"],
            "starts_at": (now - timedelta(hours=1)).isoformat(),
            "ends_at": (now + timedelta(hours=1)).isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text
    # Already-finished window covering the "Late" monitor.
    resp = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": "Finished maintenance",
            "monitor_id": late.json()["id"],
            "starts_at": (now - timedelta(hours=2)).isoformat(),
            "ends_at": (now - timedelta(hours=1)).isoformat(),
        },
    )
    assert resp.status_code == 201, resp.text

    # Covered monitor goes down: the result is recorded, but no incident.
    down = await auth_client.post(f"/api/v1/monitors/{covered.json()['id']}/check-now")
    assert down.status_code == 200, down.text
    assert down.json()["status"] == "down"
    history = await auth_client.get(f"/api/v1/monitors/{covered.json()['id']}/history")
    assert len(history.json()) == 1

    # Uncovered monitors still open incidents (active-window neighbor and
    # expired-window monitor alike).
    for target in (exposed, late):
        resp = await auth_client.post(f"/api/v1/monitors/{target.json()['id']}/check-now")
        assert resp.status_code == 200
        assert resp.json()["status"] == "down"
    incidents = await auth_client.get("/api/v1/incidents")
    assert incidents.status_code == 200
    bodies = incidents.json()
    assert len(bodies) == 2
    assert {i["monitor_id"] for i in bodies} == {
        exposed.json()["id"],
        late.json()["id"],
    }


async def test_incident_acknowledge(auth_client):
    monitor = await _create_monitor(auth_client, name="Ack Target")
    created = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "Ack me", "severity": "major"},
    )
    assert created.status_code == 201, created.text
    incident = created.json()
    assert incident["acknowledged_at"] is None
    assert incident["acknowledged_by"] is None

    acked = await auth_client.post(f"/api/v1/incidents/{incident['id']}/acknowledge")
    assert acked.status_code == 200, acked.text
    body = acked.json()
    assert body["acknowledged_at"] is not None
    assert body["acknowledged_by"] is not None

    # The acknowledgement lands on the incident timeline.
    updates = await auth_client.get(f"/api/v1/incidents/{incident['id']}/updates")
    assert updates.status_code == 200
    assert any("acknowledged" in u["message"] for u in updates.json())

    # Second acknowledgement is a conflict.
    again = await auth_client.post(f"/api/v1/incidents/{incident['id']}/acknowledge")
    assert again.status_code == 409

    # Cross-org acknowledgement is not found.
    other = await _register_extra_client("ack-other@test.io", "Ack Other Org")
    try:
        denied = await other.post(f"/api/v1/incidents/{incident['id']}/acknowledge")
        assert denied.status_code == 404
    finally:
        await other.aclose()


async def test_dashboard_stats(auth_client):
    stats = await auth_client.get("/api/v1/dashboard/stats")
    assert stats.status_code == 200
    body = stats.json()
    assert body["total_monitors"] == 0
    assert body["open_incidents"] == 0
    assert body["mtta_seconds"] is None
    assert body["mttr_seconds"] is None

    monitor = await _create_monitor(auth_client, name="Stats Target")
    incident = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor["id"], "title": "Stats incident"},
    )
    assert incident.status_code == 201
    incident_id = incident.json()["id"]

    acked = await auth_client.post(f"/api/v1/incidents/{incident_id}/acknowledge")
    assert acked.status_code == 200

    stats = await auth_client.get("/api/v1/dashboard/stats")
    body = stats.json()
    assert body["total_monitors"] == 1
    assert body["active_monitors"] == 1
    assert body["open_incidents"] == 1
    assert body["mtta_seconds"] is not None and body["mtta_seconds"] >= 0
    assert body["mttr_seconds"] is None  # not resolved yet

    resolved = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200

    stats = await auth_client.get("/api/v1/dashboard/stats")
    body = stats.json()
    assert body["open_incidents"] == 0
    assert body["mttr_seconds"] is not None and body["mttr_seconds"] >= 0


# --- Team invites, API keys & alert channels (V2.3) ------------------------------
async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for RBAC tests."""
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


async def test_invite_rbac_and_accept_flow(auth_client):
    # Owner invites a teammate.
    resp = await auth_client.post(
        "/api/v1/orgs/invites",
        json={"email": "teammate@test.io", "role": "member"},
    )
    assert resp.status_code == 201, resp.text
    invite = resp.json()
    assert invite["token"]
    assert invite["accepted_at"] is None
    token = invite["token"]

    # Existing user with a *different* email cannot accept the invite.
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as wrong_user:
        reg = await wrong_user.post(
            "/api/v1/auth/register",
            json={
                "email": "wrong@test.io",
                "password": "supersecret1",
                "full_name": "Wrong User",
            },
        )
        assert reg.status_code == 201
        wrong_user.headers["Authorization"] = f"Bearer {reg.json()['access_token']}"
        denied = await wrong_user.post(
            "/api/v1/auth/accept-invite",
            json={"token": token},
        )
        assert denied.status_code == 403

    # New user accepts with token + password (no auth) -> joins org, gets tokens.
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as teammate:
        accept = await teammate.post(
            "/api/v1/auth/accept-invite",
            json={
                "token": token,
                "password": "teammatepass1",
                "name": "Teammate T",
            },
        )
        assert accept.status_code == 200, accept.text
        pair = accept.json()
        assert pair["access_token"] and pair["refresh_token"]
        teammate.headers["Authorization"] = f"Bearer {pair['access_token']}"

        # The teammate now sees the org members (owner + themselves).
        members = await teammate.get("/api/v1/orgs/members")
        assert members.status_code == 200
        body = members.json()
        emails = {m["email"] for m in body["members"]}
        assert "owner@test.io" in emails
        assert "teammate@test.io" in emails
        assert body["pending_invites"] == []  # invite was consumed

        # A member cannot invite others.
        forbidden = await teammate.post(
            "/api/v1/orgs/invites", json={"email": "another@test.io"}
        )
        assert forbidden.status_code == 403

    # Re-accepting the same token is gone.
    replay = await auth_client.post(
        "/api/v1/auth/accept-invite",
        json={"token": token, "password": "teammatepass1"},
    )
    assert replay.status_code == 410

    # Unknown token -> 404.
    missing = await auth_client.post(
        "/api/v1/auth/accept-invite",
        json={"token": "nope", "password": "supersecret1"},
    )
    assert missing.status_code == 404

    # Duplicate pending invite -> 409.
    dup = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "pending@test.io"}
    )
    assert dup.status_code == 201
    dup2 = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "pending@test.io"}
    )
    assert dup2.status_code == 409

    # Inviting an email that's already a member -> 400.
    already = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "owner@test.io"}
    )
    assert already.status_code == 400

    # "owner" is not an invitable role.
    bad_role = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "boss@test.io", "role": "owner"}
    )
    assert bad_role.status_code == 422

    # Owner sees the pending invite in the members listing.
    listing = await auth_client.get("/api/v1/orgs/members")
    assert listing.status_code == 200
    body = listing.json()
    pending_emails = {i["email"] for i in body["pending_invites"]}
    assert "pending@test.io" in pending_emails
    assert len(body["members"]) == 2  # owner + teammate


async def test_accept_invite_existing_user(auth_client):
    """An existing user accepts an invite for their own email with Bearer auth."""
    invite_resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "owner@test.io", "role": "admin"}
    )
    # owner@test.io is already a member -> 400; use a fresh email instead.
    assert invite_resp.status_code == 400

    invite_resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "veteran@test.io", "role": "admin"}
    )
    assert invite_resp.status_code == 201
    token = invite_resp.json()["token"]

    veteran = await _register_extra_client("veteran@test.io", "Veteran Org")
    try:
        accept = await veteran.post(
            "/api/v1/auth/accept-invite", json={"token": token}
        )
        assert accept.status_code == 200, accept.text
        # Veteran now has two memberships; /auth/me still resolves their first.
        me = await veteran.get("/api/v1/auth/me")
        assert me.status_code == 200

        # The owner's member list now includes the veteran as admin.
        listing = await auth_client.get("/api/v1/orgs/members")
        emails = {m["email"]: m["role"] for m in listing.json()["members"]}
        assert emails.get("veteran@test.io") == "admin"
    finally:
        await veteran.aclose()


async def test_api_key_crud_and_x_api_key_auth(auth_client):
    # Create: raw key returned exactly once, with the pg_live_ prefix.
    created = await auth_client.post("/api/v1/api-keys", json={"name": "CI key"})
    assert created.status_code == 201, created.text
    body = created.json()
    raw_key = body["key"]
    assert raw_key.startswith("pg_live_")
    assert body["name"] == "CI key"
    assert "hashed_key" not in body

    # List: only the prefix hint, never the hash or the raw key.
    listed = await auth_client.get("/api/v1/api-keys")
    assert listed.status_code == 200
    entries = listed.json()
    assert len(entries) == 1
    assert entries[0]["key_prefix"] and raw_key.startswith(entries[0]["key_prefix"])
    assert entries[0]["last_used_at"] is None
    assert "hashed_key" not in entries[0] and "key" not in entries[0]

    # Authenticated request with X-API-Key only (no Bearer) works.
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as keyed:
        keyed.headers["X-API-Key"] = raw_key
        monitors = await keyed.get("/api/v1/monitors")
        assert monitors.status_code == 200

        # last_used_at is stamped after use.
        after = await auth_client.get("/api/v1/api-keys")
        assert after.json()[0]["last_used_at"] is not None

        # Invalid key -> 401.
        keyed.headers["X-API-Key"] = "pg_live_totally-invalid"
        bad = await keyed.get("/api/v1/monitors")
        assert bad.status_code == 401

    # Delete -> 204, and the key stops working.
    deleted = await auth_client.delete(f"/api/v1/api-keys/{body['id']}")
    assert deleted.status_code == 204
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as keyed:
        keyed.headers["X-API-Key"] = raw_key
        gone = await keyed.get("/api/v1/monitors")
        assert gone.status_code == 401

    # Deleting a missing key -> 404.
    missing = await auth_client.delete("/api/v1/api-keys/99999")
    assert missing.status_code == 404


async def test_slack_alert_payload_format():
    payload = {
        "event": "incident.opened",
        "incident": {
            "id": 7,
            "title": "API is down",
            "severity": "critical",
            "status": "investigating",
            "monitor": {"id": 3, "name": "API Prod"},
        },
    }
    msg = worker.build_slack_payload("incident.opened", payload)
    assert msg["text"] == (
        "[PulseGrid] Incident OPENED: API is down "
        "(severity: critical, monitor: API Prod)"
    )
    resolved = worker.build_slack_payload("incident.resolved", payload)
    assert resolved["text"].startswith("[PulseGrid] Incident RESOLVED:")
    assert "API Prod" in resolved["text"]


async def test_alert_dispatch_on_incident_lifecycle(auth_client, monkeypatch):
    # Capture Slack deliveries instead of hitting the network.
    sent: list[tuple[str, dict]] = []

    async def fake_send(url, payload):
        sent.append((url, payload))
        return True

    monkeypatch.setattr(worker, "send_slack_alert", fake_send)

    # Configure a Slack channel (and an email channel for the log-only path).
    slack = await auth_client.post(
        "/api/v1/alert-channels",
        json={
            "type": "slack",
            "config": {"webhook_url": "https://hooks.slack.com/services/TEST"},
        },
    )
    assert slack.status_code == 201, slack.text
    email = await auth_client.post(
        "/api/v1/alert-channels",
        json={"type": "email", "config": {"emails": ["oncall@test.io"]}},
    )
    assert email.status_code == 201

    # Invalid channel configs are rejected.
    bad = await auth_client.post(
        "/api/v1/alert-channels",
        json={"type": "slack", "config": {"webhook_url": "http://insecure"}},
    )
    assert bad.status_code == 422

    # A monitor going down opens an incident -> Slack alert dispatched.
    probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    probe.bind(("127.0.0.1", 0))
    port = probe.getsockname()[1]
    probe.close()  # nothing listens -> deterministic DOWN
    monitor = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Alerted DB", "url": f"127.0.0.1:{port}", "monitor_type": "tcp"},
    )
    assert monitor.status_code == 201
    checked = await auth_client.post(
        f"/api/v1/monitors/{monitor.json()['id']}/check-now"
    )
    assert checked.status_code == 200
    assert checked.json()["status"] == "down"

    assert len(sent) == 1
    url, msg = sent[0]
    assert url == "https://hooks.slack.com/services/TEST"
    assert "OPENED" in msg["text"]
    assert "Alerted DB" in msg["text"]

    # Manually resolving the incident dispatches a RESOLVED alert too.
    incidents = await auth_client.get("/api/v1/incidents")
    incident_id = incidents.json()[0]["id"]
    resolved = await auth_client.patch(
        f"/api/v1/incidents/{incident_id}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200
    assert len(sent) == 2
    assert "RESOLVED" in sent[1][1]["text"]

    # Deactivating the channel silences further alerts.
    patched = await auth_client.patch(
        f"/api/v1/alert-channels/{slack.json()['id']}", json={"is_active": False}
    )
    assert patched.status_code == 200
    reopened = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor.json()["id"], "title": "Quiet incident"},
    )
    assert reopened.status_code == 201
    assert len(sent) == 2  # no new dispatch

    # Delete the channel; listing reflects it.
    deleted = await auth_client.delete(
        f"/api/v1/alert-channels/{slack.json()['id']}"
    )
    assert deleted.status_code == 204
    remaining = await auth_client.get("/api/v1/alert-channels")
    assert len(remaining.json()) == 1
    assert remaining.json()[0]["type"] == "email"


# --- V2.4: rate limiting on /api/v1/auth/* ----------------------------------
async def test_auth_rate_limit_enforced_with_in_memory_counter(monkeypatch, client):
    from app.core import ratelimit

    # Swap the Redis-backed limiter for an in-memory counter with a small
    # limit, so enforcement is verified deterministically without Redis.
    monkeypatch.setattr(
        ratelimit,
        "_limiter",
        ratelimit.InMemoryRateLimiter(limit=3, window_seconds=60),
    )
    # Freeze time (see test_v6_subscribers): epoch-aligned fixed
    # windows reset the counter if requests straddle a boundary.
    monkeypatch.setattr(ratelimit.time, "time", lambda: 1_700_000_100.0)

    payload = {"email": "nobody@test.io", "password": "wrongpass"}

    async def probe(headers=None):
        return await client.post(
            "/api/v1/auth/login", json=payload, headers=headers
        )

    # The first `limit` requests pass through to the route (unknown user → 401).
    for _ in range(3):
        resp = await probe()
        assert resp.status_code == 401

    # Beyond the limit: 429 with a Retry-After header, rejected at the
    # middleware before the route runs.
    blocked = await probe()
    assert blocked.status_code == 429
    retry_after = int(blocked.headers["retry-after"])
    assert 1 <= retry_after <= 60

    # A spoofed X-Forwarded-For from the (untrusted) direct peer does NOT
    # mint a fresh bucket: forwarding headers are honoured only when the
    # peer is a configured trusted proxy (issue #68).
    spoofed = await probe(headers={"X-Forwarded-For": "203.0.113.9"})
    assert spoofed.status_code == 429

    # The original IP is still blocked within the same window.
    still_blocked = await probe()
    assert still_blocked.status_code == 429


async def test_rate_limit_fails_open_when_counter_backend_errors(monkeypatch, client):
    from app.core import ratelimit

    class BrokenLimiter:
        async def hit(self, key: str) -> tuple[bool, int]:
            raise RuntimeError("counter backend unavailable")

    monkeypatch.setattr(ratelimit, "_limiter", BrokenLimiter())

    resp = await client.post(
        "/api/v1/auth/login",
        json={"email": "nobody@test.io", "password": "wrongpass"},
    )
    # The middleware fails open: the request is processed, not rejected.
    assert resp.status_code == 401


async def test_redis_rate_limiter_fails_open_without_redis():
    from app.core.ratelimit import RedisRateLimiter

    limiter = RedisRateLimiter(
        limit=1, window_seconds=60, redis_url="redis://127.0.0.1:1/0"
    )
    # Dead port: every hit must degrade to "allow" instead of raising, and
    # the circuit breaker must keep subsequent requests cheap.
    for _ in range(3):
        allowed, retry_after = await limiter.hit("auth:203.0.113.1")
        assert allowed is True
        assert retry_after == 0


# --- V3.3: status page v2 — subscribers, badge, daily buckets, branding ----------
async def _seed_check(monitor_id: int, status: str, when: datetime) -> None:
    """Insert a check result directly (naive UTC — SQLite strips tz on bind)."""
    from app.core.database import AsyncSessionLocal
    from app.models import CheckResult

    async with AsyncSessionLocal() as db:
        db.add(
            CheckResult(
                monitor_id=monitor_id,
                status=status,
                latency_ms=10,
                status_code=200 if status == "up" else None,
                checked_at=when.replace(tzinfo=None),
            )
        )
        await db.commit()


async def _get_subscriber(email: str):
    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal
    from app.models import StatusSubscriber

    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == email)
        )


async def _pin_unsubscribe_token(email: str, plaintext: str):
    """#418: the row holds only the digest, so pin a known plaintext's digest.

    Tests present the plaintext through the unsubscribe endpoints, the way a
    recipient would from the link printed in an incident email.
    """
    from sqlalchemy import select

    from app.core.database import AsyncSessionLocal
    from app.core.security import hash_unsubscribe_token
    from app.models import StatusSubscriber

    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == email)
        )
        assert row is not None
        row.unsubscribe_token = hash_unsubscribe_token(plaintext)
        await db.commit()


async def test_status_subscribe_unsubscribe_flow(auth_client, emailed_confirm_token):
    # Unknown slug -> 404.
    resp = await auth_client.post(
        "/api/v1/status/nope/subscribe", json={"email": "sub@test.io"}
    )
    assert resp.status_code == 404

    # Invalid email -> 422.
    resp = await auth_client.post(
        "/api/v1/status/test-org/subscribe", json={"email": "not-an-email"}
    )
    assert resp.status_code == 422

    # First subscribe -> 201 (email is lowercased) and PENDING until the
    # address owner confirms via the emailed link (issue #98 double opt-in).
    resp = await auth_client.post(
        "/api/v1/status/test-org/subscribe", json={"email": "Sub@Test.io"}
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "confirmation_sent"

    # Neither token lives in the DB in usable form (#403, #418): both rows
    # hold digests, so pin a known unsubscribe plaintext and present it the
    # way a recipient would from the link printed in an incident email. The
    # confirmation token's presentable value comes out of the mail instead.
    sub = await _get_subscriber("sub@test.io")
    assert sub is not None
    assert sub.is_active is False
    token = "sub-unsubscribe-plaintext"
    await _pin_unsubscribe_token("sub@test.io", token)
    assert sub.confirm_token

    # Confirming activates the subscription.
    resp = await auth_client.get(
        "/api/v1/status/test-org/subscribe/confirm",
        params={"token": emailed_confirm_token("sub@test.io")},
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "confirmed"
    assert (await _get_subscriber("sub@test.io")).is_active is True

    # Duplicate subscribe -> 200 already_subscribed.
    resp = await auth_client.post(
        "/api/v1/status/test-org/subscribe", json={"email": "sub@test.io"}
    )
    assert resp.status_code == 200
    assert resp.json()["status"] == "already_subscribed"

    # Unknown token -> 404.
    resp = await auth_client.get(
        "/api/v1/status/test-org/unsubscribe", params={"token": "bogus"}
    )
    assert resp.status_code == 404

    # Unsubscribe -> 200, row deactivated.
    resp = await auth_client.get(
        "/api/v1/status/test-org/unsubscribe", params={"token": token}
    )
    assert resp.status_code == 200
    sub = await _get_subscriber("sub@test.io")
    assert sub.is_active is False

    # Unsubscribe again with the same token is idempotent.
    resp = await auth_client.get(
        "/api/v1/status/test-org/unsubscribe", params={"token": token}
    )
    assert resp.status_code == 200

    # Re-subscribe does NOT silently reactivate the opt-out (issue #98):
    # same row + same token, still pending, fresh confirmation issued.
    resp = await auth_client.post(
        "/api/v1/status/test-org/subscribe", json={"email": "sub@test.io"}
    )
    assert resp.status_code == 201
    assert resp.json()["status"] == "confirmation_sent"
    sub = await _get_subscriber("sub@test.io")
    assert sub.is_active is False
    from app.core.security import hash_unsubscribe_token

    assert sub.unsubscribe_token == hash_unsubscribe_token(token)
    assert sub.confirm_token


async def test_status_subscribe_endpoint_is_rate_limited(monkeypatch, client):
    from app.core import ratelimit

    monkeypatch.setattr(
        ratelimit, "_limiter", ratelimit.InMemoryRateLimiter(limit=2, window_seconds=60)
    )
    # Freeze time (see test_auth_rate_limit...): no window rollover.
    monkeypatch.setattr(ratelimit.time, "time", lambda: 1_700_000_100.0)
    # The page itself and the badge stay unlimited.
    for _ in range(4):
        assert (await client.get("/api/v1/status/test-org")).status_code == 404
    for _ in range(4):
        assert (
            await client.get("/api/v1/status/test-org/badge.svg")
        ).status_code == 404
    # Subscribe/unsubscribe ARE limited: third hit in the window -> 429.
    codes = [
        (
            await client.post(
                "/api/v1/status/test-org/subscribe", json={"email": "x@y.io"}
            )
        ).status_code
        for _ in range(3)
    ]
    assert codes == [404, 404, 429]


async def test_status_badge_svg(auth_client):
    # No monitors -> gray "No Data" badge.
    resp = await auth_client.get("/api/v1/status/test-org/badge.svg")
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("image/svg+xml")
    assert resp.headers["cache-control"] == "max-age=60"
    assert resp.text.startswith("<svg")
    assert "PulseGrid" in resp.text
    assert "No Data" in resp.text

    # Healthy monitor with 24h up-checks -> uptime percentage badge.
    mon = await _create_monitor(auth_client)
    now = datetime.now(UTC)
    await _seed_check(mon["id"], "up", now - timedelta(minutes=5))
    await _seed_check(mon["id"], "up", now - timedelta(minutes=10))
    from app.core.database import AsyncSessionLocal
    from app.models import Monitor

    async with AsyncSessionLocal() as db:
        m = await db.get(Monitor, mon["id"])
        m.last_status = "up"
        await db.commit()

    resp = await auth_client.get("/api/v1/status/test-org/badge.svg")
    assert resp.status_code == 200
    assert "100.0% uptime" in resp.text

    # Open critical incident -> "Major Outage" badge.
    inc = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": mon["id"], "title": "Outage", "severity": "critical"},
    )
    assert inc.status_code == 201
    resp = await auth_client.get("/api/v1/status/test-org/badge.svg")
    assert "Major Outage" in resp.text


async def test_status_badge_down_beats_degraded(auth_client):
    # Issue #176: with no open incidents, the badge must rank a down
    # monitor above a degraded one — the worst component wins, matching
    # the _WORST_RANK ordering (down=2 > degraded=1) used elsewhere.
    mon_down = await _create_monitor(
        auth_client, name="Down Mon", url="https://down.example.com"
    )
    mon_deg = await _create_monitor(
        auth_client, name="Degraded Mon", url="https://deg.example.com"
    )
    from app.core.database import AsyncSessionLocal
    from app.models import Monitor

    async with AsyncSessionLocal() as db:
        m1 = await db.get(Monitor, mon_down["id"])
        m1.last_status = "down"
        m2 = await db.get(Monitor, mon_deg["id"])
        m2.last_status = "degraded"
        await db.commit()

    resp = await auth_client.get("/api/v1/status/test-org/badge.svg")
    assert resp.status_code == 200
    # Worst status wins: Major Outage, never Degraded.
    assert "Major Outage" in resp.text
    assert "Degraded" not in resp.text

    # Degraded-only (no down monitor) still renders Degraded — the fix
    # must not collapse every non-up status into Major Outage.
    async with AsyncSessionLocal() as db:
        m1 = await db.get(Monitor, mon_down["id"])
        m1.last_status = "up"
        await db.commit()
    resp = await auth_client.get("/api/v1/status/test-org/badge.svg")
    assert resp.status_code == 200
    assert "Degraded" in resp.text
    assert "Major Outage" not in resp.text


async def test_status_daily_buckets(auth_client):
    mon = await _create_monitor(auth_client, name="API")
    today = datetime.now(UTC).date()
    noon = timedelta(hours=12)
    # Today: 3 up. Yesterday: 2 up + 1 down. Five days ago: 1 degraded.
    await _seed_check(mon["id"], "up", datetime.combine(today, datetime.min.time()) + noon)
    await _seed_check(mon["id"], "up", datetime.combine(today, datetime.min.time()) + noon + timedelta(minutes=1))
    await _seed_check(mon["id"], "up", datetime.combine(today, datetime.min.time()) + noon + timedelta(minutes=2))
    yesterday = today - timedelta(days=1)
    await _seed_check(mon["id"], "up", datetime.combine(yesterday, datetime.min.time()) + noon)
    await _seed_check(mon["id"], "up", datetime.combine(yesterday, datetime.min.time()) + noon + timedelta(minutes=1))
    await _seed_check(mon["id"], "down", datetime.combine(yesterday, datetime.min.time()) + noon + timedelta(minutes=2))
    old = today - timedelta(days=5)
    await _seed_check(mon["id"], "degraded", datetime.combine(old, datetime.min.time()) + noon)

    resp = await auth_client.get("/api/v1/status/test-org")
    assert resp.status_code == 200
    monitors = [m for m in resp.json()["monitors"] if m["name"] == "API"]
    assert len(monitors) == 1
    buckets = monitors[0]["daily_buckets"]
    assert len(buckets) == 90
    assert buckets[-1]["date"] == str(today)
    assert buckets[0]["date"] == str(today - timedelta(days=89))

    by_day = {b["date"]: b for b in buckets}
    # Worst-of-day aggregation: down beats up.
    assert by_day[str(today)] == {"date": str(today), "status": "up", "checks": 3, "downs": 0}
    assert by_day[str(yesterday)] == {"date": str(yesterday), "status": "down", "checks": 3, "downs": 1}
    assert by_day[str(old)] == {"date": str(old), "status": "degraded", "checks": 1, "downs": 0}
    # Untouched day -> "none" placeholder.
    assert by_day[str(today - timedelta(days=2))] == {
        "date": str(today - timedelta(days=2)),
        "status": "none",
        "checks": 0,
        "downs": 0,
    }


async def test_status_page_branding_and_org_update(auth_client):
    # Default branding on the public page.
    resp = await auth_client.get("/api/v1/status/test-org")
    body = resp.json()
    assert body["brand_color"] == "#10b981"
    assert body["logo_url"] is None
    assert body["announcement_banner"] is None

    # Update via org settings; read back through both endpoints.
    resp = await auth_client.patch(
        "/api/v1/orgs/current",
        json={
            "brand_color": "#ff0000",
            "logo_url": "https://example.com/logo.png",
            "announcement_banner": "Maintenance Sunday 02:00 UTC",
        },
    )
    assert resp.status_code == 200
    assert resp.json()["brand_color"] == "#ff0000"

    resp = await auth_client.get("/api/v1/status/test-org")
    body = resp.json()
    assert body["brand_color"] == "#ff0000"
    assert body["logo_url"] == "https://example.com/logo.png"
    assert body["announcement_banner"] == "Maintenance Sunday 02:00 UTC"

    # Invalid brand color -> 422.
    resp = await auth_client.patch(
        "/api/v1/orgs/current", json={"brand_color": "#zzz"}
    )
    assert resp.status_code == 422

    # Empty string clears a branding field.
    resp = await auth_client.patch(
        "/api/v1/orgs/current", json={"announcement_banner": ""}
    )
    assert resp.status_code == 200
    assert resp.json()["announcement_banner"] is None


async def test_incident_open_resolve_notifies_status_subscribers(
    auth_client, monkeypatch, emailed_confirm_token
):
    sent: list[tuple[list[str], str, str]] = []

    async def fake_send(to_addrs, subject, body):
        sent.append((list(to_addrs), subject, body))
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)

    await auth_client.post(
        "/api/v1/status/test-org/subscribe", json={"email": "ops@test.io"}
    )
    # Issue #98: email subscriptions are pending until confirmed — confirm
    # so this test's incident fan-out expectations hold. #403: the link's
    # token is only in the mail, the row holds its digest.
    pending = await _get_subscriber("ops@test.io")
    assert pending is not None and pending.is_active is False
    confirm = await auth_client.get(
        "/api/v1/status/test-org/subscribe/confirm",
        params={"token": emailed_confirm_token("ops@test.io")},
    )
    assert confirm.status_code == 200, confirm.text
    mon = await _create_monitor(auth_client)
    inc = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": mon["id"], "title": "DB down", "severity": "major"},
    )
    assert inc.status_code == 201
    resolved = await auth_client.patch(
        f"/api/v1/incidents/{inc.json()['id']}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200

    subjects = [s for _, s, _ in sent]
    assert any("OPENED" in s and "DB down" in s for s in subjects)
    assert any("RESOLVED" in s and "DB down" in s for s in subjects)
    for to_addrs, _, body in sent:
        assert "ops@test.io" in to_addrs
        assert "/status/test-org" in body


# --- V3.4: audit logs & SLA report export -----------------------------------------
async def test_audit_logs_record_key_mutations(auth_client):
    """Every audited mutation must leave exactly one row, atomically with it."""
    mon = await _create_monitor(auth_client, name="Audit Target")
    monitor_id = mon["id"]

    # Invite create + teammate accept (separate client: new-user flow).
    resp = await auth_client.post(
        "/api/v1/orgs/invites",
        json={"email": "auditee@test.io", "role": "member"},
    )
    assert resp.status_code == 201
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as auditee:
        accept = await auditee.post(
            "/api/v1/auth/accept-invite",
            json={
                "token": resp.json()["token"],
                "password": "auditeepass1",
                "name": "Audit EE",
            },
        )
        assert accept.status_code == 200, accept.text

    # API key create + revoke.
    resp = await auth_client.post("/api/v1/api-keys", json={"name": "ci-key"})
    assert resp.status_code == 201
    key_id = resp.json()["id"]
    assert (
        await auth_client.delete(f"/api/v1/api-keys/{key_id}")
    ).status_code == 204

    # Alert channel create + delete.
    resp = await auth_client.post(
        "/api/v1/alert-channels",
        json={
            "type": "slack",
            "config": {"webhook_url": "https://hooks.slack.com/services/T0/B0/x"},
        },
    )
    assert resp.status_code == 201
    channel_id = resp.json()["id"]
    assert (
        await auth_client.delete(f"/api/v1/alert-channels/{channel_id}")
    ).status_code == 204

    # Maintenance window create + delete.
    now = datetime.now(UTC)
    resp = await auth_client.post(
        "/api/v1/maintenance-windows",
        json={
            "title": "DB migration",
            "starts_at": now.isoformat(),
            "ends_at": (now + timedelta(hours=2)).isoformat(),
        },
    )
    assert resp.status_code == 201
    window_id = resp.json()["id"]
    assert (
        await auth_client.delete(f"/api/v1/maintenance-windows/{window_id}")
    ).status_code == 204

    # Org settings update.
    resp = await auth_client.patch("/api/v1/orgs/current", json={"name": "Audit Org"})
    assert resp.status_code == 200

    # Monitor delete (last, so the full trail is in order).
    assert (
        await auth_client.delete(f"/api/v1/monitors/{monitor_id}")
    ).status_code == 204

    resp = await auth_client.get("/api/v1/audit-logs", params={"limit": 100})
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 11
    actions = {item["action"] for item in body["items"]}
    assert actions == {
        "monitor.create",
        "monitor.delete",
        "invite.create",
        "invite.accept",
        "api_key.create",
        "api_key.revoke",
        "alert_channel.create",
        "alert_channel.delete",
        "maintenance_window.create",
        "maintenance_window.delete",
        "org.update",
    }

    # Creates carry actor attribution and the new row's PK.
    create_row = next(i for i in body["items"] if i["action"] == "monitor.create")
    assert create_row["actor_user_id"] is not None
    assert create_row["resource_type"] == "monitor"
    assert create_row["resource_id"] == str(monitor_id)
    assert create_row["metadata"]["name"] == "Audit Target"
    assert create_row["metadata"]["method"] == "GET"

    # org.update records which fields changed (field names only — no values).
    org_row = next(i for i in body["items"] if i["action"] == "org.update")
    assert org_row["metadata"]["fields"] == ["name"]

    # Alert channel rows must never leak the webhook URL (it is a secret).
    for action in ("alert_channel.create", "alert_channel.delete"):
        row = next(i for i in body["items"] if i["action"] == action)
        assert row["metadata"] == {"type": "slack"}


async def test_audit_logs_rbac(auth_client):
    """GET /audit-logs is owner/admin only — member/viewer gets 403."""
    # Owner may list.
    assert (await auth_client.get("/api/v1/audit-logs")).status_code == 200

    async def join_and_check(email: str, role: str, expected: int) -> None:
        resp = await auth_client.post(
            "/api/v1/orgs/invites", json={"email": email, "role": role}
        )
        assert resp.status_code == 201, resp.text
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://testserver"
        ) as user:
            accept = await user.post(
                "/api/v1/auth/accept-invite",
                json={"token": resp.json()["token"], "password": "joinpass123"},
            )
            assert accept.status_code == 200, accept.text
            user.headers["Authorization"] = (
                f"Bearer {accept.json()['access_token']}"
            )
            got = await user.get("/api/v1/audit-logs")
            assert got.status_code == expected, f"{role}: {got.status_code}"

    await join_and_check("member-a@test.io", "member", 403)
    await join_and_check("admin-a@test.io", "admin", 200)


async def test_audit_log_filters_and_pagination(auth_client):
    # 3 monitor.create rows (free plan allows exactly 3) + 1 org.update.
    for i in range(3):
        await _create_monitor(auth_client, name=f"Filter M{i}")
    resp = await auth_client.patch(
        "/api/v1/orgs/current", json={"name": "Test Org Renamed"}
    )
    assert resp.status_code == 200

    resp = await auth_client.get("/api/v1/audit-logs", params={"limit": 200})
    assert resp.json()["total"] == 4

    # Action filter is exact-match.
    resp = await auth_client.get(
        "/api/v1/audit-logs", params={"action": "monitor.create"}
    )
    body = resp.json()
    assert body["total"] == 3
    assert all(i["action"] == "monitor.create" for i in body["items"])

    # Resource-type filter.
    resp = await auth_client.get(
        "/api/v1/audit-logs", params={"resource_type": "organization"}
    )
    body = resp.json()
    assert body["total"] == 1
    assert body["items"][0]["action"] == "org.update"

    # Unknown action -> empty page, zero total.
    resp = await auth_client.get(
        "/api/v1/audit-logs", params={"action": "monitor.patch"}
    )
    assert resp.json()["total"] == 0

    # Pagination: two disjoint pages covering everything, newest first.
    p1 = (
        await auth_client.get(
            "/api/v1/audit-logs", params={"limit": 2, "offset": 0}
        )
    ).json()
    p2 = (
        await auth_client.get(
            "/api/v1/audit-logs", params={"limit": 2, "offset": 2}
        )
    ).json()
    assert p1["total"] == p2["total"] == 4
    ids1 = {i["id"] for i in p1["items"]}
    ids2 = {i["id"] for i in p2["items"]}
    assert len(ids1) == 2 and len(ids2) == 2
    assert not (ids1 & ids2)
    assert p1["items"][0]["id"] > p1["items"][1]["id"]


async def test_sla_report_csv_and_json(auth_client):
    mon = await _create_monitor(auth_client, name="SLA Target")
    now = datetime.now(UTC)
    # 3 up + 1 down inside the window (default interval: 60s).
    for minutes_ago in (5, 10, 15):
        await _seed_check(mon["id"], "up", now - timedelta(minutes=minutes_ago))
    await _seed_check(mon["id"], "down", now - timedelta(minutes=20))
    # A check outside the 30-day window must not count.
    await _seed_check(mon["id"], "down", now - timedelta(days=45))

    inc = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": mon["id"], "title": "SLA blip", "severity": "major"},
    )
    assert inc.status_code == 201

    # JSON format: per-monitor math + summary.
    resp = await auth_client.get(
        "/api/v1/reports/sla", params={"days": 30, "format": "json"}
    )
    assert resp.status_code == 200
    report = resp.json()
    assert report["org_slug"] == "test-org"
    assert report["days"] == 30
    row = next(m for m in report["monitors"] if m["name"] == "SLA Target")
    assert row["total_checks"] == 4
    assert row["uptime_percent"] == 75.0
    # 1 down check × 60s interval = 1.0 minute of estimated downtime.
    assert row["downtime_minutes"] == 1.0
    assert row["incident_count"] == 1
    assert report["summary"]["monitor_count"] == 1
    assert report["summary"]["avg_uptime_percent"] == 75.0
    assert report["summary"]["total_incidents"] == 1

    # CSV format: attachment download with header, monitor row and summary.
    resp = await auth_client.get(
        "/api/v1/reports/sla", params={"days": 30, "format": "csv"}
    )
    assert resp.status_code == 200
    assert resp.headers["content-type"].startswith("text/csv")
    assert (
        resp.headers["content-disposition"]
        == 'attachment; filename="sla-report-test-org-30d.csv"'
    )
    lines = resp.text.strip().splitlines()
    assert (
        lines[0]
        == "monitor_id,name,total_checks,uptime_percent,downtime_minutes,incident_count"
    )
    assert any(
        line.startswith(f"{mon['id']},SLA Target,4,75.0,1.0,1") for line in lines
    )
    assert any(line.startswith("summary,") for line in lines)

    # Query validation.
    assert (
        await auth_client.get("/api/v1/reports/sla", params={"days": 0})
    ).status_code == 422
    assert (
        await auth_client.get(
            "/api/v1/reports/sla", params={"format": "xml"}
        )
    ).status_code == 422
