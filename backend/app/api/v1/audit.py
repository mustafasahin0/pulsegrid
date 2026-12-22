"""V3.4: audit logs — record_audit helper + owner/admin listing endpoint.

``record_audit`` stages an AuditLog row on the caller's session WITHOUT
committing: callers commit the mutation and its audit row in the same
transaction, so the two land (or roll back) together. For creates, flush
first so ``resource_id`` can carry the new row's PK.

Listing is restricted to owner/admin (403 for member); pagination is
limit/offset with optional ``action`` / ``resource_type`` filters.
"""
import json
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_org, get_current_user, require_role
from app.core.database import get_db
from app.core.ratelimit import resolve_client_ip
from app.models import AuditLog, Organization, User
from app.schemas import AuditLogListResponse, AuditLogRead

router = APIRouter(prefix="/audit-logs", tags=["audit"])

# Actions emitted by record_audit call sites (frontend filter options mirror
# this list; unknown actions still list fine — the filter is exact-match).
AUDIT_ACTIONS = (
    "monitor.create",
    "monitor.delete",
    "monitor.bulk",
    "monitor.restore",
    "monitor_group.create",
    "monitor_group.update",
    "monitor_group.delete",
    "invite.create",
    "invite.accept",
    "api_key.create",
    "api_key.revoke",
    "alert_channel.create",
    "alert_channel.update",
    "alert_channel.delete",
    "alert_channel.test",
    "maintenance_window.create",
    "maintenance_window.delete",
    "org.update",
    "heartbeat.create",
    "heartbeat.update",
    "heartbeat.delete",
    "escalation_policy.create",
    "escalation_policy.update",
    "escalation_policy.delete",
    "postmortem.create",
    "postmortem.update",
    "workflow.create",
    "workflow.update",
    "workflow.delete",
    "slo.create",
    "slo.update",
    "slo.delete",
    "webhook.create",
    "webhook.update",
    "webhook.delete",
    "oncall.create",
    "oncall.update",
    "oncall.delete",
    # Issue #216: the remediation family had no registry entries at all
    # (not even create/delete — a pre-existing gap left out of scope);
    # its new update action is registered here.
    "remediation.update",
    "silence.create",
    "silence.update",
    "silence.expire",
    "silence.delete",
    "status_subscriber.delete",
    "dashboard.create",
    "dashboard.update",
    "dashboard.delete",
    "runbook.create",
    "runbook.update",
    "runbook.delete",
    "runbook.attach",
    "runbook_run.update",
    "service.create",
    "service.update",
    "service.delete",
    "service.monitor.link",
    "service.monitor.unlink",
    "service.dependency.create",
    "service.dependency.delete",
    "incident_role.assign",
    "incident_role.remove",
    "incident_comment.create",
    "incident_comment.edit",
    "incident_comment.delete",
    "sla_policy.create",
    "sla_policy.update",
    "sla_policy.delete",
    "scheduled_report.create",
    "scheduled_report.update",
    "scheduled_report.delete",
    "scheduled_report.run",
    "probe_agent.create",
    "probe_agent.update",
    "probe_agent.delete",
    # Signed agents: enrollment exchange and writer-initiated key rotation.
    # Metadata carries key ids only — never enrollment tokens or secrets.
    "probe_agent.enroll",
    "probe_agent.rotate_signing_key",
    # Agentic incident triage: triggering a run and each proposal decision
    # are separate audited mutations (the run itself mutates no tenant data).
    "agent_investigation.triggered",
    "agent_action.approved",
    "agent_action.rejected",
    # TOTP MFA (self-service, personal to the user; codes/secrets never
    # appear in metadata — only the verification method).
    "mfa.enrollment_started",
    "mfa.enrolled",
    "mfa.disabled",
    "mfa.backup_codes_regenerated",
    "mfa.login_verified",
    "mfa.login_failed",
    # OIDC SSO: provider administration, login outcomes, and explicit
    # account linking. Metadata carries only provider_slug and closed
    # reason enums — never codes, states, nonces, secrets, or claims.
    "oidc.provider.create",
    "oidc.provider.update",
    "oidc.provider.delete",
    "oidc.provider.test",
    "oidc.login_success",
    "oidc.login_failed",
    "oidc.link",
    "oidc.unlink",
    # Data retention: settings edits (field names only) and the worker's
    # per-org purge summary (per-table counts only).
    "retention.update",
    "retention.purge",
)


def client_ip(request: Request) -> str | None:
    """Best-effort client IP, resolved exactly like rate limiting keys
    (``app.core.ratelimit.resolve_client_ip``, issue #68): forwarding
    headers are honoured only from configured trusted proxies, so audit
    rows cannot be poisoned with a spoofed left-most XFF value.

    Usable directly as a FastAPI dependency (``Depends(client_ip)``) or
    called inline where a Request is already at hand.
    """
    resolved = resolve_client_ip(request.scope)
    return resolved if resolved != "unknown" else None


async def get_actor_id(user: User = Depends(get_current_user)) -> int | None:
    """Authenticated user's id — actor attribution for record_audit.

    None for API-key principals (issue #64): the synthetic key user has
    no id, so key-driven mutations are audited without blaming a human.
    """
    return user.id


async def record_audit(
    db: AsyncSession,
    org_id: int,
    action: str,
    *,
    resource_type: str,
    resource_id: int | str | None = None,
    actor_user_id: int | None = None,
    metadata: dict[str, Any] | None = None,
    ip_address: str | None = None,
) -> None:
    """Stage an audit row on the session (caller commits — see module doc)."""
    db.add(
        AuditLog(
            org_id=org_id,
            actor_user_id=actor_user_id,
            action=action,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id is not None else None,
            metadata_json=json.dumps(metadata) if metadata else None,
            ip_address=ip_address,
        )
    )


def _read(log: AuditLog) -> AuditLogRead:
    metadata: Any = None
    if log.metadata_json:
        try:
            metadata = json.loads(log.metadata_json)
        except ValueError:
            metadata = None
    return AuditLogRead(
        id=log.id,
        org_id=log.org_id,
        actor_user_id=log.actor_user_id,
        action=log.action,
        resource_type=log.resource_type,
        resource_id=log.resource_id,
        metadata=metadata,
        ip_address=log.ip_address,
        created_at=log.created_at,
    )


@router.get("", response_model=AuditLogListResponse)
async def list_audit_logs(
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    action: str | None = Query(default=None),
    resource_type: str | None = Query(default=None),
    org: Organization = Depends(get_current_org),
    _admin: None = Depends(require_role("owner", "admin")),
    db: AsyncSession = Depends(get_db),
) -> AuditLogListResponse:
    """Paginated audit trail for the caller's org (owner/admin only)."""
    conditions = [AuditLog.org_id == org.id]
    if action:
        conditions.append(AuditLog.action == action)
    if resource_type:
        conditions.append(AuditLog.resource_type == resource_type)

    total = await db.scalar(
        select(func.count()).select_from(AuditLog).where(*conditions)
    )
    rows = (
        await db.scalars(
            select(AuditLog)
            .where(*conditions)
            .order_by(AuditLog.created_at.desc(), AuditLog.id.desc())
            .offset(offset)
            .limit(limit)
        )
    ).all()
    return AuditLogListResponse(
        items=[_read(log) for log in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )
