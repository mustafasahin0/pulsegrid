"""V10.2: config-as-code — JSON export, import & config snapshots.

``GET /config/export`` serialises the org's monitors and SLOs into a
portable JSON document (configuration only — no ids, no runtime state,
no org-local references). ``POST /config/import`` upserts such a
document back: monitors match existing rows by name, SLOs by
(monitor name, SLO name). ``dry_run`` (the default) previews the plan
without writing anything; a real apply is idempotent — unchanged items
are skipped — and records a ``config_snapshots`` row so every applied
config becomes history. ``GET /config/snapshots`` lists that history,
newest first, payload included.

Every monitor an apply creates or effectively changes also records a
``monitor_revisions`` row (issue #144), so the monitor history stays one
timeline no matter which write path produced the change: import is a
first-class create/update path and is not covered by the bulk
pause/resume/tags exemption ``monitor_revisions`` documents.

Items that cannot be applied — a plan monitor limit, an SLO whose
monitor is unknown to the org, a ``dns`` spec matching an agent-assigned
monitor (#157) — are reported as ``error`` items and skipped; the rest
of the payload still applies. Reads (export,
snapshots) are open to all org members; the import mutates and
requires owner/admin. Both reads mask the monitored target's header
credentials for everyone but a *human* writer role (#70 for the export,
#117 for the snapshot payload), so an open read never hands a member a
credential they have no business reaching.

Because those masks are what the import receives back, an incoming header
value equal to the sentinel means "withheld", not "the new value": import
never writes a mask over a stored credential and reports the withheld
fields in its plan (#228). See :func:`_guard_withheld_credentials`.
"""
import json
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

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
from app.core.browser_steps import FILL_VALUE_MASK, mask_fill_values
from app.core.database import get_db
from app.core.redact import (
    REDACTED_VALUE,
    can_reveal_credentials,
    redact_headers,
)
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
    ConfigSnapshotListResponse,
    ConfigSnapshotRead,
)

router = APIRouter(prefix="/config", tags=["config"])

#: Bumped when the export/import document shape changes incompatibly.
EXPORT_VERSION = 1

# (target_pct, window_days, burn_rate_threshold) — the SLO fields an
# import can create or change (the name is the match key, not a value).
SloValues = tuple[float, int, float]

#: The stored-payload field whose values are credentials for the
#: monitored target (issue #117). It is the same free-form header map
#: #70 masks on the monitor's current reads and #112 masks on revision
#: snapshots — but a config snapshot retains it *verbatim inside the
#: whole import document*, and ``GET /config/snapshots`` is open to every
#: org member, so a member could otherwise recover the value of a
#: credential an admin rotated out of the live monitor (revocation by
#: editing the monitor does not remove member access to the old secret,
#: and the history has no retention limit on the read path). Masking
#: follows the shared policy
#: (:func:`~app.core.redact.can_reveal_credentials`): full values go only
#: to a *human* writer role — everyone else, API keys of either scope
#: included, receives the key-preserving mask, so a member can still see
#: which headers a payload monitor sent without learning any of them.
#:
#: ``request_body`` is deliberately left visible: #70 (``MonitorRead``
#: and ``/config/export``) and #112 (revision snapshots) both classify the
#: probe payload as *not* a member-facing credential surface, and a member
#: can read the live monitor's body anyway — masking it here alone would
#: add no protection and would make the three surfaces disagree.
#:
#: The mask is response-only and the payload is never redacted at persist
#: time: only ``WriterRole`` callers can create a snapshot and only a
#: human writer can read the full document back, so storing the real
#: values is what keeps a snapshot re-importable as-is (the module's
#: documented purpose). Redacting on write would replace every stored
#: credential with ``********`` for everyone, writers included.
_CREDENTIAL_PAYLOAD_FIELD = "request_headers"


def _mask_payload_entry(entry: dict[str, Any]) -> dict[str, Any]:
    """One payload monitor entry with its header values masked.

    Copies rather than mutates: the dict comes from the parsed stored
    payload and must never be written back.
    """
    masked = dict(entry)
    headers = masked.get(_CREDENTIAL_PAYLOAD_FIELD)
    if headers is None:
        # A payload monitor that never had custom headers must not grow a
        # masked one (#70's convention, same as ``redact_headers_json``).
        return masked
    if not isinstance(headers, dict):
        # Only reachable through a hand-edited row; the raw value may
        # itself carry a credential, so it is masked whole.
        masked[_CREDENTIAL_PAYLOAD_FIELD] = REDACTED_VALUE
        return masked
    masked[_CREDENTIAL_PAYLOAD_FIELD] = redact_headers(headers)
    return masked


