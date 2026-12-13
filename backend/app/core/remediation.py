"""Auto-remediation: webhook actions fired when incidents open (V12.1).

The worker calls :func:`run_remediation_from_events` right after it
dispatches alerts for a batch of check/heartbeat results. For every
``incident.opened`` event, every enabled :class:`RemediationAction` of
the incident's org qualifies — either org-wide (``monitor_id`` NULL) or
scoped to the incident's monitor. Each qualifying action:

* is skipped (and the skip recorded as a ``skipped`` run) when its
  ``cooldown_seconds`` window since the last real attempt (a success or
  failed run — skips never extend the window) has not elapsed;
* otherwise fires an HTTP request (method, URL, custom headers and the
  rendered ``body_template``) and records the outcome as a
  :class:`RemediationRun` (success on 2xx, failed with the status or
  transport error otherwise).

Template placeholders are ``{{monitor.name}}`` and ``{{incident.id}}``
(optional whitespace inside the braces); unknown placeholders are left
untouched. Heartbeat incidents carry no monitor, so ``{{monitor.name}}``
renders as the empty string for them.

Because ``run_cycle`` fires its monitors concurrently (issue #164), the
cooldown check and the run-row write are separated by a reservation: an
action with a cooldown reserves its attempt with a committed ``pending``
run row BEFORE the outbound call, guarded by the partial unique index
``uq_remediation_runs_one_pending_per_action`` (migration 0062). A
concurrent monitor's reserve then loses on IntegrityError and is
recorded as a skip instead of firing the action twice. Reservations left
behind by a fire that died mid-flight are expired after
:data:`_RESERVATION_TTL_SECONDS` so a crash cannot wedge the action.

Everything here is best-effort: failures are logged, never raised into
the worker loop.
"""
import logging
import re
import time
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.redact import strip_urls
from app.core.ssrf import SSRFBlocked, pin_http_url
from app.models import Incident, Monitor, RemediationAction, RemediationRun

logger = logging.getLogger("pulsegrid.remediation")

#: The only trigger fired today — actions carry it as a string column so
#: future triggers need no DDL. Anything else is ignored by the worker.
REMEDIATION_TRIGGER = "incident_opened"
#: The only action type today: an outbound HTTP request.
REMEDIATION_ACTION_TYPE = "webhook"

# {{monitor.name}} / {{incident.id}} — optional whitespace inside braces.
_TEMPLATE_VAR_RE = re.compile(r"\{\{\s*(monitor\.name|incident\.id)\s*\}\}")

#: Run statuses. ``pending`` rows are reservations made before the
#: outbound call is sent (issue #164); ``skipped`` rows record cooldown
#: blocks and in-flight collisions (no HTTP call).
RUN_PENDING = "pending"
RUN_SUCCESS = "success"
RUN_FAILED = "failed"
RUN_SKIPPED = "skipped"

#: Issue #164: how long a ``pending`` reservation may stay unclaimed
#: before it is treated as a crashed fire and expired. The outbound call
#: is bounded by the 10s httpx client timeout plus URL pinning (DNS via
#: ``asyncio.to_thread``), so 120s is an order of magnitude beyond any
#: legitimate in-flight duration. Expiring stale rows matters because
#: under-delivery is a missed page: without a TTL, one worker killed
#: between the reserve commit and the outcome update would block every
#: later fire of that action forever.
_RESERVATION_TTL_SECONDS = 120


def render_remediation_template(
    template: str, monitor_name: str | None, incident_id: int | None
) -> str:
    """Substitute ``{{monitor.name}}`` / ``{{incident.id}}`` in a template.

    Unknown placeholders are left untouched; a missing monitor name
    (heartbeat incidents) renders as the empty string and a missing
    incident id (manual test fires) as ``"0"``.
    """
    values = {
        "monitor.name": monitor_name or "",
        "incident.id": str(incident_id) if incident_id is not None else "0",
    }
    return _TEMPLATE_VAR_RE.sub(lambda m: values[m.group(1)], template)


