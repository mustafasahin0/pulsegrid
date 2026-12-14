"""Auto-remediation actions: CRUD, manual test fire & run log (V12.1).

Actions fire from the worker when incidents open (see
``app/core/remediation.py``). Mutations are owner/admin-only (RBAC via
``WriterRole``); reads are open to every org member. Everything is
strictly org-isolated — another org's action 404s on every endpoint,
and a ``monitor_id`` referencing a monitor outside the org is a 400.

``POST /{id}/test`` fires the action once with a synthetic context
(monitor name from the scoped monitor or ``"test-monitor"``,
``incident.id`` renders as ``0``), bypasses the cooldown and records a
run with ``incident_id`` NULL.
"""
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_membership,
    get_current_org,
    is_api_key_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.redact import (
    REDACTED_VALUE,
    can_reveal_credentials,
    redact_headers,
    redacted_value_keys,
)
from app.core.remediation import RUN_SUCCESS, execute_remediation_action
from app.models import (
    Membership,
    Monitor,
    Organization,
    RemediationAction,
    RemediationRun,
)
from app.schemas import (
    RemediationActionCreateRequest,
    RemediationActionPatchRequest,
    RemediationActionRead,
    RemediationRunRead,
    RemediationTestResult,
)

router = APIRouter(prefix="/remediation-actions", tags=["remediation"])


def _action_read(
    action: RemediationAction,
    monitor_name: str | None,
    *,
    reveal_secrets: bool = False,
) -> RemediationActionRead:
    """Serialize an action, masking its credentials unless revealed.

    Issue #70: action headers routinely carry the ``Authorization``
    (or equivalent) token for the target webhook, and reads are open to
    every org member — so only a *human* writer role (the tier that
    creates/rotates actions) keeps the full headers, while members and
    API keys of either scope get every value masked.

    Issue #234: ``url`` is itself a capability secret — remediation
    actions target hooks whose URL frequently embeds a token in its path
    or query string, and possession authorises firing arbitrary requests
    at it. It is therefore gated by the same flag as the headers. The
    mask is applied to the response object, never to the ORM row:
    writing it back would dirty the live instance and could persist the
    mask over the real URL, silently breaking every remediation delivery
    (the #97/#124 ORM-mutation trap).
    """
    headers = (
        dict(action.headers or {})
        if reveal_secrets
        else redact_headers(action.headers)
    )
    read = RemediationActionRead(
        id=action.id,
        org_id=action.org_id,
        name=action.name,
        monitor_id=action.monitor_id,
        monitor_name=monitor_name,
        trigger=action.trigger,
        action_type=action.action_type,
        url=action.url,
        method=action.method,
        headers=headers,
        body_template=action.body_template,
        cooldown_seconds=action.cooldown_seconds,
        enabled=action.enabled,
        created_at=action.created_at,
    )
    if not reveal_secrets:
        read.url = REDACTED_VALUE
    return read


def _reject_masked_url(value: str | None) -> None:
    """Refuse a masked value submitted back as the action URL.

    Issue #234 (mirroring #124): masking ``url`` on the member-facing
    read creates a round-trip that did not exist before — a
    read-modify-write client (the natural way to toggle ``enabled``:
    read the row, send the whole object back) can overwrite the real
    capability URL with ``********``, silently breaking every
    remediation delivery without surfacing an error. A write-scoped API
    key is the principal that can both read the mask and pass the
    ``WriterRole`` gate. The save-time SSRF validation only rejects it
    while ``ssrf_allow_private_targets`` is off —
    :func:`~app.core.ssrf.validate_http_url` early-returns otherwise, and
    the repo's own test conftest turns that opt-in on suite-wide — so the
    guard has to be config-independent. ``REDACTED_VALUE`` is exactly 8
    characters, so it also clears ``RemediationActionPatchRequest.url``'s
    ``min_length=8`` and would otherwise reach the worker as a real
    destination. 422 matches how every other rejected save-time URL is
    reported (``SSRFBlocked`` is a ``ValueError`` raised from the schema
    validator, which FastAPI renders as 422).
    """
    if value == REDACTED_VALUE:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="url cannot be set to a redacted value",
        )


