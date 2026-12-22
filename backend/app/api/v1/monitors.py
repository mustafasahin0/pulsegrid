"""Monitor CRUD, check-now, history, stats and V4.3 latency metrics.

V11.1: create and update also record a config revision (see
``app.api.v1.monitor_revisions``) — a PATCH that changes nothing
records no revision, so the history stays a change log.
"""
import json
import math
from collections.abc import Iterable
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_membership,
    get_current_org,
    is_api_key_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.api.v1.monitor_revisions import (
    changed_fields,
    monitor_snapshot,
    record_revision,
    revision_race_conflict,
    update_change_summary,
)
from app.core.billing import PLAN_CATALOG
from app.core.browser_steps import FILL_VALUE_MASK, MAX_BROWSER_STEPS
from app.core.database import get_db
from app.core.events import publish_org_event
from app.core.logging_config import set_correlation
from app.core.redact import (
    REDACTED_VALUE,
    can_reveal_credentials,
    redact_headers_json,
)
from app.core.remediation import run_remediation_from_events
from app.core.ssrf import (
    validate_dns_hostname,
    validate_http_url,
    validate_tcp_target,
)
from app.models import (
    BrowserRun,
    CheckResult,
    EscalationPolicy,
    Membership,
    Monitor,
    MonitorGroup,
    Organization,
    ProbeAgent,
)
from app.schemas import (
    DNS_DEFAULT_RECORD_TYPE,
    BrowserRunRead,
    CheckResultRead,
    FillStep,
    LatencyMetrics,
    MonitorBulkRequest,
    MonitorBulkResult,
    MonitorCreateRequest,
    MonitorMetrics,
    MonitorRead,
    MonitorStats,
    MonitorUpdateRequest,
    _valid_dns_hostname,
    _valid_grpc_method,
    _valid_host_port,
    _valid_tcp_target,
)
from app.worker import (
    _aggregate_results,
    apply_check_results,
    dispatch_alerts,
    fire_webhook,
    run_monitor_checks,
)

router = APIRouter(prefix="/monitors", tags=["monitors"])


async def _monitor_name_taken(
    db: AsyncSession, org_id: int, name: str, *, exclude_id: int | None = None
) -> bool:
    """True when another monitor in the org already uses ``name`` (Issue #180).

    The config-as-code importer resolves monitors by name, so duplicate names
    in one org make it update an arbitrary row. Same check-then-act probe as
    the #151 slug guards; the ``uq_monitors_org_name`` constraint (migration
    0063) is the real gate the handlers translate into a 409.
    """
    stmt = select(Monitor.id).where(Monitor.org_id == org_id, Monitor.name == name)
    if exclude_id is not None:
        stmt = stmt.where(Monitor.id != exclude_id)
    return await db.scalar(stmt) is not None


def _percentile(values: list[float], q: float) -> float | None:
    """Nearest-rank percentile (``q`` in 0-100); None for an empty sample.

    rank = ceil(q/100 * n), 1-based, clamped to [1, n]. Computed in Python
    so results are identical on SQLite (tests) and PostgreSQL (prod).
    """
    if not values:
        return None
    ordered = sorted(values)
    n = len(ordered)
    rank = min(max(math.ceil(q / 100 * n), 1), n)
    return float(ordered[rank - 1])


def _metrics_for(rows: Iterable[Any]) -> LatencyMetrics:
    """Latency/uptime metrics over (region, status, latency_ms) rows."""
    statuses: list[str] = []
    latencies: list[float] = []
    for _, status_, latency_ms in rows:
        statuses.append(status_)
        if latency_ms is not None:
            latencies.append(float(latency_ms))
    total = len(statuses)
    available = sum(1 for s in statuses if s in ("up", "degraded"))
    return LatencyMetrics(
        p50_ms=_percentile(latencies, 50),
        p95_ms=_percentile(latencies, 95),
        p99_ms=_percentile(latencies, 99),
        avg_ms=round(sum(latencies) / len(latencies), 2) if latencies else None,
        uptime_pct=round(100.0 * available / total, 2) if total else None,
        total_checks=total,
    )


async def _get_org_monitor(
    db: AsyncSession, org: Organization, monitor_id: int
) -> Monitor:
    monitor = await db.get(Monitor, monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return monitor


async def _check_escalation_policy(
    db: AsyncSession, org: Organization, policy_id: int
) -> None:
    """400 when the referenced escalation policy doesn't exist in this org."""
    exists = await db.scalar(
        select(EscalationPolicy.id).where(
            EscalationPolicy.id == policy_id,
            EscalationPolicy.org_id == org.id,
        )
    )
    if exists is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Escalation policy not found",
        )


async def _check_monitor_group(
    db: AsyncSession, org: Organization, group_id: int
) -> None:
    """400 when the referenced monitor group doesn't exist in this org."""
    exists = await db.scalar(
        select(MonitorGroup.id).where(
            MonitorGroup.id == group_id,
            MonitorGroup.org_id == org.id,
        )
    )
    if exists is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Monitor group not found",
        )


async def _check_probe_agent(
    db: AsyncSession, org: Organization, agent_id: int
) -> None:
    """404 when the referenced probe agent doesn't exist in this org (V16.2)."""
    exists = await db.scalar(
        select(ProbeAgent.id).where(
            ProbeAgent.id == agent_id,
            ProbeAgent.org_id == org.id,
        )
    )
    if exists is None:
        raise HTTPException(status_code=404, detail="Probe agent not found")


