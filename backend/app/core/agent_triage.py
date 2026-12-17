"""Agentic incident triage: bounded telemetry tools + human-approved actions.

One :class:`~app.models.models.AgentInvestigation` is one triage run against
one incident. A run is **synchronous, bounded and read-only**: it executes a
fixed sequence of telemetry tools over rows already scoped to the caller's
org, records every tool's outcome as an
:class:`~app.models.models.AgentInvestigationStep` so the conclusion is
auditable, synthesizes a root-cause hypothesis, and *proposes* follow-up
actions (:class:`~app.models.models.AgentProposedAction`) that an
``owner``/``admin`` must approve before anything is written. The agent never
mutates production state on its own — that boundary is the feature.

Four invariants shape this module:

* **No fastapi import.** ``app/core/`` holds domain services, not HTTP
  handlers (only ``core/request_body.py`` reaches for fastapi, and only for
  ASGI types). Failures are signalled with the :class:`AgentTriageError`
  subclasses below — the same shape as ``core.ssrf.SSRFBlocked`` — and
  ``app/api/v1/agent_triage.py`` maps them to status codes.
* **Org scoping in the query, not in a post-filter.** Every read filters on
  ``org_id`` directly (the column is denormalised onto all three agent
  tables for exactly this) or through an already-org-scoped parent.
  ``IncidentRunbookRun`` and ``CheckResult`` are the two tables with no
  ``org_id``; both are reached only through an org-scoped incident or
  monitor, never by primary key alone.
* **Bounded, redacted evidence.** The step trace is a member-facing surface
  (``member`` role can read it), so every value passes through
  :func:`_scrub_evidence` — URLs stripped with ``core.redact.strip_urls``,
  secret-named keys masked with ``core.redact.REDACTED_VALUE`` — and every
  collection is length-capped. The evidence is *designed* to carry only
  derived, non-identifying facts (counts, status codes, latencies, ids,
  org-internal names, truncated scrubbed error text); redaction is defence
  in depth, not the only line of defence.
* **The LLM key never leaves the process.** ``AGENT_LLM_API_KEY`` is read
  from settings into a request header and nowhere else: never logged, never
  stored on a row, never put in a proposal payload, and never embedded in
  an error string (a ``fallback_reason`` carries an exception *type name* or
  a short HTTP/parse reason, never ``str(exc)`` — httpx messages can embed
  the request URL and an auth failure can echo the credential).

The configured endpoint is operator-controlled and still passes the SSRF
guard before it is called, exactly like every other outbound target
(``.claude/rules/security-and-tenancy.md`` §3).
"""

import json
import logging
import time
from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import redact, ssrf
from app.core.config import settings
from app.models import (
    ActionItem,
    AgentInvestigation,
    AgentInvestigationStep,
    AgentProposedAction,
    AnomalyEvent,
    CheckResult,
    Deployment,
    Incident,
    IncidentRunbookRun,
    IncidentUpdate,
    Monitor,
    MonitorDependency,
    Organization,
    Runbook,
    ServiceMonitor,
)

logger = logging.getLogger("pulsegrid.core.agent_triage")

# --- Bounds -------------------------------------------------------------------------
# Every number below exists so one triage run cannot turn into an unbounded
# read or an unbounded write. They are deliberately small: this is a
# human-triggered diagnostic, not a report generator.

CHECK_HISTORY_LIMIT = 10  # check results read per run
# How far back a check result can explain an incident. Deliberately the same
# horizon as ``ANOMALY_WINDOW_HOURS`` below: both reads answer "what did this
# monitor look like *before* the incident began?", so one triage run must not
# describe two different causal periods (#415).
CHECK_WINDOW_HOURS = 24
RECENT_DETAIL_LIMIT = 5  # per-check rows echoed into the step evidence
DEPLOYMENT_WINDOW_HOURS = 6  # how far back a deployment can explain an incident
DEPLOYMENT_LIMIT = 5
DEPENDENCY_LIMIT = 20
ANOMALY_WINDOW_HOURS = 24
ANOMALY_LIMIT = 5
RECURRENCE_WINDOW_DAYS = 30
RECURRENCE_ID_LIMIT = 5
RUNBOOK_SCAN_LIMIT = 50
RUNBOOK_EVIDENCE_LIMIT = 10

EVIDENCE_MAX_ITEMS = 12  # cap on any list/dict echoed into evidence
EVIDENCE_STRING_MAX = 400  # cap on any single string in evidence
EVIDENCE_MAX_DEPTH = 4
STEP_SUMMARY_MAX = 400
SUMMARY_MAX = 4000
HYPOTHESIS_MAX = 4000
PROPOSAL_TITLE_MAX = 255
PROPOSAL_RATIONALE_MAX = 1000
EXECUTION_RESULT_MAX = 1000
ACTION_DESCRIPTION_MAX = 4000
INCIDENT_MESSAGE_MAX = 2000

CONFIDENCE_MIN = 35
CONFIDENCE_MAX = 95
MAX_PROPOSALS = 4

LLM_RESPONSE_MAX_BYTES = 64 * 1024
LLM_EVIDENCE_MAX_CHARS = 12000
LLM_MODEL_MAX_LENGTH = 128
LLM_TEXT_MAX = 4000

# Key names whose *value* is masked rather than echoed. Deliberately specific:
# a bare "key" would also mask innocuous evidence fields, and the evidence is
# built from derived facts, so an over-broad mask would only hide signal.
_SENSITIVE_KEY_PARTS = (
    "token",
    "secret",
    "password",
    "passwd",
    "apikey",
    "api_key",
    "authorization",
    "cookie",
    "credential",
    "private_key",
    "ingest_token",
)

# --- Domain errors ------------------------------------------------------------------
# Mapped to HTTP status codes by app/api/v1/agent_triage.py. Core modules in
# this repo do not raise HTTPException (see the module docstring), so the
# engine signals what went wrong and the router decides what it looks like.


class AgentTriageError(Exception):
    """Base for agent-triage execution failures the router maps to HTTP."""


class AgentActionConflict(AgentTriageError):
    """The proposal was already decided — the caller gets a 409."""


class AgentActionTargetMissing(AgentTriageError):
    """The proposal's target row is gone from this org — 404."""


class AgentActionInvalid(AgentTriageError):
    """The proposal's payload or target is inconsistent — 422.

    The engine has already stamped the action ``failed`` with a sanitized
    reason before raising, so the router commits that stamp and the decision
    is visible on the proposal instead of vanishing with the rollback.
    """


class AgentActionUnsupported(AgentTriageError):
    """No executor is registered for the proposal's ``action_type`` — 422."""


# --- Tool plumbing ------------------------------------------------------------------


@dataclass(slots=True)
class _ToolResult:
    """One tool's outcome, persisted as an :class:`AgentInvestigationStep`.

    ``status`` is ``completed``, ``skipped`` (the tool's precondition was
    absent — a heartbeat incident has no monitor to inspect) or ``failed``
    (the tool raised; the run continues, because one broken telemetry source
    must not abort triage).
    """

    status: str
    summary: str
    evidence: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class _ToolContext:
    """Everything a tool may read, and the results collected so far.

    Tools are read-only against ``db`` except for the synthesizer, which
    stamps the parent investigation row. Nothing here commits: the router
    owns the transaction so the investigation, its steps, its proposals and
    the audit row land together.
    """

    db: AsyncSession
    org: Organization
    incident: Incident
    investigation: AgentInvestigation
    results: dict[str, _ToolResult]


@dataclass(slots=True)
class _LlmOutcome:
    """Result of one LLM synthesis attempt.

    ``reason`` is always sanitized — an exception type name or a short
    fixed string — because it is stored on a member-readable row.
    """

    ok: bool
    summary: str = ""
    hypothesis: str = ""
    confidence: int = 0
    model: str | None = None
    reason: str = ""


@dataclass(slots=True)
class ActionOutcome:
    """What an approved proposal did, so the router can finish the side effects.

    ``execution_result`` is the short human-readable record stamped onto the
    proposal row, and ``executed_resource_id`` the id of whatever row the
    action created or reused (so the UI can deep-link to it).

    There is deliberately no notification fan-out here: the triage note is
    written as an *internal* incident update (``is_public=False``), so
    approving a proposal never publishes machine-authored text to the public
    status page and never queues subscriber rows.
    """

    action: AgentProposedAction
    execution_result: str = ""
    executed_resource_id: int | None = None


def _iso(value: datetime | None) -> str | None:
    """Serialize a timestamp for evidence; ``None`` stays ``None``.

    SQLite hands back naive datetimes, so this emits whatever the dialect
    produced and the frontend's ``parseIso`` re-anchors it to UTC.
    """
    return value.isoformat() if value is not None else None


