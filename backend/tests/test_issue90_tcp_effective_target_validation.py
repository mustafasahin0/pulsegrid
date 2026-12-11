"""Issue #90: PATCH could store an invalid TCP target on a TCP monitor.

Creating a TCP monitor validates its target as ``host:port``
(:func:`app.schemas._valid_tcp_target`). The update path had no
equivalent check against the *effective* row (stored values merged with
the patch), so two realistic patches committed a target the worker can
never parse:

1. a url-only patch on a stored TCP monitor — the update schema only
   validates when the patch itself carries ``monitor_type="tcp"``, and
   the PATCH handler only re-validated the effective row for DNS;
2. switching an existing http monitor to ``monitor_type="tcp"`` with no
   url in the patch — the stored http(s) URL became the TCP target.

Either way the row was saved without a 422, and the worker then
reported ``Invalid TCP target`` on every cycle, opening incidents and
firing alerts for a configuration error that creation rejects. DNS
monitors never had the gap because the handler validates the effective
hostname; the fix mirrors that check for TCP.

The worker's graceful degradation is deliberately untouched: rows
written before the fix can still hold a bad target, and
``worker._tcp_check`` keeps reporting them as ``down`` instead of
raising.
"""
import pytest

from app import worker
from app.core.config import settings
from app.models import Monitor
from tests.test_v16_probe_agents import _create_agent

MONITORS = "/api/v1/monitors"

#: Targets the worker cannot parse (``rpartition(":")`` yields no
#: in-range port), so a TCP monitor holding one is down on every cycle.
INVALID_TCP_TARGETS = [
    "db.example.com",  # bare hostname, no port
    "db.example.com:0",  # port zero is not connectable
    "db.example.com:65536",  # above the valid range
    "db.example.com:99999",  # above the valid range
    "https://db.example.com",  # scheme is not part of a TCP target
    "db.example.com/path:5432",  # a path is not part of a TCP target
    "db example.com:5432",  # whitespace is not part of a TCP target
]


async def _create_monitor(auth_client, name, url, monitor_type="http") -> dict:
    resp = await auth_client.post(
        MONITORS,
        json={"name": name, "url": url, "monitor_type": monitor_type},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- Case 1: url-only patch on a stored TCP monitor ---------------------------


@pytest.mark.parametrize("bad_url", INVALID_TCP_TARGETS)
async def test_patch_tcp_monitor_url_only_invalid_target_rejected(
    auth_client, bad_url
):
    # No monitor_type in the patch: the effective (stored) type is tcp,
    # so the effective target must still be host:port.
    created = await _create_monitor(
        auth_client, "DB", "db.example.com:5432", monitor_type="tcp"
    )
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"url": bad_url}
    )
    assert resp.status_code == 422, resp.text
    assert "host:port" in resp.text

    # The rejection happens before the update is applied.
    stored = await auth_client.get(f"{MONITORS}/{created['id']}")
    assert stored.status_code == 200, stored.text
    assert stored.json()["url"] == "db.example.com:5432"
    assert stored.json()["monitor_type"] == "tcp"


# --- Case 2: switching to TCP with no url in the patch ------------------------


@pytest.mark.parametrize(
    "stored_url",
    [
        "https://example.com/health",
        "https://example.com",
        "http://example.com",
    ],
)
async def test_switch_to_tcp_without_url_rejected(auth_client, stored_url):
    # The patch carries only monitor_type: the effective target is the
    # stored http(s) URL, which is not a host:port target.
    created = await _create_monitor(auth_client, "Web", stored_url)
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"monitor_type": "tcp"}
    )
    assert resp.status_code == 422, resp.text
    assert "host:port" in resp.text

    # The monitor is untouched: still http, still the original URL.
    stored = await auth_client.get(f"{MONITORS}/{created['id']}")
    assert stored.status_code == 200, stored.text
    assert stored.json()["monitor_type"] == "http"
    assert stored.json()["url"] == stored_url


async def test_switch_to_tcp_with_invalid_url_rejected(auth_client):
    # Guard for the one combination the update schema already caught:
    # an explicit type switch carrying a bad target.
    created = await _create_monitor(
        auth_client, "Web", "https://example.com/health"
    )
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}",
        json={"monitor_type": "tcp", "url": "not-a-target"},
    )
    assert resp.status_code == 422, resp.text
    assert "host:port" in resp.text


