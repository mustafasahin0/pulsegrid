"""Organization quotas & usage metering (V9.4, #93).

Two endpoints under ``/api/v1/usage``:

* ``GET /summary`` — the org's plan tier plus live counts for monitors,
  members, webhooks and status subscribers against their limits, with
  utilization percentages. Issue #93: the plan tier and the monitor limit
  are derived from the **billing-owned Organization row** (``plan`` /
  ``max_monitors``) — the very columns monitor creation and config import
  enforce — so the summary can never contradict enforcement. The other
  three limits are informational metering values from the org's
  ``org_quotas`` row, auto-provisioned with their defaults the first time
  it is read. The UNIQUE constraint on ``org_id`` keeps that
  provisioning duplicate-free; it does *not* make a racing first-read
  free — the loser's session is rolled back, which expires every ORM
  instance in it including the caller's ``org``, so both endpoints below
  read the Organization columns they need into locals *before* calling
  the helper (#219).
* ``PATCH /quotas`` — adjust the informational metering limits
  (owner/admin only, audit-logged). ``plan_tier`` / ``max_monitors`` are
  billing-owned (#61, #93) and rejected with 422 if sent.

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
#: A ``None`` limit attribute means the limit is the billing-owned
#: ``Organization.max_monitors`` column (#93) — the same one monitor
#: creation and config import enforce — never a per-org quotas-row copy.
_RESOURCES = (
    ("monitors", Monitor, {}, None),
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

    The UNIQUE constraint on ``org_id`` is what keeps provisioning
    duplicate-free: if two first-reads race, the loser's flush raises
    ``IntegrityError`` and it re-reads the winner's row instead of
    creating a second one.

    That is *not* a general race-safety guarantee (#219). Clearing the
    loser's failed INSERT needs ``Session.rollback()``, and rollback
    expires every persistent instance in the session — ``org`` included,
    since ``get_current_org`` loaded it on the same session and
    ``expire_on_rollback`` stays at SQLAlchemy's default ``True``. So
    this returns a freshly-read ``quota`` but leaves ``org`` expired,
    and attribute access on an expired instance in an async session
    raises ``MissingGreenlet`` (an unhandled 500 on the loser's request
    only). Callers must therefore capture every ``Organization``
    attribute they need *before* calling this and must not touch ``org``
    afterwards — the rule ``auth.py``'s register race handler already
    follows ("after a rollback the previous attempt's objects are
    expired, so they must never be reused").
    """
    quota = await db.scalar(select(OrgQuota).where(OrgQuota.org_id == org.id))
    if quota is not None:
        return quota
    # Capture the id before the possible rollback below: rollback expires
    # ORM instances, so reading ``org.id`` afterwards would need a
    # greenlet sync. Callers are bound by the same rule (#219) — see the
    # docstring, and the captured locals in both endpoints.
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
    # #219: read every Organization attribute this endpoint needs into
    # locals BEFORE the provisioning helper. Its race-loser path rolls the
    # session back, which expires ``org``; touching it afterwards raises
    # MissingGreenlet and 500s the loser's first read. The values are the
    # same either way — the helper never writes the org row.
    org_id = org.id
    org_plan = org.plan
    org_max_monitors = org.max_monitors
    quota = await _get_or_provision_quota(db, org)
    resources: list[UsageResource] = []
    for name, model, filters, limit_field in _RESOURCES:
        query = select(func.count()).select_from(model).where(
            model.org_id == org_id
        )
        for field, value in filters.items():
            query = query.where(getattr(model, field).is_(value))
        used = await db.scalar(query) or 0
        # #93: the monitors limit is the billing-owned Organization column
        # that monitor creation / config import enforce — reading it here
        # is what keeps the displayed limit identical to the enforced one.
        limit = (
            org_max_monitors
            if limit_field is None
            else getattr(quota, limit_field)
        )
        resources.append(
            UsageResource(
                resource=name,
                used=used,
                limit=limit,
                utilization_pct=_utilization(used, limit),
            )
        )
    return UsageSummary(
        # #93: the org's billing-owned plan — not a quotas-row copy.
        plan_tier=org_plan,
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
    """Adjust the org's informational metering limits (owner/admin).

    Issue #93 / #61: ``plan_tier`` and ``max_monitors`` are billing-owned
    and rejected by the request schema (422) — the enforced monitor limit
    lives on the Organization row and is not tenant-writable here.
    """
    # #219: captured BEFORE the helper — its race-loser path rolls the
    # session back and expires ``org``, so ``record_audit`` below must be
    # handed the local id, not an attribute read off the expired instance.
    org_id = org.id
    quota = await _get_or_provision_quota(db, org)
    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(quota, field, value)
    await record_audit(
        db,
        org_id,
        "org_quota.update",
        resource_type="org_quota",
        resource_id=quota.id,
        actor_user_id=actor_id,
        metadata={
            "changed": sorted(updates),
            "max_members": quota.max_members,
            "max_webhooks": quota.max_webhooks,
            "max_status_subscribers": quota.max_status_subscribers,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(quota)
    return quota
