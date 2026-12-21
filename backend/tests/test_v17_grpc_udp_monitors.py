"""V17 Phase 1: gRPC + UDP synthetic monitors.

Covers the two new monitor types end to end:

- Create/update validation (host:port shape, ``Service/Method`` shape,
  the clearing convention between grpc/udp/http/tcp/dns, probe-agent
  rejection, save-time SSRF guards), and the ``udp_payload`` masking
  for non-writer reads.
- The worker checks against *real* in-process servers: a generic
  ``grpc.aio.server()`` (OK + UNAVAILABLE handlers) and a real
  ``asyncio`` datagram echo server, plus the ``_udp_exchange`` seam,
  SSRF pinning failures, invalid targets, degraded thresholds, and
  ``execute_check`` dispatch.
- The check-now path persisting results and opening incidents.
- Foreign-org isolation, member RBAC (403 on writes, masked payload
  on reads), and anonymous 401s.
- Config-as-code import/export round-tripping the new fields.
"""
import asyncio

import grpc
import grpc.aio as grpc_aio
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient

from app import worker
from app.core.config import settings
from app.core.ssrf import SSRFBlocked
from app.main import app
from app.models import Monitor

MONITORS = "/api/v1/monitors"
CONFIG = "/api/v1/config"


# --- Helpers ------------------------------------------------------------------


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


async def _member_client(auth_client) -> AsyncClient:
    """A read-only member of ``auth_client``'s org, via the invite flow."""
    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "v17-member@test.io", "role": "member"}
    )
    assert invite.status_code == 201, invite.text
    member = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await member.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": invite.json()["token"],
            "password": "memberpass1",
            "name": "V17 Member",
        },
    )
    assert accept.status_code == 200, accept.text
    member.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return member


def _grpc_payload(url="127.0.0.1:50051", **overrides) -> dict:
    payload = {
        "name": "gRPC health",
        "url": url,
        "monitor_type": "grpc",
        "grpc_method": "health.v1.Health/Check",
    }
    payload.update(overrides)
    return payload


def _udp_payload(url="127.0.0.1:5353", **overrides) -> dict:
    payload = {"name": "UDP ping", "url": url, "monitor_type": "udp"}
    payload.update(overrides)
    return payload


async def _create(auth_client, payload) -> dict:
    resp = await auth_client.post(MONITORS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _grpc_monitor(url="127.0.0.1:50051", **overrides) -> Monitor:
    """An unattached Monitor row for direct worker-level tests."""
    base = dict(
        id=1,
        org_id=1,
        name="gRPC Test",
        url=url,
        method="GET",
        expected_status=200,
        monitor_type="grpc",
        timeout_ms=10000,
        grpc_method="health.v1.Health/Check",
        grpc_use_tls=False,
        udp_payload=None,
        udp_expected_response=None,
        degraded_threshold_ms=None,
    )
    base.update(overrides)
    return Monitor(**base)


def _udp_monitor(url="127.0.0.1:5353", **overrides) -> Monitor:
    base = dict(
        id=2,
        org_id=1,
        name="UDP Test",
        url=url,
        method="GET",
        expected_status=200,
        monitor_type="udp",
        timeout_ms=10000,
        grpc_method=None,
        grpc_use_tls=None,
        udp_payload="ping",
        udp_expected_response=None,
        degraded_threshold_ms=None,
    )
    base.update(overrides)
    return Monitor(**base)


@pytest.fixture(autouse=True)
def _no_ssrf_block(monkeypatch):
    """Suite-wide conftest allows private targets; keep it that way here
    except in the tests that explicitly flip it off."""
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", True)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")


# --- Real servers ---------------------------------------------------------------


async def _ok_handler(request, context):
    return b"ok"


async def _unavailable_handler(request, context):
    await context.abort(grpc.StatusCode.UNAVAILABLE, "service unavailable")


async def _slow_handler(request, context):
    await asyncio.sleep(0.05)
    return b"ok"


@pytest_asyncio.fixture
async def grpc_server():
    """In-process generic-handler server: OK / UNAVAILABLE / slow methods."""
    handlers = grpc.method_handlers_generic_handler(
        "health.v1.Health",
        {
            "Check": grpc.unary_unary_rpc_method_handler(
                _ok_handler,
                request_deserializer=lambda b: b,
                response_serializer=lambda b: b,
            ),
            "Bad": grpc.unary_unary_rpc_method_handler(
                _unavailable_handler,
                request_deserializer=lambda b: b,
                response_serializer=lambda b: b,
            ),
            "Slow": grpc.unary_unary_rpc_method_handler(
                _slow_handler,
                request_deserializer=lambda b: b,
                response_serializer=lambda b: b,
            ),
        },
    )
    server = grpc_aio.server()
    server.add_generic_rpc_handlers((handlers,))
    port = server.add_insecure_port("[::]:0")
    assert port > 0
    await server.start()
    yield port
    await server.stop(grace=None)


class _EchoDatagramProtocol(asyncio.DatagramProtocol):
    def __init__(self, reply: bytes):
        self._reply = reply
        self.transport: asyncio.Transport | None = None

    def connection_made(self, transport) -> None:
        self.transport = transport

    def datagram_received(self, data: bytes, addr) -> None:
        assert self.transport is not None
        self.transport.sendto(self._reply, addr)


