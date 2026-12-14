"""Issue #382: ``PATCH /routing-rules/{id}`` must not echo unmasked credentials.

#87 masks the credential keys in a routing rule's ``target_config`` (the
channel webhook capability URL and the Telegram bot token) on every
member-facing read — list, get, simulate — for everyone but a *human*
writer role, because a ``write``-scoped API key resolves to a synthetic
``admin`` membership, passes every ``WriterRole`` gate, and is a stored,
shareable integration credential that must never harvest the org's *other*
stored credentials.

The update handler was the one write path that did not honour that rule: it
was declared ``-> RoutingRule`` and ended in ``return rule``, serializing the
raw ORM row straight through ``RoutingRuleRead`` (which does no masking). The
handler never took a ``request`` or a ``membership``, so it could not even
tell *who* was asking. The consequence was a one-request bypass of the read
mask through an unrelated field edit:

    GET   /api/v1/routing-rules        -> target_config.bot_token = "********"
    PATCH /api/v1/routing-rules/{id}   {"is_active": false}  -> 200
                                          response target_config.bot_token = <REAL>

A script that rotates ``is_active``, reorders ``priority``, or renames a rule
harvests the org's webhook URLs and bot tokens as a side effect, having asked
for nothing of the kind. The fix mirrors the detail handler and the three
sibling surfaces (#254's PATCH rule, as on ``workflows.update`` and
``webhooks.update`` #124): thread ``request`` + ``membership`` through and
return ``_rule_read(rule, reveal_secrets=_reveal_for(request, membership))``.

**The response body is the evidence here** — which inverts #371's rule, where
the response cannot distinguish success from destruction. A DB-only test would
pass against this defect, so every claim below asserts on the response *and*,
where the claim is that the fix is response-side, on a DB re-read that proves
the stored row was never corrupted.

Two boundaries are pinned as deliberately as the fix itself:

* **Create still echoes.** ``create_routing_rule`` returns the raw row on
  purpose (#254's semantics on all four surfaces): there the caller supplied
  the credential it gets back, so masking it would break the dashboard's edit
  form and let a writer's next save persist masks over real values. Over-
  applying the mask to create is a regression, not a fix.
* **#379's write-side guard still fires.** A PATCH that submits a masked
  ``target_config`` back is still refused with 422 (``test_issue371_*``). #371
  and #382 are mirror images in the *same* handler — #371 stops the mask being
  stored, #382 stops the real value being returned — so this file proves the
  response-side change did not weaken the storage-side one.
"""
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import Organization, RoutingRule

BASE = "/api/v1/routing-rules"

#: Stand-in the backend substitutes for a masked credential value.
MASK = "********"

WEBHOOK_SECRET = "https://hooks.test.io/T000/B000/secret382"
BOT_TOKEN = "bot-token-secret382"
CHAT_ID = "-100382"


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
    """A client authenticating as an API-key principal (``X-API-Key``)."""
    client = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    client.headers["X-API-Key"] = raw_key
    return client


async def _stored_target_config(rule_id: int) -> dict:
    """``target_config`` as actually persisted — independent of any response.

    Read straight off the model's parsing property, not through the API, so
    it cannot be fooled by (or confused with) the response-side mask.
    """
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        row = await db.get(RoutingRule, rule_id)
        assert row is not None and row.org_id == org_id
        return dict(row.target_config)


async def _seed_both_secret_shapes(auth_client) -> dict:
    """One rule per credential key ``_SECRET_CONFIG_KEYS`` masks.

    The per-channel shapes stay realistic (``webhook_url`` for a hook,
    ``bot_token`` + ``chat_id`` for Telegram) so a masked-but-present
    non-secret key (``chat_id``) is distinguishable from a masked secret.
    """
    hook = await _create_rule(
        auth_client,
        "Slack page 382",
        target_channel="slack",
        target_config={"webhook_url": WEBHOOK_SECRET},
    )
    tg = await _create_rule(
        auth_client,
        "Telegram page 382",
        target_channel="telegram",
        target_config={"bot_token": BOT_TOKEN, "chat_id": CHAT_ID},
    )
    return {"hook": hook, "tg": tg}


