"""Issue #254: writer-gated PATCH echo-back leaked stored credentials.

Three PATCH handlers (alert channels, remediation actions, workflows)
parsed the body with ``exclude_unset=True`` (true partial updates) but then
returned the stored row with ``reveal_secrets=True`` unconditionally. A
``write``-scoped API key resolves to a synthetic ``admin`` membership,
passes every ``WriterRole`` gate, and could harvest the org's stored
credentials with a credential-free PATCH it never submitted — while the
same key's GET is correctly masked.

The fix gates each echo with the shared
``can_reveal_credentials(membership.role, is_api_key=...)`` policy (the same
one webhooks.update already used, #124) so only a *human* writer role sees
pre-existing secrets in a PATCH response. The create echoes remain
unconditional: the caller just submitted those credentials (#70 asymmetry).

This test also pins the non-regression: create echo still works for the
writer-gated create paths, and a human owner/admin PATCH still behaves as
before.
"""

import pytest
from httpx import ASGITransport, AsyncClient

from app.core.database import AsyncSessionLocal
from app.core.redact import REDACTED_VALUE
from app.main import app
from app.models import AlertChannel, RemediationAction, SyntheticWorkflow

MASK = REDACTED_VALUE

# Distinct secret fragments per resource/field so a partial fix is visible.
CHANNEL_WEBHOOK_SECRET = "https://hooks.slack.test/services/T000/B000/CHANSECRET254"
ACTION_HEADER_SECRET = "Bearer ACTIONSECRET254-token"
ACTION_URL_SECRET = "https://ops.test.io/hooks/restart?token=ACTIONURL254"
WF_LOGIN_BODY_SECRET = "password=WFLOGINSECRET254&grant=password"
WF_AUTH_HEADER_SECRET = "Bearer WFSTEPSECRET254"


# --- helpers -----------------------------------------------------------------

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


