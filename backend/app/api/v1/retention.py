"""Per-org data-retention settings (feature/data-retention).

``GET /retention/settings`` — any org member; auto-provisions an
all-NULL settings row on first read (mirroring ``usage._get_or_provision_quota``)
and reports stored values plus effective values resolved against the
global ``RETENTION_*_DAYS`` defaults.

``PATCH /retention/settings`` — owner/admin, human principals only
(API keys get 403, mirroring ``PATCH /orgs/current``). Partial update;
an explicit ``null`` resets a window to inherit. Audit-logged as
``retention.update`` with field names only.

The org is derived from the membership (``get_current_org``) — no org
id is ever taken from the client.
"""
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org, require_human_principal
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.config import settings
from app.core.database import get_db
from app.core.retention import WINDOWS, resolve_effective_days
from app.models import Organization, OrgRetentionSettings
from app.schemas import OrgRetentionSettingsPatchRequest, OrgRetentionSettingsRead

router = APIRouter(prefix="/retention", tags=["retention"])


async def _get_or_provision_retention_settings(
    db: AsyncSession, org: Organization
) -> OrgRetentionSettings:
    """The org's retention row, auto-provisioning all-NULL if missing.

    Same race handling as ``usage._get_or_provision_quota`` (#219): the
    UNIQUE constraint on ``org_id`` keeps provisioning duplicate-free,
    but the loser's ``rollback()`` expires every ORM instance on the
    session — ``org`` included — so callers capture every ``Organization``
    attribute they need *before* calling this and never touch ``org``
    afterwards.
    """
    row = await db.scalar(
        select(OrgRetentionSettings).where(OrgRetentionSettings.org_id == org.id)
    )
    if row is not None:
        return row
    org_id = org.id
    row = OrgRetentionSettings(org_id=org_id)
    db.add(row)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        row = await db.scalar(
            select(OrgRetentionSettings).where(OrgRetentionSettings.org_id == org_id)
        )
    await db.commit()
    await db.refresh(row)
    return row


def _to_read(row: OrgRetentionSettings) -> OrgRetentionSettingsRead:
    effective = resolve_effective_days(row, settings)
    return OrgRetentionSettingsRead(
        id=row.id,
        org_id=row.org_id,
        check_results_days=row.check_results_days,
        synthetic_runs_days=row.synthetic_runs_days,
        webhook_deliveries_days=row.webhook_deliveries_days,
        notification_deliveries_days=row.notification_deliveries_days,
        subscriber_notifications_days=row.subscriber_notifications_days,
        anomaly_events_days=row.anomaly_events_days,
        audit_logs_days=row.audit_logs_days,
        report_runs_days=row.report_runs_days,
        inbound_events_days=row.inbound_events_days,
        external_dependency_events_days=row.external_dependency_events_days,
        remediation_runs_days=row.remediation_runs_days,
        agent_investigations_days=row.agent_investigations_days,
        monitor_revisions_days=row.monitor_revisions_days,
        last_purged_at=row.last_purged_at,
        updated_at=row.updated_at,
        **{f"effective_{field}": effective[field] for field, _g, _lo, _hi in WINDOWS},
    )


@router.get("/settings", response_model=OrgRetentionSettingsRead)
async def get_retention_settings(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> OrgRetentionSettingsRead:
    """Stored windows plus effective (global-default-resolved) values."""
    row = await _get_or_provision_retention_settings(db, org)
    return _to_read(row)


@router.patch("/settings", response_model=OrgRetentionSettingsRead)
async def patch_retention_settings(
    body: OrgRetentionSettingsPatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
    db: AsyncSession = Depends(get_db),
    actor_user_id: int | None = Depends(get_actor_id),
    ip: str | None = Depends(client_ip),
) -> OrgRetentionSettingsRead:
    """Partial update; explicit null resets a window to inherit."""
    org_id = org.id
    row = await _get_or_provision_retention_settings(db, org)
    try:
        for field_name in body.model_fields_set:
            setattr(row, field_name, getattr(body, field_name))
        await record_audit(
            db,
            org_id,
            "retention.update",
            resource_type="org_retention_settings",
            resource_id=row.id,
            actor_user_id=actor_user_id,
            metadata={"fields": sorted(body.model_fields_set)},
            ip_address=ip,
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        raise
    await db.refresh(row)
    return _to_read(row)
