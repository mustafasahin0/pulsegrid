"""Issue #76: heartbeat ping tokens and inbound ingest tokens must not
leak to read-only members or API keys.

``Heartbeat.token`` is the capability secret inside the public,
unauthenticated ping URL (``GET|POST /ping/{token}`` — it flips the
heartbeat up and auto-resolves its open incidents), and
``InboundIntegration.ingest_token`` is the sole credential for
``POST /ingest/{ingest_token}`` (stores an event and can open an
incident). Both were returned verbatim by every member-facing read
while all mutations on the same resources are owner/admin-only
(``WriterRole``), so a read-only member could ping a dead cron job
"up" forever or forge inbound alerts/incidents.

Following the repo's credential rules (#64 webhook secrets, #69
alert channels, #70 custom headers), member-facing reads mask the
token for everyone but a *human* writer role; API keys of either
scope resolve to a synthetic admin membership and are masked too — a
stored, shareable integration key must never harvest the org's other
stored secrets. The deliberate asymmetries: a ``WriterRole``-gated
create echoes the freshly minted token (the capture moment — the
caller's own request just generated it, mirroring the alert-channel
create echo and the on-call calendar-token mint), while a patch
re-echoes only to human writers (the token is pre-existing and was
not submitted by the caller, so a write-scoped key's PATCH response
must not become a harvest channel).

Masks are response-only — never written back to the ORM row — so the
public ping/ingest endpoints keep working with the real token after
any member read.
"""
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.redact import REDACTED_VALUE
from app.main import app

HEARTBEATS = "/api/v1/heartbeats"
INBOUND = "/api/v1/inbound-integrations"
INGEST = "/api/v1/ingest"
PING = "/api/v1/ping"

#: Stand-in the backend substitutes for a masked credential value.
MASK = REDACTED_VALUE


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