async def _create_key(auth_client, name: str, scopes: list[str]) -> dict:
    resp = await auth_client.post(
        "/api/v1/api-keys", json={"name": name, "scopes": scopes}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _keyed_client(raw_key: str) -> AsyncClient:
    client = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    client.headers["X-API-Key"] = raw_key
    return client


def _assert_no_secret_fragments(text: str, *fragments: str) -> None:
    for frag in fragments:
        assert frag not in text, f"secret fragment leaked in response: {frag!r}"


# --- fixtures: one resource per type carrying a distinct secret --------------

async def _create_channel(auth_client) -> dict:
    resp = await auth_client.post(
        "/api/v1/alert-channels",
        json={"type": "slack", "config": {"webhook_url": CHANNEL_WEBHOOK_SECRET}},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_action(auth_client) -> dict:
    resp = await auth_client.post(
        "/api/v1/remediation-actions",
        json={
            "name": "Restart web tier",
            "url": ACTION_URL_SECRET,
            "method": "POST",
            "headers": {"Authorization": ACTION_HEADER_SECRET, "X-Trace": "1"},
            "trigger": "incident_opened",
            "action_type": "webhook",
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _workflow_steps() -> list[dict]:
    return [
        {
            "name": "login",
            "method": "POST",
            "url": "https://api254.test/login",
            "body": WF_LOGIN_BODY_SECRET,
            "expected_status": 200,
        },
        {
            "name": "fetch",
            "method": "GET",
            "url": "https://api254.test/data",
            "headers": {"Authorization": WF_AUTH_HEADER_SECRET, "Accept": "application/json"},
            "assert_contains": "ok",
        },
    ]


async def _create_workflow(auth_client) -> dict:
    resp = await auth_client.post(
        "/api/v1/workflows",
        json={"name": "Login flow", "interval_seconds": 300, "steps": _workflow_steps()},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- control: write-scoped key GET is masked (already true) ------------------

@pytest.mark.anyio
async def test_write_key_get_masks_alert_channel_secret_control(auth_client):
    """Control: a write-scoped key's GET already masks the stored secret."""
    channel = await _create_channel(auth_client)
    created = await _create_key(auth_client, "wk-ch-get", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.get("/api/v1/alert-channels")
    assert resp.status_code == 200, resp.text
    row = next(c for c in resp.json() if c["id"] == channel["id"])
    assert row["config"]["webhook_url"] == MASK
    _assert_no_secret_fragments(str(resp.json()), CHANNEL_WEBHOOK_SECRET)


@pytest.mark.anyio
async def test_write_key_get_masks_remediation_secret_control(auth_client):
    """Control: a write-scoped key's GET already masks url + headers."""
    action = await _create_action(auth_client)
    created = await _create_key(auth_client, "wk-rem-get", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.get(f"/api/v1/remediation-actions/{action['id']}")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["url"] == MASK
    assert body["headers"]["Authorization"] == MASK
    _assert_no_secret_fragments(resp.text, ACTION_HEADER_SECRET, ACTION_URL_SECRET)


@pytest.mark.anyio
async def test_write_key_get_masks_workflow_secret_control(auth_client):
    """Control: a write-scoped key's GET already masks step body + headers."""
    workflow = await _create_workflow(auth_client)
    created = await _create_key(auth_client, "wk-wf-get", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.get("/api/v1/workflows")
    assert resp.status_code == 200, resp.text
    row = next(w for w in resp.json() if w["id"] == workflow["id"])
    assert row["steps"][0]["body"] == MASK
    assert row["steps"][1]["headers"]["Authorization"] == MASK
    _assert_no_secret_fragments(resp.text, WF_LOGIN_BODY_SECRET, WF_AUTH_HEADER_SECRET)


# --- the defect: write-scoped key credential-free PATCH leaks nothing --------

@pytest.mark.anyio
async def test_write_key_patch_alert_channel_does_not_echo_webhook(auth_client):
    """A write-scoped key's credential-free PATCH must not return the webhook."""
    channel = await _create_channel(auth_client)
    created = await _create_key(auth_client, "wk-ch-patch", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.patch(
            f"/api/v1/alert-channels/{channel['id']}",
            json={"is_active": False},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["is_active"] is False
    assert body["config"]["webhook_url"] == MASK
    _assert_no_secret_fragments(resp.text, CHANNEL_WEBHOOK_SECRET)

    # Confirm the stored secret is intact (mask was response-only).
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        assert row is not None
        assert CHANNEL_WEBHOOK_SECRET in (row.config_json or "")


@pytest.mark.anyio
async def test_write_key_patch_remediation_does_not_echo_secrets(auth_client):
    """A write-scoped key's credential-free PATCH must not return url/headers."""
    action = await _create_action(auth_client)
    created = await _create_key(auth_client, "wk-rem-patch", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.patch(
            f"/api/v1/remediation-actions/{action['id']}",
            json={"name": "Renamed by key"},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Renamed by key"
    assert body["url"] == MASK
    assert body["headers"]["Authorization"] == MASK
    _assert_no_secret_fragments(resp.text, ACTION_HEADER_SECRET, ACTION_URL_SECRET)

    async with AsyncSessionLocal() as db:
        row = await db.get(RemediationAction, action["id"])
        assert row is not None
        assert row.url == ACTION_URL_SECRET
        assert (row.headers or {}).get("Authorization") == ACTION_HEADER_SECRET


@pytest.mark.anyio
async def test_write_key_patch_workflow_does_not_echo_step_secrets(auth_client):
    """A write-scoped key's credential-free PATCH must not return step creds."""
    workflow = await _create_workflow(auth_client)
    created = await _create_key(auth_client, "wk-wf-patch", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.patch(
            f"/api/v1/workflows/{workflow['id']}",
            json={"name": "Renamed by key"},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Renamed by key"
    assert body["steps"][0]["body"] == MASK
    assert body["steps"][1]["headers"]["Authorization"] == MASK
    _assert_no_secret_fragments(resp.text, WF_LOGIN_BODY_SECRET, WF_AUTH_HEADER_SECRET)

    async with AsyncSessionLocal() as db:
        row = await db.get(SyntheticWorkflow, workflow["id"])
        assert row is not None
        # Real secrets are still stored (mask was response-only).
        assert WF_LOGIN_BODY_SECRET in (row.steps_json or "")
        assert WF_AUTH_HEADER_SECRET in (row.steps_json or "")


# --- no over-suppression: human owner/admin PATCH still works ----------------

@pytest.mark.anyio
async def test_human_owner_patch_alert_channel_still_works(auth_client):
    """A human owner PATCH is not over-suppressed: update applies, secret intact."""
    channel = await _create_channel(auth_client)
    resp = await auth_client.patch(
        f"/api/v1/alert-channels/{channel['id']}",
        json={"is_active": False},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["is_active"] is False
    # Human writer role sees the real secret on the echo (policy allows it).
    assert body["config"]["webhook_url"] == CHANNEL_WEBHOOK_SECRET

    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, channel["id"])
        assert row is not None
        assert row.is_active is False
        assert CHANNEL_WEBHOOK_SECRET in (row.config_json or "")


@pytest.mark.anyio
async def test_human_owner_patch_remediation_still_works(auth_client):
    """A human owner PATCH is not over-suppressed: update applies, secrets intact."""
    action = await _create_action(auth_client)
    resp = await auth_client.patch(
        f"/api/v1/remediation-actions/{action['id']}",
        json={"name": "Renamed by owner"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Renamed by owner"
    assert body["url"] == ACTION_URL_SECRET
    assert body["headers"]["Authorization"] == ACTION_HEADER_SECRET

    async with AsyncSessionLocal() as db:
        row = await db.get(RemediationAction, action["id"])
        assert row is not None
        assert row.name == "Renamed by owner"
        assert row.url == ACTION_URL_SECRET
        assert (row.headers or {}).get("Authorization") == ACTION_HEADER_SECRET


@pytest.mark.anyio
async def test_human_owner_patch_workflow_still_works(auth_client):
    """A human owner PATCH is not over-suppressed: update applies, secrets intact."""
    workflow = await _create_workflow(auth_client)
    resp = await auth_client.patch(
        f"/api/v1/workflows/{workflow['id']}",
        json={"name": "Renamed by owner"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["name"] == "Renamed by owner"
    assert body["steps"][0]["body"] == WF_LOGIN_BODY_SECRET
    assert body["steps"][1]["headers"]["Authorization"] == WF_AUTH_HEADER_SECRET

    async with AsyncSessionLocal() as db:
        row = await db.get(SyntheticWorkflow, workflow["id"])
        assert row is not None
        assert row.name == "Renamed by owner"
        assert WF_LOGIN_BODY_SECRET in (row.steps_json or "")


# --- create echoes still work (guard against "fixing" the wrong site) --------

@pytest.mark.anyio
async def test_create_alert_channel_echoes_submitted_config(auth_client):
    """create_alert_channel must still echo the config the caller submitted."""
    body = (await _create_channel(auth_client))
    # The caller just submitted the webhook_url; create echo returns it.
    assert body["config"]["webhook_url"] == CHANNEL_WEBHOOK_SECRET


@pytest.mark.anyio
async def test_create_remediation_action_echoes_submitted_secrets(auth_client):
    """create_action must still echo the url/headers the caller submitted."""
    body = await _create_action(auth_client)
    assert body["url"] == ACTION_URL_SECRET
    assert body["headers"]["Authorization"] == ACTION_HEADER_SECRET


@pytest.mark.anyio
async def test_create_workflow_echoes_submitted_steps(auth_client):
    """create_workflow must still echo the step credentials the caller submitted."""
    body = await _create_workflow(auth_client)
    assert body["steps"][0]["body"] == WF_LOGIN_BODY_SECRET
    assert body["steps"][1]["headers"]["Authorization"] == WF_AUTH_HEADER_SECRET


# --- full-steps case: human owner submits steps/headers and it round-trips ---

@pytest.mark.anyio
async def test_human_owner_full_workflow_patch_round_trips_submitted_steps(auth_client):
    """A human owner's full PATCH that submits steps round-trips correctly."""
    workflow = await _create_workflow(auth_client)
    new_body_secret = "password=WFLOGINSECRET254-rotated&grant=password"
    new_header_secret = "Bearer WFSTEPSECRET254-rotated"
    new_steps = [
        {
            "name": "login",
            "method": "POST",
            "url": "https://api254.test/login",
            "body": new_body_secret,
            "expected_status": 200,
        },
        {
            "name": "fetch",
            "method": "GET",
            "url": "https://api254.test/data",
            "headers": {"Authorization": new_header_secret, "Accept": "application/json"},
            "assert_contains": "ok",
        },
    ]
    resp = await auth_client.patch(
        f"/api/v1/workflows/{workflow['id']}",
        json={"steps": new_steps},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    # Human writer gets the real echoed values back (round-trip for edit form).
    assert body["steps"][0]["body"] == new_body_secret
    assert body["steps"][1]["headers"]["Authorization"] == new_header_secret

    # Persisted value is the new one, not masked.
    async with AsyncSessionLocal() as db:
        row = await db.get(SyntheticWorkflow, workflow["id"])
        assert row is not None
        assert new_body_secret in (row.steps_json or "")
        assert new_header_secret in (row.steps_json or "")
        assert WF_LOGIN_BODY_SECRET not in (row.steps_json or "")
