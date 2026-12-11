"""Issue #92: the dashboard share token must not leak to read-only members.

``CustomDashboard.share_token`` is the sole capability credential for the
public, unauthenticated read-only view at
``GET /api/v1/public/dashboards/{share_token}`` (gated only by the token
plus ``is_public``). It is generated once at creation, is not part of the
patch schema, and there is no rotation endpoint — so it is an immutable
handle that becomes a live public URL the moment an admin marks the
dashboard public.

Every member-facing read (list/get) returned it verbatim while they depend
only on ``get_current_org``, and all mutations are owner/admin-only
(``WriterRole``). A read-only member could therefore harvest the token
while the dashboard is private, and the same token becomes a shareable
public URL — and can be reshared outside the org during any later public
window. This is the same capability-token pattern as the heartbeat ping
and inbound ingest tokens (#76).

Following the repo's credential rules (#64 webhook secrets, #69 alert
channels, #70 custom headers, #76 capability tokens), member-facing reads
mask the token with the shared ``REDACTED_VALUE`` for everyone but a
*human* writer role; API keys of either scope resolve to a synthetic admin
membership and are masked too — a stored, shareable integration key must
never harvest the org's other stored secrets. The deliberate asymmetries
(mirroring #76): a ``WriterRole``-gated create echoes the freshly minted
token (the capture moment — the caller's own request just generated it),
while a patch re-echoes only to human writers (the stored token was never
submitted by the caller, so a write-scoped key's PATCH response must not
become a harvest channel — the write-path echo gap #87 left open for
routing rules is deliberately not replicated here).

Masks are response-only — never written back to the ORM row — so the
public share endpoint keeps working with the real token after any member
read. The response shape is unchanged (``share_token`` stays a string), so
no frontend/type changes are needed; read-only viewers simply see the mask
where the share URL was (exactly as #76 did for the ping/ingest URLs).
"""
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.redact import REDACTED_VALUE
from app.main import app

DASHBOARDS = "/api/v1/dashboards"
PUBLIC = "/api/v1/public/dashboards"

#: Stand-in the backend substitutes for a masked credential value.
MASK = REDACTED_VALUE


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


async def _create_dashboard(auth_client, name: str = "Ops overview", **overrides) -> dict:
    payload = {"name": name, "widgets": [{"type": "uptime_summary"}]}
    payload.update(overrides)
    resp = await auth_client.post(DASHBOARDS, json=payload)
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


def _anon_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


# --- Member-facing reads: list / get -----------------------------------------------
async def test_member_dashboard_list_and_get_redact_share_token(auth_client):
    created = await _create_dashboard(auth_client)
    token = created["share_token"]
    member = await _make_teammate(auth_client, "reader92@test.io", role="member")

    # List: the token is masked, the rest of the dashboard stays readable.
    listed = await member.get(DASHBOARDS)
    assert listed.status_code == 200, listed.text
    assert token not in listed.text
    by_id = {row["id"]: row for row in listed.json()}
    assert by_id[created["id"]]["share_token"] == MASK
    assert by_id[created["id"]]["name"] == "Ops overview"
    assert by_id[created["id"]]["is_public"] is False

    # Single get: same mask.
    single = await member.get(f"{DASHBOARDS}/{created['id']}")
    assert single.status_code == 200, single.text
    assert token not in single.text
    assert single.json()["share_token"] == MASK
    assert single.json()["name"] == "Ops overview"


# --- Human writers keep the full token ----------------------------------------------
async def test_owner_and_admin_dashboard_reads_see_full_share_token(auth_client):
    created = await _create_dashboard(auth_client)
    token = created["share_token"]
    admin = await _make_teammate(auth_client, "admin92@test.io", role="admin")

    for client in (auth_client, admin):
        by_id = {row["id"]: row for row in (await client.get(DASHBOARDS)).json()}
        assert by_id[created["id"]]["share_token"] == token
        single = await client.get(f"{DASHBOARDS}/{created['id']}")
        assert single.json()["share_token"] == token


# --- The mask is response-only ------------------------------------------------------
async def test_member_dashboard_read_never_persists_the_mask(auth_client):
    """Guards the ORM-row-mutation trap: masking in place would dirty the
    live instance and could write ``********`` over the real token, silently
    breaking the public share URL. The public view must keep working with the
    real token after any member read."""
    created = await _create_dashboard(auth_client)
    token = created["share_token"]
    # Make it public so the public endpoint serves it with the real token.
    toggled = await auth_client.patch(
        f"{DASHBOARDS}/{created['id']}", json={"is_public": True}
    )
    assert toggled.status_code == 200, toggled.text

    member = await _make_teammate(auth_client, "reader92@test.io", role="member")
    assert (await member.get(DASHBOARDS)).status_code == 200
    assert (await member.get(f"{DASHBOARDS}/{created['id']}")).status_code == 200

    # The owner still sees the full token on the very same dashboard ...
    after = await auth_client.get(f"{DASHBOARDS}/{created['id']}")
    assert after.json()["share_token"] == token
    # ... and the public view still works with the real token, unauthenticated.
    anon = _anon_client()
    try:
        public = await anon.get(f"{PUBLIC}/{token}")
        assert public.status_code == 200, public.text
        # the public payload never carries the token or the org id
        assert "share_token" not in public.json()
        assert "org_id" not in public.json()
    finally:
        await anon.aclose()


