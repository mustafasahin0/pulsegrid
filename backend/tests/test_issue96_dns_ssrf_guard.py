"""Issue #96: DNS monitors bypassed the SSRF guard (issue #62 / PR #91).

A ``dns`` monitor's target is a bare hostname that the worker resolves
with the deployment's resolver — inside Docker that reaches the compose
network's service names (``database``, ``db.internal``, ...) — and a
mismatching ``dns_expected_value`` echoes up to five resolver answers
into ``error_message``, which every org member can read through the
monitor history (``CheckResultRead.error_message``). A tenant could
therefore enumerate internal service names *and* their addresses from
inside the deployment network.

The save-time SSRF guard (``app.core.ssrf``, issue #62) covered the
http/tcp branches only: ``_valid_dns_hostname`` checks hostname *shape*
and never calls the guard, the DNS branch of the create validator does
not, the PATCH handler's effective-row re-validation has no DNS branch,
and config import validates DNS targets by shape alone.
``worker._dns_check`` then resolved whatever it was handed.

These tests cover both halves of the boundary:

* **save time** — create / PATCH (schema *and* effective row) / config
  import reject localhost, single-label, internal-suffix and non-public
  literals, plus names that resolve to a non-public address;
* **check time** — ``worker._dns_check`` re-assesses the configured name
  and the answers the resolver *actually returned*, so a row written
  before the guard existed, or a DNS-rebinding answer (public at save
  time, loopback/private at check time), is blocked — and a blocked
  message never echoes an answer.

The operator escape hatches (``SSRF_ALLOW_PRIVATE_TARGETS``,
``SSRF_ALLOWED_HOSTS``) keep working at both points: a self-hosted
deployment that deliberately monitors internal names is an explicit,
documented exception rather than a silent allowance.
"""
import json
import socket

import pytest
from sqlalchemy import select

from app import worker
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import Monitor, MonitorRevision, Organization

MONITORS = "/api/v1/monitors"
CONFIG_IMPORT = "/api/v1/config/import"

#: ``url`` is ``min_length=8`` on every monitor schema, so the shortest
#: target that actually reaches DNS validation is eight characters —
#: ``db``/``redis`` were already rejected by that floor, while
#: ``localhost``, ``database``, ``db.internal`` and the literals below
#: were all accepted (shape-only validation).
BLOCKED_DNS_TARGETS = [
    "localhost",  # loopback name
    "database",  # single-label (>= 8 chars, so past the length floor)
    "db.internal",  # internal suffix
    "printer.local",  # .local suffix
    "api.localhost",  # .localhost suffix
    "intranet.home.arpa",  # .home.arpa suffix
    "127.0.0.1",  # literal loopback (label-shaped)
    "10.0.0.5",  # RFC1918 literal
    "169.254.169.254",  # cloud metadata literal
    "2130706433",  # integer form of 127.0.0.1
    "0x7f000001",  # hex form of 127.0.0.1
]

PUBLIC_IP = "93.184.215.14"


@pytest.fixture()
def ssrf_strict(monkeypatch):
    """Production posture: private targets blocked, no allowlist hosts."""
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")
    return settings


def _stub_dns(monkeypatch, mapping: dict[str, list[str]]):
    """Replace socket.getaddrinfo: mapping host -> IPs (or an exception)."""

    def fake_getaddrinfo(host, port=None, *args, **kwargs):
        result = mapping.get(host)
        if result is None or isinstance(result, Exception):
            raise result or socket.gaierror(f"stubbed DNS: no entry for {host!r}")
        family = socket.AF_INET6 if ":" in result[0] else socket.AF_INET
        return [(family, socket.SOCK_STREAM, 6, "", (ip, port or 0)) for ip in result]

    monkeypatch.setattr(socket, "getaddrinfo", fake_getaddrinfo)


def _stub_resolver(monkeypatch, answers: list[str]):
    """Replace the worker's DNS resolution seam (no real resolver)."""
    monkeypatch.setattr(
        worker, "_resolve_dns", lambda hostname, record_type, timeout: list(answers)
    )


