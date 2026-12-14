"""Issue #371: round-tripping a masked credential silently destroys it.

The API returns the literal ``********`` (:data:`app.core.redact.
REDACTED_VALUE`) for a stored credential it will not reveal — to a
read-only member (#69/#70/#87/#113/#234) and to an API key of either
scope, whose synthetic ``admin`` membership passes ``WriterRole`` but never
reveals (:func:`app.core.redact.can_reveal_credentials`). The **write side**
did not know about the sentinel, so the normal client pattern — read a
resource, change one field, write the whole object back — stored ``********``
over the real credential and answered **200**. Nothing raised, nothing
logged, and the destruction was not even observable afterwards: the next read
masks the literal mask too, so the worker simply starts failing auth against
the target and alerts/remediations silently stop firing (the missed-page
case).

Four surfaces were unguarded and are refused here, on both create and update:

* ``remediation`` action ``headers`` — the half of #234 that was missed.
  ``_reject_masked_url`` only fires when ``url`` is in the same PATCH body
  (``updates.get("url")`` is ``None`` otherwise), so a ``headers``-only
  patch sailed straight through to
  ``action.headers = updates.pop("headers")``.
* ``workflow`` step ``headers`` **and** ``body`` — zero write-path guards;
  the mask is built by ``_masked_step`` for the read and re-stored verbatim
  by the wholesale ``steps_json`` replacement.
* ``alert_channels`` ``config`` — ``bot_token`` has no format or sentinel
  validator anywhere; ``validate_alert_channel_config`` checks the
  *presence* of the keys a type requires, so a present-but-masked token
  passes. ``webhook_url`` was protected only incidentally, by
  ``validate_http_url``'s parse.
* ``routing_rules`` ``target_config`` — the surface the issue does not
  name: it masks the same ``("webhook_url", "bot_token")`` pair on read
  (#87) and has **no** config validator at all on either write, so the mask
  was stored for every key.

Deliberate design choice — **422 for the whole request**, not #228's
drop-and-preserve (``config_as_code._guard_withheld_credentials``, which
keeps the key and restores the stored value behind a 200). An import is a
bulk channel with a per-item report (``ConfigImportItem.detail``) and a
stored row to preserve against; a PATCH has no report channel — its
response *is* the resource row — so "silently keep the old credential" is
the very failure shape #371 reports. ``steps`` and ``config`` are also
replaced wholesale with no stable identity, so preserving would mean
inventing a step↔stored-step correspondence. #234 (``url``) and #124
(``webhook.url``) already settled on 422 for the field-level guards, and
``remediation`` would otherwise carry two different outcomes inside one
PATCH body. No legitimate client breaks: a human writer reads real values
back, so only the principal that would destroy a credential can reach the
error — pinned by
:func:`test_human_writer_round_trip_of_real_values_still_works`.

The guard compares against the sentinel itself, never a length or format:
``REDACTED_VALUE`` is exactly 8 characters, so it clears the ``min_length=8``
bound a URL field carries (#124/#234), and a header value or config string
carries no bound at all (the issue's decision 2). The scan is narrowed to
the same key tuple each read masks by, so a guard cannot reject — or miss —
a key its mask does not.

Every assertion below is on a **DB re-read** of the stored column, because
as the issue puts it "the response body alone cannot distinguish success
from destruction".
"""
import json

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.redact import REDACTED_VALUE
from app.main import app
from app.models import (
    AlertChannel,
    RemediationAction,
    RoutingRule,
    SyntheticWorkflow,
)

#: Stand-in the backend substitutes for a masked credential value.
MASK = REDACTED_VALUE

REMEDIATION = "/api/v1/remediation-actions"
WORKFLOWS = "/api/v1/workflows"
CHANNELS = "/api/v1/alert-channels"
RULES = "/api/v1/routing-rules"

#: The credentials the issue names: a remediation ``Authorization`` header,
#: a workflow login body, a telegram bot token.
REAL_HEADER = {"Authorization": "Bearer sk-live-371secret", "X-API-Key": "371-key"}
LOGIN_BODY = (
    '{"username": "ops-bot-371", "password": "pw-371secret",'
    ' "grant_type": "password"}'
)
BOT_TOKEN = "TG-BOT-TOKEN-371-secret"
CHAT_ID = "-1001234567890"
WEBHOOK_URL = "https://hooks371.test.io/T000/B000/secret371"
ACTION_URL = "https://ops371.test.io/hooks/restart"
EMAILS = ["oncall371@example.com"]

