"""Downtime cost & business impact calculator (V10.3).

Org-scoped CRUD for cost profiles plus the impact report:

* ``GET/POST/PATCH/DELETE /api/v1/cost-profiles`` — the profiles that
  price downtime (writes are owner/admin; reads are open to members).
* ``GET /api/v1/cost-profiles/impact?days=30`` — estimated downtime
  minutes and total USD impact across the org's incidents started
  within the window, broken down by severity.

Impact semantics:

* **Minutes** — ``resolved_at - started_at`` for resolved incidents,
  ``now - started_at`` while still open (open incidents keep accruing).
* **Profile matching** — the incident's monitor → its linked services
  (``service_monitors``) → the profile for one of those services with
  the highest ``cost_per_minute_usd`` (worst case; ties → lowest id).
  With no service match, the org-wide profile (first ``service_id``
  NULL by id) applies. With no profile at all the incident still
  counts toward minutes/incidents but adds $0.
* **USD** — ``minutes × cost_per_minute_usd`` plus an SLA penalty of
  ``hours × sla_penalty_per_hour_usd`` (0 by default — no penalty
  unless the profile configures one).
"""
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import (
    Incident,
    Organization,
    Service,
    ServiceCostProfile,
    ServiceMonitor,
)
from app.schemas import (
    DowntimeImpactReport,
    ImpactSeverityBreakdown,
    ServiceCostProfileCreateRequest,
    ServiceCostProfilePatchRequest,
    ServiceCostProfileRead,
)

router = APIRouter(prefix="/cost-profiles", tags=["cost-profiles"])

#: Fixed severity order for the report breakdown (zero rows included).
SEVERITY_ORDER = ("critical", "major", "minor")


async def _get_org_profile(
    db: AsyncSession, org: Organization, profile_id: int
) -> ServiceCostProfile:
    profile = await db.get(ServiceCostProfile, profile_id)
    if profile is None or profile.org_id != org.id:
        raise HTTPException(status_code=404, detail="Cost profile not found")
    return profile


async def _validate_service(
    db: AsyncSession, org: Organization, service_id: int | None
) -> None:
    """A linked ``service_id`` must exist within the org (404 otherwise)."""
    if service_id is None:
        return
    service = await db.get(Service, service_id)
    if service is None or service.org_id != org.id:
        raise HTTPException(status_code=404, detail="Service not found")


def _to_utc(value: datetime | None) -> datetime | None:
    """SQLite round-trips datetimes as naive values; assume UTC so the
    duration arithmetic is safe on every dialect (mirrors incidents)."""
    if value is None:
        return None
    if value.tzinfo is None:
        return value.replace(tzinfo=UTC)
    return value


def _match_profile(
    incident: Incident,
    monitor_services: dict[int, list[int]],
    service_profiles: dict[int, list[ServiceCostProfile]],
    org_profile: ServiceCostProfile | None,
) -> ServiceCostProfile | None:
    """The profile that prices this incident — service-specific first
    (highest $/min among ALL profiles of the monitor's linked services,
    ties → lowest id), else the org-wide fallback."""
    if incident.monitor_id is not None:
        candidates = [
            profile
            for sid in monitor_services.get(incident.monitor_id, ())
            for profile in service_profiles.get(sid, ())
        ]
        if candidates:
            return min(candidates, key=lambda p: (-p.cost_per_minute_usd, p.id))
    return org_profile


# --- CRUD ---------------------------------------------------------------------
@router.get("", response_model=list[ServiceCostProfileRead])
async def list_cost_profiles(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ServiceCostProfile]:
    """The org's cost profiles — alphabetical by name."""
    query = (
        select(ServiceCostProfile)
        .where(ServiceCostProfile.org_id == org.id)
        .order_by(ServiceCostProfile.name.asc(), ServiceCostProfile.id.asc())
    )
    return list((await db.scalars(query)).all())