class _DropDatagramProtocol(asyncio.DatagramProtocol):
    def datagram_received(self, data: bytes, addr) -> None:  # pragma: no cover
        pass


@pytest_asyncio.fixture
async def udp_echo_server():
    """Real UDP server that answers every datagram with ``b"pong"``."""
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(
        lambda: _EchoDatagramProtocol(b"pong"), local_addr=("127.0.0.1", 0)
    )
    yield transport.get_extra_info("sockname")[1]
    transport.close()


@pytest_asyncio.fixture
async def udp_drop_server():
    """Real UDP server that silently drops every datagram."""
    loop = asyncio.get_running_loop()
    transport, _ = await loop.create_datagram_endpoint(
        lambda: _DropDatagramProtocol(), local_addr=("127.0.0.1", 0)
    )
    yield transport.get_extra_info("sockname")[1]
    transport.close()


# --- Create & validation: gRPC ---------------------------------------------------


async def test_create_grpc_monitor_persists_fields(auth_client):
    created = await _create(
        auth_client, _grpc_payload(grpc_use_tls=True, grpc_method="svc.v2/Call")
    )
    assert created["monitor_type"] == "grpc"
    assert created["grpc_method"] == "svc.v2/Call"
    assert created["grpc_use_tls"] is True
    assert created["udp_payload"] is None
    assert created["udp_expected_response"] is None


async def test_create_grpc_defaults_tls_unset(auth_client):
    # grpc_use_tls is nullable; unset means plaintext on the worker.
    created = await _create(auth_client, _grpc_payload())
    assert created["grpc_use_tls"] is None


@pytest.mark.parametrize(
    "url",
    [
        "127.0.0.1",  # no port
        "https://127.0.0.1:50051",  # scheme
        "127.0.0.1:50051/path",  # path
        "127.0.0.1:0",  # port out of range
        "127.0.0.1:99999",  # port out of range
        "127.0.0.1:notaport",
        "ho st:50051",  # whitespace
        "example.com:50051:extra",  # extra colon
    ],
)
async def test_create_grpc_monitor_invalid_target_422(auth_client, url):
    resp = await auth_client.post(MONITORS, json=_grpc_payload(url=url))
    assert resp.status_code == 422, resp.text
    assert "host:port" in resp.text


@pytest.mark.parametrize(
    "method",
    ["NoSlash", "/Method", "Service/", "", "has space/Method", "Svc/Meth od"],
)
async def test_create_grpc_monitor_invalid_method_422(auth_client, method):
    resp = await auth_client.post(
        MONITORS, json=_grpc_payload(grpc_method=method)
    )
    assert resp.status_code == 422, resp.text


async def test_create_grpc_monitor_missing_method_422(auth_client):
    payload = _grpc_payload()
    del payload["grpc_method"]
    resp = await auth_client.post(MONITORS, json=payload)
    assert resp.status_code == 422, resp.text


async def test_create_grpc_monitor_with_probe_agent_422(auth_client):
    resp = await auth_client.post(
        MONITORS, json=_grpc_payload(probe_agent_id=1)
    )
    assert resp.status_code == 422, resp.text
    assert "probe agent" in resp.text.lower()


# --- Create & validation: UDP ----------------------------------------------------


async def test_create_udp_monitor_persists_fields(auth_client):
    created = await _create(
        auth_client,
        _udp_payload(udp_payload="ping", udp_expected_response=" pong "),
    )
    assert created["monitor_type"] == "udp"
    assert created["udp_payload"] == "ping"
    assert created["udp_expected_response"] == "pong"  # stripped
    assert created["grpc_method"] is None
    assert created["grpc_use_tls"] is None


async def test_create_udp_monitor_blank_expected_means_any_reply(auth_client):
    created = await _create(auth_client, _udp_payload(udp_expected_response="  "))
    assert created["udp_expected_response"] is None
    defaulted = await _create(auth_client, _udp_payload(name="UDP default"))
    assert defaulted["udp_payload"] is None
    assert defaulted["udp_expected_response"] is None


@pytest.mark.parametrize(
    "url",
    [
        "127.0.0.1",  # no port
        "udp://127.0.0.1:5353",  # scheme
        "127.0.0.1:5353/extra",
        "127.0.0.1:0",
        "127.0.0.1:99999",
    ],
)
async def test_create_udp_monitor_invalid_target_422(auth_client, url):
    resp = await auth_client.post(MONITORS, json=_udp_payload(url=url))
    assert resp.status_code == 422, resp.text


async def test_create_udp_monitor_with_probe_agent_422(auth_client):
    resp = await auth_client.post(MONITORS, json=_udp_payload(probe_agent_id=1))
    assert resp.status_code == 422, resp.text


# --- Clearing conventions ---------------------------------------------------------


async def test_create_http_and_tcp_clear_grpc_udp_fields(auth_client):
    http = await _create(
        auth_client,
        {
            "name": "Web",
            "url": "https://example.com",
            "monitor_type": "http",
            "grpc_method": "svc/Call",
            "grpc_use_tls": True,
            "udp_payload": "ping",
            "udp_expected_response": "pong",
        },
    )
    assert http["grpc_method"] is None
    assert http["grpc_use_tls"] is None
    assert http["udp_payload"] is None
    assert http["udp_expected_response"] is None

    tcp = await _create(
        auth_client,
        {
            "name": "DB",
            "url": "db.example.com:5432",
            "monitor_type": "tcp",
            "grpc_method": "svc/Call",
            "udp_payload": "ping",
        },
    )
    assert tcp["grpc_method"] is None
    assert tcp["udp_payload"] is None