# --- Writer-gated create: the capture moment -----------------------------------------
async def test_dashboard_create_echoes_full_token_to_writer(auth_client):
    """The capture moment: the WriterRole-gated create returns the freshly
    minted token the caller needs to build the share URL."""
    created = await _create_dashboard(auth_client)
    assert created["share_token"]
    assert created["share_token"] != MASK


# --- Writer-gated patch: human writers only (no echo gap) ----------------------------
async def test_dashboard_patch_echoes_token_to_human_writer_only(auth_client):
    """A patch re-echoes the *stored* token only to a human writer.

    Unlike the routing-rule echo (#87), the share token is pre-existing and
    never sent by the PATCH caller, so a write-scoped key's PATCH response
    must not become a harvest channel (mirrors #76's heartbeat/inbound
    patch rule)."""
    created = await _create_dashboard(auth_client)
    token = created["share_token"]

    # A human writer patch echoes the full token.
    patched = await auth_client.patch(
        f"{DASHBOARDS}/{created['id']}", json={"name": "Renamed"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["share_token"] == token

    # A write-scoped key patch gets the mask; the stored token is untouched.
    created_key = await _create_key(auth_client, "Writer key 92", ["read", "write"])
    async with _keyed_client(created_key["key"]) as keyed:
        resp = await keyed.patch(
            f"{DASHBOARDS}/{created['id']}", json={"name": "Renamed again"}
        )
        assert resp.status_code == 200, resp.text
        assert resp.json()["share_token"] == MASK
    after = await auth_client.get(f"{DASHBOARDS}/{created['id']}")
    assert after.json()["share_token"] == token


# --- API keys: writer-equivalent for mutations, never for token reads ----------------
@pytest.mark.parametrize("scopes", [["read"], ["read", "write"]])
async def test_api_keys_never_receive_dashboard_share_token(auth_client, scopes):
    """A key must not harvest the org's *other* stored credentials.

    A ``write``-scoped key resolves to a synthetic ``admin`` membership and
    so passes every ``WriterRole`` gate — masking keys off that synthetic
    role alone (the obvious implementation) would hand a leaked integration
    key every dashboard share token in the org. Both scopes are masked on
    the reads they can reach (#92, mirroring #76's capability-token rule)."""
    created = await _create_dashboard(auth_client)
    token = created["share_token"]
    created_key = await _create_key(auth_client, f"Key 92 {scopes}", scopes)

    async with _keyed_client(created_key["key"]) as keyed:
        listed = await keyed.get(DASHBOARDS)
        assert listed.status_code == 200, listed.text
        assert token not in listed.text
        assert {row["id"]: row for row in listed.json()}[created["id"]][
            "share_token"
        ] == MASK

        single = await keyed.get(f"{DASHBOARDS}/{created['id']}")
        assert single.status_code == 200, single.text
        assert token not in single.text
        assert single.json()["share_token"] == MASK

    # The human owner still sees the full token on the very same dashboard.
    after = await auth_client.get(f"{DASHBOARDS}/{created['id']}")
    assert after.json()["share_token"] == token


async def test_write_scoped_key_create_still_echoes_its_own_token(auth_client):
    """The deliberate create asymmetry, pinned so it does not read as an
    oversight: a key never *harvests* stored tokens, but a WriterRole-gated
    create returns the token its own request just minted — it reveals nothing
    that pre-existed the caller's action (mirrors #76)."""
    created_key = await _create_key(auth_client, "ByKey 92", ["read", "write"])
    async with _keyed_client(created_key["key"]) as keyed:
        resp = await keyed.post(
            DASHBOARDS, json={"name": "ByKey view", "widgets": []}
        )
        assert resp.status_code == 201, resp.text
        token = resp.json()["share_token"]
        assert token != MASK
        # The minted token is real: make it public and the public endpoint
        # serves it (unauthenticated).
        pub = await keyed.patch(
            f"{DASHBOARDS}/{resp.json()['id']}", json={"is_public": True}
        )
        assert pub.status_code == 200, pub.text
        anon = _anon_client()
        try:
            public = await anon.get(f"{PUBLIC}/{token}")
            assert public.status_code == 200, public.text
        finally:
            await anon.aclose()


# --- The mutations stay owner/admin-only (the gate the redaction complements) --------
async def test_member_mutations_on_dashboard_stay_403(auth_client):
    created = await _create_dashboard(auth_client)
    member = await _make_teammate(auth_client, "reader92@test.io", role="member")

    assert (await member.post(DASHBOARDS, json={"name": "Nope"})).status_code == 403
    assert (
        await member.patch(f"{DASHBOARDS}/{created['id']}", json={"name": "Nope"})
    ).status_code == 403
    assert (await member.delete(f"{DASHBOARDS}/{created['id']}")).status_code == 403