# --- The harvest: an unrelated-field edit must not return stored credentials -------
async def test_write_scoped_key_patch_of_unrelated_field_does_not_echo_credentials(
    auth_client,
):
    """The defect, pinned end to end through shipped endpoints.

    A ``write``-scoped key — exactly the principal #87 masks on read — sends
    a PATCH whose body carries **no** credential field, and the response
    still has to be masked. The DB re-read then proves the fix is
    response-side: the stored credential is untouched, so nothing is
    destroyed by masking it on the way out.
    """
    rules = await _seed_both_secret_shapes(auth_client)
    created = await _create_key(auth_client, "Rotator 382", ["read", "write"])
    keyed = _keyed_client(created["key"])

    # Precondition: this principal is masked on the reads. Without this the
    # PATCH assertion below would not be evidence of anything — a caller that
    # was never masked proves nothing about the bypass.
    listed = await keyed.get(BASE)
    assert listed.status_code == 200, listed.text
    assert WEBHOOK_SECRET not in listed.text
    assert BOT_TOKEN not in listed.text
    by_id = {row["id"]: row for row in listed.json()}
    assert by_id[rules["hook"]["id"]]["target_config"] == {"webhook_url": MASK}
    assert by_id[rules["tg"]["id"]]["target_config"] == {
        "bot_token": MASK,
        "chat_id": CHAT_ID,
    }
    single = await keyed.get(f"{BASE}/{rules['tg']['id']}")
    assert single.status_code == 200, single.text
    assert single.json()["target_config"]["bot_token"] == MASK

    # The harvest: rotate ``is_active`` — no credential in the request body.
    for key, rule in rules.items():
        patched = await keyed.patch(f"{BASE}/{rule['id']}", json={"is_active": False})
        assert patched.status_code == 200, patched.text
        body = patched.json()

        # The PATCH really applied, so this is a success response leaking and
        # not a rejection that happens to carry no body.
        assert body["is_active"] is False
        assert body["name"] == rule["name"]

        # The response carries the mask, and the secret appears nowhere in it.
        assert WEBHOOK_SECRET not in patched.text
        assert BOT_TOKEN not in patched.text
        if key == "hook":
            assert body["target_config"] == {"webhook_url": MASK}
        else:
            assert body["target_config"] == {
                "bot_token": MASK,
                "chat_id": CHAT_ID,
            }
            # A non-secret key stays readable: the rule's shape is still
            # usable by the caller that may not see its credentials.
            assert body["target_config"]["chat_id"] == CHAT_ID

    # Response-side only — the stored rows still hold the real credentials...
    assert await _stored_target_config(rules["hook"]["id"]) == {
        "webhook_url": WEBHOOK_SECRET
    }
    assert await _stored_target_config(rules["tg"]["id"]) == {
        "bot_token": BOT_TOKEN,
        "chat_id": CHAT_ID,
    }
    # ...and the human owner still reads them back off the same rows, with the
    # key's ``is_active`` toggle intact (the mask changed nothing durable).
    after = await auth_client.get(f"{BASE}/{rules['tg']['id']}")
    assert after.status_code == 200, after.text
    assert after.json()["target_config"] == {
        "bot_token": BOT_TOKEN,
        "chat_id": CHAT_ID,
    }
    assert after.json()["is_active"] is False


# --- Human writers keep the full values (the legitimate operator workflow) ----------
async def test_human_owner_and_admin_patch_still_return_the_real_credential(
    auth_client,
):
    """The mask must not regress the operator workflow.

    A human writer reads real values back and writes them through; the PATCH
    response is what the dashboard edit form is populated from, so masking it
    for a human would let the next save persist masks over real credentials.
    """
    rules = await _seed_both_secret_shapes(auth_client)
    admin = await _make_teammate(auth_client, "admin382@test.io", role="admin")

    for client in (auth_client, admin):
        patched = await client.patch(
            f"{BASE}/{rules['tg']['id']}", json={"priority": 7}
        )
        assert patched.status_code == 200, patched.text
        body = patched.json()
        assert body["priority"] == 7
        assert body["target_config"] == {
            "bot_token": BOT_TOKEN,
            "chat_id": CHAT_ID,
        }
        assert BOT_TOKEN in patched.text
        hook = await client.patch(
            f"{BASE}/{rules['hook']['id']}", json={"is_active": False}
        )
        assert hook.status_code == 200, hook.text
        assert hook.json()["target_config"] == {"webhook_url": WEBHOOK_SECRET}
        assert WEBHOOK_SECRET in hook.text

    # And the rows are unchanged by any of it.
    assert await _stored_target_config(rules["tg"]["id"]) == {
        "bot_token": BOT_TOKEN,
        "chat_id": CHAT_ID,
    }