def _mask_snapshot_payload(payload_json: str) -> str:
    """A response-safe copy of a stored import document.

    Anything whose shape is not the document ``import_config`` writes —
    unparseable text, a non-object root, a ``monitors`` value that is not
    a list, or an entry that is not an object — is masked *whole*. Such a
    row could only have come from a hand-edited database, its text may
    carry a credential anywhere in it, and it cannot be proven safe field
    by field; that is the same defensive stance
    :func:`~app.core.redact.redact_headers_json` documents for a
    malformed header column. Snapshot metadata (name, format, counts,
    author, timestamp) lives in its own columns and is never masked.
    """
    if not payload_json:
        return payload_json
    try:
        document = json.loads(payload_json)
    except ValueError:
        return REDACTED_VALUE
    monitors = document.get("monitors") if isinstance(document, dict) else None
    if not isinstance(monitors, list):
        return REDACTED_VALUE
    masked_monitors: list[dict[str, Any]] = []
    for entry in monitors:
        if not isinstance(entry, dict):
            return REDACTED_VALUE
        masked_monitors.append(_mask_payload_entry(entry))
    masked_document = dict(document)
    masked_document["monitors"] = masked_monitors
    return json.dumps(masked_document)


def _snapshot_read(
    snapshot: ConfigSnapshot, *, reveal_secrets: bool
) -> ConfigSnapshotRead:
    """Serialize a snapshot row, masking payload credentials.

    Issue #117: mirrors ``monitor_revisions._revision_read`` — the mask
    is applied to the response object, never to the ORM row. Writing it
    back would dirty the live instance and could persist ``********``
    over the real stored document, silently destroying the snapshot's
    re-importable payload for the writers who depend on it.
    """
    read = ConfigSnapshotRead.model_validate(snapshot)
    if not reveal_secrets:
        read.payload_json = _mask_snapshot_payload(read.payload_json)
    return read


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
    # V17: a UDP payload may carry credentials for the monitored target,
    # so a member-facing export masks it to the same sentinel the
    # header values use — importing such a document preserves the stored
    # payload instead of clobbering it (see _guard_withheld_credentials).
    udp_payload = monitor.udp_payload
    if not reveal_secrets and udp_payload is not None:
        udp_payload = REDACTED_VALUE
    # V18: fill-step values may carry credentials — mask them to "***"
    # in member-facing exports (writers with reveal see the real steps).
    browser_steps = monitor.browser_steps
    if not reveal_secrets and browser_steps:
        browser_steps = mask_fill_values(browser_steps)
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
        # V17: gRPC / UDP configuration.
        grpc_method=monitor.grpc_method,
        grpc_use_tls=monitor.grpc_use_tls,
        udp_payload=udp_payload,
        udp_expected_response=monitor.udp_expected_response,
        browser_steps=browser_steps,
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
        # V17: always applied (defaults None), so an import that
        # changes the type also clears the other type's config —
        # the same normalization the monitors API applies.
        "grpc_method": spec.grpc_method,
        "grpc_use_tls": spec.grpc_use_tls,
        "udp_payload": spec.udp_payload,
        "udp_expected_response": spec.udp_expected_response,
        # V18: dicts — the property setter serializes with json.dumps.
        "browser_steps": (
            [step.model_dump() for step in spec.browser_steps]
            if spec.browser_steps is not None
            else None
        ),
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


def _stored_header_values(monitor: Monitor | None) -> dict[str, str] | None:
    """The monitor's stored header map, or ``None`` when there is nothing to keep.

    Issue #228: the stored row is the only place a withheld credential's real
    value still exists, so this is what a masked import has to preserve. A
    corrupt column yields ``None`` rather than raising — an import must not
    500 on a row it is about to leave untouched.
    """
    if monitor is None or not monitor.request_headers_json:
        return None
    try:
        parsed = json.loads(monitor.request_headers_json)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def _withheld_header_keys(spec: ConfigMonitorImport) -> list[str]:
    """Header keys whose incoming value is the redaction sentinel (#228).

    ``GET /config/export`` and the #117 snapshot mask replace every header
    *value* with :data:`REDACTED_VALUE` and deliberately keep the keys, so a
    document handed to a member — or to an API key of either scope, which
    ``can_reveal_credentials`` masks too — comes back with the key set intact
    and the values replaced. Matching the sentinel is what separates "the
    caller was not shown this value" from "this is the value the monitor
    should send".
    """
    headers = spec.request_headers
    if not isinstance(headers, dict):
        return []
    return [key for key, value in headers.items() if value == REDACTED_VALUE]