def _clip(text: str | None, limit: int) -> str:
    """Coerce to a bounded string without ever raising on odd input."""
    if text is None:
        return ""
    if not isinstance(text, str):
        text = str(text)
    return text[:limit]


def _is_sensitive_key(key: Any) -> bool:
    lowered = str(key).lower()
    return any(part in lowered for part in _SENSITIVE_KEY_PARTS)


def _scrub_evidence(value: Any, *, depth: int = 0) -> Any:
    """Bound and redact one evidence value before it is persisted.

    Three layers, applied to every string and every container key:

    1. **Secret-named values are masked**, not copied. The mask is
       ``redact.REDACTED_VALUE`` — the shared sentinel — so
       ``redact.is_redacted`` recognises it and a later round-trip cannot
       mistake a mask for real data. ``redact.redacted_value_keys`` is the
       *detector* half of that contract (issue #371), not a masker, so this
       masks directly instead of routing through it.
    2. **URLs are stripped** from every string with ``redact.strip_urls``.
       A monitor's stored ``error_message`` and any exception text can carry
       a credential-bearing destination, and this trace is readable by a
       ``member``.
    3. **Everything is length- and depth-capped**, so a hand-edited or
       unusually large row cannot inflate a list response.
    """
    if depth >= EVIDENCE_MAX_DEPTH:
        return "[depth-limit]"
    if isinstance(value, Mapping):
        scrubbed: dict[str, Any] = {}
        for index, (key, item) in enumerate(value.items()):
            if index >= EVIDENCE_MAX_ITEMS:
                scrubbed["..."] = "[truncated]"
                break
            name = _clip(key, 64)
            scrubbed[name] = (
                redact.REDACTED_VALUE
                if _is_sensitive_key(key)
                else _scrub_evidence(item, depth=depth + 1)
            )
        return scrubbed
    if isinstance(value, (list, tuple, set)):
        items = list(value)
        bounded = [_scrub_evidence(item, depth=depth + 1) for item in items[:EVIDENCE_MAX_ITEMS]]
        if len(items) > EVIDENCE_MAX_ITEMS:
            bounded.append("[truncated]")
        return bounded
    if isinstance(value, str):
        return _clip(redact.strip_urls(value), EVIDENCE_STRING_MAX) or ""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    return _clip(value, EVIDENCE_STRING_MAX)


def _evidence_json(evidence: Mapping[str, Any]) -> str:
    """Serialize scrubbed evidence; an empty trace still stores ``{}``."""
    return json.dumps(_scrub_evidence(dict(evidence)), separators=(",", ":"), default=str)


# --- Telemetry tools ----------------------------------------------------------------
# Each tool takes the shared context and returns a bounded result. They are
# pure readers: none of them writes, and none of them raises for a missing
# precondition — an absent precondition is a ``skipped`` step, which is
# information, not a failure.


async def _org_monitor(ctx: _ToolContext) -> Monitor | None:
    """The incident's monitor, scoped to this org, or ``None``.

    ``Incident.monitor_id`` is nullable by design (heartbeat and external
    incidents carry none), and the monitor may have been deleted since the
    incident opened — both read as "no monitor to inspect" rather than an
    error.
    """
    if ctx.incident.monitor_id is None:
        return None
    return await ctx.db.scalar(
        select(Monitor).where(
            Monitor.id == ctx.incident.monitor_id,
            Monitor.org_id == ctx.org.id,
        )
    )


async def _tool_monitor_checks(ctx: _ToolContext) -> _ToolResult:
    """Read the check results that could have caused this incident.

    Narrowed to the closed interval ``[started_at - CHECK_WINDOW_HOURS,
    started_at]`` exactly like :func:`_tool_deployments` (#411) and
    :func:`_tool_anomalies_and_recurrence` (#413): telemetry that post-dates
    an incident cannot explain it. The narrowing matters more here than
    anywhere else in the trace, because ``window`` and ``status_counts`` are
    the only inputs to the "full outage of this service" and "the cause is
    likely local to this service" hypotheses and to the ``down`` confidence
    bonus — reading the newest rows "as of now" made every check taken after
    the incident into evidence *about* it (#415).

    Present state is not lost by the narrowing, so the query is bounded
    outright rather than split into a windowed aggregate plus a separate
    current read: ``monitor_id`` / ``monitor_name`` / ``monitor_type`` /
    ``monitor_last_status`` come from the org-scoped :class:`Monitor` row,
    not from the check rows, so the step still reports how the monitor looks
    now while the causal numbers describe the incident's own window. Every
    other field in the evidence is derived from ``rows`` and feeds either
    the deterministic synthesis or the model trace, so none of them is a
    present-state read that would be wrong to bound.
    """
    monitor = await _org_monitor(ctx)
    if monitor is None:
        return _ToolResult(
            "skipped",
            "No monitor attached to this incident (heartbeat or external), so "
            "there is no check history to read.",
            {"monitor_id": None},
        )
    if ctx.incident.started_at is None:
        # Defensive: ``Incident.started_at`` is non-nullable with a
        # ``server_default``, so a persisted incident always has one. Guarded
        # anyway, and guarded the same way the sibling tools guard it, because
        # without an anchor there is no window to bound the read by and no
        # basis for a causal claim.
        return _ToolResult(
            "skipped",
            "The incident has no start time, so there is no window to bound "
            "the check history by.",
            {
                "monitor_id": monitor.id,
                "monitor_name": monitor.name,
                "monitor_last_status": monitor.last_status,
            },
        )
    # Anchored exactly like ``_tool_deployments``: SQLite hands back naive
    # datetimes, so the incident start is re-anchored to UTC before the
    # arithmetic or the comparison, or the bound is dialect-dependent.
    started = ctx.incident.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=UTC)
    window_start = started - timedelta(hours=CHECK_WINDOW_HOURS)
    rows = (
        (
            await ctx.db.execute(
                select(
                    CheckResult.status,
                    CheckResult.region,
                    CheckResult.latency_ms,
                    CheckResult.status_code,
                    CheckResult.error_message,
                    CheckResult.assertion_error,
                    CheckResult.checked_at,
                )
                .where(
                    # ``monitor`` came from ``_org_monitor``, which filters on
                    # the caller's ``org_id``, and ``check_results`` carries no
                    # ``org_id`` of its own — so this predicate is the whole of
                    # the tenant boundary for this table. Keep it; never widen
                    # the read to a bare ``monitor_id`` lookup elsewhere.
                    CheckResult.monitor_id == monitor.id,
                    # Closed interval anchored on the incident start. Closed
                    # at ``started`` rather than strict, because the worker
                    # stamps ``Incident.started_at`` *from* a check result's
                    # ``checked_at`` (``worker.py`` monitor-down and SSL
                    # incident creation), so the row at the start instant is
                    # the check that opened the incident — the single most
                    # causally relevant one, and the one a strict ``<`` would
                    # drop. The strict bound in the recurrence predicate does
                    # not apply here: that count feeds an ordinal claim
                    # ("matches N *earlier* incident(s)") which ``<=`` would
                    # falsify, whereas nothing in this tool's narrative counts
                    # checks that came strictly before the start.
                    CheckResult.checked_at >= window_start,
                    CheckResult.checked_at <= started,
                )
                .order_by(CheckResult.checked_at.desc(), CheckResult.id.desc())
                .limit(CHECK_HISTORY_LIMIT)
            )
        )
        .all()
    )
    status_counts: dict[str, int] = {}
    for row in rows:
        status_counts[row[0]] = status_counts.get(row[0], 0) + 1
    latencies = [row[2] for row in rows if row[2] is not None]
    latest_error = ""
    for row in rows:
        detail = row[4] or row[5]
        if detail:
            latest_error = f"{row[0]}: {detail}"
            break
    down = status_counts.get("down", 0)
    degraded = status_counts.get("degraded", 0)
    up = status_counts.get("up", 0)
    evidence: dict[str, Any] = {
        "monitor_id": monitor.id,
        "monitor_name": monitor.name,
        "monitor_type": monitor.monitor_type,
        # Present state, read off the monitor row — deliberately NOT derived
        # from ``rows``, so it stays "as of now" while everything below
        # describes the window before the incident.
        "monitor_last_status": monitor.last_status,
        "check_window_hours": CHECK_WINDOW_HOURS,
        "window": len(rows),
        "status_counts": status_counts,
        "max_latency_ms": max(latencies) if latencies else None,
        "latest_error": latest_error,
        "recent": [
            {
                "status": row[0],
                "region": row[1],
                "latency_ms": row[2],
                "status_code": row[3],
                "checked_at": _iso(row[6]),
            }
            for row in rows[:RECENT_DETAIL_LIMIT]
        ],
    }
    if not rows:
        return _ToolResult(
            "completed",
            f"No check results for '{monitor.name}' in the "
            f"{CHECK_WINDOW_HOURS}h before the incident.",
            evidence,
        )
    return _ToolResult(
        "completed",
        f"Last {len(rows)} checks on '{monitor.name}' before the incident: "
        f"{down} down, {degraded} degraded, {up} up.",
        evidence,
    )


