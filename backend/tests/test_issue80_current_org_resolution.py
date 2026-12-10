"""Regression tests for issue #80: a user with memberships in several orgs
must be able to reach every one of them.

Before the fix, ``get_current_membership`` always resolved the first
Membership row by id and no org-selection mechanism existed, so a user who
accepted an invite to a second org stayed trapped in their first org forever
(`/auth/me`, every org-scoped endpoint, and the WebSocket org resolver all
derived context from membership #1).

The fix:
- Human (JWT) callers may select among their own orgs with an ``X-Org-Slug``
  header; a slug the caller is not a member of (or that does not exist) is a
  403 — never a silent fall-through to another tenant's context.
- ``GET /auth/orgs`` lists every org the caller belongs to (human-only),
  so clients can discover and offer the switch.
- The WebSocket resolver accepts a non-credential ``?org=<slug>`` query
  parameter (the JWT still rides in Sec-WebSocket-Protocol only, #79); an
  unknown/non-member slug closes with 1008 instead of streaming the wrong
  org's events.
- API-key principals stay bound to their key's org: the header is ignored
  for them (issue #64 semantics unchanged).
"""
import asyncio

from starlette.testclient import TestClient

from app.core import events as events_mod
from app.main import app

ALICE = {
    "email": "alice@a.io",
    "password": "supersecret1",
    "full_name": "Alice A",
    "org_name": "Alpha Org",
}
BOB = {
    "email": "bob@b.io",
    "password": "supersecret1",
    "full_name": "Bob B",
    "org_name": "Beta Org",
}
CAROL = {
    "email": "carol@c.io",
    "password": "supersecret1",
    "full_name": "Carol C",
    "org_name": "Gamma Org",
}

ALPHA_SLUG = "alpha-org"
BETA_SLUG = "beta-org"
GAMMA_SLUG = "gamma-org"