async def test_create_grpc_clears_udp_fields_and_vice_versa(auth_client):
    grpc_mon = await _create(
        auth_client, _grpc_payload(udp_payload="ping", udp_expected_response="pong")
    )
    assert grpc_mon["udp_payload"] is None
    assert grpc_mon["udp_expected_response"] is None

    udp_mon = await _create(
        auth_client, _udp_payload(grpc_method="svc/Call", grpc_use_tls=True)
    )
    assert udp_mon["grpc_method"] is None
    assert udp_mon["grpc_use_tls"] is None


# --- Save-time SSRF guards ----------------------------------------------------------


def _ssrf_strict(monkeypatch):
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")


async def test_create_grpc_private_target_blocked_when_ssrf_strict(auth_client, monkeypatch):
    _ssrf_strict(monkeypatch)
    resp = await auth_client.post(MONITORS, json=_grpc_payload(url="127.0.0.1:50051"))
    assert resp.status_code == 422, resp.text
    assert "SSRF" in resp.text


async def test_create_udp_private_target_blocked_when_ssrf_strict(auth_client, monkeypatch):
    _ssrf_strict(monkeypatch)
    resp = await auth_client.post(MONITORS, json=_udp_payload(url="10.0.0.1:5353"))
    assert resp.status_code == 422, resp.text
    assert "SSRF" in resp.text


async def test_create_grpc_public_target_allowed_when_ssrf_strict(auth_client, monkeypatch):
    _ssrf_strict(monkeypatch)
    # 8.8.8.8 is a public literal — validation passes without DNS.
    created = await _create(auth_client, _grpc_payload(url="8.8.8.8:50051"))
    assert created["url"] == "8.8.8.8:50051"


# --- Update validation ---------------------------------------------------------------


async def test_update_grpc_fields_and_clearing(auth_client):
    created = await _create(auth_client, _grpc_payload(grpc_use_tls=False))
    patched = await auth_client.patch(
        f"{MONITORS}/{created['id']}",
        json={"grpc_method": "svc.v2/Call", "grpc_use_tls": True},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["grpc_method"] == "svc.v2/Call"
    assert patched.json()["grpc_use_tls"] is True

    # udp fields patched onto a grpc monitor are cleared, not stored.
    again = await auth_client.patch(
        f"{MONITORS}/{created['id']}",
        json={"udp_payload": "ping", "udp_expected_response": "pong"},
    )
    assert again.status_code == 200, again.text
    assert again.json()["udp_payload"] is None
    assert again.json()["udp_expected_response"] is None


async def test_update_udp_fields_and_expected_clearing(auth_client):
    created = await _create(
        auth_client, _udp_payload(udp_payload="ping", udp_expected_response="pong")
    )
    patched = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"udp_expected_response": None}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["udp_expected_response"] is None
    # The patch did not carry udp_payload, so per the #227 submitted-field
    # policy the write response must not echo the stored payload back —
    # a writer GET reveals it, proving the row itself was untouched.
    assert patched.json()["udp_payload"] == "***"
    fetched = await auth_client.get(f"{MONITORS}/{created['id']}")
    assert fetched.json()["udp_payload"] == "ping"
    assert fetched.json()["udp_expected_response"] is None


async def test_update_invalid_grpc_and_udp_values_422(auth_client):
    grpc_mon = await _create(auth_client, _grpc_payload())
    assert (
        await auth_client.patch(
            f"{MONITORS}/{grpc_mon['id']}", json={"grpc_method": "NoSlash"}
        )
    ).status_code == 422
    assert (
        await auth_client.patch(
            f"{MONITORS}/{grpc_mon['id']}", json={"url": "127.0.0.1"}
        )
    ).status_code == 422
    # A patch that leaves the type alone is still revalidated against the
    # effective row.
    assert (
        await auth_client.patch(
            f"{MONITORS}/{grpc_mon['id']}", json={"grpc_method": "svc/Method"}
        )
    ).status_code == 200

    udp_mon = await _create(auth_client, _udp_payload())
    assert (
        await auth_client.patch(
            f"{MONITORS}/{udp_mon['id']}", json={"url": "https://x:53"}
        )
    ).status_code == 422