async def _tool_deployments(ctx: _ToolContext) -> _ToolResult:
    """Correlate recent deployments with the incident start time.

    Reuses the deployments router's proven cross-dialect window: SQLite hands
    back naive datetimes, so a naive ``started_at`` is re-anchored to UTC
    before the arithmetic or the comparison is dialect-dependent.
    """
    if ctx.incident.started_at is None:
        return _ToolResult(
            "skipped", "The incident has no start time, so there is no window to search.", {}
        )
    started = ctx.incident.started_at
    if started.tzinfo is None:
        started = started.replace(tzinfo=UTC)
    window_start = started - timedelta(hours=DEPLOYMENT_WINDOW_HOURS)

    stmt = select(Deployment).where(
        Deployment.org_id == ctx.org.id,
        # Closed interval anchored on the incident start — the same window
        # the deployments correlate endpoint enforces: a release that landed
        # *after* the incident began did not cause it (#411).
        Deployment.deployed_at >= window_start,
        Deployment.deployed_at <= started,
    )
    if ctx.incident.monitor_id is not None:
        # Narrow to the deployments that could have caused *this* monitor's
        # incident: those scoped to one of its services, plus the org-wide
        # ones (``service_id IS NULL``). Same narrowing as the deployments
        # correlate endpoint, so the two never disagree.
        service_ids = list(
            await ctx.db.scalars(
                select(ServiceMonitor.service_id).where(
                    ServiceMonitor.monitor_id == ctx.incident.monitor_id
                )
            )
        )
        if service_ids:
            stmt = stmt.where(
                or_(
                    Deployment.service_id.is_(None),
                    Deployment.service_id.in_(service_ids),
                )
            )
        else:
            stmt = stmt.where(Deployment.service_id.is_(None))

    deployments = (
        (
            await ctx.db.scalars(
                stmt.order_by(Deployment.deployed_at.desc(), Deployment.id.desc()).limit(
                    DEPLOYMENT_LIMIT
                )
            )
        )
        .unique()
        .all()
    )
    deployment_rows: list[dict[str, Any]] = []
    for row in deployments:
        deployed_at = row.deployed_at
        if deployed_at is not None and deployed_at.tzinfo is None:
            # Same dialect re-anchor as the window math above, so a naive
            # SQLite timestamp subtracts from `started` instead of raising.
            deployed_at = deployed_at.replace(tzinfo=started.tzinfo)
        deployment_rows.append(
            {
                "deployment_id": row.id,
                "version": row.version,
                "environment": row.environment,
                "status": row.status,
                "deployed_at": _iso(row.deployed_at),
                "minutes_before_incident": (
                    int((started - deployed_at).total_seconds() // 60)
                    if deployed_at is not None
                    else None
                ),
            }
        )
    evidence: dict[str, Any] = {
        "window_hours": DEPLOYMENT_WINDOW_HOURS,
        "deployment_count": len(deployments),
        "deployments": deployment_rows,
    }
    if not deployments:
        return _ToolResult(
            "completed",
            f"No deployment in the {DEPLOYMENT_WINDOW_HOURS}h before the incident.",
            evidence,
        )
    newest = deployments[0]
    return _ToolResult(
        "completed",
        f"{len(deployments)} deployment(s) landed in the "
        f"{DEPLOYMENT_WINDOW_HOURS}h before the incident; most recent is "
        f"'{newest.version}' in {newest.environment}.",
        evidence,
    )


async def _tool_dependencies(ctx: _ToolContext) -> _ToolResult:
    """Check whether an upstream dependency explains this monitor's failure.

    Upstream only: ``monitor_id`` depends on ``depends_on_monitor_id``, so a
    failing upstream is a *cause* for this incident, while a failing
    downstream is collateral. The incident's own
    ``suppressed_by_dependency`` flag is echoed too — it records the
    creation-time cause the worker stamped (issue #142/#280).
    """
    monitor = await _org_monitor(ctx)
    if monitor is None:
        return _ToolResult(
            "skipped",
            "No monitor attached, so there is no dependency graph to walk.",
            {},
        )
    upstream_ids = list(
        await ctx.db.scalars(
            select(MonitorDependency.depends_on_monitor_id)
            .where(
                MonitorDependency.org_id == ctx.org.id,
                MonitorDependency.monitor_id == monitor.id,
            )
            .limit(DEPENDENCY_LIMIT)
        )
    )
    upstreams = (
        (
            await ctx.db.execute(
                select(
                    Monitor.id,
                    Monitor.name,
                    Monitor.last_status,
                    Monitor.is_active,
                )
                .where(Monitor.org_id == ctx.org.id, Monitor.id.in_(upstream_ids))
                .order_by(Monitor.id)
            )
        )
        .all()
        if upstream_ids
        else ()
    )
    failing = [row for row in upstreams if row[2] in ("down", "degraded")]
    evidence: dict[str, Any] = {
        "upstream_count": len(upstreams),
        "failing_upstream_count": len(failing),
        "failing_upstream": [
            {"monitor_id": row[0], "name": row[1], "last_status": row[2]}
            for row in failing
        ],
        "incident_suppressed_by_dependency": bool(
            ctx.incident.suppressed_by_dependency
        ),
    }
    if not upstreams:
        return _ToolResult(
            "completed",
            f"'{monitor.name}' has no upstream dependencies recorded.",
            evidence,
        )
    if not failing:
        return _ToolResult(
            "completed",
            f"All {len(upstreams)} upstream dependency monitor(s) are healthy.",
            evidence,
        )
    return _ToolResult(
        "completed",
        f"{len(failing)} of {len(upstreams)} upstream monitor(s) are not "
        f"healthy: {', '.join(row[1] for row in failing[:RUNBOOK_EVIDENCE_LIMIT])}.",
        evidence,
    )


async def _tool_anomalies_and_recurrence(ctx: _ToolContext) -> _ToolResult:
    """Look for anomaly-rule hits and prior incidents with this fingerprint."""
    monitor = await _org_monitor(ctx)
    if monitor is None and not ctx.incident.fingerprint:
        return _ToolResult(
            "skipped",
            "No monitor and no recurrence fingerprint, so there is nothing to "
            "correlate against.",
            {},
        )
    evidence: dict[str, Any] = {
        "anomaly_window_hours": ANOMALY_WINDOW_HOURS,
        "anomaly_count": 0,
        "anomalies": [],
        "recurrence_window_days": RECURRENCE_WINDOW_DAYS,
        "recurrence_count": 0,
        "prior_incident_ids": [],
    }

    if monitor is not None and ctx.incident.started_at is not None:
        # Anchored exactly like ``_tool_deployments``: SQLite hands back naive
        # datetimes, so the incident start is re-anchored to UTC before the
        # arithmetic or the comparison, or the bound is dialect-dependent.
        started = ctx.incident.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        since = started - timedelta(hours=ANOMALY_WINDOW_HOURS)
        anomalies = (
            (
                await ctx.db.scalars(
                    select(AnomalyEvent)
                    .where(
                        AnomalyEvent.org_id == ctx.org.id,
                        AnomalyEvent.monitor_id == monitor.id,
                        # Closed interval anchored on the incident start — the
                        # same window ``_tool_deployments`` enforces, for the
                        # same reason: evidence that post-dates the incident
                        # cannot explain it. An anomaly rule is only ever
                        # evaluated on demand, so a hit recorded *while* this
                        # incident was live is a symptom of the running
                        # incident, not a latency/error-rate shift that
                        # preceded it (#413). Counting it fed the
                        # "preceded the incident" hypothesis and its
                        # confidence bonus with an event that could not have
                        # come first.
                        AnomalyEvent.detected_at >= since,
                        AnomalyEvent.detected_at <= started,
                    )
                    .order_by(AnomalyEvent.detected_at.desc(), AnomalyEvent.id.desc())
                    .limit(ANOMALY_LIMIT)
                )
            )
            .unique()
            .all()
        )
        evidence["anomaly_count"] = len(anomalies)
        evidence["anomalies"] = [
            {
                "event_id": row.id,
                "z_score": row.z_score,
                "observed_value": row.observed_value,
                "baseline_mean": row.baseline_mean,
                "status": row.status,
                "detected_at": _iso(row.detected_at),
            }
            for row in anomalies
        ]

    if ctx.incident.fingerprint and ctx.incident.started_at is not None:
        started = ctx.incident.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=UTC)
        recurrence_since = started - timedelta(days=RECURRENCE_WINDOW_DAYS)
        predicate = [
            Incident.org_id == ctx.org.id,
            Incident.fingerprint == ctx.incident.fingerprint,
            Incident.id != ctx.incident.id,
            # Bounded above as well as below (#413). This count feeds the
            # "matches N *earlier* incident(s) by fingerprint ... a known
            # recurring pattern rather than a new failure mode" hypothesis and
            # its confidence bonus, so a same-fingerprint incident that started
            # AFTER this one must never be counted: it is not earlier, and
            # triaging an old incident against recurrences that post-date it
            # can dismiss a genuinely novel failure mode.
            #
            # Strictly ``<`` where ``_tool_deployments`` uses ``<=``: a release
            # landing at the incident's start instant can still have caused it,
            # whereas a same-fingerprint incident sharing that exact instant is
            # simultaneous rather than earlier — and, the fingerprint hashing
            # source plus title tokens, most plausibly a second record of this
            # same event. "Prior" has to mean prior.
            Incident.started_at >= recurrence_since,
            Incident.started_at < started,
        ]
        evidence["recurrence_count"] = (
            await ctx.db.scalar(
                select(func.count()).select_from(Incident).where(*predicate)
            )
        ) or 0
        evidence["prior_incident_ids"] = list(
            await ctx.db.scalars(
                select(Incident.id)
                .where(*predicate)
                .order_by(Incident.started_at.desc(), Incident.id.desc())
                .limit(RECURRENCE_ID_LIMIT)
            )
        )

    parts: list[str] = []
    if evidence["anomaly_count"]:
        parts.append(f"{evidence['anomaly_count']} anomaly event(s) in the window")
    if evidence["recurrence_count"]:
        parts.append(
            f"{evidence['recurrence_count']} prior incident(s) share this fingerprint "
            f"in {RECURRENCE_WINDOW_DAYS} days"
        )
    if not parts:
        return _ToolResult(
            "completed",
            "No anomaly events and no recurring incidents found for this window.",
            evidence,
        )
    return _ToolResult("completed", "; ".join(parts) + ".", evidence)


