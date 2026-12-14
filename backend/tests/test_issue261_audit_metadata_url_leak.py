"""Issue #261: webhook/remediation capability URLs must not enter audit metadata.

Issue scope (verbatim): "``webhook.create`` and ``webhook.delete`` store the
**raw webhook URL** in the audit row's ``metadata``, and ``GET /api/v1/audit-logs``
is gated by **role only**. A write-scoped API key receives a synthetic
``role="admin"`` membership, so it passes that gate and reads the URL
verbatim — through a path that bypasses the redaction #124 (PR #260) just
installed on the webhook endpoints themselves."

The orchestrator's enumeration comment completed the site list to THREE —
the issue body names only the two ``webhooks.py`` sites:

* ``webhooks.py`` — ``webhook.create``  (metadata ``{"url": ..., "events": ...}``)
* ``webhooks.py`` — ``webhook.delete``  (metadata ``{"url": ...}``)
* ``remediation.py`` — ``remediation.create`` (metadata ``{"name": ..., "url": ...}``)

The third site shares every link of the chain: same sink (``record_audit``),
same unmasked reader (``_read`` returns stored JSON verbatim), same sole gate
(``require_role("owner", "admin")`` — the *same call* that defines
``WriterRole``), and the secret class is established in-repo by #234:
``_action_read``'s docstring records that a remediation ``url`` "is itself a
capability secret" gated by the same flag as the headers. A fix covering only
the body's two sites is a partial fix; every case below covers all three.

The access chain was re-verified at the tip rather than inherited:

* ``deps.py`` — a ``write``-scoped API key resolves to
  ``Membership(role="admin" if "write" in scopes else "member")``.
* ``audit.py`` — ``list_audit_logs`` is gated by
  ``require_role("owner", "admin")``, literally ``WriterRole``; it never
  consults ``is_api_key_principal`` or ``can_reveal_credentials``.
* ``GET /audit-logs`` is a safe method, so the write-scope requirement
  guarding unsafe methods does not apply — but ``write`` is exactly what
  makes the synthetic role ``admin``, and exactly the principal #124/#234
  deny the URL to.

So the fix is **write-side** — the secret is simply never written to the
audit row — following the repo's own precedent:
``routing_rules._audit_metadata`` drops ``target_config`` ("it holds webhook
URLs and email addresses"), and #272/#361 dropped the subscriber ``endpoint``
the same way. No read-side mask (the cleartext would stay persisted and the
leak would survive for human owner/admin readers), no gate widening.

What stays, and why: ``events`` / ``name`` are non-sensitive context — the
``AuditLog`` model's own documented contract says ``metadata_json`` "holds a
small JSON object with non-sensitive context (names, changed fields)". The
non-reversible identifier is already on the row as ``resource_id``, alongside
``actor_user_id``. The create-path **response** carve-outs (``#124``/``#234``
"capture moment": the caller that just set the URL still gets it back) are
deliberately untouched and asserted below.

Historical rows: audit rows written before this fix still contain the
cleartext URL. Scrubbing them is a destructive data migration on an
append-only trail — the same ruling #272/#361 recorded ("if a scrub is
wanted it should be its own PR with a backup/dry-run story"). Noted here so
it is a recorded decision rather than an oversight.
"""
import json

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.core.redact import REDACTED_VALUE
from app.main import app
from app.models import AuditLog

WEBHOOKS = "/api/v1/webhooks"
REMEDIATION = "/api/v1/remediation-actions"
AUDIT_LOGS = "/api/v1/audit-logs"

CREATE_WEBHOOK_ACTION = "webhook.create"
DELETE_WEBHOOK_ACTION = "webhook.delete"
CREATE_ACTION_ACTION = "remediation.create"

#: Stand-in the backend substitutes for a masked value (#97/#124/#234).
MASK = REDACTED_VALUE

#: The capability-secret URLs. A webhook URL embeds a token in its path
#: (the issue's own repro shape, ``https://hooks.example/x/TOKEN``); a
#: remediation action URL does the same (#234's threat model). Distinct
#: tokens per site so a leak is attributable to its writer.
WEBHOOK_URL = "https://hooks.example.com/x/TOKEN261SECRET"
WEBHOOK_NAME = "Hook 261"
WEBHOOK_EVENTS = ["incident.opened", "webhook.test"]

