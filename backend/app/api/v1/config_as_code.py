"""V10.2: config-as-code — JSON export, import & config snapshots.

``GET /config/export`` serialises the org's monitors and SLOs into a
portable JSON document (configuration only — no ids, no runtime state,
no org-local references). ``POST /config/import`` upserts such a
document back: monitors match existing rows by name, SLOs by
(monitor name, SLO name). ``dry_run`` (the default) previews the plan
without writing anything; a real apply is idempotent — unchanged items
are skipped — and records a ``config_snapshots`` row so every applied
config becomes history. ``GET /config/snapshots`` lists that history,
newest first, payload included (snapshots are re-importable as-is).

Items that cannot be applied — a plan monitor limit, an SLO whose
monitor is unknown to the org — are reported as ``error`` items and
skipped; the rest of the payload still applies. Reads (export,
snapshots) are open to all org members; the import mutates and
requires owner/admin.
"""
import json
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.api.deps import (
    WriterRole,
    get_current_membership,
    get_current_org,
    is_api_key_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.redact import can_reveal_credentials, redact_headers
from app.models import (
    ConfigSnapshot,
    Membership,
    Monitor,
    Organization,
    SloTarget,
)
from app.schemas import (
    ConfigExport,
    ConfigImportItem,
    ConfigImportRequest,
    ConfigImportResult,
    ConfigMonitorExport,
    ConfigMonitorImport,
    ConfigSloExport,
    ConfigSnapshotRead,
)

router = APIRouter(prefix="/config", tags=["config"])

#: Bumped when the export/import document shape changes incompatibly.
EXPORT_VERSION = 1

# (target_pct, window_days, burn_rate_threshold) — the SLO fields an
# import can create or change (the name is the match key, not a value).
SloValues = tuple[float, int, float]


def _monitor_export(
    monitor: Monitor, *, reveal_secrets: bool = False
) -> ConfigMonitorExport:
    """One monitor row → portable export entry (headers parsed to a dict).

    Issue #70: the export is a member-readable read that serialises the
    parsed ``request_headers_json`` — the credential map itself. Every
    header value is masked unless the caller is a *human* writer role
    (API keys of either scope are masked too), so an exported document a
    non-writer pulls never carries the target's credentials.
    """
    headers = (
        json.loads(monitor.request_headers_json)
        if monitor.request_headers_json
        else None
    )
    if not reveal_secrets and isinstance(headers, dict):
        headers = redact_headers(headers)
    return ConfigMonitorExport(
        name=monitor.name,
        url=monitor.url,
        method=monitor.method,
        interval_seconds=monitor.interval_seconds,
        timeout_ms=monitor.timeout_ms,
        expected_status=monitor.expected_status,
        keyword=monitor.keyword,
        monitor_type=monitor.monitor_type,
        dns_record_type=monitor.dns_record_type,
        dns_expected_value=monitor.dns_expected_value,
        ssl_expiry_warn_days=monitor.ssl_expiry_warn_days,
        request_headers=headers if isinstance(headers, dict) else None,
        request_body=monitor.request_body,
        json_path_assertion=monitor.json_path_assertion,
        degraded_threshold_ms=monitor.degraded_threshold_ms,
        regions=monitor.regions,
        failure_threshold=monitor.failure_threshold,
        tags=monitor.tags,
        is_active=monitor.is_active,
    )


def _monitor_values(spec: ConfigMonitorImport) -> dict[str, object]:
    """Import spec → Monitor column values (headers serialised back to JSON).

    ``regions`` / ``tags`` go through the ORM property setters, which
    serialise to ``regions_json`` / the ``tags`` column — the same path
    the regular monitor create endpoint uses.
    """
    return {
        "name": spec.name,
        "url": spec.url,
        "method": spec.method,
        "interval_seconds": spec.interval_seconds,
        "timeout_ms": spec.timeout_ms,
        "expected_status": spec.expected_status,
        "keyword": spec.keyword,
        "monitor_type": spec.monitor_type,
        "dns_record_type": spec.dns_record_type,
        "dns_expected_value": spec.dns_expected_value,
        "ssl_expiry_warn_days": spec.ssl_expiry_warn_days,
        "request_headers_json": (
            json.dumps(spec.request_headers) if spec.request_headers else None
        ),
        "request_body": spec.request_body,
        "json_path_assertion": spec.json_path_assertion,
        "degraded_threshold_ms": spec.degraded_threshold_ms,
        "regions": spec.regions,
        "failure_threshold": spec.failure_threshold,
        "tags": spec.tags,
        "is_active": spec.is_active,
    }


def _monitor_changed(monitor: Monitor, values: dict[str, object]) -> bool:
    """True when applying ``values`` would change the stored monitor.

    Headers compare as parsed dicts, so key order / whitespace in the
    stored JSON string never counts as a change (idempotent re-imports).
    """
    for field, new in values.items():
        if field == "request_headers_json":
            current = (
                json.loads(monitor.request_headers_json)
                if monitor.request_headers_json
                else None
            )
            new_headers = json.loads(new) if new else None
            if current != new_headers:
                return True
        elif getattr(monitor, field) != new:
            # regions / tags compare through the parsing properties.
            return True
    return False


def _slo_values(slo: SloTarget) -> SloValues:
    return (slo.target_pct, slo.window_days, slo.burn_rate_threshold)


@router.get("/export", response_model=ConfigExport)
async def export_config(
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> ConfigExport:
    """The org's full monitor + SLO configuration as a portable document.

    Member-facing read: monitor custom-header credentials are masked for
    everyone but a human writer role (#70).
    """
    monitors = list(
        (
            await db.scalars(
                select(Monitor).where(Monitor.org_id == org.id).order_by(Monitor.id)
            )
        ).all()
    )
    slos = list(
        (
            await db.scalars(
                select(SloTarget)
                .where(SloTarget.org_id == org.id)
                .options(selectinload(SloTarget.monitor))
                .order_by(SloTarget.id)
            )
        ).all()
    )
    return ConfigExport(
        version=EXPORT_VERSION,
        exported_at=datetime.now(UTC),
        # Full header values only for the human writer roles that import
        # and rotate them; everyone else — members and API keys of either
        # scope — gets a masked document (#70).
        monitors=[
            _monitor_export(
                m,
                reveal_secrets=can_reveal_credentials(
                    membership.role, is_api_key=is_api_key_principal(request)
                ),
            )
            for m in monitors
        ],
        # SLOs reference their monitor by name; a row whose monitor is
        # gone is skipped (the FK cascade should make those impossible).
        slos=[
            ConfigSloExport(
                monitor=slo.monitor.name,
                name=slo.name,
                target_pct=slo.target_pct,
                window_days=slo.window_days,
                burn_rate_threshold=slo.burn_rate_threshold,
            )
            for slo in slos
            if slo.monitor is not None
        ],
    )


@router.post("/import", response_model=ConfigImportResult)
async def import_config(
    body: ConfigImportRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> ConfigImportResult:
    """Upsert a config document into the org — idempotent, snapshot-recorded.

    Monitors match existing rows by name; SLOs by (monitor name, SLO
    name). ``dry_run`` (the default) computes the same plan without
    writing anything. On a real apply the plan is persisted in one
    transaction and one ``config_snapshots`` row records the payload
    and the counts.
    """
    if not body.dry_run:
        # Issue #78: serialize the plan-quota check per org (same lock as
        # monitor create). Holding the Organization row until commit stops a
        # concurrent import/create from committing new monitors between this
        # request's read of ``existing`` and its commit — which would push
        # the org past ``max_monitors``. Dry runs write nothing, so they skip
        # the lock.
        await db.execute(
            select(Organization.id)
            .where(Organization.id == org.id)
            .with_for_update()
        )
    existing = {
        m.name: m
        for m in (
            await db.scalars(select(Monitor).where(Monitor.org_id == org.id))
        ).all()
    }
    slo_by_key = {
        (slo.monitor_id, slo.name): slo
        for slo in (
            await db.scalars(select(SloTarget).where(SloTarget.org_id == org.id))
        ).all()
    }

    items: list[ConfigImportItem] = []
    monitors_created = monitors_updated = 0
    slos_created = slos_updated = 0
    # (monitor name, slo name) → (values, row-or-None) queued earlier in
    # this payload, so duplicate SLO specs diff against the first and
    # update the row it created (None in dry runs — nothing is written).
    pending_slos: dict[tuple[str, str], tuple[SloValues, SloTarget | None]] = {}
    projected = len(existing)

    for spec in body.monitors:
        values = _monitor_values(spec)
        monitor = existing.get(spec.name)
        if monitor is not None:
            changed = _monitor_changed(monitor, values)
            if changed:
                if not body.dry_run:
                    for field, value in values.items():
                        setattr(monitor, field, value)
                monitors_updated += 1
                action = "update"
            else:
                action = "unchanged"
            items.append(
                ConfigImportItem(kind="monitor", name=spec.name, action=action)
            )
            continue
        # Create path — the same plan limit the regular create endpoint
        # enforces (import is not a quota bypass). Skipped, not fatal.
        if projected >= org.max_monitors:
            items.append(
                ConfigImportItem(
                    kind="monitor",
                    name=spec.name,
                    action="error",
                    detail=f"Plan monitor limit reached (max {org.max_monitors})",
                )
            )
            continue
        projected += 1
        # The row object is built either way and joins ``existing``:
        # dry runs keep it transient (never added to the session, no PK),
        # so a duplicate name later in the payload and SLO ``monitor``
        # references resolve against it exactly like a real apply would.
        monitor = Monitor(org_id=org.id, **values)
        if not body.dry_run:
            db.add(monitor)
        existing[spec.name] = monitor
        monitors_created += 1
        items.append(ConfigImportItem(kind="monitor", name=spec.name, action="create"))

    if not body.dry_run and monitors_created:
        # Assign PKs so the SLO pass can reference the new monitors.
        await db.flush()
        # Issue #78 safety net: re-read the count now that the new monitors
        # are staged. The in-process ``projected`` plan already caps a single
        # import at the limit; under the org-row lock this re-read always
        # agrees with it. On engines without row locks it catches a concurrent
        # commit that landed after ``existing`` was read and aborts the whole
        # import (atomically) instead of exceeding the plan limit.
        staged = await db.scalar(
            select(func.count()).select_from(Monitor).where(Monitor.org_id == org.id)
        )
        # Capture the limit before the rollback expires the ORM row: reading
        # ``org.max_monitors`` after a rollback would lazy-reload outside a
        # greenlet context (MissingGreenlet) on the error path.
        limit = org.max_monitors
        if staged > limit:
            await db.rollback()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Plan monitor limit reached (max {limit})",
            )

    for spec in body.slos:
        monitor = existing.get(spec.monitor)
        if monitor is None:
            items.append(
                ConfigImportItem(
                    kind="slo",
                    name=spec.name,
                    action="error",
                    detail=f"Monitor '{spec.monitor}' not found",
                )
            )
            continue
        key = (spec.monitor, spec.name)
        new_values: SloValues = (
            spec.target_pct,
            spec.window_days,
            spec.burn_rate_threshold,
        )
        existing_slo: SloTarget | None = None
        queued = pending_slos.get(key)
        if queued is not None:
            current_values, _ = queued
        else:
            # A brand-new monitor has no SLOs yet (and in dry runs its
            # id is None, which matches no existing row) → create.
            existing_slo = slo_by_key.get((monitor.id, spec.name))
            current_values = None if existing_slo is None else _slo_values(existing_slo)
        if current_values is None:
            action = "create"
            slos_created += 1
            row: SloTarget | None = None
            if not body.dry_run:
                row = SloTarget(
                    org_id=org.id,
                    monitor_id=monitor.id,
                    name=spec.name,
                    target_pct=spec.target_pct,
                    window_days=spec.window_days,
                    burn_rate_threshold=spec.burn_rate_threshold,
                )
                db.add(row)
            pending_slos[key] = (new_values, row)
        elif current_values != new_values:
            action = "update"
            slos_updated += 1
            row = existing_slo or (queued[1] if queued is not None else None)
            if row is not None and not body.dry_run:
                row.target_pct = spec.target_pct
                row.window_days = spec.window_days
                row.burn_rate_threshold = spec.burn_rate_threshold
            pending_slos[key] = (new_values, row)
        else:
            action = "unchanged"
            pending_slos[key] = (
                new_values,
                existing_slo or (queued[1] if queued is not None else None),
            )
        items.append(ConfigImportItem(kind="slo", name=spec.name, action=action))

    snapshot_id: int | None = None
    if not body.dry_run:
        # One transaction: the upserts above + the snapshot row + the
        # audit entry. The payload is stored re-importable as-is.
        payload = {
            "version": EXPORT_VERSION,
            "monitors": [m.model_dump() for m in body.monitors],
            "slos": [s.model_dump() for s in body.slos],
        }
        snapshot = ConfigSnapshot(
            org_id=org.id,
            name=body.name,
            format="json",
            payload_json=json.dumps(payload),
            monitors_count=len(body.monitors),
            slos_count=len(body.slos),
            created_by_id=actor_id,
        )
        db.add(snapshot)
        await db.flush()  # assign PK so the audit row can reference it
        await record_audit(
            db,
            org.id,
            "config.import",
            resource_type="config_snapshot",
            resource_id=snapshot.id,
            actor_user_id=actor_id,
            metadata={
                "name": body.name,
                "monitors": len(body.monitors),
                "slos": len(body.slos),
                "created": monitors_created + slos_created,
                "updated": monitors_updated + slos_updated,
                "errors": sum(1 for item in items if item.action == "error"),
            },
            ip_address=ip_addr,
        )
        await db.commit()
        snapshot_id = snapshot.id

    return ConfigImportResult(
        dry_run=body.dry_run,
        snapshot_id=snapshot_id,
        monitors_created=monitors_created,
        monitors_updated=monitors_updated,
        slos_created=slos_created,
        slos_updated=slos_updated,
        items=items,
    )


@router.get("/snapshots", response_model=list[ConfigSnapshotRead])
async def list_config_snapshots(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[ConfigSnapshot]:
    """Snapshot history, newest first (id tie-breaks same-second applies)."""
    rows = await db.scalars(
        select(ConfigSnapshot)
        .where(ConfigSnapshot.org_id == org.id)
        .order_by(ConfigSnapshot.created_at.desc(), ConfigSnapshot.id.desc())
    )
    return list(rows.all())