async def test_switching_types_clears_effective_row_fields(auth_client):
    grpc_mon = await _create(auth_client, _grpc_payload(grpc_use_tls=True))
    switched = await auth_client.patch(
        f"{MONITORS}/{grpc_mon['id']}",
        json={"monitor_type": "http", "url": "https://example.com"},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["grpc_method"] is None
    assert switched.json()["grpc_use_tls"] is None

    udp_mon = await _create(
        auth_client, _udp_payload(udp_payload="ping", udp_expected_response="pong")
    )
    switched = await auth_client.patch(
        f"{MONITORS}/{udp_mon['id']}",
        json={"monitor_type": "grpc", "url": "127.0.0.1:50051",
              "grpc_method": "svc/Call"},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["udp_payload"] is None
    assert switched.json()["udp_expected_response"] is None
    assert switched.json()["grpc_method"] == "svc/Call"


async def test_switching_to_grpc_or_udp_validates_effective_url(auth_client):
    # An HTTP monitor with a path cannot become grpc/udp (host:port only).
    pathed = await auth_client.post(
        MONITORS,
        json={
            "name": "Pathed web",
            "url": "https://example.com/health",
            "monitor_type": "http",
        },
    )
    assert pathed.status_code == 201, pathed.text
    assert (
        await auth_client.patch(
            f"{MONITORS}/{pathed.json()['id']}",
            json={"monitor_type": "grpc", "grpc_method": "svc/Call"},
        )
    ).status_code == 422
    assert (
        await auth_client.patch(
            f"{MONITORS}/{pathed.json()['id']}", json={"monitor_type": "udp"}
        )
    ).status_code == 422


# --- Worker: gRPC ----------------------------------------------------------------


async def test_grpc_check_up_against_real_server(grpc_server):
    result = await worker._grpc_check(_grpc_monitor(url=f"127.0.0.1:{grpc_server}"))
    assert result.status == "up", result.error_message
    assert result.status_code == 0  # grpc.StatusCode.OK
    assert result.latency_ms is not None and result.latency_ms >= 0
    assert result.error_message is None


async def test_grpc_check_unavailable_is_down_with_numeric_code(grpc_server):
    result = await worker._grpc_check(
        _grpc_monitor(url=f"127.0.0.1:{grpc_server}", grpc_method="health.v1.Health/Bad")
    )
    assert result.status == "down"
    assert result.status_code == 14  # grpc.StatusCode.UNAVAILABLE
    assert "UNAVAILABLE" in result.error_message
    assert "health.v1.Health/Bad" in result.error_message


async def test_grpc_check_missing_or_invalid_method_is_down():
    assert (await worker._grpc_check(_grpc_monitor(grpc_method=None))).status == "down"
    assert (await worker._grpc_check(_grpc_monitor(grpc_method="NoSlash"))).status == "down"
    result = await worker._grpc_check(_grpc_monitor(grpc_method=None))
    assert "grpc_method" in result.error_message
    assert result.latency_ms is None


async def test_grpc_check_invalid_target_is_down():
    result = await worker._grpc_check(_grpc_monitor(url="not-a-target"))
    assert result.status == "down"
    assert "Invalid gRPC target" in result.error_message
    assert result.latency_ms is None


async def test_grpc_check_ssrf_blocked_is_down(monkeypatch):
    async def blocked(host, port):
        raise SSRFBlocked("private target blocked")

    monkeypatch.setattr(worker, "validated_tcp_ip", blocked)
    result = await worker._grpc_check(_grpc_monitor())
    assert result.status == "down"
    assert "SSRFBlocked" in result.error_message


async def test_grpc_check_degraded_when_latency_exceeds_threshold(grpc_server):
    result = await worker._grpc_check(
        _grpc_monitor(
            url=f"127.0.0.1:{grpc_server}",
            grpc_method="health.v1.Health/Slow",
            degraded_threshold_ms=1,
        )
    )
    assert result.status == "degraded", result.error_message
    assert result.latency_ms is not None and result.latency_ms > 1


async def test_execute_check_dispatches_grpc(grpc_server):
    import httpx

    async with httpx.AsyncClient() as client:
        result = await worker.execute_check(
            client, _grpc_monitor(url=f"127.0.0.1:{grpc_server}")
        )
    assert result.status == "up", result.error_message


# --- Worker: UDP ------------------------------------------------------------------


async def test_udp_check_up_against_real_echo_server(udp_echo_server):
    result = await worker._udp_check(
        _udp_monitor(url=f"127.0.0.1:{udp_echo_server}", udp_expected_response="pong")
    )
    assert result.status == "up", result.error_message
    assert result.status_code is None
    assert result.error_message is None


async def test_udp_check_any_reply_counts_without_expected(udp_echo_server):
    result = await worker._udp_check(
        _udp_monitor(url=f"127.0.0.1:{udp_echo_server}", udp_expected_response=None)
    )
    assert result.status == "up", result.error_message


async def test_udp_check_expected_mismatch_is_down(monkeypatch):
    async def fake_exchange(host, port, payload, timeout):
        assert payload == b"ping"
        return b"some-other-reply"

    monkeypatch.setattr(worker, "_udp_exchange", fake_exchange)
    result = await worker._udp_check(_udp_monitor(udp_expected_response="pong"))
    assert result.status == "down"
    assert "did not contain" in result.error_message
    assert "pong" in result.error_message
    # The reply / payload must never be echoed in diagnostics.
    assert "some-other-reply" not in result.error_message
    assert "ping" not in result.error_message
    assert result.assertion_error == result.error_message


async def test_udp_check_timeout_is_down(monkeypatch):
    async def no_reply(host, port, payload, timeout):
        return None

    monkeypatch.setattr(worker, "_udp_exchange", no_reply)
    result = await worker._udp_check(_udp_monitor(timeout_ms=100))
    assert result.status == "down"
    assert "timed out" in result.error_message
    assert "no reply datagram" in result.error_message


async def test_udp_check_real_drop_server_times_out(udp_drop_server):
    result = await worker._udp_check(
        _udp_monitor(url=f"127.0.0.1:{udp_drop_server}", timeout_ms=200)
    )
    assert result.status == "down"
    assert "timed out" in result.error_message


async def test_udp_check_exchange_error_is_down(monkeypatch):
    async def broken(host, port, payload, timeout):
        raise OSError("boom")

    monkeypatch.setattr(worker, "_udp_exchange", broken)
    result = await worker._udp_check(_udp_monitor())
    assert result.status == "down"
    assert "OSError" in result.error_message


async def test_udp_check_invalid_target_is_down():
    result = await worker._udp_check(_udp_monitor(url="not-a-target"))
    assert result.status == "down"
    assert "Invalid UDP target" in result.error_message
    assert result.latency_ms is None


async def test_udp_check_ssrf_blocked_is_down(monkeypatch):
    async def blocked(host, port):
        raise SSRFBlocked("private target blocked")

    monkeypatch.setattr(worker, "validated_tcp_ip", blocked)
    result = await worker._udp_check(_udp_monitor())
    assert result.status == "down"
    assert "SSRFBlocked" in result.error_message


async def test_udp_check_degraded_when_latency_exceeds_threshold(monkeypatch):
    async def slow_exchange(host, port, payload, timeout):
        await asyncio.sleep(0.05)
        return b"pong"

    monkeypatch.setattr(worker, "_udp_exchange", slow_exchange)
    result = await worker._udp_check(
        _udp_monitor(udp_expected_response="pong", degraded_threshold_ms=1)
    )
    assert result.status == "degraded", result.error_message
    assert result.latency_ms is not None and result.latency_ms > 1


async def test_execute_check_dispatches_udp(udp_echo_server):
    import httpx

    async with httpx.AsyncClient() as client:
        result = await worker.execute_check(
            client, _udp_monitor(url=f"127.0.0.1:{udp_echo_server}")
        )
    assert result.status == "up", result.error_message


# --- Check-now end to end ----------------------------------------------------------


async def test_grpc_check_now_persists_up_result(auth_client, grpc_server):
    created = await _create(auth_client, _grpc_payload(url=f"127.0.0.1:{grpc_server}"))
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/check-now")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "up"
    assert resp.json()["status_code"] == 0


async def test_grpc_down_transition_opens_and_resolves_incident(
    auth_client, grpc_server
):
    created = await _create(
        auth_client,
        _grpc_payload(
            name="Fragile gRPC", url=f"127.0.0.1:{grpc_server}", grpc_method="health.v1.Health/Bad"
        ),
    )
    mid = created["id"]
    down = await auth_client.post(f"{MONITORS}/{mid}/check-now")
    assert down.status_code == 200, down.text
    assert down.json()["status"] == "down"
    assert down.json()["status_code"] == 14

    incidents = await auth_client.get("/api/v1/incidents")
    mine = [i for i in incidents.json() if i["title"] == "Fragile gRPC is down"]
    assert len(mine) == 1
    assert mine[0]["status"] != "resolved"

    await auth_client.patch(f"{MONITORS}/{mid}", json={"grpc_method": "health.v1.Health/Check"})
    up = await auth_client.post(f"{MONITORS}/{mid}/check-now")
    assert up.status_code == 200, up.text
    assert up.json()["status"] == "up"

    incidents = await auth_client.get("/api/v1/incidents")
    mine = [i for i in incidents.json() if i["title"] == "Fragile gRPC is down"]
    assert len(mine) == 1
    assert mine[0]["status"] == "resolved"
    assert mine[0]["resolved_at"] is not None


async def test_udp_check_now_against_echo_server(auth_client, udp_echo_server):
    created = await _create(
        auth_client,
        _udp_payload(
            url=f"127.0.0.1:{udp_echo_server}",
            udp_payload="ping",
            udp_expected_response="pong",
        ),
    )
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/check-now")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "up", resp.text


# --- Isolation, RBAC, masking, auth --------------------------------------------------


async def test_grpc_and_udp_foreign_org_isolated(auth_client):
    grpc_mon = await _create(auth_client, _grpc_payload())
    udp_mon = await _create(auth_client, _udp_payload())
    other = await _register_extra_client("v17-foreign@test.io", "V17 Foreign")

    for mid in (grpc_mon["id"], udp_mon["id"]):
        assert (await other.get(f"{MONITORS}/{mid}")).status_code == 404
        assert (
            await other.patch(f"{MONITORS}/{mid}", json={"timeout_ms": 5000})
        ).status_code == 404
        assert (await other.delete(f"{MONITORS}/{mid}")).status_code == 404
        assert (await other.post(f"{MONITORS}/{mid}/check-now")).status_code == 404

    listed = (await other.get(MONITORS)).json()
    assert all(m["id"] not in (grpc_mon["id"], udp_mon["id"]) for m in listed)
    assert (await auth_client.get(f"{MONITORS}/{grpc_mon['id']}")).status_code == 200


async def test_member_cannot_write_and_udp_payload_is_masked(auth_client):
    created = await _create(
        auth_client,
        _udp_payload(udp_payload="secret-ping", udp_expected_response="pong"),
    )
    # The writer (owner) sees the real payload on write responses.
    assert created["udp_payload"] == "secret-ping"

    member = await _member_client(auth_client)
    # Members may read, but the payload is masked for non-writer reads.
    fetched = await member.get(f"{MONITORS}/{created['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["udp_payload"] == "***"
    listed = (await member.get(MONITORS)).json()
    match = [m for m in listed if m["id"] == created["id"]][0]
    assert match["udp_payload"] == "***"

    # Members may not write grpc/udp monitors (or any monitor).
    assert (
        await member.post(MONITORS, json=_grpc_payload())
    ).status_code == 403
    assert (
        await member.post(MONITORS, json=_udp_payload())
    ).status_code == 403
    assert (
        await member.patch(f"{MONITORS}/{created['id']}", json={"udp_payload": "x"})
    ).status_code == 403


async def test_grpc_udp_anonymous_401(client):
    assert (await client.get(MONITORS)).status_code == 401
    assert (await client.post(MONITORS, json=_grpc_payload())).status_code == 401
    assert (await client.post(MONITORS, json=_udp_payload())).status_code == 401
    assert (await client.get(f"{MONITORS}/1")).status_code == 401


# --- Config-as-code -------------------------------------------------------------------


async def test_config_import_export_round_trips_grpc_and_udp(auth_client):
    import_resp = await auth_client.post(
        f"{CONFIG}/import",
        json={
            "name": "synthetics",
            "dry_run": False,
            "monitors": [
                {
                    "name": "Imported gRPC",
                    "url": "grpc.example.com:443",
                    "monitor_type": "grpc",
                    "grpc_method": "health.v1.Health/Check",
                    "grpc_use_tls": True,
                    "interval_seconds": 60,
                    "timeout_ms": 5000,
                    "regions": ["us-east"],
                },
                {
                    "name": "Imported UDP",
                    "url": "dns.example.com:53",
                    "monitor_type": "udp",
                    "udp_payload": "ping",
                    "udp_expected_response": "pong",
                    "interval_seconds": 60,
                    "timeout_ms": 3000,
                    "regions": ["us-east"],
                },
            ],
        },
    )
    assert import_resp.status_code == 200, import_resp.text
    assert import_resp.json()["monitors_created"] == 2, import_resp.text

    monitors = {m["name"]: m for m in (await auth_client.get(MONITORS)).json()}
    assert monitors["Imported gRPC"]["grpc_method"] == "health.v1.Health/Check"
    assert monitors["Imported gRPC"]["grpc_use_tls"] is True
    assert monitors["Imported gRPC"]["udp_payload"] is None
    assert monitors["Imported UDP"]["udp_payload"] == "ping"
    assert monitors["Imported UDP"]["udp_expected_response"] == "pong"
    assert monitors["Imported UDP"]["grpc_method"] is None

    exported = (await auth_client.get(f"{CONFIG}/export")).json()
    by_name = {m["name"]: m for m in exported["monitors"]}
    assert by_name["Imported gRPC"]["grpc_method"] == "health.v1.Health/Check"
    assert by_name["Imported gRPC"]["grpc_use_tls"] is True
    assert by_name["Imported UDP"]["udp_payload"] == "ping"
    assert by_name["Imported UDP"]["udp_expected_response"] == "pong"


async def test_config_import_invalid_grpc_method_errors_item(auth_client):
    import_resp = await auth_client.post(
        f"{CONFIG}/import",
        json={
            "name": "bad grpc",
            "dry_run": False,
            "monitors": [
                {
                    "name": "Bad gRPC",
                    "url": "grpc.example.com:443",
                    "monitor_type": "grpc",
                    "grpc_method": "NoSlash",
                    "interval_seconds": 60,
                    "timeout_ms": 5000,
                    "regions": ["us-east"],
                }
            ],
        },
    )
    # ConfigMonitorImport validates at request parse — same as a bad
    # tcp target — so the whole import is rejected, nothing written.
    assert import_resp.status_code == 422, import_resp.text
    assert (await auth_client.get(MONITORS)).json() == []


# --- Review follow-ups: IPv6 + TLS worker paths ---------------------------------


@pytest_asyncio.fixture
async def grpc_ipv6_server():
    """In-process generic-handler server bound to the IPv6 loopback."""
    handlers = grpc.method_handlers_generic_handler(
        "health.v1.Health",
        {
            "Check": grpc.unary_unary_rpc_method_handler(
                _ok_handler,
                request_deserializer=lambda b: b,
                response_serializer=lambda b: b,
            ),
        },
    )
    server = grpc_aio.server()
    server.add_generic_rpc_handlers((handlers,))
    port = server.add_insecure_port("[::1]:0")
    assert port > 0, "IPv6 loopback unavailable in this environment"
    await server.start()
    yield port
    await server.stop(grace=None)


async def test_grpc_check_up_against_ipv6_target(grpc_ipv6_server):
    """A bracketed IPv6 target must dial, not fail as a bad hostname.

    ``validated_tcp_ip`` returns the bare address, so the channel
    target must be rebuilt as ``[::1]:<port>`` — an unbracketed
    ``::1:<port>`` is rejected by gRPC as a misformatted domain name.
    """
    result = await worker._grpc_check(
        _grpc_monitor(url=f"[::1]:{grpc_ipv6_server}")
    )
    assert result.status == "up", result.error_message
    assert result.status_code == 0


def _self_signed_ip_cert_pem():
    """A self-signed cert whose SAN is the IP 127.0.0.1 (for TLS tests)."""
    import datetime as _dt
    import ipaddress as _ipaddress

    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.x509.oid import NameOID

    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    name = x509.Name(
        [x509.NameAttribute(NameOID.COMMON_NAME, "localhost")]
    )
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(_dt.datetime.now(_dt.UTC) - _dt.timedelta(hours=1))
        .not_valid_after(_dt.datetime.now(_dt.UTC) + _dt.timedelta(days=1))
        .add_extension(
            x509.SubjectAlternativeName(
                [x509.IPAddress(_ipaddress.IPv4Address("127.0.0.1"))]
            ),
            critical=False,
        )
        .sign(key, hashes.SHA256())
    )
    return (
        key.private_bytes(
            serialization.Encoding.PEM,
            serialization.PrivateFormat.TraditionalOpenSSL,
            serialization.NoEncryption(),
        ),
        cert.public_bytes(serialization.Encoding.PEM),
    )


@pytest_asyncio.fixture
async def grpc_tls_server():
    """In-process TLS server: Check returns OK over a verified channel."""
    key_pem, cert_pem = _self_signed_ip_cert_pem()
    handlers = grpc.method_handlers_generic_handler(
        "health.v1.Health",
        {
            "Check": grpc.unary_unary_rpc_method_handler(
                _ok_handler,
                request_deserializer=lambda b: b,
                response_serializer=lambda b: b,
            ),
        },
    )
    server = grpc_aio.server()
    server.add_generic_rpc_handlers((handlers,))
    port = server.add_secure_port(
        "[::]:0", grpc.ssl_server_credentials(((key_pem, cert_pem),))
    )
    assert port > 0
    await server.start()
    yield port, cert_pem
    await server.stop(grace=None)


async def test_grpc_check_tls_up_with_verified_cert(grpc_tls_server, monkeypatch):
    """``grpc_use_tls=True`` handshakes against a cert the worker trusts.

    The production code calls ``grpc.ssl_channel_credentials()`` with
    no explicit roots (system trust store + ``grpc.default_authority``
    for SNI/verification); the test trusts the throwaway cert via a
    monkeypatched credentials factory, which exercises the real TLS
    handshake, IP-SAN verification, and RPC — only the trust anchor
    is substituted.
    """
    port, cert_pem = grpc_tls_server
    real_ssl_credentials = grpc.ssl_channel_credentials
    monkeypatch.setattr(
        worker.grpc,
        "ssl_channel_credentials",
        lambda *args, **kwargs: real_ssl_credentials(
            root_certificates=cert_pem
        ),
    )
    result = await worker._grpc_check(
        _grpc_monitor(url=f"127.0.0.1:{port}", grpc_use_tls=True)
    )
    assert result.status == "up", result.error_message
    assert result.status_code == 0


async def test_grpc_check_tls_against_insecure_server_is_down(grpc_server):
    """A TLS monitor dialing a plaintext server must report down."""
    result = await worker._grpc_check(
        _grpc_monitor(url=f"127.0.0.1:{grpc_server}", grpc_use_tls=True)
    )
    assert result.status == "down"


# --- Review follow-ups: per-field reveal + masked udp_payload round-trips -------


async def test_write_response_reveals_credential_fields_independently(auth_client):
    """Submitting one credential field must not reveal the other."""
    import json as _json

    created = await _create(
        auth_client,
        _udp_payload(
            udp_payload="secret-ping",
            request_headers_json=_json.dumps({"X-Api-Key": "key-one"}),
        ),
    )
    # Create submitted both → both revealed.
    assert created["udp_payload"] == "secret-ping"
    assert _json.loads(created["request_headers_json"]) == {"X-Api-Key": "key-one"}

    # PATCH carrying only udp_payload: payload revealed, headers masked.
    patched = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"udp_payload": "new-ping"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["udp_payload"] == "new-ping"
    assert _json.loads(patched.json()["request_headers_json"]) == {
        "X-Api-Key": "********"
    }

    # PATCH carrying only headers: headers revealed, payload masked.
    patched = await auth_client.patch(
        f"{MONITORS}/{created['id']}",
        json={"request_headers_json": _json.dumps({"X-Api-Key": "key-two"})},
    )
    assert patched.status_code == 200, patched.text
    assert _json.loads(patched.json()["request_headers_json"]) == {
        "X-Api-Key": "key-two"
    }
    assert patched.json()["udp_payload"] == "***"


async def test_create_with_masked_udp_payload_placeholder_422(auth_client):
    resp = await auth_client.post(
        MONITORS, json=_udp_payload(udp_payload="***")
    )
    assert resp.status_code == 422, resp.text
    assert "udp_payload" in resp.json()["detail"]


async def test_patch_with_masked_udp_payload_preserves_stored_value(auth_client):
    created = await _create(
        auth_client, _udp_payload(udp_payload="secret-ping")
    )
    patched = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"udp_payload": "***"}
    )
    assert patched.status_code == 200, patched.text
    # The sentinel means "no change supplied": the row keeps the real
    # payload, and the write response (which carried the field) echoes it.
    assert patched.json()["udp_payload"] == "secret-ping"
    fetched = await auth_client.get(f"{MONITORS}/{created['id']}")
    assert fetched.json()["udp_payload"] == "secret-ping"


# --- Review follow-ups: config export masks udp_payload --------------------------


async def test_member_export_masks_udp_payload_and_writer_sees_it(auth_client):
    await _create(
        auth_client,
        _udp_payload(udp_payload="secret-ping", udp_expected_response="pong"),
    )
    owner_export = (await auth_client.get(f"{CONFIG}/export")).json()
    assert owner_export["monitors"][0]["udp_payload"] == "secret-ping"

    member = await _member_client(auth_client)
    member_export = await member.get(f"{CONFIG}/export")
    assert member_export.status_code == 200, member_export.text
    assert member_export.json()["monitors"][0]["udp_payload"] == "********"


async def test_masked_export_import_preserves_stored_udp_payload(auth_client):
    """Importing a member (masked) export must not clobber the payload."""
    created = await _create(
        auth_client,
        _udp_payload(udp_payload="secret-ping", udp_expected_response="pong"),
    )
    member = await _member_client(auth_client)
    masked_doc = (await member.get(f"{CONFIG}/export")).json()
    assert masked_doc["monitors"][0]["udp_payload"] == "********"

    resp = await auth_client.post(
        f"{CONFIG}/import",
        json={
            "name": "masked-export",
            "dry_run": False,
            "monitors": masked_doc["monitors"],
        },
    )
    assert resp.status_code == 200, resp.text
    # The guarded import drops the masked key, so nothing differs.
    assert resp.json()["monitors_created"] == 0, resp.text
    assert resp.json()["monitors_updated"] == 0, resp.text
    fetched = await auth_client.get(f"{MONITORS}/{created['id']}")
    assert fetched.json()["udp_payload"] == "secret-ping"


