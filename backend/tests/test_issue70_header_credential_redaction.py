"""Issue #70: custom-header credentials must not leak to read-only members.

Monitor ``request_headers_json`` and remediation-action ``headers`` are
free-form credential maps (the monitor schema's own example is an
``X-API-Key`` secret), and the list/get endpoints plus the config
export are open to every org member while all mutations are
owner/admin-only. A read-only member (role ``member``) must therefore
see every header *value* masked — keys stay visible, non-credential
values are masked too because header names are arbitrary — while the
writer roles (owner/admin) that create and rotate these credentials
keep receiving the full values.
"""
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.redact import redact_headers, redact_headers_json
from app.main import app

MONITORS = "/api/v1/monitors"
ACTIONS = "/api/v1/remediation-actions"
EXPORT = "/api/v1/config/export"

MONITOR_SECRET = "sk-live-MONITORSECRET70"
MONITOR_HEADERS = {"X-API-Key": MONITOR_SECRET, "Accept": "application/json"}
REMEDIATION_SECRET = "Bearer remediationSECRET70"
REMEDIATION_HEADERS = {"Authorization": REMEDIATION_SECRET, "X-Trace": "t-70"}
MASK = "********"


async def _make_teammate(auth_client, email: str, role: str = "member") -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _create_monitor(auth_client, name: str, **overrides) -> dict:
    payload = {
        "name": name,
        "url": f"https://{name.lower()}.test.io/health",
        "request_headers_json": json.dumps(MONITOR_HEADERS),
    }
    payload.update(overrides)
    resp = await auth_client.post(MONITORS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_action(auth_client, name: str, **overrides) -> dict:
    payload = {
        "name": name,
        "url": "https://hooks.test.io/remediate",
        "headers": dict(REMEDIATION_HEADERS),
    }
    payload.update(overrides)
    resp = await auth_client.post(ACTIONS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- Monitors: member-facing list & get -----------------------------------------


async def test_member_monitor_reads_redact_header_credentials(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    member = await _make_teammate(auth_client, "reader70@test.io", role="member")

    for resp in (await member.get(MONITORS), await member.get(f"{MONITORS}/{monitor['id']}")):
        assert resp.status_code == 200, resp.text
        assert MONITOR_SECRET not in resp.text
    listed = (await member.get(MONITORS)).json()[0]
    # Keys survive (a member can still see which headers are sent);
    # every value — credential or not — is masked.
    assert json.loads(listed["request_headers_json"]) == {
        "X-API-Key": MASK,
        "Accept": MASK,
    }
    single = (await member.get(f"{MONITORS}/{monitor['id']}")).json()
    assert json.loads(single["request_headers_json"])["X-API-Key"] == MASK
    # Non-credential monitor fields stay readable.
    assert listed["name"] == "API"
    assert listed["url"] == "https://api.test.io/health"


async def test_owner_and_admin_monitor_reads_see_full_headers(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    admin = await _make_teammate(auth_client, "admin70@test.io", role="admin")

    for client in (auth_client, admin):
        listed = (await client.get(MONITORS)).json()[0]
        assert json.loads(listed["request_headers_json"]) == MONITOR_HEADERS
        single = (await client.get(f"{MONITORS}/{monitor['id']}")).json()
        assert json.loads(single["request_headers_json"]) == MONITOR_HEADERS


async def test_member_monitor_read_never_persists_the_mask(auth_client):
    """The mask is response-only — the stored credential must survive.

    Guards the ORM-row-mutation trap: masking in place would dirty the
    live instance and could write ``********`` over the real secret.
    """
    monitor = await _create_monitor(auth_client, "API")
    member = await _make_teammate(auth_client, "reader70@test.io", role="member")

    assert (await member.get(f"{MONITORS}/{monitor['id']}")).status_code == 200
    assert (await member.get(MONITORS)).status_code == 200

    after = (await auth_client.get(f"{MONITORS}/{monitor['id']}")).json()
    assert json.loads(after["request_headers_json"]) == MONITOR_HEADERS


async def test_monitor_create_and_patch_echo_full_headers_to_writer(auth_client):
    """WriterRole-gated mutations return the caller's own full headers."""
    created = await _create_monitor(auth_client, "API")
    assert json.loads(created["request_headers_json"]) == MONITOR_HEADERS

    patched = await auth_client.patch(
        f"{MONITORS}/{created['id']}",
        json={"request_headers_json": json.dumps(MONITOR_HEADERS)},
    )
    assert patched.status_code == 200, patched.text
    assert json.loads(patched.json()["request_headers_json"]) == MONITOR_HEADERS


async def test_monitor_without_headers_stays_null_for_member(auth_client):
    await _create_monitor(auth_client, "Plain", request_headers_json=None)
    member = await _make_teammate(auth_client, "reader70@test.io", role="member")

    listed = (await member.get(MONITORS)).json()[0]
    assert listed["request_headers_json"] is None


# --- Remediation actions ---------------------------------------------------------


async def test_member_remediation_reads_redact_header_credentials(auth_client):
    action = await _create_action(auth_client, "Restart")
    member = await _make_teammate(auth_client, "reader70@test.io", role="member")

    listed = (await member.get(ACTIONS)).json()[0]
    assert REMEDIATION_SECRET not in json.dumps(listed)
    assert listed["headers"] == {"Authorization": MASK, "X-Trace": MASK}

    single = (await member.get(f"{ACTIONS}/{action['id']}")).json()
    assert single["headers"]["Authorization"] == MASK
    # The action's target URL stays readable — it is not the secret here.
    assert single["url"] == "https://hooks.test.io/remediate"


async def test_owner_and_admin_remediation_reads_see_full_headers(auth_client):
    action = await _create_action(auth_client, "Restart")
    admin = await _make_teammate(auth_client, "admin70@test.io", role="admin")

    for client in (auth_client, admin):
        assert (await client.get(ACTIONS)).json()[0]["headers"] == REMEDIATION_HEADERS
        single = (await client.get(f"{ACTIONS}/{action['id']}")).json()
        assert single["headers"] == REMEDIATION_HEADERS


async def test_remediation_create_and_patch_echo_full_headers_to_writer(
    auth_client,
):
    created = await _create_action(auth_client, "Restart")
    assert created["headers"] == REMEDIATION_HEADERS

    patched = await auth_client.patch(
        f"{ACTIONS}/{created['id']}", json={"headers": dict(REMEDIATION_HEADERS)}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["headers"] == REMEDIATION_HEADERS


# --- Config export ----------------------------------------------------------------


async def test_member_config_export_redacts_header_credentials(auth_client):
    await _create_monitor(auth_client, "API")
    member = await _make_teammate(auth_client, "reader70@test.io", role="member")

    resp = await member.get(EXPORT)
    assert resp.status_code == 200, resp.text
    assert MONITOR_SECRET not in resp.text
    assert resp.json()["monitors"][0]["request_headers"] == {
        "X-API-Key": MASK,
        "Accept": MASK,
    }


async def test_owner_and_admin_config_export_see_full_headers(auth_client):
    await _create_monitor(auth_client, "API")
    admin = await _make_teammate(auth_client, "admin70@test.io", role="admin")

    for client in (auth_client, admin):
        doc = (await client.get(EXPORT)).json()
        assert doc["monitors"][0]["request_headers"] == MONITOR_HEADERS


async def test_owner_export_still_round_trips_through_import(auth_client):
    """Redaction must not break the documented export -> import flow."""
    await _create_monitor(auth_client, "API")
    doc = (await auth_client.get(EXPORT)).json()

    applied = await auth_client.post(
        "/api/v1/config/import",
        json={"name": "round-trip", "dry_run": False, "monitors": doc["monitors"]},
    )
    assert applied.status_code == 200, applied.text
    monitors = (await auth_client.get(MONITORS)).json()
    assert json.loads(monitors[0]["request_headers_json"]) == MONITOR_HEADERS


# --- Redaction helper edge cases ---------------------------------------------------


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        # "No headers" passes through — a monitor without custom
        # headers must not grow a masked one.
        (None, None),
        ("", ""),
        # A real header object keeps its keys, loses its values.
        ('{"X-API-Key": "s3cret"}', '{"X-API-Key": "********"}'),
        ("{}", "{}"),
        # Corrupt / non-object payloads are masked whole: the raw text
        # may still hold a credential.
        ("not json", MASK),
        ('["s3cret"]', MASK),
    ],
)
def test_redact_headers_json_edge_cases(raw, expected):
    assert redact_headers_json(raw) == expected


def test_redact_headers_masks_values_and_tolerates_junk():
    assert redact_headers({"Authorization": "Bearer x"}) == {
        "Authorization": MASK
    }
    assert redact_headers({}) == {}
    assert redact_headers(None) == {}
    # A non-mapping (corrupt row) never leaks its contents.
    assert redact_headers(["s3cret"]) == {}
