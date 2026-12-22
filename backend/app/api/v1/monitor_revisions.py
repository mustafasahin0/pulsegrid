"""V11.1: monitor configuration revisions — history, diff & restore.

Every monitor create, effective update and restore records one
``monitor_revisions`` row: a JSON ``snapshot`` of the monitor's
configurable fields (``MONITOR_CONFIG_FIELDS`` — runtime/state fields
like ``last_status`` are excluded so a snapshot stays re-appliable),
a 1-based ``version`` within the monitor, and a short
``change_summary``. ``record_revision`` is called from the monitors API
(``app.api.v1.monitors``) create/update endpoints, from restore below,
and from config import (``app.api.v1.config_as_code`` — issue #144);
this module serves the history:

* ``GET  /monitors/{id}/revisions``            — newest first
* ``GET  /monitors/{id}/revisions/diff``       — field-level diff (?from=&to=)
* ``GET  /monitors/{id}/revisions/{rev_id}``   — one revision
* ``POST /monitors/{id}/revisions/{rev_id}/restore`` — admin+ only

All endpoints are tenant-isolated (the monitor must belong to the
caller's org; revisions are then matched on both ``monitor_id`` and
``org_id``). Restore re-applies the snapshot, records the restore as
a new revision and writes a ``monitor.restore`` audit row — the
history stays a truthful timeline. Bulk actions (pause/resume/tags)
go through the monitors bulk endpoint and are not revision-tracked;
only config edits (PATCH) and restores are.

The three read endpoints are member-facing (only restore is
``WriterRole``-gated), and a snapshot retains ``request_headers_json``
verbatim — including credentials an admin later rotated out of the
live monitor. They therefore mask the credential values for everyone
but a *human* writer role, mirroring the monitors' current reads
(issue #112 on top of #70); see ``_revision_read``.
"""
import json
import re
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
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
from app.core.browser_steps import (
    FILL_VALUE_MASK,
    MAX_BROWSER_STEPS,
    mask_fill_values,
)
from app.core.database import get_db
from app.core.redact import (
    REDACTED_VALUE,
    can_reveal_credentials,
    redact_headers_json,
)
from app.core.ssrf import (
    validate_dns_hostname,
    validate_http_url,
    validate_tcp_target,
)
from app.models import (
    EscalationPolicy,
    Membership,
    Monitor,
    MonitorGroup,
    MonitorRevision,
    Organization,
    ProbeAgent,
)
from app.schemas import (
    MonitorRead,
    MonitorRevisionRead,
    RevisionDiffChange,
    RevisionDiffResponse,
)

router = APIRouter(prefix="/monitors/{monitor_id}/revisions", tags=["monitors"])

#: The monitor fields a snapshot captures — everything an operator
#: configures, nothing the worker stamps at runtime. ``regions`` and
#: ``tags`` are read through the ORM properties, so snapshots store
#: parsed lists (and re-apply through the property setters).
MONITOR_CONFIG_FIELDS: tuple[str, ...] = (
    "name",
    "url",
    "method",
    "interval_seconds",
    "timeout_ms",
    "expected_status",
    "keyword",
    "monitor_type",
    "dns_record_type",
    "dns_expected_value",
    # V17: gRPC / UDP synthetic monitors (Phase 1).
    "grpc_method",
    "grpc_use_tls",
    "udp_payload",
    "udp_expected_response",
    # V18: browser (multi-step) monitor steps (Synthetics Phase 2a).
    "browser_steps",
    "ssl_expiry_warn_days",
    "request_headers_json",
    "request_body",
    "json_path_assertion",
    "degraded_threshold_ms",
    "escalation_policy_id",
    "probe_agent_id",
    "regions",
    "failure_threshold",
    "group_id",
    "tags",
    "is_active",
)

#: Snapshot fields whose stored values are credentials for the
#: monitored target (issue #112). ``request_headers_json`` is the same
#: free-form header map #70 masks on the monitor's current reads — but
#: revision snapshots retain it verbatim and the history/diff reads are
#: open to every org member, so a member could otherwise recover the
#: previous value of a credential an admin rotated out of the live
#: monitor (revocation by editing the monitor does not remove member
#: access to the old secret, and the history has no retention limit on
#: the read path). Masking follows the shared policy
#: (:func:`~app.core.redact.can_reveal_credentials`): full values go
#: only to a *human* writer role — everyone else, API keys of either
#: scope included, receives the key-preserving mask, so a member can
#: still see which headers a monitor sent without learning any of
#: them. ``request_body`` stays visible exactly as ``MonitorRead``
#: exposes it (#70's classification: the probe payload is not treated
#: as a member-facing credential surface). The mask is response-only —
#: snapshots are never rewritten, so restore still re-applies the real
#: stored credential.
_CREDENTIAL_SNAPSHOT_FIELDS: tuple[str, ...] = ("request_headers_json",)


def _mask_snapshot_value(value: Any) -> Any:
    """Mask one credential-bearing snapshot value (issue #112).

    ``None`` passes through — a monitor that never had custom headers
    must not grow a masked one (#70's convention, enforced by
    :func:`~app.core.redact.redact_headers_json`). A non-string is only
    reachable through a hand-edited ``snapshot_json``; it is masked
    whole because the raw value may itself carry a credential.
    """
    if isinstance(value, str):
        return redact_headers_json(value)
    return value if value is None else REDACTED_VALUE


