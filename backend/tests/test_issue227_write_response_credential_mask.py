"""Issue #227: writer-gated monitor *write* responses leaked header credentials.

The read-side redaction rules (#70 monitor headers, #112 revision
snapshots, #64 webhook secrets, #69 alert-channel config) all funnel
through one policy — :func:`~app.core.redact.can_reveal_credentials`:
full values go only to a *human* writer role, and API keys of either
scope always get the key-preserving mask, because a key is a stored,
shareable integration credential that must never harvest the org's
*other* stored credentials.

The three writer-gated *write* endpoints bypassed that policy entirely:

* ``PATCH /api/v1/monitors/{id}`` hardcoded ``reveal_secrets=True``, so
  a ``name``-only patch returned the monitor's whole stored header map —
  including secrets the caller never submitted and, for a key, cannot
  read on GET anywhere else.
* ``POST /api/v1/monitors`` hardcoded it too (the issue body did not
  name this site; it is the same unconditional reveal).
* ``POST /api/v1/monitors/{id}/revisions/{rid}/restore`` returned the
  raw ORM row behind ``response_model=MonitorRead``, so it never reached
  ``_monitor_read`` at all and had no mask to disable. It is the worst
  of the three: the caller submits no credentials, and the echoed values
  can be *historical* ones already rotated out of the live row.

Together that made the read-side masking trivially circumvented — a
``write``-scoped key resolves to a synthetic ``admin`` membership,
passes every ``WriterRole`` gate, and one PATCH harvested the target
credentials the same key is masked away from on every read.

The fix routes all three through the shared policy. Two conditions
matter and both are pinned here:

* **principal** — an API key is masked on writes exactly as on reads;
* **submitted** — a response only echoes a credential field the request
  actually carried, so a partial PATCH from a *human* writer no longer
  returns stored secrets it was never given.

And the mask stays response-only throughout (the trap
``test_issue70_header_credential_redaction.
test_member_monitor_read_never_persists_the_mask`` guards): masking the
ORM row instead of the serialized object would write ``********`` over
the live credential, breaking later restores and the worker's probes —
a data-corruption regression worse than the leak.
"""
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.main import app

BASE = "/api/v1/monitors"
#: Stand-in the backend substitutes for a masked credential value.
MASK = "********"

LIVE_SECRET = "sk-live-WRITERESPONSE227"
OLD_SECRET = "sk-live-ROTATEDOUT227"
LIVE_HEADERS = {"X-API-Key": LIVE_SECRET, "Accept": "application/json"}
OLD_HEADERS = {"X-API-Key": OLD_SECRET, "Accept": "application/json"}
#: The same key set masked — a caller may still see which headers a
#: monitor sends, never any of their values.
EXPECTED_MASKED = {"X-API-Key": MASK, "Accept": MASK}

#: A ``write``-scoped key is the attacking principal: it resolves to a
#: synthetic ``admin`` membership and so passes every ``WriterRole``
#: gate on create/update/restore.
WRITE_SCOPES = ["read", "write"]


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


async def _create_monitor(
    auth_client, name: str, *, headers: dict | None = None, **overrides
) -> dict:
    """Create a monitor. Version 1's snapshot records the *post-create* state.

    ``record_revision`` takes the snapshot after the caller applies its
    changes, so a freshly created monitor's v1 already holds whatever
    headers it was created with.
    """
    payload = {
        "name": name,
        "url": f"https://{name.lower()}.test.io/health",
        "request_headers_json": json.dumps(headers or LIVE_HEADERS),
    }
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _rotate_headers(auth_client, monitor_id: int, headers: dict) -> None:
    """An admin rotates the target credential; v2 records the new headers.

    ``OLD_HEADERS`` created at v1 is then rotated *out* of the live row,
    which is the issue's "historical credentials already rotated out of
    the live row" case a restore must not hand back in full.
    """
    resp = await auth_client.patch(
        f"{BASE}/{monitor_id}",
        json={"request_headers_json": json.dumps(headers)},
    )
    assert resp.status_code == 200, resp.text
    assert json.loads(resp.json()["request_headers_json"]) == headers


