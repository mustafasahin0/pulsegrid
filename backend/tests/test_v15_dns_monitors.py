"""V15.1: DNS record monitors.

Covers the ``dns`` monitor type end to end: create/update validation
(valid hostname, record-type set, the clearing convention for
non-DNS monitors), the worker check (success / expected-value match
+ mismatch / NXDOMAIN / timeout / empty answer / degraded latency,
via the monkeypatched ``worker._resolve_dns`` seam), the
down-transition opening an incident through the normal
check-now -> ``apply_check_results`` path, foreign-org isolation and
anonymous 401s.
"""
import time

import dns.exception
import dns.resolver
import pytest
from httpx import ASGITransport, AsyncClient

from app import worker
from app.main import app
from app.models import Monitor

MONITORS = "/api/v1/monitors"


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


def _dns_payload(**overrides) -> dict:
    payload = {
        "name": "DNS example.com",
        "url": "example.com",
        "monitor_type": "dns",
    }
    payload.update(overrides)
    return payload


async def _create_dns(auth_client, **overrides) -> dict:
    resp = await auth_client.post(MONITORS, json=_dns_payload(**overrides))
    assert resp.status_code == 201, resp.text
    return resp.json()


def _dns_monitor(**overrides) -> Monitor:
    """An unattached Monitor row for direct worker-level tests."""
    base = dict(
        id=1,
        org_id=1,
        name="DNS Test",
        url="example.com",
        method="GET",
        expected_status=200,
        monitor_type="dns",
        timeout_ms=10000,
        dns_record_type="A",
        dns_expected_value=None,
        degraded_threshold_ms=None,
    )
    base.update(overrides)
    return Monitor(**base)


def _fake_resolver(answers=None, exc=None, captured=None, delay=0.0):
    def fake(hostname, record_type, timeout):
        if captured is not None:
            captured["hostname"] = hostname
            captured["record_type"] = record_type
            captured["timeout"] = timeout
        if delay:
            time.sleep(delay)
        if exc is not None:
            raise exc
        return answers or []

    return fake


# --- Create & validation ---------------------------------------------------------


async def test_create_dns_monitor_with_record_and_expected(auth_client):
    created = await _create_dns(
        auth_client,
        dns_record_type="MX",
        dns_expected_value="mail.example.com",
    )
    assert created["monitor_type"] == "dns"
    assert created["dns_record_type"] == "MX"
    assert created["dns_expected_value"] == "mail.example.com"

    listed = await auth_client.get(MONITORS)
    assert listed.status_code == 200
    match = [m for m in listed.json() if m["id"] == created["id"]][0]
    assert match["dns_record_type"] == "MX"

    fetched = await auth_client.get(f"{MONITORS}/{created['id']}")
    assert fetched.json()["dns_expected_value"] == "mail.example.com"


async def test_create_dns_monitor_defaults(auth_client):
    created = await _create_dns(auth_client)
    assert created["dns_record_type"] == "A"
    assert created["dns_expected_value"] is None
    # An explicit empty expected value means "any answer" too.
    blanked = await _create_dns(
        auth_client, name="Blank expected", dns_expected_value="  "
    )
    assert blanked["dns_expected_value"] is None


@pytest.mark.parametrize(
    "url",
    [
        "https://example.com/path",  # path not allowed
        "exam ple.com",  # spaces not allowed
        "example.com:53",  # no port
        "exam_ple.com",  # underscore is not a hostname label char
        "https://",  # no host at all
    ],
)
async def test_create_dns_monitor_invalid_hostname_422(auth_client, url):
    resp = await auth_client.post(MONITORS, json=_dns_payload(url=url))
    assert resp.status_code == 422, resp.text
    assert "hostname" in resp.text


@pytest.mark.parametrize("record_type", ["SRV", "mx", "AXFR", ""])
async def test_create_dns_monitor_invalid_record_type_422(auth_client, record_type):
    resp = await auth_client.post(
        MONITORS, json=_dns_payload(dns_record_type=record_type)
    )
    assert resp.status_code == 422, resp.text


