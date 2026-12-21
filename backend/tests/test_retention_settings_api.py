"""API tests for GET/PATCH /api/v1/retention/settings (feature/data-retention)."""
import json

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.v1 import retention as retention_module
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, Organization, OrgRetentionSettings

WINDOW_FIELDS = [
    "check_results_days",
    "synthetic_runs_days",
    "webhook_deliveries_days",
    "notification_deliveries_days",
    "subscriber_notifications_days",
    "anomaly_events_days",
    "audit_logs_days",
    "report_runs_days",
    "inbound_events_days",
    "external_dependency_events_days",
    "remediation_runs_days",
    "agent_investigations_days",
    "monitor_revisions_days",
]


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await ac.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    ac.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    return ac


async def _make_member(auth_client, email: str, name: str) -> AsyncClient:
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": name},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _org_id_by_name(name: str) -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(Organization.id).where(Organization.name == name)
        )


async def test_get_auto_provisions_all_null_and_effective_defaults(auth_client):
    resp = await auth_client.get("/api/v1/retention/settings")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    for field in WINDOW_FIELDS:
        assert body[field] is None, field
    assert body["effective_check_results_days"] == 90
    assert body["effective_audit_logs_days"] == 365
    assert body["effective_report_runs_days"] == 180
    assert body["effective_remediation_runs_days"] == 180
    assert body["last_purged_at"] is None
    assert body["org_id"] == await _org_id_by_name("Test Org")

    again = await auth_client.get("/api/v1/retention/settings")
    assert again.status_code == 200, again.text
    assert again.json()["id"] == body["id"]


async def test_member_can_read_settings(auth_client):
    member = await _make_member(auth_client, "member@test.io", "Member")
    resp = await member.get("/api/v1/retention/settings")
    assert resp.status_code == 200, resp.text


async def test_patch_owner_partial_and_explicit_null_resets(auth_client):
    patched = await auth_client.patch(
        "/api/v1/retention/settings",
        json={"check_results_days": 45, "audit_logs_days": 730},
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["check_results_days"] == 45
    assert patched.json()["effective_check_results_days"] == 45
    assert patched.json()["audit_logs_days"] == 730
    # Omitted fields stay untouched.
    assert patched.json()["synthetic_runs_days"] is None
    assert patched.json()["effective_synthetic_runs_days"] == 90

    reset = await auth_client.patch(
        "/api/v1/retention/settings", json={"check_results_days": None}
    )
    assert reset.status_code == 200, reset.text
    assert reset.json()["check_results_days"] is None
    assert reset.json()["effective_check_results_days"] == 90
    # The untouched field from the first PATCH remains.
    assert reset.json()["audit_logs_days"] == 730


async def test_patch_member_forbidden(auth_client):
    member = await _make_member(auth_client, "member@test.io", "Member")
    resp = await member.patch(
        "/api/v1/retention/settings", json={"check_results_days": 45}
    )
    assert resp.status_code == 403, resp.text


async def test_patch_api_key_forbidden(auth_client):
    created = await auth_client.post(
        "/api/v1/api-keys", json={"name": "CI key", "scopes": ["write"]}
    )
    assert created.status_code == 201, created.text
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://testserver"
    ) as keyed:
        keyed.headers["X-API-Key"] = created.json()["key"]
        resp = await keyed.patch(
            "/api/v1/retention/settings", json={"check_results_days": 45}
        )
        assert resp.status_code == 403, resp.text


@pytest.mark.parametrize(
    "payload",
    [
        {"check_results_days": 29},  # below min 30
        {"audit_logs_days": 1826},  # above max 1825
        {"monitor_revisions_days": 6},  # below min 7
        {"check_results_days": 366},  # above max 365
        {"unknown_window_days": 90},  # extra field
    ],
)
async def test_patch_validation_errors(auth_client, payload):
    resp = await auth_client.patch("/api/v1/retention/settings", json=payload)
    assert resp.status_code == 422, resp.text


async def test_patch_audits_field_names_only(auth_client):
    resp = await auth_client.patch(
        "/api/v1/retention/settings",
        json={"check_results_days": 45, "audit_logs_days": 730},
    )
    assert resp.status_code == 200, resp.text

    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(AuditLog).where(AuditLog.action == "retention.update")
            )
        ).scalars().all()
    assert len(rows) == 1
    metadata = json.loads(rows[0].metadata_json)
    # Field names only — never the values.
    assert metadata == {"fields": ["audit_logs_days", "check_results_days"]}


async def test_settings_isolated_between_orgs(auth_client):
    await auth_client.patch(
        "/api/v1/retention/settings", json={"check_results_days": 45}
    )
    other = await _register_extra_client("other@test.io", "Other Org")
    other_view = await other.get("/api/v1/retention/settings")
    assert other_view.status_code == 200, other_view.text
    assert other_view.json()["check_results_days"] is None
    assert other_view.json()["org_id"] != await _org_id_by_name("Test Org")

    await other.patch(
        "/api/v1/retention/settings", json={"check_results_days": 120}
    )
    mine = await auth_client.get("/api/v1/retention/settings")
    assert mine.json()["check_results_days"] == 45


async def test_global_default_change_reflected_for_inherited_fields(
    auth_client, monkeypatch
):
    monkeypatch.setattr(
        retention_module.settings, "retention_check_results_days", 60
    )
    resp = await auth_client.get("/api/v1/retention/settings")
    assert resp.status_code == 200, resp.text
    assert resp.json()["check_results_days"] is None
    assert resp.json()["effective_check_results_days"] == 60


async def test_unauthenticated_rejected(client):
    assert (await client.get("/api/v1/retention/settings")).status_code == 401
    assert (
        await client.patch(
            "/api/v1/retention/settings", json={"check_results_days": 45}
        )
    ).status_code == 401


async def test_stored_row_persisted_with_org_unique(auth_client):
    await auth_client.patch(
        "/api/v1/retention/settings", json={"check_results_days": 45}
    )
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(select(OrgRetentionSettings))
        ).scalars().all()
    assert len(rows) == 1
    assert rows[0].check_results_days == 45