def _guard_browser_fill_steps(
    values: dict[str, object],
    spec: ConfigMonitorImport,
    *,
    stored_steps: list[dict[str, Any]] | None,
) -> bool:
    """V18: resolve masked fill values in imported browser steps.

    A member export masks fill values to the ``"***"`` sentinel, just
    like header values. Each masked fill is replaced with the stored
    value of the stored fill step with the same selector (consumed
    one-for-one so duplicate selectors cannot alias). Returns ``True``
    when a masked fill could not be resolved from a stored monitor —
    the caller then rejects the item instead of writing the sentinel
    or dropping the whole step list.
    """
    incoming = values.get("browser_steps")
    if not isinstance(incoming, list):
        return False
    masked_indexes = [
        i
        for i, step in enumerate(incoming)
        if isinstance(step, dict)
        and step.get("action") == "fill"
        and step.get("value") == FILL_VALUE_MASK
    ]
    if not masked_indexes:
        return False
    if not stored_steps:
        return True
    guarded = [dict(step) if isinstance(step, dict) else step for step in incoming]
    consumed: set[int] = set()
    for i in masked_indexes:
        selector = incoming[i].get("selector")
        match = next(
            (
                j
                for j, stored in enumerate(stored_steps)
                if j not in consumed
                and isinstance(stored, dict)
                and stored.get("action") == "fill"
                and stored.get("selector") == selector
                and stored.get("value") not in (None, FILL_VALUE_MASK)
            ),
            None,
        )
        if match is None:
            return True
        consumed.add(match)
        guarded[i]["value"] = stored_steps[match]["value"]
    values["browser_steps"] = guarded
    return False


def _guard_withheld_credentials(
    values: dict[str, object],
    spec: ConfigMonitorImport,
    *,
    stored_headers: dict[str, str] | None,
    stored_steps: list[dict[str, Any]] | None = None,
) -> tuple[list[str], bool, bool]:
    """Issue #228: make a masked header value mean "no change supplied".

    Without this the import persists the literal ``********`` over the live
    credential and returns ``200`` — silent, destructive data loss, because
    :func:`_monitor_changed` diffs headers as *parsed dicts* and so a masked
    document is guaranteed to look like a change instead of being skipped as
    unchanged. The standard backup/restore and promote-config-between-
    environments workflow therefore destroyed the credentials it was carrying.

    A withheld key resolves to the value already stored for it, so the guard
    is per value rather than all-or-nothing: a document that carries real
    values next to masked ones still applies the real ones.

    The result is written back only when it differs from what the row already
    holds. When nothing in the payload contradicts the stored row the key is
    *removed* from ``values`` entirely, so the column is not rewritten — a
    re-serialisation would change the raw text and could file a revision
    snapshot that differs from the stored one — and the ORM row is not marked
    dirty. That is the trap :func:`_snapshot_read` documents for #117: a mask
    written back to a live instance persists over the real credential.

    On the create path there is no stored value to resolve to, so a withheld
    key is simply not written. A monitor without the header is recoverable;
    one whose probe sends a literal star as its credential fails every check
    with no visible cause.

    V17 extends the same rule to ``udp_payload``: a masked export carries
    the sentinel for the payload, and the import drops the key so an update
    preserves the stored payload (and a create writes no payload) instead
    of storing the literal placeholder.

    Returns ``(withheld header key names, udp_payload was masked,
    browser fill value(s) masked but unresolvable)`` so the caller can
    report them in the plan. A masked fill that resolves against a
    stored monitor is substituted in place and is not flagged; only an
    unresolvable sentinel (no stored monitor, or no stored fill with
    the same selector) surfaces, as an error item.
    """
    withheld = _withheld_header_keys(spec)
    udp_payload_withheld = spec.udp_payload == REDACTED_VALUE
    if udp_payload_withheld:
        # Sentinel means "not shown": never write it back. Dropping the
        # key preserves the stored value on update and writes none on
        # create, exactly like a withheld header key.
        values.pop("udp_payload", None)
    browser_steps_withheld = _guard_browser_fill_steps(
        values, spec, stored_steps=stored_steps
    )
    if not withheld:
        # No sentinel anywhere in the document: keep the established
        # behaviour exactly, including ``{}`` / ``None`` meaning "no headers"
        # (which clears the column) and a fully revealed export round-tripping
        # every credential.
        return [], udp_payload_withheld, browser_steps_withheld
    preserved = dict(stored_headers or {})
    for key, value in (spec.request_headers or {}).items():
        if value != REDACTED_VALUE:
            preserved[key] = value
    if preserved == (stored_headers or {}):
        # Nothing supplied that the row does not already hold.
        values.pop("request_headers_json", None)
    else:
        values["request_headers_json"] = json.dumps(preserved) if preserved else None
    return withheld, udp_payload_withheld, browser_steps_withheld