async def _attach_monitor_read_extras(
    db: AsyncSession, monitors: list[Monitor]
) -> list[Monitor]:
    """Stamp response-only MonitorRead fields onto each monitor.

    ``ssl_expiry_days`` comes from its latest check; ``probe_agent_name``
    (V16.2) is the assigned agent's name (null on cloud monitors). Both
    are response-only attributes (not mapped columns) that MonitorRead
    picks up via from_attributes — stamping them here avoids lazy
    relationship loads in async serialization. One query per stamp
    covers the whole list.
    """
    if not monitors:
        return monitors
    ids = [m.id for m in monitors]
    latest_ids = (
        select(func.max(CheckResult.id))
        .where(CheckResult.monitor_id.in_(ids))
        .group_by(CheckResult.monitor_id)
    )
    rows = (
        await db.execute(
            select(CheckResult.monitor_id, CheckResult.ssl_expiry_days).where(
                CheckResult.id.in_(latest_ids)
            )
        )
    ).all()
    latest = {monitor_id: days for monitor_id, days in rows}
    agent_ids = {m.probe_agent_id for m in monitors if m.probe_agent_id is not None}
    agent_names: dict[int, str] = {}
    if agent_ids:
        agent_rows = (
            await db.execute(
                select(ProbeAgent.id, ProbeAgent.name).where(
                    ProbeAgent.id.in_(agent_ids)
                )
            )
        ).all()
        agent_names = {agent_id: name for agent_id, name in agent_rows}
    for monitor in monitors:
        monitor.ssl_expiry_days = latest.get(monitor.id)
        monitor.probe_agent_name = (
            agent_names.get(monitor.probe_agent_id)
            if monitor.probe_agent_id is not None
            else None
        )
    return monitors


#: Credential-capable fields on a monitor read, each revealed or masked
#: independently (V17: ``udp_payload`` joins ``request_headers_json``;
#: V18: ``browser_steps`` — fill values may carry credentials).
_CREDENTIAL_FIELDS = ("request_headers_json", "udp_payload", "browser_steps")

#: The response-only mask for a withheld ``udp_payload`` (V17). A PATCH
#: carrying this exact value means "no change supplied" — see
#: :func:`_preserve_masked_udp_payload` — and a create carrying it is
#: refused, mirroring the masked-header rules (#380).
UDP_PAYLOAD_MASK = "***"


def _monitor_read(
    monitor: Monitor, *, reveal_fields: Iterable[str]
) -> MonitorRead:
    """Serialize a monitor row, masking credential fields not revealed.

    Issue #70: ``request_headers_json`` routinely carries credentials
    for the monitored target (the schema's own example is an
    ``X-API-Key`` secret). Member-facing reads (list/get) mask every
    value unless the caller is a *human* writer role, mirroring the
    alert-channel config pattern. V17 extends the same treatment to
    ``udp_payload``, which may likewise carry credentials.

    Issue #227: the ``WriterRole``-gated write responses come through
    here too rather than bypassing the helper with an unconditional
    reveal — ``create``/``update`` decide per field via
    :func:`_write_response_reveal`, and ``monitor_revisions.
    restore_revision`` applies the principal rule directly. Keeping one
    serializer means a credential field added to ``MonitorRead`` cannot
    be leaked by one endpoint that forgot to mask it.

    Reveal is decided *per field*: a caller that submitted only
    ``udp_payload`` sees the payload but never the stored header map,
    and vice versa. The mask is applied to the response object, never
    to the ORM row — writing it back would mark the live instance
    dirty and could persist the mask over the real credential.
    """
    read = MonitorRead.model_validate(monitor)
    if "request_headers_json" not in reveal_fields:
        read.request_headers_json = redact_headers_json(
            monitor.request_headers_json
        )
    # V17: a UDP payload may carry credentials for the monitored
    # target — mask it the same way for non-writer reads (the
    # mask is response-only; the row keeps the real value).
    if "udp_payload" not in reveal_fields and monitor.udp_payload is not None:
        read.udp_payload = UDP_PAYLOAD_MASK
    # V18: fill-step values may carry credentials — mask them for
    # non-writer reads (response-only; the stored row keeps real values).
    if "browser_steps" not in reveal_fields and read.browser_steps:
        read.browser_steps = [
            step.model_copy(update={"value": FILL_VALUE_MASK})
            if isinstance(step, FillStep)
            else step
            for step in read.browser_steps
        ]
    return read


def _write_response_reveal(
    request: Request,
    membership: Membership,
    submitted: Iterable[str],
) -> frozenset[str]:
    """Reveal policy for a writer-gated *write* response (issue #227).

    ``create`` and ``update`` used to pass ``reveal_secrets=True``
    unconditionally. Two independent leaks followed, and each condition
    below closes one:

    * **Principal.** :func:`~app.core.redact.can_reveal_credentials` is
      the single policy every surface shares, and a write endpoint is a
      surface. A ``write``-scoped API key resolves to a synthetic
      ``admin`` membership, so it passes the ``WriterRole`` gate here —
      but a key is a stored, shareable integration credential and must
      never harvest the org's *other* stored credentials. Masking keys
      on the reads (#70) was worth little while one PATCH revealed what
      the same key could not read on GET.
    * **Submitted.** The old justification — "they echo back credentials
      the caller itself just submitted" — only holds when the caller
      actually sent them. ``{"name": …}`` carries no headers, yet the
      response returned the monitor's whole stored header map, including
      secrets the caller never submitted. Requiring the field to be in
      ``model_fields_set`` (the same test
      ``MonitorUpdateRequest``'s validator applies at
      ``schemas.py``) means a response only ever echoes what the request
      carried.

    The decision is *per credential field* (V17): the returned set
    contains exactly the fields the request carried, so submitting
    ``udp_payload`` reveals the payload but never the stored header
    map, and submitting headers never reveals the payload.

    Revision ``restore`` has no request body, so its endpoint applies the
    principal rule alone — see ``monitor_revisions.restore_revision``.

    The mask stays response-only: :func:`_monitor_read` applies it to the
    serialized object and never to the ORM row, so a masked write
    response cannot persist ``********`` over the live credential.
    """
    if not can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    ):
        return frozenset()
    return frozenset(
        field for field in _CREDENTIAL_FIELDS if field in submitted
    )


# --- Issue #380: a masked header value means "no change supplied" -------------------
#
# The read side is deliberate and stays as it is: ``redact_headers_json``
# replaces *every* value in ``request_headers_json`` with the sentinel while
# keeping the keys, because header names are arbitrary and a deny-list of
# credential-ish names would be bypassed by the first non-standard one
# (``app/core/redact.py``). The defect is entirely write-side — a client that
# reads a monitor and writes the response body back unchanged was storing the
# literal ``********`` over every real header value, credential or not.
#
# The root cause is the same one #228 settled for the config-import surface
# (see ``config_as_code._guard_withheld_credentials`` and that module's
# ``test_issue228_config_import_masked_credential_clobber``), so the semantics
# are reproduced here rather than reinvented: matching the sentinel is what
# separates "the caller was not shown this value" from "this is the value the
# monitor should send".


