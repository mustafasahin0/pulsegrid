"""Issue #97: status-subscriber endpoints must not be harvestable by any org member.

Issue scope (verbatim): "GET /status-subscribers requires only org
membership (get_current_org) and StatusSubscriberRead returns endpoint
verbatim; for email subscribers that is their personal email address, for
webhook subscribers their webhook URL (which may embed a capability
token). GET /status-subscribers/notifications likewise returns
subscriber_endpoint for every row. Deleting a subscriber is
WriterRole-gated (status_subscribers.py:147-154), so read-only members
can harvest third-party subscriber addresses/URLs they could never
manage. The unsubscribe token is correctly omitted from reads; the
endpoint itself is the exposure."

The fix follows the repo's credential rules (#64 webhook secrets, #69
alert channels, #70 custom headers, #76 capability tokens, #92 dashboard
share tokens): the member-facing reads mask ``endpoint`` /
``subscriber_endpoint`` with the shared ``REDACTED_VALUE`` for everyone
but a *human* writer role (``can_reveal_credentials``) — an API key of
either scope resolves to a synthetic admin membership and is masked too.
Masks are response-only and never persisted to the ORM row, so public
subscribe/unsubscribe and worker broadcast delivery keep working with
the real endpoint after any member read. The response shape is unchanged
(the fields stay strings), so no frontend/type changes are needed.

Every case below is derived from the issue text: the two named endpoints,
the third-party email and capability-token-bearing webhook-URL shapes,
the read-only-member harvest, the writer tier that must keep full
visibility, and the already-correct unsubscribe-token omission (pinned
so the fix cannot regress it).
"""
import json

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.core.redact import REDACTED_VALUE
from app.core.security import hash_unsubscribe_token
from app.main import app
from app.models import StatusSubscriber
from tests.conftest import captured_confirmation_mails, confirm_token_in

SUBSCRIBERS = "/api/v1/status-subscribers"
NOTIFICATIONS = f"{SUBSCRIBERS}/notifications"
SUBSCRIBE_URL = "/api/v1/public/status/test-org/subscribe"
UNSUBSCRIBE_URL = "/api/v1/public/status/test-org/unsubscribe"
CONFIRM_URL = "/api/v1/status/test-org/subscribe/confirm"

#: Stand-in the backend substitutes for a masked value.
MASK = REDACTED_VALUE

#: The two third-party shapes the issue names: a personal email address
#: and a webhook URL that may embed a capability token.
THIRD_PARTY_EMAIL = "third.party@external.example"
THIRD_PARTY_WEBHOOK = "https://hooks.test.io/cap/captoken97secret?sig=abc123"

#: Fragments that must never appear in a masked read — the whole endpoint
#: is masked, so host, path, query and token all disappear together.
SECRET_FRAGMENTS = (
    THIRD_PARTY_EMAIL,
    "third.party",
    "external.example",
    THIRD_PARTY_WEBHOOK,
    "captoken97secret",
    "hooks.test.io",
)


# --- Helpers ---------------------------------------------------------------------
async def _subscribe(client, endpoint: str, channel: str | None = None) -> None:
    body = {"endpoint": endpoint}
    if channel is not None:
        body["channel"] = channel
    resp = await client.post(SUBSCRIBE_URL, json=body)
    assert resp.status_code == 201, resp.text


async def _seed_subscribers(auth_client) -> None:
    """Both third-party subscriber shapes the issue names — the email one
    CONFIRMED, because issue #98 makes brand-new email subscriptions
    pending until the address owner clicks the emailed confirm link (these
    tests are about endpoint masking, not the confirmation flow).

    The link is read out of the captured mail: since #403 the row stores only
    its digest, and this helper owns the subscribe POST, so the capture is
    scoped here rather than threaded through every caller."""
    with captured_confirmation_mails() as mails:
        await _subscribe(auth_client, THIRD_PARTY_EMAIL)
    confirm = await auth_client.get(
        CONFIRM_URL, params={"token": confirm_token_in(mails, THIRD_PARTY_EMAIL)}
    )
    assert confirm.status_code == 200, confirm.text
    await _subscribe(auth_client, THIRD_PARTY_WEBHOOK, channel="webhook")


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


def _anon_client() -> AsyncClient:
    return AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")


async def _create_monitor(client, name="Website", url="https://example.com"):
    resp = await client.post("/api/v1/monitors", json={"name": name, "url": url})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(client, monitor_id, title="DB down"):
    resp = await client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _get_subscriber(endpoint: str):
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )


async def _true_send(to_addrs, subject, body):
    return True


async def _seed_with_incident(auth_client, monkeypatch) -> dict:
    """Subscribers plus one fan-out notification row per active subscriber."""
    await _seed_subscribers(auth_client)
    monkeypatch.setattr(worker, "send_email_alert", _true_send)
    mon = await _create_monitor(auth_client)
    inc = await _create_incident(auth_client, mon["id"])
    return {"monitor": mon, "incident": inc}


# --- The two named endpoints: read-only members cannot harvest ----------------------
async def test_member_list_masks_third_party_endpoints(auth_client):
    """Issue #97: 'GET /status-subscribers ... StatusSubscriberRead returns
    endpoint verbatim; for email subscribers that is their personal email
    address, for webhook subscribers their webhook URL (which may embed a
    capability token)' — and 'read-only members can harvest third-party
    subscriber addresses/URLs they could never manage'."""
    await _seed_subscribers(auth_client)
    member = await _make_teammate(auth_client, "reader97@test.io", role="member")

    listed = await member.get(SUBSCRIBERS)
    assert listed.status_code == 200, listed.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in listed.text
    rows = listed.json()
    assert len(rows) == 2
    for row in rows:
        assert row["endpoint"] == MASK
        # Response shape unchanged; the non-sensitive columns stay readable.
        assert set(row) == {
            "id",
            "org_id",
            "channel",
            "endpoint",
            "is_active",
            "created_at",
        }
    assert {row["channel"] for row in rows} == {"email", "webhook"}
    assert all(row["is_active"] is True for row in rows)


async def test_member_notifications_mask_subscriber_endpoint(auth_client, monkeypatch):
    """Issue #97: 'GET /status-subscribers/notifications likewise returns
    subscriber_endpoint for every row.'"""
    seeded = await _seed_with_incident(auth_client, monkeypatch)
    member = await _make_teammate(auth_client, "reader97@test.io", role="member")

    resp = await member.get(NOTIFICATIONS)
    assert resp.status_code == 200, resp.text
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in resp.text
    rows = resp.json()
    assert len(rows) == 2
    for row in rows:
        assert row["subscriber_endpoint"] == MASK
        # The joined delivery-log context stays readable for members.
        assert row["incident_id"] == seeded["incident"]["id"]
        assert row["incident_title"] == "DB down"
        assert row["channel"] in ("email", "webhook")


# --- Human writers keep full visibility ----------------------------------------------
async def test_human_writer_reads_keep_full_endpoints(auth_client, monkeypatch):
    """The mask complements the WriterRole gate, not the delete gate alone:
    the tier that manages subscribers (and the delivery log) keeps full
    visibility — mirroring #92/#76's human-writer rule."""
    seeded = await _seed_with_incident(auth_client, monkeypatch)
    admin = await _make_teammate(auth_client, "admin97@test.io", role="admin")

    for client in (auth_client, admin):  # owner and admin
        rows = (await client.get(SUBSCRIBERS)).json()
        assert {r["endpoint"] for r in rows} == {
            THIRD_PARTY_EMAIL,
            THIRD_PARTY_WEBHOOK,
        }
        notifs = (await client.get(NOTIFICATIONS)).json()
        assert len(notifs) == 2
        assert {n["subscriber_endpoint"] for n in notifs} == {
            THIRD_PARTY_EMAIL,
            THIRD_PARTY_WEBHOOK,
        }
        assert all(
            n["incident_id"] == seeded["incident"]["id"] for n in notifs
        )


# --- API keys: writer-equivalent for mutations, never for endpoint reads --------------
@pytest.mark.parametrize("scopes", [["read"], ["read", "write"]])
async def test_api_keys_never_receive_subscriber_endpoints(
    auth_client, monkeypatch, scopes
):
    """A ``write``-scoped key resolves to a synthetic ``admin`` membership
    and passes every ``WriterRole`` gate, but a stored integration key must
    never harvest the org's other stored contact data (#92/#76 policy)."""
    await _seed_with_incident(auth_client, monkeypatch)
    created = await _create_key(auth_client, f"Key 97 {scopes}", scopes)

    async with _keyed_client(created["key"]) as keyed:
        listed = await keyed.get(SUBSCRIBERS)
        assert listed.status_code == 200, listed.text
        for fragment in SECRET_FRAGMENTS:
            assert fragment not in listed.text
        for row in listed.json():
            assert row["endpoint"] == MASK

        notifs = await keyed.get(NOTIFICATIONS)
        assert notifs.status_code == 200, notifs.text
        for fragment in SECRET_FRAGMENTS:
            assert fragment not in notifs.text
        assert len(notifs.json()) == 2
        for row in notifs.json():
            assert row["subscriber_endpoint"] == MASK

    # The human owner still sees the full endpoints on the same rows.
    rows = (await auth_client.get(SUBSCRIBERS)).json()
    assert {r["endpoint"] for r in rows} == {
        THIRD_PARTY_EMAIL,
        THIRD_PARTY_WEBHOOK,
    }


