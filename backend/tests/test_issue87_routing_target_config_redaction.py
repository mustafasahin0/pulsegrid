"""Issue #87: routing-rule target_config credentials must not leak to members.

Routing rules store channel-specific ``target_config`` — the schema's own
examples are ``{"emails": [...]}`` for email and ``{"webhook_url": ...}``
for a hook — and the list/get/simulate endpoints are open to *every* org
member while all mutations are owner/admin-only (``WriterRole``). A
read-only member could therefore read the webhook URLs and bot tokens
stored in routing-rule targets: the same within-org credential exposure
#69 fixed for alert-channel config and #70 for monitor headers. The
codebase itself treats the value as sensitive — routing-rule audit
metadata deliberately omits ``target_config`` for exactly this reason —
yet the read API returned it in full.

The fix mirrors the alert-channel pattern (#69): member-facing reads
mask the credential keys (``webhook_url`` / ``bot_token`` — the same set
#69 masks) with ``********`` for everyone but a *human* writer role, the
tier that creates and rotates these credentials. API keys are masked
regardless of scope: a ``write``-scoped key resolves to a synthetic
``admin`` membership and so passes every ``WriterRole`` gate, but a key
is a stored, shareable integration credential and must never harvest the
org's *other* stored credentials (#64/#69/#70). Non-credential keys
(``emails``, ``chat_id``) and the rest of the rule stay readable, so a
member can still see the routing table's shape.

The deliberate asymmetry, pinned here so it does not look like an
oversight: ``WriterRole``-gated create/update still echo back the full
``target_config`` that same caller submitted — they reveal nothing the
caller did not already send (``can_reveal_credentials`` documents this
case).
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Organization, RoutingRule

BASE = "/api/v1/routing-rules"
SIMULATE = f"{BASE}/simulate"

#: Stand-in the backend substitutes for a masked credential value.
MASK = "********"

WEBHOOK_SECRET = "https://hooks.test.io/T000/B000/secret87"
BOT_TOKEN = "bot-token-secret87"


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


async def _create_rule(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name}
    payload.update(overrides)
    resp = await auth_client.post(BASE, json=payload)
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


async def _seed_rules(auth_client) -> dict:
    """One rule per credential shape, all catch-all so simulate({}) hits them."""
    hook = await _create_rule(
        auth_client,
        "Slack page",
        target_channel="slack",
        target_config={"webhook_url": WEBHOOK_SECRET},
    )
    tg = await _create_rule(
        auth_client,
        "Telegram page",
        target_channel="telegram",
        target_config={"bot_token": BOT_TOKEN, "chat_id": "-10087"},
    )
    email = await _create_rule(
        auth_client,
        "Email page",
        target_channel="email",
        target_config={"emails": ["ops87@example.com"]},
    )
    plain = await _create_rule(auth_client, "Plain route")
    return {"hook": hook, "tg": tg, "email": email, "plain": plain}


# --- Member-facing reads: list / get / simulate -----------------------------------
async def test_member_routing_reads_redact_target_config(auth_client):
    rules = await _seed_rules(auth_client)
    member = await _make_teammate(auth_client, "reader87@test.io", role="member")

    # List: credential keys masked, non-credential keys and the rest of
    # the rule stay readable.
    listed = await member.get(BASE)
    assert listed.status_code == 200, listed.text
    assert WEBHOOK_SECRET not in listed.text
    assert BOT_TOKEN not in listed.text
    by_id = {row["id"]: row for row in listed.json()}
    assert by_id[rules["hook"]["id"]]["target_config"] == {"webhook_url": MASK}
    assert by_id[rules["tg"]["id"]]["target_config"] == {
        "bot_token": MASK,
        "chat_id": "-10087",
    }
    assert by_id[rules["email"]["id"]]["target_config"] == {
        "emails": ["ops87@example.com"]
    }
    # A rule without target config does not grow a masked one.
    assert by_id[rules["plain"]["id"]]["target_config"] == {}
    assert by_id[rules["hook"]["id"]]["name"] == "Slack page"

    # Single get: same mask.
    single = await member.get(f"{BASE}/{rules['hook']['id']}")
    assert single.status_code == 200, single.text
    assert WEBHOOK_SECRET not in single.text
    assert single.json()["target_config"] == {"webhook_url": MASK}

    # Simulator output serializes the same read schema — same mask.
    simulated = await member.post(SIMULATE, json={})
    assert simulated.status_code == 200, simulated.text
    assert WEBHOOK_SECRET not in simulated.text
    assert BOT_TOKEN not in simulated.text
    sim_by_id = {row["id"]: row for row in simulated.json()}
    assert sim_by_id[rules["hook"]["id"]]["target_config"] == {"webhook_url": MASK}
    assert sim_by_id[rules["tg"]["id"]]["target_config"]["bot_token"] == MASK


# --- Human writers keep the full values --------------------------------------------
async def test_owner_and_admin_routing_reads_see_full_target_config(auth_client):
    rules = await _seed_rules(auth_client)
    admin = await _make_teammate(auth_client, "admin87@test.io", role="admin")

    for client in (auth_client, admin):
        listed = {row["id"]: row for row in (await client.get(BASE)).json()}
        assert listed[rules["hook"]["id"]]["target_config"] == {
            "webhook_url": WEBHOOK_SECRET
        }
        assert listed[rules["tg"]["id"]]["target_config"] == {
            "bot_token": BOT_TOKEN,
            "chat_id": "-10087",
        }
        single = await client.get(f"{BASE}/{rules['hook']['id']}")
        assert single.json()["target_config"] == {"webhook_url": WEBHOOK_SECRET}
        simulated = {
            row["id"]: row for row in (await client.post(SIMULATE, json={})).json()
        }
        assert simulated[rules["tg"]["id"]]["target_config"]["bot_token"] == BOT_TOKEN


# --- The mask is response-only ------------------------------------------------------
async def test_member_routing_read_never_persists_the_mask(auth_client):
    """Guards the ORM-row-mutation trap: masking in place would dirty the
    live instance and could write ``********`` over the real credential."""
    rules = await _seed_rules(auth_client)
    member = await _make_teammate(auth_client, "reader87@test.io", role="member")

    assert (await member.get(BASE)).status_code == 200
    assert (await member.get(f"{BASE}/{rules['hook']['id']}")).status_code == 200
    assert (await member.post(SIMULATE, json={})).status_code == 200

    # The stored row is untouched...
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        row = await db.get(RoutingRule, rules["hook"]["id"])
        assert row.org_id == org_id
        assert row.target_config == {"webhook_url": WEBHOOK_SECRET}
    # ...and the owner still sees the full value on the very same rule.
    after = await auth_client.get(f"{BASE}/{rules['hook']['id']}")
    assert after.json()["target_config"] == {"webhook_url": WEBHOOK_SECRET}


# --- Writer-gated mutations echo the caller's own config -----------------------------
async def test_routing_create_and_patch_echo_full_config_to_writer(auth_client):
    created = await _create_rule(
        auth_client,
        "Slack page",
        target_channel="slack",
        target_config={"webhook_url": WEBHOOK_SECRET},
    )
    assert created["target_config"] == {"webhook_url": WEBHOOK_SECRET}

    patched = await auth_client.patch(
        f"{BASE}/{created['id']}",
        json={"target_config": {"webhook_url": WEBHOOK_SECRET}},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["target_config"] == {"webhook_url": WEBHOOK_SECRET}


# --- API keys: writer-equivalent for mutations, never for credential reads ------------
async def test_api_keys_never_receive_full_routing_target_config(auth_client):
    """A key must not harvest the org's *other* stored credentials.

    A ``write``-scoped key resolves to a synthetic ``admin`` membership
    and so passes every ``WriterRole`` gate — masking keys off that
    synthetic role alone (the obvious implementation) would hand a leaked
    integration key every webhook URL in the org's routing table. Both
    scopes are masked on the reads they can reach (#87, mirroring #69's
    alert-channel rule and #70's header rule).
    """
    rules = await _seed_rules(auth_client)

    for scopes in (["read"], ["read", "write"]):
        created = await _create_key(auth_client, f"Key 87 {scopes}", scopes)
        keyed = _keyed_client(created["key"])

        listed = await keyed.get(BASE)
        assert listed.status_code == 200, listed.text
        assert WEBHOOK_SECRET not in listed.text
        assert BOT_TOKEN not in listed.text
        by_id = {row["id"]: row for row in listed.json()}
        assert by_id[rules["hook"]["id"]]["target_config"] == {"webhook_url": MASK}

        single = await keyed.get(f"{BASE}/{rules['hook']['id']}")
        assert single.status_code == 200, single.text
        assert WEBHOOK_SECRET not in single.text
        assert single.json()["target_config"] == {"webhook_url": MASK}

        if "write" in scopes:
            # A write-scoped key may run the simulator (unsafe methods
            # need the scope) — its output must be masked too.
            simulated = await keyed.post(SIMULATE, json={})
            assert simulated.status_code == 200, simulated.text
            assert WEBHOOK_SECRET not in simulated.text
            assert BOT_TOKEN not in simulated.text
        else:
            # Existing gate, unchanged: the simulator is a POST, so a
            # read-only key is rejected before any serialization.
            rejected = await keyed.post(SIMULATE, json={})
            assert rejected.status_code == 403, rejected.text

    # The human owner still sees the full values on the very same data.
    after = (await auth_client.get(BASE)).json()
    assert {row["id"]: row for row in after}[rules["hook"]["id"]]["target_config"] == {
        "webhook_url": WEBHOOK_SECRET
    }


async def test_write_scoped_key_create_echoes_its_own_config(auth_client):
    """The deliberate asymmetry: a key never *harvests* stored
    credentials, but a ``WriterRole``-gated create/update echoes back the
    config that same caller submitted — it reveals nothing the caller did
    not already send (mirrors #69/#70)."""
    created = await _create_key(auth_client, "Writer key 87", ["read", "write"])
    keyed = _keyed_client(created["key"])
    resp = await keyed.post(
        BASE,
        json={
            "name": "By-key route",
            "target_channel": "slack",
            "target_config": {"webhook_url": WEBHOOK_SECRET},
        },
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["target_config"] == {"webhook_url": WEBHOOK_SECRET}