async def _tool_match_runbooks(ctx: _ToolContext) -> _ToolResult:
    """Find this org's runbooks that are relevant to the incident's monitor.

    Runbooks carry no severity or tag matcher (that is ``RoutingRule``), so
    relevance is their ``trigger_monitor_id`` — the same signal the worker's
    auto-attach uses. ``IncidentRunbookRun`` has no ``org_id`` column; it is
    reached through the already-org-scoped ``incident_id``, never by primary
    key alone.
    """
    monitor = await _org_monitor(ctx)
    if monitor is None:
        return _ToolResult(
            "skipped",
            "No monitor attached, and runbooks are matched by their trigger "
            "monitor, so there is nothing to match.",
            {},
        )
    runbooks = (
        (
            await ctx.db.scalars(
                select(Runbook)
                .where(
                    Runbook.org_id == ctx.org.id,
                    Runbook.trigger_monitor_id == monitor.id,
                )
                .order_by(Runbook.id)
                .limit(RUNBOOK_SCAN_LIMIT)
            )
        )
        .unique()
        .all()
    )
    attached = set(
        await ctx.db.scalars(
            select(IncidentRunbookRun.runbook_id).where(
                IncidentRunbookRun.incident_id == ctx.incident.id
            )
        )
    )
    candidates = [row for row in runbooks if row.id not in attached]
    evidence: dict[str, Any] = {
        "candidate_count": len(candidates),
        "already_attached_count": len(runbooks) - len(candidates),
        "runbooks": [
            {
                "runbook_id": row.id,
                "name": row.name,
                "auto_attach": bool(row.auto_attach),
                "already_attached": row.id in attached,
            }
            for row in runbooks[:RUNBOOK_EVIDENCE_LIMIT]
        ],
    }
    if not runbooks:
        return _ToolResult(
            "completed",
            f"No runbook is configured to trigger on '{monitor.name}'.",
            evidence,
        )
    return _ToolResult(
        "completed",
        f"{len(runbooks)} runbook(s) trigger on '{monitor.name}' "
        f"({len(candidates)} not yet attached).",
        evidence,
    )


# --- Synthesis -----------------------------------------------------------------------


@dataclass(slots=True)
class _Signals:
    """The flat facts the synthesizer reasons over, gathered from the trace.

    Kept separate from the evidence dicts so the narrative and the confidence
    score read one shape instead of reaching into nested JSON that a future
    tool may restructure.
    """

    monitor_name: str | None = None
    check_window: int = 0
    down: int = 0
    degraded: int = 0
    deployments: int = 0
    newest_deployment: str | None = None
    newest_deployment_environment: str | None = None
    upstream_total: int = 0
    upstream_failing: list[str] = field(default_factory=list)
    anomaly_count: int = 0
    peak_z_score: float | None = None
    recurrence_count: int = 0


def _collect_signals(ctx: _ToolContext) -> _Signals:
    """Flatten the collected tool results into :class:`_Signals`."""
    signals = _Signals()
    checks = ctx.results.get("inspect_monitor_checks")
    if checks is not None and checks.status == "completed":
        counts = checks.evidence.get("status_counts") or {}
        signals.monitor_name = checks.evidence.get("monitor_name")
        signals.check_window = int(checks.evidence.get("window") or 0)
        signals.down = int(counts.get("down") or 0)
        signals.degraded = int(counts.get("degraded") or 0)
    deployments = ctx.results.get("correlate_deployments")
    if deployments is not None and deployments.status == "completed":
        rows = deployments.evidence.get("deployments") or []
        signals.deployments = int(deployments.evidence.get("deployment_count") or 0)
        if rows:
            signals.newest_deployment = rows[0].get("version")
            signals.newest_deployment_environment = rows[0].get("environment")
    dependencies = ctx.results.get("check_dependencies")
    if dependencies is not None and dependencies.status == "completed":
        signals.upstream_total = int(dependencies.evidence.get("upstream_count") or 0)
        signals.upstream_failing = [
            str(row.get("name"))
            for row in dependencies.evidence.get("failing_upstream") or []
            if row.get("name")
        ]
    anomalies = ctx.results.get("detect_anomalies_and_recurrence")
    if anomalies is not None and anomalies.status == "completed":
        signals.anomaly_count = int(anomalies.evidence.get("anomaly_count") or 0)
        signals.recurrence_count = int(anomalies.evidence.get("recurrence_count") or 0)
        z_scores = [
            row.get("z_score")
            for row in anomalies.evidence.get("anomalies") or []
            if isinstance(row.get("z_score"), (int, float))
        ]
        if z_scores:
            signals.peak_z_score = max(abs(float(z)) for z in z_scores)
    return signals