# --- Valid patches still work (no over-rejection) -----------------------------


@pytest.mark.parametrize(
    "target",
    [
        "db.example.com:5432",
        "db.example.com:1",  # lower bound
        "db.example.com:65535",  # upper bound
    ],
)
async def test_patch_tcp_monitor_url_only_valid_target_accepted(
    auth_client, target
):
    # Non-literal hostnames on purpose: the save-time SSRF guard does not
    # block an unresolvable host, so these assert the same result with
    # the guard opted out (the local suite's conftest) and with it on
    # (the production default in the E2E container).
    created = await _create_monitor(
        auth_client, "DB", "db.example.com:5432", monitor_type="tcp"
    )
    resp = await auth_client.patch(f"{MONITORS}/{created['id']}", json={"url": target})
    assert resp.status_code == 200, resp.text
    assert resp.json()["url"] == target


async def test_patch_tcp_monitor_loopback_target_accepted_with_private_opt_in(
    auth_client, monkeypatch
):
    # Self-hosted deployments opt the SSRF guard out
    # (SSRF_ALLOW_PRIVATE_TARGETS=true); a loopback host:port target must
    # still clear the effective-target check. The guard's own behaviour
    # is covered by tests/test_ssrf_protection.py.
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", True)
    created = await _create_monitor(
        auth_client, "DB", "db.example.com:5432", monitor_type="tcp"
    )
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"url": "127.0.0.1:6379"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["url"] == "127.0.0.1:6379"


async def test_switch_http_monitor_to_tcp_with_valid_target_accepted(
    auth_client,
):
    # The legitimate direction-switch: type AND a host:port target.
    created = await _create_monitor(
        auth_client, "Web", "https://example.com/health"
    )
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}",
        json={"monitor_type": "tcp", "url": "db.example.com:5432"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["monitor_type"] == "tcp"
    assert body["url"] == "db.example.com:5432"


async def test_unrelated_patch_on_tcp_monitor_still_accepted(auth_client):
    # Patches that touch neither the type nor the target must not be
    # blocked by the effective-target check.
    created = await _create_monitor(
        auth_client, "DB", "db.example.com:5432", monitor_type="tcp"
    )
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"name": "Renamed DB"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Renamed DB"
    assert resp.json()["url"] == "db.example.com:5432"


async def test_switch_to_tcp_clearing_agent_with_valid_target_accepted(
    auth_client,
):
    # V16.2 parity: an assigned http monitor may switch to TCP when the
    # same patch clears the assignment and supplies a valid target.
    agent = await _create_agent(auth_client)
    monitor = await auth_client.post(
        MONITORS,
        json={
            "name": "Assigned web",
            "url": "https://example.com/health",
            "probe_agent_id": agent["id"],
        },
    )
    assert monitor.status_code == 201, monitor.text
    resp = await auth_client.patch(
        f"{MONITORS}/{monitor.json()['id']}",
        json={
            "monitor_type": "tcp",
            "url": "db.example.com:5432",
            "probe_agent_id": None,
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["monitor_type"] == "tcp"
    assert resp.json()["probe_agent_id"] is None


# --- Neighbouring behaviour is unchanged --------------------------------------


async def test_switch_to_dns_still_validates_effective_url(auth_client):
    # The pre-existing DNS effective check must keep working: a URL with
    # a path cannot become a DNS monitor.
    created = await _create_monitor(
        auth_client, "Web", "https://example.com/health"
    )
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"monitor_type": "dns"}
    )
    assert resp.status_code == 422, resp.text
    assert "hostname" in resp.text


async def test_switch_to_dns_with_valid_hostname_still_accepted(auth_client):
    created = await _create_monitor(auth_client, "Web", "https://example.com")
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"monitor_type": "dns"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["monitor_type"] == "dns"


async def test_worker_still_degrades_on_legacy_invalid_tcp_target():
    # Rows written before the fix can hold a non host:port target. The
    # worker must keep reporting them as down rather than raising — the
    # API check is prevention, not the only line of defence.
    monitor = Monitor(
        name="Legacy tcp",
        url="https://example.com",
        monitor_type="tcp",
        timeout_ms=2000,
    )
    monitor.id = 999
    result = await worker._tcp_check(monitor)
    assert result.status == "down"
    assert result.latency_ms is None
    assert "Invalid TCP target" in (result.error_message or "")
