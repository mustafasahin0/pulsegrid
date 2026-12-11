"""Issue #112: revision history/diff must not expose rotated-out header credentials.

Every monitor create/effective update records a full config snapshot
including ``request_headers_json``, and the revision list/get/diff
reads require only org membership (only restore is ``WriterRole``-
gated). A read-only member — or an API key of either scope, whose
synthetic membership is writer-equivalent — could therefore recover
the previous value of a rotated target credential (``X-API-Key`` /
``Authorization`` / ...) from a historical snapshot or diff long after
the admin rotated it out of the live monitor: revocation by editing
the monitor does not remove member access to the old secret.

The fix mirrors the established credential rules (#70 current monitor
headers, #64 webhook secrets, #69 alert-channel config, #97 subscriber
endpoints): member-facing revision reads mask the header values for
everyone but a *human* writer role (``can_reveal_credentials``) —
keys stay visible, non-credential snapshot fields stay readable, and
the mask is response-only (stored snapshots, the live monitor and a
later restore all keep using the real credentials).
"""
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

BASE = "/api/v1/monitors"
#: Stand-in the backend substitutes for a masked credential value.
MASK = "********"

OLD_SECRET = "sk-live-ROTATEDOUT112"
NEW_SECRET = "sk-live-ROTATEDIN112"
OLD_HEADERS = {"X-API-Key": OLD_SECRET, "Accept": "application/json"}
NEW_HEADERS = {"X-API-Key": NEW_SECRET, "Accept": "application/json"}
#: The same key set masked — a member may still see which headers a
#: monitor sends, never any of their values.
EXPECTED_MASKED = {"X-API-Key": MASK, "Accept": MASK}