#: A three-step flow: one step with no credentials at all, one carrying the
#: static auth headers, one carrying the login body. Step 0 being clean is
#: what lets the refusal name ``steps[1]`` rather than the first step.
CLEAN_STEP = {"name": "ping", "method": "GET", "url": "https://api371.test/ping"}
AUTH_STEP = {
    "name": "orders",
    "method": "GET",
    "url": "https://api371.test/orders",
    "headers": dict(REAL_HEADER),
}
THREE_STEPS = [CLEAN_STEP, AUTH_STEP, {"name": "login", "method": "POST",
                                           "url": "https://api371.test/login",
                                           "body": LOGIN_BODY}]


# --- Helpers ---------------------------------------------------------------------
async def _create_key(auth_client, name: str, scopes: list[str]) -> dict:
    resp = await auth_client.post(
        "/api/v1/api-keys", json={"name": name, "scopes": scopes}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _keyed_client(raw_key: str) -> AsyncClient:
    """A client authenticating as an API-key principal (``X-API-Key``).

    The damaging principal in #371: a ``write``-scoped key's synthetic
    ``admin`` membership passes ``WriterRole``, while every read masks the
    credential — so the least-privileged caller can both obtain the mask and
    write it back.
    """
    client = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    client.headers["X-API-Key"] = raw_key
    return client


async def _column(model, pk: int, column: str):
    """One stored column re-read off the row — never the response body.

    The response cannot distinguish success from destruction here: after a
    clobber, even a human owner's GET shows the mask (the issue's point), so
    only the column proves which value is stored.
    """
    async with AsyncSessionLocal() as db:
        row = await db.get(model, pk)
        assert row is not None, f"{model.__name__} {pk} vanished"
        return getattr(row, column)


async def _add_action(client, url: str = ACTION_URL, name: str = "Restart web tier",
                      **extra) -> dict:
    resp = await client.post(REMEDIATION, json={"name": name, "url": url, **extra})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _add_workflow(client, name: str = "Checkout flow", steps=None) -> dict:
    resp = await client.post(
        WORKFLOWS,
        json={"name": name, "interval_seconds": 300,
              "steps": THREE_STEPS if steps is None else steps},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _workflow_row(client, workflow_id: int) -> dict:
    """The workflow's read row — there is no per-id detail route, so the
    list is the only reader (and the one that applies ``_masked_step``)."""
    listed = await client.get(WORKFLOWS)
    assert listed.status_code == 200, listed.text
    rows = [row for row in listed.json() if row["id"] == workflow_id]
    assert len(rows) == 1, rows
    return rows[0]


async def _channel_row(client, channel_id: int) -> dict:
    """The channel's read row — like workflows there is no per-id detail
    route (``GET /{channel_id}`` is only ``/deliveries``), so the list is the
    reader that applies the ``#69`` config masking."""
    listed = await client.get(CHANNELS)
    assert listed.status_code == 200, listed.text
    rows = [row for row in listed.json() if row["id"] == channel_id]
    assert len(rows) == 1, rows
    return rows[0]


async def _add_channel(client, channel_type: str, config: dict, **extra) -> dict:
    resp = await client.post(
        CHANNELS, json={"type": channel_type, "config": config, **extra}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _add_rule(client, name: str, **overrides) -> dict:
    payload = {"name": name, **overrides}
    resp = await client.post(RULES, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- Remediation headers: the half of #234 that was missed --------------------------
async def test_headers_only_patch_cannot_write_the_mask_back(auth_client):
    """The issue's own gap: ``_reject_masked_url`` "only fires when ``url`` is
    present in the same PATCH body", so a ``headers``-only patch reached
    ``action.headers = updates.pop("headers")`` and stored the mask behind a
    200. The real header must survive, byte for byte."""
    action = await _add_action(auth_client, headers=dict(REAL_HEADER))
    created = await _create_key(auth_client, "Key 371 remediation", ["write"])

    async with _keyed_client(created["key"]) as keyed:
        got = await keyed.get(f"{REMEDIATION}/{action['id']}")
        assert got.status_code == 200, got.text
        masked = got.json()["headers"]
        assert masked == {key: MASK for key in REAL_HEADER}
        resp = await keyed.patch(
            f"{REMEDIATION}/{action['id']}", json={"headers": masked}
        )

    assert resp.status_code == 422, resp.text
    assert "redacted" in resp.text.lower(), resp.text
    # The field is named so the client can tell what to re-send.
    assert "headers" in resp.text, resp.text
    assert json.loads(await _column(RemediationAction, action["id"], "headers_json")) == (
        REAL_HEADER
    )


async def test_url_and_headers_masked_together_are_refused(auth_client):
    """Both halves of the same row at once. ``_reject_masked_url`` runs first
    (it is the settled #234 guard), so the diagnosis names ``url``; the point
    pinned here is that neither field is stored and the row is untouched."""
    action = await _add_action(auth_client, headers=dict(REAL_HEADER))
    created = await _create_key(auth_client, "Key 371 remediation both", ["write"])

    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.patch(
            f"{REMEDIATION}/{action['id']}",
            json={"url": MASK, "headers": {"Authorization": MASK}},
        )

    assert resp.status_code == 422, resp.text
    assert "url" in resp.text.lower(), resp.text
    assert await _column(RemediationAction, action["id"], "url") == ACTION_URL
    assert json.loads(
        await _column(RemediationAction, action["id"], "headers_json")
    ) == REAL_HEADER


async def test_create_rejects_masked_headers(auth_client):
    """A fresh action whose header is the mask would fail every fire with no
    visible cause and nothing to preserve it against — refuse it up front."""
    resp = await auth_client.post(
        REMEDIATION,
        json={"name": "Masked", "url": ACTION_URL, "headers": {"Authorization": MASK}},
    )
    assert resp.status_code == 422, resp.text
    assert "redacted" in resp.text.lower(), resp.text


async def test_real_header_values_still_round_trip_for_a_human_writer(auth_client):
    """No legitimate client breaks: the owner reads the real values back and
    writes them straight through — the dashboard save path."""
    action = await _add_action(auth_client, headers=dict(REAL_HEADER))
    real = (await auth_client.get(f"{REMEDIATION}/{action['id']}")).json()["headers"]
    assert real == REAL_HEADER

    resp = await auth_client.patch(
        f"{REMEDIATION}/{action['id']}", json={"headers": real}
    )
    assert resp.status_code == 200, resp.text
    assert json.loads(
        await _column(RemediationAction, action["id"], "headers_json")
    ) == REAL_HEADER


async def test_explicit_null_headers_still_clears_the_map(auth_client):
    """``None`` is the PATCH spelling of "clear the field", not of "submit the
    mask" — the guard must not turn it into a rejection (which is why
    ``redacted_value_keys(None)`` is ``[]``)."""
    action = await _add_action(auth_client, headers=dict(REAL_HEADER))

    resp = await auth_client.patch(
        f"{REMEDIATION}/{action['id']}", json={"headers": None}
    )
    assert resp.status_code == 200, resp.text
    assert await _column(RemediationAction, action["id"], "headers_json") is None


async def test_a_value_that_merely_contains_the_mask_is_not_rejected(auth_client):
    """Decision 2 — compare against the sentinel itself, not a substring or a
    length: ``Bearer ********x`` is the caller's own (bad) credential, and
    refusing it would be a false positive on data no read produced."""
    action = await _add_action(auth_client)

    resp = await auth_client.patch(
        f"{REMEDIATION}/{action['id']}",
        json={"headers": {"Authorization": f"Bearer {MASK}x"}},
    )
    assert resp.status_code == 200, resp.text
    assert json.loads(
        await _column(RemediationAction, action["id"], "headers_json")
    ) == {"Authorization": f"Bearer {MASK}x"}


# --- Workflow step headers and body -------------------------------------------------
async def test_masked_step_credentials_cannot_be_written_back(auth_client):
    """The issue names "the workflow login body/auth header" and measures
    ``workflow steps roundtrip: step1=200 step2=200 header_preserved=False``.
    Both credential fields are refused, the step index and header name are
    reported, and the stored steps are untouched."""
    workflow = await _add_workflow(auth_client)
    created = await _create_key(auth_client, "Key 371 workflows", ["write"])

    async with _keyed_client(created["key"]) as keyed:
        listed = await keyed.get(WORKFLOWS)
        assert listed.status_code == 200, listed.text
        masked_steps = listed.json()[0]["steps"]
        assert masked_steps[1]["headers"] == {key: MASK for key in REAL_HEADER}
        assert masked_steps[2]["body"] == MASK
        resp = await keyed.patch(
            f"{WORKFLOWS}/{workflow['id']}", json={"steps": masked_steps}
        )

    assert resp.status_code == 422, resp.text
    assert "redacted" in resp.text.lower(), resp.text
    # Which step, and which field of it, so the client knows what to re-send.
    assert "steps[1]" in resp.text, resp.text
    assert "Authorization" in resp.text, resp.text
    stored = json.loads(await _column(SyntheticWorkflow, workflow["id"], "steps_json"))
    assert stored[1]["headers"] == REAL_HEADER
    assert stored[2]["body"] == LOGIN_BODY
    assert MASK not in await _column(SyntheticWorkflow, workflow["id"], "steps_json")


async def test_masked_login_body_is_refused_with_its_own_detail(auth_client):
    """A body is free-form text with no schema (#113 masks it whole), so it
    needs the same sentinel comparison as a header value — and its own
    diagnosis rather than being reported as a header problem."""
    workflow = await _add_workflow(
        auth_client, name="Login only", steps=[CLEAN_STEP, THREE_STEPS[2]]
    )
    created = await _create_key(auth_client, "Key 371 workflow body", ["write"])

    async with _keyed_client(created["key"]) as keyed:
        masked_steps = (await keyed.get(WORKFLOWS)).json()[0]["steps"]
        assert masked_steps[1]["body"] == MASK
        resp = await keyed.patch(
            f"{WORKFLOWS}/{workflow['id']}", json={"steps": masked_steps}
        )

    assert resp.status_code == 422, resp.text
    assert "steps[1].body" in resp.text, resp.text
    stored = json.loads(await _column(SyntheticWorkflow, workflow["id"], "steps_json"))
    assert stored[1]["body"] == LOGIN_BODY


async def test_create_rejects_masked_steps(auth_client):
    """A fresh workflow built from a masked read would be dead on arrival:
    every scheduled run and run-now fails auth with nothing to preserve."""
    resp = await auth_client.post(
        WORKFLOWS,
        json={
            "name": "Masked flow",
            "interval_seconds": 300,
            "steps": [
                CLEAN_STEP,
                {"name": "orders", "method": "GET",
                 "url": "https://api371.test/orders",
                 "headers": {"Authorization": MASK}},
            ],
        },
    )
    assert resp.status_code == 422, resp.text
    assert "redacted" in resp.text.lower(), resp.text


async def test_is_active_toggle_without_steps_is_not_blocked(auth_client):
    """The guard refuses a *submitted mask*, not a PATCH: a caller that
    changes one unrelated field and omits ``steps`` entirely is the normal
    read-modify-write the issue describes, and must still work."""
    workflow = await _add_workflow(auth_client)
    created = await _create_key(auth_client, "Key 371 workflow toggle", ["write"])

    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.patch(
            f"{WORKFLOWS}/{workflow['id']}", json={"is_active": False}
        )
        assert resp.status_code == 200, resp.text

    stored = json.loads(await _column(SyntheticWorkflow, workflow["id"], "steps_json"))
    assert stored[1]["headers"] == REAL_HEADER
    assert stored[2]["body"] == LOGIN_BODY


async def test_real_step_credentials_still_round_trip_for_a_writer(auth_client):
    """The dashboard save path: a human writer reads the real steps back and
    writes them through unchanged."""
    workflow = await _add_workflow(auth_client)
    real_steps = (await _workflow_row(auth_client, workflow["id"]))["steps"]
    assert real_steps[1]["headers"] == REAL_HEADER

    resp = await auth_client.patch(
        f"{WORKFLOWS}/{workflow['id']}", json={"steps": real_steps}
    )
    assert resp.status_code == 200, resp.text
    stored = json.loads(await _column(SyntheticWorkflow, workflow["id"], "steps_json"))
    assert stored[1]["headers"] == REAL_HEADER
    assert stored[2]["body"] == LOGIN_BODY


# --- Alert channel config (the telegram bot_token the issue names) -------------------
async def test_masked_telegram_bot_token_cannot_be_written_back(auth_client):
    """The issue's headline reproduction: ``bot_token`` "has no format or
    sentinel validator anywhere", so a present-but-masked token passed
    ``validate_alert_channel_config`` (which checks key *presence*) and was
    stored behind a 200 — and alerts then silently stop being delivered."""
    channel = await _add_channel(
        auth_client, "telegram", {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}
    )
    created = await _create_key(auth_client, "Key 371 channels", ["write"])

    async with _keyed_client(created["key"]) as keyed:
        listed = await keyed.get(CHANNELS)
        assert listed.status_code == 200, listed.text
        config = listed.json()[0]["config"]
        assert config["bot_token"] == MASK
        # Non-secret config stays visible to the key (#69) — it is what the
        # client legitimately round-trips alongside the credential.
        assert config["chat_id"] == CHAT_ID
        resp = await keyed.patch(
            f"{CHANNELS}/{channel['id']}", json={"config": config}
        )

    assert resp.status_code == 422, resp.text
    assert "config.bot_token" in resp.text, resp.text
    stored = json.loads(await _column(AlertChannel, channel["id"], "config_json"))
    assert stored == {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}


async def test_create_rejects_masked_bot_token(auth_client):
    resp = await auth_client.post(
        CHANNELS,
        json={"type": "telegram", "config": {"bot_token": MASK, "chat_id": CHAT_ID}},
    )
    assert resp.status_code == 422, resp.text
    assert "redacted" in resp.text.lower(), resp.text


@pytest.mark.parametrize("allow_private", [False, True])
async def test_masked_webhook_url_is_refused_by_the_guard_not_by_url_parsing(
    auth_client, monkeypatch, allow_private
):
    """``webhook_url`` was protected only *incidentally*: ``********`` is not
    a valid URL, so ``validate_http_url`` happened to refuse it — while
    ``ssrf_allow_private_targets`` is on (this suite's conftest opt-in) that
    validator early-returns and nothing would stop the mask. Pin both
    branches: the guard, not the URL parse, is what refuses the round trip."""
    channel = await _add_channel(
        auth_client, "slack", {"webhook_url": WEBHOOK_URL}
    )
    created = await _create_key(auth_client, "Key 371 channel url", ["write"])
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", allow_private)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")

    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.patch(
            f"{CHANNELS}/{channel['id']}", json={"config": {"webhook_url": MASK}}
        )

    assert resp.status_code == 422, resp.text
    if allow_private:
        # The branch that would otherwise answer 200 and store the mask.
        assert "redacted" in resp.text.lower(), resp.text
        assert "config.webhook_url" in resp.text, resp.text
    stored = json.loads(await _column(AlertChannel, channel["id"], "config_json"))
    assert stored["webhook_url"] == WEBHOOK_URL


async def test_missing_required_key_still_gets_the_type_diagnosis(auth_client):
    """The guard must not shadow ``validate_alert_channel_config``'s
    presence check: a config that simply omits the token is still diagnosed
    as a missing key, not as a redacted one."""
    channel = await _add_channel(
        auth_client, "telegram", {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}
    )

    resp = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}", json={"config": {"chat_id": CHAT_ID}}
    )
    assert resp.status_code == 422, resp.text
    assert "bot_token" in resp.text, resp.text
    assert "redacted" not in resp.text.lower(), resp.text


async def test_explicit_null_config_is_still_rejected_by_the_type_validator(auth_client):
    """``redacted_value_keys(None)`` is ``[]``, so an explicit null reaches
    the validator that has always refused it (``config must be a JSON
    object``) instead of being reported as a redacted value."""
    channel = await _add_channel(
        auth_client, "telegram", {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}
    )

    resp = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}", json={"config": None}
    )
    assert resp.status_code == 422, resp.text
    assert "JSON object" in resp.text, resp.text


