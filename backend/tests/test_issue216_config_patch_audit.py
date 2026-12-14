"""Issue #216: config PATCH endpoints must write an audit row.

The seven config-resource update handlers — alert channels, webhooks,
synthetic workflows, remediation actions, SLO targets, on-call
schedules and heartbeats — were the only update endpoints missing from
the V3.4 audit trail: in every one of those files the create and delete
siblings call ``record_audit``, but a PATCH that rotates a webhook URL,
replaces a workflow's steps or rewrites a remediation action left no
trace, so incident review could not establish whether, when or by whom
an org's notification/automation configuration changed.

The new ``<resource>.update`` actions follow the ``monitor_groups``
update template — the fact of the change plus non-sensitive identifying
fields — and are registered in ``AUDIT_ACTIONS`` (the backend filter
registry) and in the settings-page filter mirror (frontend).

Credential invariant: ``metadata_json`` is durable and member-listable,
so secret-bearing values never enter it — the webhook URL (#124: a
capability secret) and signing secret (#182), alert-channel configs
(#69), workflow step headers/bodies (#113), remediation headers (#70),
on-call roster identities and the heartbeat ping token (#76). Each
test below patches with a distinctive secret value and asserts the
stored row does not contain it. The audit row is staged on the same
session as the mutation and committed with it, so a rejected update
(the #180 SLO duplicate-name 409) leaves no audit row behind — and the
audit call must never turn a succeeding PATCH into a failure.
"""
import json
from pathlib import Path

import pytest
from sqlalchemy import select

from app.api.v1.audit import AUDIT_ACTIONS
from app.core.database import AsyncSessionLocal
from app.models import AuditLog, Membership, OnCallSchedule, Organization, User

# The conftest ``auth_client`` fixture registers this owner.
OWNER_EMAIL = "owner@test.io"

# The seven actions issue #216 adds, each derived from the existing
# create/delete call sites in the same file.
NEW_ACTIONS = (
    "alert_channel.update",
    "webhook.update",
    "workflow.update",
    "remediation.update",
    "slo.update",
    "oncall.update",
    "heartbeat.update",
)

# The frontend filter mirror on the settings page. A backend-only Docker
# image does not ship the frontend sources, so this check skips there;
# it runs in CI and locally from a full checkout.
_TSX_PATH = (
    Path(__file__).resolve().parents[2]
    / "frontend"
    / "src"
    / "app"
    / "dashboard"
    / "settings"
    / "page.tsx"
)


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
                "org_id": row.org_id,
                "resource_type": row.resource_type,
                "resource_id": row.resource_id,
                "metadata_json": row.metadata_json,
            }
            for row in rows
        ]


async def _owner_id() -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(User.id).where(User.email == OWNER_EMAIL))


async def _org_id() -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(Organization.id)
            .join(Membership, Membership.org_id == Organization.id)
            .join(User, User.id == Membership.user_id)
            .where(User.email == OWNER_EMAIL)
        )


def _meta(row: dict) -> dict:
    """The row's stored metadata as a parsed dict."""
    return json.loads(row["metadata_json"] or "{}")


async def _single_update_row(
    action: str, resource_type: str, resource_id: int
) -> dict:
    """The exactly-one audit row a successful PATCH must have written."""
    rows = await _audit_rows(action=action, resource_type=resource_type)
    assert len(rows) == 1, rows
    row = rows[0]
    assert row["resource_id"] == str(resource_id)
    assert row["actor_user_id"] == await _owner_id()
    assert row["org_id"] == await _org_id()
    return row