async def _make_monitor_with_rotated_v1(auth_client, name: str) -> dict:
    """A monitor whose v1 snapshot holds a credential that is no longer live.

    Created with ``OLD_HEADERS`` (recorded as v1), then rotated to
    ``LIVE_HEADERS`` (recorded as v2, and the live value). Restoring v1
    therefore re-applies a secret that has already been rotated out of
    the live row — the issue's worst case for a restore response.
    """
    monitor = await _create_monitor(auth_client, name, headers=OLD_HEADERS)
    await _rotate_headers(auth_client, monitor["id"], LIVE_HEADERS)
    return monitor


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


def _restore_path(monitor_id: int, revision_id: int) -> str:
    return f"{BASE}/{monitor_id}/revisions/{revision_id}/restore"


async def _revision_id_at_version(auth_client, monitor_id: int, version: int) -> int:
    revisions = (await auth_client.get(f"{BASE}/{monitor_id}/revisions")).json()
    match = next(r for r in revisions if r["version"] == version)
    return match["id"]


# --- The leak: an API-key principal on the three write endpoints -------------------
async def test_api_key_partial_patch_does_not_echo_stored_headers(auth_client):
    """The issue's primary reproduction: ``{"name": …}`` must not return headers.

    The patch body carries no ``request_headers_json``, yet the old
    unconditional ``reveal_secrets=True`` returned the monitor's whole
    stored header map. A key that is masked on GET must not be able to
    read the same secret through a write endpoint.
    """
    monitor = await _create_monitor(auth_client, "Leak")
    created = await _create_key(auth_client, "Key 227 patch", WRITE_SCOPES)
    keyed = _keyed_client(created["key"])
    try:
        # The key can confirm it is masked on the read path first — the
        # asymmetry this issue is about, stated in one test.
        before = await keyed.get(f"{BASE}/{monitor['id']}")
        assert before.status_code == 200, before.text
        assert LIVE_SECRET not in before.text
        assert (
            json.loads(before.json()["request_headers_json"]) == EXPECTED_MASKED
        )

        resp = await keyed.patch(f"{BASE}/{monitor['id']}", json={"name": "Renamed"})
        assert resp.status_code == 200, resp.text
        # The non-credential field the patch did carry is applied.
        assert resp.json()["name"] == "Renamed"
        # The secret is nowhere in the response, and the credential field
        # comes back in the key-preserving mask rather than in full.
        assert LIVE_SECRET not in resp.text
        assert (
            json.loads(resp.json()["request_headers_json"]) == EXPECTED_MASKED
        )
    finally:
        await keyed.aclose()


async def test_api_key_create_response_masks_headers_even_when_submitted(
    auth_client,
):
    """``POST /monitors`` is the second unconditional reveal.

    The issue body named only the PATCH and restore sites; create has
    the same hardcoded ``reveal_secrets=True``. A key gets the mask here
    too — even for the headers it just submitted — so that "masked on
    every read" is actually true for the principal.
    """
    created = await _create_key(auth_client, "Key 227 create", WRITE_SCOPES)
    keyed = _keyed_client(created["key"])
    try:
        resp = await keyed.post(
            BASE,
            json={
                "name": "ByKey227",
                "url": "https://bykey227.test.io/health",
                "request_headers_json": json.dumps(LIVE_HEADERS),
            },
        )
        assert resp.status_code == 201, resp.text
        assert LIVE_SECRET not in resp.text
        assert json.loads(resp.json()["request_headers_json"]) == EXPECTED_MASKED
        # The create itself is not affected by the response masking:
        # the row stores the real credential the key submitted.
        stored = (await auth_client.get(f"{BASE}/{resp.json()['id']}")).json()
        assert (
            json.loads(stored["request_headers_json"]) == LIVE_HEADERS
        )
    finally:
        await keyed.aclose()