async def test_non_secret_config_keys_are_not_rejected(auth_client):
    """The scan is narrowed to the tuple the read masks by, so its scope is
    exactly the mask's scope: a non-secret value that happens to equal the
    sentinel was never produced by a masked read and is left alone."""
    channel = await _add_channel(
        auth_client, "telegram", {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}
    )

    resp = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}",
        json={"config": {"bot_token": BOT_TOKEN, "chat_id": MASK}},
    )
    assert resp.status_code == 200, resp.text
    stored = json.loads(await _column(AlertChannel, channel["id"], "config_json"))
    assert stored["chat_id"] == MASK
    assert stored["bot_token"] == BOT_TOKEN


async def test_real_config_still_round_trips_for_a_human_writer(auth_client):
    channel = await _add_channel(
        auth_client, "telegram", {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}
    )
    config = (await _channel_row(auth_client, channel["id"]))["config"]
    assert config["bot_token"] == BOT_TOKEN

    resp = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}", json={"config": config}
    )
    assert resp.status_code == 200, resp.text
    stored = json.loads(await _column(AlertChannel, channel["id"], "config_json"))
    assert stored == {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}


# --- Routing rule target_config: the surface the issue does not name ------------------
async def test_masked_target_config_cannot_be_written_back(auth_client):
    """#371's title names "telegram bot_token"; ``routing_rules`` masks the
    same pair on read (#87) with the same key tuple, and a fix that guarded
    only ``alert_channels`` would leave this surface destroying the identical
    credential. It is also the least guarded of the four: ``target_config``
    has no validator at all, so the mask was stored for every key."""
    rule = await _add_rule(
        auth_client,
        name="TG 371",
        target_channel="telegram",
        target_config={"bot_token": BOT_TOKEN, "chat_id": CHAT_ID},
    )
    created = await _create_key(auth_client, "Key 371 routing", ["write"])

    async with _keyed_client(created["key"]) as keyed:
        listed = await keyed.get(RULES)
        assert listed.status_code == 200, listed.text
        target = listed.json()[0]["target_config"]
        assert target == {"bot_token": MASK, "chat_id": CHAT_ID}
        resp = await keyed.patch(
            f"{RULES}/{rule['id']}", json={"target_config": target}
        )

    assert resp.status_code == 422, resp.text
    assert "target_config.bot_token" in resp.text, resp.text
    stored = json.loads(
        await _column(RoutingRule, rule["id"], "target_config_json")
    )
    assert stored == {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}