def _mask_snapshot(snapshot: dict[str, Any]) -> dict[str, Any]:
    """A response-safe copy of *snapshot* with credential values masked.

    Copies rather than mutates: the dict comes from the ORM row's
    ``snapshot`` property and must never be written back.
    """
    masked = dict(snapshot)
    for field in _CREDENTIAL_SNAPSHOT_FIELDS:
        if field in masked:
            masked[field] = _mask_snapshot_value(masked[field])
    # V17: a UDP payload may carry credentials just like custom
    # headers — mask the whole value (it is free-form text, not a
    # header map, so the header-preserving mask does not apply).
    if masked.get("udp_payload") is not None:
        masked["udp_payload"] = REDACTED_VALUE
    # V18: fill-step values may carry credentials — mask them to "***"
    # in the response only (restore still re-applies the stored values).
    if masked.get("browser_steps"):
        masked["browser_steps"] = mask_fill_values(masked["browser_steps"])
    return masked


def _revision_read(
    revision: MonitorRevision, *, reveal_secrets: bool
) -> MonitorRevisionRead:
    """Serialize a revision row, masking snapshot credentials.

    Issue #112: mirrors ``monitors._monitor_read`` /
    ``status_subscribers._subscriber_read`` — the mask is applied to
    the response object, never to the ORM row. Writing it back would
    dirty the live instance and could persist ``********`` over the
    real stored credential, silently breaking a later restore (which
    re-applies the snapshot) and the worker's probes.
    """
    read = MonitorRevisionRead.model_validate(revision)
    if not reveal_secrets:
        read.snapshot = _mask_snapshot(read.snapshot)
    return read


def monitor_snapshot(monitor: Monitor) -> dict[str, Any]:
    """The monitor's configurable fields as a JSON-safe dict."""
    return {field: getattr(monitor, field) for field in MONITOR_CONFIG_FIELDS}


def changed_fields(before: dict[str, Any], after: dict[str, Any]) -> list[str]:
    """Config fields whose values differ between two snapshots."""
    return [
        field
        for field in MONITOR_CONFIG_FIELDS
        if before.get(field) != after.get(field)
    ]


def update_change_summary(changed: list[str]) -> str:
    """Human-readable summary for an update revision (``Changed: a, b``)."""
    return f"Changed: {', '.join(changed)}"


async def record_revision(
    db: AsyncSession,
    org_id: int,
    monitor: Monitor,
    *,
    changed_by_id: int | None,
    change_summary: str,
    snapshot: dict[str, Any] | None = None,
) -> MonitorRevision:
    """Stage the monitor's next revision row (caller commits).

    Versions are 1-based per monitor: create records version 1, every
    effective update / restore the next one. The snapshot is taken
    from the monitor's *current* state, so callers must apply their
    changes before calling.

    Staging only — this row is written when the *caller* commits, which
    is what lets a config import defer several revisions and commit them
    together (issue #144). The flip side is that the ``max(version)``
    read below is unlocked and its result is not visible to a concurrent
    writer until this commit, so two concurrent PATCH/restore calls can
    compute the same next version. ``uq_monitor_revisions_monitor_version``
    (migration 0066) rejects the loser at commit; callers translate that
    one collision into a 409 with ``revision_race_conflict`` rather than
    letting an unmapped ``IntegrityError`` become a 500 (issue #186).

    ``snapshot`` overrides that default for a caller that stages a
    revision to be written *later*, after the monitor's state may have
    moved on. Config import defers the revisions of monitors it creates
    (a created monitor has no PK when the plan reaches it, and an autoflush
    can hand it one mid-payload — so PK presence cannot be the test for
    "created by this payload"), and a payload may name the same monitor
    more than once, so by staging time the live row reflects the payload's
    final state rather than the state each revision is meant to record
    (issue #144). Passing the snapshot captured at the moment of the change
    keeps every row truthful; deferring the ORM object without it collapses
    all of them onto that final state, which yields identical snapshots, an
    empty diff between consecutive versions, and a restore that silently
    no-ops.
    """
    latest = await db.scalar(
        select(func.max(MonitorRevision.version)).where(
            MonitorRevision.monitor_id == monitor.id
        )
    )
    revision = MonitorRevision(
        org_id=org_id,
        monitor_id=monitor.id,
        version=(latest or 0) + 1,
        snapshot_json=json.dumps(
            monitor_snapshot(monitor) if snapshot is None else snapshot
        ),
        changed_by_id=changed_by_id,
        change_summary=change_summary[:500],
    )
    # Deliberately NOT flushed here. Flushing (let alone inside a SAVEPOINT)
    # would write the row before the caller decides to commit: on SQLite a
    # RELEASE SAVEPOINT of the outermost savepoint COMMITS, and even where it
    # does not, a caller that later rolls back would leave the revision
    # behind as a phantom "monitor changed" entry in the audit trail. Staging
    # keeps the row's lifetime tied to the caller's transaction, which is the
    # contract the #144 deferred-revision path depends on. The cost is that
    # the collision surfaces at the caller's commit, which is why
    # ``revision_race_conflict`` exists below.
    db.add(revision)
    return revision


#: The 409 detail shared by every caller that maps a lost revision race, so
#: the three write paths cannot drift into three different wordings.
REVISION_CONFLICT_DETAIL = (
    "This monitor was changed at the same time; reload it and try again"
)


