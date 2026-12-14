"""Issue #70: custom-header credentials must not leak to read-only members.

Monitor ``request_headers_json`` and remediation-action ``headers`` are
free-form credential maps (the monitor schema's own example is an
``X-API-Key`` secret), and the list/get endpoints plus the config
export are open to every org member while all mutations are
owner/admin-only. A read-only member (role ``member``) must therefore
see every header *value* masked — keys stay visible, non-credential
values are masked too because header names are arbitrary — while a
*human* writer role (owner/admin), the tier that creates and rotates
these credentials, keeps receiving the full values.

API keys are masked regardless of scope. A ``write``-scoped key resolves
to a synthetic ``admin`` membership and so passes every ``WriterRole``
gate, but a key is a stored, shareable integration credential and must
never harvest the org's *other* stored credentials — the rule #64
already encodes for webhook signing secrets and #69 for alert-channel
config.

Issue #227 extends that rule to the writer-gated *write* responses
(create / update / revision restore), which used to hardcode
``reveal_secrets=True``. A write endpoint is a read surface: a key
masked on GET while getting full values back from one PATCH could simply
alternate between the two. A human writer still gets values back, but
only for a credential field that request actually carried.
"""
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.redact import (
    can_reveal_credentials,
    redact_headers,
    redact_headers_json,
)
from app.main import app

MONITORS = "/api/v1/monitors"
ACTIONS = "/api/v1/remediation-actions"
EXPORT = "/api/v1/config/export"

#: Stand-in the backend substitutes for a masked credential value.
MASK = "********"

MONITOR_SECRET = "sk-live-MONITORSECRET70"
MONITOR_HEADERS = {"X-API-Key": MONITOR_SECRET, "Accept": "application/json"}
MONITOR_HEADERS_MASKED = {"X-API-Key": MASK, "Accept": MASK}
REMEDIATION_SECRET = "Bearer remediationSECRET70"
REMEDIATION_HEADERS = {"Authorization": REMEDIATION_SECRET, "X-Trace": "t-70"}
REMEDIATION_HEADERS_MASKED = {"Authorization": MASK, "X-Trace": MASK}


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