async def _create_heartbeat(auth_client, name="Nightly backup") -> dict:
    resp = await auth_client.post(HEARTBEATS, json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_integration(auth_client, name="PagerDuty") -> dict:
    resp = await auth_client.post(INBOUND, json={"name": name})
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


# --- Heartbeats: member-facing list -----------------------------------------------


async def test_member_heartbeat_list_redacts_ping_token(auth_client):
    hb = await _create_heartbeat(auth_client)
    member = await _make_teammate(auth_client, "reader76@test.io", role="member")

    resp = await member.get(HEARTBEATS)
    assert resp.status_code == 200, resp.text
    assert hb["token"] not in resp.text
    listed = resp.json()[0]
    assert listed["token"] == MASK
    # Non-secret fields stay readable — a member can still see the
    # heartbeat's state without learning its ping credential.
    assert listed["name"] == "Nightly backup"
    assert listed["status"] == "pending"
    assert listed["is_active"] is True


async def test_owner_and_admin_heartbeat_reads_see_full_token(auth_client):
    hb = await _create_heartbeat(auth_client)
    admin = await _make_teammate(auth_client, "admin76@test.io", role="admin")

    for client in (auth_client, admin):
        resp = await client.get(HEARTBEATS)
        assert resp.status_code == 200, resp.text
        assert resp.json()[0]["token"] == hb["token"]


async def test_member_heartbeat_read_never_persists_the_mask(auth_client, client):
    """The mask is response-only — the stored token must survive.

    Guards the ORM-row-mutation trap: masking in place would dirty the
    live instance and could write ``********`` over the real token,
    silently breaking the customer's cron job. The public ping with the
    real token must keep working after any member read.
    """
    hb = await _create_heartbeat(auth_client)
    member = await _make_teammate(auth_client, "reader76@test.io", role="member")

    assert (await member.get(HEARTBEATS)).status_code == 200

    # The owner still sees the full token ...
    assert (await auth_client.get(HEARTBEATS)).json()[0]["token"] == hb["token"]
    # ... and the cron job can still ping with it.
    ping = await client.get(f"{PING}/{hb['token']}")
    assert ping.status_code == 200, ping.text
    assert ping.json() == {"status": "ok", "name": "Nightly backup"}


async def test_heartbeat_create_echoes_full_token_to_writer(auth_client):
    """The capture moment: the WriterRole-gated create returns the
    freshly minted token the caller needs to build the cron snippet."""
    created = await _create_heartbeat(auth_client)
    assert created["token"]
    assert created["token"] != MASK


async def test_heartbeat_patch_echoes_token_to_human_writer_only(auth_client):
    """A patch re-echoes the *stored* token only to a human writer.

    Unlike #70's header echo (the caller submitted those values), the
    ping token is pre-existing and never sent by the PATCH caller, so a
    write-scoped key's PATCH response must not become a harvest channel.
    """
    hb = await _create_heartbeat(auth_client)

    patched = await auth_client.patch(
        f"{HEARTBEATS}/{hb['id']}", json={"name": "Nightly backup v2"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["token"] == hb["token"]

    created = await _create_key(auth_client, "Writer key 76", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.patch(
            f"{HEARTBEATS}/{hb['id']}", json={"name": "Nightly backup v3"}
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["token"] == MASK
        # The stored token is untouched by the masked echo.
        assert (await auth_client.get(HEARTBEATS)).json()[0]["token"] == hb["token"]


# --- Inbound integrations: member-facing list & get --------------------------------


async def test_member_inbound_list_and_get_redact_ingest_token(auth_client):
    integration = await _create_integration(auth_client)
    member = await _make_teammate(auth_client, "reader76@test.io", role="member")

    listed = await member.get(INBOUND)
    assert listed.status_code == 200, listed.text
    assert integration["ingest_token"] not in listed.text
    assert listed.json()[0]["ingest_token"] == MASK

    single = await member.get(f"{INBOUND}/{integration['id']}")
    assert single.status_code == 200, single.text
    assert integration["ingest_token"] not in single.text
    assert single.json()["ingest_token"] == MASK
    # Non-secret fields stay readable.
    assert single.json()["name"] == "PagerDuty"
    assert single.json()["auto_create_incident"] is True


async def test_owner_and_admin_inbound_reads_see_full_token(auth_client):
    integration = await _create_integration(auth_client)
    admin = await _make_teammate(auth_client, "admin76@test.io", role="admin")

    for client in (auth_client, admin):
        assert (await client.get(INBOUND)).json()[0]["ingest_token"] == (
            integration["ingest_token"]
        )
        single = await client.get(f"{INBOUND}/{integration['id']}")
        assert single.json()["ingest_token"] == integration["ingest_token"]


async def test_member_inbound_read_never_persists_the_mask(auth_client, client):
    """Response-only mask: the stored ingest token survives a member read
    and the public ingest endpoint keeps working with the real token."""
    integration = await _create_integration(auth_client, name="CI alerts")
    member = await _make_teammate(auth_client, "reader76@test.io", role="member")

    assert (await member.get(INBOUND)).status_code == 200
    assert (
        await member.get(f"{INBOUND}/{integration['id']}")
    ).status_code == 200

    assert (await auth_client.get(INBOUND)).json()[0]["ingest_token"] == (
        integration["ingest_token"]
    )
    ingest = await client.post(
        f"{INGEST}/{integration['ingest_token']}", json={"title": "Disk 80%"}
    )
    assert ingest.status_code == 200, ingest.text
    assert ingest.json()["received"] is True


async def test_inbound_create_echoes_full_token_to_writer(auth_client):
    created = await _create_integration(auth_client)
    assert created["ingest_token"]
    assert created["ingest_token"] != MASK


async def test_inbound_patch_echoes_token_to_human_writer_only(auth_client):
    integration = await _create_integration(auth_client)

    patched = await auth_client.patch(
        f"{INBOUND}/{integration['id']}", json={"name": "PagerDuty v2"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["ingest_token"] == integration["ingest_token"]

    created = await _create_key(auth_client, "Writer key 76b", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.patch(
            f"{INBOUND}/{integration['id']}", json={"name": "PagerDuty v3"}
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["ingest_token"] == MASK
        assert (await auth_client.get(INBOUND)).json()[0]["ingest_token"] == (
            integration["ingest_token"]
        )


# --- API keys: writer-equivalent for mutations, never for token reads ---------------


@pytest.mark.parametrize("scopes", [["read"], ["read", "write"]])
async def test_api_keys_never_receive_capability_tokens(auth_client, scopes):
    """A key must not harvest the org's *other* stored credentials.

    A ``write``-scoped key resolves to a synthetic ``admin`` membership
    and so passes every ``WriterRole`` gate — but a key is a stored,
    shareable integration credential and must never be able to read the
    heartbeat ping tokens or ingest tokens (mirroring #64's
    webhook-secret rule, #69's alert-channel rule and #70's
    header-credential rule).
    """
    hb = await _create_heartbeat(auth_client)
    integration = await _create_integration(auth_client)
    created = await _create_key(auth_client, f"Key 76 {scopes}", scopes)

    async with _keyed_client(created["key"]) as keyed:
        listed = await keyed.get(HEARTBEATS)
        assert listed.status_code == 200, listed.text
        assert hb["token"] not in listed.text
        assert listed.json()[0]["token"] == MASK

        integrations = await keyed.get(INBOUND)
        assert integrations.status_code == 200, integrations.text
        assert integration["ingest_token"] not in integrations.text
        assert integrations.json()[0]["ingest_token"] == MASK

        single = await keyed.get(f"{INBOUND}/{integration['id']}")
        assert single.status_code == 200, single.text
        assert integration["ingest_token"] not in single.text
        assert single.json()["ingest_token"] == MASK

    # The human owner still sees the full values on the very same data.
    assert (await auth_client.get(HEARTBEATS)).json()[0]["token"] == hb["token"]
    assert (await auth_client.get(INBOUND)).json()[0]["ingest_token"] == (
        integration["ingest_token"]
    )


@pytest.mark.parametrize("scopes", [["read", "write"]])
async def test_write_scoped_key_create_still_echoes_its_own_token(
    auth_client, scopes
):
    """The deliberate create asymmetry, pinned so it does not read as
    an oversight: a key never *harvests* stored tokens, but a
    WriterRole-gated create returns the token its own request just
    minted — it reveals nothing that pre-existed the caller's action
    (matching the alert-channel create echo and the calendar-token
    mint)."""
    created = await _create_key(auth_client, "ByKey 76", scopes)
    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.post(HEARTBEATS, json={"name": "ByKey cron"})
        assert resp.status_code == 201, resp.text
        token = resp.json()["token"]
        assert token != MASK
        # The minted token is real: the public ping accepts it.
        ping = await keyed.get(f"{PING}/{token}")
        assert ping.status_code == 200, ping.text


# --- The mutations stay owner/admin-only (the gate the redaction complements) -------


async def test_member_mutations_on_both_resources_stay_403(auth_client):
    hb = await _create_heartbeat(auth_client)
    integration = await _create_integration(auth_client)
    member = await _make_teammate(auth_client, "reader76@test.io", role="member")

    assert (
        await member.post(HEARTBEATS, json={"name": "Nope"})
    ).status_code == 403
    assert (
        await member.patch(f"{HEARTBEATS}/{hb['id']}", json={"name": "Nope"})
    ).status_code == 403
    assert (await member.delete(f"{HEARTBEATS}/{hb['id']}")).status_code == 403
    assert (
        await member.post(INBOUND, json={"name": "Nope"})
    ).status_code == 403
    assert (
        await member.patch(f"{INBOUND}/{integration['id']}", json={"name": "Nope"})
    ).status_code == 403
    assert (
        await member.delete(f"{INBOUND}/{integration['id']}")
    ).status_code == 403