def _dns_payload(**overrides) -> dict:
    payload = {"name": "DNS target", "url": "example.com", "monitor_type": "dns"}
    payload.update(overrides)
    return payload


def _import_payload(**overrides) -> dict:
    payload = {"name": "imported", "url": "example.com", "monitor_type": "dns"}
    payload.update(overrides)
    return {"name": "snapshot", "monitors": [payload], "slos": []}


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


async def _write_legacy_dns_monitor(url: str) -> int:
    """Insert a DNS monitor row directly, as a pre-guard/opt-in era write.

    The API cannot produce such a row once the guard covers DNS, which is
    exactly why the check-time and effective-row paths exist: rows
    written by an older build, or while an operator opt-in was on, stay
    in the database.
    """
    async with AsyncSessionLocal() as db:
        org = await db.scalar(select(Organization).limit(1))
        monitor = Monitor(
            org_id=org.id,
            name="Legacy DNS",
            url=url,
            method="GET",
            expected_status=200,
            monitor_type="dns",
            timeout_ms=10000,
            dns_record_type="A",
            dns_expected_value=None,
            degraded_threshold_ms=None,
            is_active=True,
        )
        db.add(monitor)
        await db.commit()
        await db.refresh(monitor)
        return monitor.id


async def _latest_revision_id(auth_client, monitor_id: int) -> int:
    resp = await auth_client.get(f"{MONITORS}/{monitor_id}/revisions")
    assert resp.status_code == 200, resp.text
    return resp.json()[0]["id"]


async def _hand_edit_snapshot_url(revision_id: int, url: str) -> None:
    """Rewrite a recorded snapshot's url, as a pre-guard/hand-edited row.

    Mirrors ``tests/test_v16_agent_ssrf.py::_edit_snapshot_url``: a
    snapshot taken before the DNS guard existed (or edited in the
    database by hand) can carry a target every save-time path now
    rejects, and restore is the one write path that re-applies it.
    """
    async with AsyncSessionLocal() as db:
        row = await db.get(MonitorRevision, revision_id)
        assert row is not None
        snapshot = dict(row.snapshot)
        snapshot["url"] = url
        row.snapshot_json = json.dumps(snapshot)
        await db.commit()


# --- Save time: create --------------------------------------------------------


@pytest.mark.parametrize("target", BLOCKED_DNS_TARGETS)
async def test_create_dns_monitor_rejects_non_public_targets(
    auth_client, ssrf_strict, target
):
    resp = await auth_client.post(MONITORS, json=_dns_payload(url=target))
    assert resp.status_code == 422, resp.text


async def test_create_dns_monitor_rejects_hostname_resolving_private(
    auth_client, ssrf_strict, monkeypatch
):
    # Public-shaped name, private answer: the resolution half of the
    # guard has to fire, not just the syntactic half.
    _stub_dns(monkeypatch, {"sneaky.example.com": ["10.0.0.9"]})
    resp = await auth_client.post(
        MONITORS, json=_dns_payload(url="sneaky.example.com")
    )
    assert resp.status_code == 422, resp.text


async def test_create_dns_monitor_rejects_mixed_answer(
    auth_client, ssrf_strict, monkeypatch
):
    # Any non-public answer poisons the whole name (parity with #62).
    _stub_dns(monkeypatch, {"mixed.example.com": [PUBLIC_IP, "10.0.0.9"]})
    resp = await auth_client.post(MONITORS, json=_dns_payload(url="mixed.example.com"))
    assert resp.status_code == 422, resp.text


async def test_create_dns_monitor_accepts_public_target(
    auth_client, ssrf_strict, monkeypatch
):
    # The legitimate case must keep working: a public hostname that
    # resolves to a public address.
    _stub_dns(monkeypatch, {"example.com": [PUBLIC_IP]})
    resp = await auth_client.post(MONITORS, json=_dns_payload())
    assert resp.status_code == 201, resp.text


