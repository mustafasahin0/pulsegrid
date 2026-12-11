"""Issue #113: synthetic workflow step credentials must not leak to members.

Issue scope (verbatim): "SyntheticWorkflowRead embeds the full step list,
and GET /workflows is open to every org member including the read-only
member role, while all workflow mutations including run-now are
WriterRole-gated (workflows.py:57-143). A read-only member therefore
harvests third-party API credentials configured by admins for synthetic
tests, credentials they could never create or rotate."

The issue names the two credential-bearing step fields: ``headers``
("static Authorization or X-API-Key headers") and ``body`` ("login-step
bodies containing usernames/passwords or tokens"; the suite's own example
step body is a login payload with a password field).

The fix follows the repo's credential rules — #64 webhook signing
secrets, #69 alert-channel config, #70 custom headers, #76 capability
tokens, #87 routing targets, #92 dashboard share tokens, #97 subscriber
endpoints: the member-facing read masks every header *value* and the step
body with the shared ``REDACTED_VALUE`` for everyone but a *human* writer
role (``can_reveal_credentials``). An API key of either scope resolves to
a synthetic admin membership and is masked too — a stored integration
credential must never harvest the org's *other* stored credentials.

Masks are response-only and are never written back to ``steps_json``, so
the worker keeps substituting the real credentials after any member read.
The ``WriterRole``-gated create/update responses are the separate
echo-back case (#70's asymmetry) and still return what that caller
submitted, which is also what the dashboard's edit form is populated from.

Every case below is derived from the issue text: the two credential-
bearing step fields, the read-only-member harvest through GET /workflows,
the WriterRole asymmetry the issue cites as the reason the read is a
leak, the owner/admin tier that must keep full visibility, and the worker
path that must keep working with the real values.
"""
import json

import httpx
import pytest
from httpx import ASGITransport, AsyncClient

from app import worker
from app.core.database import AsyncSessionLocal
from app.core.redact import REDACTED_VALUE
from app.main import app
from app.models import SyntheticWorkflow

WORKFLOWS = "/api/v1/workflows"

#: Stand-in the backend substitutes for a masked credential value.
MASK = REDACTED_VALUE

#: The static header credentials the issue names ("static Authorization
#: or X-API-Key headers"), plus a harmless one that must be masked too:
#: header names are arbitrary and user-chosen, so #70's reasoning applies
#: — a name deny-list is bypassed by the first non-standard name.
WORKFLOW_AUTH_SECRET = "Bearer sk-live-WFSECRET113"
WORKFLOW_APIKEY_SECRET = "wf-key-113-secret"
STEP_HEADERS = {
    "Authorization": WORKFLOW_AUTH_SECRET,
    "X-API-Key": WORKFLOW_APIKEY_SECRET,
    "Accept": "application/json",
}
STEP_HEADERS_MASKED = {
    "Authorization": MASK,
    "X-API-Key": MASK,
    "Accept": MASK,
}

#: The login payload the issue describes ("login-step bodies containing
#: usernames/passwords or tokens"), with a non-credential-looking field
#: mixed in: a body is free-form text with no schema, so the whole value
#: is masked rather than screened field by field.
LOGIN_BODY = (
    '{"username": "ops-bot-113", "password": "pw-WFSECRET113",'
    ' "client_secret": "cs-WFSECRET113", "grant_type": "password"}'
)

#: A two-step flow: a login step carrying the credential body, then an
#: API step carrying the static credential headers.
CREDENTIAL_STEPS = [
    {
        "name": "login",
        "method": "POST",
        "url": "https://api113.test/login",
        "body": LOGIN_BODY,
        "expected_status": 200,
        "extract_var": "token",
        "extract_path": "token",
    },
    {
        "name": "orders",
        "method": "GET",
        "url": "https://api113.test/orders",
        "headers": STEP_HEADERS,
        "assert_contains": "ok",
    },
]

#: Fragments that must never appear in a masked member read.
SECRET_FRAGMENTS = (
    WORKFLOW_AUTH_SECRET,
    "sk-live-WFSECRET113",
    WORKFLOW_APIKEY_SECRET,
    "wf-key-113-secret",
    LOGIN_BODY,
    "pw-WFSECRET113",
    "cs-WFSECRET113",
    "ops-bot-113",
    "grant_type",
)

#: The full workflow-row and step shapes, pinned so masking cannot be
#: achieved by blanking the resource or by dropping fields.
WORKFLOW_KEYS = {
    "id",
    "org_id",
    "name",
    "interval_seconds",
    "steps",
    "is_active",
    "last_status",
    "last_duration_ms",
    "last_run_at",
    "created_at",
}
STEP_KEYS = {
    "name",
    "method",
    "url",
    "headers",
    "body",
    "expected_status",
    "extract_var",
    "extract_path",
    "assert_contains",
}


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