async def test_api_key_restore_response_masks_headers(auth_client):
    """``restore`` returned the raw ORM row — no serializer, no mask.

    This is the worst of the three sites: the caller submits no
    credentials at all, and the echoed values can be *historical* ones
    already rotated out of the live row, so restoring v1 must not hand
    back the secret v2 replaced.
    """
    monitor = await _make_monitor_with_rotated_v1(auth_client, "Restore")
    v1 = await _revision_id_at_version(auth_client, monitor["id"], 1)

    created = await _create_key(auth_client, "Key 227 restore", WRITE_SCOPES)
    keyed = _keyed_client(created["key"])
    try:
        resp = await keyed.post(_restore_path(monitor["id"], v1))
        assert resp.status_code == 200, resp.text
        # Neither the restored (historical) secret nor the live one may
        # appear anywhere in the response body.
        assert OLD_SECRET not in resp.text
        assert LIVE_SECRET not in resp.text
        assert (
            json.loads(resp.json()["request_headers_json"]) == EXPECTED_MASKED
        )
        # The restore still happened — masking the response is not a
        # no-op guard that skips the write.
        live = (await auth_client.get(f"{BASE}/{monitor['id']}")).json()
        assert json.loads(live["request_headers_json"]) == OLD_HEADERS
    finally:
        await keyed.aclose()


# --- The counter-case: a human writer keeps what it is entitled to ------------------
@pytest.mark.parametrize("role", ["owner", "admin"])
async def test_human_writer_write_responses_still_reveal(auth_client, role):
    """The same three calls as a human writer are NOT masked.

    Pins the other side of the policy, so "mask everything" would be as
    visible a regression as "reveal everything": a human owner/admin is
    the tier that creates and rotates these credentials.
    """
    monitor = await _make_monitor_with_rotated_v1(auth_client, "Human")
    v1 = await _revision_id_at_version(auth_client, monitor["id"], 1)

    if role == "owner":
        client = auth_client
    else:
        client = await _make_teammate(auth_client, f"admin227-{role}@test.io", role)
    try:
        # PATCH carrying the credential field: echoed in full.
        patched = await client.patch(
            f"{BASE}/{monitor['id']}",
            json={"request_headers_json": json.dumps(LIVE_HEADERS)},
        )
        assert patched.status_code == 200, patched.text
        assert (
            json.loads(patched.json()["request_headers_json"]) == LIVE_HEADERS
        )

        # Restore: full values, including the historical secret the key
        # is denied above.
        restored = await client.post(_restore_path(monitor["id"], v1))
        assert restored.status_code == 200, restored.text
        assert json.loads(restored.json()["request_headers_json"]) == OLD_HEADERS
    finally:
        if client is not auth_client:
            await client.aclose()


