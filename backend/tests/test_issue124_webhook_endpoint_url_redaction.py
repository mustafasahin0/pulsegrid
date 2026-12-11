"""Issue #124: Outbound webhook endpoint URLs returned to any org member and used as analytics labels.

Issue scope (verbatim): "Outbound webhook endpoint URLs are capability
secrets in the common case (Slack/Discord/Teams incoming-webhook URLs, or
any receiver URL with a secret token in path/query): possession lets anyone
POST arbitrary payloads to that receiver. GET /webhooks returns WebhookRead
.url verbatim to every org member including the read-only role, while
creating/patching/deleting endpoints and revealing the signing secret are
WriterRole-gated (webhooks.py:77-169), so a read-only member harvests
third-party webhook credentials they could never create or rotate." And:
"delivery-health and dead-letter analytics rebuild the same exposure: when a
webhook endpoint has no name, the target label is the raw endpoint URL
(analytics.py:619, 655, 870), readable by any member via
/analytics/delivery-health, its CSV export, and
/analytics/deliveries/dead-letter."

The issue also pins what was already correct and must not regress: "The
signing secret itself is correctly gated (hint only, reveal is WriterRole at
webhooks.py:159-169); this issue is about the URL." and "The codebase already
treats webhook URLs as secrets elsewhere (analytics.py:532-535 returns generic
labels for Discord/Teams because webhook URLs are secrets)."

The fix follows the repo's credential rules (#64 webhook secrets, #69 alert
channels, #70 custom headers, #76 capability tokens, #87 routing targets,
#92 dashboard share tokens, #97 subscriber endpoints): the member-facing read
masks ``WebhookRead.url`` with the shared ``REDACTED_VALUE`` for everyone but a
*human* writer role (:func:`~app.core.redact.can_reveal_credentials`) — an API
key of either scope resolves to a synthetic admin membership and is masked too —
and the delivery-analytics labels never fall back to ``ep.url``. Masks are
response-only and never written back to the ORM row, so signed delivery keeps
working with the real URL after any member read (the #97 ORM-mutation trap).

Every case below is derived from the issue text: the two named URL shapes, the
read-only-member harvest of ``GET /webhooks``, the three named analytics
surfaces, the writer tier that must keep full visibility ("writer responses
still show it"), and the already-correct signing-secret gating.
"""
import csv
import io
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.core.redact import REDACTED_VALUE
from app.main import app
from app.models import Membership, User, WebhookDelivery, WebhookEndpoint

WEBHOOKS = "/api/v1/webhooks"
HEALTH_URL = "/api/v1/analytics/delivery-health"
CSV_URL = "/api/v1/analytics/delivery-health/export.csv"
DEAD_URL = "/api/v1/analytics/deliveries/dead-letter"

#: Stand-in the backend substitutes for a masked value.
MASK = REDACTED_VALUE

NOW = datetime.now(UTC)

#: The third-party URL shapes the issue names: a Slack-style incoming-webhook
#: capability URL (possession alone authorises posting to the channel) and a
#: receiver URL carrying a secret token in its path and query string.
SLACK_STYLE_URL = "https://hooks.slack.test/services/T0124/B0124/SECRETcap124token"
TOKEN_STYLE_URL = "https://receiver.test.io/hook/cap124secret?sig=abc124"

#: Fragments that must never appear in a masked read or an analytics label.
#: The whole URL is masked, so host, path, query and token all disappear
#: together — every fragment is asserted independently.
SECRET_FRAGMENTS = (
    SLACK_STYLE_URL,
    TOKEN_STYLE_URL,
    "SECRETcap124token",
    "cap124secret",
    "hooks.slack.test",
    "receiver.test.io",
    "T0124",
    "B0124",
)

#: Non-sensitive ``WebhookRead`` columns a member must still see (the mask
#: narrows one field, it does not blank the row).
READ_FIELDS = {
    "id",
    "org_id",
    "url",
    "name",
    "secret_hint",
    "events",
    "is_active",
    "max_attempts",
    "created_at",
}


# --- Helpers ---------------------------------------------------------------------
def _at(**kwargs) -> datetime:
    return (NOW - timedelta(**kwargs)).replace(tzinfo=None)


async def _org_id() -> int:
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "owner@test.io"))
        membership = await db.scalar(
            select(Membership).where(Membership.user_id == user.id)
        )
        assert membership is not None
        return membership.org_id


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