async def _create_workflow(client, name="Checkout flow", **kwargs):
    payload = {
        "name": name,
        "interval_seconds": 300,
        "steps": CREDENTIAL_STEPS,
        **kwargs,
    }
    resp = await client.post(WORKFLOWS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- The harvest the issue describes: read-only members ---------------------------
async def test_member_read_masks_step_header_credentials(auth_client):
    """Issue #113: 'GET /workflows is open to every org member including
    the read-only member role' while the steps carry 'static Authorization
    or X-API-Key headers' — 'A read-only member therefore harvests
    third-party API credentials configured by admins for synthetic
    tests, credentials they could never create or rotate.'"""
    await _create_workflow(auth_client)
    member = await _make_teammate(auth_client, "reader113@test.io", role="member")

    listed = await member.get(WORKFLOWS)
    assert listed.status_code == 200, listed.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in listed.text
    steps = listed.json()[0]["steps"]
    assert steps[1]["headers"] == STEP_HEADERS_MASKED


async def test_member_read_masks_login_step_body(auth_client):
    """Issue #113: the steps' 'login-step bodies containing
    usernames/passwords or tokens' are equally harvestable — the issue
    points at the suite's own example, a login payload with a password."""
    await _create_workflow(auth_client)
    member = await _make_teammate(auth_client, "reader113b@test.io", role="member")

    listed = await member.get(WORKFLOWS)
    assert listed.status_code == 200, listed.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in listed.text
    steps = listed.json()[0]["steps"]
    assert steps[0]["body"] == MASK


async def test_member_read_keeps_non_credential_step_fields(auth_client):
    """Masking the two credential fields must not blank the resource: the
    member still needs to see what each step does, and the response shape
    is unchanged (no frontend/type change)."""
    await _create_workflow(auth_client, name="Checkout v113")
    member = await _make_teammate(auth_client, "reader113c@test.io", role="member")

    listed = await member.get(WORKFLOWS)
    assert listed.status_code == 200, listed.text
    row = listed.json()[0]
    assert set(row) == WORKFLOW_KEYS
    assert row["name"] == "Checkout v113"
    assert row["interval_seconds"] == 300
    assert row["is_active"] is True
    assert row["last_status"] is None

    login, orders = row["steps"]
    assert set(login) == STEP_KEYS
    assert login["name"] == "login"
    assert login["method"] == "POST"
    assert login["url"] == "https://api113.test/login"
    assert login["expected_status"] == 200
    assert login["extract_var"] == "token"
    assert login["extract_path"] == "token"
    assert login["assert_contains"] is None
    # A step that sends no headers does not grow a masked header map.
    assert login["headers"] is None

    assert orders["name"] == "orders"
    assert orders["method"] == "GET"
    assert orders["url"] == "https://api113.test/orders"
    assert orders["assert_contains"] == "ok"
    assert orders["extract_var"] is None
    # A step that sends no body does not grow a masked body.
    assert orders["body"] is None


async def test_step_without_credentials_does_not_grow_masks(auth_client):
    """The 'no value yet' convention: ``None``/empty means the step simply
    has no headers or body, so it must not come back masked (mirrors
    ``redact_headers_json``)."""
    await _create_workflow(
        auth_client,
        name="Plain",
        steps=[{"name": "ping", "method": "GET", "url": "https://plain113.test/ping"}],
    )
    member = await _make_teammate(auth_client, "plain113@test.io", role="member")

    listed = await member.get(WORKFLOWS)
    assert listed.status_code == 200, listed.text
    step = listed.json()[0]["steps"][0]
    assert step["headers"] is None
    assert step["body"] is None
    assert step["url"] == "https://plain113.test/ping"


# --- The tier that keeps full visibility ------------------------------------------
async def test_human_writer_roles_see_full_step_credentials(auth_client):
    """Issue #113's fix direction: 'returning full steps only to
    owner/admin' — the tier that creates and rotates these credentials."""
    await _create_workflow(auth_client)
    admin = await _make_teammate(auth_client, "admin113@test.io", role="admin")

    for client in (auth_client, admin):
        listed = await client.get(WORKFLOWS)
        assert listed.status_code == 200, listed.text
        steps = listed.json()[0]["steps"]
        assert steps[0]["body"] == LOGIN_BODY
        assert steps[1]["headers"] == STEP_HEADERS


async def test_writer_gated_create_and_update_still_echo_full_steps(auth_client):
    """The asymmetry #70/#87/#97 already encode: a WriterRole-gated
    create/update echoes back the credentials that same caller submitted.
    The dashboard edit form is populated from these responses, so masking
    them would corrupt a writer's next save."""
    created = await _create_workflow(auth_client)
    assert created["steps"][0]["body"] == LOGIN_BODY
    assert created["steps"][1]["headers"] == STEP_HEADERS

    patched = await auth_client.patch(
        f"{WORKFLOWS}/{created['id']}", json={"steps": CREDENTIAL_STEPS}
    )
    assert patched.status_code == 200, patched.text
    steps = patched.json()["steps"]
    assert steps[0]["body"] == LOGIN_BODY
    assert steps[1]["headers"] == STEP_HEADERS


@pytest.mark.parametrize("scopes", [["read"], ["write"]])
async def test_api_keys_never_receive_full_step_credentials(auth_client, scopes):
    """A key is a stored, shareable integration credential: a write-scoped
    key resolves to a synthetic admin membership and passes every
    WriterRole gate, but must not harvest the org's *other* stored
    credentials (#64/#69/#70, applied to workflow steps here)."""
    await _create_workflow(auth_client)
    key = await _create_key(auth_client, f"key113-{'-'.join(scopes)}", scopes)

    async with _keyed_client(key["key"]) as keyed:
        listed = await keyed.get(WORKFLOWS)
    assert listed.status_code == 200, listed.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in listed.text
    steps = listed.json()[0]["steps"]
    assert steps[0]["body"] == MASK
    assert steps[1]["headers"] == STEP_HEADERS_MASKED


# --- The asymmetry the issue cites, and the worker path ----------------------------
async def test_member_cannot_mutate_or_run_workflows(auth_client):
    """Issue #113: 'all workflow mutations including run-now are
    WriterRole-gated' — the reason the open read is a leak rather than a
    feature. Pinned so the fix cannot regress the gate, and so the read
    side stays member-accessible (that is the surface being masked)."""
    created = await _create_workflow(auth_client)
    member = await _make_teammate(auth_client, "reader113d@test.io", role="member")

    assert (await member.get(WORKFLOWS)).status_code == 200
    assert (
        await member.post(
            WORKFLOWS,
            json={
                "name": "Nope",
                "steps": [{"name": "s", "url": "https://api113.test/s"}],
            },
        )
    ).status_code == 403
    assert (
        await member.patch(f"{WORKFLOWS}/{created['id']}", json={"name": "x"})
    ).status_code == 403
    assert (
        await member.post(f"{WORKFLOWS}/{created['id']}/run-now")
    ).status_code == 403
    assert (await member.delete(f"{WORKFLOWS}/{created['id']}")).status_code == 403
    # Run history stays readable: it carries no step credentials.
    assert (await member.get(f"{WORKFLOWS}/{created['id']}/runs")).status_code == 200


async def test_member_read_does_not_persist_masks_or_break_the_worker(auth_client):
    """The mask must live on the response only. Writing it back would
    dirty the live row and could persist ``********`` over the real
    credential, silently breaking the worker's scheduled runs and
    run-now — both of which authenticate with these headers."""
    created = await _create_workflow(auth_client)
    member = await _make_teammate(auth_client, "reader113e@test.io", role="member")
    masked = await member.get(WORKFLOWS)
    assert masked.status_code == 200, masked.text
    assert MASK in masked.text  # the response really is masked

    async with AsyncSessionLocal() as db:
        row = await db.get(SyntheticWorkflow, created["id"])
        stored = row.steps
        assert stored[0]["body"] == LOGIN_BODY
        assert stored[1]["headers"] == STEP_HEADERS
        assert MASK not in row.steps_json

    # The real runner still substitutes the real credentials.
    captured = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append({"headers": dict(request.headers), "content": request.content})
        return httpx.Response(200, json={"token": "abc123", "ok": True})

    async with AsyncSessionLocal() as db:
        row = await db.get(SyntheticWorkflow, created["id"])
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            run = await worker.run_synthetic_workflow(client, row)
    assert run.status == "up", run.step_results
    assert captured[0]["content"].decode() == LOGIN_BODY
    assert captured[1]["headers"]["authorization"] == WORKFLOW_AUTH_SECRET
    assert captured[1]["headers"]["x-api-key"] == WORKFLOW_APIKEY_SECRET

    # And the stored row is still byte-identical after executing.
    async with AsyncSessionLocal() as db:
        row = await db.get(SyntheticWorkflow, created["id"])
        assert json.loads(row.steps_json)[0]["body"] == LOGIN_BODY