ACTION_URL = "https://actions.example.com/fire/ACTIONTOKEN261"
ACTION_NAME = "Restart hook 261"

#: Fragments that must never appear anywhere in an audit response or stored
#: row — the whole URL is dropped, so scheme, host, path and token go together.
WEBHOOK_FRAGMENTS = (
    WEBHOOK_URL,
    "TOKEN261SECRET",
    "hooks.example.com",
    "x/TOKEN261SECRET",
)
ACTION_FRAGMENTS = (
    ACTION_URL,
    "ACTIONTOKEN261",
    "actions.example.com",
    "fire/ACTIONTOKEN261",
)


# --- Helpers ---------------------------------------------------------------------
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


async def _create_webhook(client, url: str = WEBHOOK_URL, **overrides) -> dict:
    payload = {"url": url, "name": WEBHOOK_NAME, "events": WEBHOOK_EVENTS}
    payload.update(overrides)
    resp = await client.post(WEBHOOKS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_action(client, url: str = ACTION_URL, **overrides) -> dict:
    payload = {"name": ACTION_NAME, "url": url}
    payload.update(overrides)
    resp = await client.post(REMEDIATION, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _audit_rows(*actions: str) -> list[dict]:
    """Persisted audit rows for the given actions as plain dicts.

    Reads ``metadata_json`` — ``AuditLog.metadata`` is SQLAlchemy's
    declarative MetaData registry, not the row's JSON column.
    """
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog)
                .where(AuditLog.action.in_(actions))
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


def _assert_no_fragments(payload, fragments) -> None:
    """No secret fragment anywhere in a serialized payload (response text or
    a stored row's every column)."""
    text = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    for fragment in fragments:
        assert fragment not in text, f"{fragment!r} leaked in {text}"


async def _read_audit(keyed_client, action: str) -> list[dict]:
    resp = await keyed_client.get(AUDIT_LOGS, params={"action": action})
    assert resp.status_code == 200, resp.text
    return resp.json()["items"]


# --- The issue's reproduction, per site --------------------------------------------
async def test_write_scoped_key_cannot_read_back_created_webhook_url(
    auth_client,
):
    """The issue's exact chain for ``webhook.create``: a human owner/admin
    creates a webhook whose URL embeds a capability token, then a
    ``write``-scoped key reads ``GET /api/v1/audit-logs`` — the URL must not
    come back, while ``GET /webhooks`` with the same key is masked (#124).

    The key passes the audit gate because ``list_audit_logs`` uses
    ``require_role("owner", "admin")`` — the same call that defines
    ``WriterRole`` — and a write-scoped key gets a synthetic ``admin``
    membership.
    """
    hook = await _create_webhook(auth_client)
    created = await _create_key(auth_client, "Key 261 create", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        # #124 baseline: the webhook list masks the URL for this principal...
        listed = await keyed.get(WEBHOOKS)
        assert listed.status_code == 200, listed.text
        assert listed.json()[0]["url"] == MASK, listed.text
        # ...so the audit row is the second read path the issue names.
        rows = await _read_audit(keyed, CREATE_WEBHOOK_ACTION)
        assert len(rows) == 1, rows
        assert rows[0]["resource_id"] == str(hook["id"])
        _assert_no_fragments(listed.text, WEBHOOK_FRAGMENTS)
        resp = await keyed.get(AUDIT_LOGS, params={"action": CREATE_WEBHOOK_ACTION})
        _assert_no_fragments(resp.text, WEBHOOK_FRAGMENTS)
        assert "url" not in (rows[0]["metadata"] or {})
        # The non-secret context survives: events is a category list.
        assert rows[0]["metadata"] == {"events": WEBHOOK_EVENTS}, rows[0]


async def test_write_scoped_key_cannot_read_back_deleted_webhook_url(auth_client):
    """Same chain for ``webhook.delete``: the key can delete the webhook
    itself (``WriterRole``, no human gate) and then read the delete row's
    metadata back out of the trail."""
    hook = await _create_webhook(auth_client)
    created = await _create_key(auth_client, "Key 261 delete", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        deleted = await keyed.delete(f"{WEBHOOKS}/{hook['id']}")
        assert deleted.status_code == 204, deleted.text

        rows = await _read_audit(keyed, DELETE_WEBHOOK_ACTION)
        assert len(rows) == 1, rows
        assert rows[0]["resource_id"] == str(hook["id"])
        resp = await keyed.get(AUDIT_LOGS, params={"action": DELETE_WEBHOOK_ACTION})
        _assert_no_fragments(resp.text, WEBHOOK_FRAGMENTS)
        assert "url" not in (rows[0]["metadata"] or {})
        # ``name`` is non-sensitive context (the AuditLog contract: "names,
        # changed fields") and matches the module's own convention for
        # webhook rows that carry no URL (``webhook.secret.reveal``).
        assert rows[0]["metadata"] == {"name": WEBHOOK_NAME}, rows[0]


async def test_write_scoped_key_cannot_read_back_created_remediation_action_url(
    auth_client,
):
    """The third site the orchestrator's enumeration added: ``remediation.create``
    stores ``{"name": ..., "url": ...}``. The action URL is a capability
    secret by the repo's own #234 ruling (``_action_read``'s docstring), its
    read path masks it for API keys of either scope, and the audit row is the
    second read path around that mask."""
    action = await _create_action(auth_client)
    created = await _create_key(auth_client, "Key 261 remediation", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        # #234 baseline: the action list masks the URL for this principal...
        listed = await keyed.get(REMEDIATION)
        assert listed.status_code == 200, listed.text
        assert listed.json()[0]["url"] == MASK, listed.text
        # ...so the audit row must expose nothing either.
        rows = await _read_audit(keyed, CREATE_ACTION_ACTION)
        assert len(rows) == 1, rows
        assert rows[0]["resource_id"] == str(action["id"])
        resp = await keyed.get(AUDIT_LOGS, params={"action": CREATE_ACTION_ACTION})
        _assert_no_fragments(resp.text, ACTION_FRAGMENTS)
        _assert_no_fragments(listed.text, ACTION_FRAGMENTS)
        assert "url" not in (rows[0]["metadata"] or {})
        assert rows[0]["metadata"] == {"name": ACTION_NAME}, rows[0]


# --- The exclusion is write-side, so it holds for human readers too ----------------
async def test_stored_rows_are_clean_for_human_writer_audit(auth_client):
    """A read-side mask would satisfy the API-key cases and still leak to
    every human owner/admin reader. The fix is a write-side field exclusion,
    so the stored rows themselves are clean for *all* readers — asserted
    against the persisted ``metadata_json`` and every other column, not a
    response."""
    hook = await _create_webhook(auth_client)
    action = await _create_action(auth_client)
    assert (await auth_client.delete(f"{WEBHOOKS}/{hook['id']}")).status_code == 204
    assert (
        await auth_client.delete(f"{REMEDIATION}/{action['id']}")
    ).status_code == 204

    rows = await _audit_rows(
        CREATE_WEBHOOK_ACTION, DELETE_WEBHOOK_ACTION, CREATE_ACTION_ACTION
    )
    # create + delete for the webhook, create (+ delete, already clean) for
    # the action: the three defect sites' rows all carry no fragment.
    by_action = {row["action"]: row for row in rows}
    assert CREATE_WEBHOOK_ACTION in by_action
    assert DELETE_WEBHOOK_ACTION in by_action
    assert CREATE_ACTION_ACTION in by_action
    _assert_no_fragments(
        json.dumps([by_action[CREATE_WEBHOOK_ACTION], by_action[DELETE_WEBHOOK_ACTION]]),
        WEBHOOK_FRAGMENTS,
    )
    _assert_no_fragments(json.dumps(by_action[CREATE_ACTION_ACTION]), ACTION_FRAGMENTS)


# --- An audit row must stay an audit row -------------------------------------------
async def test_audit_rows_stay_attributable_with_nonsecret_context(auth_client):
    """Guards the over-broad "fix": dropping the whole metadata dict, or the
    audit row, would also pass a bare 'url is absent' assertion while
    silently destroying the trail. Each row keeps ``resource_id`` +
    ``actor_user_id`` and its non-sensitive context; ``url`` is the only key
    that goes."""
    hook = await _create_webhook(auth_client)
    action = await _create_action(auth_client)
    assert (await auth_client.delete(f"{WEBHOOKS}/{hook['id']}")).status_code == 204

    rows = await _audit_rows(
        CREATE_WEBHOOK_ACTION, DELETE_WEBHOOK_ACTION, CREATE_ACTION_ACTION
    )
    by_action = {row["action"]: row for row in rows}

    create_row = by_action[CREATE_WEBHOOK_ACTION]
    assert create_row["resource_type"] == "webhook"
    assert create_row["resource_id"] == str(hook["id"])
    assert create_row["actor_user_id"] is not None
    assert json.loads(create_row["metadata_json"]) == {"events": WEBHOOK_EVENTS}

    delete_row = by_action[DELETE_WEBHOOK_ACTION]
    assert delete_row["resource_type"] == "webhook"
    assert delete_row["resource_id"] == str(hook["id"])
    assert delete_row["actor_user_id"] is not None
    assert json.loads(delete_row["metadata_json"]) == {"name": WEBHOOK_NAME}

    action_row = by_action[CREATE_ACTION_ACTION]
    assert action_row["resource_type"] == "remediation_action"
    assert action_row["resource_id"] == str(action["id"])
    assert action_row["actor_user_id"] is not None
    assert json.loads(action_row["metadata_json"]) == {"name": ACTION_NAME}


# --- Every entry point into the audit read path -------------------------------------
async def test_all_audit_read_shapes_expose_no_url(auth_client):
    """The issue's repro reads ``GET /audit-logs``; the endpoint also accepts
    ``resource_type`` and returns the whole org trail unfiltered. A leak that
    survives only because a test used the narrowest filter is not fixed, so
    every read shape is checked for both secret URLs, plus every column of
    the persisted rows (a URL must not have migrated into ``ip_address`` or
    ``resource_id``)."""
    hook = await _create_webhook(auth_client)
    # Created (not just referenced) so the remediation_action filter below
    # reads a real row instead of an empty list — otherwise the fragment
    # check for that read shape would be vacuous.
    await _create_action(auth_client)
    assert (await auth_client.delete(f"{WEBHOOKS}/{hook['id']}")).status_code == 204

    for params in (
        {"limit": 200, "offset": 0},
        {"resource_type": "webhook"},
        {"resource_type": "remediation_action"},
        {"action": CREATE_WEBHOOK_ACTION},
        {"action": DELETE_WEBHOOK_ACTION},
        {"action": CREATE_ACTION_ACTION},
    ):
        resp = await auth_client.get(AUDIT_LOGS, params=params)
        assert resp.status_code == 200, resp.text
        _assert_no_fragments(resp.text, WEBHOOK_FRAGMENTS)
        _assert_no_fragments(resp.text, ACTION_FRAGMENTS)

    for row in await _audit_rows(
        CREATE_WEBHOOK_ACTION, DELETE_WEBHOOK_ACTION, CREATE_ACTION_ACTION
    ):
        _assert_no_fragments(json.dumps(row), WEBHOOK_FRAGMENTS)
        _assert_no_fragments(json.dumps(row), ACTION_FRAGMENTS)


# --- Invariants the fix must not regress ---------------------------------------------
async def test_capture_moment_responses_still_return_full_url(auth_client):
    """The fix removes the *durable* audit copy only. The create-path
    responses deliberately echo the full URL to the caller that just set it
    (#124 webhook / #234 "capture moment" carve-outs) — that must not change,
    and the member-facing masks that make the audit row the *second* path
    must stay in place."""
    hook = await _create_webhook(auth_client)
    assert hook["url"] == WEBHOOK_URL, hook
    action = await _create_action(auth_client)
    assert action["url"] == ACTION_URL, action

    created = await _create_key(auth_client, "Key 261 invariants", ["read", "write"])
    async with _keyed_client(created["key"]) as keyed:
        # Both list reads stay masked for the API-key principal (#124/#234).
        assert (await keyed.get(WEBHOOKS)).json()[0]["url"] == MASK
        assert (await keyed.get(REMEDIATION)).json()[0]["url"] == MASK


async def test_audit_read_stays_owner_admin_gated(auth_client):
    """Context the fix must not weaken: the audit listing stays
    ``require_role("owner", "admin")``-gated. A read-only member gets 403 —
    the exclusion narrows what an authorized reader can see, it does not
    open the endpoint to more readers."""
    await _create_webhook(auth_client)

    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "reader261@test.io", "role": "member"}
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
    _assert_no_fragments(resp.text, WEBHOOK_FRAGMENTS)
