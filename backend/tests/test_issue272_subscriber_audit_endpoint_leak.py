"""Issue #272: deleting a subscriber must not store its endpoint in audit metadata.

Issue scope (verbatim): "``DELETE /api/v1/status-subscribers/{id}`` records an
audit row whose ``metadata`` includes the subscriber's full ``endpoint`` — a
third-party personal email address or a subscriber webhook URL — in cleartext",
and "any holder of a write-scoped API key can (a) trigger the write themselves
— the same key that can delete subscribers — and then (b) read back every
deleted subscriber's email / webhook URL from the audit log."

The access path the issue names was re-verified at the tip rather than
inherited from the issue body, and it holds:

* ``list_audit_logs`` is gated by ``require_role("owner", "admin")``, which is
  *literally the same check* as ``WriterRole = require_role("owner", "admin")``
  in ``deps.py`` — not a stricter one.
* A ``write``-scoped API key resolves to a synthetic
  ``Membership(role="admin")``, so it satisfies that gate.
* The audit read path does no masking at all: ``_read`` hands
  ``json.loads(log.metadata_json)`` straight to ``AuditLogRead``.

So the leak is real for both the key-driven chain the issue reproduces and for
any human owner/admin reader. That is why the fix is **write-side**, following
the repo's own precedent — ``routing_rules._audit_metadata`` drops
``target_config`` because "it holds webhook URLs and email addresses (same
reasoning as alert channels)" — instead of a read-side mask: ``endpoint`` is
simply never written to the audit row.

What stays, and why: ``channel`` is a category (``"webhook"`` / ``"email"``),
not a value — the same reasoning keeps ``target_channel`` in the routing-rule
row. The non-reversible identifier the issue asks for is already on the row as
``resource_id`` (the subscriber id), alongside ``actor_user_id``, so no digest
is added. No migration: the column holding ``endpoint`` is untouched, and only
newly written audit rows change.

Every case below is derived from the issue text: the write-scoped-key chain its
reproduction names, both third-party shapes it names (email PII and a
capability-token-bearing webhook URL), the attribution an audit row must keep,
and the invariants the fix must not regress.
"""
import json

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.redact import REDACTED_VALUE
from app.main import app
from app.models import AuditLog, StatusSubscriber

SUBSCRIBERS = "/api/v1/status-subscribers"
AUDIT_LOGS = "/api/v1/audit-logs"
SUBSCRIBE_URL = "/api/v1/public/status/test-org/subscribe"
DELETE_ACTION = "status_subscriber.delete"

#: Stand-in the backend substitutes for a masked value (#97).
MASK = REDACTED_VALUE

#: The two third-party shapes the issue names: a personal email address and a
#: webhook URL that may embed a capability token (the issue's own repro uses
#: ``https://subscriber.example/intake/TOKEN12345``).
THIRD_PARTY_EMAIL = "subscriber.pii@external.example"
THIRD_PARTY_WEBHOOK = "https://subscriber.example/intake/TOKEN12345"

#: A second, never-deleted subscriber, so the #97 mask on the member-facing
#: list can be asserted against a non-empty response (the #97 contrast the
#: issue relies on: the list is masked, the audit log was the second path).
SURVIVOR_WEBHOOK = "https://survivor.test-host.io/cap/SURVIVORTOKEN272"

#: Fragments that must never appear anywhere in an audit response — the whole
#: endpoint is dropped, so scheme, host, path, token and query all go together.
SECRET_FRAGMENTS = (
    THIRD_PARTY_EMAIL,
    "subscriber.pii",
    "external.example",
    THIRD_PARTY_WEBHOOK,
    "TOKEN12345",
    "subscriber.example",
    "intake",
)


# --- Helpers ---------------------------------------------------------------------
async def _subscribe(client, endpoint: str, channel: str | None = None) -> None:
    body = {"endpoint": endpoint}
    if channel is not None:
        body["channel"] = channel
    resp = await client.post(SUBSCRIBE_URL, json=body)
    assert resp.status_code == 201, resp.text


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


async def _subscriber_id(endpoint: str) -> int:
    async with AsyncSessionLocal() as db:
        sub = await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )
        assert sub is not None, endpoint
        return sub.id