async def test_create_non_dns_monitors_clear_dns_fields(auth_client):
    # Clearing convention (documented in the PR): HTTP/TCP monitors
    # never carry DNS configuration — the fields are reset to the
    # "A"/None defaults instead of being stored.
    http = await auth_client.post(
        MONITORS,
        json={
            "name": "Web",
            "url": "https://example.com",
            "monitor_type": "http",
            "dns_record_type": "TXT",
            "dns_expected_value": "anything",
        },
    )
    assert http.status_code == 201, http.text
    assert http.json()["dns_record_type"] == "A"
    assert http.json()["dns_expected_value"] is None

    tcp = await auth_client.post(
        MONITORS,
        json={
            "name": "DB",
            "url": "db.example.com:5432",
            "monitor_type": "tcp",
            "dns_record_type": "NS",
            "dns_expected_value": "anything",
        },
    )
    assert tcp.status_code == 201, tcp.text
    assert tcp.json()["dns_record_type"] == "A"
    assert tcp.json()["dns_expected_value"] is None


# --- Update validation -----------------------------------------------------------


async def test_update_dns_monitor_fields(auth_client):
    created = await _create_dns(auth_client, dns_expected_value="1.2.3.4")
    patched = await auth_client.patch(
        f"{MONITORS}/{created['id']}",
        json={
            "dns_record_type": "MX",
            "dns_expected_value": "mail.example.com",
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["dns_record_type"] == "MX"
    assert patched.json()["dns_expected_value"] == "mail.example.com"

    # Clearing the expected value explicitly back to null.
    cleared = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"dns_expected_value": None}
    )
    assert cleared.status_code == 200
    assert cleared.json()["dns_expected_value"] is None


async def test_update_dns_monitor_invalid_values_422(auth_client):
    created = await _create_dns(auth_client)
    mid = created["id"]

    bad_type = await auth_client.patch(
        f"{MONITORS}/{mid}", json={"dns_record_type": "SRV"}
    )
    assert bad_type.status_code == 422, bad_type.text

    # Invalid url carried with an explicit type switch…
    bad_url_typed = await auth_client.patch(
        f"{MONITORS}/{mid}",
        json={"monitor_type": "dns", "url": "example.com/path"},
    )
    assert bad_url_typed.status_code == 422, bad_url_typed.text

    # …and an invalid url on a patch that leaves the (DNS) type alone
    # is caught against the effective row by the API.
    bad_url_bare = await auth_client.patch(
        f"{MONITORS}/{mid}", json={"url": "not a host"}
    )
    assert bad_url_bare.status_code == 422, bad_url_bare.text