async def _add_webhook(client, url: str, name: str | None = None) -> dict:
    payload: dict = {"url": url}
    if name is not None:
        payload["name"] = name
    resp = await client.post(WEBHOOKS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _stored_url(webhook_id: int) -> str | None:
    async with AsyncSessionLocal() as db:
        ep = await db.get(WebhookEndpoint, webhook_id)
        return None if ep is None else ep.url


async def _seed_delivery(
    org_id: int,
    endpoint_id: int,
    *,
    status: str,
    when: datetime,
    error: str | None = None,
    group_id: str | None = "g124",
    attempt: int = 1,
) -> int:
    """Seed one signed delivery attempt row (the worker writes these)."""
    async with AsyncSessionLocal() as db:
        row = WebhookDelivery(
            endpoint_id=endpoint_id,
            event_type="incident.opened",
            payload_json='{"event":"incident.opened"}',
            response_status=200 if status == "delivered" else 500,
            success=status == "delivered",
            error_message=error,
            status=status,
            attempt=attempt,
            group_id=group_id,
            delivered_at=when,
        )
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row.id


async def _seed_unnamed_and_named(auth_client) -> tuple[dict, dict]:
    """Both shapes the issue names: an *unnamed* endpoint (the
    ``ep.name or ep.url`` fallback the issue calls out) and a named one."""
    unnamed = await _add_webhook(auth_client, SLACK_STYLE_URL)
    named = await _add_webhook(auth_client, TOKEN_STYLE_URL, name="Billing Receiver")
    return unnamed, named


def _webhook_targets(report: dict) -> list[dict]:
    return [t for t in report.get("targets", []) if t.get("source") == "webhook"]


# --- GET /webhooks: a read-only member cannot harvest ------------------------------
async def test_member_webhook_list_masks_endpoint_url(auth_client):
    """Issue #124: 'GET /webhooks returns WebhookRead.url verbatim to every
    org member including the read-only role ... so a read-only member
    harvests third-party webhook credentials they could never create or
    rotate.'"""
    await _seed_unnamed_and_named(auth_client)
    member = await _make_teammate(auth_client, "reader124@test.io", role="member")

    listed = await member.get(WEBHOOKS)
    assert listed.status_code == 200, listed.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in listed.text, f"leaked {fragment!r} in GET /webhooks"

    rows = listed.json()
    assert len(rows) == 2
    for row in rows:
        assert row["url"] == MASK
        # The mask narrows one field; the row shape and the non-secret
        # columns a member legitimately needs stay readable.
        assert set(row) == READ_FIELDS
        assert row["secret_hint"].endswith("…")
        assert "is_active" in row and row["max_attempts"] >= 1
    assert {row["name"] for row in rows} == {None, "Billing Receiver"}


async def test_member_webhook_list_masks_both_url_shapes(auth_client):
    """Both capability-URL shapes the issue names — a Slack-style incoming
    webhook (possession authorises posting) and a receiver URL with a secret
    token in path/query — are masked for a read-only member."""
    unnamed, named = await _seed_unnamed_and_named(auth_client)
    member = await _make_teammate(auth_client, "reader124@test.io", role="member")

    rows = {row["id"]: row for row in (await member.get(WEBHOOKS)).json()}
    assert rows[unnamed["id"]]["url"] == MASK
    assert rows[named["id"]]["url"] == MASK
    # The token-bearing receiver URL is masked whole: host, path and query
    # token all disappear together.
    assert "cap124secret" not in str(rows[named["id"]])
    assert "receiver.test.io" not in str(rows[named["id"]])


# --- Human writers keep full visibility --------------------------------------------
@pytest.mark.parametrize("role", ["owner", "admin"])
async def test_human_writer_webhook_reads_keep_full_url(auth_client, role):
    """Issue #124's own acceptance bar: 'writer responses still show it'.
    The tier that creates and rotates endpoints keeps the full URL."""
    await _seed_unnamed_and_named(auth_client)
    if role == "owner":
        client = auth_client
    else:
        client = await _make_teammate(auth_client, "admin124@test.io", role="admin")

    rows = (await client.get(WEBHOOKS)).json()
    assert {row["url"] for row in rows} == {SLACK_STYLE_URL, TOKEN_STYLE_URL}


async def test_create_echoes_the_submitted_url_to_the_writer(auth_client):
    """The WriterRole-gated create is the capture moment (the #76/#97
    convention): the caller submitted this URL itself, so nothing
    pre-existing is revealed and the create response must stay usable."""
    resp = await auth_client.post(WEBHOOKS, json={"url": TOKEN_STYLE_URL})
    assert resp.status_code == 201, resp.text
    assert resp.json()["url"] == TOKEN_STYLE_URL


async def test_write_scoped_key_patch_response_is_masked(auth_client):
    """A PATCH may change something other than the URL, so the echoed URL
    was *not* submitted by this caller — a write-scoped key's synthetic
    admin membership must not turn the PATCH response into a harvest
    channel (#76's PATCH rule, applied to #124's URL)."""
    ep = await _add_webhook(auth_client, TOKEN_STYLE_URL)
    created = await _create_key(auth_client, "Key 124 write", ["write"])

    async with _keyed_client(created["key"]) as keyed:
        resp = await keyed.patch(f"{WEBHOOKS}/{ep['id']}", json={"is_active": False})
        assert resp.status_code == 200, resp.text
        assert resp.json()["url"] == MASK
        # The mutation itself still worked for the writer-equivalent key.
        assert resp.json()["is_active"] is False

    # The human owner still sees the real URL on the very same row.
    rows = (await auth_client.get(WEBHOOKS)).json()
    assert TOKEN_STYLE_URL in {row["url"] for row in rows}


# --- API keys: writer-equivalent for mutations, never for URL reads ------------------
@pytest.mark.parametrize("scopes", [["read"], ["read", "write"]])
async def test_api_keys_never_receive_webhook_endpoint_urls(auth_client, scopes):
    """A ``write``-scoped key resolves to a synthetic ``admin`` membership
    and passes every ``WriterRole`` gate, but a stored integration key must
    never harvest the org's other stored credentials (#64/#69/#70/#76/#92/
    #97 policy, which ``can_reveal_credentials`` encodes)."""
    await _seed_unnamed_and_named(auth_client)
    created = await _create_key(auth_client, f"Key 124 {scopes}", scopes)

    async with _keyed_client(created["key"]) as keyed:
        listed = await keyed.get(WEBHOOKS)
        assert listed.status_code == 200, listed.text
        for fragment in SECRET_FRAGMENTS:
            assert fragment not in listed.text, f"leaked {fragment!r} to an API key"
        for row in listed.json():
            assert row["url"] == MASK

    rows = (await auth_client.get(WEBHOOKS)).json()
    assert {row["url"] for row in rows} == {SLACK_STYLE_URL, TOKEN_STYLE_URL}


# --- Analytics: delivery-health / CSV / dead-letter labels ---------------------------
async def test_member_delivery_health_has_no_endpoint_url(auth_client):
    """Issue #124: 'when a webhook endpoint has no name, the target label is
    the raw endpoint URL ..., readable by any member via
    /analytics/delivery-health'."""
    unnamed, named = await _seed_unnamed_and_named(auth_client)
    org_id = await _org_id()
    await _seed_delivery(org_id, unnamed["id"], status="delivered", when=_at(hours=1))
    await _seed_delivery(org_id, named["id"], status="failed", when=_at(hours=2))
    member = await _make_teammate(auth_client, "reader124@test.io", role="member")

    resp = await member.get(HEALTH_URL, params={"days": 30})
    assert resp.status_code == 200, resp.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in resp.text, f"leaked {fragment!r} in delivery-health"

    report = resp.json()
    targets = _webhook_targets(report)
    # The unnamed endpoint still gets its zero-activity/activity row — the
    # fix removes the URL, not the target.
    by_id = {t["target_id"]: t for t in targets}
    assert unnamed["id"] in by_id and named["id"] in by_id
    for target in targets:
        assert target["target_label"]
        for fragment in SECRET_FRAGMENTS:
            assert fragment not in (target["target_label"] or "")


async def test_member_delivery_health_csv_has_no_endpoint_url(auth_client):
    """Issue #124 names 'its CSV export' as a third exposure of the same
    label."""
    unnamed, named = await _seed_unnamed_and_named(auth_client)
    org_id = await _org_id()
    await _seed_delivery(org_id, unnamed["id"], status="dead", when=_at(hours=1))
    member = await _make_teammate(auth_client, "reader124@test.io", role="member")

    resp = await member.get(CSV_URL, params={"days": 30})
    assert resp.status_code == 200, resp.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in resp.text, f"leaked {fragment!r} in the CSV export"

    rows = list(csv.reader(io.StringIO(resp.text)))
    header_idx = next(i for i, r in enumerate(rows) if r[:2] == ["source", "target_id"])
    label_idx = rows[header_idx].index("target_label")
    webhook_rows = [
        r for r in rows[header_idx + 1 :] if len(r) > label_idx and r[0] == "webhook"
    ]
    assert webhook_rows, "the unnamed endpoint should still produce a target row"
    for row in webhook_rows:
        for fragment in SECRET_FRAGMENTS:
            assert fragment not in row[label_idx]


async def test_member_dead_letter_has_no_endpoint_url(auth_client):
    """Issue #124: '... and /analytics/deliveries/dead-letter' — the
    dead-letter ``target_label`` falls back to the endpoint URL too."""
    unnamed, _named = await _seed_unnamed_and_named(auth_client)
    org_id = await _org_id()
    await _seed_delivery(
        org_id,
        unnamed["id"],
        status="dead",
        when=_at(hours=1),
        error="HTTP 500",
        attempt=5,
    )
    member = await _make_teammate(auth_client, "reader124@test.io", role="member")

    resp = await member.get(DEAD_URL)
    assert resp.status_code == 200, resp.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in resp.text, f"leaked {fragment!r} in dead-letter"

    items = [i for i in resp.json() if i.get("source") == "webhook"]
    assert items, "the dead-letter row should still be listed"
    for item in items:
        assert item["endpoint_id"] == unnamed["id"]
        assert item["target_label"]
        for fragment in SECRET_FRAGMENTS:
            assert fragment not in (item["target_label"] or "")


async def test_labels_keep_the_non_secret_name_and_never_the_url(auth_client):
    """The issue's fix direction is 'a generic non-secret label (endpoint
    name or id, never ep.url)': a user-chosen name is not a secret and must
    survive, an unnamed endpoint must fall back to something non-secret,
    and both must hold for the privileged reader too (the label is built
    once, server-side, for every caller)."""
    unnamed, named = await _seed_unnamed_and_named(auth_client)

    # The label is built once, server-side, for every caller, so pin it at
    # the most privileged reader (the owner).
    report = (await auth_client.get(HEALTH_URL, params={"days": 30})).json()
    by_id = {t["target_id"]: t for t in _webhook_targets(report)}
    assert by_id[named["id"]]["target_label"] == "Billing Receiver"
    assert by_id[unnamed["id"]]["target_label"] != SLACK_STYLE_URL
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in by_id[unnamed["id"]]["target_label"]


# --- The mask is response-only -------------------------------------------------------
async def test_member_reads_never_persist_the_mask(auth_client):
    """Guards the #97 ORM-row-mutation trap: masking in place would dirty
    the live instance and could write ``********`` over the real URL,
    silently breaking signed delivery. The stored row must keep the real
    URL after any member read, and delivery must keep working."""
    unnamed, named = await _seed_unnamed_and_named(auth_client)
    member = await _make_teammate(auth_client, "reader124@test.io", role="member")

    assert (await member.get(WEBHOOKS)).status_code == 200
    assert (await member.get(HEALTH_URL, params={"days": 30})).status_code == 200
    assert (await member.get(CSV_URL, params={"days": 30})).status_code == 200
    assert (await member.get(DEAD_URL)).status_code == 200

    # The stored rows still carry the real URLs.
    assert await _stored_url(unnamed["id"]) == SLACK_STYLE_URL
    assert await _stored_url(named["id"]) == TOKEN_STYLE_URL

    # The owner still sees the full URLs on the very same list.
    rows = (await auth_client.get(WEBHOOKS)).json()
    assert {row["url"] for row in rows} == {SLACK_STYLE_URL, TOKEN_STYLE_URL}


@pytest.mark.parametrize("allow_private", [False, True])
async def test_mask_cannot_be_written_back_over_the_real_url(
    auth_client, monkeypatch, allow_private
):
    """``url`` is a *user-editable* field, so masking it must not create a
    clobber path: a caller that round-trips the masked read value into
    PATCH (exactly what a write-scoped integration key, or a
    read-modify-write console client toggling ``is_active``, would do) must
    not be able to overwrite the real endpoint with the mask.

    **Both** SSRF branches are pinned. The save-time SSRF validation only
    rejects the mask while ``ssrf_allow_private_targets`` is off —
    ``validate_http_url`` early-returns otherwise, which is the branch this
    repo's own ``tests/conftest.py`` runs the whole suite under — so the
    guard cannot be allowed to depend on it. (``REDACTED_VALUE`` is exactly
    8 characters, so it also clears ``WebhookCreateRequest.url``'s
    ``min_length=8`` and never trips a schema bound.)
    """
    # Created under the conftest opt-in, before the flag is flipped.
    ep = await _add_webhook(auth_client, TOKEN_STYLE_URL)
    created = await _create_key(auth_client, "Key 124 roundtrip", ["write"])
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", allow_private)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")

    async with _keyed_client(created["key"]) as keyed:
        listed = await keyed.get(WEBHOOKS)
        assert listed.status_code == 200, listed.text
        masked = listed.json()[0]["url"]
        assert masked == MASK
        resp = await keyed.patch(f"{WEBHOOKS}/{ep['id']}", json={"url": masked})

    assert resp.status_code == 422, resp.text
    # Whatever branch ran, the real capability URL survives.
    assert await _stored_url(ep["id"]) == TOKEN_STYLE_URL
    if allow_private:
        # This is the branch that used to answer 200 and store the mask:
        # the guard, not the SSRF validator (which early-returns here), is
        # what refuses the round-trip — pin that it is *our* rejection.
        assert "redacted" in resp.text.lower(), resp.text

    # The same guard covers create: a fresh endpoint whose destination is
    # the mask would be dead on arrival.
    fresh = await auth_client.post(WEBHOOKS, json={"url": MASK})
    assert fresh.status_code == 422, fresh.text


