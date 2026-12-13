"""Issue #182: standing-credential retrieval paths must leave an audit trail.

``GET /webhooks/{id}/secret`` and repeat ``POST
/oncall/schedules/{id}/calendar-token`` mint-or-return calls both hand a
live credential back to an owner/admin caller. Before the fix neither path
audited every retrieval: the secret reveal wrote no audit row at all (and
took no actor dependency), and the calendar token audited only the first
mint — every later call returned the same bearer token with just a commit.
Incident response after a suspected leak therefore could not establish
whether, when, or by whom these credentials were retrieved.

Covers: exactly one audit row per secret reveal / per mint-or-return call,
actor attribution and resource ids on every row, the new actions survive
the owner/admin audit listing filter, and the credential-value invariant —
the signing secret / feed token never lands in any audit row.
"""
import json

from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import AuditLog, User

# The conftest ``auth_client`` fixture registers this owner.
OWNER_EMAIL = "owner@test.io"


# --- Helpers ---------------------------------------------------------------------


async def _audit_rows(*, action: str | None = None, resource_type: str | None = None):
    """Audit rows as plain dicts (oldest first), optionally filtered.

    Reads ``metadata_json`` — ``AuditLog.metadata`` is SQLAlchemy's
    declarative MetaData registry, not the row's JSON column.
    """
    async with AsyncSessionLocal() as db:
        stmt = select(AuditLog)
        if action is not None:
            stmt = stmt.where(AuditLog.action == action)
        if resource_type is not None:
            stmt = stmt.where(AuditLog.resource_type == resource_type)
        rows = (await db.scalars(stmt.order_by(AuditLog.id))).all()
        return [
            {
                "action": row.action,
                "actor_user_id": row.actor_user_id,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "metadata_json": row.metadata_json,
            }
            for row in rows
        ]


async def _owner_id() -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == OWNER_EMAIL))


# --- Webhook signing-secret reveal -------------------------------------------------


async def test_webhook_secret_reveal_audits_every_call_without_leaking(auth_client):
    created = await auth_client.post(
        "/api/v1/webhooks",
        json={"url": "https://hooks.example.com/182", "name": "reveal-audit"},
    )
    assert created.status_code == 201, created.text
    hook_id = created.json()["id"]

    first = await auth_client.get(f"/api/v1/webhooks/{hook_id}/secret")
    assert first.status_code == 200, first.text
    secret = first.json()["secret"]
    assert secret

    # The credential is stable across reveals — every one is a disclosure.
    second = await auth_client.get(f"/api/v1/webhooks/{hook_id}/secret")
    assert second.status_code == 200, second.text
    assert second.json()["secret"] == secret

    rows = await _audit_rows(action="webhook.secret.reveal")
    assert len(rows) == 2  # exactly one audit row per reveal
    owner_id = await _owner_id()
    assert owner_id is not None
    for row in rows:
        assert row["actor_user_id"] == owner_id
        assert row["resource_type"] == "webhook"
        assert row["resource_id"] == str(hook_id)
        metadata = json.loads(row["metadata_json"]) if row["metadata_json"] else {}
        assert metadata == {"name": "reveal-audit"}
        # The credential value itself must never be audited.
        assert secret not in (row["metadata_json"] or "")
        assert "secret" not in metadata

    # Whole-table invariant: no audit row anywhere carries the secret.
    for row in await _audit_rows():
        assert secret not in (row["metadata_json"] or "")

    # The new action is filterable through the owner/admin audit listing.
    listed = await auth_client.get(
        "/api/v1/audit-logs", params={"action": "webhook.secret.reveal"}
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 2


# --- Oncall calendar-token mint-or-return -------------------------------------------


async def test_calendar_token_remint_audits_every_call_without_leaking(auth_client):
    created = await auth_client.post(
        "/api/v1/oncall-schedules",
        json={
            "name": "Re-mint audit",
            "rotation_type": "daily",
            "handoff_hour_utc": 9,
            "participants": [
                {"name": "Alice", "email": "alice@test.io"},
                {"name": "Bob", "email": "bob@test.io"},
            ],
        },
    )
    assert created.status_code == 201, created.text
    schedule_id = created.json()["id"]
    token_api = f"/api/v1/oncall/schedules/{schedule_id}/calendar-token"

    first = await auth_client.post(token_api)
    assert first.status_code == 200, first.text
    token = first.json()["token"]
    assert token

    # Mint-or-return stability is kept: later calls hand back the same
    # live bearer token — and must each leave an audit row behind.
    for _ in range(2):
        again = await auth_client.post(token_api)
        assert again.status_code == 200, again.text
        assert again.json()["token"] == token

    rows = await _audit_rows(resource_type="oncall_schedule")
    by_action: dict[str, list[dict]] = {}
    for row in rows:
        by_action.setdefault(row["action"], []).append(row)
    # The schedule create audited once; the first mint kept its existing
    # ``create`` action; each of the two re-returns appended a ``reveal``.
    assert len(by_action.get("oncall.create", [])) == 1
    assert len(by_action.get("oncall.calendar_token.create", [])) == 1
    assert len(by_action.get("oncall.calendar_token.reveal", [])) == 2

    owner_id = await _owner_id()
    assert owner_id is not None
    create_row = by_action["oncall.calendar_token.create"][0]
    for row in by_action["oncall.calendar_token.create"] + by_action[
        "oncall.calendar_token.reveal"
    ]:
        assert row["actor_user_id"] == owner_id
        assert row["resource_type"] == "oncall_schedule"
        assert row["resource_id"] == str(schedule_id)
        # Re-returns mirror the first mint's audit shape (name + id only).
        assert row["metadata_json"] == create_row["metadata_json"]

    # Whole-table invariant: the token is never written to the audit log.
    for row in await _audit_rows():
        assert token not in (row["metadata_json"] or "")