# --- Helpers ---------------------------------------------------------------------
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
        "request_headers_json": json.dumps(OLD_HEADERS),
    }
    payload.update(overrides)
    resp = await auth_client.post(f"{BASE}", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _rotate_headers(auth_client, monitor_id: int) -> None:
    """An admin rotates the target credential — v2 records the new headers.

    The rotation is the issue's exact scenario: v1's snapshot retains
    the *old* secret indefinitely, so editing the monitor alone does
    not revoke a member's access to it.
    """
    resp = await auth_client.patch(
        f"{BASE}/{monitor_id}",
        json={
            "request_headers_json": json.dumps(NEW_HEADERS),
            "interval_seconds": 300,
        },
    )
    assert resp.status_code == 200, resp.text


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


# --- Member reads: rotated-out credentials must stay masked ------------------------
async def test_member_revision_reads_redact_rotated_header_credentials(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    await _rotate_headers(auth_client, monitor["id"])
    revisions = (
        await auth_client.get(f"{BASE}/{monitor['id']}/revisions")
    ).json()
    assert [r["version"] for r in revisions] == [2, 1]

    member = await _make_teammate(auth_client, "reader112@test.io", role="member")
    try:
        # List: the history stays readable (only the credential values
        # are masked — reads remain open to members, as restore's RBAC
        # test pins), but neither the rotated-out nor the live secret
        # may appear anywhere in the response.
        resp = await member.get(f"{BASE}/{monitor['id']}/revisions")
        assert resp.status_code == 200, resp.text
        assert OLD_SECRET not in resp.text and NEW_SECRET not in resp.text
        for rev in resp.json():
            headers = json.loads(rev["snapshot"]["request_headers_json"])
            assert headers == EXPECTED_MASKED
            # Non-credential snapshot fields stay readable.
            assert rev["snapshot"]["name"] == "API"
            assert rev["snapshot"]["url"] == "https://api.test.io/health"
            assert rev["change_summary"]

        # Single revision: same masking, ids and versions intact.
        for rev in resp.json():
            one = await member.get(
                f"{BASE}/{monitor['id']}/revisions/{rev['id']}"
            )
            assert one.status_code == 200, one.text
            assert OLD_SECRET not in one.text and NEW_SECRET not in one.text
            body = one.json()
            assert body["version"] == rev["version"]
            assert (
                json.loads(body["snapshot"]["request_headers_json"])
                == EXPECTED_MASKED
            )

        # Diff: the changed-field list survives; the credential field
        # is masked on both sides while a non-credential change keeps
        # its real values (masking is field-scoped, not whole-response).
        diff = await member.get(
            f"{BASE}/{monitor['id']}/revisions/diff",
            params={"from": 1, "to": 2},
        )
        assert diff.status_code == 200, diff.text
        assert OLD_SECRET not in diff.text and NEW_SECRET not in diff.text
        changes = {c["field"]: c for c in diff.json()["changes"]}
        assert "request_headers_json" in changes
        assert (
            json.loads(changes["request_headers_json"]["from_value"])
            == EXPECTED_MASKED
        )
        assert (
            json.loads(changes["request_headers_json"]["to_value"])
            == EXPECTED_MASKED
        )
        assert changes["interval_seconds"]["from_value"] == 60
        assert changes["interval_seconds"]["to_value"] == 300
    finally:
        await member.aclose()


# --- Human writers keep the full history --------------------------------------------
async def test_owner_and_admin_revision_reads_see_full_headers(auth_client):
    monitor = await _create_monitor(auth_client, "API")
    await _rotate_headers(auth_client, monitor["id"])
    admin = await _make_teammate(auth_client, "admin112@test.io", role="admin")
    try:
        for client in (auth_client, admin):
            revisions = (
                await client.get(f"{BASE}/{monitor['id']}/revisions")
            ).json()
            v1 = next(r for r in revisions if r["version"] == 1)
            v2 = next(r for r in revisions if r["version"] == 2)
            assert (
                json.loads(v1["snapshot"]["request_headers_json"]) == OLD_HEADERS
            )
            assert (
                json.loads(v2["snapshot"]["request_headers_json"]) == NEW_HEADERS
            )
            one = await client.get(
                f"{BASE}/{monitor['id']}/revisions/{v1['id']}"
            )
            assert one.status_code == 200, one.text
            assert (
                json.loads(one.json()["snapshot"]["request_headers_json"])
                == OLD_HEADERS
            )
            diff = await client.get(
                f"{BASE}/{monitor['id']}/revisions/diff",
                params={"from": 1, "to": 2},
            )
            changes = {c["field"]: c for c in diff.json()["changes"]}
            assert (
                json.loads(changes["request_headers_json"]["from_value"])
                == OLD_HEADERS
            )
            assert (
                json.loads(changes["request_headers_json"]["to_value"])
                == NEW_HEADERS
            )
    finally:
        await admin.aclose()


# --- API keys: writer-equivalent for mutations, never for credential reads -----------
@pytest.mark.parametrize("scopes", [["read"], ["read", "write"]])
async def test_api_keys_never_receive_full_revision_headers(auth_client, scopes):
    """A key must not harvest the org's *other* stored credentials.

    A ``write``-scoped key resolves to a synthetic ``admin`` membership
    and so passes every ``WriterRole`` gate — but masking off that
    synthetic role alone would hand a leaked integration key every
    rotated-out target credential in the org's monitor history (#70's
    rule, extended to the revision surface).
    """
    monitor = await _create_monitor(auth_client, "API")
    await _rotate_headers(auth_client, monitor["id"])
    revisions = (
        await auth_client.get(f"{BASE}/{monitor['id']}/revisions")
    ).json()
    created = await _create_key(auth_client, f"Key 112 {scopes}", scopes)
    keyed = _keyed_client(created["key"])
    try:
        listed = await keyed.get(f"{BASE}/{monitor['id']}/revisions")
        assert listed.status_code == 200, listed.text
        assert OLD_SECRET not in listed.text and NEW_SECRET not in listed.text
        for rev in listed.json():
            assert (
                json.loads(rev["snapshot"]["request_headers_json"])
                == EXPECTED_MASKED
            )

        one = await keyed.get(
            f"{BASE}/{monitor['id']}/revisions/{revisions[0]['id']}"
        )
        assert one.status_code == 200, one.text
        assert OLD_SECRET not in one.text and NEW_SECRET not in one.text
        assert (
            json.loads(one.json()["snapshot"]["request_headers_json"])
            == EXPECTED_MASKED
        )

        diff = await keyed.get(
            f"{BASE}/{monitor['id']}/revisions/diff",
            params={"from": 1, "to": 2},
        )
        assert diff.status_code == 200, diff.text
        assert OLD_SECRET not in diff.text and NEW_SECRET not in diff.text
        changes = {c["field"]: c for c in diff.json()["changes"]}
        assert (
            json.loads(changes["request_headers_json"]["from_value"])
            == EXPECTED_MASKED
        )
        assert (
            json.loads(changes["request_headers_json"]["to_value"])
            == EXPECTED_MASKED
        )
    finally:
        await keyed.aclose()

    # The human owner still sees the full values on the very same data.
    owner_diff = (
        await auth_client.get(
            f"{BASE}/{monitor['id']}/revisions/diff", params={"from": 1, "to": 2}
        )
    ).json()
    changes = {c["field"]: c for c in owner_diff["changes"]}
    assert (
        json.loads(changes["request_headers_json"]["from_value"]) == OLD_HEADERS
    )
    assert (
        json.loads(changes["request_headers_json"]["to_value"]) == NEW_HEADERS
    )


# --- The mask is response-only -------------------------------------------------------
async def test_member_mask_is_response_only_and_restore_still_reapplies(auth_client):
    """Guards the ORM-row-mutation trap and the restore path.

    Masking a snapshot in place would dirty the live instance and could
    persist ``********`` over the real stored credential — silently
    breaking a later restore (which re-applies the snapshot) and the
    worker's probes. Stored snapshots, the live monitor and restores
    must all keep using the real credentials after any member read.
    """
    monitor = await _create_monitor(auth_client, "API")
    await _rotate_headers(auth_client, monitor["id"])
    revisions = (
        await auth_client.get(f"{BASE}/{monitor['id']}/revisions")
    ).json()
    v1 = next(r for r in revisions if r["version"] == 1)

    member = await _make_teammate(auth_client, "reader112@test.io", role="member")
    try:
        assert (
            await member.get(f"{BASE}/{monitor['id']}/revisions")
        ).status_code == 200
        assert (
            await member.get(f"{BASE}/{monitor['id']}/revisions/{v1['id']}")
        ).status_code == 200
        assert (
            await member.get(
                f"{BASE}/{monitor['id']}/revisions/diff",
                params={"from": 1, "to": 2},
            )
        ).status_code == 200
    finally:
        await member.aclose()

    # The owner still reads the full stored snapshots afterwards.
    after = (
        await auth_client.get(f"{BASE}/{monitor['id']}/revisions")
    ).json()
    v1_after = next(r for r in after if r["version"] == 1)
    assert (
        json.loads(v1_after["snapshot"]["request_headers_json"]) == OLD_HEADERS
    )
    # The live monitor is untouched by the member's masked reads.
    live = (await auth_client.get(f"{BASE}/{monitor['id']}")).json()
    assert json.loads(live["request_headers_json"]) == NEW_HEADERS

    # A restore re-applies the REAL stored credential, never a mask.
    restored = await auth_client.post(
        f"{BASE}/{monitor['id']}/revisions/{v1['id']}/restore"
    )
    assert restored.status_code == 200, restored.text
    assert json.loads(restored.json()["request_headers_json"]) == OLD_HEADERS


# --- Monitors without headers ----------------------------------------------------------------
async def test_monitor_without_headers_stays_null_for_member(auth_client):
    """A monitor that never had custom headers must not grow a masked one.

    Mirrors #70's "no headers" convention: ``None`` passes through
    untouched on the revision surface too.
    """
    resp = await auth_client.post(
        f"{BASE}",
        json={
            "name": "Plain",
            "url": "https://plain.test.io/health",
            "request_headers_json": None,
        },
    )
    assert resp.status_code == 201, resp.text
    monitor = resp.json()
    member = await _make_teammate(auth_client, "reader112@test.io", role="member")
    try:
        listed = (
            await member.get(f"{BASE}/{monitor['id']}/revisions")
        ).json()
        assert listed[0]["snapshot"]["request_headers_json"] is None
        one = await member.get(
            f"{BASE}/{monitor['id']}/revisions/{listed[0]['id']}"
        )
        assert one.status_code == 200, one.text
        assert one.json()["snapshot"]["request_headers_json"] is None
    finally:
        await member.aclose()