def _withheld_detail(
    keys: list[str],
    *,
    preserved: bool,
    udp_payload_withheld: bool = False,
    browser_steps_withheld: bool = False,
) -> str | None:
    """Plan text naming the credential values a masked document withheld.

    Issue #228 requires the substitution to be surfaced rather than applied
    silently: an import that quietly no-ops on someone's credentials is the
    same failure with the data loss moved elsewhere. ``ConfigImportItem.detail``
    is the field the import plan already carries per item and the only one the
    config page renders, so the notice travels in it for both a real apply and
    a ``dry_run`` preview.

    Naming the header *keys* is not a new disclosure and is deliberately the
    other half of the mask: ``redact_headers`` keeps keys by design so a member
    can see which headers a monitor sends without learning any of their
    values. No value is ever quoted here. V17 adds the UDP payload to the
    same report.

    Returns ``None`` when nothing was withheld, so an ordinary import's item
    stays exactly as it was.
    """
    if not keys and not udp_payload_withheld and not browser_steps_withheld:
        return None
    outcome = (
        "the stored values were preserved"
        if preserved
        else "there was no stored value to preserve"
    )
    parts: list[str] = []
    if keys:
        parts.append(
            f"{len(keys)} credential header value(s) masked in this document "
            f"({', '.join(keys)})"
        )
    if udp_payload_withheld:
        parts.append("the UDP payload masked in this document")
    if browser_steps_withheld:
        parts.append("browser step fill value(s) masked in this document")
    return f"{' and '.join(parts)} were not applied — {outcome}"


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