async def test_create_rejects_masked_target_config(auth_client):
    resp = await auth_client.post(
        RULES,
        json={
            "name": "Masked hook",
            "target_channel": "slack",
            "target_config": {"webhook_url": MASK},
        },
    )
    assert resp.status_code == 422, resp.text
    assert "target_config.webhook_url" in resp.text, resp.text


@pytest.mark.parametrize("allow_private", [False, True])
async def test_routing_target_url_mask_is_refused_under_both_ssrf_branches(
    auth_client, monkeypatch, allow_private
):
    """Unlike alert-channel config, a routing target is never URL-validated
    on write, so there is no incidental protection to fall back on — the
    guard is the only thing between a masked ``webhook_url`` and the stored
    row, in both SSRF branches."""
    rule = await _add_rule(
        auth_client,
        name="Hook 371",
        target_channel="slack",
        target_config={"webhook_url": WEBHOOK_URL},
    )
    created = await _create_key(auth_client, "Key 371 routing url", ["write"])
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", allow_private)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")

    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.patch(
            f"{RULES}/{rule['id']}", json={"target_config": {"webhook_url": MASK}}
        )

    assert resp.status_code == 422, resp.text
    assert "redacted" in resp.text.lower(), resp.text
    stored = json.loads(
        await _column(RoutingRule, rule["id"], "target_config_json")
    )
    assert stored["webhook_url"] == WEBHOOK_URL