def _parse_header_document(raw: str | None) -> dict[str, str] | None:
    """Parse a ``request_headers_json`` payload into a dict, else ``None``.

    ``None`` covers the absent/empty value *and* anything the write-side
    validator would already have rejected (corrupt JSON, a non-object
    payload), so a guard built on this helper can never turn a ``422`` into a
    ``500``. A corrupt *stored* row likewise reads as ``{}`` rather than
    raising — a write must not 500 on a row it is about to leave untouched.
    """
    if not raw:
        return None
    try:
        parsed = json.loads(raw)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _withheld_header_keys(parsed: dict[str, str] | None) -> list[str]:
    """Keys of *parsed* whose value is the redaction sentinel (#380).

    Naming the keys is not a disclosure and is deliberately the other half of
    the mask: the read side keeps them so a caller can still see which headers
    a monitor sends. No value is ever quoted.
    """
    if not parsed:
        return []
    return [key for key, value in parsed.items() if value == REDACTED_VALUE]


def _reject_masked_headers_on_create(body: MonitorCreateRequest) -> None:
    """Issue #380: refuse a sentinel submitted to ``POST /monitors``.

    A create has no stored row to preserve anything *from*, so a masked value
    here cannot mean "no change" — it can only mean the probe would send a
    literal star as its credential. That fails every check with no visible
    cause (the same reasoning ``config_as_code`` documents for the import
    path), so it is rejected instead of stored. The client is doing a
    read-modify-write against a *different* monitor, or hand-writing a body it
    never read; either way ``422`` names the keys and asks for the real
    values, which is recoverable in a way a silently-starred header is not.
    """
    withheld = _withheld_header_keys(_parse_header_document(body.request_headers_json))
    if not withheld:
        return
    raise HTTPException(
        status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
        detail=(
            "request_headers_json contains a masked credential value "
            f"({REDACTED_VALUE!r}) for {', '.join(withheld)}. A masked value "
            "means 'no change supplied' on update, where the stored value is "
            "preserved; a create has no stored value to preserve, so "
            "submitting one would send a literal placeholder as the header. "
            "Send the real value."
        ),
    )


def _reject_masked_udp_payload_on_create(body: MonitorCreateRequest) -> None:
    """V17: refuse the ``udp_payload`` mask sentinel on ``POST /monitors``.

    The mirror of :func:`_reject_masked_headers_on_create` for the scalar
    payload: a masked read response round-tripped into a create would
    store the literal ``"***"`` as the probe's payload, failing every
    check with no visible cause. A create has no stored value to
    preserve, so the sentinel can only mean "the caller never saw the
    real value" — reject it and ask for the real one.
    """
    if body.udp_payload == UDP_PAYLOAD_MASK:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                f"udp_payload is the masked placeholder ({UDP_PAYLOAD_MASK!r}). "
                "A masked value means 'no change supplied' on update, where "
                "the stored value is preserved; a create has no stored value "
                "to preserve, so submitting one would send a literal "
                "placeholder as the payload. Send the real value."
            ),
        )


def _preserve_masked_udp_payload(updates: dict[str, Any]) -> None:
    """V17: make a masked ``udp_payload`` mean "no change supplied" on PATCH.

    Mirrors :func:`_preserve_masked_headers`: a client that read a
    monitor without reveal permission sees ``"***"``, and writing that
    response body back must leave the stored payload untouched rather
    than store the literal placeholder. Dropping the key from
    ``updates`` also keeps ``changed_fields`` from filing a revision
    for a no-op read-modify-write. ``None`` still clears the column
    (the #135 convention) — only the sentinel means "no change".
    """
    if updates.get("udp_payload") == UDP_PAYLOAD_MASK:
        updates.pop("udp_payload", None)


def _preserve_masked_headers(
    updates: dict[str, Any], stored_raw: str | None
) -> list[str]:
    """Issue #380: make a masked header value mean "no change supplied" on PATCH.

    ``updates`` is the ``exclude_unset`` dump of the request body, so the
    field is only present when the client actually sent it. The guard is
    **per value**, not all-or-nothing: a document carrying real values next
    to masked ones still applies the real ones and keeps the stored value for
    each withheld key.

    Three shipped behaviours are deliberately preserved:

    * ``None`` / ``""`` mean "no headers" and still **clear** the column —
      ``test_issue135_explicit_null_patch_422`` rules that an explicit null is
      a legitimate clear, and reinterpreting it as "no change supplied" would
      be a silent regression of that documented convention. Only a masked
      value *inside a dict* means "no change".
    * When nothing supplied contradicts the stored row the field is **removed**
      from ``updates`` entirely, so the column is not rewritten. That keeps the
      ORM row clean and, because ``changed_fields`` is computed right after the
      setattr loop below, stops a read-modify-write from filing a
      ``MonitorRevision`` that differs from the stored snapshot — the revision
      history stays a change log, not an access log.
    * A **fully revealed** document (a human writer reading its own monitor)
      carries no sentinel, so it round-trips every credential unchanged.

    Returns the withheld key names; empty for an ordinary patch.
    """
    parsed = _parse_header_document(updates.get("request_headers_json"))
    withheld = _withheld_header_keys(parsed)
    if not withheld:
        return []
    stored = _parse_header_document(stored_raw) or {}
    preserved = dict(stored)
    for key, value in parsed.items():
        if value != REDACTED_VALUE:
            preserved[key] = value
    if preserved == stored:
        # Nothing supplied that the row does not already hold.
        updates.pop("request_headers_json", None)
    else:
        updates["request_headers_json"] = (
            json.dumps(preserved) if preserved else None
        )
    return withheld