async def _create_monitor(auth_client, name: str) -> int:
    resp = await auth_client.post(
        "/api/v1/monitors", json={"name": name, "url": "https://example.com/216"}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


# --- Registry & frontend mirror (parts 2 and 3 of the fix) -------------------------


def test_new_actions_registered_in_audit_actions():
    """``record_audit`` does not validate action names, so an
    unregistered action still writes rows but silently vanishes from the
    audit filter's option list — the registry must know all seven."""
    for action in NEW_ACTIONS:
        assert action in AUDIT_ACTIONS, action


@pytest.mark.skipif(
    not _TSX_PATH.exists(),
    reason="frontend sources not in this checkout (backend-only image)",
)
def test_frontend_filter_mirror_lists_new_actions():
    """The settings-page audit filter mirrors ``AUDIT_ACTIONS``; the
    seven new names must appear there too or they are unselectable in
    the UI."""
    text = _TSX_PATH.read_text(encoding="utf-8")
    block = text.split("const AUDIT_ACTIONS = [", 1)[1].split("] as const;", 1)[0]
    for action in NEW_ACTIONS:
        assert f'"{action}"' in block, action


# --- The seven update handlers -----------------------------------------------------


async def test_alert_channel_update_audits_without_leaking_config(auth_client):
    created = await auth_client.post(
        "/api/v1/alert-channels",
        json={
            "type": "slack",
            "config": {
                "webhook_url": "https://hooks.slack.com/services/T0000/B0000/CREATE216SECRET"
            },
        },
    )
    assert created.status_code == 201, created.text
    channel_id = created.json()["id"]

    rotated = "https://hooks.slack.com/services/T1111/B1111/ROTATE216SECRET"
    patched = await auth_client.patch(
        f"/api/v1/alert-channels/{channel_id}",
        json={"config": {"webhook_url": rotated}, "is_active": False},
    )
    # The audit row must not break the update itself.
    assert patched.status_code == 200, patched.text
    assert patched.json()["is_active"] is False

    row = await _single_update_row("alert_channel.update", "alert_channel", channel_id)
    # Identifying fields only — the rotated webhook URL is a credential
    # (#69) and never enters the durable metadata, old or new.
    assert _meta(row) == {"type": "slack", "changed": ["config", "is_active"]}
    stored = row["metadata_json"] or ""
    assert rotated not in stored
    assert "CREATE216SECRET" not in stored


async def test_webhook_update_audits_without_leaking_url_or_secret(auth_client):
    secret = "whsec_216_CREATE_SIGNING_SECRET"
    created = await auth_client.post(
        "/api/v1/webhooks",
        json={
            "url": "https://hooks.example.com/216/create",
            "secret": secret,
            "name": "wh-create",
        },
    )
    assert created.status_code == 201, created.text
    hook_id = created.json()["id"]

    rotated_url = "https://hooks.example.com/216/rotated?token=URLCAP216SECRET"
    patched = await auth_client.patch(
        f"/api/v1/webhooks/{hook_id}",
        json={"url": rotated_url, "name": "wh-renamed", "is_active": False},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "wh-renamed"
    assert patched.json()["is_active"] is False

    row = await _single_update_row("webhook.update", "webhook", hook_id)
    # #124: the endpoint URL is itself a capability secret, and the
    # signing secret is never audited (#182) — name + changed field
    # names only.
    assert _meta(row) == {"name": "wh-renamed", "changed": ["is_active", "name", "url"]}
    stored = row["metadata_json"] or ""
    assert rotated_url not in stored
    assert "URLCAP216SECRET" not in stored
    # Whole-table invariant: the signing secret never lands in any row.
    for row in await _audit_rows():
        assert secret not in (row["metadata_json"] or "")

    # The new action survives the owner/admin listing filter.
    listed = await auth_client.get(
        "/api/v1/audit-logs", params={"action": "webhook.update"}
    )
    assert listed.status_code == 200, listed.text
    assert listed.json()["total"] == 1


async def test_webhook_update_null_max_attempts_is_not_a_change(auth_client):
    """``WebhookPatchRequest`` deliberately accepts an explicit-null
    ``max_attempts`` ("leave unchanged" — the column is NOT NULL), and the
    handler pops it before applying anything. A no-op null must not be
    recorded as a change: the audit row would then claim a field was
    modified when the stored value is untouched, which is the exact
    inaccuracy this issue is about."""
    created = await auth_client.post(
        "/api/v1/webhooks",
        json={"url": "https://hooks.example.com/216/nullmax", "name": "wh-nullmax"},
    )
    assert created.status_code == 201, created.text
    hook_id = created.json()["id"]
    assert created.json()["max_attempts"] == 5

    patched = await auth_client.patch(
        f"/api/v1/webhooks/{hook_id}", json={"max_attempts": None}
    )
    assert patched.status_code == 200, patched.text
    # The stored value really is unchanged...
    assert patched.json()["max_attempts"] == 5
    # ...so the audit row must not list it as changed.
    row = await _single_update_row("webhook.update", "webhook", hook_id)
    assert _meta(row) == {"name": "wh-nullmax", "changed": []}


async def test_workflow_update_audits_without_leaking_step_credentials(auth_client):
    created = await auth_client.post(
        "/api/v1/workflows",
        json={
            "name": "wf-create",
            "interval_seconds": 300,
            "steps": [
                {
                    "name": "login",
                    "method": "POST",
                    "url": "https://api.example.com/216/login",
                    "headers": {"Authorization": "Bearer WFHDR216CREATE"},
                    "body": '{"password": "WFBODY216CREATE"}',
                }
            ],
        },
    )
    assert created.status_code == 201, created.text
    workflow_id = created.json()["id"]

    patched = await auth_client.patch(
        f"/api/v1/workflows/{workflow_id}",
        json={
            "name": "wf-renamed",
            "steps": [
                {
                    "name": "login",
                    "method": "POST",
                    "url": "https://api.example.com/216/login",
                    "headers": {"Authorization": "Bearer WFHDR216ROTATE"},
                    "body": '{"password": "WFBODY216ROTATE"}',
                }
            ],
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "wf-renamed"

    row = await _single_update_row("workflow.update", "workflow", workflow_id)
    # #113: step headers/bodies carry the credentials for the API under
    # test — the workflow name + changed field names only.
    assert _meta(row) == {"name": "wf-renamed", "changed": ["name", "steps"]}
    stored = row["metadata_json"] or ""
    assert "WFHDR216ROTATE" not in stored
    assert "WFBODY216ROTATE" not in stored
    for row in await _audit_rows():
        assert "WFHDR216CREATE" not in (row["metadata_json"] or "")


async def test_remediation_update_audits_without_leaking_headers(auth_client):
    created = await auth_client.post(
        "/api/v1/remediation-actions",
        json={
            "name": "rem-create",
            "url": "https://ops.example.com/216/hook",
            "method": "POST",
            "headers": {"Authorization": "Bearer REMHDR216CREATE"},
        },
    )
    assert created.status_code == 201, created.text
    action_id = created.json()["id"]

    patched = await auth_client.patch(
        f"/api/v1/remediation-actions/{action_id}",
        json={
            "name": "rem-renamed",
            "headers": {"Authorization": "Bearer REMHDR216ROTATE"},
            "cooldown_seconds": 120,
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "rem-renamed"

    row = await _single_update_row(
        "remediation.update", "remediation_action", action_id
    )
    # #70: headers routinely carry the target's Authorization token —
    # the action name + changed field names only.
    assert _meta(row) == {
        "name": "rem-renamed",
        "changed": ["cooldown_seconds", "headers", "name"],
    }
    stored = row["metadata_json"] or ""
    assert "REMHDR216ROTATE" not in stored
    for row in await _audit_rows():
        assert "REMHDR216CREATE" not in (row["metadata_json"] or "")


async def test_slo_update_audits(auth_client):
    monitor_id = await _create_monitor(auth_client, "slo-monitor-216")
    created = await auth_client.post(
        "/api/v1/slos",
        json={
            "name": "slo-create",
            "monitor_id": monitor_id,
            "target_pct": 99.5,
            "window_days": 30,
            "burn_rate_threshold": 2.0,
        },
    )
    assert created.status_code == 201, created.text
    slo_id = created.json()["id"]

    patched = await auth_client.patch(
        f"/api/v1/slos/{slo_id}", json={"name": "slo-renamed", "target_pct": 99.9}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "slo-renamed"

    row = await _single_update_row("slo.update", "slo", slo_id)
    assert _meta(row) == {"name": "slo-renamed", "changed": ["name", "target_pct"]}


async def test_slo_update_rejected_by_name_conflict_writes_no_audit_row(auth_client):
    """The audit row is staged on the mutation's session and committed
    with it — a 409 from the #180 duplicate-name probe must leave no
    audit row behind."""
    monitor_id = await _create_monitor(auth_client, "slo-monitor-216b")
    first_id = None
    for name in ("slo-first", "slo-taken"):
        resp = await auth_client.post(
            "/api/v1/slos",
            json={"name": name, "monitor_id": monitor_id, "target_pct": 99.5},
        )
        assert resp.status_code == 201, resp.text
        if name == "slo-first":
            first_id = resp.json()["id"]

    patched = await auth_client.patch(f"/api/v1/slos/{first_id}", json={"name": "slo-taken"})
    assert patched.status_code == 409, patched.text
    assert await _audit_rows(action="slo.update") == []


async def test_oncall_update_audits_without_leaking_roster(auth_client):
    created = await auth_client.post(
        "/api/v1/oncall-schedules",
        json={
            "name": "rot-create",
            "rotation_type": "weekly",
            "participants": [{"name": "Ann", "email": "ann@216.example"}],
        },
    )
    assert created.status_code == 201, created.text
    schedule_id = created.json()["id"]

    patched = await auth_client.patch(
        f"/api/v1/oncall-schedules/{schedule_id}",
        json={
            "name": "rot-renamed",
            "participants": [
                {"name": "Bob", "email": "bob@216.example"},
                {"name": "Cid", "email": "cid@216.example"},
            ],
        },
    )
    assert patched.status_code == 200, patched.text
    # The roster replacement itself took effect (read straight from the
    # row — the endpoint returns the bare ORM model).
    async with AsyncSessionLocal() as db:
        stored = await db.get(OnCallSchedule, schedule_id)
        assert stored is not None
        assert stored.name == "rot-renamed"
        assert len(stored.participants) == 2

    row = await _single_update_row("oncall.update", "oncall_schedule", schedule_id)
    # Roster SIZE only (create's convention) — participant names and
    # emails stay out of the durable metadata.
    assert _meta(row) == {
        "name": "rot-renamed",
        "participants": 2,
        "changed": ["name", "participants"],
    }
    for email in ("ann@216.example", "bob@216.example", "cid@216.example"):
        assert email not in (row["metadata_json"] or "")


async def test_heartbeat_update_audits_without_leaking_token(auth_client):
    created = await auth_client.post(
        "/api/v1/heartbeats",
        json={"name": "hb-create", "expected_interval_seconds": 3600},
    )
    assert created.status_code == 201, created.text
    heartbeat_id = created.json()["id"]
    token = created.json()["token"]
    assert token

    patched = await auth_client.patch(
        f"/api/v1/heartbeats/{heartbeat_id}",
        json={
            "name": "hb-renamed",
            "expected_interval_seconds": 120,
            "is_active": False,
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["name"] == "hb-renamed"
    assert patched.json()["is_active"] is False

    row = await _single_update_row("heartbeat.update", "heartbeat", heartbeat_id)
    # #76: the ping token is a capability secret (and not even patchable)
    # — the heartbeat name + changed field names only.
    assert _meta(row) == {
        "name": "hb-renamed",
        "changed": ["expected_interval_seconds", "is_active", "name"],
    }
    # Whole-table invariant: the token never lands in any audit row.
    for row in await _audit_rows():
        assert token not in (row["metadata_json"] or "")