async def test_human_partial_patch_does_not_echo_stored_headers(auth_client):
    """A ``name``-only PATCH from a human writer comes back masked too.

    The old justification for ``reveal_secrets=True`` — "they echo back
    credentials the caller itself just submitted" — is false for a
    partial patch. This is not a privilege boundary (a human writer can
    read the values on GET) but it is the policy the write path now
    shares with every other surface: a response echoes what the request
    carried, nothing more.
    """
    monitor = await _create_monitor(auth_client, "Partial")

    resp = await auth_client.patch(f"{BASE}/{monitor['id']}", json={"name": "Partial2"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Partial2"
    assert LIVE_SECRET not in resp.text
    assert json.loads(resp.json()["request_headers_json"]) == EXPECTED_MASKED

    # The stored credential is untouched by the masked response.
    stored = (await auth_client.get(f"{BASE}/{monitor['id']}")).json()
    assert json.loads(stored["request_headers_json"]) == LIVE_HEADERS


# --- The mask is response-only ------------------------------------------------------
async def test_write_response_mask_never_persists_over_the_credential(auth_client):
    """Guards the ORM-row-mutation trap on all three write paths.

    ``_monitor_read`` / ``_revision_read`` apply the mask to the
    serialized object and never to the row. Masking in place would dirty
    the live instance and could write ``********`` over the real stored
    credential — silently breaking a later restore (which re-applies the
    snapshot) and the worker's probes. A key's masked create/update/
    restore must therefore leave the stored credential intact.
    """
    monitor = await _make_monitor_with_rotated_v1(auth_client, "Persist")
    v1 = await _revision_id_at_version(auth_client, monitor["id"], 1)

    created = await _create_key(auth_client, "Key 227 persist", WRITE_SCOPES)
    keyed = _keyed_client(created["key"])
    try:
        # Masked create (key submits its own headers).
        made = await keyed.post(
            BASE,
            json={
                "name": "ByKeyPersist",
                "url": "https://bypersist227.test.io/health",
                "request_headers_json": json.dumps(LIVE_HEADERS),
            },
        )
        assert made.status_code == 201, made.text
        made_id = made.json()["id"]

        # Masked partial PATCH on the monitor with stored secrets.
        assert (
            await keyed.patch(f"{BASE}/{monitor['id']}", json={"name": "PersistK"})
        ).status_code == 200
        # Masked restore of the historical snapshot.
        assert (
            await keyed.post(_restore_path(monitor["id"], v1))
        ).status_code == 200
    finally:
        await keyed.aclose()

    # Every stored credential survived all three masked writes.
    live = (await auth_client.get(f"{BASE}/{monitor['id']}")).json()
    assert json.loads(live["request_headers_json"]) == OLD_HEADERS
    made_row = (await auth_client.get(f"{BASE}/{made_id}")).json()
    assert json.loads(made_row["request_headers_json"]) == LIVE_HEADERS
    # The revision snapshots the restore re-applies are still real too.
    revisions = (await auth_client.get(f"{BASE}/{monitor['id']}/revisions")).json()
    v1_row = next(r for r in revisions if r["version"] == 1)
    assert (
        json.loads(v1_row["snapshot"]["request_headers_json"]) == OLD_HEADERS
    )
    # And a later human restore still re-applies the REAL credential.
    restored = await auth_client.post(_restore_path(monitor["id"], v1))
    assert restored.status_code == 200, restored.text
    assert json.loads(restored.json()["request_headers_json"]) == OLD_HEADERS


# --- Response shape parity -----------------------------------------------------------
async def test_restore_response_keeps_the_full_monitor_read_shape(auth_client):
    """Routing restore through ``_monitor_read`` must not drop a field.

    The endpoint used to return the raw ORM row and let
    ``response_model=MonitorRead`` serialize it. It now returns the
    serialized object itself, so the response contract has to be
    unchanged apart from the credential masking — including the
    response-only fields the handler stamps by hand.
    """
    monitor = await _create_monitor(auth_client, "Shape")
    v1 = await _revision_id_at_version(auth_client, monitor["id"], 1)

    restored = await auth_client.post(_restore_path(monitor["id"], v1))
    assert restored.status_code == 200, restored.text
    body = restored.json()

    expected = set(monitor)
    assert expected <= set(body), f"restore response lost fields: {expected - set(body)}"
    # Identity and the fields the restore actually re-applies.
    assert body["id"] == monitor["id"]
    assert body["org_id"] == monitor["org_id"]
    assert body["name"] == "Shape"
    assert body["url"] == monitor["url"]
    assert body["interval_seconds"] == monitor["interval_seconds"]
    assert body["is_active"] is True
    assert body["regions"] == monitor["regions"]
    assert body["tags"] == monitor["tags"]
    assert body["created_at"] == monitor["created_at"]
    # Response-only fields are present (null for a cloud monitor with no
    # checks yet) rather than missing from the document.
    assert body["probe_agent_name"] is None
    assert body["ssl_expiry_days"] is None
    assert json.loads(body["request_headers_json"]) == LIVE_HEADERS


async def test_monitor_without_headers_stays_null_on_write_responses(auth_client):
    """#70's "no headers" convention holds on the write path too.

    A monitor that never had custom headers must not grow a masked one
    from a create, a partial PATCH or a restore.
    """
    made = await auth_client.post(
        BASE,
        json={"name": "Plain227", "url": "https://plain227.test.io/health"},
    )
    assert made.status_code == 201, made.text
    assert made.json()["request_headers_json"] is None

    patched = await auth_client.patch(f"{BASE}/{made.json()['id']}", json={"name": "P2"})
    assert patched.status_code == 200, patched.text
    assert patched.json()["request_headers_json"] is None

    v1 = await _revision_id_at_version(auth_client, made.json()["id"], 1)
    restored = await auth_client.post(_restore_path(made.json()["id"], v1))
    assert restored.status_code == 200, restored.text
    assert restored.json()["request_headers_json"] is None