async def _stored_endpoint(endpoint: str) -> str | None:
    """The endpoint as it sits in the DB row, independent of any read path."""
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(StatusSubscriber.endpoint).where(
                StatusSubscriber.endpoint == endpoint
            )
        )


async def _delete_audit_rows() -> list[dict]:
    """Persisted ``status_subscriber.delete`` rows as plain dicts.

    Reads ``metadata_json`` — ``AuditLog.metadata`` is SQLAlchemy's
    declarative MetaData registry, not the row's JSON column.
    """
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog)
                .where(AuditLog.action == DELETE_ACTION)
                .order_by(AuditLog.id)
            )
        ).all()
        return [
            {
                "action": row.action,
                "actor_user_id": row.actor_user_id,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "metadata_json": row.metadata_json,
                "ip_address": row.ip_address,
            }
            for row in rows
        ]


def _assert_no_endpoint(payload) -> None:
    """No third-party endpoint fragment anywhere in a serialized payload."""
    text = payload if isinstance(payload, str) else json.dumps(payload)
    for fragment in SECRET_FRAGMENTS:
        assert fragment not in text, f"{fragment!r} leaked in {text}"


# --- The issue's reproduction: a write-scoped key reads back its own delete ------
async def test_write_scoped_key_cannot_read_back_deleted_webhook_endpoint(
    auth_client,
):
    """The issue's exact chain: mint a ``write``-scoped key, subscribe a
    webhook endpoint through the public flow, DELETE it with that key, then
    read the audit log with the same key — the endpoint must not come back.

    The key passes the audit gate because ``list_audit_logs`` uses
    ``require_role("owner", "admin")`` — the same call that defines
    ``WriterRole`` — and a write-scoped key gets a synthetic ``admin``
    membership. The #97 mask on the subscriber list is the contrast that makes
    the audit row the *only* remaining path, so it is asserted here too.
    """
    created = await _create_key(auth_client, "Key 272 write", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        await _subscribe(keyed, THIRD_PARTY_WEBHOOK, channel="webhook")
        sub_id = await _subscriber_id(THIRD_PARTY_WEBHOOK)
        # A survivor keeps the list non-empty, so the #97 mask below is asserted
        # against a real row rather than an empty response.
        await _subscribe(keyed, SURVIVOR_WEBHOOK, channel="webhook")

        deleted = await keyed.delete(f"{SUBSCRIBERS}/{sub_id}")
        assert deleted.status_code == 204, deleted.text

        # #97 baseline: the member-facing read masks the endpoint...
        listed = await keyed.get(SUBSCRIBERS)
        assert listed.status_code == 200, listed.text
        list_rows = listed.json()
        assert len(list_rows) == 1, list_rows
        assert list_rows[0]["endpoint"] == MASK, list_rows
        _assert_no_endpoint(listed.text)

        # ...so the audit log is the second read path the issue names. It must
        # expose nothing either.
        audit = await keyed.get(AUDIT_LOGS, params={"action": DELETE_ACTION})
        assert audit.status_code == 200, audit.text
        rows = audit.json()["items"]
        assert len(rows) == 1, rows
        assert rows[0]["resource_id"] == str(sub_id)
        _assert_no_endpoint(audit.text)
        assert "endpoint" not in (rows[0]["metadata"] or {})


async def test_write_scoped_key_cannot_read_back_deleted_email_endpoint(
    auth_client,
):
    """Same chain for the email channel: the issue states 'the address is
    stored identically', and an email subscriber's endpoint is the #97-protected
    PII. Issue #98 leaves a brand-new email subscription pending, which is
    irrelevant here — the delete path does not gate on ``is_active``."""
    created = await _create_key(auth_client, "Key 272 email", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        await _subscribe(keyed, THIRD_PARTY_EMAIL)
        sub_id = await _subscriber_id(THIRD_PARTY_EMAIL)

        deleted = await keyed.delete(f"{SUBSCRIBERS}/{sub_id}")
        assert deleted.status_code == 204, deleted.text

        audit = await keyed.get(AUDIT_LOGS, params={"action": DELETE_ACTION})
        assert audit.status_code == 200, audit.text
        _assert_no_endpoint(audit.text)
        rows = audit.json()["items"]
        assert len(rows) == 1, rows
        assert "endpoint" not in (rows[0]["metadata"] or {})


# --- The exclusion is write-side, so it holds for human readers too --------------
async def test_human_owner_delete_audit_also_excludes_endpoint(auth_client):
    """A read-side mask would satisfy the API-key cases above and still leak to
    every human owner/admin who can read ``GET /audit-logs``. The fix is a
    write-side field exclusion, so the stored row itself is clean for *all*
    readers — asserted against the persisted ``metadata_json``, not a response.
    """
    await _subscribe(auth_client, THIRD_PARTY_WEBHOOK, channel="webhook")
    await _subscribe(auth_client, THIRD_PARTY_EMAIL)
    webhook_id = await _subscriber_id(THIRD_PARTY_WEBHOOK)
    email_id = await _subscriber_id(THIRD_PARTY_EMAIL)

    for sub_id in (webhook_id, email_id):
        resp = await auth_client.delete(f"{SUBSCRIBERS}/{sub_id}")
        assert resp.status_code == 204, resp.text

    rows = await _delete_audit_rows()
    assert len(rows) == 2, rows
    for row in rows:
        _assert_no_endpoint(row["metadata_json"] or "")


# --- An audit row must stay an audit row ------------------------------------------
async def test_delete_audit_row_keeps_channel_and_attribution(auth_client):
    """Guards the over-broad "fix": dropping the whole metadata dict, or the
    audit row, would also pass a bare 'endpoint is absent' assertion while
    silently destroying the trail incident response relies on. ``channel`` is
    kept (a category, not a value — the routing-rule precedent keeps
    ``target_channel`` for the same reason) and the row stays attributable
    through ``resource_id`` and ``actor_user_id`` — the non-reversible
    identifier the issue asks for.
    """
    await _subscribe(auth_client, THIRD_PARTY_WEBHOOK, channel="webhook")
    sub_id = await _subscriber_id(THIRD_PARTY_WEBHOOK)

    resp = await auth_client.delete(f"{SUBSCRIBERS}/{sub_id}")
    assert resp.status_code == 204, resp.text

    rows = await _delete_audit_rows()
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["action"] == DELETE_ACTION
    assert row["resource_type"] == "status_subscriber"
    # The subscriber id — the non-reversible identifier — is still on the row.
    assert row["resource_id"] == str(sub_id)
    # Human-writer deletes keep their actor attribution.
    assert row["actor_user_id"] is not None

    metadata = json.loads(row["metadata_json"]) if row["metadata_json"] else {}
    assert metadata == {"channel": "webhook"}, metadata
    _assert_no_endpoint(row["metadata_json"] or "")


async def test_email_channel_value_is_still_recorded(auth_client):
    """The sibling of the test above: ``channel`` must survive for the email
    channel too, so the fix cannot be read as "drop metadata entirely"."""
    await _subscribe(auth_client, THIRD_PARTY_EMAIL)
    sub_id = await _subscriber_id(THIRD_PARTY_EMAIL)

    assert (await auth_client.delete(f"{SUBSCRIBERS}/{sub_id}")).status_code == 204

    rows = await _delete_audit_rows()
    assert len(rows) == 1, rows
    metadata = json.loads(rows[0]["metadata_json"]) if rows[0]["metadata_json"] else {}
    assert metadata == {"channel": "email"}, metadata


# --- Every entry point into the audit read path ------------------------------------
async def test_unfiltered_and_resource_type_audit_reads_expose_no_endpoint(
    auth_client,
):
    """The issue's repro reads ``GET /audit-logs``; the endpoint also accepts
    ``resource_type`` and returns the whole org trail unfiltered. A leak that
    survives only because a test used the narrowest filter is not fixed, so all
    three read shapes are checked, plus every other column of the row (an
    endpoint must not have migrated into ``ip_address`` or ``resource_id``).
    """
    await _subscribe(auth_client, THIRD_PARTY_WEBHOOK, channel="webhook")
    await _subscribe(auth_client, THIRD_PARTY_EMAIL)
    for endpoint in (THIRD_PARTY_WEBHOOK, THIRD_PARTY_EMAIL):
        sub_id = await _subscriber_id(endpoint)
        assert (
            await auth_client.delete(f"{SUBSCRIBERS}/{sub_id}")
        ).status_code == 204

    for params in (
        {},
        {"resource_type": "status_subscriber"},
        {"action": DELETE_ACTION, "resource_type": "status_subscriber"},
        {"limit": 200, "offset": 0},
    ):
        resp = await auth_client.get(AUDIT_LOGS, params=params)
        assert resp.status_code == 200, resp.text
        _assert_no_endpoint(resp.text)

    # And the persisted rows carry no endpoint in ANY column.
    for row in await _delete_audit_rows():
        _assert_no_endpoint(json.dumps(row, default=str))


# --- Invariants the fix must not regress -------------------------------------------
async def test_delete_still_removes_the_row_and_leaves_others_intact(auth_client):
    """The exclusion must be a pure write-side omission. It must not null or
    mask the ORM row on the way out — the exact trap the #97 docstring warns
    about ("writing it back would dirty the live instance") — and it must not
    disturb deletion or any other subscriber's stored endpoint.
    """
    await _subscribe(auth_client, THIRD_PARTY_WEBHOOK, channel="webhook")
    await _subscribe(auth_client, THIRD_PARTY_EMAIL)
    victim_id = await _subscriber_id(THIRD_PARTY_WEBHOOK)

    assert (
        await auth_client.delete(f"{SUBSCRIBERS}/{victim_id}")
    ).status_code == 204

    # The deleted row is gone...
    async with AsyncSessionLocal() as db:
        assert (
            await db.scalar(
                select(StatusSubscriber).where(StatusSubscriber.id == victim_id)
            )
        ) is None
    # ...and the survivor's endpoint is still the real value in the DB, not a
    # mask written back by the delete path.
    assert await _stored_endpoint(THIRD_PARTY_EMAIL) == THIRD_PARTY_EMAIL

    listed = (await auth_client.get(SUBSCRIBERS)).json()
    assert [row["id"] for row in listed] == [await _subscriber_id(THIRD_PARTY_EMAIL)]
    # The owner still sees the full endpoint on the surviving row (#97).
    assert listed[0]["endpoint"] == THIRD_PARTY_EMAIL


async def test_repeat_deletes_of_the_same_id_do_not_leak_or_double_audit(
    auth_client,
):
    """A second DELETE for an already-deleted id is a 404 from
    ``_get_org_subscriber`` and must not write another audit row — otherwise
    the exclusion could be bypassed by re-deleting, and the trail would carry
    duplicate rows for one subscriber.
    """
    await _subscribe(auth_client, THIRD_PARTY_WEBHOOK, channel="webhook")
    sub_id = await _subscriber_id(THIRD_PARTY_WEBHOOK)

    assert (
        await auth_client.delete(f"{SUBSCRIBERS}/{sub_id}")
    ).status_code == 204
    second = await auth_client.delete(f"{SUBSCRIBERS}/{sub_id}")
    assert second.status_code == 404, second.text

    rows = await _delete_audit_rows()
    assert len(rows) == 1, rows
    _assert_no_endpoint(rows[0]["metadata_json"] or "")


async def test_audit_read_stays_owner_admin_gated(auth_client):
    """Context the fix must not weaken: the audit listing stays
    ``require_role("owner", "admin")``-gated. A read-only member gets 403 —
    the exclusion narrows what an authorized reader can see, it does not open
    the endpoint to more readers.
    """
    await _subscribe(auth_client, THIRD_PARTY_WEBHOOK, channel="webhook")
    sub_id = await _subscriber_id(THIRD_PARTY_WEBHOOK)
    assert (
        await auth_client.delete(f"{SUBSCRIBERS}/{sub_id}")
    ).status_code == 204

    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "reader272@test.io", "role": "member"}
    )
    assert invite.status_code == 201, invite.text
    member = AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    )
    accept = await member.post(
        "/api/v1/auth/accept-invite",
        json={"token": invite.json()["token"], "password": "readerpass1", "name": "R"},
    )
    assert accept.status_code == 200, accept.text
    member.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"

    resp = await member.get(AUDIT_LOGS)
    assert resp.status_code == 403, resp.text
    _assert_no_endpoint(resp.text)