@router.post(
    "", response_model=ServiceCostProfileRead, status_code=status.HTTP_201_CREATED
)
async def create_cost_profile(
    body: ServiceCostProfileCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ServiceCostProfile:
    await _validate_service(db, org, body.service_id)
    profile = ServiceCostProfile(
        org_id=org.id,
        service_id=body.service_id,
        name=body.name,
        cost_per_minute_usd=body.cost_per_minute_usd,
        sla_penalty_per_hour_usd=body.sla_penalty_per_hour_usd,
        affected_users_estimate=body.affected_users_estimate,
    )
    db.add(profile)
    await db.flush()  # assign the PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "cost_profile.create",
        resource_type="cost_profile",
        resource_id=profile.id,
        actor_user_id=actor_id,
        metadata={
            "name": profile.name,
            "service_id": profile.service_id,
            "cost_per_minute_usd": profile.cost_per_minute_usd,
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(profile)
    return profile


# NOTE: declared before ``/{profile_id}`` so FastAPI matches the
# literal ``impact`` segment first (an int path converter would
# otherwise swallow it and 422).
@router.get("/impact", response_model=DowntimeImpactReport)
async def downtime_impact(
    days: int = Query(default=30, ge=1, le=365),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> DowntimeImpactReport:
    """Estimated downtime cost for incidents started in the last ``days``.

    Open incidents accrue up to *now*; resolved ones stop at
    ``resolved_at``. USD comes from the matched profile (see the module
    docstring); incidents with no matching profile count toward the
    minutes but add $0. ``by_severity`` always contains the three
    severity rows (zeros included), critical first.
    """
    cutoff = datetime.now(UTC) - timedelta(days=days)
    incidents = (
        await db.scalars(
            select(Incident).where(
                Incident.org_id == org.id, Incident.started_at >= cutoff
            )
        )
    ).all()
    profiles = (
        await db.scalars(
            select(ServiceCostProfile)
            .where(ServiceCostProfile.org_id == org.id)
            .order_by(ServiceCostProfile.id)
        )
    ).all()
    org_profile = next((p for p in profiles if p.service_id is None), None)
    # Group EVERY profile per service (#162): worst-case matching must
    # consider all of a service's profiles, not just the last-created
    # one — a cheaper later profile must not shadow a pricier earlier
    # one (the id-ascending query order made that the old dict's rule).
    service_profiles: dict[int, list[ServiceCostProfile]] = {}
    for p in profiles:
        if p.service_id is not None:
            service_profiles.setdefault(p.service_id, []).append(p)

    # Monitor → service links for the window's monitors, in one query.
    monitor_services: dict[int, list[int]] = {}
    monitor_ids = {i.monitor_id for i in incidents if i.monitor_id is not None}
    if monitor_ids:
        rows = (
            await db.execute(
                select(ServiceMonitor.monitor_id, ServiceMonitor.service_id).where(
                    ServiceMonitor.monitor_id.in_(monitor_ids)
                )
            )
        ).all()
        for monitor_id, service_id in rows:
            monitor_services.setdefault(monitor_id, []).append(service_id)

    now = datetime.now(UTC)
    buckets: dict[str, dict[str, float]] = {
        severity: {
            "incident_count": 0.0,
            "minutes": 0.0,
            "cost": 0.0,
            "penalty": 0.0,
        }
        for severity in SEVERITY_ORDER
    }
    total_minutes = 0.0
    total_cost = 0.0
    total_penalty = 0.0
    for incident in incidents:
        started = _to_utc(incident.started_at)
        ended = _to_utc(incident.resolved_at) or now
        minutes = max(0.0, (ended - started).total_seconds() / 60.0)
        profile = _match_profile(incident, monitor_services, service_profiles, org_profile)
        cost = minutes * profile.cost_per_minute_usd if profile else 0.0
        penalty = (
            (minutes / 60.0) * profile.sla_penalty_per_hour_usd if profile else 0.0
        )
        total_minutes += minutes
        total_cost += cost
        total_penalty += penalty
        bucket = buckets.get(incident.severity)
        if bucket is not None:
            bucket["incident_count"] += 1
            bucket["minutes"] += minutes
            bucket["cost"] += cost
            bucket["penalty"] += penalty

    by_severity = [
        ImpactSeverityBreakdown(
            severity=severity,
            incident_count=int(buckets[severity]["incident_count"]),
            downtime_minutes=round(buckets[severity]["minutes"], 1),
            cost_usd=round(buckets[severity]["cost"], 2),
            sla_penalty_usd=round(buckets[severity]["penalty"], 2),
            total_usd=round(
                buckets[severity]["cost"] + buckets[severity]["penalty"], 2
            ),
        )
        for severity in SEVERITY_ORDER
    ]
    return DowntimeImpactReport(
        days=days,
        window_start=cutoff,
        incident_count=len(incidents),
        total_downtime_minutes=round(total_minutes, 1),
        total_cost_usd=round(total_cost, 2),
        total_sla_penalty_usd=round(total_penalty, 2),
        total_impact_usd=round(total_cost + total_penalty, 2),
        by_severity=by_severity,
    )


@router.get("/{profile_id}", response_model=ServiceCostProfileRead)
async def get_cost_profile(
    profile_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> ServiceCostProfile:
    return await _get_org_profile(db, org, profile_id)


@router.patch(
    "/{profile_id}", response_model=ServiceCostProfileRead
)
async def update_cost_profile(
    profile_id: int,
    body: ServiceCostProfilePatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ServiceCostProfile:
    profile = await _get_org_profile(db, org, profile_id)
    updates = body.model_dump(exclude_unset=True)
    if "service_id" in updates:
        await _validate_service(db, org, updates["service_id"])
    for field, value in updates.items():
        setattr(profile, field, value)
    await record_audit(
        db,
        org.id,
        "cost_profile.update",
        resource_type="cost_profile",
        resource_id=profile.id,
        actor_user_id=actor_id,
        metadata={
            "name": profile.name,
            "changed": sorted(updates),
        },
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(profile)
    return profile


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_cost_profile(
    profile_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    profile = await _get_org_profile(db, org, profile_id)
    name = profile.name
    await db.delete(profile)
    await record_audit(
        db,
        org.id,
        "cost_profile.delete",
        resource_type="cost_profile",
        resource_id=profile.id,
        actor_user_id=actor_id,
        metadata={"name": name},
        ip_address=ip_addr,
    )
    await db.commit()
