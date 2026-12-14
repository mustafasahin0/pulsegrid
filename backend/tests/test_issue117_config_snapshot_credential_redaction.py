"""Issue #117: config snapshots must not expose header credentials to any member.

``POST /config/import`` stores the whole submitted document — including
each monitor's ``request_headers`` — in ``config_snapshots.payload_json``,
and ``GET /config/snapshots`` is open to every org member (only the
import mutation is ``WriterRole``-gated). A read-only member who never
had write access can therefore recover the target's header credentials
from snapshot history *after* an admin rotated them out of the live
monitor: revocation by editing the monitor does not remove member access
to the old secret, and the read path has no retention limit.

The fix mirrors the established credential rules (#70 monitor headers and
``/config/export``, #112 revision snapshots, #64 webhook secrets, #69
alert-channel config): the stored payload keeps the real credentials, and
member-facing reads mask the header *values* for everyone but a *human*
writer role (``can_reveal_credentials``) — keys stay visible so a member
can still see which headers a monitor sends, non-credential payload fields
and snapshot metadata stay readable, and API keys of either scope are
masked too because a stored integration credential must never harvest the
org's *other* stored credentials.
"""
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import ConfigSnapshot

BASE = "/api/v1/config"
MONITORS_BASE = "/api/v1/monitors"
#: Stand-in the backend substitutes for a masked credential value.
MASK = "********"

OLD_SECRET = "sk-live-ROTATEDOUT117"
NEW_SECRET = "sk-live-ROTATEDIN117"
OLD_HEADERS = {"X-API-Key": OLD_SECRET, "Authorization": f"Bearer {OLD_SECRET}"}
NEW_HEADERS = {"X-API-Key": NEW_SECRET, "Authorization": f"Bearer {NEW_SECRET}"}
#: The same key set masked — a member may still see which headers a
#: monitor sends, never any of their values.
EXPECTED_MASKED = {
    "X-API-Key": MASK,
    "Authorization": MASK,
}
#: The probe payload is not a member-facing credential surface (#70 and
#: #112 both leave ``request_body`` visible on member reads), so the
#: snapshot keeps exposing it verbatim.
BODY = '{"ping": true}'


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


async def _register_client(auth_client, email: str, org_name: str) -> AsyncClient:
    """A second owner in a *different* org (isolation tests)."""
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


async def _apply_import(auth_client, *, name: str, headers: dict | None) -> int:
    """A real (non-dry-run) import — the only path that records a snapshot."""
    resp = await auth_client.post(
        f"{BASE}/import",
        json={
            "name": name,
            "dry_run": False,
            "monitors": [
                {
                    "name": "API",
                    "url": "https://api.test.io/health",
                    "request_headers": headers,
                    "request_body": BODY,
                }
            ],
            "slos": [],
        },
    )
    assert resp.status_code == 200, resp.text
    snapshot_id = resp.json()["snapshot_id"]
    assert snapshot_id is not None
    return snapshot_id