def _deterministic_synthesis(
    incident: Incident, signals: _Signals
) -> tuple[str, str, int]:
    """Zero-config heuristic synthesis — always available, never fails.

    Returns ``(summary, root_cause_hypothesis, confidence)``. The confidence
    is the engine's stated confidence, clamped to
    :data:`CONFIDENCE_MIN`..:data:`CONFIDENCE_MAX`: a run always has *some*
    telemetry (it always has the incident row), so the floor is not zero, and
    no combination of heuristics is evidence enough to claim certainty.
    """
    subject = signals.monitor_name or "the incident's monitor"
    sentences = [
        f"Incident '{incident.title}' is {incident.status} at "
        f"{incident.severity} severity."
    ]
    if signals.check_window:
        # "Before the incident", not "the last N checks": since #415 these
        # counts are the windowed read anchored on ``started_at``, so the
        # sentence has to say which checks it is counting.
        sentences.append(
            f"Of the {signals.check_window} checks on '{subject}' before the "
            f"incident, {signals.down} failed and "
            f"{signals.degraded} were degraded."
        )
    elif signals.monitor_name:
        sentences.append(
            f"'{signals.monitor_name}' has no check history in the examined window."
        )
    if signals.deployments:
        sentences.append(
            f"{signals.deployments} deployment(s) landed in the "
            f"{DEPLOYMENT_WINDOW_HOURS}h before the incident, most recently "
            f"'{signals.newest_deployment}' in "
            f"{signals.newest_deployment_environment}."
        )
    if signals.upstream_total:
        if signals.upstream_failing:
            sentences.append(
                f"{len(signals.upstream_failing)} of {signals.upstream_total} "
                f"upstream monitor(s) are unhealthy: "
                f"{', '.join(signals.upstream_failing[:RUNBOOK_EVIDENCE_LIMIT])}."
            )
        else:
            sentences.append(
                f"All {signals.upstream_total} upstream monitor(s) are healthy."
            )
    if signals.anomaly_count:
        peak = (
            f" (peak z-score {signals.peak_z_score:.1f})"
            if signals.peak_z_score is not None
            else ""
        )
        sentences.append(
            f"{signals.anomaly_count} anomaly event(s) were detected for this "
            f"monitor in the {ANOMALY_WINDOW_HOURS}h before the incident"
            f"{peak}."
        )
    if signals.recurrence_count:
        sentences.append(
            f"{signals.recurrence_count} prior incident(s) share this "
            f"fingerprint in the {RECURRENCE_WINDOW_DAYS} days before this "
            f"incident."
        )

    if signals.upstream_failing:
        hypothesis = (
            f"Upstream dependency monitor(s) "
            f"{', '.join(signals.upstream_failing[:RUNBOOK_EVIDENCE_LIMIT])} "
            f"are unhealthy while '{subject}' is affected, so the outage is "
            f"most likely downstream of that dependency rather than inside "
            f"this service."
        )
        confidence = 60
    elif signals.newest_deployment:
        hypothesis = (
            f"Release '{signals.newest_deployment}' "
            f"({signals.newest_deployment_environment}) landed inside the "
            f"{DEPLOYMENT_WINDOW_HOURS}h before the incident and this monitor "
            f"is covered by that service, so a bad release is the leading "
            f"suspect until the deployment is ruled out."
        )
        confidence = 65
    elif signals.check_window and signals.down == signals.check_window:
        hypothesis = (
            f"Every check in the examined window failed for '{subject}', which "
            f"points at a full outage of this service rather than a partial "
            f"degradation; deployment and dependency evidence did not "
            f"corroborate an external cause."
        )
        confidence = 55
    elif signals.anomaly_count:
        hypothesis = (
            f"'{subject}' tripped anomaly rules "
            f"{signals.anomaly_count} time(s) in the "
            f"{ANOMALY_WINDOW_HOURS}h before the incident, so a latency or "
            f"error-rate shift preceded the incident and is worth correlating "
            f"with the change history."
        )
        confidence = 50
    elif signals.check_window and (signals.down or signals.degraded):
        hypothesis = (
            f"'{subject}' is failing some checks "
            f"({signals.down} down, {signals.degraded} degraded) without a "
            f"correlated deployment or upstream failure, so the cause is "
            f"likely local to this service."
        )
        confidence = 45
    elif signals.recurrence_count:
        hypothesis = (
            f"This incident matches {signals.recurrence_count} earlier "
            f"incident(s) by fingerprint, so it is a known recurring pattern "
            f"rather than a new failure mode."
        )
        confidence = 45
    else:
        hypothesis = (
            "No corroborating telemetry signal was found for this incident in "
            "the examined window, so the root cause is still unknown; widen "
            "the investigation manually."
        )
        confidence = CONFIDENCE_MIN

    if signals.deployments and not signals.upstream_failing:
        confidence += 15
    if signals.anomaly_count:
        confidence += min(15, signals.anomaly_count * 8)
    if signals.recurrence_count:
        confidence += min(10, signals.recurrence_count * 5)
    if signals.check_window and signals.down:
        confidence += min(15, signals.down * 5)
    confidence = max(CONFIDENCE_MIN, min(CONFIDENCE_MAX, confidence))

    return _clip(" ".join(sentences), SUMMARY_MAX), _clip(hypothesis, HYPOTHESIS_MAX), confidence


_LLM_SYSTEM_PROMPT = (
    "You are a site-reliability triage assistant inside PulseGrid, an uptime "
    "monitoring SaaS. You are given a bounded, already-redacted telemetry "
    "trace for one incident. Reply with a single JSON object and nothing "
    "else, using exactly these keys: \"summary\" (2-4 sentences of plain "
    "prose describing what the trace shows), \"root_cause_hypothesis\" (1-3 "
    "sentences naming the most likely cause and the evidence for it), and "
    "\"confidence_score\" (an integer 0-100 for that hypothesis). Never "
    "invent telemetry that is not in the trace, never include URLs, tokens, "
    "hostnames or credentials, and never propose commands or run "
    "remediation: follow-up actions are decided by a human elsewhere."
)

_SYNTHESIZE_TOOL = "synthesize_triage"


def _llm_user_prompt(
    ctx: _ToolContext, det_summary: str, det_hypothesis: str
) -> str:
    """Serialize the trace for the model, dropping steps that do not fit.

    The trace is already scrubbed by :func:`_scrub_evidence` at persistence
    time, but this prompt is built from the in-memory results, so it scrubs
    again here — the model's reply is stored verbatim-ish and must never
    carry a credential even if a future tool starts echoing raw text.
    """
    base: dict[str, Any] = {
        "incident": {
            "id": ctx.incident.id,
            "title": _clip(ctx.incident.title, 255),
            "severity": ctx.incident.severity,
            "status": ctx.incident.status,
            "started_at": _iso(ctx.incident.started_at),
            "acknowledged": ctx.incident.acknowledged_at is not None,
            "suppressed_by_dependency": bool(
                ctx.incident.suppressed_by_dependency
            ),
        },
        "deterministic_baseline": {
            "summary": det_summary,
            "root_cause_hypothesis": det_hypothesis,
        },
    }
    serialized_base = json.dumps(base, separators=(",", ":"), default=str)
    remaining = LLM_EVIDENCE_MAX_CHARS - len(serialized_base)
    trace: dict[str, Any] = {}
    for name, result in ctx.results.items():
        if name == _SYNTHESIZE_TOOL:
            continue
        entry = json.dumps(
            _scrub_evidence(
                {
                    "status": result.status,
                    "summary": result.summary,
                    "evidence": result.evidence,
                }
            ),
            separators=(",", ":"),
            default=str,
        )
        if len(entry) > remaining:
            # Never truncate mid-JSON: a step that does not fit is dropped,
            # so the model always receives well-formed input.
            continue
        trace[name] = json.loads(entry)
        remaining -= len(entry)
    base["tool_trace"] = trace
    return json.dumps(base, separators=(",", ":"), default=str)


async def _read_bounded(response: httpx.Response, max_bytes: int) -> bytes | None:
    """Consume a streaming response, giving up (``None``) past *max_bytes*.

    ``httpx``'s default ``post``/``request`` helpers buffer the whole body,
    so a slow-trickling or oversized reply from the configured endpoint
    would hold the request open and grow memory without bound. Streaming
    with a hard cap keeps the read bounded; the caller closes the response.
    """
    chunks: list[bytes] = []
    total = 0
    async for chunk in response.aiter_bytes():
        total += len(chunk)
        if total > max_bytes:
            return None
        chunks.append(chunk)
    return b"".join(chunks)


def _first_json_object(text: str) -> dict[str, Any] | None:
    """Parse the first JSON object in *text*, tolerating fences and prose.

    OpenAI-compatible endpoints do not all honour ``response_format``, and
    some wrap the object in a markdown fence, so the reply is scanned rather
    than assumed to be bare JSON.
    """
    start = text.find("{")
    while start != -1:
        try:
            parsed, _end = json.JSONDecoder().raw_decode(text[start:])
        except ValueError:
            start = text.find("{", start + 1)
            continue
        if isinstance(parsed, dict):
            return parsed
        start = text.find("{", start + 1)
    return None


def _clean_llm_text(value: Any) -> str:
    """Bound and URL-strip one string field of the model's reply."""
    if not isinstance(value, str):
        return ""
    return _clip(redact.strip_urls(value.strip()), LLM_TEXT_MAX)


def _make_llm_client(timeout: httpx.Timeout) -> httpx.AsyncClient:
    """The single outbound seam for the inference endpoint.

    A factory rather than an inline ``httpx.AsyncClient(...)`` so tests can
    substitute a transport without opening a socket — the same convention as
    ``app.core.remediation._make_client``.
    """
    return httpx.AsyncClient(timeout=timeout)


