"""Issue #234: remediation action ``url`` exposed to every org member.

Issue scope: remediation actions carry a capability webhook URL that
frequently embeds a token in its path or query string. The list and get
endpoints are member-readable by design, while every mutation is
``WriterRole``-gated, so without redaction a read-only member harvests
every action's target URL — and possession of that URL is enough to fire
arbitrary requests at the receiver.

The fix follows the repo's credential rules (#64 webhook secrets, #69
alert channels, #70 custom headers, #76 capability tokens, #97 subscriber
endpoints, #124 webhook endpoint URLs): the member-facing read masks
``RemediationActionRead.url`` with the shared ``REDACTED_VALUE`` for
everyone but a *human* writer role
(:func:`~app.core.redact.can_reveal_credentials`) — an API key of either
scope resolves to a synthetic admin membership and is masked too. The
``WriterRole``-gated create and update responses still echo the URL back to
the writer: this issue closes the org-member *read* channel only. The
separate write-scoped-API-key PATCH-echo harvest channel is issue #254's
scope and is deliberately not asserted here.

The mask is response-only and never written back to the ORM row, so the
worker keeps firing at the real URL after any member read.

Masking ``url`` on a *user-editable* field also creates a read-modify-write
round trip that did not exist before: a client that reads the row and sends
the whole object back (the natural way to toggle ``enabled``) could
overwrite the real URL with ``********``, silently breaking every
remediation delivery. A write-scoped API key is the principal that can both
read the mask and pass the ``WriterRole`` gate. The guard below therefore
covers both create and update and is config-independent — the save-time
SSRF validation only rejects the mask while
``ssrf_allow_private_targets`` is off, and the suite-wide conftest opt-in
runs with it on.
"""
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.redact import REDACTED_VALUE
from app.main import app
from app.models import RemediationAction

BASE = "/api/v1/remediation-actions"

#: Stand-in the backend substitutes for a masked value.
MASK = REDACTED_VALUE

#: The two capability-URL shapes remediation actions target: a token in the
#: query string and a token in the path. Possession authorises firing the
#: action at the receiver.
QUERY_TOKEN_URL = "https://ops.test.io/hooks/restart?token=cap234secret"
PATH_TOKEN_URL = "https://ci.test.io/deploy/SECRETcap234token/run"

#: Fragments that must never appear in a masked read. The whole URL is
#: masked, so host, path, query and token all disappear together — every
#: fragment is asserted independently.
SECRET_FRAGMENTS = (
    QUERY_TOKEN_URL,
    PATH_TOKEN_URL,
    "cap234secret",
    "SECRETcap234token",
    "ops.test.io",
    "ci.test.io",
)

