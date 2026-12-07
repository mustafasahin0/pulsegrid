"""V9.4 tests: organization quotas & usage metering.

Covers:
- Summary: auto-provisioning of the default &ldquo;pro&rdquo; quotas row
  on first read (exactly one row, even across repeated reads), live
  counts for monitors / members / webhooks / status subscribers,
  utilization percentages, and the active-only subscriber count
- Patch: plan tier + limits update (partial and full), explicit-null
  422s, range validation, updated limits reflected in the summary,
  zero-limit utilization semantics, audit trail (org_quota.update)
- RBAC: member may read the summary (and thereby trigger
  auto-provisioning) but 403s on patch; anonymous 401
- Org isolation: each org gets its own quotas row; patching one org
  leaves the other's defaults and counts untouched
"""
import json

from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    AuditLog,
    Monitor,
    Organization,
    OrgQuota,
    StatusSubscriber,
    WebhookEndpoint,
)

BASE = "/api/v1/usage"
SUMMARY = f"{BASE}/summary"
QUOTAS = f"{BASE}/quotas"

#: Default limits shipped by the auto-provisioning row.
DEFAULTS = {
    "max_monitors": 50,
    "max_members": 20,
    "max_webhooks": 25,
    "max_status_subscribers": 500,
}


# --- Helpers ---------------------------------------------------------------------
async def _summary(auth_client):
    resp = await auth_client.get(SUMMARY)
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for isolation tests."""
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
    """Invite + accept as a plain member; returns the client."""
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


async def _audit_actions(resource_type: str) -> list[str]:
    """Audit actions for the test org only (extra-org rows are ignored)."""
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == "Test Org")
        )
        rows = (
            await db.scalars(
                select(AuditLog.action)
                .where(
                    AuditLog.resource_type == resource_type,
                    AuditLog.org_id == org_id,
                )
                .order_by(AuditLog.id)
            )
        ).all()
    return list(rows)


async def _quota_rows(org_name: str = "Test Org") -> list[OrgQuota]:
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Organization.id).where(Organization.name == org_name)
        )
        return list(
            (
                await db.scalars(
                    select(OrgQuota).where(OrgQuota.org_id == org_id)
                )
            ).all()
        )


def _resource(summary: dict, name: str) -> dict:
    return next(r for r in summary["resources"] if r["resource"] == name)


# --- Summary: auto-provisioning & counts -------------------------------------------
async def test_usage_summary_auto_provisions_and_counts(auth_client):
    summary = await _summary(auth_client)

    # Defaults provisioned on first read.
    assert summary["plan_tier"] == "pro"
    assert summary["updated_at"] is not None
    assert [r["resource"] for r in summary["resources"]] == [
        "monitors",
        "members",
        "webhooks",
        "status_subscribers",
    ]
    limits = {r["resource"]: r["limit"] for r in summary["resources"]}
    assert limits == {
        "monitors": 50,
        "members": 20,
        "webhooks": 25,
        "status_subscribers": 500,
    }

    # Live counts: the registered owner is the only member so far.
    assert _resource(summary, "members")["used"] == 1
    assert _resource(summary, "members")["utilization_pct"] == 5.0
    for name in ("monitors", "webhooks", "status_subscribers"):
        assert _resource(summary, name)["used"] == 0
        assert _resource(summary, name)["utilization_pct"] == 0.0

    # Exactly one row landed in the DB, with the server-side defaults.
    rows = await _quota_rows()
    assert len(rows) == 1
    row = rows[0]
    assert row.plan_tier == "pro"
    assert row.max_monitors == DEFAULTS["max_monitors"]
    assert row.max_members == DEFAULTS["max_members"]
    assert row.max_webhooks == DEFAULTS["max_webhooks"]
    assert row.max_status_subscribers == DEFAULTS["max_status_subscribers"]
    assert row.updated_at is not None

    # Repeated reads never duplicate the row.
    await _summary(auth_client)
    await _summary(auth_client)
    assert len(await _quota_rows()) == 1


async def test_usage_summary_counts_live_resources(auth_client):
    await _summary(auth_client)  # provision the quotas row first
    org_id = (await _quota_rows())[0].org_id

    async with AsyncSessionLocal() as db:
        db.add_all(
            [
                Monitor(org_id=org_id, name="API", url="https://api.example.com"),
                Monitor(org_id=org_id, name="Web", url="https://web.example.com"),
                WebhookEndpoint(
                    org_id=org_id,
                    name="Pager",
                    url="https://hooks.example.com/pager",
                    secret="s3cret",
                ),
                StatusSubscriber(
                    org_id=org_id,
                    endpoint="ops@example.com",
                    unsubscribe_token="tok-active",
                ),
                StatusSubscriber(
                    org_id=org_id,
                    endpoint="old@example.com",
                    unsubscribe_token="tok-inactive",
                    is_active=False,  # unsubscribed — not consuming a slot
                ),
            ]
        )
        await db.commit()

    summary = await _summary(auth_client)
    assert _resource(summary, "monitors") == {
        "resource": "monitors",
        "used": 2,
        "limit": 50,
        "utilization_pct": 4.0,
    }
    assert _resource(summary, "webhooks")["used"] == 1
    # The deactivated subscriber does not count.
    assert _resource(summary, "status_subscribers") == {
        "resource": "status_subscribers",
        "used": 1,
        "limit": 500,
        "utilization_pct": 0.2,
    }


# --- Patch: limits, validation, audit ------------------------------------------------
async def test_usage_quotas_patch_and_audit(auth_client):
    await _summary(auth_client)  # ensure the row exists

    # Full patch — every field at once.
    patched = await auth_client.patch(
        QUOTAS,
        json={
            "plan_tier": "enterprise",
            "max_monitors": 100,
            "max_members": 5,
            "max_webhooks": 10,
            "max_status_subscribers": 1000,
        },
    )
    assert patched.status_code == 200, patched.text
    body = patched.json()
    assert body["plan_tier"] == "enterprise"
    assert body["max_monitors"] == 100
    assert body["max_members"] == 5
    assert body["max_webhooks"] == 10
    assert body["max_status_subscribers"] == 1000
    assert body["updated_at"] is not None

    # The summary reflects the new limits (members: 1 used of 5 = 20%).
    summary = await _summary(auth_client)
    assert summary["plan_tier"] == "enterprise"
    assert _resource(summary, "members")["limit"] == 5
    assert _resource(summary, "members")["utilization_pct"] == 20.0

    # Partial patch — untouched fields keep their values.
    partial = await auth_client.patch(QUOTAS, json={"max_monitors": 250})
    assert partial.status_code == 200
    assert partial.json()["max_monitors"] == 250
    assert partial.json()["plan_tier"] == "enterprise"
    assert partial.json()["max_members"] == 5

    # Explicit nulls are rejected on every field (columns are NOT NULL).
    for field in (
        "plan_tier",
        "max_monitors",
        "max_members",
        "max_webhooks",
        "max_status_subscribers",
    ):
        null_resp = await auth_client.patch(QUOTAS, json={field: None})
        assert null_resp.status_code == 422, field

    # Range / shape validation.
    assert (await auth_client.patch(QUOTAS, json={"plan_tier": ""})).status_code == 422
    assert (
        await auth_client.patch(QUOTAS, json={"plan_tier": "x" * 21})
    ).status_code == 422
    assert (await auth_client.patch(QUOTAS, json={"max_monitors": -1})).status_code == 422
    assert (
        await auth_client.patch(QUOTAS, json={"max_monitors": 100001})
    ).status_code == 422
    assert (
        await auth_client.patch(QUOTAS, json={"max_status_subscribers": 1000001})
    ).status_code == 422

    # Audit trail: one row per successful patch (the null/validation probes
    # never reach the handler), carrying the changed fields and limits.
    actions = await _audit_actions("org_quota")
    assert actions == ["org_quota.update", "org_quota.update"]
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog)
                .where(AuditLog.resource_type == "org_quota")
                .order_by(AuditLog.id)
            )
        ).all()
    metadata = json.loads(rows[-1].metadata_json)
    assert metadata["changed"] == ["max_monitors"]
    assert metadata["plan_tier"] == "enterprise"
    assert metadata["max_monitors"] == 250


async def test_usage_zero_limit_utilization(auth_client):
    await _summary(auth_client)
    await auth_client.patch(
        QUOTAS, json={"max_webhooks": 0, "max_monitors": 0}
    )

    summary = await _summary(auth_client)
    # Zero limit, nothing used → 0%.
    assert _resource(summary, "webhooks")["limit"] == 0
    assert _resource(summary, "webhooks")["utilization_pct"] == 0.0

    # Zero limit but something in use → saturated 100% (the limit is the
    # blocker; the honest signal, not a divide-by-zero crash).
    org_id = (await _quota_rows())[0].org_id
    async with AsyncSessionLocal() as db:
        db.add(Monitor(org_id=org_id, name="Extra", url="https://x.example.com"))
        await db.commit()
    summary = await _summary(auth_client)
    assert _resource(summary, "monitors")["used"] == 1
    assert _resource(summary, "monitors")["utilization_pct"] == 100.0


# --- RBAC ------------------------------------------------------------------------------
async def test_usage_rbac_and_anonymous(auth_client):
    # A member can read the summary — and thereby trigger auto-provisioning.
    member = await _make_member(auth_client, "member9@test.io", "Member Nine")
    resp = await member.get(SUMMARY)
    assert resp.status_code == 200
    assert resp.json()["plan_tier"] == "pro"
    assert len(await _quota_rows()) == 1

    # ...but cannot change the quotas.
    assert (
        await member.patch(QUOTAS, json={"max_monitors": 999})
    ).status_code == 403

    # Anonymous: 401 on both endpoints.
    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    assert (await anon.get(SUMMARY)).status_code == 401
    assert (await anon.patch(QUOTAS, json={"max_monitors": 1})).status_code == 401

    # Limits unchanged by the member/anon probes.
    summary = await _summary(auth_client)
    assert _resource(summary, "monitors")["limit"] == 50


# --- Org isolation ------------------------------------------------------------------------
async def test_usage_org_isolation(auth_client):
    other = await _register_extra_client("other9@test.io", "Other Org 9")

    # Each org gets its own auto-provisioned row with its own counts.
    mine = await _summary(auth_client)
    theirs = await _summary(other)
    assert _resource(mine, "members")["used"] == 1
    assert _resource(theirs, "members")["used"] == 1
    rows = await _quota_rows("Other Org 9")
    assert len(rows) == 1

    # Patching one org leaves the other's defaults untouched.
    patched = await auth_client.patch(QUOTAS, json={"plan_tier": "scale", "max_monitors": 500})
    assert patched.status_code == 200
    untouched = await _summary(other)
    assert untouched["plan_tier"] == "pro"
    assert _resource(untouched, "monitors")["limit"] == 50

    # ...and the patched org sees its own new values.
    mine_after = await _summary(auth_client)
    assert mine_after["plan_tier"] == "scale"
    assert _resource(mine_after, "monitors")["limit"] == 500

    # Both orgs still have exactly one quotas row each.
    assert len(await _quota_rows()) == 1
    assert len(await _quota_rows("Other Org 9")) == 1