async def _create_key(auth_client, name: str, scopes: list[str]) -> dict:
    resp = await auth_client.post(
        "/api/v1/api-keys", json={"name": name, "scopes": scopes}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _keyed_client(raw_key: str) -> AsyncClient:
    """A client authenticating as an API-key principal (X-API-Key)."""
    client = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    client.headers["X-API-Key"] = raw_key
    return client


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
    # Issue #234: the action's target URL is itself a capability secret
    # (it frequently embeds a token in its path/query) and is masked for
    # members just like the header credentials.
    assert single["url"] == MASK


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


# --- API keys: writer-equivalent for mutations, never for credential reads --------


@pytest.mark.parametrize("scopes", [["read"], ["read", "write"]])
async def test_api_keys_never_receive_full_header_credentials(
    auth_client, scopes
):
    """A key must not harvest the org's *other* stored credentials.

    A ``write``-scoped key resolves to a synthetic ``admin`` membership
    and so passes every ``WriterRole`` gate — but masking keys off that
    synthetic role alone (the obvious implementation) hands a leaked
    integration key every target credential in the org. Both scopes are
    masked on all three member-readable surfaces (#70, mirroring #64's
    webhook-secret rule and #69's alert-channel rule).
    """
    monitor = await _create_monitor(auth_client, "API")
    action = await _create_action(auth_client, "Remediate")
    created = await _create_key(auth_client, f"Key 70 {scopes}", scopes)

    async with _keyed_client(created["key"]) as keyed:
        listed = await keyed.get(MONITORS)
        assert listed.status_code == 200, listed.text
        assert MONITOR_SECRET not in listed.text
        assert json.loads(listed.json()[0]["request_headers_json"]) == (
            MONITOR_HEADERS_MASKED
        )

        single = await keyed.get(f"{MONITORS}/{monitor['id']}")
        assert single.status_code == 200, single.text
        assert MONITOR_SECRET not in single.text
        assert json.loads(single.json()["request_headers_json"]) == (
            MONITOR_HEADERS_MASKED
        )

        actions = await keyed.get(ACTIONS)
        assert actions.status_code == 200, actions.text
        assert REMEDIATION_SECRET not in actions.text
        assert actions.json()[0]["headers"] == REMEDIATION_HEADERS_MASKED

        one = await keyed.get(f"{ACTIONS}/{action['id']}")
        assert one.status_code == 200, one.text
        assert REMEDIATION_SECRET not in one.text
        assert one.json()["headers"] == REMEDIATION_HEADERS_MASKED

        doc = await keyed.get(EXPORT)
        assert doc.status_code == 200, doc.text
        assert MONITOR_SECRET not in doc.text
        assert doc.json()["monitors"][0]["request_headers"] == (
            MONITOR_HEADERS_MASKED
        )

    # The human owner still sees the full values on the very same data.
    export = (await auth_client.get(EXPORT)).json()
    assert export["monitors"][0]["request_headers"] == MONITOR_HEADERS


async def test_write_scoped_key_write_responses_mask_even_its_own_headers(
    auth_client,
):
    """Issue #227: a key is masked on writes too — pinned so it does not
    look like an oversight, in the opposite direction from before.

    This test used to assert the reverse ("a ``WriterRole``-gated
    create/update echoes back the headers that same caller submitted — it
    reveals nothing the caller did not already send"). That justification
    does not survive contact with the rest of the surface:

    * A write endpoint *is* a read surface. Masking a key on GET while
      handing full values back from one PATCH made the #70 read-side
      masking trivially circumvented — the key alternated between the two
      instead of being masked on both. This module's own header states
      the policy the write path was exempting it from: "API keys are
      masked regardless of scope … must never harvest the org's *other*
      stored credentials".
    * "reveals nothing the caller did not already send" only holds when
      the caller did send them. A partial PATCH carries no headers, yet
      the old unconditional ``reveal_secrets=True`` returned the
      monitor's whole stored header map — secrets the key never sent and
      cannot read on any other surface. (``test_issue227_write_response_
      credential_mask`` covers that case, plus revision restore.)

    So a key gets the key-preserving mask on create and update even for
    the headers it just submitted, exactly as it does on every read. The
    mask stays response-only: a key's own create must not persist
    ``********`` over the credential it just wrote.
    """
    created = await _create_key(auth_client, "Writer key 70", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.post(
            MONITORS,
            json={
                "name": "ByKey",
                "url": "https://bykey.test.io/health",
                "request_headers_json": json.dumps(MONITOR_HEADERS),
            },
        )
        assert resp.status_code == 201, resp.text
        assert MONITOR_SECRET not in resp.text
        assert json.loads(resp.json()["request_headers_json"]) == (
            MONITOR_HEADERS_MASKED
        )
        monitor_id = resp.json()["id"]

        patched = await keyed.patch(
            f"{MONITORS}/{monitor_id}",
            json={"request_headers_json": json.dumps(MONITOR_HEADERS)},
        )
        assert patched.status_code == 200, patched.text
        assert MONITOR_SECRET not in patched.text
        assert json.loads(patched.json()["request_headers_json"]) == (
            MONITOR_HEADERS_MASKED
        )

    # Response-only: the human owner still reads the real values back,
    # so the key's masked write did not persist the mask over them.
    stored = (await auth_client.get(f"{MONITORS}/{monitor_id}")).json()
    assert json.loads(stored["request_headers_json"]) == MONITOR_HEADERS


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


@pytest.mark.parametrize(
    ("role", "is_api_key", "expected"),
    [
        # Human writers see full values.
        ("owner", False, True),
        ("admin", False, True),
        # Human non-writers never do.
        ("member", False, False),
        # API keys never do, whatever their synthetic role — a
        # write-scoped key resolves to "admin" and still gets masked.
        ("owner", True, False),
        ("admin", True, False),
        ("member", True, False),
        # No resolvable role is never a writer.
        (None, False, False),
        (None, True, False),
    ],
)
def test_can_reveal_credentials_policy(role, is_api_key, expected):
    assert can_reveal_credentials(role, is_api_key=is_api_key) is expected