# --- The already-correct invariants the fix must not regress ---------------------------
async def test_signing_secret_stays_hint_only_and_reveal_stays_gated(auth_client):
    """Issue #124: 'The signing secret itself is correctly gated (hint only,
    reveal is WriterRole at webhooks.py:159-169); this issue is about the
    URL.' Both halves are pinned so the fix cannot regress them."""
    ep = await _add_webhook(auth_client, TOKEN_STYLE_URL)
    member = await _make_teammate(auth_client, "reader124@test.io", role="member")

    listed = await member.get(WEBHOOKS)
    assert listed.status_code == 200, listed.text
    for row in listed.json():
        # Hint only: the first 8 chars + ellipsis, never the full secret.
        assert row["secret_hint"] == ep["secret_hint"]
        assert row["secret_hint"].endswith("…")
        assert len(row["secret_hint"].rstrip("…")) == 8
    # The full secret is not in any member-facing webhook read.
    async with AsyncSessionLocal() as db:
        stored = await db.get(WebhookEndpoint, ep["id"])
        real_secret = stored.secret
    assert real_secret not in listed.text

    # Reveal stays WriterRole-gated for members.
    assert (await member.get(f"{WEBHOOKS}/{ep['id']}/secret")).status_code == 403
    # ... and available to the human owner.
    revealed = await auth_client.get(f"{WEBHOOKS}/{ep['id']}/secret")
    assert revealed.status_code == 200, revealed.text
    assert revealed.json()["secret"] == real_secret


async def test_writer_gated_webhook_mutations_stay_gated(auth_client):
    """Context the issue names: 'creating/patching/deleting endpoints ...
    are WriterRole-gated' — the URL redaction complements that gate, it does
    not replace it."""
    ep = await _add_webhook(auth_client, TOKEN_STYLE_URL)
    member = await _make_teammate(auth_client, "reader124@test.io", role="member")

    assert (await member.post(WEBHOOKS, json={"url": SLACK_STYLE_URL})).status_code == 403
    assert (
        await member.patch(f"{WEBHOOKS}/{ep['id']}", json={"is_active": False})
    ).status_code == 403
    assert (await member.delete(f"{WEBHOOKS}/{ep['id']}")).status_code == 403
    # Nothing changed for the member's blocked attempts.
    assert await _stored_url(ep["id"]) == TOKEN_STYLE_URL
    rows = (await auth_client.get(WEBHOOKS)).json()
    assert [r["id"] for r in rows] == [ep["id"]]