async def test_non_secret_routing_target_keys_are_not_rejected(auth_client):
    rule = await _add_rule(
        auth_client, name="Email 371", target_channel="email",
        target_config={"emails": EMAILS},
    )

    resp = await auth_client.patch(
        f"{RULES}/{rule['id']}",
        json={"target_config": {"emails": EMAILS, "note": MASK}},
    )
    assert resp.status_code == 200, resp.text
    stored = json.loads(
        await _column(RoutingRule, rule["id"], "target_config_json")
    )
    assert stored["emails"] == EMAILS


async def test_real_target_config_still_round_trips_for_a_human_writer(auth_client):
    rule = await _add_rule(
        auth_client,
        name="TG 371 real",
        target_channel="telegram",
        target_config={"bot_token": BOT_TOKEN, "chat_id": CHAT_ID},
    )
    target = (await auth_client.get(RULES)).json()[0]["target_config"]
    assert target["bot_token"] == BOT_TOKEN

    resp = await auth_client.patch(
        f"{RULES}/{rule['id']}", json={"target_config": target}
    )
    assert resp.status_code == 200, resp.text
    stored = json.loads(
        await _column(RoutingRule, rule["id"], "target_config_json")
    )
    assert stored == {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}


# --- Cross-surface ------------------------------------------------------------------
async def test_human_writer_round_trip_of_real_values_still_works(auth_client):
    """One test, all four surfaces: a human writer reads the real credentials
    back and writes them through unchanged. This is the claim that makes the
    422 safe to ship — the only caller that can hit it is one that was never
    going to preserve the credential anyway."""
    action = await _add_action(auth_client, headers=dict(REAL_HEADER))
    workflow = await _add_workflow(auth_client)
    channel = await _add_channel(
        auth_client, "telegram", {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}
    )
    rule = await _add_rule(
        auth_client,
        name="TG 371 cross",
        target_channel="telegram",
        target_config={"bot_token": BOT_TOKEN, "chat_id": CHAT_ID},
    )

    action_headers = (
        await auth_client.get(f"{REMEDIATION}/{action['id']}")
    ).json()["headers"]
    steps = (await _workflow_row(auth_client, workflow["id"]))["steps"]
    config = (await _channel_row(auth_client, channel["id"]))["config"]
    target = (await auth_client.get(f"{RULES}/{rule['id']}")).json()["target_config"]

    assert action_headers == REAL_HEADER
    assert config["bot_token"] == BOT_TOKEN
    assert target["bot_token"] == BOT_TOKEN

    refused = await auth_client.patch(
        f"{REMEDIATION}/{action['id']}", json={"headers": {k: MASK for k in REAL_HEADER}}
    )
    assert refused.status_code == 422, refused.text

    assert (
        await auth_client.patch(
            f"{WORKFLOWS}/{workflow['id']}", json={"steps": steps}
        )
    ).status_code == 200
    assert (
        await auth_client.patch(
            f"{CHANNELS}/{channel['id']}", json={"config": config}
        )
    ).status_code == 200
    assert (
        await auth_client.patch(
            f"{RULES}/{rule['id']}", json={"target_config": target}
        )
    ).status_code == 200

    # Every stored credential is still the real one, and the refused write
    # left the remediation row exactly as it was.
    assert json.loads(
        await _column(RemediationAction, action["id"], "headers_json")
    ) == REAL_HEADER
    stored_steps = json.loads(
        await _column(SyntheticWorkflow, workflow["id"], "steps_json")
    )
    assert stored_steps[1]["headers"] == REAL_HEADER
    assert stored_steps[2]["body"] == LOGIN_BODY
    assert json.loads(
        await _column(AlertChannel, channel["id"], "config_json")
    ) == {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}
    assert json.loads(
        await _column(RoutingRule, rule["id"], "target_config_json")
    ) == {"bot_token": BOT_TOKEN, "chat_id": CHAT_ID}


async def test_member_cannot_reach_the_round_trip_at_all(auth_client):
    """Context, not the fix: a read-only member is masked on reads *and*
    refused by ``WriterRole`` on writes, so the destructive principal is the
    API key. Pins that the guard did not become the member's only barrier —
    and that the barrier the issue relies on is still there."""
    action = await _add_action(auth_client, headers=dict(REAL_HEADER))
    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "reader371@test.io", "role": "member"}
    )
    assert invite.status_code == 201, invite.text
    member = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    accept = await member.post(
        "/api/v1/auth/accept-invite",
        json={"token": invite.json()["token"], "password": "teammatepass1", "name": "T"},
    )
    assert accept.status_code == 200, accept.text
    member.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"

    listed = await member.get(REMEDIATION)
    assert listed.status_code == 200, listed.text
    assert listed.json()[0]["headers"] == {key: MASK for key in REAL_HEADER}
    refused = await member.patch(
        f"{REMEDIATION}/{action['id']}", json={"headers": {key: MASK for key in REAL_HEADER}}
    )
    assert refused.status_code == 403, refused.text
    assert json.loads(
        await _column(RemediationAction, action["id"], "headers_json")
    ) == REAL_HEADER