@router.get("", response_model=list[MonitorRead])
async def list_monitors(
    request: Request,
    group_id: int | None = Query(default=None),
    tag: str | None = Query(default=None),
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[MonitorRead]:
    """V6.2: optional ``group_id`` / ``tag`` filters.

    ``group_id`` filters in SQL (indexed column); ``tag`` matches one tag
    exactly in Python — tags live in a JSON string column, and parsing per
    row keeps the match exact and dialect-independent.

    Issue #70: member-facing read — custom-header credentials are
    masked for everyone but a human writer role that configures them.
    """
    stmt = select(Monitor).where(Monitor.org_id == org.id)
    if group_id is not None:
        stmt = stmt.where(Monitor.group_id == group_id)
    monitors = list(
        (await db.scalars(stmt.order_by(Monitor.id))).all()
    )
    if tag is not None:
        monitors = [m for m in monitors if tag in m.tags]
    await _attach_monitor_read_extras(db, monitors)
    # A write-scoped key's synthetic membership is admin-equivalent for
    # WriterRole, but must not harvest stored target credentials (#70,
    # mirroring #69/#64).
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    reveal_fields = frozenset(_CREDENTIAL_FIELDS) if reveal_secrets else frozenset()
    return [_monitor_read(m, reveal_fields=reveal_fields) for m in monitors]


def _validate_browser_step_dicts(
    steps: list[dict[str, Any]], *, timeout_ms: int | None = None
) -> None:
    """V18: structural + SSRF validation of stored/patch step dicts.

    Mirrors ``_validate_browser_step_list`` in schemas.py for the
    dict-shaped values seen in ``update_monitor`` (``model_dump`` output
    or the ``Monitor.browser_steps`` property); raises 422 on violation.
    """
    if not steps:
        raise HTTPException(
            status_code=422,
            detail="Browser monitors require at least one step",
        )
    if len(steps) > MAX_BROWSER_STEPS:
        raise HTTPException(
            status_code=422,
            detail=f"Browser monitors support at most {MAX_BROWSER_STEPS} steps",
        )
    if not isinstance(steps[0], dict) or steps[0].get("action") != "goto":
        raise HTTPException(
            status_code=422,
            detail="The first browser step must be a goto step",
        )
    for step in steps:
        if not isinstance(step, dict):
            raise HTTPException(status_code=422, detail="Invalid browser step")
        action = step.get("action")
        if action == "goto":
            try:
                validate_http_url(step.get("url", ""))
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        if action == "fill" and step.get("value") == FILL_VALUE_MASK:
            raise HTTPException(
                status_code=422,
                detail='fill step value cannot be "***" (the masked '
                "placeholder); submit the real value",
            )
        if timeout_ms is not None and step.get("timeout_ms", 10000) > timeout_ms:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Each browser step timeout_ms must not exceed the "
                    "monitor's timeout_ms"
                ),
            )


def _browser_monitor_cap(org: Organization) -> int:
    """V18: per-plan browser-monitor cap; unknown plans fall back to free."""
    return PLAN_CATALOG.get(org.plan, PLAN_CATALOG["free"]).max_browser_monitors


async def _check_browser_cap(
    db: AsyncSession, org: Organization, *, exclude_id: int | None = None
) -> None:
    """400 when the org is already at its plan's browser-monitor cap."""
    cap = _browser_monitor_cap(org)
    query = (
        select(func.count())
        .select_from(Monitor)
        .where(Monitor.org_id == org.id, Monitor.monitor_type == "browser")
    )
    if exclude_id is not None:
        query = query.where(Monitor.id != exclude_id)
    count = await db.scalar(query)
    if count >= cap:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Browser monitor limit reached for plan (max {cap}). "
            "Upgrade your plan to add more.",
        )


@router.post(
    "", response_model=MonitorRead, status_code=status.HTTP_201_CREATED
)
async def create_monitor(
    request: Request,
    body: MonitorCreateRequest,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> Monitor:
    # Issue #78: serialize plan-quota enforcement per org. Lock the
    # Organization row for the lifetime of this transaction so concurrent
    # creates/imports block here instead of each reading the same
    # below-limit count and then all inserting — a READ COMMITTED race that
    # could push the org past ``max_monitors``. On SQLite (the test suite's
    # engine) ``FOR UPDATE`` compiles to a plain SELECT; there the re-count
    # below is what catches a concurrent commit.
    await db.execute(
        select(Organization.id)
        .where(Organization.id == org.id)
        .with_for_update()
    )
    count = await db.scalar(
        select(func.count()).select_from(Monitor).where(Monitor.org_id == org.id)
    )
    if count >= org.max_monitors:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Monitor limit reached for plan (max {org.max_monitors}). "
            "Upgrade your plan to add more.",
        )
    # V18: browser monitors additionally count toward the plan's
    # max_browser_monitors cap (free plans allow none).
    if body.monitor_type == "browser":
        await _check_browser_cap(db, org)
    # Issue #180: names identify monitors for the config importer and the
    # UI's name-keyed lookups — reject a duplicate instead of letting the
    # importer update an arbitrary row later.
    if await _monitor_name_taken(db, org.id, body.name):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A monitor with this name already exists in your organization",
        )
    if body.escalation_policy_id is not None:
        await _check_escalation_policy(db, org, body.escalation_policy_id)
    if body.group_id is not None:
        await _check_monitor_group(db, org, body.group_id)
    if body.probe_agent_id is not None:
        await _check_probe_agent(db, org, body.probe_agent_id)
    # Issue #380: a create cannot preserve anything, so a submitted sentinel
    # is refused rather than stored as the literal header the probe would send.
    _reject_masked_headers_on_create(body)
    # V17: same rule for the UDP payload mask sentinel.
    _reject_masked_udp_payload_on_create(body)
    monitor = Monitor(org_id=org.id, **body.model_dump())
    db.add(monitor)
    # The probe above is check-then-act: a concurrent create can commit the
    # same (org_id, name) between our SELECT and this flush. The unique
    # constraint (migration 0063) is the real gate — translate the violation
    # into the same 409 the probe raises. Capture ``org_id`` before the try:
    # ``rollback()`` expires ORM instances and reloading them would need a
    # greenlet sync that this async session cannot do.
    org_id = org.id
    try:
        await db.flush()  # assign PK so the audit row can reference it
    except IntegrityError:
        await db.rollback()
        winner = await db.scalar(
            select(Monitor.id).where(
                Monitor.org_id == org_id, Monitor.name == body.name
            )
        )
        if winner is None:
            # Not a name race — a genuine integrity failure stays visible.
            raise
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A monitor with this name already exists in your organization",
        ) from None
    # Issue #78 safety net: re-read the count now that this monitor is
    # staged. Under the org-row lock no competitor can commit between the
    # two reads, so this always agrees with the first; on engines without
    # row locks it catches a concurrent commit that landed after the first
    # count and aborts instead of exceeding the plan limit. ``staged``
    # includes this monitor, so the guard is ``>`` (not ``>=``): filling the
    # last slot (staged == max) is allowed, overflowing it is not.
    staged = await db.scalar(
        select(func.count()).select_from(Monitor).where(Monitor.org_id == org.id)
    )
    # Capture the limit before the rollback below expires the ORM row:
    # reading ``org.max_monitors`` after a rollback would lazy-reload it
    # outside a greenlet context (MissingGreenlet) on the error path.
    limit = org.max_monitors
    if staged > limit:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Monitor limit reached for plan (max {limit}). "
            "Upgrade your plan to add more.",
        )
    await record_audit(
        db,
        org.id,
        "monitor.create",
        resource_type="monitor",
        resource_id=monitor.id,
        actor_user_id=actor_id,
        metadata={"name": monitor.name, "method": monitor.method},
        ip_address=ip_addr,
    )
    # V11.1: version 1 — the initial configuration snapshot.
    # The one ``record_revision`` caller that needs no #186 conflict
    # mapping: ``monitor`` was created in this transaction, so its id is
    # new and no other request can hold a revision at version 1 for it.
    await record_revision(
        db,
        org.id,
        monitor,
        changed_by_id=actor_id,
        change_summary="Initial configuration",
    )
    await db.commit()
    await _attach_monitor_read_extras(db, [monitor])
    # Issue #227: a write response follows the same principal rule as
    # the reads, and only echoes a credential field this request
    # actually carried. A human caller that submitted headers still
    # gets them back; an API-key principal never does, whatever scope
    # it holds.
    return _monitor_read(
        monitor,
        reveal_fields=_write_response_reveal(
            request, membership, body.model_fields_set
        ),
    )