def _reject_masked_headers(headers: dict[str, str] | None) -> None:
    """Refuse header values submitted back as the redaction sentinel.

    Issue #371 — the headers half of the round trip #234 closed for
    ``url``. :func:`_action_read` masks every header *value* for a caller
    it may not reveal credentials to, while ``update_action`` replaces the
    map wholesale (``action.headers = …``) and ``create_action`` stores
    ``body.headers`` verbatim. So a read-modify-write client — the natural
    way to toggle ``enabled``, rotate ``method`` or rename the action —
    sends back what it was shown and the row's real ``Authorization``
    token is overwritten with eight stars behind a **200**.

    The damage lands on the alerting path and is invisible afterwards:
    the worker then authenticates with a literal ``********``, every
    remediation fails against the target, and because the next read masks
    the field too, even a human owner's GET cannot tell a destroyed
    credential from an intact one.

    A *human* writer role never trips this — it reads the real values
    back (:func:`~app.core.redact.can_reveal_credentials`) — so the guard
    only reaches the principal that would otherwise destroy the
    credential: an API key of either scope, whose synthetic ``admin``
    membership passes ``WriterRole`` but is masked on every read. That is
    why widening the reveal policy would not fix #371 either: the caller
    doing the damage cannot see the value it is about to replace.

    Rejecting the whole request, rather than dropping the masked keys and
    applying the rest of the patch, matches :func:`_reject_masked_url`
    and #124: a partial write would leave the caller believing its
    headers were applied when they were not. The detail names the
    offending keys so the client can tell which field to re-send; naming
    a key is not a disclosure (``redact_headers`` keeps keys by design so
    a member can see which headers an action sends, and the caller
    submitted this very payload).
    """
    masked = redacted_value_keys(headers)
    if masked:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                ", ".join(f"headers.{key}" for key in masked)
                + " cannot be set to a redacted value"
            ),
        )


async def _get_org_action(
    db: AsyncSession, org: Organization, action_id: int
) -> RemediationAction:
    action = await db.get(RemediationAction, action_id)
    if action is None or action.org_id != org.id:
        raise HTTPException(status_code=404, detail="Remediation action not found")
    return action


async def _check_monitor(
    db: AsyncSession, org: Organization, monitor_id: int
) -> None:
    """400 when the referenced monitor doesn't exist in this org."""
    exists = await db.scalar(
        select(Monitor.id).where(
            Monitor.id == monitor_id,
            Monitor.org_id == org.id,
        )
    )
    if exists is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Monitor not found in this organization",
        )


async def _monitor_name(
    db: AsyncSession, org_id: int, monitor_id: int | None
) -> str | None:
    """Scoped monitor's name (org-checked); None for org-wide actions."""
    if monitor_id is None:
        return None
    return await db.scalar(
        select(Monitor.name).where(
            Monitor.id == monitor_id,
            Monitor.org_id == org_id,
        )
    )