# --- Review follow-ups: revision restore enforces grpc/udp invariants ------------


async def _revisions_for(auth_client, monitor_id):
    resp = await auth_client.get(f"{MONITORS}/{monitor_id}/revisions")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _stage_snapshot(monitor_id, revision_id, **fields):
    import json as _json

    from app.core.database import AsyncSessionLocal
    from app.models import MonitorRevision

    async with AsyncSessionLocal() as db:
        row = await db.get(MonitorRevision, revision_id)
        assert row is not None
        snapshot = dict(row.snapshot)
        snapshot.update(fields)
        snapshot.pop("probe_agent_id", None)  # legacy shape: no key at all
        row.snapshot_json = _json.dumps(snapshot)
        await db.commit()


async def _agent_assigned_http(auth_client, name, agent_name):
    agent = await auth_client.post(
        "/api/v1/probe-agents", json={"name": agent_name}
    )
    assert agent.status_code == 201, agent.text
    monitor = await auth_client.post(
        MONITORS,
        json={
            "name": name,
            "url": f"https://{name.lower().replace(' ', '-')}.test.io/health",
            "probe_agent_id": agent.json()["id"],
        },
    )
    assert monitor.status_code == 201, monitor.text
    return monitor.json(), agent.json()


async def test_restore_legacy_grpc_snapshot_onto_agent_monitor_rejected(auth_client):
    monitor, agent = await _agent_assigned_http(
        auth_client, "Assigned API grpc", "Runner grpc"
    )
    rev_id = next(
        r["id"] for r in await _revisions_for(auth_client, monitor["id"])
        if r["version"] == 1
    )
    await _stage_snapshot(
        monitor["id"],
        rev_id,
        monitor_type="grpc",
        url="grpc.example.com:50051",
        grpc_method="health.v1.Health/Check",
        grpc_use_tls=None,
    )
    resp = await auth_client.post(
        f"{MONITORS}/{monitor['id']}/revisions/{rev_id}/restore"
    )
    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == (
        "GRPC monitors cannot be assigned to a probe agent "
        "(only http/tcp monitors can in V16)"
    )
    after = (await auth_client.get(f"{MONITORS}/{monitor['id']}")).json()
    assert after["monitor_type"] == "http"
    assert after["probe_agent_id"] == agent["id"]