async def _register(client, payload: dict) -> str:
    resp = await client.post("/api/v1/auth/register", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()["access_token"]


async def _bearer(client, token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def _alice_joins_beta(client) -> tuple[dict, dict]:
    """Register Alice (Alpha), Bob (Beta), Carol (Gamma); Bob invites Alice;
    Alice accepts with her Bearer token.

    Returns ``(alice_headers, beta_headers)`` — Alice's refreshed session
    headers and Bob's (Beta owner) headers.
    """
    a_token = await _register(client, ALICE)
    b_token = await _register(client, BOB)
    await _register(client, CAROL)  # a third org Alice never joins

    invite = await client.post(
        "/api/v1/orgs/invites",
        json={"email": ALICE["email"], "role": "member"},
        headers=await _bearer(client, b_token),
    )
    assert invite.status_code == 201, invite.text

    accept = await client.post(
        "/api/v1/auth/accept-invite",
        json={"token": invite.json()["token"]},
        headers=await _bearer(client, a_token),
    )
    assert accept.status_code == 200, accept.text
    a_headers = await _bearer(client, accept.json()["access_token"])
    b_headers = await _bearer(client, b_token)
    return a_headers, b_headers


# --- Org selection via X-Org-Slug -------------------------------------------------
async def test_second_org_membership_reachable_via_header(client):
    """The core #80 regression: after accepting an invite, the new org must
    be reachable with X-Org-Slug while the default (first-membership)
    resolution stays unchanged for backward compatibility."""
    a_headers, _ = await _alice_joins_beta(client)

    # Default resolution is unchanged: first membership (Alpha).
    me = await client.get("/api/v1/auth/me", headers=a_headers)
    assert me.status_code == 200, me.text
    assert me.json()["organization"]["slug"] == ALPHA_SLUG
    assert me.json()["role"] == "owner"

    # Explicit selection reaches Beta — previously impossible.
    me_beta = await client.get(
        "/api/v1/auth/me", headers={**a_headers, "X-Org-Slug": BETA_SLUG}
    )
    assert me_beta.status_code == 200, me_beta.text
    body = me_beta.json()
    assert body["organization"]["slug"] == BETA_SLUG
    assert body["role"] == "member"  # the role from the invite

    # Explicit selection of the default org also works.
    me_alpha = await client.get(
        "/api/v1/auth/me", headers={**a_headers, "X-Org-Slug": ALPHA_SLUG}
    )
    assert me_alpha.status_code == 200
    assert me_alpha.json()["organization"]["slug"] == ALPHA_SLUG

    # Org-scoped endpoints follow the selection.
    current_beta = await client.get(
        "/api/v1/orgs/current", headers={**a_headers, "X-Org-Slug": BETA_SLUG}
    )
    assert current_beta.status_code == 200
    assert current_beta.json()["slug"] == BETA_SLUG

    # /auth/orgs lists every membership Alice holds.
    orgs = await client.get("/api/v1/auth/orgs", headers=a_headers)
    assert orgs.status_code == 200, orgs.text
    rows = orgs.json()
    assert {row["organization"]["slug"] for row in rows} == {ALPHA_SLUG, BETA_SLUG}
    assert {row["role"] for row in rows} == {"owner", "member"}


async def test_org_header_scopes_data_endpoints(client):
    """Data isolation: with the header selecting Beta, org-scoped reads must
    return Beta's data only — Alice's Alpha monitors must not leak."""
    a_headers, _ = await _alice_joins_beta(client)

    created = await client.post(
        "/api/v1/monitors",
        json={"name": "Alpha site", "url": "https://alpha.example.com"},
        headers=a_headers,
    )
    assert created.status_code == 201, created.text

    # Default (Alpha): the monitor is visible.
    alpha_list = await client.get("/api/v1/monitors", headers=a_headers)
    assert alpha_list.status_code == 200
    assert [m["name"] for m in alpha_list.json()] == ["Alpha site"]

    # Beta selection: Alpha's data must not leak into the other tenant.
    beta_list = await client.get(
        "/api/v1/monitors", headers={**a_headers, "X-Org-Slug": BETA_SLUG}
    )
    assert beta_list.status_code == 200
    assert beta_list.json() == []


async def test_org_header_rejects_non_member_and_unknown_slugs(client):
    """A slug the caller has no membership in — or that does not exist at
    all — is a 403, never a silent fall-through to another org's context."""
    a_headers, _ = await _alice_joins_beta(client)

    # Gamma is Carol's org; Alice was never invited.
    foreign = await client.get(
        "/api/v1/auth/me", headers={**a_headers, "X-Org-Slug": GAMMA_SLUG}
    )
    assert foreign.status_code == 403, foreign.text

    # Unknown slug.
    unknown = await client.get(
        "/api/v1/auth/me", headers={**a_headers, "X-Org-Slug": "no-such-org"}
    )
    assert unknown.status_code == 403, unknown.text

    # The rejection covers every org-scoped surface, not just /auth/me.
    blocked = await client.get(
        "/api/v1/orgs/current", headers={**a_headers, "X-Org-Slug": GAMMA_SLUG}
    )
    assert blocked.status_code == 403, blocked.text


async def test_api_key_principal_ignores_org_header(client):
    """API keys stay bound to their own org (#64): X-Org-Slug is ignored
    for key principals — a key for Beta cannot be steered into Alpha."""
    a_headers, b_headers = await _alice_joins_beta(client)

    key = await client.post(
        "/api/v1/api-keys", json={"name": "beta key"}, headers=b_headers
    )
    assert key.status_code == 201, key.text
    key_headers = {"X-API-Key": key.json()["key"]}

    scoped = await client.get(
        "/api/v1/orgs/current", headers={**key_headers, "X-Org-Slug": ALPHA_SLUG}
    )
    assert scoped.status_code == 200, scoped.text
    assert scoped.json()["slug"] == BETA_SLUG

    # And /auth/orgs is human-only (#64): a key principal is rejected.
    denied = await client.get("/api/v1/auth/orgs", headers=key_headers)
    assert denied.status_code == 403, denied.text
    assert a_headers  # (Alice's session is unused here; keeps linters quiet)


# --- WebSocket org selection (?org=, never a credential in the URL) ----------------
class FakePubSub:
    """Minimal stand-in for redis.asyncio PubSub (tests run without Redis)."""

    def __init__(self, messages: list[dict]):
        self._messages = list(messages)
        self.subscribed: list[str] = []

    async def subscribe(self, *channels: str) -> None:
        self.subscribed.extend(channels)

    async def get_message(self, ignore_subscribe_messages: bool = False, timeout=None):
        if self._messages:
            return self._messages.pop(0)
        await asyncio.sleep(3600)  # block like a real pubsub until cancelled
        return None

    async def unsubscribe(self, *channels: str) -> None:
        pass

    async def aclose(self) -> None:
        pass


async def test_ws_org_param_selects_second_org(client, monkeypatch):
    """The WS resolver honors ?org=<slug> for orgs the caller belongs to,
    and refuses (1008) slugs they are not members of — instead of silently
    streaming the first membership's org."""
    a_headers, _ = await _alice_joins_beta(client)

    orgs = await client.get("/api/v1/auth/orgs", headers=a_headers)
    assert orgs.status_code == 200
    beta_org_id = next(
        row["organization"]["id"]
        for row in orgs.json()
        if row["organization"]["slug"] == BETA_SLUG
    )

    fake = FakePubSub([])
    monkeypatch.setattr(events_mod, "create_pubsub", lambda: fake)

    # Extract the bare token from the header map for the subprotocol slot.
    token = a_headers["Authorization"].removeprefix("Bearer ")

    with TestClient(app).websocket_connect(
        f"/api/ws?org={BETA_SLUG}", subprotocols=[token]
    ) as ws:
        assert ws.receive_json() == {"event": "connected", "org_id": beta_org_id}
    assert fake.subscribed == [f"org:{beta_org_id}:events"]

    # Non-member slug: rejected, not fallen back to Alpha's stream.
    fake2 = FakePubSub([])
    monkeypatch.setattr(events_mod, "create_pubsub", lambda: fake2)
    with TestClient(app).websocket_connect(
        f"/api/ws?org={GAMMA_SLUG}", subprotocols=[token]
    ) as ws:
        msg = ws.receive()
        assert msg["type"] == "websocket.close"
        assert msg["code"] == 1008
    assert fake2.subscribed == []

    # No org param: default first-membership behavior is unchanged.
    fake3 = FakePubSub([])
    monkeypatch.setattr(events_mod, "create_pubsub", lambda: fake3)
    with TestClient(app).websocket_connect("/api/ws", subprotocols=[token]) as ws:
        connected = ws.receive_json()
        assert connected["event"] == "connected"
        assert connected["org_id"] != beta_org_id  # Alpha, not Beta


async def test_ws_org_param_does_not_replace_credentials(client):
    """Sanity: the ?org= parameter carries a slug only — the JWT still
    rides exclusively in Sec-WebSocket-Protocol (#79 semantics preserved).
    A valid org slug never substitutes for a missing credential."""
    with TestClient(app).websocket_connect(f"/api/ws?org={ALPHA_SLUG}") as ws:
        msg = ws.receive()
        assert msg["type"] == "websocket.close"
        assert msg["code"] == 1008  # no credential offered → rejected