@router.post("/bulk", response_model=MonitorBulkResult)
async def bulk_monitors(
    body: MonitorBulkRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> MonitorBulkResult:
    """V6.2: one action over many monitors — pause / resume / assign_group /
    add_tag / delete. Every id must belong to the org (404 otherwise; there
    is no partial application). The whole batch commits in one transaction
    and is recorded as a single ``monitor.bulk`` audit row."""
    ids = list(dict.fromkeys(body.monitor_ids))  # dedupe, keep order
    monitors = list(
        (
            await db.scalars(
                select(Monitor).where(Monitor.org_id == org.id, Monitor.id.in_(ids))
            )
        ).all()
    )
    if len(monitors) != len(ids):
        raise HTTPException(status_code=404, detail="Monitor not found")
    if body.action == "assign_group" and body.group_id is not None:
        await _check_monitor_group(db, org, body.group_id)

    if body.action == "pause":
        for monitor in monitors:
            monitor.is_active = False
    elif body.action == "resume":
        for monitor in monitors:
            monitor.is_active = True
    elif body.action == "assign_group":
        # body.group_id None = ungroup (schema requires the key to be set).
        for monitor in monitors:
            monitor.group_id = body.group_id
    elif body.action == "add_tag":
        for monitor in monitors:
            merged = list(monitor.tags)
            for tag in body.tags or []:
                if tag not in merged:
                    merged.append(tag)
            monitor.tags = merged
    elif body.action == "delete":
        for monitor in monitors:
            await db.delete(monitor)

    metadata: dict[str, Any] = {
        "action": body.action,
        "count": len(monitors),
        "monitor_ids": ids,
    }
    if body.action == "assign_group":
        metadata["group_id"] = body.group_id
    elif body.action == "add_tag":
        metadata["tags"] = body.tags
    await record_audit(
        db,
        org.id,
        "monitor.bulk",
        resource_type="monitor",
        actor_user_id=actor_id,
        metadata=metadata,
        ip_address=ip_addr,
    )
    await db.commit()
    return MonitorBulkResult(action=body.action, affected=len(monitors))


@router.get("/{monitor_id}", response_model=MonitorRead)
async def get_monitor(
    request: Request,
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> MonitorRead:
    """Member-facing read — header credentials masked for non-writers (#70)."""
    set_correlation(org_id=org.id, monitor_id=monitor_id)
    monitor = await _get_org_monitor(db, org, monitor_id)
    await _attach_monitor_read_extras(db, [monitor])
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    reveal_fields = frozenset(_CREDENTIAL_FIELDS) if reveal_secrets else frozenset()
    return _monitor_read(monitor, reveal_fields=reveal_fields)


@router.patch("/{monitor_id}", response_model=MonitorRead)
async def update_monitor(
    request: Request,
    monitor_id: int,
    body: MonitorUpdateRequest,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    db: AsyncSession = Depends(get_db),
) -> Monitor:
    monitor = await _get_org_monitor(db, org, monitor_id)
    updates = body.model_dump(exclude_unset=True)
    # V15.1: validate against the *effective* row (patch over stored
    # values) — the schema alone cannot see a type/url switch that
    # leaves the other field untouched. Switching to DNS requires a
    # valid hostname target; switching away (or patching DNS fields on
    # a non-DNS monitor) clears the DNS fields to their defaults.
    effective_type = updates.get("monitor_type") or monitor.monitor_type
    effective_url = updates.get("url") or monitor.url
    if effective_type == "dns":
        if not _valid_dns_hostname(effective_url):
            raise HTTPException(
                status_code=422,
                detail=(
                    "DNS monitors require a valid hostname "
                    "(e.g. example.com — no spaces, port or path)"
                ),
            )
    else:
        updates["dns_record_type"] = DNS_DEFAULT_RECORD_TYPE
        updates["dns_expected_value"] = None
    # Issue #90: TCP targets are host:port, and the update schema can
    # only check one when the patch itself carries BOTH monitor_type=tcp
    # and a url. Two realistic patches therefore committed a target the
    # worker cannot parse (every later check reported "Invalid TCP
    # target" and opened incidents for a configuration error that
    # creation rejects with 422): a url-only patch on a stored TCP
    # monitor, and switching an http monitor to TCP with no url in the
    # patch (the stored http(s) URL became the target). Validate the
    # effective target here, mirroring the DNS check above.
    if effective_type == "tcp" and not _valid_tcp_target(effective_url):
        raise HTTPException(
            status_code=422,
            detail=(
                "TCP monitors require a host:port target "
                "(e.g. db.example.com:5432)"
            ),
        )
    # V17: gRPC / UDP effective-row validation, mirroring DNS/TCP
    # above. Switching to grpc needs a valid host:port *and* a valid
    # effective grpc_method (patch over stored); switching to udp
    # needs a valid host:port. Switching away (or to the other type)
    # clears the other type's fields to NULL.
    if effective_type == "grpc":
        if not _valid_host_port(effective_url):
            raise HTTPException(
                status_code=422,
                detail=(
                    "gRPC monitors require a host:port target "
                    "(e.g. api.example.com:443)"
                ),
            )
        effective_method = updates.get("grpc_method", monitor.grpc_method)
        if not _valid_grpc_method(effective_method):
            raise HTTPException(
                status_code=422,
                detail=(
                    "gRPC monitors require a grpc_method in "
                    '"Service/Method" form (e.g. health.v1.Health/Check)'
                ),
            )
        updates["udp_payload"] = None
        updates["udp_expected_response"] = None
    elif effective_type == "udp":
        if not _valid_host_port(effective_url):
            raise HTTPException(
                status_code=422,
                detail=(
                    "UDP monitors require a host:port target "
                    "(e.g. dns.example.com:53)"
                ),
            )
        updates["grpc_method"] = None
        updates["grpc_use_tls"] = None
    else:
        updates["grpc_method"] = None
        updates["grpc_use_tls"] = None
        updates["udp_payload"] = None
        updates["udp_expected_response"] = None
    # V18: browser effective-row validation (patch over stored values).
    # Switching to browser needs steps, a ≥60s interval, and exactly
    # ["us-east"] regions; step timeouts must fit the effective monitor
    # timeout and every goto URL is SSRF-checked here (the schema only
    # sees a patch-local timeout). Switching away clears browser_steps.
    if effective_type == "browser":
        effective_steps = updates.get("browser_steps", monitor.browser_steps)
        effective_interval = updates.get(
            "interval_seconds", monitor.interval_seconds
        )
        effective_regions = updates.get("regions", monitor.regions)
        effective_timeout = updates.get("timeout_ms", monitor.timeout_ms)
        if effective_steps is None:
            raise HTTPException(
                status_code=422,
                detail="Browser monitors require at least one step",
            )
        _validate_browser_step_dicts(
            effective_steps, timeout_ms=effective_timeout
        )
        if effective_interval < 60:
            raise HTTPException(
                status_code=422,
                detail="Browser monitors require an interval of at least 60 seconds",
            )
        if list(effective_regions or []) != ["us-east"]:
            raise HTTPException(
                status_code=422,
                detail='Browser monitors currently run only in "us-east"',
            )
    else:
        updates["browser_steps"] = None
    if effective_type == "browser" and monitor.monitor_type != "browser":
        # Issue #78 pattern (create): serialize browser-cap enforcement
        # per org so concurrent switches cannot overshoot the cap.
        await db.execute(
            select(Organization.id)
            .where(Organization.id == org.id)
            .with_for_update()
        )
        await _check_browser_cap(db, org, exclude_id=monitor.id)
    # V16.2: validate the *effective* assignment (patch over stored
    # values) — DNS monitors cannot be agent-assigned (422), whether
    # the patch assigns an agent to a DNS monitor or switches an
    # assigned monitor to DNS; a non-null agent must exist in the org
    # (404). An explicit null probe_agent_id clears the assignment.
    effective_agent_id = updates.get("probe_agent_id", monitor.probe_agent_id)
    if effective_type in ("dns", "grpc", "udp", "browser") and effective_agent_id is not None:
        raise HTTPException(
            status_code=422,
            detail=(
                f"{effective_type.upper()} monitors cannot be assigned "
                "to a probe agent (only http/tcp monitors can in V16)"
            ),
        )
    if updates.get("probe_agent_id") is not None:
        await _check_probe_agent(db, org, updates["probe_agent_id"])
    # Issue #62 (SSRF), re-validated against the *effective* (type,
    # url, assignment) row: a url-only patch on a stored monitor must
    # not smuggle a private target past the schema (which cannot see
    # stored state), and CLEARING an assignment on a private-target
    # monitor must not return it to cloud execution unguarded.
    # V16.4 fix: agent-assigned monitors are exempt — the trusted
    # runner executes them, the cloud worker never fetches them.
    # Trigger parity with #91: only patches touching url or the
    # assignment are re-validated (unrelated patches on legacy rows
    # stay untouched).
    # Issue #96 (SSRF): dns joins the same re-validation — the cloud
    # worker resolves its target, and a dns monitor can never carry an
    # agent assignment, so ``effective_agent_id`` is always None here.
    if effective_agent_id is None and (
        "url" in updates or "probe_agent_id" in updates
    ):
        try:
            if effective_type in ("http", "browser"):
                validate_http_url(effective_url)
            elif effective_type in ("tcp", "grpc", "udp"):
                # V17: grpc/udp share the TCP host:port SSRF guard.
                validate_tcp_target(effective_url)
            elif effective_type == "dns":
                validate_dns_hostname(effective_url)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    if updates.get("escalation_policy_id") is not None:
        await _check_escalation_policy(db, org, updates["escalation_policy_id"])
    if updates.get("group_id") is not None:
        await _check_monitor_group(db, org, updates["group_id"])
    # Issue #180: renaming onto a name another monitor in the org already
    # holds would recreate the duplicate the config importer cannot
    # disambiguate. (``MonitorUpdateRequest`` rejects an explicit-null name
    # — #135 — so ``updates["name"]`` is always a non-empty str here.)
    name_contested = "name" in updates and updates["name"] != monitor.name
    if name_contested and await _monitor_name_taken(
        db, monitor.org_id, updates["name"], exclude_id=monitor.id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A monitor with this name already exists in your organization",
        )
    # Issue #380: resolve a masked header value to "no change supplied"
    # *before* the snapshot/setattr loop, so a preserved field is dropped from
    # ``updates`` and ``changed_fields`` below never sees it. A read-modify-write
    # of a monitor a client may not reveal credentials for therefore leaves the
    # row — and the revision history — exactly as it was.
    _preserve_masked_headers(updates, monitor.request_headers_json)
    # V17: a masked udp_payload in the patch means "no change supplied".
    _preserve_masked_udp_payload(updates)
    # V11.1: snapshot before/after; a PATCH that changes nothing records
    # no revision (the history stays a change log, not an access log).
    before = monitor_snapshot(monitor)
    for field, value in updates.items():
        setattr(monitor, field, value)
    changed = changed_fields(before, monitor_snapshot(monitor))
    # Same race as create: a concurrent rename can commit the contested name
    # between the probe and this write — ``record_revision`` autoflushes, so
    # the try spans it and the commit. ``org_id``/``monitor_id`` are captured
    # before the try: ``rollback()`` expires ORM instances.
    org_id = org.id
    contested_name = updates["name"] if name_contested else None
    # Issue #186: the version this request will try to write, captured as a
    # plain tuple before the try — ``rollback()`` below expires ORM
    # instances, and the re-probe needs the number, not the object.
    revision_attempt: tuple[int, int] | None = None
    try:
        if changed:
            revision = await record_revision(
                db,
                org.id,
                monitor,
                changed_by_id=actor_id,
                change_summary=update_change_summary(changed),
            )
            revision_attempt = (monitor_id, revision.version)
        await db.commit()
    except IntegrityError:
        await db.rollback()
        if contested_name is not None:
            winner = await db.scalar(
                select(Monitor.id).where(
                    Monitor.org_id == org_id,
                    Monitor.name == contested_name,
                    Monitor.id != monitor_id,
                )
            )
            if winner is not None:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="A monitor with this name already exists in your organization",
                ) from None
        # Issue #186: a concurrent PATCH/restore can commit the same
        # ``max(version) + 1`` between the unlocked read and this commit;
        # ``uq_monitor_revisions_monitor_version`` (migration 0066) rejects
        # it, and without this branch the rejection is a bare 500.
        if revision_attempt is not None:
            conflict = await revision_race_conflict(db, revision_attempt)
            if conflict is not None:
                raise conflict from None
        # Neither race — a genuine integrity failure stays visible.
        raise
    await _attach_monitor_read_extras(db, [monitor])
    # Issue #227: like create, but the "submitted" test is what matters
    # most here — a PATCH that only renames the monitor must not echo
    # the stored header map back at a caller that never sent it.
    return _monitor_read(
        monitor,
        reveal_fields=_write_response_reveal(
            request, membership, body.model_fields_set
        ),
    )


@router.delete("/{monitor_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_monitor(
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    monitor = await _get_org_monitor(db, org, monitor_id)
    await record_audit(
        db,
        org.id,
        "monitor.delete",
        resource_type="monitor",
        resource_id=monitor.id,
        actor_user_id=actor_id,
        metadata={"name": monitor.name},
        ip_address=ip_addr,
    )
    await db.delete(monitor)
    await db.commit()


@router.post("/{monitor_id}/check-now", response_model=CheckResultRead)
async def check_now(
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> CheckResult:
    """Run one synthetic check per region immediately and record the results.

    V4.3: every per-region row is persisted (visible via /history); the
    response carries the aggregated worst-region outcome.

    V16.4 fix: agent-assigned monitors are rejected (422) — check-now
    executes cloud-side, which would (a) duplicate the agent's
    execution and (b) turn a save-time-SSRF-exempt private assigned
    target into a cloud-side fetch vector. Assigned monitors are
    checked by their agent; poll/post via /probe-agents/me/* instead.
    """
    monitor = await _get_org_monitor(db, org, monitor_id)
    if monitor.probe_agent_id is not None:
        raise HTTPException(
            status_code=422,
            detail=(
                "Monitor is assigned to a probe agent and is executed "
                "by it; cloud check-now is unavailable for assigned "
                "monitors (the agent polls and posts results)"
            ),
        )
    async with httpx.AsyncClient() as client:
        results = await run_monitor_checks(client, monitor)
    events = await apply_check_results(db, monitor, results)
    await db.commit()
    # Notify alert channels (Slack/email) on incident open/resolve transitions.
    await dispatch_alerts(db, org.id, events)
    # Deliver signed webhooks for any transitions this check caused (V5.3).
    for event_name, payload in events.webhook_events:
        await fire_webhook(db, org.id, event_name, payload)
    # Issue #115: fire enabled remediation actions for incidents this check
    # opened, matching the worker's ``_process_monitor`` and probe-agent
    # ingestion order (webhooks -> alerts -> remediation -> live events).
    # Without it a check-now-opened incident silently skipped every
    # configured action, and permanently so: ``apply_check_results`` only
    # opens an incident when none is already open, so later worker cycles
    # never re-emit ``incident.opened``.
    await run_remediation_from_events(db, org.id, events.webhook_events)
    # Stream the outcome to connected dashboards (no-op when Redis is down).
    for event_name, payload in events.live_events:
        await publish_org_event(org.id, event_name, payload)
    # Issue #192: ``_aggregate_results`` stamps the aggregate with the WORST
    # region's own persisted row id (the results carry ids after
    # ``apply_check_results`` committed), so the response id resolves via
    # /history to a row whose region/status/error match the body. It used to
    # be overridden with ``results[0].id`` — the FIRST region's row — which
    # contradicted the aggregate whenever the first region was not the worst.
    aggregate = _aggregate_results(results)
    return aggregate


@router.get("/{monitor_id}/history", response_model=list[CheckResultRead])
async def monitor_history(
    monitor_id: int,
    limit: int = Query(default=100, ge=1, le=1000),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[CheckResult]:
    await _get_org_monitor(db, org, monitor_id)
    result = await db.scalars(
        select(CheckResult)
        .where(CheckResult.monitor_id == monitor_id)
        .order_by(CheckResult.checked_at.desc())
        .limit(limit)
    )
    return list(result.all())


@router.get("/{monitor_id}/browser-runs", response_model=list[BrowserRunRead])
async def monitor_browser_runs(
    monitor_id: int,
    limit: int = Query(default=50, ge=1, le=100),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[BrowserRunRead]:
    """V18: recent browser runs for a monitor (readable by any member).

    Step results never carry fill values, and the screenshot blob is
    deliberately not serialized here — fetch it through the gated
    screenshot endpoint instead.
    """
    await _get_org_monitor(db, org, monitor_id)
    rows = list(
        (
            await db.scalars(
                select(BrowserRun)
                .where(BrowserRun.monitor_id == monitor_id)
                .order_by(BrowserRun.ran_at.desc(), BrowserRun.id.desc())
                .limit(limit)
            )
        ).all()
    )
    return [_browser_run_read(row) for row in rows]


def _browser_run_read(row: BrowserRun) -> BrowserRunRead:
    return BrowserRunRead(
        id=row.id,
        monitor_id=row.monitor_id,
        status=row.status,
        total_duration_ms=row.total_duration_ms,
        step_results=row.step_results,
        error_message=row.error_message,
        screenshot_available=row.screenshot_png is not None,
        ran_at=row.ran_at,
    )


@router.get("/{monitor_id}/browser-runs/{run_id}/screenshot")
async def monitor_browser_run_screenshot(
    request: Request,
    monitor_id: int,
    run_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    db: AsyncSession = Depends(get_db),
) -> StreamingResponse:
    """V18: failure screenshot for a browser run (writers only).

    Screenshots are secret-bearing (page content may show filled
    credentials), so API-key principals are rejected even when they hold
    a writer role, and the response is ``private, no-store``.
    """
    if is_api_key_principal(request):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Screenshots are not available via API keys",
        )
    await _get_org_monitor(db, org, monitor_id)
    row = await db.get(BrowserRun, run_id)
    if row is None or row.monitor_id != monitor_id or row.org_id != org.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    if row.screenshot_png is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Not found")
    return StreamingResponse(
        BytesIO(row.screenshot_png),
        media_type="image/png",
        headers={"Cache-Control": "private, no-store"},
    )


@router.get("/{monitor_id}/stats", response_model=MonitorStats)
async def monitor_stats(
    monitor_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> MonitorStats:
    monitor = await _get_org_monitor(db, org, monitor_id)
    since = datetime.now(UTC) - timedelta(hours=24)
    rows = (
        (
            await db.execute(
                select(
                    CheckResult.status,
                    func.count(),
                    func.avg(CheckResult.latency_ms),
                    # Issue #191: non-NULL latency count per status — the
                    # weight for that group's AVG (which skips NULLs itself).
                    func.count(CheckResult.latency_ms),
                )
                .where(
                    CheckResult.monitor_id == monitor_id,
                    CheckResult.checked_at >= since,
                )
                .group_by(CheckResult.status)
            )
        )
        .unique()
        .all()
    )
    up = sum(count for status_, count, _, _ in rows if status_ == "up")
    down = sum(count for status_, count, _, _ in rows if status_ == "down")
    degraded = sum(count for status_, count, _, _ in rows if status_ == "degraded")
    total = up + down + degraded
    # Issue #191: weight each per-status average by how many checks in that
    # group actually carry a latency. COUNT(latency_ms) skips NULLs exactly
    # like SQL AVG, so sum(avg*n)/sum(n) is the true overall mean over
    # non-NULL latencies — the same figure the /metrics endpoint reports —
    # instead of an unweighted mean in which one rare extreme-latency check
    # (typically a down timeout) can dominate the average (100 up @ 10 ms +
    # 1 down @ 1000 ms used to report 505.0 ms instead of 19.8 ms).
    weighted = [
        (avg, n_latency)
        for _status, _count, avg, n_latency in rows
        if avg is not None and n_latency
    ]
    avg_latency = (
        round(sum(avg * n for avg, n in weighted) / sum(n for _, n in weighted), 2)
        if weighted
        else None
    )
    return MonitorStats(
        monitor_id=monitor_id,
        total_checks=total,
        up_checks=up,
        down_checks=down,
        degraded_checks=degraded,
        # Degraded checks still count as available for uptime purposes.
        uptime_percent=round(100.0 * (up + degraded) / total, 2) if total else 100.0,
        avg_latency_ms=avg_latency,
        last_status=monitor.last_status,
    )


@router.get("/{monitor_id}/metrics", response_model=MonitorMetrics)
async def monitor_metrics(
    monitor_id: int,
    days: int = Query(default=7, ge=1, le=90),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> MonitorMetrics:
    """V4.3: p50/p95/p99 latency & uptime over the last N days.

    Reported overall (all regions pooled) and per probe region.
    """
    # _get_org_monitor also enforces org ownership (404 otherwise).
    await _get_org_monitor(db, org, monitor_id)
    since = datetime.now(UTC) - timedelta(days=days)
    rows = (
        await db.execute(
            select(
                CheckResult.region,
                CheckResult.status,
                CheckResult.latency_ms,
            ).where(
                CheckResult.monitor_id == monitor_id,
                CheckResult.checked_at >= since,
            )
        )
    ).all()
    by_region: dict[str, list[Any]] = {}
    for row in rows:
        by_region.setdefault(row.region or "us-east", []).append(row)
    return MonitorMetrics(
        monitor_id=monitor_id,
        days=days,
        generated_at=datetime.now(UTC),
        overall=_metrics_for(rows),
        regions={
            region: _metrics_for(region_rows)
            for region, region_rows in sorted(by_region.items())
        },
    )