@router.get("", response_model=list[RemediationActionRead])
async def list_actions(
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[RemediationActionRead]:
    actions = (
        await db.scalars(
            select(RemediationAction)
            .where(RemediationAction.org_id == org.id)
            .order_by(RemediationAction.id)
        )
    ).all()
    # One query for every scoped monitor name (no N+1 on the list).
    monitor_ids = {a.monitor_id for a in actions if a.monitor_id is not None}
    names: dict[int, str] = {}
    if monitor_ids:
        rows = (
            await db.execute(
                select(Monitor.id, Monitor.name).where(
                    Monitor.id.in_(monitor_ids),
                    Monitor.org_id == org.id,
                )
            )
        ).all()
        names = {row.id: row.name for row in rows}
    # Member-facing read: full header credentials only for a human
    # writer role. A write-scoped key's synthetic membership is
    # admin-equivalent for WriterRole, but must not harvest stored
    # action credentials (#70, mirroring #69/#64).
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    return [
        _action_read(a, names.get(a.monitor_id), reveal_secrets=reveal_secrets)
        for a in actions
    ]


@router.post(
    "", response_model=RemediationActionRead, status_code=status.HTTP_201_CREATED
)
async def create_action(
    body: RemediationActionCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> RemediationActionRead:
    # Issue #234: never store the mask as a destination (see the helper).
    _reject_masked_url(body.url)
    # Issue #371: nor the mask as a credential — a fresh action whose
    # header is the sentinel would fail every fire with no visible cause.
    _reject_masked_headers(body.headers)
    if body.monitor_id is not None:
        await _check_monitor(db, org, body.monitor_id)
    action = RemediationAction(
        org_id=org.id,
        name=body.name,
        monitor_id=body.monitor_id,
        trigger=body.trigger,
        action_type=body.action_type,
        url=body.url,
        method=body.method,
        body_template=body.body_template,
        cooldown_seconds=body.cooldown_seconds,
        enabled=body.enabled,
    )
    action.headers = body.headers  # None => headers_json NULL => no headers
    db.add(action)
    await db.flush()  # assign PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "remediation.create",
        resource_type="remediation_action",
        resource_id=action.id,
        actor_user_id=actor_id,
        # Issue #261: ``url`` is deliberately NOT recorded — per #234 it is
        # itself a capability secret (remediation actions target hooks whose
        # URL frequently embeds a token), gated by the same reveal flag as
        # the headers on every read path. The audit row is a second read
        # path around that mask: ``GET /audit-logs`` returns stored metadata
        # verbatim behind ``require_role("owner", "admin")`` — literally the
        # ``WriterRole`` check — which a write-scoped key's synthetic admin
        # membership satisfies. Excluded write-side, as
        # ``routing_rules._audit_metadata`` drops ``target_config`` and #272
        # drops the subscriber ``endpoint``. ``name`` is non-sensitive
        # context; attribution stays on ``resource_id`` + ``actor_user_id``.
        # The capture-moment response below is deliberately untouched: the
        # caller that just set the URL still gets it back (#234).
        metadata={"name": action.name},
        ip_address=ip_addr,
    )
    await db.commit()
    # WriterRole-gated: full headers and url back to the caller that set
    # them (capture moment — nothing pre-existing is revealed, #234).
    return _action_read(
        action,
        await _monitor_name(db, org.id, action.monitor_id),
        reveal_secrets=True,
    )


@router.get("/{action_id}", response_model=RemediationActionRead)
async def get_action(
    request: Request,
    action_id: int,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> RemediationActionRead:
    """Member-facing read — headers (#70) and url (#234) masked for
    non-writers (API keys of either scope included)."""
    action = await _get_org_action(db, org, action_id)
    return _action_read(
        action,
        await _monitor_name(db, org.id, action.monitor_id),
        reveal_secrets=can_reveal_credentials(
            membership.role, is_api_key=is_api_key_principal(request)
        ),
    )


@router.patch("/{action_id}", response_model=RemediationActionRead)
async def update_action(
    action_id: int,
    body: RemediationActionPatchRequest,
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> RemediationActionRead:
    action = await _get_org_action(db, org, action_id)
    updates = body.model_dump(exclude_unset=True)
    # Issue #216: capture the changed field NAMES now, before the headers
    # pop below — headers routinely carry the target's Authorization
    # token (#70) and never enter the audit metadata.
    changed = sorted(updates)
    # Issue #234: refuse a round-tripped mask before it can overwrite the
    # real endpoint (see the helper) — this runs regardless of the SSRF
    # opt-in, so a read-modify-write PATCH can never destroy the URL.
    _reject_masked_url(updates.get("url"))
    # Issue #371: the same refusal for the header map, which is the other
    # credential-bearing field on this row. #234's guard never covered a
    # headers-only PATCH — ``updates.get("url")`` is None when the client
    # does not resubmit ``url``, which is exactly the shape that stores
    # the mask below.
    _reject_masked_headers(updates.get("headers"))
    if updates.get("monitor_id") is not None:
        await _check_monitor(db, org, updates["monitor_id"])
    if "headers" in updates:
        # Replaced wholesale via the model property (None => no headers).
        action.headers = updates.pop("headers")
    for field, value in updates.items():
        setattr(action, field, value)
    await record_audit(
        db,
        org.id,
        "remediation.update",
        resource_type="remediation_action",
        resource_id=action.id,
        actor_user_id=actor_id,
        # Name + changed field names only; header credentials stay out
        # of the durable metadata (#70), as does the target URL (it may
        # carry a token in its query string).
        metadata={"name": action.name, "changed": changed},
        ip_address=ip_addr,
    )
    await db.commit()
    # Issue #254: a PATCH need not carry headers/url at all (e.g. renaming
    # or toggling ``enabled``), so the secrets echoed back here are
    # pre-existing rather than submitted by this caller — a write-scoped
    # key's PATCH response must not become a harvest channel, so only a
    # human writer role sees them (#76's PATCH rule, mirrored from
    # webhooks.update #124). The list/get paths already gate on the same
    # helper.
    return _action_read(
        action,
        await _monitor_name(db, org.id, action.monitor_id),
        reveal_secrets=can_reveal_credentials(
            membership.role, is_api_key=is_api_key_principal(request)
        ),
    )


@router.delete("/{action_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_action(
    action_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    action = await _get_org_action(db, org, action_id)
    await record_audit(
        db,
        org.id,
        "remediation.delete",
        resource_type="remediation_action",
        resource_id=action.id,
        actor_user_id=actor_id,
        metadata={"name": action.name},
        ip_address=ip_addr,
    )
    await db.delete(action)
    await db.commit()


@router.post("/{action_id}/test", response_model=RemediationTestResult)
async def test_action(
    action_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> RemediationTestResult:
    action = await _get_org_action(db, org, action_id)
    monitor_name = await _monitor_name(db, org.id, action.monitor_id) or "test-monitor"
    # A manual test always fires: cooldown is bypassed and the run is
    # recorded with incident_id NULL (no incident involved).
    run = await execute_remediation_action(
        db, action, incident_id=None, monitor_name=monitor_name
    )
    return RemediationTestResult(
        success=run.status == RUN_SUCCESS,
        status_code=run.response_code,
        error=run.error,
        duration_ms=run.duration_ms or 0,
    )


@router.get("/{action_id}/runs", response_model=list[RemediationRunRead])
async def list_runs(
    action_id: int,
    limit: int = Query(default=50, ge=1, le=200),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[RemediationRun]:
    action = await _get_org_action(db, org, action_id)
    rows = (
        await db.scalars(
            select(RemediationRun)
            .where(RemediationRun.action_id == action.id)
            .order_by(RemediationRun.id.desc())
            .limit(limit)
        )
    ).all()
    return list(rows)
