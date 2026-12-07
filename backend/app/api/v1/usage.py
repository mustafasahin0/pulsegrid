"""Organization quotas & usage metering (V9.4).

Two endpoints under ``/api/v1/usage``:

* ``GET /summary`` — the org's plan tier plus live counts for monitors,
  members, webhooks and status subscribers against the limits in the
  org's ``org_quotas`` row, with utilization percentages. The quotas row
  is auto-provisioned with the default &ldquo;pro&rdquo; limits the first
  time it is read (the UNIQUE constraint on ``org_id`` makes concurrent
  first-reads race-safe).
* ``PATCH /quotas`` — adjust the plan tier and limits (owner/admin only,
  audit-logged).

Counting notes: monitors/members/webhooks are hard-deleted, so a plain
count is the live usage. Status subscribers are *deactivated* on
unsubscribe instead of deleted (V3.3), so only ``is_active`` rows count
— a deactivated subscriber is not consuming a notification slot.

Reads are open to every authenticated org member; mutations require
owner/admin (the auto-provisioned row itself is not audited — auditing
every org's first page load would drown the audit log).
"""
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import (
    Membership,
    Monitor,
    Organization,
    OrgQuota,
    StatusSubscriber,
    WebhookEndpoint,
)
from app.schemas import (
    OrgQuotaPatchRequest,
    OrgQuotaRead,
    UsageResource,
    UsageSummary,
)

router = APIRouter(prefix="/usage", tags=["usage"])

#: (resource name, model, extra filters, limit attribute) — the order the
#: summary reports resources in, and what the frontend renders bars for.
_RESOURCES = (
    ("monitors", Monitor, {}, "max_monitors"),
    ("members", Membership, {}, "max_members"),
    ("webhooks", WebhookEndpoint, {}, "max_webhooks"),
    (
        "status_subscribers",
        StatusSubscriber,
        {"is_active": True},
        "max_status_subscribers",
    ),
)


async def _get_or_provision_quota(
    db: AsyncSession, org: Organization
) -> OrgQuota:
    """The org's quota row, auto-provisioning the defaults if missing.

    The UNIQUE constraint on ``org_id`` is the lock: if two first-reads
    race, the loser's flush raises ``IntegrityError`` and it re-reads
    the winner's row instead of creating a duplicate.
    """
    quota = await db.scalar(select(OrgQuota).where(OrgQuota.org_id == org.id))
    if quota is not None:
        return quota
    # Capture the id before any possible rollback — rollback expires
    # ORM instances, and reloading them would need a greenlet sync.
    org_id = org.id
    quota = OrgQuota(org_id=org_id)
    db.add(quota)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        quota = await db.scalar(select(OrgQuota).where(OrgQuota.org_id == org_id))
    await db.commit()
    await db.refresh(quota)
    return quota


def _utilization(used: int, limit: int) -> float:
    """Percent of the limit consumed, rounded to one decimal.

    A zero limit divides by nothing: 0% when nothing is used, and a
    saturated 100% (the honest signal that the limit is the blocker)
    when anything is.
    """
    if limit > 0:
        return round(used / limit * 100, 1)
    return 0.0 if used == 0 else 100.0


# --- Endpoints ----------------------------------------------------------------
@router.get("/summary", response_model=UsageSummary)
async def get_usage_summary(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> UsageSummary:
    """Plan tier + every metered resource's live count vs. its limit."""
    quota = await _get_or_provision_quota(db, org)
    resources: list[UsageResource] = []
    for name, model, filters, limit_field in _RESOURCES:
        query = select(func.count()).select_from(model).where(
            model.org_id == org.id
        )
        for field, value in filters.items():
            query = query.where(getattr(model, field).is_(value))
        used = await db.scalar(query) or 0
        limit = getattr(quota, limit_field)
        resources.append(
            UsageResource(
                resource=name,
                used=used,
                limit=limit,
                utilization_pct=_utilization(used, limit),
            )
        )
    return UsageSummary(
        plan_tier=quota.plan_tier,
        updated_at=quota.updated_at,
        resources=resources,
    )


@router.patch("/quotas", response_model=OrgQuotaRead)
async def update_quotas(
    body: OrgQuotaPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> OrgQuota:
    """Adjust the org's plan tier and resource limits (owner/admin)."""
    quota = await _get_or_provision_quota(db, org)
    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(quota, field, value)
    await record_audit(
        db,
        org.id,
        "org_quota.update",
        resource_type="org_quota",
        resource_id=quota.id,
        actor_user_id=actor_id,
        metadata={
            "changed": sorted(updates),
            "plan_tier": quota.plan_tier,
            "max_monitors": quota.max_monitors,
            "max_members": quota.max_members,
            "max_webhooks": quota.max_webhooks,
            "max_status_subscribers": quota.max_status_subscribers,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(quota)
    return quota