def _make_client() -> httpx.AsyncClient:
    """HTTP client factory — a seam tests monkeypatch to fake deliveries."""
    return httpx.AsyncClient(timeout=10)


def _ensure_utc(value: datetime) -> datetime:
    """SQLite strips tzinfo on bind; normalize stored timestamps to UTC."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


async def _fire_action(
    db: AsyncSession,
    action: RemediationAction,
    run: RemediationRun,
    *,
    monitor_name: str | None = None,
) -> RemediationRun:
    """Send one action's outbound call and record the outcome on ``run``.

    ``run`` is the row :func:`_reserve_attempt` committed as ``pending``
    (issue #164) or a fresh row from :func:`execute_remediation_action`;
    its outcome fields are filled in and the row committed before
    returning. Issue #62 pinning applies to every fire made here.
    """
    body: str | None = None
    if action.body_template:
        body = render_remediation_template(
            action.body_template, monitor_name, run.incident_id
        )
    headers: dict[str, str] = {}
    if body is not None:
        headers["Content-Type"] = "application/json"
    headers.update(action.headers)  # custom headers win

    started = time.monotonic()
    try:
        # Issue #62: pin the action URL to a validated public IP before
        # any request is made (stored pre-fix rows included).
        pinned_url, host_header, sni = await pin_http_url(action.url)
        if host_header is not None:
            headers = {**headers, "Host": host_header}
        request_kwargs: dict[str, Any] = {}
        if sni:
            request_kwargs["extensions"] = {"sni_hostname": sni}
        async with _make_client() as client:
            resp = await client.request(
                action.method,
                pinned_url,
                content=body,
                headers=headers,
                **request_kwargs,
            )
        run.duration_ms = int((time.monotonic() - started) * 1000)
        run.response_code = resp.status_code
        if 200 <= resp.status_code < 300:
            run.status = RUN_SUCCESS
        else:
            run.status = RUN_FAILED
            run.error = f"HTTP {resp.status_code}"
    except SSRFBlocked as exc:
        run.duration_ms = int((time.monotonic() - started) * 1000)
        run.status = RUN_FAILED
        run.response_code = None
        # Issue #89: the guard used to quote the destination it refused
        # ("invalid URL <url!r>") and ``error`` is returned to every org
        # member. It no longer does, but the summary is still URL-stripped
        # before it is stored.
        run.error = f"SSRFBlocked: {strip_urls(str(exc))}"
    except httpx.HTTPError as exc:
        run.duration_ms = int((time.monotonic() - started) * 1000)
        run.status = RUN_FAILED
        run.response_code = None
        # An httpx error string can embed the request URL; the type name
        # and the reason stay, the destination does not.
        run.error = f"{type(exc).__name__}: {strip_urls(str(exc))}"
    db.add(run)
    await db.commit()
    if run.status == RUN_SUCCESS:
        # Issue #89: name the action by its id, never its URL — an
        # action URL carries whatever credential the target system needs.
        logger.info(
            "remediation action %r (id %s) -> %s in %sms",
            action.name,
            action.id,
            resp.status_code,
            run.duration_ms,
        )
    else:
        # ``run.error`` is URL-stripped above, so it is safe to log.
        logger.warning(
            "remediation action %r (id %s) failed: %s",
            action.name,
            action.id,
            run.error,
        )
    return run


async def execute_remediation_action(
    db: AsyncSession,
    action: RemediationAction,
    *,
    incident_id: int | None = None,
    monitor_name: str | None = None,
) -> RemediationRun:
    """Fire one action and persist the outcome as a ``RemediationRun``.

    Sends ``action.method action.url`` with the action's custom headers
    (which override the defaults) and the rendered template body (no
    body when ``body_template`` is unset). 2xx records ``success``;
    non-2xx records ``failed`` with ``HTTP <code>``; transport errors
    record ``failed`` with the exception summary and a null
    ``response_code``. The run is committed before returning.

    This is the manual test-fire path (``POST .../remediation-actions/
    {id}/test``) and deliberately neither reserves nor honours the
    cooldown — an operator firing a test expects the hook to run now.
    Automated callers go through :func:`maybe_run_remediation`, which
    reserves the attempt first (issue #164).
    """
    run = RemediationRun(action_id=action.id, incident_id=incident_id)
    return await _fire_action(db, action, run, monitor_name=monitor_name)


async def _last_attempt(db: AsyncSession, action_id: int) -> RemediationRun | None:
    """The most recent real attempt (success/failed) of an action.

    ``skipped`` runs never count: a cooldown block must not extend the
    cooldown window it is measured against.
    """
    return await db.scalar(
        select(RemediationRun)
        .where(
            RemediationRun.action_id == action_id,
            RemediationRun.status.in_((RUN_SUCCESS, RUN_FAILED)),
        )
        .order_by(RemediationRun.id.desc())
        .limit(1)
    )


async def _expire_stale_reservations(
    db: AsyncSession, action_id: int, now: datetime
) -> None:
    """Delete ``pending`` rows older than the TTL (crashed fires).

    A reservation is only ever held for the duration of one outbound
    call; a row older than :data:`_RESERVATION_TTL_SECONDS` means the
    firing process died between the reserve commit and the outcome
    update. Deleting — rather than marking ``failed`` — keeps the stale
    row out of :func:`_last_attempt`: marking it failed would feed the
    cooldown check a phantom attempt and suppress the next real fire for
    a full window (under-delivery is a missed page).
    """
    pending = (
        await db.scalars(
            select(RemediationRun).where(
                RemediationRun.action_id == action_id,
                RemediationRun.status == RUN_PENDING,
            )
        )
    ).all()
    stale = [
        run
        for run in pending
        if run.created_at is not None
        and (now - _ensure_utc(run.created_at)).total_seconds()
        > _RESERVATION_TTL_SECONDS
    ]
    if not stale:
        return
    for run in stale:
        await db.delete(run)
    await db.commit()
    logger.warning(
        "expired %s stale remediation reservation(s) (action id %s)",
        len(stale),
        action_id,
    )


async def _reserve_attempt(
    db: AsyncSession,
    action: RemediationAction,
    incident: Incident,
    now: datetime,
) -> RemediationRun | None:
    """Commit a ``pending`` reservation for one fire, or return None.

    Issue #164: the run row must exist BEFORE the outbound call so a
    concurrent monitor's cooldown check — in this cycle or another
    process — sees it. The partial unique index
    ``uq_remediation_runs_one_pending_per_action`` (migration 0062)
    makes the reservation atomic at the DB level: the loser of a
    same-instant reserve race gets IntegrityError and returns None (the
    caller records it as a skip). Mirrors the savepoint + IntegrityError
    upsert pattern in :mod:`app.core.recurrence`.
    """
    await _expire_stale_reservations(db, action.id, now)
    run = RemediationRun(
        action_id=action.id,
        incident_id=incident.id,
        status=RUN_PENDING,
    )
    try:
        async with db.begin_nested():
            db.add(run)
            await db.flush()
    except IntegrityError:
        return None
    await db.commit()
    return run


async def _apply_action(
    db: AsyncSession,
    action: RemediationAction,
    incident: Incident,
    monitor_name: str | None,
) -> RemediationRun:
    """Cooldown-check one action, reserve the attempt, then fire it.

    Issue #164: the reservation (a committed ``pending`` run row) happens
    BEFORE the outbound call, so a concurrent monitor's check in the same
    worker cycle cannot slip past the cooldown — the second reserve loses
    on the partial unique index and is recorded as a skip instead of
    firing the action twice. Actions with no cooldown window
    (``cooldown_seconds`` 0/NULL) fire on every incident and skip the
    reservation entirely (semantics unchanged).
    """
    now = datetime.now(UTC)
    if action.cooldown_seconds and action.cooldown_seconds > 0:
        last = await _last_attempt(db, action.id)
        if last is not None and last.created_at is not None:
            elapsed = (now - _ensure_utc(last.created_at)).total_seconds()
            if elapsed < action.cooldown_seconds:
                run = RemediationRun(
                    action_id=action.id,
                    incident_id=incident.id,
                    status=RUN_SKIPPED,
                    error=(
                        f"cooldown active ({elapsed:.0f}s since last attempt,"
                        f" window {action.cooldown_seconds}s)"
                    ),
                )
                db.add(run)
                await db.commit()
                logger.info(
                    "remediation action %r skipped (cooldown, org %s)",
                    action.name,
                    action.org_id,
                )
                return run
        reserved = await _reserve_attempt(db, action, incident, now)
        if reserved is None:
            run = RemediationRun(
                action_id=action.id,
                incident_id=incident.id,
                status=RUN_SKIPPED,
                error="another attempt of this action is already in flight",
            )
            db.add(run)
            await db.commit()
            logger.info(
                "remediation action %r skipped (attempt in flight, org %s)",
                action.name,
                action.org_id,
            )
            return run
        return await _fire_action(db, action, reserved, monitor_name=monitor_name)
    return await execute_remediation_action(
        db, action, incident_id=incident.id, monitor_name=monitor_name
    )


async def maybe_run_remediation(
    db: AsyncSession, org_id: int, incident_id: int
) -> list[RemediationRun]:
    """Run every enabled action matching one freshly opened incident.

    Qualifying actions belong to ``org_id``, are enabled, use the
    ``incident_opened`` trigger / ``webhook`` action type and are either
    org-wide (``monitor_id`` NULL) or scoped to the incident's monitor.
    Heartbeat incidents (no monitor) only match org-wide actions.
    Returns the recorded runs in action order.
    """
    incident = await db.get(Incident, incident_id)
    if incident is None or incident.org_id != org_id:
        return []
    monitor_name: str | None = None
    if incident.monitor_id is not None:
        monitor = await db.get(Monitor, incident.monitor_id)
        monitor_name = monitor.name if monitor is not None else None

    actions = (
        await db.scalars(
            select(RemediationAction)
            .where(
                RemediationAction.org_id == org_id,
                RemediationAction.enabled.is_(True),
                or_(
                    RemediationAction.monitor_id.is_(None),
                    RemediationAction.monitor_id == incident.monitor_id,
                ),
            )
            .order_by(RemediationAction.id)
        )
    ).all()

    runs: list[RemediationRun] = []
    for action in actions:
        if action.trigger != REMEDIATION_TRIGGER:
            continue
        if action.action_type != REMEDIATION_ACTION_TYPE:
            continue
        runs.append(await _apply_action(db, action, incident, monitor_name))
    return runs


async def run_remediation_from_events(
    db: AsyncSession,
    org_id: int,
    webhook_events: list[tuple[str, dict[str, Any]]],
) -> None:
    """Fire remediation actions for every ``incident.opened`` in a batch.

    Worker entry point (called next to :func:`app.worker.dispatch_alerts`
    for monitor and heartbeat cycles). Best-effort: one failing action
    never blocks the others and never raises into the worker loop.
    """
    for event_name, payload in webhook_events:
        if event_name != "incident.opened":
            continue
        incident = payload.get("incident") or {}
        incident_id = incident.get("id")
        if not isinstance(incident_id, int):
            continue
        try:
            await maybe_run_remediation(db, org_id, incident_id)
        except Exception:  # remediation must never block the worker loop
            logger.warning(
                "remediation failed (org %s, incident %s)",
                org_id,
                incident_id,
                exc_info=True,
            )