# --- The mask is response-only ---------------------------------------------------------
async def test_member_reads_never_persist_the_mask(auth_client, monkeypatch):
    """Guards the ORM-row-mutation trap: masking in place would dirty the
    live instance and could write ``********`` over the real endpoint,
    silently breaking public unsubscribe and worker broadcast delivery.
    Both must keep working with the real endpoint/token after any member
    read."""
    await _seed_with_incident(auth_client, monkeypatch)
    # #418: the column holds a digest of the unsubscribe token; pin a known
    # plaintext so the "still works" check below presents a real token
    # rather than the column's contents (which must 404).
    plaintext = "third-party-unsubscribe-plaintext"
    async with AsyncSessionLocal() as db:
        row = await db.scalar(
            select(StatusSubscriber).where(
                StatusSubscriber.endpoint == THIRD_PARTY_EMAIL
            )
        )
        assert row is not None
        row.unsubscribe_token = hash_unsubscribe_token(plaintext)
        await db.commit()
    real_token = (await _get_subscriber(THIRD_PARTY_EMAIL)).unsubscribe_token
    assert real_token == hash_unsubscribe_token(plaintext)

    member = await _make_teammate(auth_client, "reader97@test.io", role="member")
    assert (await member.get(SUBSCRIBERS)).status_code == 200
    assert (await member.get(NOTIFICATIONS)).status_code == 200

    # The stored row still carries the real endpoint and token digest.
    stored = await _get_subscriber(THIRD_PARTY_EMAIL)
    assert stored is not None
    assert stored.endpoint == THIRD_PARTY_EMAIL
    assert stored.unsubscribe_token == real_token

    # Public unsubscribe with the real token still works, unauthenticated.
    anon = _anon_client()
    try:
        resp = await anon.post(f"{UNSUBSCRIBE_URL}/{plaintext}")
        assert resp.status_code == 200, resp.text
    finally:
        await anon.aclose()
    assert (await _get_subscriber(THIRD_PARTY_EMAIL)).is_active is False

    # The owner still sees the full endpoint on the very same list.
    rows = (await auth_client.get(SUBSCRIBERS)).json()
    assert THIRD_PARTY_EMAIL in {r["endpoint"] for r in rows}


# --- The already-correct invariants the fix must not regress -----------------------------
async def test_reads_still_omit_the_unsubscribe_token(auth_client):
    """The issue pins what was already correct: 'The unsubscribe token is
    correctly omitted from reads; the endpoint itself is the exposure.'"""
    await _subscribe(auth_client, THIRD_PARTY_EMAIL)
    sub = await _get_subscriber(THIRD_PARTY_EMAIL)
    member = await _make_teammate(auth_client, "reader97@test.io", role="member")

    for client in (member, auth_client):
        rows = (await client.get(SUBSCRIBERS)).json()
        for row in rows:
            assert "unsubscribe_token" not in row
            assert sub.unsubscribe_token not in json.dumps(row)
        notifs = (await client.get(NOTIFICATIONS)).json()
        for row in notifs:
            assert sub.unsubscribe_token not in json.dumps(row)


async def test_member_delete_stays_writer_gated(auth_client):
    """Context the issue names: 'Deleting a subscriber is WriterRole-gated'
    — the redaction complements that gate, it does not replace it."""
    await _subscribe(auth_client, THIRD_PARTY_EMAIL)
    rows = (await auth_client.get(SUBSCRIBERS)).json()
    member = await _make_teammate(auth_client, "reader97@test.io", role="member")

    resp = await member.delete(f"{SUBSCRIBERS}/{rows[0]['id']}")
    assert resp.status_code == 403