async def revision_race_conflict(
    db: AsyncSession, *attempts: tuple[int, int]
) -> HTTPException | None:
    """Return the 409 for a lost ``(monitor_id, version)`` race, else ``None``.

    Issue #186: ``uq_monitor_revisions_monitor_version`` rejects the loser of
    a concurrent PATCH/restore race, but ``record_revision`` only *stages*, so
    the rejection surfaces as a bare ``IntegrityError`` from the caller's
    commit — and this repo has no global handler for one, so unmapped it is a
    500 on an ordinary concurrent request.

    ``attempts`` are the ``(monitor_id, version)`` pairs the request tried to
    write. A config import stages several revisions in one transaction, so it
    passes all of them; the single-write paths pass one.

    Callers must call this only AFTER ``await db.rollback()``: inside the
    failed transaction the winner is not reliably visible, while the rollback
    opens a fresh one that can see the row committed while this request was in
    flight. Attribution is by re-reading, never by matching error text — the
    SQLite message for this constraint does not even name it, and the same
    commit can fail on the monitor's own name constraint. ``None`` means "not
    this collision", so the caller must bare-raise and keep the failure
    visible rather than relabelling a genuine integrity error a conflict.

    One probe per attempt, early-exiting on the first hit: a single
    ``OR``-chained query would be one round trip, but SQLite caps a statement
    at 999 bound parameters and a large import would exceed it. This only
    runs on the failure path.
    """
    for monitor_id, attempted_version in attempts:
        taken = await db.scalar(
            select(func.count())
            .select_from(MonitorRevision)
            .where(
                MonitorRevision.monitor_id == monitor_id,
                MonitorRevision.version == attempted_version,
            )
        )
        if taken:
            return HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=REVISION_CONFLICT_DETAIL,
            )
    return None


async def _get_org_monitor(
    db: AsyncSession, org: Organization, monitor_id: int
) -> Monitor:
    monitor = await db.get(Monitor, monitor_id)
    if monitor is None or monitor.org_id != org.id:
        raise HTTPException(status_code=404, detail="Monitor not found")
    return monitor


async def _restore_name_conflict(
    db: AsyncSession, org_id: int, name: str, exclude_id: int
) -> bool:
    """True when a *different* monitor in the org already uses ``name``.

    Issue #180: restore is a fifth save-time write path for ``name`` — a
    snapshot can predate a rename that moved the name onto another
    monitor, and ``uq_monitors_org_name`` (migration 0063) then fails the
    restore's UPDATE at commit. This mirrors the create/rename probe in
    ``monitors``; it lives here rather than importing
    ``monitors._monitor_name_taken`` because ``monitors`` imports this
    module (an import cycle).
    """
    return (
        await db.scalar(
            select(Monitor.id).where(
                Monitor.org_id == org_id,
                Monitor.name == name,
                Monitor.id != exclude_id,
            )
        )
    ) is not None


async def _get_org_revision(
    db: AsyncSession, org: Organization, monitor_id: int, revision_id: int
) -> MonitorRevision:
    """404 unless the revision exists AND belongs to this org + monitor."""
    revision = await db.get(MonitorRevision, revision_id)
    if (
        revision is None
        or revision.org_id != org.id
        or revision.monitor_id != monitor_id
    ):
        raise HTTPException(status_code=404, detail="Revision not found")
    return revision


async def _get_revision_by_version(
    db: AsyncSession, org: Organization, monitor_id: int, version: int
) -> MonitorRevision:
    # Issue #186: ``version`` alone was not a key — a concurrent writer could
    # leave two rows for one (monitor, version) and this un-ordered
    # ``db.scalar`` resolved to whichever the planner returned first, so a
    # diff could compare against a snapshot the operator never asked for.
    # ``uq_monitor_revisions_monitor_version`` (migration 0066) now makes the
    # tie impossible; the explicit ``id`` order makes the single row this
    # returns deterministic by construction rather than by the planner.
    # ``id DESC`` is the same tiebreak direction the history list uses and the
    # same row migration 0066 keeps (the highest id of a duplicate group), so
    # a row that predates the constraint — or one written after a downgrade —
    # still resolves to the row the dedupe would have survived.
    revision = await db.scalar(
        select(MonitorRevision)
        .where(
            MonitorRevision.monitor_id == monitor_id,
            MonitorRevision.org_id == org.id,
            MonitorRevision.version == version,
        )
        .order_by(MonitorRevision.id.desc())
    )
    if revision is None:
        raise HTTPException(status_code=404, detail="Revision not found")
    return revision


async def _check_org_reference(
    db: AsyncSession, org: Organization, model: Any, ref_id: int, label: str
) -> None:
    """400 when an FK target referenced by a snapshot no longer exists.

    Mirrors the checks in the monitors API (which live there to avoid
    an import cycle with this module): a group or escalation policy
    deleted since the revision was taken cannot be re-linked by a
    restore.
    """
    exists = await db.scalar(
        select(model.id).where(model.id == ref_id, model.org_id == org.id)
    )
    if exists is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"{label} not found"
        )