async def test_create_dns_monitor_accepts_not_yet_resolvable_target(
    auth_client, ssrf_strict, monkeypatch
):
    # Parity with http/tcp: a name that does not resolve *yet* is
    # accepted at save time — the check-time assessment is authoritative
    # and fails closed.
    _stub_dns(monkeypatch, {"newcomer.example.com": socket.gaierror("nxdomain")})
    resp = await auth_client.post(
        MONITORS, json=_dns_payload(url="newcomer.example.com")
    )
    assert resp.status_code == 201, resp.text


async def test_allowed_hosts_opt_in_permits_internal_dns_target(
    auth_client, ssrf_strict, monkeypatch
):
    # Documented escape hatch: an operator that deliberately monitors an
    # internal name allowlists it, and create accepts it.
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "database")
    resp = await auth_client.post(MONITORS, json=_dns_payload(url="database"))
    assert resp.status_code == 201, resp.text


# --- Save time: PATCH ---------------------------------------------------------


async def test_patch_switch_to_dns_with_internal_target_rejected(auth_client, ssrf_strict):
    # The patch schema carries both monitor_type and url, so it can see
    # the internal target itself.
    created = await auth_client.post(
        MONITORS,
        json={"name": "Web", "url": "https://example.com", "monitor_type": "http"},
    )
    assert created.status_code == 201, created.text
    resp = await auth_client.patch(
        f"{MONITORS}/{created.json()['id']}",
        json={"monitor_type": "dns", "url": "db.internal"},
    )
    assert resp.status_code == 422, resp.text


async def test_patch_dns_url_only_to_internal_target_rejected(
    auth_client, ssrf_strict, monkeypatch
):
    # A url-only patch on a stored DNS monitor: the schema cannot see the
    # stored type, so the handler's *effective row* re-validation has to
    # catch it (the same gap #90 closed for TCP targets).
    _stub_dns(monkeypatch, {"example.com": [PUBLIC_IP]})
    created = await auth_client.post(MONITORS, json=_dns_payload())
    assert created.status_code == 201, created.text
    resp = await auth_client.patch(
        f"{MONITORS}/{created.json()['id']}", json={"url": "db.internal"}
    )
    assert resp.status_code == 422, resp.text


async def test_patch_legacy_internal_dns_row_rejected(auth_client, ssrf_strict):
    # A row written while the operator opt-in was on (or before the
    # guard covered DNS): any url patch re-validates the effective row.
    monitor_id = await _write_legacy_dns_monitor("db.internal")
    resp = await auth_client.patch(
        f"{MONITORS}/{monitor_id}", json={"url": "db.internal"}
    )
    assert resp.status_code == 422, resp.text


async def test_patch_dns_monitor_to_public_target_still_accepted(
    auth_client, ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"example.com": [PUBLIC_IP]})
    created = await auth_client.post(MONITORS, json=_dns_payload())
    assert created.status_code == 201, created.text
    _stub_dns(monkeypatch, {"cdn.example.com": ["93.184.215.20"]})
    resp = await auth_client.patch(
        f"{MONITORS}/{created.json()['id']}", json={"url": "cdn.example.com"}
    )
    assert resp.status_code == 200, resp.text