async def test_switching_away_from_dns_clears_dns_fields(auth_client):
    created = await _create_dns(
        auth_client, dns_record_type="TXT", dns_expected_value="v=spf1"
    )
    patched = await auth_client.patch(
        f"{MONITORS}/{created['id']}",
        json={"monitor_type": "http", "url": "https://example.com"},
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["monitor_type"] == "http"
    assert body["dns_record_type"] == "A"
    assert body["dns_expected_value"] is None

    # DNS fields patched onto a non-DNS monitor are cleared, not stored.
    again = await auth_client.patch(
        f"{MONITORS}/{created['id']}",
        json={"dns_record_type": "MX", "dns_expected_value": "mail.example.com"},
    )
    assert again.status_code == 200, again.text
    assert again.json()["dns_record_type"] == "A"
    assert again.json()["dns_expected_value"] is None


async def test_switching_to_dns_validates_effective_url(auth_client, monkeypatch):
    # An existing HTTP monitor whose URL has a path cannot become a
    # DNS monitor — the effective url is not a hostname.
    pathed = await auth_client.post(
        MONITORS,
        json={
            "name": "Pathed web",
            "url": "https://example.com/health",
            "monitor_type": "http",
        },
    )
    assert pathed.status_code == 201, pathed.text
    refused = await auth_client.patch(
        f"{MONITORS}/{pathed.json()['id']}", json={"monitor_type": "dns"}
    )
    assert refused.status_code == 422, refused.text

    # A bare https URL (no path) is a fine DNS target: the worker
    # strips the scheme before resolving.
    plain = await auth_client.post(
        MONITORS,
        json={
            "name": "Plain web",
            "url": "https://example.com",
            "monitor_type": "http",
        },
    )
    assert plain.status_code == 201, plain.text
    switched = await auth_client.patch(
        f"{MONITORS}/{plain.json()['id']}",
        json={"monitor_type": "dns", "dns_record_type": "A"},
    )
    assert switched.status_code == 200, switched.text
    assert switched.json()["monitor_type"] == "dns"

    captured: dict = {}
    monkeypatch.setattr(
        worker, "_resolve_dns", _fake_resolver(["93.184.216.34"], captured=captured)
    )
    result = await auth_client.post(f"{MONITORS}/{plain.json()['id']}/check-now")
    assert result.status_code == 200, result.text
    assert result.json()["status"] == "up"
    assert captured["hostname"] == "example.com"


# --- Worker checks (direct) --------------------------------------------------------


async def test_dns_check_up_any_answer(monkeypatch):
    captured: dict = {}
    monkeypatch.setattr(
        worker, "_resolve_dns", _fake_resolver(["93.184.216.34"], captured=captured)
    )
    result = await worker._dns_check(_dns_monitor())
    assert result.status == "up"
    assert result.latency_ms is not None and result.latency_ms >= 0
    assert result.status_code is None
    assert result.error_message is None
    # Hostname/record type passed through; timeout_ms converted to seconds.
    assert captured == {
        "hostname": "example.com",
        "record_type": "A",
        "timeout": 10.0,
    }


async def test_dns_check_expected_value_matches_any_answer_case_insensitive(
    monkeypatch,
):
    monkeypatch.setattr(
        worker,
        "_resolve_dns",
        _fake_resolver(["10 mx1.example.com.", "20 MAIL.Example.COM."]),
    )
    monitor = _dns_monitor(
        dns_record_type="MX", dns_expected_value="mail.example"
    )
    result = await worker._dns_check(monitor)
    assert result.status == "up", result.error_message


async def test_dns_check_expected_value_mismatch_is_down(monkeypatch):
    monkeypatch.setattr(
        worker, "_resolve_dns", _fake_resolver(["93.184.216.34"])
    )
    monitor = _dns_monitor(dns_expected_value="10.0.0.9")
    result = await worker._dns_check(monitor)
    assert result.status == "down"
    assert "did not contain" in result.error_message
    assert "10.0.0.9" in result.error_message
    assert result.latency_ms is not None


async def test_dns_check_nxdomain_is_down(monkeypatch):
    monkeypatch.setattr(
        worker,
        "_resolve_dns",
        _fake_resolver(exc=dns.resolver.NXDOMAIN("nope.example.com", "A")),
    )
    result = await worker._dns_check(_dns_monitor(url="nope.example.com"))
    assert result.status == "down"
    assert "NXDOMAIN" in result.error_message


async def test_dns_check_timeout_is_down(monkeypatch):
    monkeypatch.setattr(
        worker, "_resolve_dns", _fake_resolver(exc=dns.exception.Timeout())
    )
    result = await worker._dns_check(_dns_monitor())
    assert result.status == "down"
    assert "timed out" in result.error_message


async def test_dns_check_noanswer_and_empty_are_down(monkeypatch):
    monkeypatch.setattr(
        worker,
        "_resolve_dns",
        _fake_resolver(exc=dns.resolver.NoAnswer("example.com", "AAAA")),
    )
    result = await worker._dns_check(_dns_monitor(dns_record_type="AAAA"))
    assert result.status == "down"
    assert "No AAAA answer" in result.error_message

    monkeypatch.setattr(worker, "_resolve_dns", _fake_resolver([]))
    empty = await worker._dns_check(_dns_monitor())
    assert empty.status == "down"
    assert "Empty DNS answer" in empty.error_message


async def test_dns_check_degraded_when_latency_exceeds_threshold(monkeypatch):
    monkeypatch.setattr(
        worker, "_resolve_dns", _fake_resolver(["93.184.216.34"], delay=0.05)
    )
    result = await worker._dns_check(_dns_monitor(degraded_threshold_ms=1))
    assert result.status == "degraded"
    assert result.latency_ms is not None and result.latency_ms > 1


async def test_dns_check_strips_scheme_and_trailing_dot(monkeypatch):
    captured: dict = {}
    monkeypatch.setattr(
        worker, "_resolve_dns", _fake_resolver(["93.184.216.34"], captured=captured)
    )
    result = await worker._dns_check(_dns_monitor(url="https://Example.COM./"))
    assert result.status == "up", result.error_message
    assert captured["hostname"] == "example.com"


async def test_dns_check_invalid_target_is_down(monkeypatch):
    monkeypatch.setattr(
        worker, "_resolve_dns", _fake_resolver(["93.184.216.34"])
    )
    result = await worker._dns_check(_dns_monitor(url="not a host"))
    assert result.status == "down"
    assert "Invalid DNS target" in result.error_message
    assert result.latency_ms is None


async def test_execute_check_dispatches_dns(monkeypatch):
    monkeypatch.setattr(
        worker, "_resolve_dns", _fake_resolver(["93.184.216.34"])
    )
    import httpx

    async with httpx.AsyncClient() as client:
        result = await worker.execute_check(client, _dns_monitor())
    assert result.status == "up"


# --- API check-now + incident lifecycle -------------------------------------------


async def test_dns_down_transition_opens_and_resolves_incident(
    auth_client, monkeypatch
):
    created = await _create_dns(auth_client, name="Fragile DNS")
    mid = created["id"]

    monkeypatch.setattr(
        worker,
        "_resolve_dns",
        _fake_resolver(exc=dns.resolver.NXDOMAIN("example.com", "A")),
    )
    down = await auth_client.post(f"{MONITORS}/{mid}/check-now")
    assert down.status_code == 200, down.text
    assert down.json()["status"] == "down"
    assert "NXDOMAIN" in down.json()["error_message"]

    incidents = await auth_client.get("/api/v1/incidents")
    assert incidents.status_code == 200
    mine = [i for i in incidents.json() if i["title"] == "Fragile DNS is down"]
    assert len(mine) == 1
    assert mine[0]["status"] != "resolved"

    monkeypatch.setattr(
        worker, "_resolve_dns", _fake_resolver(["93.184.216.34"])
    )
    up = await auth_client.post(f"{MONITORS}/{mid}/check-now")
    assert up.status_code == 200, up.text
    assert up.json()["status"] == "up"

    incidents = await auth_client.get("/api/v1/incidents")
    mine = [i for i in incidents.json() if i["title"] == "Fragile DNS is down"]
    assert len(mine) == 1
    assert mine[0]["status"] == "resolved"
    assert mine[0]["resolved_at"] is not None


# --- Isolation & auth ---------------------------------------------------------------


async def test_dns_monitor_foreign_org_isolated(auth_client):
    created = await _create_dns(auth_client)
    mid = created["id"]
    other = await _register_extra_client("v151-foreign@test.io", "V151 Foreign")

    assert (await other.get(f"{MONITORS}/{mid}")).status_code == 404
    listed = await other.get(MONITORS)
    assert listed.status_code == 200
    assert all(m["id"] != mid for m in listed.json())
    assert (
        await other.patch(f"{MONITORS}/{mid}", json={"monitor_type": "http"})
    ).status_code == 404
    assert (await other.delete(f"{MONITORS}/{mid}")).status_code == 404
    assert (await other.post(f"{MONITORS}/{mid}/check-now")).status_code == 404

    # The owner's row is untouched.
    still = await auth_client.get(f"{MONITORS}/{mid}")
    assert still.status_code == 200
    assert still.json()["monitor_type"] == "dns"


async def test_dns_monitor_anonymous_401(client):
    assert (await client.get(MONITORS)).status_code == 401
    assert (await client.post(MONITORS, json=_dns_payload())).status_code == 401
    assert (await client.get(f"{MONITORS}/1")).status_code == 401