#: Non-sensitive ``RemediationActionRead`` columns a member must still see
#: (the mask narrows one field, it does not blank the row or reshape it).
READ_FIELDS = {
    "id",
    "org_id",
    "name",
    "monitor_id",
    "monitor_name",
    "trigger",
    "action_type",
    "url",
    "method",
    "headers",
    "body_template",
    "cooldown_seconds",
    "enabled",
    "created_at",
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


async def _add_action(
    client,
    url: str,
    name: str = "Restart web tier",
    **extra,
) -> dict:
    payload = {"name": name, "url": url, **extra}
    resp = await client.post(BASE, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _stored_url(action_id: int) -> str | None:
    async with AsyncSessionLocal() as db:
        action = await db.get(RemediationAction, action_id)
        return None if action is None else action.url


async def _seed_two_actions(auth_client) -> tuple[dict, dict]:
    query = await _add_action(
        auth_client,
        QUERY_TOKEN_URL,
        name="Query token hook",
        headers={"Authorization": "Bearer cap234hdr"},
    )
    path = await _add_action(auth_client, PATH_TOKEN_URL, name="Path token hook")
    return query, path


# --- GET /remediation-actions: a member cannot harvest ----------------------------
async def test_member_list_masks_action_url(auth_client):
    """The list read is open to every member (the issue's core exposure):
    neither capability URL shape may reach a read-only member."""
    await _seed_two_actions(auth_client)
    member = await _make_teammate(auth_client, "reader234@test.io", role="member")

    listed = await member.get(BASE)
    assert listed.status_code == 200, listed.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in listed.text, f"leaked {fragment!r} in GET {BASE}"

    rows = listed.json()
    assert len(rows) == 2
    for row in rows:
        assert row["url"] == MASK
        # The mask narrows one field; the row shape and the non-secret
        # columns a member legitimately needs stay readable.
        assert set(row) == READ_FIELDS
        assert row["name"] in {"Query token hook", "Path token hook"}
        assert row["method"] == "POST"
        assert row["enabled"] is True


async def test_member_get_masks_action_url(auth_client):
    """``GET /remediation-actions/{id}`` is member-readable too — it is the
    per-row exposure of the same capability URL."""
    query, _path = await _seed_two_actions(auth_client)
    member = await _make_teammate(auth_client, "reader234@test.io", role="member")

    got = await member.get(f"{BASE}/{query['id']}")
    assert got.status_code == 200, got.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in got.text, f"leaked {fragment!r} in GET by id"
    assert got.json()["url"] == MASK
    assert got.json()["id"] == query["id"]


# --- Human writers keep full visibility --------------------------------------------
@pytest.mark.parametrize("role", ["owner", "admin"])
async def test_human_writer_reads_keep_full_url(auth_client, role):
    """The tier that creates and rotates actions keeps the full URL — the
    mask only narrows the member-facing read."""
    query, path = await _seed_two_actions(auth_client)
    if role == "owner":
        client = auth_client
    else:
        client = await _make_teammate(auth_client, "admin234@test.io", role="admin")

    rows = (await client.get(BASE)).json()
    assert {row["url"] for row in rows} == {QUERY_TOKEN_URL, PATH_TOKEN_URL}

    got = await client.get(f"{BASE}/{query['id']}")
    assert got.status_code == 200, got.text
    assert got.json()["url"] == QUERY_TOKEN_URL
    assert (await client.get(f"{BASE}/{path['id']}")).json()["url"] == PATH_TOKEN_URL


async def test_create_echoes_the_submitted_url_to_the_writer(auth_client):
    """The ``WriterRole``-gated create is the capture moment (#76/#124):
    the caller submitted this URL itself, so nothing pre-existing is
    revealed and the create response stays usable."""
    resp = await auth_client.post(BASE, json={"name": "Fresh", "url": QUERY_TOKEN_URL})
    assert resp.status_code == 201, resp.text
    assert resp.json()["url"] == QUERY_TOKEN_URL


async def test_owner_patch_echo_keeps_full_url(auth_client):
    """A human writer's PATCH response still carries the URL it can read
    from the list anyway — only the reveal policy is applied."""
    action = await _add_action(auth_client, QUERY_TOKEN_URL)

    resp = await auth_client.patch(f"{BASE}/{action['id']}", json={"enabled": False})
    assert resp.status_code == 200, resp.text
    assert resp.json()["enabled"] is False
    assert resp.json()["url"] == QUERY_TOKEN_URL


# --- API keys: writer-equivalent for mutations, never for URL reads ------------------
@pytest.mark.parametrize("scopes", [["read"], ["read", "write"]])
async def test_api_keys_never_receive_action_urls(auth_client, scopes):
    """A stored integration key must never harvest the org's other stored
    credentials (#64/#69/#70/#124): both scopes get the mask on list and
    get, while the human owner keeps the real value."""
    await _seed_two_actions(auth_client)
    created = await _create_key(auth_client, f"Key 234 {scopes}", scopes)

    async with _keyed_client(created["key"]) as keyed:
        listed = await keyed.get(BASE)
        assert listed.status_code == 200, listed.text
        for fragment in SECRET_FRAGMENTS:
            assert fragment not in listed.text, f"leaked {fragment!r} to an API key"
        rows = listed.json()
        assert [row["url"] for row in rows] == [MASK, MASK]

        got = await keyed.get(f"{BASE}/{rows[0]['id']}")
        assert got.status_code == 200, got.text
        assert got.json()["url"] == MASK

    assert {row["url"] for row in (await auth_client.get(BASE)).json()} == {
        QUERY_TOKEN_URL,
        PATH_TOKEN_URL,
    }


# --- The mutation gate is unchanged --------------------------------------------------
async def test_member_url_redaction_does_not_weaken_mutation_gate(auth_client):
    """Context: every remediation mutation is ``WriterRole``-gated. The
    URL redaction complements that gate; it does not replace it."""
    action = await _add_action(auth_client, QUERY_TOKEN_URL)
    member = await _make_teammate(auth_client, "reader234@test.io", role="member")

    assert (
        await member.post(BASE, json={"name": "Nope", "url": PATH_TOKEN_URL})
    ).status_code == 403
    assert (
        await member.patch(f"{BASE}/{action['id']}", json={"enabled": False})
    ).status_code == 403
    assert (await member.delete(f"{BASE}/{action['id']}")).status_code == 403

    # Nothing changed for the member's blocked attempts.
    assert await _stored_url(action["id"]) == QUERY_TOKEN_URL
    assert (await auth_client.get(f"{BASE}/{action['id']}")).json()["enabled"] is True


# --- The mask is response-only -------------------------------------------------------
async def test_mask_is_response_only_and_never_persisted(auth_client):
    """Guards the #97/#124 ORM-row-mutation trap: masking in place would
    dirty the live instance and could write ``********`` over the real URL,
    silently breaking every remediation delivery. The stored row must keep
    the real URL after any member read."""
    query, path = await _seed_two_actions(auth_client)
    member = await _make_teammate(auth_client, "reader234@test.io", role="member")

    assert (await member.get(BASE)).status_code == 200
    assert (await member.get(f"{BASE}/{query['id']}")).status_code == 200

    assert await _stored_url(query["id"]) == QUERY_TOKEN_URL
    assert await _stored_url(path["id"]) == PATH_TOKEN_URL

    # The owner still sees the full URLs on the very same list.
    rows = (await auth_client.get(BASE)).json()
    assert {row["url"] for row in rows} == {QUERY_TOKEN_URL, PATH_TOKEN_URL}


# --- The mask cannot be written back as a destination ---------------------------------
@pytest.mark.parametrize("allow_private", [False, True])
async def test_mask_cannot_be_written_back_over_the_real_url(
    auth_client, monkeypatch, allow_private
):
    """``url`` is a *user-editable* field, so masking it must not create a
    clobber path: a caller that round-trips the masked read value into
    PATCH (exactly what a write-scoped integration key, or a
    read-modify-write console client toggling ``enabled``, would do) must
    not be able to overwrite the real endpoint with the mask.

    **Both** SSRF branches are pinned. The save-time SSRF validation only
    rejects the mask while ``ssrf_allow_private_targets`` is off —
    ``validate_http_url`` early-returns otherwise, which is the branch this
    repo's own ``tests/conftest.py`` runs the whole suite under — so the
    guard cannot be allowed to depend on it. (``REDACTED_VALUE`` is exactly
    8 characters, so it also clears ``RemediationActionPatchRequest.url``'s
    ``min_length=8`` and never trips a schema bound.)
    """
    # Created under the conftest opt-in, before the flag is flipped.
    action = await _add_action(auth_client, QUERY_TOKEN_URL)
    created = await _create_key(auth_client, "Key 234 roundtrip", ["write"])
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", allow_private)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")

    async with _keyed_client(created["key"]) as keyed:
        listed = await keyed.get(BASE)
        assert listed.status_code == 200, listed.text
        masked = listed.json()[0]["url"]
        assert masked == MASK
        resp = await keyed.patch(f"{BASE}/{action['id']}", json={"url": masked})

    assert resp.status_code == 422, resp.text
    # Whatever branch ran, the real capability URL survives.
    assert await _stored_url(action["id"]) == QUERY_TOKEN_URL
    if allow_private:
        # This is the branch that would otherwise answer 200 and store the
        # mask: the guard, not the SSRF validator (which early-returns
        # here), is what refuses the round-trip — pin that it is *our*
        # rejection.
        assert "redacted" in resp.text.lower(), resp.text

    # The same guard covers create: a fresh action whose destination is the
    # mask would be dead on arrival.
    fresh = await auth_client.post(BASE, json={"name": "Masked", "url": MASK})
    assert fresh.status_code == 422, fresh.text


# --- The already-correct header gate must not regress ---------------------------------
async def test_headers_stay_masked_for_members_and_revealed_to_writers(auth_client):
    """Issue #70 fixed the same class of leak for action headers; the URL
    mask must not disturb it (keys survive, values are masked)."""
    action = await _add_action(
        auth_client,
        QUERY_TOKEN_URL,
        headers={"Authorization": "Bearer cap234hdr"},
    )
    member = await _make_teammate(auth_client, "reader234@test.io", role="member")

    masked = (await member.get(f"{BASE}/{action['id']}")).json()
    assert masked["headers"] == {"Authorization": MASK}
    assert masked["url"] == MASK

    revealed = (await auth_client.get(f"{BASE}/{action['id']}")).json()
    assert revealed["headers"] == {"Authorization": "Bearer cap234hdr"}
    assert revealed["url"] == QUERY_TOKEN_URL