# --- The member barrier is not replaced by the mask ----------------------------------
async def test_read_only_member_patch_is_still_refused(auth_client):
    """A masked response is not the member barrier.

    ``WriterRole`` still refuses a read-only member outright, so the mask is
    never mistaken for — or used in place of — the authorization gate, and a
    member cannot reach the response body at all.
    """
    rules = await _seed_both_secret_shapes(auth_client)
    member = await _make_teammate(auth_client, "reader382@test.io", role="member")

    refused = await member.patch(
        f"{BASE}/{rules['tg']['id']}", json={"is_active": False}
    )
    assert refused.status_code == 403, refused.text
    assert WEBHOOK_SECRET not in refused.text
    assert BOT_TOKEN not in refused.text

    # The refusal wrote nothing: the credential is still the real one.
    assert await _stored_target_config(rules["tg"]["id"]) == {
        "bot_token": BOT_TOKEN,
        "chat_id": CHAT_ID,
    }


# --- Create is deliberately NOT masked (the fix is not over-applied) -----------------
async def test_create_still_echoes_the_credential_the_caller_supplied(auth_client):
    """#254's semantics on all four surfaces, pinned against over-correction.

    On create the caller supplied the value it gets back, so the echo reveals
    nothing new — and the dashboard edit form is populated from this response.
    Masking it here would be a regression, including for an API key creating
    its own rule.
    """
    owner_created = await _create_rule(
        auth_client,
        "Echo owner 382",
        target_channel="slack",
        target_config={"webhook_url": WEBHOOK_SECRET},
    )
    assert owner_created["target_config"] == {"webhook_url": WEBHOOK_SECRET}
    assert WEBHOOK_SECRET in str(owner_created)

    created = await _create_key(auth_client, "Creator 382", ["read", "write"])
    keyed = _keyed_client(created["key"])
    resp = await keyed.post(
        BASE,
        json={
            "name": "Echo key 382",
            "target_channel": "telegram",
            "target_config": {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID},
        },
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["target_config"] == {
        "bot_token": BOT_TOKEN,
        "chat_id": CHAT_ID,
    }
    assert BOT_TOKEN in resp.text

    # The create echo is a narrow exception, not a global unmasking: on the
    # very next read the same key is masked again — including for the rule it
    # just created. That is #87's rule unchanged, and it is what makes the
    # create echo safe (the value came from this caller's own request).
    listed = await keyed.get(BASE)
    assert listed.status_code == 200, listed.text
    by_id = {row["id"]: row for row in listed.json()}
    assert by_id[resp.json()["id"]]["target_config"] == {
        "bot_token": MASK,
        "chat_id": CHAT_ID,
    }
    assert by_id[owner_created["id"]]["target_config"] == {"webhook_url": MASK}


# --- #379's write-side guard still fires in the same handler --------------------------
async def test_masked_target_config_patch_is_still_rejected(auth_client):
    """#371 and #382 are mirror images in one handler; prove neither weakened
    the other.

    A PATCH that submits the masked ``target_config`` read back from a masked
    GET is still refused wholesale with 422 — and the stored credential is
    still the real one. This is the behaviour ``test_issue371_*`` pins; it is
    re-asserted here because the response-side change lands in the very
    function that carries #379's guard.
    """
    rule = await _create_rule(
        auth_client,
        "Guard 382",
        target_channel="telegram",
        target_config={"bot_token": BOT_TOKEN, "chat_id": CHAT_ID},
    )
    created = await _create_key(auth_client, "Guard 382 key", ["write"])
    keyed = _keyed_client(created["key"])

    listed = await keyed.get(BASE)
    assert listed.status_code == 200, listed.text
    masked = [row for row in listed.json() if row["id"] == rule["id"]][0][
        "target_config"
    ]
    assert masked == {"bot_token": MASK, "chat_id": CHAT_ID}

    resp = await keyed.patch(
        f"{BASE}/{rule['id']}", json={"target_config": masked}
    )
    assert resp.status_code == 422, resp.text
    assert "target_config.bot_token" in resp.text, resp.text
    assert "redacted" in resp.text.lower(), resp.text

    # The refusal stored nothing — #379's whole point.
    assert await _stored_target_config(rule["id"]) == {
        "bot_token": BOT_TOKEN,
        "chat_id": CHAT_ID,
    }