async def test_restore_legacy_udp_snapshot_onto_agent_monitor_rejected(auth_client):
    monitor, agent = await _agent_assigned_http(
        auth_client, "Assigned API udp", "Runner udp"
    )
    rev_id = next(
        r["id"] for r in await _revisions_for(auth_client, monitor["id"])
        if r["version"] == 1
    )
    await _stage_snapshot(
        monitor["id"],
        rev_id,
        monitor_type="udp",
        url="dns.example.com:53",
        udp_payload="ping",
        udp_expected_response="pong",
    )
    resp = await auth_client.post(
        f"{MONITORS}/{monitor['id']}/revisions/{rev_id}/restore"
    )
    assert resp.status_code == 422, resp.text
    assert resp.json()["detail"] == (
        "UDP monitors cannot be assigned to a probe agent "
        "(only http/tcp monitors can in V16)"
    )
    after = (await auth_client.get(f"{MONITORS}/{monitor['id']}")).json()
    assert after["monitor_type"] == "http"
    assert after["probe_agent_id"] == agent["id"]


async def test_restore_grpc_snapshot_with_private_target_rejected_when_ssrf_strict(
    auth_client, monkeypatch
):
    """A restored grpc target goes through the save-time SSRF guard."""
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")
    monitor = await _create(
        auth_client,
        _grpc_payload(url="grpc.example.com:50051"),
    )
    rev_id = next(
        r["id"] for r in await _revisions_for(auth_client, monitor["id"])
        if r["version"] == 1
    )
    await _stage_snapshot(
        monitor["id"], rev_id, url="127.0.0.1:50051"
    )
    resp = await auth_client.post(
        f"{MONITORS}/{monitor['id']}/revisions/{rev_id}/restore"
    )
    assert resp.status_code == 422, resp.text
    after = (await auth_client.get(f"{MONITORS}/{monitor['id']}")).json()
    assert after["url"] == "grpc.example.com:50051"