async def _flush_staged_revisions_or_map_race(
    db: AsyncSession, revision_attempts: list[tuple[int, int]]
) -> None:
    """Flush the revisions this import has staged, mapping a lost race to 409.

    Issue #186: ``record_revision`` only *stages* and autoflush is not disabled
    on ``AsyncSessionLocal``, so a staged revision's INSERT is executed by
    whichever comes first — the next query or the next explicit flush. Both can
    sit far above ``import_config``'s ``except IntegrityError``, which wraps
    only the final ``commit()``: the unconditional, PK-assigning
    ``await db.flush()`` that writes the config snapshot is enough on its own,
    and a single-monitor import reaches it with the revision still pending.
    There the rejected insert escaped as a bare 500 on an ordinary import
    instead of the 409 the PATCH and restore paths return.

    Flushing here, immediately after staging, makes the surfacing point
    deterministic and inside this handler. It is also the last chance it can
    surface: once the INSERT has succeeded, no later flush or autoflush can
    raise it again, so the ``commit()`` handler stays correct unchanged.

    Attribution is by re-probe, never by error text — SQLite's message names
    the columns but not the constraint, and Postgres' names the constraint but
    not the columns. ``revision_race_conflict`` returns ``None`` for a pair
    nobody holds and the caller then bare-raises, so a genuine integrity
    failure stays visible rather than being relabelled a conflict.
    """
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        conflict = await revision_race_conflict(db, *revision_attempts)
        if conflict is not None:
            raise conflict from None
        raise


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
    monitor_rows = (
        await db.scalars(select(Monitor).where(Monitor.org_id == org.id))
    ).all()
    slo_rows = (
        await db.scalars(select(SloTarget).where(SloTarget.org_id == org.id))
    ).all()
    # Issue #180: name-keyed lookups are only safe while names are unique.
    # Databases that predate migration 0063 (or were seeded around the API
    # guards) can still hold duplicate monitor names per org / SLO names per
    # monitor; a dict comprehension would collapse them and this importer
    # would silently update whichever row the unordered query kept last.
    # Detect the ambiguous names up front and drop them from the lookups so
    # every spec that resolves against one fails closed with an explicit
    # error item instead. Payload-internal duplicates (#144) are unaffected:
    # ``ambiguous_monitor_names``/``ambiguous_slo_keys`` are computed from
    # the STORED rows only, and the create path below still joins ``existing``
    # so a later spec resolves against the row an earlier one created.
    monitor_name_counts: dict[str, int] = {}
    for row in monitor_rows:
        monitor_name_counts[row.name] = monitor_name_counts.get(row.name, 0) + 1
    ambiguous_monitor_names = {
        name for name, count in monitor_name_counts.items() if count > 1
    }
    existing = {
        row.name: row
        for row in monitor_rows
        if row.name not in ambiguous_monitor_names
    }
    slo_key_counts: dict[tuple[int, str], int] = {}
    for row in slo_rows:
        key = (row.monitor_id, row.name)
        slo_key_counts[key] = slo_key_counts.get(key, 0) + 1
    ambiguous_slo_keys = {key for key, count in slo_key_counts.items() if count > 1}
    slo_by_key = {
        (row.monitor_id, row.name): row
        for row in slo_rows
        if (row.monitor_id, row.name) not in ambiguous_slo_keys
    }

    items: list[ConfigImportItem] = []
    monitors_created = monitors_updated = 0
    slos_created = slos_updated = 0
    # (monitor, snapshot-at-this-point, change_summary) triples whose
    # revision cannot be staged yet: ``record_revision`` must reference
    # ``monitor.id``, and a monitor created by this payload has no PK until
    # the create-path flush below. Issue #144. The snapshot is captured HERE
    # and not at staging time, because one payload may name the same
    # monitor more than once — ``ConfigImportRequest.monitors`` carries no
    # name-uniqueness validator, and the create path below joins
    # ``existing`` so a later spec resolves against the row an earlier one
    # created. Deferring the live ORM object instead would collapse every
    # deferred revision onto the payload's final state: identical
    # snapshots, an empty diff between consecutive versions, and a restore
    # of an early version that returns 200 while changing nothing. Only
    # ever appended to on a real apply — never a dry run.
    pending_revisions: list[tuple[Monitor, dict[str, Any], str]] = []
    # Issue #186: the ``(monitor_id, version)`` pairs this import stages,
    # captured as plain ints as they are written. One commit writes them all,
    # so a collision with a concurrent PATCH/restore can land on any of them
    # and the re-probe at the commit below has to be able to name every
    # candidate — and must not read ``monitor.id`` off an ORM object after
    # the rollback expires it.
    revision_attempts: list[tuple[int, int]] = []
    # Names of the monitors THIS payload created — the provenance the update
    # branch below needs in order to choose immediate-vs-deferred.
    # ``existing`` is pre-populated from the org's stored monitors and the
    # create path is its only other writer, so a name resolves to exactly one
    # of the two, never both. PK presence cannot substitute for it:
    # ``record_revision`` reads ``max(version)`` with a SELECT and autoflush
    # is not disabled on ``AsyncSessionLocal``, so an intervening revision for
    # a *stored* monitor flushes the session and hands a PK to a monitor an
    # earlier spec created. Testing ``monitor.id`` there sends a
    # payload-created monitor down the immediate branch and files its later
    # change as version 1, ahead of the deferred "Initial configuration" —
    # inverting the timeline. Added to only on a real apply, like
    # ``pending_revisions``.
    payload_created_names: set[str] = set()
    # (monitor name, slo name) → (values, row-or-None) queued earlier in
    # this payload, so duplicate SLO specs diff against the first and
    # update the row it created (None in dry runs — nothing is written).
    pending_slos: dict[tuple[str, str], tuple[SloValues, SloTarget | None]] = {}
    # Count every stored row, not just the unambiguous ones: ambiguous names
    # were dropped from ``existing`` above, and counting the dict would
    # undercount the org (letting a later create slip past the plan limit).
    projected = len(monitor_rows)
    # V18: same counting for the browser-monitor plan cap.
    projected_browser = sum(
        1 for row in monitor_rows if row.monitor_type == "browser"
    )
    browser_cap = PLAN_CATALOG.get(org.plan, PLAN_CATALOG["free"]).max_browser_monitors

    for spec in body.monitors:
        values = _monitor_values(spec)
        # Issue #180: a stored name shared by several rows cannot be
        # resolved — report it instead of updating an arbitrary one. The
        # row(s) stay unchanged and the rest of the payload still applies.
        if spec.name in ambiguous_monitor_names:
            items.append(
                ConfigImportItem(
                    kind="monitor",
                    name=spec.name,
                    action="error",
                    detail=(
                        "Multiple existing monitors share this name — "
                        "rename or delete the duplicates before importing"
                    ),
                )
            )
            continue
        monitor = existing.get(spec.name)
        # Issue #228: a masked document must not overwrite the credentials it
        # was masked *from*. Applied here — after the name resolves and before
        # the change gate — so both the update branch and the create branch
        # below consume the guarded values, and so a spec already reported as
        # an error above (an ambiguous name) never reaches it.
        withheld_keys, udp_payload_withheld, browser_steps_withheld = (
            _guard_withheld_credentials(
                values,
                spec,
                stored_headers=_stored_header_values(monitor),
                stored_steps=monitor.browser_steps if monitor is not None else None,
            )
        )
        if monitor is not None:
            # Issue #157: validate the EFFECTIVE (imported type, stored
            # assignment) pair exactly like the monitors PATCH endpoint —
            # DNS monitors cannot be probe-agent-assigned, and this import
            # schema carries no probe-agent field, so a ``dns`` spec
            # matching an assigned monitor would setattr ``monitor_type``
            # while leaving ``probe_agent_id`` set: the row the create
            # schema and PATCH both reject, which no component checks (the
            # cloud worker skips agent-assigned monitors, ``/me/jobs`` has
            # no type filter, and the agent runner refuses dns) — a
            # permanent false-DOWN every interval instead of the 422 PATCH
            # returns for the identical end state. Report the spec as a
            # per-item error and skip it; the row stays unchanged and the
            # rest of the payload still applies. Same message as the PATCH
            # and create guards.
            if (
                spec.monitor_type in ("dns", "grpc", "udp", "browser")
                and monitor.probe_agent_id is not None
            ):
                items.append(
                    ConfigImportItem(
                        kind="monitor",
                        name=spec.name,
                        action="error",
                        detail=(
                            f"{spec.monitor_type.upper()} monitors cannot be "
                            "assigned to a probe agent "
                            "(only http/tcp monitors can in V16)"
                        ),
                    )
                )
                continue
            # V18: switching a stored monitor to browser counts toward
            # the plan's browser cap (the row itself is not double-counted).
            if (
                spec.monitor_type == "browser"
                and monitor.monitor_type != "browser"
                and projected_browser >= browser_cap
            ):
                items.append(
                    ConfigImportItem(
                        kind="monitor",
                        name=spec.name,
                        action="error",
                        detail=(
                            f"Browser monitor limit reached for plan "
                            f"(max {browser_cap}). Upgrade your plan to add more."
                        ),
                    )
                )
                continue
            # V18: a masked fill that could not be resolved against the
            # stored steps must not overwrite them with the literal mask —
            # report the spec and leave the row unchanged.
            if browser_steps_withheld:
                items.append(
                    ConfigImportItem(
                        kind="monitor",
                        name=spec.name,
                        action="error",
                        detail=(
                            "Browser step fill value(s) are masked in this "
                            "document and no stored value exists to preserve "
                            "them — re-import with the real values"
                        ),
                    )
                )
                continue
            if spec.monitor_type == "browser" and monitor.monitor_type != "browser":
                projected_browser += 1
            changed = _monitor_changed(monitor, values)
            if changed:
                if not body.dry_run:
                    # Issue #144: an effective import update records a
                    # revision exactly like the monitors PATCH path —
                    # snapshot before, apply, snapshot after, stage the
                    # next version with the shared "Changed: <fields>"
                    # summary. ``changed`` above stays the import's own
                    # gate (it decides the reported action and the
                    # idempotence); ``revised`` is the summary's field
                    # list, from the same helper ``monitors.update_monitor``
                    # uses so a revision summary and ``/revisions/diff``
                    # agree on what changed.
                    before = monitor_snapshot(monitor)
                    for field, value in values.items():
                        setattr(monitor, field, value)
                    # One snapshot feeds both the change summary and the
                    # revision row, so the two cannot disagree about what
                    # changed — and it is not recomputed a third time inside
                    # ``record_revision``.
                    after = monitor_snapshot(monitor)
                    revised = changed_fields(before, after)
                    if revised:
                        if spec.name not in payload_created_names:
                            # Already stored when the plan started, so it has
                            # the PK a revision references: write now, at the
                            # point in the payload the change happened, not
                            # after the whole plan is applied.
                            recorded = await record_revision(
                                db,
                                org.id,
                                monitor,
                                changed_by_id=actor_id,
                                change_summary=update_change_summary(revised),
                                snapshot=after,
                            )
                            revision_attempts.append((monitor.id, recorded.version))
                            # Issue #186: flush now, where the race can still
                            # be attributed — see the helper's docstring.
                            await _flush_staged_revisions_or_map_race(
                                db, revision_attempts
                            )
                        else:
                            # Created earlier in this same payload, so defer
                            # it — carrying the snapshot taken right here,
                            # before any later spec can move the row on. The
                            # test is payload provenance, NOT PK presence: an
                            # intervening revision for a stored monitor
                            # autoflushes and can hand this row a PK while it
                            # is still a row this payload created.
                            pending_revisions.append(
                                (monitor, after, update_change_summary(revised))
                            )
                monitors_updated += 1
                action = "update"
            else:
                action = "unchanged"
            items.append(
                ConfigImportItem(
                    kind="monitor",
                    name=spec.name,
                    action=action,
                    # Issue #228: report the withheld credential fields so the
                    # operator can see what the masked document did *not* apply.
                    detail=_withheld_detail(
                        withheld_keys,
                        preserved=True,
                        udp_payload_withheld=udp_payload_withheld,
                        browser_steps_withheld=browser_steps_withheld,
                    ),
                )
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
        # V18: browser creates additionally count toward the plan cap.
        if spec.monitor_type == "browser" and projected_browser >= browser_cap:
            items.append(
                ConfigImportItem(
                    kind="monitor",
                    name=spec.name,
                    action="error",
                    detail=(
                        f"Browser monitor limit reached for plan "
                        f"(max {browser_cap}). Upgrade your plan to add more."
                    ),
                )
            )
            continue
        # V18: a create with a masked fill has nothing to resolve it
        # against — never persist the literal mask as a credential.
        if browser_steps_withheld:
            items.append(
                ConfigImportItem(
                    kind="monitor",
                    name=spec.name,
                    action="error",
                    detail=(
                        "Browser step fill value(s) are masked in this "
                        "document and no stored value exists to preserve "
                        "them — re-import with the real values"
                    ),
                )
            )
            continue
        projected += 1
        if spec.monitor_type == "browser":
            projected_browser += 1
        # The row object is built either way and joins ``existing``:
        # dry runs keep it transient (never added to the session, no PK),
        # so a duplicate name later in the payload and SLO ``monitor``
        # references resolve against it exactly like a real apply would.
        monitor = Monitor(org_id=org.id, **values)
        if not body.dry_run:
            db.add(monitor)
            # This row is one this payload created, whatever PK it ends up
            # with — the provenance the update branch above discriminates on.
            payload_created_names.add(spec.name)
            # Issue #144: version 1 — the initial configuration snapshot,
            # under the same summary the monitors create path records. The
            # row has no PK until the flush below, so it is staged rather
            # than written now, carrying the snapshot captured at creation
            # so a later spec that changes this same row cannot rewrite
            # history.
            pending_revisions.append(
                (monitor, monitor_snapshot(monitor), "Initial configuration")
            )
        existing[spec.name] = monitor
        monitors_created += 1
        items.append(
            ConfigImportItem(
                kind="monitor",
                name=spec.name,
                action="create",
                # Issue #228: on the create path there was no stored value to
                # preserve, so say so rather than implying one was kept.
                detail=_withheld_detail(
                    withheld_keys,
                    preserved=False,
                    udp_payload_withheld=udp_payload_withheld,
                    browser_steps_withheld=browser_steps_withheld,
                ),
            )
        )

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

    if not body.dry_run and pending_revisions:
        # Issue #144: write the revisions the plan deferred, in payload
        # order, each carrying the snapshot captured at its own moment.
        # ``row_snapshot`` is named distinctly because this function binds a
        # different ``snapshot`` (the ``ConfigSnapshot`` payload row) further
        # down, inside the commit block.
        # After the create-path flush above, so the "a revision references
        # the monitor's PK" dependency is explicit rather than incidental —
        # ``record_revision`` autoflushes and would pick the PK up anyway
        # (verified by mutation: moving this loop above the flush changes
        # nothing). After the #78 abort check, so a rolled-back import
        # stages nothing. The ``dry_run`` guard is belt-and-braces too: a
        # dry run never reaches the commit below, and the list is only ever
        # appended to under that guard.
        for monitor_row, row_snapshot, summary in pending_revisions:
            recorded = await record_revision(
                db,
                org.id,
                monitor_row,
                changed_by_id=actor_id,
                change_summary=summary,
                snapshot=row_snapshot,
            )
            revision_attempts.append((monitor_row.id, recorded.version))
            # Issue #186: same guard as the immediate branch above — a deferred
            # revision must not stay pending past this point either.
            await _flush_staged_revisions_or_map_race(db, revision_attempts)

    for spec in body.slos:
        # Issue #180: an ambiguous monitor name cannot be resolved to one
        # row — report it (checked before the not-found branch, since an
        # ambiguous name was dropped from ``existing`` and would otherwise
        # masquerade as "not found").
        if spec.monitor in ambiguous_monitor_names:
            items.append(
                ConfigImportItem(
                    kind="slo",
                    name=spec.name,
                    action="error",
                    detail=(
                        f"Multiple existing monitors share the name "
                        f"'{spec.monitor}' — rename or delete the duplicates "
                        "before importing"
                    ),
                )
            )
            continue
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
        # Issue #180: several stored SLOs sharing one name on this monitor
        # cannot be resolved — report it before any create/update decision
        # (``slo_by_key`` dropped the ambiguous key above, so proceeding
        # would fall into the create branch and add a third duplicate).
        # Checked before ``pending_slos``: a payload-internal duplicate
        # (#144) diffs against the row the first spec queued, which is a
        # different situation from stored ambiguity.
        if (monitor.id, spec.name) in ambiguous_slo_keys:
            items.append(
                ConfigImportItem(
                    kind="slo",
                    name=spec.name,
                    action="error",
                    detail=(
                        "Multiple SLOs with this name already exist on this "
                        "monitor — rename or delete the duplicates before "
                        "importing"
                    ),
                )
            )
            continue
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
        # audit entry. The payload is stored re-importable as-is — with
        # the real header values, deliberately. #117's mask is
        # response-only (see ``_mask_snapshot_payload``): redacting here
        # would store ``********`` as the credential for everyone, the
        # human writers who may read it back included, and destroy the
        # snapshot's re-importable purpose.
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
        try:
            await db.commit()
        except IntegrityError:
            # Issue #186: this one commit writes the import's monitor rows,
            # the revisions it staged (#144), the snapshot row and the audit
            # entry — and the repo has no global IntegrityError handler, so a
            # revision that lost a version race with a concurrent
            # PATCH/restore would otherwise be a silent 500 on an ordinary
            # import. Re-probe every pair this import staged; anything else
            # stays visible.
            await db.rollback()
            conflict = await revision_race_conflict(db, *revision_attempts)
            if conflict is not None:
                raise conflict from None
            raise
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


@router.get("/snapshots", response_model=ConfigSnapshotListResponse)
async def list_config_snapshots(
    request: Request,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> ConfigSnapshotListResponse:
    """Snapshot history, newest first (id tie-breaks same-second applies).

    Member-facing read: the stored import document's monitor header
    credentials are masked for everyone but a human writer role (#117),
    exactly as ``/config/export`` masks them for the live monitors (#70).
    The read stays open to members — only the credential *values* are
    masked, so the history, its metadata and every non-credential payload
    field remain readable.

    Issue #208: ``limit`` / ``offset`` page the history. Snapshots are
    append-only and each row stores a whole import document (every
    monitor spec — headers and bodies included — plus every SLO spec),
    and nothing prunes them, so an unbounded list made one GET cost the
    sum of every historical import on each config page load. The bounds
    mirror ``GET /audit-logs``: same parameter names, same default 50 and
    maximum 200, same ``created_at`` desc + ``id`` desc ordering that
    ``offset`` pages through. ``payload_json`` stays on the row — the
    config page's "Load into import" viewer and #117's member-read
    masking both read it off this list — so the fix bounds the transfer
    without dropping the field.

    Issue #350: the response is now a ``ConfigSnapshotListResponse``
    envelope (``items`` / ``total`` / ``limit`` / ``offset``) mirroring
    ``AuditLogListResponse``, so the client can report the org's true
    snapshot count and paginate through the full history.
    """
    conditions = [ConfigSnapshot.org_id == org.id]
    total = await db.scalar(
        select(func.count()).select_from(ConfigSnapshot).where(*conditions)
    )
    rows = list(
        (
            await db.scalars(
                select(ConfigSnapshot)
                .where(*conditions)
                .order_by(ConfigSnapshot.created_at.desc(), ConfigSnapshot.id.desc())
                .offset(offset)
                .limit(limit)
            )
        ).all()
    )
    # Full header values only for the human writer roles that import and
    # rotate them; everyone else — members and API keys of either scope —
    # gets a masked payload (#117).
    reveal_secrets = can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )
    return ConfigSnapshotListResponse(
        items=[_snapshot_read(row, reveal_secrets=reveal_secrets) for row in rows],
        total=total or 0,
        limit=limit,
        offset=offset,
    )