async def test_patch_http_to_dns_with_public_target_still_accepted(
    auth_client, ssrf_strict, monkeypatch
):
    # Non-regression: switching a stored http monitor to dns reuses the
    # stored url (scheme stripped) — a public target must still pass.
    _stub_dns(monkeypatch, {"example.com": [PUBLIC_IP]})
    created = await auth_client.post(
        MONITORS,
        json={"name": "Web", "url": "https://example.com", "monitor_type": "http"},
    )
    assert created.status_code == 201, created.text
    resp = await auth_client.patch(
        f"{MONITORS}/{created.json()['id']}", json={"monitor_type": "dns"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["monitor_type"] == "dns"


# --- Save time: config import -------------------------------------------------


async def test_config_import_rejects_internal_dns_target(auth_client, ssrf_strict):
    resp = await auth_client.post(
        CONFIG_IMPORT, json=_import_payload(url="db.internal")
    )
    assert resp.status_code == 422, resp.text


async def test_config_import_accepts_public_dns_target(
    auth_client, ssrf_strict, monkeypatch
):
    _stub_dns(monkeypatch, {"example.com": [PUBLIC_IP]})
    resp = await auth_client.post(CONFIG_IMPORT, json=_import_payload())
    assert resp.status_code == 200, resp.text


# --- Save time: revision restore ----------------------------------------------


async def test_restore_dns_snapshot_with_internal_target_rejected(
    auth_client, ssrf_strict, monkeypatch
):
    # Restore is the fifth save-time write path for url + monitor_type:
    # a snapshot taken before the guard existed can carry a target that
    # create / PATCH / import now all reject.
    _stub_dns(monkeypatch, {"example.com": [PUBLIC_IP]})
    created = await auth_client.post(MONITORS, json=_dns_payload())
    assert created.status_code == 201, created.text
    monitor_id = created.json()["id"]

    revision_id = await _latest_revision_id(auth_client, monitor_id)
    await _hand_edit_snapshot_url(revision_id, "db.internal")

    resp = await auth_client.post(
        f"{MONITORS}/{monitor_id}/revisions/{revision_id}/restore"
    )
    assert resp.status_code == 422, resp.text
    assert "SSRF" in resp.json()["detail"]
    # The rejected restore must not have been applied.
    current = await auth_client.get(f"{MONITORS}/{monitor_id}")
    assert current.json()["url"] == "example.com"


async def test_restore_dns_snapshot_with_public_target_ok(
    auth_client, ssrf_strict, monkeypatch
):
    # Non-regression: restoring a legitimate dns snapshot still works.
    _stub_dns(monkeypatch, {"example.com": [PUBLIC_IP], "www.example.com": [PUBLIC_IP]})
    created = await auth_client.post(MONITORS, json=_dns_payload())
    assert created.status_code == 201, created.text
    monitor_id = created.json()["id"]

    revision_id = await _latest_revision_id(auth_client, monitor_id)
    await _hand_edit_snapshot_url(revision_id, "www.example.com")

    resp = await auth_client.post(
        f"{MONITORS}/{monitor_id}/revisions/{revision_id}/restore"
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["url"] == "www.example.com"


# --- Check time: worker DNS checks --------------------------------------------


async def test_dns_check_blocks_rebound_private_answer(ssrf_strict, monkeypatch):
    # Saved while public; the resolver answers a private address at check
    # time. The probe must not report the internal address.
    _stub_resolver(monkeypatch, ["10.0.0.9"])
    result = await worker._dns_check(_dns_monitor(url="rebind.example.com"))
    assert result.status == "down"
    assert "SSRF" in (result.error_message or "")
    assert "10.0.0.9" not in (result.error_message or "")


async def test_dns_check_does_not_echo_private_answers_on_mismatch(
    ssrf_strict, monkeypatch
):
    # The oracle half of #96: a deliberately mismatching expected value
    # used to surface up to five resolver answers to every org member.
    _stub_resolver(monkeypatch, ["172.20.0.7"])
    result = await worker._dns_check(
        _dns_monitor(url="rebind.example.com", dns_expected_value="1.2.3.4")
    )
    assert result.status == "down"
    assert "172.20.0.7" not in (result.error_message or "")
    assert "SSRF" in (result.error_message or "")


async def test_dns_check_blocks_legacy_single_label_target(ssrf_strict, monkeypatch):
    # A row that predates the guard (or was written under an opt-in that
    # has since been turned off) must fail closed at check time.
    _stub_resolver(monkeypatch, ["172.20.0.2"])
    result = await worker._dns_check(
        _dns_monitor(url="database", dns_expected_value="nope")
    )
    assert result.status == "down"
    assert "SSRF" in (result.error_message or "")
    assert "172.20.0.2" not in (result.error_message or "")


async def test_dns_check_blocks_private_aaaa_answer(ssrf_strict, monkeypatch):
    _stub_resolver(monkeypatch, ["::1"])
    result = await worker._dns_check(
        _dns_monitor(url="rebind.example.com", dns_record_type="AAAA")
    )
    assert result.status == "down"
    assert "SSRF" in (result.error_message or "")


async def test_dns_check_blocks_non_address_a_answer(ssrf_strict, monkeypatch):
    # Fail closed: an "A" answer that is not an address literal at all
    # cannot be proven public, so it is blocked like a private one.
    _stub_resolver(monkeypatch, ["not-an-address"])
    result = await worker._dns_check(_dns_monitor(url="rebind.example.com"))
    assert result.status == "down"
    assert "SSRF" in (result.error_message or "")
    assert "not-an-address" not in (result.error_message or "")


async def test_dns_check_still_reports_public_answers(ssrf_strict, monkeypatch):
    # Non-regression: the legitimate monitor keeps working.
    _stub_resolver(monkeypatch, [PUBLIC_IP])
    result = await worker._dns_check(
        _dns_monitor(url="example.com", dns_expected_value="93.184")
    )
    assert result.status == "up", result.error_message
    assert result.error_message is None


async def test_dns_check_keeps_echo_for_public_answers(ssrf_strict, monkeypatch):
    # The mismatch echo is a legitimate debugging aid for *public*
    # answers — only non-public destinations are suppressed.
    _stub_resolver(monkeypatch, [PUBLIC_IP])
    result = await worker._dns_check(
        _dns_monitor(url="example.com", dns_expected_value="1.2.3.4")
    )
    assert result.status == "down"
    assert PUBLIC_IP in (result.error_message or "")


async def test_dns_check_allows_internal_target_under_opt_in(monkeypatch):
    # The operator opt-in (suite-wide in conftest) keeps legacy
    # behaviour: a self-hosted deployment that deliberately monitors
    # ``database`` still gets its answer and its monitor still goes up.
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", True)
    _stub_resolver(monkeypatch, ["172.20.0.2"])
    result = await worker._dns_check(
        _dns_monitor(url="database", dns_expected_value="172.20")
    )
    assert result.status == "up", result.error_message


async def test_dns_check_honours_allowed_hosts_at_check_time(
    ssrf_strict, monkeypatch
):
    # The second escape hatch, pinned at CHECK time: ``SSRF_ALLOWED_HOSTS``
    # is an operator opt-in that has to mean the same thing to the worker
    # as it does to the save-time guards, or allowlisting a host at create
    # would leave its legacy rows blocked on every check.
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "database")
    _stub_resolver(monkeypatch, ["172.20.0.2"])
    result = await worker._dns_check(
        _dns_monitor(url="database", dns_expected_value="172.20")
    )
    assert result.status == "up", result.error_message


async def test_dns_check_echoes_allowed_host_answers_at_check_time(
    ssrf_strict, monkeypatch
):
    # Same opt-in, mismatch shape: an allowlisted host keeps its answer
    # echo (the mismatch message is the debugging aid the operator opted
    # into), which the strict-path tests above prove is suppressed
    # otherwise.
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "database")
    _stub_resolver(monkeypatch, ["172.20.0.2"])
    result = await worker._dns_check(
        _dns_monitor(url="database", dns_expected_value="1.2.3.4")
    )
    assert result.status == "down"
    assert "172.20.0.2" in (result.error_message or "")


async def test_dns_check_non_address_record_type_still_works(
    ssrf_strict, monkeypatch
):
    # MX/TXT/CNAME/NS answers are names or text, not addresses: the
    # configured-name rules are the whole check-time guarantee there,
    # and a public name's answers stay usable (and echoable).
    _stub_resolver(monkeypatch, ["10 mail.example.com."])
    result = await worker._dns_check(
        _dns_monitor(url="example.com", dns_record_type="MX", dns_expected_value="mail")
    )
    assert result.status == "up", result.error_message