async def _rotate_headers(auth_client, monitor_id: int) -> None:
    """An admin rotates the target credential on the live monitor.

    This is the issue's exact scenario: the snapshot recorded at import
    time retains the *old* secret indefinitely, so editing the monitor
    alone does not revoke a member's access to it.
    """
    resp = await auth_client.patch(
        f"{MONITORS_BASE}/{monitor_id}",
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
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    client.headers["X-API-Key"] = raw_key
    return client


async def _stored_payload(snapshot_id: int) -> str:
    """The payload exactly as persisted — never what a read returned."""
    async with AsyncSessionLocal() as db:
        row = await db.get(ConfigSnapshot, snapshot_id)
        assert row is not None
        return row.payload_json


def _payload_of(snapshot: dict) -> dict:
    return json.loads(snapshot["payload_json"])


# --- Member reads: rotated-out credentials must stay masked ------------------------
async def test_member_snapshot_reads_redact_rotated_header_credentials(auth_client):
    snapshot_id = await _apply_import(auth_client, name="v1 apply", headers=OLD_HEADERS)
    monitor = (await auth_client.get(MONITORS_BASE)).json()[0]
    await _rotate_headers(auth_client, monitor["id"])

    member = await _make_teammate(auth_client, "reader117@test.io", role="member")
    try:
        resp = await member.get(f"{BASE}/snapshots")
        assert resp.status_code == 200, resp.text
        # Neither the rotated-out secret nor the live one may appear
        # anywhere in the response.
        assert OLD_SECRET not in resp.text and NEW_SECRET not in resp.text

        snaps = resp.json()["items"]
        assert len(snaps) == 1
        snap = snaps[0]
        assert _payload_of(snap)["monitors"][0]["request_headers"] == EXPECTED_MASKED

        # The history stays readable and re-import-shaped: only the
        # credential *values* are masked.
        doc = _payload_of(snap)
        assert doc["version"] == 1
        assert doc["monitors"][0]["name"] == "API"
        assert doc["monitors"][0]["url"] == "https://api.test.io/health"
        assert doc["monitors"][0]["request_body"] == BODY
        # Snapshot metadata is untouched by masking.
        assert snap["name"] == "v1 apply"
        assert snap["format"] == "json"
        assert snap["monitors_count"] == 1
        assert snap["slos_count"] == 0
        assert snap["created_by_id"] is not None
        assert snap["created_at"]
        assert snap["id"] == snapshot_id
    finally:
        await member.aclose()

    # Sanity: the very same data is full-value for the human owner.
    owner_snaps = (await auth_client.get(f"{BASE}/snapshots")).json()["items"]
    assert _payload_of(owner_snaps[0])["monitors"][0]["request_headers"] == OLD_HEADERS


# --- Human writers keep the full payload ---------------------------------------------
async def test_owner_and_admin_snapshot_reads_see_full_headers(auth_client):
    """Writers are the tier that rotates these credentials, so they keep them.

    A masked payload would no longer be re-importable as-is by the only
    role allowed to import, which is the snapshot's documented purpose.
    """
    await _apply_import(auth_client, name="v1 apply", headers=OLD_HEADERS)
    admin = await _make_teammate(auth_client, "admin117@test.io", role="admin")
    try:
        for client in (auth_client, admin):
            snaps = (await client.get(f"{BASE}/snapshots")).json()["items"]
            assert (
                _payload_of(snaps[0])["monitors"][0]["request_headers"] == OLD_HEADERS
            )
            assert OLD_SECRET in snaps[0]["payload_json"]
    finally:
        await admin.aclose()


# --- API keys: writer-equivalent for mutations, never for credential reads -----------
@pytest.mark.parametrize("scopes", [["read"], ["read", "write"]])
async def test_api_keys_never_receive_full_snapshot_payload(auth_client, scopes):
    """A key must not harvest the org's *other* stored credentials.

    A ``write``-scoped key resolves to a synthetic ``admin`` membership
    and so passes every ``WriterRole`` gate — but masking off that
    synthetic role alone would hand a leaked integration key every
    credential in the org's config-snapshot history (#70's rule, extended
    to this surface).
    """
    await _apply_import(auth_client, name="v1 apply", headers=OLD_HEADERS)
    created = await _create_key(auth_client, f"Key 117 {scopes}", scopes)
    keyed = _keyed_client(created["key"])
    try:
        listed = await keyed.get(f"{BASE}/snapshots")
        assert listed.status_code == 200, listed.text
        assert OLD_SECRET not in listed.text
        snaps = listed.json()["items"]
        assert (
            _payload_of(snaps[0])["monitors"][0]["request_headers"] == EXPECTED_MASKED
        )
    finally:
        await keyed.aclose()

    # The human owner still sees the full value on the very same row.
    owner_snaps = (await auth_client.get(f"{BASE}/snapshots")).json()["items"]
    assert _payload_of(owner_snaps[0])["monitors"][0]["request_headers"] == OLD_HEADERS


# --- The mask is response-only -------------------------------------------------------
async def test_member_mask_is_response_only_and_stored_payload_is_untouched(
    auth_client,
):
    """Guards the ORM-row-writeback trap.

    Masking a payload in place would dirty the live instance and could
    persist ``********`` over the real stored document — silently
    destroying the snapshot's re-importable payload for the writers who
    depend on it. The stored row must keep the real credential after any
    number of member reads.
    """
    snapshot_id = await _apply_import(auth_client, name="v1 apply", headers=OLD_HEADERS)
    before = await _stored_payload(snapshot_id)
    assert OLD_SECRET in before

    member = await _make_teammate(auth_client, "reader117@test.io", role="member")
    try:
        for _ in range(3):
            assert (await member.get(f"{BASE}/snapshots")).status_code == 200
    finally:
        await member.aclose()

    after = await _stored_payload(snapshot_id)
    assert after == before, "member reads must never rewrite the stored payload"
    assert MASK not in after
    assert OLD_SECRET in after

    # And the owner still reads the full stored document afterwards.
    owner_snaps = (await auth_client.get(f"{BASE}/snapshots")).json()["items"]
    assert _payload_of(owner_snaps[0])["monitors"][0]["request_headers"] == OLD_HEADERS


# --- Monitors without headers ----------------------------------------------------------------
async def test_payload_monitor_without_headers_stays_null_for_member(auth_client):
    """A payload monitor that never had custom headers must not grow a masked one.

    Mirrors #70's and #112's "no headers" convention: ``None`` passes
    through untouched on this surface too (an empty dict becomes ``{}``,
    which is not the same as "unset").
    """
    await _apply_import(auth_client, name="plain apply", headers=None)
    member = await _make_teammate(auth_client, "reader117@test.io", role="member")
    try:
        listed = (await member.get(f"{BASE}/snapshots")).json()["items"]
        entry = _payload_of(listed[0])["monitors"][0]
        assert entry["request_headers"] is None
    finally:
        await member.aclose()


# --- Defensive: a corrupt stored payload is masked whole, not passed through -----------
async def test_corrupt_stored_payload_is_masked_whole_for_member(auth_client):
    """Hand-edited / legacy rows cannot smuggle a credential past the mask.

    ``payload_json`` is only ever written by the import handler, but a
    row whose text is not the expected document must not be echoed
    verbatim — the raw text may itself carry a credential (the same
    reasoning ``redact_headers_json`` documents for a malformed header
    column).
    """
    snapshot_id = await _apply_import(auth_client, name="v1 apply", headers=OLD_HEADERS)
    async with AsyncSessionLocal() as db:
        row = await db.get(ConfigSnapshot, snapshot_id)
        row.payload_json = json.dumps({"leaked": OLD_SECRET})
        await db.commit()

    member = await _make_teammate(auth_client, "reader117@test.io", role="member")
    try:
        resp = await member.get(f"{BASE}/snapshots")
        assert resp.status_code == 200, resp.text
        assert OLD_SECRET not in resp.text
        assert resp.json()["items"][0]["payload_json"] == MASK
    finally:
        await member.aclose()


# --- Org isolation of the masked history ---------------------------------------------------
async def test_snapshot_masking_never_crosses_orgs(auth_client):
    """Another org's owner sees its own (empty) history, never this org's rows."""
    await _apply_import(auth_client, name="v1 apply", headers=OLD_HEADERS)

    other = await _register_client(auth_client, "other117@test.io", "Other Org 117")
    try:
        assert (await other.get(f"{BASE}/snapshots")).json()["items"] == []
    finally:
        await other.aclose()

    # The source org's history is intact and still full-value for its owner.
    snaps = (await auth_client.get(f"{BASE}/snapshots")).json()["items"]
    assert len(snaps) == 1
    assert _payload_of(snaps[0])["monitors"][0]["request_headers"] == OLD_HEADERS


# --- The read/import RBAC contract is unchanged ---------------------------------------------
async def test_reads_stay_open_to_members_and_import_stays_writer_gated(auth_client):
    """The fix masks a read; it must not tighten RBAC on either surface.

    ``GET /config/snapshots`` stays open to every org member (a member
    may still see the history's shape and metadata) while the import
    remains ``WriterRole``-gated — pinning the pre-existing contract
    that #117 must not regress.
    """
    await _apply_import(auth_client, name="v1 apply", headers=OLD_HEADERS)
    member = await _make_teammate(auth_client, "reader117@test.io", role="member")
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    try:
        assert (await member.get(f"{BASE}/snapshots")).status_code == 200
        assert (await member.post(f"{BASE}/import", json={"name": "sneaky"})).status_code == 403
        assert (await anon.get(f"{BASE}/snapshots")).status_code == 401
        # The member's masked read wrote nothing: still one monitor, one snapshot.
        assert len((await auth_client.get(MONITORS_BASE)).json()) == 1
        assert len((await auth_client.get(f"{BASE}/snapshots")).json()["items"]) == 1
    finally:
        await member.aclose()
        await anon.aclose()