async def _call_llm(ctx: _ToolContext, det_summary: str, det_hypothesis: str) -> _LlmOutcome:
    """One synthesis attempt against the configured OpenAI-compatible endpoint.

    Never raises: every failure mode returns ``_LlmOutcome(ok=False,
    reason=<sanitized>)`` so the caller can fall back deterministically. The
    reason is an exception *type name* or a short fixed string — never
    ``str(exc)`` — because it is persisted on a member-readable row and httpx
    messages can embed the request URL while an auth failure can echo the
    credential.

    The configured URL passes the save-time SSRF guard *and* the DNS-pinning
    path (``ssrf.pin_http_url``), which re-resolves the host, validates the
    resolved address, and sends the request to that IP with the original
    ``Host`` header — closing the rebinding window between validation and
    connect. Redirects are **not** followed: an operator-configured inference
    endpoint has no reason to redirect, and following one would hop to a
    destination that was never validated.
    """
    url = settings.agent_llm_api_url.strip()
    key = settings.agent_llm_api_key.strip()
    if not url or not key:
        # Defensive: the caller already checked agent_llm_configured.
        return _LlmOutcome(ok=False, reason="not_configured")
    try:
        ssrf.validate_http_url(url)
        pinned_url, host_header, sni_hostname = await ssrf.pin_http_url(url)
    except ssrf.SSRFBlocked:
        return _LlmOutcome(ok=False, reason="ssrf_blocked")
    except ValueError:
        return _LlmOutcome(ok=False, reason="invalid_url")

    payload = {
        "model": (settings.agent_llm_model.strip() or "gpt-4o-mini"),
        "messages": [
            {"role": "system", "content": _LLM_SYSTEM_PROMPT},
            {
                "role": "user",
                "content": _llm_user_prompt(ctx, det_summary, det_hypothesis),
            },
        ],
        "temperature": 0.2,
        "response_format": {"type": "json_object"},
    }
    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if host_header is not None:
        headers["Host"] = host_header
    timeout = httpx.Timeout(max(1.0, float(settings.agent_llm_timeout_seconds)))

    try:
        async with _make_llm_client(timeout) as client:
            request = client.build_request(
                "POST",
                pinned_url,
                headers=headers,
                json=payload,
                extensions={"sni_hostname": sni_hostname} if sni_hostname else None,
            )
            response = await client.send(request, stream=True, follow_redirects=False)
            try:
                if response.status_code != 200:
                    return _LlmOutcome(
                        ok=False, reason=f"http_error:{response.status_code}"
                    )
                raw = await _read_bounded(response, LLM_RESPONSE_MAX_BYTES)
            finally:
                await response.aclose()
    except Exception as exc:  # noqa: BLE001 - deliberately broad, see docstring
        logger.warning(
            "agent triage LLM synthesis failed (org=%s investigation=%s): %s",
            ctx.org.id,
            ctx.investigation.id,
            type(exc).__name__,
        )
        return _LlmOutcome(ok=False, reason=type(exc).__name__)

    if raw is None:
        return _LlmOutcome(ok=False, reason="response_too_large")
    try:
        data = json.loads(raw.decode("utf-8", "replace"))
    except (ValueError, UnicodeDecodeError):
        return _LlmOutcome(ok=False, reason="unparseable_response")
    if not isinstance(data, dict):
        return _LlmOutcome(ok=False, reason="unparseable_response")
    try:
        content = data["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return _LlmOutcome(ok=False, reason="unparseable_response")
    if not isinstance(content, str):
        return _LlmOutcome(ok=False, reason="unparseable_response")
    parsed = _first_json_object(content)
    if parsed is None:
        return _LlmOutcome(ok=False, reason="unparseable_response")

    summary = _clean_llm_text(parsed.get("summary"))
    hypothesis = _clean_llm_text(parsed.get("root_cause_hypothesis"))
    confidence = parsed.get("confidence_score")
    if not summary or not hypothesis or isinstance(confidence, bool) or not isinstance(
        confidence, (int, float)
    ):
        return _LlmOutcome(ok=False, reason="invalid_llm_payload")
    model = data.get("model")
    return _LlmOutcome(
        ok=True,
        summary=_clip(summary, SUMMARY_MAX),
        hypothesis=_clip(hypothesis, HYPOTHESIS_MAX),
        confidence=max(0, min(100, int(confidence))),
        model=_clip(model, LLM_MODEL_MAX_LENGTH) if isinstance(model, str) else None,
    )


def _build_proposals(
    ctx: _ToolContext, signals: _Signals, hypothesis: str, confidence: int
) -> list[dict[str, Any]]:
    """Turn the collected facts into 1-4 typed proposals.

    Bounded and ordered: acknowledge, post-update, create-action-item,
    attach-runbook. The runbook proposal is capped at one so a monitor with
    many runbooks cannot flood the approval queue. Every payload is
    re-validated by the executor against the live org rows — nothing here is
    trusted at approval time.
    """
    incident = ctx.incident
    resolved = incident.status == "resolved"
    proposals: list[dict[str, Any]] = []

    if incident.acknowledged_at is None and not resolved:
        proposals.append(
            {
                "action_type": "acknowledge_incident",
                "title": "Acknowledge this incident",
                "rationale": _clip(
                    "The incident is still unacknowledged, so no owner is "
                    "currently on record for it.",
                    PROPOSAL_RATIONALE_MAX,
                ),
                "payload": {},
            }
        )

    if not resolved:
        proposals.append(
            {
                "action_type": "post_incident_update",
                "title": "Post the triage summary to the incident timeline",
                "rationale": _clip(
                    "Records what the agent found on the incident timeline so "
                    "the next responder does not repeat the investigation.",
                    PROPOSAL_RATIONALE_MAX,
                ),
                "payload": {"message": _clip(hypothesis, INCIDENT_MESSAGE_MAX)},
            }
        )

    if signals.upstream_failing:
        # Name the failing dependency as well as the affected monitor: the
        # follow-up item is only actionable if the on-call can see *which*
        # upstream to go look at.
        item_title = (
            f"Check the unhealthy upstream dependency "
            f"'{signals.upstream_failing[0]}' behind "
            f"{signals.monitor_name or 'this monitor'}"
        )
    elif signals.newest_deployment:
        item_title = f"Review release '{signals.newest_deployment}' against this incident"
    else:
        item_title = f"Confirm the root cause of incident #{incident.id}"
    proposals.append(
        {
            "action_type": "create_action_item",
            "title": _clip(item_title, PROPOSAL_TITLE_MAX),
            "rationale": _clip(
                f"Agent confidence {confidence}/100. Keeps the follow-up "
                f"visible in the action-item queue instead of only in this "
                f"triage run.",
                PROPOSAL_RATIONALE_MAX,
            ),
            "payload": {
                "title": _clip(item_title, PROPOSAL_TITLE_MAX),
                "description": _clip(
                    f"Agent triage hypothesis: {hypothesis}\n\n"
                    f"Evidence window: {signals.check_window} check(s), "
                    f"{signals.deployments} deployment(s) in "
                    f"{DEPLOYMENT_WINDOW_HOURS}h, "
                    f"{len(signals.upstream_failing)} unhealthy upstream "
                    f"monitor(s), {signals.anomaly_count} anomaly event(s).",
                    ACTION_DESCRIPTION_MAX,
                ),
                "priority": "high"
                if incident.severity == "critical" or confidence >= 75
                else "medium",
            },
        }
    )

    match = ctx.results.get("match_runbooks")
    if match is not None and match.status == "completed":
        for row in match.evidence.get("runbooks") or []:
            if row.get("already_attached") or not isinstance(row.get("runbook_id"), int):
                continue
            name = _clip(row.get("name"), 120) or f"runbook #{row['runbook_id']}"
            proposals.append(
                {
                    "action_type": "attach_runbook",
                    "title": _clip(
                        f"Attach runbook '{name}'", PROPOSAL_TITLE_MAX
                    ),
                    "rationale": _clip(
                        f"'{name}' is configured to trigger on this "
                        f"incident's monitor and is not attached yet.",
                        PROPOSAL_RATIONALE_MAX,
                    ),
                    "payload": {"runbook_id": int(row["runbook_id"])},
                }
            )
            break

    return proposals[:MAX_PROPOSALS]


async def _tool_synthesize(ctx: _ToolContext) -> _ToolResult:
    """Synthesize the conclusion: deterministic always, LLM when configured.

    The LLM may replace the *narrative* (summary, hypothesis, confidence)
    but never the proposals — those stay deterministic, so a misconfigured
    or prompt-injected model cannot invent arbitrary mutations for a human
    to approve.
    """
    signals = _collect_signals(ctx)
    det_summary, det_hypothesis, confidence = _deterministic_synthesis(
        ctx.incident, signals
    )
    summary, hypothesis = det_summary, det_hypothesis
    provider = "deterministic"
    model_name: str | None = None
    fallback_reason: str | None = None
    llm_attempted = False

    if settings.agent_llm_configured:
        llm_attempted = True
        outcome = await _call_llm(ctx, det_summary, det_hypothesis)
        if outcome.ok:
            provider = "llm"
            summary = outcome.summary
            hypothesis = outcome.hypothesis
            confidence = outcome.confidence
            model_name = outcome.model or settings.agent_llm_model.strip() or None
        else:
            fallback_reason = outcome.reason

    if fallback_reason:
        logger.info(
            "agent triage fell back to deterministic synthesis "
            "(org=%s investigation=%s): %s",
            ctx.org.id,
            ctx.investigation.id,
            fallback_reason,
        )

    ctx.investigation.provider = provider
    ctx.investigation.model_name = model_name
    ctx.investigation.fallback_reason = fallback_reason
    ctx.investigation.summary = summary
    ctx.investigation.root_cause_hypothesis = hypothesis
    ctx.investigation.confidence_score = confidence

    proposals = _build_proposals(ctx, signals, hypothesis, confidence)
    for spec in proposals:
        ctx.db.add(
            AgentProposedAction(
                investigation_id=ctx.investigation.id,
                org_id=ctx.org.id,
                action_type=_clip(spec["action_type"], 64),
                title=_clip(spec["title"], PROPOSAL_TITLE_MAX),
                rationale=_clip(spec["rationale"], PROPOSAL_RATIONALE_MAX),
                payload_json=json.dumps(spec["payload"], separators=(",", ":")),
                status="pending",
            )
        )
    await ctx.db.flush()

    if provider == "llm":
        headline = (
            f"LLM synthesis ({model_name or 'unknown model'}) at confidence "
            f"{confidence}/100; {len(proposals)} proposal(s)."
        )
    else:
        headline = f"Deterministic synthesis at confidence {confidence}/100."
        if llm_attempted and fallback_reason:
            headline += f" LLM unavailable ({fallback_reason})."
    return _ToolResult(
        "completed",
        _clip(headline, STEP_SUMMARY_MAX),
        {
            "provider": provider,
            "model_name": model_name,
            "fallback_reason": fallback_reason,
            "llm_attempted": llm_attempted,
            "confidence_score": confidence,
            "proposal_count": len(proposals),
        },
    )


_TOOLS: tuple[tuple[str, Callable[[_ToolContext], Awaitable[_ToolResult]]], ...] = (
    ("inspect_monitor_checks", _tool_monitor_checks),
    ("correlate_deployments", _tool_deployments),
    ("check_dependencies", _tool_dependencies),
    ("detect_anomalies_and_recurrence", _tool_anomalies_and_recurrence),
    ("match_runbooks", _tool_match_runbooks),
    (_SYNTHESIZE_TOOL, _tool_synthesize),
)


# --- Executors -----------------------------------------------------------------------
#
# An executor performs one already-approved mutation. It runs inside the
# router's transaction and *flushes* rather than commits, so the proposal
# row, the resource it created, and the audit row the router stages all
# land atomically. Executors signal failure with this module's exceptions;
# the router maps them to status codes.


@dataclass(slots=True)
class _ExecutionContext:
    """Everything an executor may touch, pre-scoped to one org."""

    db: AsyncSession
    org: Organization
    actor_user_id: int | None
    action: AgentProposedAction
    incident: Incident


async def _execute_acknowledge_incident(ctx: _ExecutionContext) -> ActionOutcome:
    """Stamp ``acknowledged_at`` / ``acknowledged_by`` on the incident.

    Deliberately an atomic conditional UPDATE rather than a read-check-write,
    reusing issue #172's claim: a human acknowledging the same incident at
    the same moment must not have the agent's stamp overwrite theirs (that
    stamp is the MTTA attribution the dashboard computes), and the worker's
    escalation sweep filters on ``acknowledged_at IS NULL``.

    Losing the race is a **success**, not a conflict: the state the actor
    asked for is already true, so the proposal is stamped done and no
    rollback happens — a rollback here would also discard the approved
    claim on the proposal row and the audit row the router stages.
    """
    ack_at = datetime.now(UTC)
    result = await ctx.db.execute(
        update(Incident)
        .where(
            Incident.id == ctx.incident.id,
            Incident.org_id == ctx.org.id,
            Incident.acknowledged_at.is_(None),
        )
        .values(acknowledged_at=ack_at, acknowledged_by=ctx.actor_user_id)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        return ActionOutcome(
            ctx.action,
            execution_result="already acknowledged; existing stamp kept",
        )
    return ActionOutcome(
        ctx.action, execution_result=f"acknowledged at {_iso(ack_at)}"
    )


async def _execute_post_incident_update(ctx: _ExecutionContext) -> ActionOutcome:
    """Append the triage note to the incident timeline.

    ``is_public=False`` on purpose: the note is machine-authored from
    telemetry that may name internal hosts, and publishing it to the public
    status page without a human reading it first would leak those strings.
    A human who wants it public can post their own public update.
    """
    raw_message = ctx.action.payload.get("message")
    message = (
        _clip(raw_message.strip(), INCIDENT_MESSAGE_MAX)
        if isinstance(raw_message, str)
        else ""
    )
    if not message:
        raise AgentActionInvalid("Proposal carries no incident-update message")
    note = IncidentUpdate(
        incident_id=ctx.incident.id,
        message=message,
        status=ctx.incident.status,
        is_public=False,
    )
    ctx.db.add(note)
    await ctx.db.flush()
    return ActionOutcome(
        ctx.action,
        execution_result=f"internal incident update #{note.id} posted",
        executed_resource_id=note.id,
    )


async def _execute_create_action_item(ctx: _ExecutionContext) -> ActionOutcome:
    """Create a follow-up action item linked to the incident."""
    payload = ctx.action.payload
    raw_title = payload.get("title")
    title = (
        _clip(raw_title.strip(), PROPOSAL_TITLE_MAX)
        if isinstance(raw_title, str)
        else ""
    )
    if not title:
        raise AgentActionInvalid("Proposal carries no action-item title")
    raw_description = payload.get("description")
    description = (
        _clip(raw_description, ACTION_DESCRIPTION_MAX)
        if isinstance(raw_description, str)
        else ""
    )
    priority = payload.get("priority")
    if priority not in ("low", "medium", "high"):
        priority = "medium"
    item = ActionItem(
        org_id=ctx.org.id,
        incident_id=ctx.incident.id,
        title=title,
        description=description or None,
        owner_user_id=None,
        priority=priority,
        status="open",
        completed_at=None,
    )
    ctx.db.add(item)
    await ctx.db.flush()
    return ActionOutcome(
        ctx.action,
        execution_result=f"action item #{item.id} created ({priority})",
        executed_resource_id=item.id,
    )


async def _execute_attach_runbook(ctx: _ExecutionContext) -> ActionOutcome:
    """Attach a proposed runbook, **idempotently** — see the note below.

    Deviation from the attach endpoint's 409 convention, deliberate: the
    existing ``POST /incidents/{id}/runbooks/{runbook_id}`` answers 409 when
    a run already exists, because an interactive caller can simply pick a
    different runbook. A proposal cannot: it is persisted as ``pending`` and
    sits in the approval queue until a human decides, so if the pair became
    attached in the meantime (auto-attach on incident open, another runbook
    proposal approved first, or a human attaching it by hand) a 409 would
    make the proposal permanently undeclarable except by rejecting it — the
    actor could neither approve nor reach a truthful outcome. So the executor
    reuses the existing run and records that it did.

    The database invariant is untouched: ``uq_incident_runbook_runs_pair``
    still allows at most one run per (incident, runbook) of ANY status, and
    a completed or abandoned run still blocks re-attach (there is no detach
    flow). This only changes what the *agent* reports, not what the schema
    permits.
    """
    raw_id = ctx.action.payload.get("runbook_id")
    if not isinstance(raw_id, int) or isinstance(raw_id, bool):
        raise AgentActionInvalid("Proposal carries no valid runbook id")
    runbook = (
        await ctx.db.execute(
            select(Runbook).where(Runbook.id == raw_id, Runbook.org_id == ctx.org.id)
        )
    ).scalar_one_or_none()
    if runbook is None:
        raise AgentActionTargetMissing("Runbook no longer exists in this organization")

    # Tenant scoping: ``IncidentRunbookRun`` has no ``org_id`` of its own —
    # it is reached through ``incidents.id``, which was already validated
    # against this org by the caller. Never look a run up by id alone.
    existing = (
        await ctx.db.execute(
            select(IncidentRunbookRun).where(
                IncidentRunbookRun.incident_id == ctx.incident.id,
                IncidentRunbookRun.runbook_id == runbook.id,
            )
        )
    ).scalar_one_or_none()
    if existing is not None:
        return ActionOutcome(
            ctx.action,
            execution_result=(
                f"already attached (run #{existing.id}, status={existing.status}); "
                "reused, no duplicate created"
            ),
            executed_resource_id=existing.id,
        )

    run = IncidentRunbookRun(
        incident_id=ctx.incident.id,
        runbook_id=runbook.id,
        status="in_progress",
    )
    try:
        # SAVEPOINT so a constraint loss does not poison the outer
        # transaction — the #170 pattern from the attach endpoint.
        async with ctx.db.begin_nested():
            ctx.db.add(run)
            await ctx.db.flush()
    except IntegrityError:
        winner = (
            await ctx.db.execute(
                select(IncidentRunbookRun).where(
                    IncidentRunbookRun.incident_id == ctx.incident.id,
                    IncidentRunbookRun.runbook_id == runbook.id,
                )
            )
        ).scalar_one_or_none()
        if winner is None:
            # The unique constraint fired on something we cannot see (the
            # racing writer has not committed). Re-raise rather than guess.
            raise
        return ActionOutcome(
            ctx.action,
            execution_result=(
                f"already attached concurrently (run #{winner.id}); reused"
            ),
            executed_resource_id=winner.id,
        )
    return ActionOutcome(
        ctx.action,
        execution_result=f"runbook '{runbook.name}' attached (run #{run.id})",
        executed_resource_id=run.id,
    )


_EXECUTORS: dict[str, Callable[[_ExecutionContext], Awaitable[ActionOutcome]]] = {
    "acknowledge_incident": _execute_acknowledge_incident,
    "post_incident_update": _execute_post_incident_update,
    "create_action_item": _execute_create_action_item,
    "attach_runbook": _execute_attach_runbook,
}


async def _org_proposed_action(
    db: AsyncSession, org: Organization, action_id: int
) -> AgentProposedAction:
    """Load a proposal scoped to the org — a foreign id is indistinguishable
    from a missing one (404, never 403, so the endpoint does not confirm
    that another org's row exists)."""
    action = (
        await db.execute(
            select(AgentProposedAction).where(
                AgentProposedAction.id == action_id,
                AgentProposedAction.org_id == org.id,
            )
        )
    ).scalar_one_or_none()
    if action is None:
        raise AgentActionTargetMissing("Proposed action not found")
    return action


async def _execution_context(
    db: AsyncSession,
    org: Organization,
    actor_user_id: int | None,
    action: AgentProposedAction,
) -> _ExecutionContext:
    """Resolve the proposal's parent investigation and incident, org-scoped."""
    investigation = (
        await db.execute(
            select(AgentInvestigation).where(
                AgentInvestigation.id == action.investigation_id,
                AgentInvestigation.org_id == org.id,
            )
        )
    ).scalar_one_or_none()
    if investigation is None:
        raise AgentActionTargetMissing("Parent investigation not found")
    incident = (
        await db.execute(
            select(Incident).where(
                Incident.id == investigation.incident_id,
                Incident.org_id == org.id,
            )
        )
    ).scalar_one_or_none()
    if incident is None:
        raise AgentActionTargetMissing("Parent incident not found")
    return _ExecutionContext(
        db=db,
        org=org,
        actor_user_id=actor_user_id,
        action=action,
        incident=incident,
    )


async def approve_proposed_action(
    db: AsyncSession,
    *,
    org: Organization,
    action_id: int,
    actor_user_id: int | None,
) -> ActionOutcome:
    """Claim, execute, and stamp one proposal — the approve half of the loop.

    The claim is an atomic ``pending -> approved`` UPDATE (issue #172's
    pattern), so two writers approving the same proposal cannot both execute
    it. An unexpected exception propagates *without* being caught here: the
    router's rollback then also undoes the claim, leaving the proposal
    ``pending`` and retriable rather than silently ``approved`` with no side
    effect.
    """
    action = await _org_proposed_action(db, org, action_id)
    if action.status != "pending":
        raise AgentActionConflict(f"Proposal is already {action.status}")
    executor = _EXECUTORS.get(action.action_type)
    if executor is None:
        # A proposal type this build does not implement (written by an older
        # one, or hand-edited): park it so it stops being presented as
        # actionable instead of 500ing forever.
        action.status = "failed"
        action.execution_result = _clip(
            f"unsupported action type: {action.action_type}", EXECUTION_RESULT_MAX
        )
        await db.flush()
        raise AgentActionUnsupported(f"Unknown agent action type: {action.action_type}")

    now = datetime.now(UTC)
    claim = (
        update(AgentProposedAction)
        .where(
            AgentProposedAction.id == action.id,
            AgentProposedAction.org_id == org.id,
            AgentProposedAction.status == "pending",
        )
        .values(
            status="approved",
            decided_by_user_id=actor_user_id,
            decided_at=now,
        )
        .execution_options(synchronize_session=False)
    )
    result = await db.execute(claim)
    if result.rowcount == 0:
        # Lost the race: another writer approved or rejected it first. Nothing
        # of ours has been written yet, so the rollback is cheap and precise.
        await db.rollback()
        raise AgentActionConflict("Proposal was already decided")
    # synchronize_session=False leaves the identity-mapped row stale; assign
    # explicitly so the response model reads the claimed state.
    action.status = "approved"
    action.decided_by_user_id = actor_user_id
    action.decided_at = now

    try:
        ctx = await _execution_context(db, org, actor_user_id, action)
        outcome = await executor(ctx)
    except AgentTriageError as exc:
        action.status = "failed"
        action.execution_result = _clip(str(exc), EXECUTION_RESULT_MAX)
        await db.flush()
        raise
    action.execution_result = _clip(
        outcome.execution_result, EXECUTION_RESULT_MAX
    )
    action.executed_resource_id = outcome.executed_resource_id
    await db.flush()
    return outcome


async def reject_proposed_action(
    db: AsyncSession,
    *,
    org: Organization,
    action_id: int,
    actor_user_id: int | None,
    reason: str | None = None,
) -> AgentProposedAction:
    """Decide a proposal against without executing anything."""
    action = await _org_proposed_action(db, org, action_id)
    if action.status != "pending":
        raise AgentActionConflict(f"Proposal is already {action.status}")
    note = (
        _clip(reason, EXECUTION_RESULT_MAX) if reason and reason.strip() else None
    )
    # A whitespace-only reason is no reason at all, and the stored line must
    # never read "rejected: " with nothing after it.
    note = note or "no reason given"
    now = datetime.now(UTC)
    result = await db.execute(
        update(AgentProposedAction)
        .where(
            AgentProposedAction.id == action.id,
            AgentProposedAction.org_id == org.id,
            AgentProposedAction.status == "pending",
        )
        .values(
            status="rejected",
            decided_by_user_id=actor_user_id,
            decided_at=now,
            execution_result=f"rejected: {note}",
        )
        .execution_options(synchronize_session=False)
    )
    if result.rowcount == 0:
        await db.rollback()
        raise AgentActionConflict("Proposal was already decided")
    action.status = "rejected"
    action.decided_by_user_id = actor_user_id
    action.decided_at = now
    action.execution_result = f"rejected: {note}"
    await db.flush()
    return action


async def run_incident_investigation(
    db: AsyncSession,
    *,
    org: Organization,
    incident: Incident,
    actor_user_id: int | None,
) -> AgentInvestigation:
    """Run one full triage pass over *incident* and persist the trace.

    Synchronous and in-transaction: the whole run (six steps, one optional
    LLM call) completes inside the caller's request, and the engine only
    *flushes* — the router commits, so the investigation, its steps, its
    proposals and the trigger audit row land atomically.

    A tool that raises is recorded as a ``failed`` step and the loop
    continues: one broken telemetry source must not destroy the rest of the
    trace. Only a failure of the synthesis tool itself — the step that writes
    the summary, the confidence score and the proposals — marks the
    investigation ``failed``. Even then the row and its partial trace are
    committed rather than rolled back, because a trace with five good steps
    and a crashed sixth is far more useful to an operator than an empty 500.

    ``status`` is ``completed`` for a finished run. ``running`` and ``failed``
    are persisted states with no producer yet: they are reserved for the
    Phase-2 async dispatch (a worker-owned run that outlives its request),
    which the plan lists as a non-goal here. Nothing currently sets
    ``running`` other than this function's initial insert, which is
    immediately superseded.
    """
    investigation = AgentInvestigation(
        org_id=org.id,
        incident_id=incident.id,
        triggered_by_user_id=actor_user_id,
        status="running",
        provider="deterministic",
        started_at=datetime.now(UTC),
    )
    db.add(investigation)
    await db.flush()

    ctx = _ToolContext(
        db=db,
        org=org,
        incident=incident,
        investigation=investigation,
        results={},
    )
    for step_order, (name, tool) in enumerate(_TOOLS, start=1):
        started = time.perf_counter()
        try:
            result = await tool(ctx)
        except Exception as exc:  # noqa: BLE001 - one bad tool must not kill the run
            # Type name only: an exception's message can carry a URL, a
            # request body, or a credential, and this string is persisted on
            # a member-readable row.
            logger.warning(
                "agent triage tool %s failed (org=%s investigation=%s): %s",
                name,
                org.id,
                investigation.id,
                type(exc).__name__,
            )
            result = _ToolResult(
                "failed",
                _clip(f"Tool failed: {type(exc).__name__}", STEP_SUMMARY_MAX),
                {},
            )
        ctx.results[name] = result
        db.add(
            AgentInvestigationStep(
                investigation_id=investigation.id,
                org_id=org.id,
                step_order=step_order,
                tool_name=name,
                status=result.status,
                summary=_clip(result.summary, STEP_SUMMARY_MAX),
                evidence_json=_evidence_json(result.evidence),
                duration_ms=int((time.perf_counter() - started) * 1000),
            )
        )
        await db.flush()

    investigation.completed_at = datetime.now(UTC)
    investigation.status = (
        "completed"
        if ctx.results.get(_SYNTHESIZE_TOOL) is not None
        and ctx.results[_SYNTHESIZE_TOOL].status == "completed"
        else "failed"
    )
    await db.flush()
    return investigation