@router.get("", response_model=list[MonitorRevisionRead])
async def list_revisions(
    request: Request,
    monitor_id: int,
    limit: int = Query(default=100, ge=1, le=500),
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[MonitorRevisionRead]:
    """Revision history for one monitor, newest first.

    ``limit`` caps the page — revisions accumulate one row per
    effective update, so long-lived monitors can have many.

    Issue #112: member-facing read — snapshot header credentials are
    masked for everyone but a human writer role (a write-scoped key's
    synthetic admin membership is masked too).
    """
    await _get_org_monitor(db, org, monitor_id)
    rows = await db.scalars(
        select(MonitorRevision)
        .where(
            MonitorRevision.monitor_id == monitor_id,
            MonitorRevision.org_id == org.id,
        )
        # Issue #186: ``version`` alone left tied rows in planner-defined
        # order, and because this query is paginated a tie could move a row
        # across a page boundary between two identical requests. ``id DESC``
        # is the deterministic tiebreak the issue asks for; it also matches
        # the row migration 0066 keeps (the highest id of a duplicate group).
        # Under 0066 this query's pair cannot tie, so the secondary key only
        # still bites for rows that predate it or were written after a
        # downgrade — belt-and-braces for that population, not a live tiebreak.
        .order_by(MonitorRevision.version.desc(), MonitorRevision.id.desc())
        .limit(limit)
    )
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    return [
        _revision_read(rev, reveal_secrets=reveal_secrets)
        for rev in rows.all()
    ]


@router.get("/diff", response_model=RevisionDiffResponse)
async def diff_revisions(
    request: Request,
    monitor_id: int,
    from_version: int = Query(alias="from"),
    to_version: int = Query(alias="to"),
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> RevisionDiffResponse:
    """Field-level diff between two revisions (``?from=&to=`` versions).

    ``changes`` lists only the fields whose values differ, in
    ``MONITOR_CONFIG_FIELDS`` order; the direction is from → to, so
    swapping the two versions swaps the ``from_value`` / ``to_value``
    columns. Identical versions (or identical configs) yield an empty
    ``changes`` list.

    Issue #112: member-facing read — for everyone but a human writer
    role the credential field's ``from_value`` / ``to_value`` are
    masked. The changed-field list itself stays truthful (a member may
    learn that headers changed, never to or from what), and change
    detection runs against the raw snapshots, so masking never alters
    which fields are reported.
    """
    await _get_org_monitor(db, org, monitor_id)
    from_rev = await _get_revision_by_version(db, org, monitor_id, from_version)
    to_rev = await _get_revision_by_version(db, org, monitor_id, to_version)
    from_snapshot = from_rev.snapshot
    to_snapshot = to_rev.snapshot
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    changes = []
    for field in changed_fields(from_snapshot, to_snapshot):
        from_value = from_snapshot.get(field)
        to_value = to_snapshot.get(field)
        if not reveal_secrets and field in _CREDENTIAL_SNAPSHOT_FIELDS:
            from_value = _mask_snapshot_value(from_value)
            to_value = _mask_snapshot_value(to_value)
        changes.append(
            RevisionDiffChange(
                field=field,
                from_value=from_value,
                to_value=to_value,
            )
        )
    return RevisionDiffResponse(
        monitor_id=monitor_id,
        from_version=from_rev.version,
        to_version=to_rev.version,
        from_revision_id=from_rev.id,
        to_revision_id=to_rev.id,
        changes=changes,
    )


@router.get("/{revision_id}", response_model=MonitorRevisionRead)
async def get_revision(
    request: Request,
    monitor_id: int,
    revision_id: int,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> MonitorRevisionRead:
    """One revision, snapshot included.

    Issue #112: member-facing read — snapshot header credentials are
    masked for everyone but a human writer role (see ``_revision_read``).
    """
    await _get_org_monitor(db, org, monitor_id)
    revision = await _get_org_revision(db, org, monitor_id, revision_id)
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    return _revision_read(revision, reveal_secrets=reveal_secrets)


_MONITOR_TYPE_ALLOWLIST = ("http", "tcp", "dns", "grpc", "udp", "browser")
_METHOD_ALLOWLIST = ("GET", "POST", "PUT", "PATCH", "DELETE", "HEAD")
_DNS_RECORD_TYPE_ALLOWLIST = ("A", "AAAA", "CNAME", "MX", "TXT", "NS")
_REGIONS_ALLOWLIST = ("us-east", "eu-west", "ap-south")
# Mirrors schemas.py ``_GRPC_METHOD_RE``: exactly one slash, both sides
# non-empty.
_GRPC_METHOD_RE = re.compile(r"^[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+$")

#: Per-action field sets for browser steps, mirroring the schemas.py
#: step models (``extra="forbid"`` + per-action required fields).
_BROWSER_STEP_FIELDS = {
    "goto": {"name", "action", "timeout_ms", "url"},
    "click": {"name", "action", "timeout_ms", "selector"},
    "fill": {"name", "action", "timeout_ms", "selector", "value"},
    "assert_text": {"name", "action", "timeout_ms", "selector", "text"},
    "assert_visible": {"name", "action", "timeout_ms", "selector"},
    "wait": {"name", "action", "timeout_ms", "selector", "ms"},
}


def _is_real_int(value: Any) -> bool:
    """True for JSON integers — bools are ints in Python, never valid here."""
    return isinstance(value, int) and not isinstance(value, bool)


def _restore_shape_422(detail: str) -> HTTPException:
    return HTTPException(status_code=422, detail=detail)


def _validate_restore_snapshot(
    snapshot: dict[str, Any], *, effective_type: str
) -> None:
    """422 on any malformed-typed snapshot value, before anything is applied.

    Snapshots are normally written by ``monitor_snapshot`` from a live row
    and are well-typed, but a hand-edited or pre-guard snapshot can carry
    nulls, strings, bools, or out-of-range numbers for *any* config field.
    The setattr loop below commits whatever it finds and the response
    serializer then raises a 500 (or, for falsy values the ``or`` fallbacks
    once swallowed, commits a blanked field). Only snapshot-carried values
    are checked — the stored row is already valid — with the same bounds
    the create schema enforces. FK existence is checked separately.
    ``effective_type`` (snapshot over stored, resolved by key presence) is
    needed for the type-scoped format checks, e.g. ``grpc_method``.
    """
    if "url" in snapshot:
        value = snapshot["url"]
        # Column is String(2048): an over-long URL raises an uncaught
        # Postgres DataError (not IntegrityError) at commit — a 500 the
        # SQLite test suite cannot reproduce. Create enforces 8..2048.
        if not isinstance(value, str) or not 8 <= len(value) <= 2048:
            raise _restore_shape_422("Invalid monitor url")
    if "name" in snapshot:
        value = snapshot["name"]
        if not isinstance(value, str) or not 1 <= len(value) <= 120:
            raise _restore_shape_422("Invalid monitor name")
    if "method" in snapshot and snapshot["method"] not in _METHOD_ALLOWLIST:
        raise _restore_shape_422("Invalid monitor method")
    if "interval_seconds" in snapshot:
        value = snapshot["interval_seconds"]
        if not _is_real_int(value) or not 30 <= value <= 86400:
            raise _restore_shape_422("Invalid monitor interval_seconds")
    if "timeout_ms" in snapshot:
        value = snapshot["timeout_ms"]
        if not _is_real_int(value) or not 100 <= value <= 60000:
            raise _restore_shape_422("Invalid monitor timeout_ms")
    if "expected_status" in snapshot:
        value = snapshot["expected_status"]
        if not _is_real_int(value) or not 100 <= value <= 599:
            raise _restore_shape_422("Invalid monitor expected_status")

    def _opt_str(field: str, *, max_len: int) -> None:
        value = snapshot[field]
        if value is not None and (
            not isinstance(value, str) or len(value) > max_len
        ):
            raise _restore_shape_422(f"Invalid monitor {field}")

    def _opt_int(field: str, *, lo: int, hi: int) -> None:
        value = snapshot[field]
        if value is not None and (not _is_real_int(value) or not lo <= value <= hi):
            raise _restore_shape_422(f"Invalid monitor {field}")

    def _opt_fk(field: str) -> None:
        value = snapshot[field]
        if value is not None and (not _is_real_int(value) or value < 1):
            raise _restore_shape_422(f"Invalid monitor {field}")

    if "keyword" in snapshot:
        _opt_str("keyword", max_len=255)
    if "monitor_type" in snapshot and snapshot["monitor_type"] not in _MONITOR_TYPE_ALLOWLIST:
        raise _restore_shape_422("Invalid monitor monitor_type")
    if (
        "dns_record_type" in snapshot
        and snapshot["dns_record_type"] not in _DNS_RECORD_TYPE_ALLOWLIST
    ):
        raise _restore_shape_422("Invalid monitor dns_record_type")
    if "dns_expected_value" in snapshot:
        _opt_str("dns_expected_value", max_len=255)
    if "grpc_method" in snapshot:
        _opt_str("grpc_method", max_len=255)
        if effective_type == "grpc":
            # Create requires a non-empty "Service/Method" value for
            # grpc monitors (schemas._valid_grpc_method); a snapshot
            # carrying "bogus" or null would otherwise commit as-is.
            value = snapshot["grpc_method"]
            if not isinstance(value, str) or not _GRPC_METHOD_RE.match(value):
                raise _restore_shape_422("Invalid monitor grpc_method")
    if "grpc_use_tls" in snapshot:
        value = snapshot["grpc_use_tls"]
        if value is not None and not isinstance(value, bool):
            raise _restore_shape_422("Invalid monitor grpc_use_tls")
    if "udp_payload" in snapshot:
        _opt_str("udp_payload", max_len=65536)
    if "udp_expected_response" in snapshot:
        _opt_str("udp_expected_response", max_len=255)
    if "browser_steps" in snapshot:
        value = snapshot["browser_steps"]
        if value is not None and not isinstance(value, list):
            raise _restore_shape_422("Invalid monitor browser_steps")
    if "ssl_expiry_warn_days" in snapshot:
        _opt_int("ssl_expiry_warn_days", lo=0, hi=365)
    if "request_headers_json" in snapshot:
        value = snapshot["request_headers_json"]
        if value is not None and not isinstance(value, str):
            raise _restore_shape_422("Invalid monitor request_headers_json")
        if isinstance(value, str) and value != "":
            # Create requires a JSON object of string headers
            # (schemas._valid_headers_json); a non-JSON blob would
            # otherwise commit and silently disable custom headers.
            try:
                parsed = json.loads(value)
            except ValueError:
                raise _restore_shape_422(
                    "Invalid monitor request_headers_json"
                ) from None
            if not isinstance(parsed, dict) or not all(
                isinstance(k, str) and isinstance(v, str)
                for k, v in parsed.items()
            ):
                raise _restore_shape_422("Invalid monitor request_headers_json")
    if "request_body" in snapshot:
        value = snapshot["request_body"]
        if value is not None and not isinstance(value, str):
            raise _restore_shape_422("Invalid monitor request_body")
    if "json_path_assertion" in snapshot:
        _opt_str("json_path_assertion", max_len=255)
    if "degraded_threshold_ms" in snapshot:
        _opt_int("degraded_threshold_ms", lo=1, hi=300000)
    for fk_field in ("escalation_policy_id", "probe_agent_id", "group_id"):
        if fk_field in snapshot:
            _opt_fk(fk_field)
    if "regions" in snapshot:
        value = snapshot["regions"]
        if (
            not isinstance(value, list)
            or not value
            or any(
                not isinstance(region, str) or region not in _REGIONS_ALLOWLIST
                for region in value
            )
        ):
            raise _restore_shape_422("Invalid monitor regions")
    if "failure_threshold" in snapshot:
        value = snapshot["failure_threshold"]
        if not _is_real_int(value) or not 1 <= value <= 100:
            raise _restore_shape_422("Invalid monitor failure_threshold")
    if "tags" in snapshot:
        value = snapshot["tags"]
        if not isinstance(value, list) or any(
            not isinstance(tag, str) or not tag.strip() or len(tag.strip()) > 50
            for tag in value
        ):
            # Mirrors schemas._clean_tags (strip, no blank entries, max
            # 50 chars); create rejects what restore used to commit.
            raise _restore_shape_422("Invalid monitor tags")
    if "is_active" in snapshot and not isinstance(snapshot["is_active"], bool):
        raise _restore_shape_422("Invalid monitor is_active")


def _validate_browser_step_shapes(steps: Any, *, timeout_ms: int) -> None:
    """422 on any malformed browser step, before anything is applied.

    Mirrors the schemas.py step models (extra="forbid", per-action
    required fields, bounds). Used for the effective steps of a browser
    restore *and* for ``browser_steps`` carried by a non-browser snapshot,
    where the browser branch below is skipped but the response serializer
    would still reject a malformed step after commit.
    """
    if not isinstance(steps, list):
        raise _restore_shape_422("Invalid monitor browser_steps")
    # Count and first-step rules apply to carried steps whatever the
    # effective type — a non-browser restore used to skip both and
    # commit 11 click-first steps (the browser branch re-checks these
    # inline, harmlessly, before calling).
    if not steps:
        raise _restore_shape_422("Browser monitors require at least one step")
    if len(steps) > MAX_BROWSER_STEPS:
        raise _restore_shape_422(
            f"Browser monitors support at most {MAX_BROWSER_STEPS} steps"
        )
    if not isinstance(steps[0], dict) or steps[0].get("action") != "goto":
        raise _restore_shape_422("The first browser step must be a goto step")

    def _require_str(step: dict, key: str, *, min_len: int, max_len: int) -> str:
        value = step.get(key)
        if not isinstance(value, str) or not min_len <= len(value) <= max_len:
            raise _restore_shape_422(f"Invalid browser step {key!r}")
        return value

    def _optional_str(step: dict, key: str, *, max_len: int) -> str | None:
        value = step.get(key)
        if value is not None and (not isinstance(value, str) or len(value) > max_len):
            raise _restore_shape_422(f"Invalid browser step {key!r}")
        return value

    for step in steps:
        if not isinstance(step, dict):
            raise _restore_shape_422("Invalid browser step")
        action = step.get("action")
        if not isinstance(action, str) or action not in _BROWSER_STEP_FIELDS:
            raise _restore_shape_422("Invalid browser step action")
        if set(step) - _BROWSER_STEP_FIELDS[action]:
            raise _restore_shape_422(
                f"Browser step {action!r} has unexpected fields"
            )
        _require_str(step, "name", min_len=1, max_len=80)
        step_timeout = step.get("timeout_ms", 10000)
        if (
            not _is_real_int(step_timeout)
            or not 100 <= step_timeout <= 30000
        ):
            raise _restore_shape_422("Invalid browser step timeout_ms")
        if step_timeout > timeout_ms:
            raise _restore_shape_422(
                "Each browser step timeout_ms must not exceed the "
                "monitor's timeout_ms"
            )
        if action == "goto":
            goto_url = _require_str(step, "url", min_len=1, max_len=2048)
            try:
                validate_http_url(goto_url)
            except ValueError as exc:
                raise HTTPException(status_code=422, detail=str(exc)) from exc
        elif action in ("click", "assert_visible"):
            _require_str(step, "selector", min_len=1, max_len=500)
        elif action == "fill":
            _require_str(step, "selector", min_len=1, max_len=500)
            fill_value = _require_str(step, "value", min_len=0, max_len=4096)
            if fill_value == FILL_VALUE_MASK:
                raise _restore_shape_422(
                    'fill step value cannot be "***" (the masked '
                    "placeholder); submit the real value"
                )
        elif action == "assert_text":
            _optional_str(step, "selector", max_len=500)
            _require_str(step, "text", min_len=1, max_len=1000)
        elif action == "wait":
            wait_selector = _optional_str(step, "selector", max_len=500)
            wait_ms = step.get("ms")
            if (wait_selector is None) == (wait_ms is None):
                raise _restore_shape_422(
                    "wait steps require exactly one of selector or ms"
                )
            if wait_ms is not None and (
                not _is_real_int(wait_ms) or not 100 <= wait_ms <= 30000
            ):
                raise _restore_shape_422("Invalid browser wait ms")


@router.post("/{revision_id}/restore", response_model=MonitorRead)
async def restore_revision(
    request: Request,
    monitor_id: int,
    revision_id: int,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    # Admin+ only (owner/admin): restoring rewrites live config, so it
    # is deliberately stricter than a plain read.
    _admin: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> MonitorRead:
    """Re-apply a revision's snapshot to the monitor.

    The restore itself is recorded as a new revision
    (``Restored from vN``) and audited (``monitor.restore``), so the
    history stays a truthful timeline. FK targets in the snapshot
    (escalation policy, group, probe agent) must still exist in the
    org — a 400 otherwise, never a dangling id.

    The effective restored row (snapshot over stored values) is
    validated before it is applied: a snapshot that would leave a
    ``dns`` monitor agent-assigned is a 422, the same invariant create
    and PATCH enforce (issue #205), and the row is left completely
    unchanged.

    The response carries the restored monitor's header credentials
    masked for everyone but a human writer role — the same policy as the
    revision reads above and ``monitors._monitor_read`` (issue #227).
    """
    monitor = await _get_org_monitor(db, org, monitor_id)
    revision = await _get_org_revision(db, org, monitor_id, revision_id)
    snapshot = revision.snapshot
    if not snapshot:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Revision snapshot is invalid",
        )
    # ``monitor_type`` distinguishes an ABSENT key from an explicit
    # falsy value the same way ``probe_agent_id`` does — an ``or``
    # fallback would validate the stored value while the setattr loop
    # commits the snapshot's null/0/False/"". The effective type is
    # resolved up here because _validate_restore_snapshot needs it for
    # the type-scoped format checks (e.g. grpc_method).
    effective_type = (
        snapshot["monitor_type"] if "monitor_type" in snapshot else monitor.monitor_type
    )
    # Malformed-typed values for any config field are a 422 before the
    # FK checks or the setattr loop — never a 500 from the serializer or
    # a committed blanked field (see _validate_restore_snapshot).
    _validate_restore_snapshot(snapshot, effective_type=effective_type)
    if snapshot.get("escalation_policy_id") is not None:
        await _check_org_reference(
            db, org, EscalationPolicy, snapshot["escalation_policy_id"],
            "Escalation policy",
        )
    if snapshot.get("group_id") is not None:
        await _check_org_reference(
            db, org, MonitorGroup, snapshot["group_id"], "Monitor group"
        )
    if snapshot.get("probe_agent_id") is not None:
        await _check_org_reference(
            db, org, ProbeAgent, snapshot["probe_agent_id"], "Probe agent"
        )
    # Validation below runs against the EFFECTIVE restored row: the
    # snapshot's value for a field it carries, the stored one otherwise.
    # ``monitor_type`` and ``url`` distinguish an ABSENT key from an
    # explicit falsy value the same way ``probe_agent_id`` does — an
    # ``or`` fallback would validate the stored value while the setattr
    # loop commits the snapshot's null/0/False/"". (The allowlist check
    # for a carried ``monitor_type`` already ran in
    # ``_validate_restore_snapshot`` above.) Both guards run before
    # anything is applied, so a rejected restore leaves the row wholly
    # untouched (no partial field application, no revision row).
    # ``url`` distinguishes an ABSENT key from an explicit falsy value
    # the same way ``probe_agent_id`` does: an ``or`` fallback here would
    # validate the stored URL while the setattr loop below commits the
    # snapshot's null/0/False/"" — a 500 on the response serializer (or
    # a committed empty URL) for an edit validation never saw.
    effective_url = snapshot["url"] if "url" in snapshot else monitor.url
    if not isinstance(effective_url, str) or not effective_url.strip():
        raise HTTPException(status_code=422, detail="Invalid monitor URL")
    effective_agent_id = (
        snapshot["probe_agent_id"]
        if "probe_agent_id" in snapshot
        else monitor.probe_agent_id
    )
    # Issue #205: a DNS monitor can never be agent-assigned. Create
    # (``schemas.MonitorCreateRequest``) and PATCH
    # (``monitors.update_monitor``) both reject the effective
    # (dns, assigned) pair with this 422; restore was the one save-time
    # write path that did not. The hole needs only a legacy snapshot —
    # one written before ``probe_agent_id`` joined
    # ``MONITOR_CONFIG_FIELDS`` carries no such key, so the fallback
    # above resolves to the monitor's STORED assignment and the setattr
    # loop below applies ``monitor_type=dns`` while leaving the
    # assignment in place. Nothing downstream checks such a row: the
    # cloud worker skips agent-assigned monitors, agent job polling has
    # no ``monitor_type`` filter and the shipped runner refuses dns
    # jobs — so the monitor is checked by nobody and posts a permanent
    # false DOWN plus incidents, instead of the clean 422 PATCH returns
    # for the identical end state. The test is on the effective pair,
    # so a snapshot that DOES carry ``probe_agent_id`` alongside dns is
    # rejected too and key presence cannot bypass the guard.
    # V17: gRPC / UDP monitors share the DNS restriction — create, PATCH,
    # and config import all reject an agent-assigned grpc/udp row, and
    # restore must enforce the same effective-pair invariant. V18 adds
    # browser: browser checks run only on the cloud worker, so an
    # agent-assigned restore would never execute (same false-DOWN mode).
    if (
        effective_type in ("dns", "grpc", "udp", "browser")
        and effective_agent_id is not None
    ):
        raise HTTPException(
            status_code=422,
            detail=(
                f"{effective_type.upper()} monitors cannot be assigned to a "
                "probe agent (only http/tcp monitors can in V16)"
            ),
        )
    # V16.4 fix (Issue #62 SSRF): a restored UNASSIGNED monitor must
    # not smuggle a private target past the save-time guard (snapshots
    # can predate the guard or be hand-edited) — it would return to
    # cloud execution. Agent-assigned restores follow the same
    # exemption as create/update: the trusted runner executes them.
    if effective_agent_id is None:
        try:
            if effective_type == "http":
                validate_http_url(effective_url)
            elif effective_type in ("tcp", "grpc", "udp"):
                # V17: grpc/udp targets are host:port, like tcp — the
                # same save-time SSRF shape check applies.
                validate_tcp_target(effective_url)
            elif effective_type == "dns":
                # Issue #96 (SSRF): restore is a fifth save-time write
                # path for url + monitor_type, and a snapshot can predate
                # the guard or be hand-edited. Without this branch a
                # restored dns row could park an internal target that the
                # create/PATCH/import guards all reject. It also closes
                # the shape gap this path never had: unlike create and
                # PATCH, restore never ran ``_valid_dns_hostname``, so a
                # port- or userinfo-dressed value could be restored too.
                validate_dns_hostname(effective_url)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
    # V18: a restored browser monitor gets the same effective-row
    # validation as create/PATCH/config-import. Snapshots can predate
    # the guards or be hand-edited, so without this a restore could
    # smuggle a private goto target, a <60s interval, a non-us-east
    # region, or a step timeout above the monitor timeout back into
    # cloud execution. Browser + agent was already rejected above, so
    # an effective browser row here is always cloud-executed.
    if effective_type == "browser":
        # Hand-edited / pre-guard snapshots can carry wrong-typed values
        # (null, strings, bools) — every comparison below must reject
        # those with a 422, never raise TypeError/AttributeError (HTTP 500).
        if not isinstance(effective_url, str) or not effective_url.strip():
            raise HTTPException(status_code=422, detail="Invalid browser URL")
        try:
            validate_http_url(effective_url)
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        effective_steps = (
            snapshot["browser_steps"]
            if "browser_steps" in snapshot
            else monitor.browser_steps
        )
        effective_timeout = (
            snapshot["timeout_ms"] if "timeout_ms" in snapshot else monitor.timeout_ms
        )
        effective_interval = (
            snapshot["interval_seconds"]
            if "interval_seconds" in snapshot
            else monitor.interval_seconds
        )
        effective_regions = (
            snapshot["regions"] if "regions" in snapshot else monitor.regions
        )
        if (
            not isinstance(effective_timeout, int)
            or isinstance(effective_timeout, bool)
            or not 100 <= effective_timeout <= 60000
        ):
            raise HTTPException(
                status_code=422, detail="Invalid browser timeout_ms"
            )
        if (
            not isinstance(effective_interval, int)
            or isinstance(effective_interval, bool)
        ):
            raise HTTPException(
                status_code=422,
                detail="Browser monitors require an interval of at least "
                "60 seconds",
            )
        if not isinstance(effective_steps, list) or not effective_steps:
            raise HTTPException(
                status_code=422,
                detail="Browser monitors require at least one step",
            )
        if len(effective_steps) > MAX_BROWSER_STEPS:
            raise HTTPException(
                status_code=422,
                detail=f"Browser monitors support at most {MAX_BROWSER_STEPS} steps",
            )
        if not isinstance(effective_steps[0], dict) or effective_steps[0].get(
            "action"
        ) != "goto":
            raise HTTPException(
                status_code=422,
                detail="The first browser step must be a goto step",
            )
        _validate_browser_step_shapes(effective_steps, timeout_ms=effective_timeout)
        if effective_interval < 60:
            raise HTTPException(
                status_code=422,
                detail=(
                    "Browser monitors require an interval of at least "
                    "60 seconds"
                ),
            )
        if not isinstance(effective_regions, list) or list(effective_regions) != [
            "us-east"
        ]:
            raise HTTPException(
                status_code=422,
                detail='Browser monitors currently run only in "us-east"',
            )
    elif "browser_steps" in snapshot and snapshot["browser_steps"] is not None:
        # Non-browser effective type: the browser branch above is skipped,
        # but the setattr loop would still commit carried steps and the
        # response serializer would reject a malformed step after commit.
        # Modern snapshots store None here; anything carried must at
        # least be well-formed steps.
        _validate_browser_step_shapes(
            snapshot["browser_steps"],
            timeout_ms=(
                snapshot["timeout_ms"]
                if "timeout_ms" in snapshot
                else monitor.timeout_ms
            ),
        )
    # Issue #180: a snapshot can predate a rename that moved its name
    # onto another monitor — restoring it would collide with the new
    # ``uq_monitors_org_name`` constraint at commit. Probe first so the
    # conflict is a clean 409 (mirroring the create/rename guards), and
    # translate the race at commit below. The captured plain values
    # survive the ``rollback()`` that expires ORM instances.
    name_restored = (
        isinstance(snapshot.get("name"), str) and snapshot["name"] != monitor.name
    )
    restored_name = snapshot["name"] if name_restored else ""
    restore_monitor_id = monitor.id
    restore_org_id = org.id
    revision_attempt: tuple[int, int] | None = None
    if name_restored and await _restore_name_conflict(
        db, restore_org_id, restored_name, restore_monitor_id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A monitor with this name already exists in your organization",
        )
    # Fields missing from a (hand-edited) snapshot are left untouched
    # rather than blanked — restore only what the revision recorded.
    for field in MONITOR_CONFIG_FIELDS:
        if field in snapshot:
            setattr(monitor, field, snapshot[field])
    try:
        recorded = await record_revision(
            db,
            org.id,
            monitor,
            changed_by_id=actor_id,
            change_summary=f"Restored from v{revision.version}",
        )
        # Issue #186: a plain tuple captured before the try, because the
        # rollback below expires ORM instances and the re-probe needs the
        # version this request attempted.
        revision_attempt = (restore_monitor_id, recorded.version)
        await record_audit(
            db,
            org.id,
            "monitor.restore",
            resource_type="monitor",
            resource_id=monitor.id,
            actor_user_id=actor_id,
            metadata={
                "name": monitor.name,
                "revision_id": revision.id,
                "restored_from_version": revision.version,
            },
            ip_address=ip_addr,
        )
        await db.commit()
    except IntegrityError:
        await db.rollback()
        if name_restored and await _restore_name_conflict(
            db, restore_org_id, restored_name, restore_monitor_id
        ):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="A monitor with this name already exists in your organization",
            ) from None
        # Issue #186: the other thing this commit can collide on — a
        # concurrent PATCH/restore that committed our version first.
        if revision_attempt is not None:
            conflict = await revision_race_conflict(db, revision_attempt)
            if conflict is not None:
                raise conflict from None
        # Neither race — a genuine integrity failure stays visible.
        raise
    # V16.2: stamp the response-only agent name (see monitors.py —
    # kept inline here to avoid an import cycle with that module).
    if monitor.probe_agent_id is not None:
        monitor.probe_agent_name = await db.scalar(
            select(ProbeAgent.name).where(ProbeAgent.id == monitor.probe_agent_id)
        )
    # Issue #227: serialize through the monitor module's redaction helper
    # instead of returning the raw ORM row. ``response_model=MonitorRead``
    # validated that row without ever consulting the redaction policy, so
    # the restored snapshot's headers went back in full — to a caller that
    # submitted no credentials at all, and (worse) possibly *historical*
    # ones already rotated out of the live row. An API-key principal is
    # masked here exactly as it is on every revision read below.
    #
    # Restore has no request body, so only the principal rule applies;
    # the "did this request carry the field" half of
    # ``monitors._write_response_reveal`` has nothing to test.
    #
    # Function-level import: ``app.api.v1.monitors`` imports this module
    # at module level, so a top-level import here would be circular.
    from app.api.v1.monitors import _CREDENTIAL_FIELDS, _monitor_read

    reveal_fields = (
        frozenset(_CREDENTIAL_FIELDS)
        if can_reveal_credentials(
            membership.role, is_api_key=is_api_key_principal(request)
        )
        else frozenset()
    )
    return _monitor_read(monitor, reveal_fields=reveal_fields)
