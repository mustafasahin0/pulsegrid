"""Public (no-auth) status page payload, subscriptions & SVG badge for a tenant slug.

V3.3 additions:
- POST /status/{slug}/subscribe + GET /status/{slug}/unsubscribe (rate-limited)
- GET /status/{slug}/badge.svg — shields.io-style uptime badge
- 90-day daily uptime buckets per monitor + org branding fields on the page

V4.4 additions:
- GET /status/{slug}/feed.xml — RSS 2.0 feed of recent incidents and
  published postmortems
- Published postmortems surfaced on the status page payload

V11.4 additions (public, unauthenticated):
- GET /public/status/{slug}/history?months=3 — incident archive grouped
  by calendar month (public timeline updates only)
- GET /public/status/{slug}/calendar?days=90 — per-day uptime percent and
  worst status per component
- GET /status/{slug}/history.json — JSON mirror of the history endpoint
  (nginx maps the pretty URL onto it)

V13.2 additions (public, unauthenticated):
- ``upcoming_maintenance`` on the status page payload — public, not-ended
  windows starting within the next 14 days (active included)
- GET /public/status/{slug}/maintenance?days=30 — public list of is_public
  windows intersecting [now, now+days]

V13.3 additions (public, unauthenticated):
- GET /public/status/{slug}/maintenance.ics — RFC 5545 text/calendar feed
  of is_public windows (30 days back to 180 days ahead); nginx maps the
  pretty /status/{slug}/maintenance.ics URL onto it

Issue #98 (double opt-in for email subscriptions):
- POST /status/{slug}/subscribe creates or re-subscribes a PENDING email
  row (is_active=False) and emails a confirmation link — it never
  activates the row directly and never silently reactivates an address
  the owner previously unsubscribed
- GET /status/{slug}/subscribe/confirm?token=... — the single-use
  activation link (rate-limited like subscribe/unsubscribe)
- GET /status/{slug}/unsubscribe also consumes any pending confirm token
"""
import secrets
from datetime import UTC, date, datetime, timedelta
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape as xml_escape

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.status_subscribers import (
    CONFIRMATION_SENT_MESSAGE,
    apply_existing_subscription,
    find_subscriber,
    send_subscription_confirmation,
    settle_race_loser,
)
from app.core.database import get_db
from app.core.maintenance import IcsEvent, as_utc, to_ics
from app.core.security import hash_confirmation_token, hash_unsubscribe_token
from app.models import (
    CheckResult,
    Heartbeat,
    Incident,
    IncidentUpdate,
    MaintenanceWindow,
    Monitor,
    Organization,
    Postmortem,
    StatusSubscriber,
)
from app.schemas import (
    StatusArchiveIncident,
    StatusArchiveMonth,
    StatusCalendarComponent,
    StatusCalendarDay,
    StatusCalendarResponse,
    StatusCheck,
    StatusDailyBucket,
    StatusHistoryResponse,
    StatusIncident,
    StatusIncidentUpdate,
    StatusMonitor,
    StatusPageResponse,
    StatusPostmortem,
    StatusUpcomingMaintenance,
    SubscribeRequest,
    SubscribeResponse,
    UnsubscribeResponse,
)

router = APIRouter(prefix="/status", tags=["status"])
# V11.4: public, unauthenticated incident-history & uptime-calendar endpoints.
public_router = APIRouter(prefix="/public/status", tags=["status"])

DAILY_BUCKET_DAYS = 90
_WORST_RANK = {"up": 0, "degraded": 1, "down": 2}

# This router is email-only, so its ``already_subscribed`` wording names the
# address; the shared settle path takes it as a parameter (see
# :mod:`~app.api.v1.status_subscribers`).
EMAIL_ALREADY_SUBSCRIBED_MESSAGE = "This email is already subscribed to status updates."

# Badge palette (shields.io-ish).
_BADGE_OK = "#3fb950"
_BADGE_WARN = "#d29922"
_BADGE_BAD = "#f85149"
_BADGE_GRAY = "#484f58"
_BADGE_LEFT = "#444444"
_BADGE_LABEL = "PulseGrid"


async def _get_org(db: AsyncSession, slug: str) -> Organization:
    org = await db.scalar(select(Organization).where(Organization.slug == slug))
    if org is None:
        raise HTTPException(status_code=404, detail="Status page not found")
    return org


async def _daily_buckets(
    db: AsyncSession, org_id: int, monitor_ids: list[int]
) -> dict[int, list[StatusDailyBucket]]:
    """90 daily buckets per monitor, oldest first, always exactly 90 entries.

    Days without checks are emitted as ``status="none"`` so the frontend can
    render a fixed-width strip. Worst-of-day aggregation: down > degraded > up.
    """
    today = datetime.now(UTC).date()
    cutoff = datetime.combine(today - timedelta(days=DAILY_BUCKET_DAYS - 1), datetime.min.time()).replace(tzinfo=UTC)

    per_monitor: dict[int, dict[str, dict[str, int]]] = {}
    if monitor_ids:
        rows = (
            await db.execute(
                select(
                    CheckResult.monitor_id,
                    func.date(CheckResult.checked_at),
                    CheckResult.status,
                    func.count(),
                )
                .where(
                    CheckResult.monitor_id.in_(monitor_ids),
                    CheckResult.checked_at >= cutoff,
                )
                .group_by(
                    CheckResult.monitor_id,
                    func.date(CheckResult.checked_at),
                    CheckResult.status,
                )
            )
        ).unique().all()
        for monitor_id, day, status_, count in rows:
            # SQLite returns 'YYYY-MM-DD' strings; Postgres returns date objects.
            per_monitor.setdefault(monitor_id, {}).setdefault(str(day), {})[status_] = count

    out: dict[int, list[StatusDailyBucket]] = {}
    for monitor_id in monitor_ids:
        by_day = per_monitor.get(monitor_id, {})
        buckets: list[StatusDailyBucket] = []
        for i in range(DAILY_BUCKET_DAYS - 1, -1, -1):
            day = today - timedelta(days=i)
            counts = by_day.get(str(day), {})
            checks = sum(counts.values())
            if checks:
                worst = max(counts, key=lambda s: _WORST_RANK.get(s, 0))
            else:
                worst = "none"
            buckets.append(
                StatusDailyBucket(
                    date=str(day),
                    status=worst,
                    checks=checks,
                    downs=counts.get("down", 0),
                )
            )
        out[monitor_id] = buckets
    return out


# --- V13.2: upcoming public maintenance --------------------------------------------

#: Status-page payload horizon for ``upcoming_maintenance``, in days.
UPCOMING_MAINTENANCE_DAYS = 14
#: Default/max horizon for ``GET /public/status/{slug}/maintenance``, in days.
MAINTENANCE_LIST_DAYS_DEFAULT = 30
MAINTENANCE_LIST_DAYS_MAX = 90


async def _upcoming_maintenance(
    db: AsyncSession, org_id: int, horizon: datetime
) -> list[StatusUpcomingMaintenance]:
    """Public windows intersecting [now, horizon], soonest first (V13.2).

    ``is_public`` and not ended (``ends_at >= now`` — active windows are
    included); ``monitor_name`` is null for org-wide windows;
    ``is_recurring`` marks rows that are part of a recurring series (the
    template row itself or a materialized occurrence of one).
    """
    now = datetime.now(UTC)
    rows = (
        await db.execute(
            select(MaintenanceWindow, Monitor.name)
            .outerjoin(Monitor, Monitor.id == MaintenanceWindow.monitor_id)
            .where(
                MaintenanceWindow.org_id == org_id,
                MaintenanceWindow.is_public.is_(True),
                MaintenanceWindow.starts_at <= horizon,
                MaintenanceWindow.ends_at >= now,
            )
            .order_by(MaintenanceWindow.starts_at)
        )
    ).unique().all()
    return [
        StatusUpcomingMaintenance(
            id=window.id,
            title=window.title,
            starts_at=window.starts_at,
            ends_at=window.ends_at,
            monitor_name=monitor_name,
            is_recurring=window.recurrence != "none" or window.parent_id is not None,
        )
        for window, monitor_name in rows
    ]


# --- Public status page ----------------------------------------------------------
# Issue #193: GET /status/{slug} is unauthenticated and used to load every
# non-resolved incident the org ever opened (``status != "resolved"`` has no
# time bound) plus every public timeline update for that whole set, with no
# LIMIT anywhere in the chain — the cost of one request grew with the org's
# entire incident history, and manual/inbound incident creation is not
# deduped by the worker, so the open set is unbounded in practice.
#
# Open and recently-resolved incidents get SEPARATE budgets on purpose. A
# single shared cap ordered by ``started_at`` would let a flood in one list
# push the other out entirely, and a long-running open incident (started long
# ago) could be dropped in favour of newer resolved ones. An active outage
# must never vanish from the public page because the org had a busy week.
STATUS_PAGE_OPEN_INCIDENT_LIMIT = 200
STATUS_PAGE_RESOLVED_INCIDENT_LIMIT = 100
STATUS_PAGE_UPDATE_LIMIT = 1000


async def _capped_status_incidents(
    db: AsyncSession,
    org_id: int,
    condition,
    limit: int,
) -> tuple[list[tuple[Incident, str | None]], bool]:
    """One capped incident batch for the public status page (issue #193).

    ``condition`` is a SQLAlchemy boolean applied alongside the org filter.
    Returns ``(rows, truncated)``: at most ``limit`` ``(Incident,
    monitor_name)`` pairs newest-first, plus an *exact* ``truncated`` flag —
    the query fetches ``limit + 1`` rows, so a full batch with one more row
    still waiting means something was dropped, rather than "might have been
    truncated".

    The outer join keeps heartbeat incidents (``monitor_id`` NULL, V4.1) on
    the public page — issue #174 — with a null monitor name; the badge, RSS
    feed and history archive already carry them.
    """
    rows = (
        await db.execute(
            select(Incident, Monitor.name)
            .outerjoin(Monitor, Monitor.id == Incident.monitor_id)
            .where(Incident.org_id == org_id, condition)
            .order_by(Incident.started_at.desc())
            .limit(limit + 1)
        )
    ).unique().all()
    truncated = len(rows) > limit
    return rows[:limit], truncated


@router.get("/{slug}", response_model=StatusPageResponse)
async def public_status_page(
    slug: str,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> StatusPageResponse:
    """Public status-page payload for one tenant slug — no auth.

    Bounded per issue #193: at most ``STATUS_PAGE_OPEN_INCIDENT_LIMIT`` open
    and ``STATUS_PAGE_RESOLVED_INCIDENT_LIMIT`` recently-resolved incidents,
    and ``STATUS_PAGE_UPDATE_LIMIT`` public timeline updates in total, with
    ``truncated=true`` whenever entries were dropped. Short-cached like the
    badge/feed/history routes to blunt repeated unauthenticated loads.
    """
    org = await _get_org(db, slug)

    monitors = (
        await db.scalars(
            select(Monitor).where(Monitor.org_id == org.id).order_by(Monitor.name)
        )
    ).all()

    since = datetime.now(UTC) - timedelta(hours=24)
    uptime_rows = (
        await db.execute(
            select(CheckResult.monitor_id, CheckResult.status, func.count())
            .join(Monitor, Monitor.id == CheckResult.monitor_id)
            .where(Monitor.org_id == org.id, CheckResult.checked_at >= since)
            .group_by(CheckResult.monitor_id, CheckResult.status)
        )
    ).unique().all()
    totals: dict[int, dict[str, int]] = {}
    for monitor_id, status_, count in uptime_rows:
        totals.setdefault(monitor_id, {})[status_] = count

    buckets = await _daily_buckets(db, org.id, [m.id for m in monitors])

    recent = (
        await db.execute(
            select(CheckResult, Monitor.name)
            .join(Monitor, Monitor.id == CheckResult.monitor_id)
            .where(Monitor.org_id == org.id)
            .order_by(CheckResult.checked_at.desc())
            .limit(50)
        )
    ).unique().all()

    # Open incidents plus anything resolved in the last 7 days — each list
    # inside its own budget (issue #193; see the constants above for why the
    # two are not capped together).
    resolved_cutoff = datetime.now(UTC) - timedelta(days=7)
    open_rows, open_truncated = await _capped_status_incidents(
        db,
        org.id,
        Incident.status != "resolved",
        STATUS_PAGE_OPEN_INCIDENT_LIMIT,
    )
    resolved_rows, resolved_truncated = await _capped_status_incidents(
        db,
        org.id,
        and_(Incident.status == "resolved", Incident.resolved_at >= resolved_cutoff),
        STATUS_PAGE_RESOLVED_INCIDENT_LIMIT,
    )

    # Public timeline updates for those incidents, in one query. Newest first
    # with the same +1 trick, then re-grouped chronologically per incident so
    # each timeline still reads in order (the issue #188 pattern). Internal
    # (``is_public=False``) notes never enter the query and so never count
    # toward the cap.
    #
    # The cap is global rather than per incident, which is what bounds the
    # payload when one long-lived incident accumulates updates without limit:
    # when it bites, the OLDEST updates are the ones dropped, so a very busy
    # incident can squeeze another's timeline down. ``truncated`` is the flag
    # that tells a client the page is partial.
    incidents = [inc for inc, _ in [*open_rows, *resolved_rows]]
    updates_by_incident: dict[int, list[IncidentUpdate]] = {}
    updates_truncated = False
    if incidents:
        update_rows = (
            await db.scalars(
                select(IncidentUpdate)
                .where(
                    IncidentUpdate.incident_id.in_([i.id for i in incidents]),
                    IncidentUpdate.is_public.is_(True),
                )
                .order_by(IncidentUpdate.created_at.desc())
                .limit(STATUS_PAGE_UPDATE_LIMIT + 1)
            )
        ).all()
        if len(update_rows) > STATUS_PAGE_UPDATE_LIMIT:
            updates_truncated = True
            update_rows = update_rows[:STATUS_PAGE_UPDATE_LIMIT]
        for u in sorted(update_rows, key=lambda u: u.created_at):
            updates_by_incident.setdefault(u.incident_id, []).append(u)

    # Published postmortems (V4.4) — newest first.
    pm_rows = (
        await db.execute(
            select(Postmortem, Incident.title, Incident.severity)
            .join(Incident, Incident.id == Postmortem.incident_id)
            .where(
                Postmortem.org_id == org.id,
                Postmortem.is_public.is_(True),
                Postmortem.published_at.isnot(None),
            )
            .order_by(Postmortem.published_at.desc())
            .limit(20)
        )
    ).all()

    # Heartbeat incidents carry no monitor: resolve their display name from
    # ``heartbeat_id`` in one batch query (the postmortem markdown path
    # resolves the same name per incident). A missing heartbeat row simply
    # stays null — the page labels it generically.
    heartbeat_names: dict[int, str] = {}
    heartbeat_ids = [
        inc.heartbeat_id for inc in incidents if inc.heartbeat_id is not None
    ]
    if heartbeat_ids:
        heartbeat_rows = (
            await db.execute(
                select(Heartbeat.id, Heartbeat.name).where(
                    Heartbeat.org_id == org.id,
                    Heartbeat.id.in_(heartbeat_ids),
                )
            )
        ).all()
        heartbeat_names = {hb_id: name for hb_id, name in heartbeat_rows}

    def _to_status_incident(
        inc: Incident, monitor_name: str | None, heartbeat_names: dict[int, str]
    ) -> StatusIncident:
        heartbeat_name = (
            heartbeat_names.get(inc.heartbeat_id)
            if inc.heartbeat_id is not None
            else None
        )
        return StatusIncident(
            id=inc.id,
            monitor_id=inc.monitor_id,
            monitor_name=monitor_name,
            heartbeat_name=heartbeat_name,
            title=inc.title,
            severity=inc.severity,
            status=inc.status,
            started_at=inc.started_at,
            resolved_at=inc.resolved_at,
            updates=[
                StatusIncidentUpdate(
                    id=u.id, message=u.message, status=u.status, created_at=u.created_at
                )
                for u in updates_by_incident.get(inc.id, [])
            ],
        )

    # Issue #193: the short cache the badge/feed/history public routes carry.
    # nginx runs with ``proxy_cache off``, so this only blunts repeated
    # unauthenticated loads at the client/CDN edge; the app's own fetches send
    # ``cache: "no-store"``, so the status UI never sees a stale payload.
    response.headers["Cache-Control"] = "max-age=60"

    return StatusPageResponse(
        org_name=org.name,
        org_slug=org.slug,
        generated_at=datetime.now(UTC),
        monitors=[
            StatusMonitor(
                id=m.id,
                name=m.name,
                is_active=m.is_active,
                last_status=m.last_status,
                last_checked_at=m.last_checked_at,
                uptime_percent_24h=(
                    round(
                        100.0
                        * (totals[m.id].get("up", 0) + totals[m.id].get("degraded", 0))
                        / sum(totals[m.id].values()),
                        2,
                    )
                    if m.id in totals and sum(totals[m.id].values())
                    else None
                ),
                daily_buckets=buckets.get(m.id, []),
            )
            for m in monitors
        ],
        recent_checks=[
            StatusCheck(
                monitor_id=check.monitor_id,
                monitor_name=name,
                status=check.status,
                latency_ms=check.latency_ms,
                status_code=check.status_code,
                checked_at=check.checked_at,
            )
            for check, name in recent
        ],
        open_incidents=[
            _to_status_incident(inc, name, heartbeat_names) for inc, name in open_rows
        ],
        recently_resolved_incidents=[
            _to_status_incident(inc, name, heartbeat_names)
            for inc, name in resolved_rows
        ],
        # Issue #193: true when any list was capped — newest entries kept,
        # oldest dropped, so this page is partial rather than complete.
        truncated=open_truncated or resolved_truncated or updates_truncated,
        postmortems=[
            StatusPostmortem(
                id=pm.id,
                incident_id=pm.incident_id,
                incident_title=title,
                severity=severity,
                summary=pm.summary,
                root_cause=pm.root_cause,
                impact=pm.impact,
                action_items=pm.action_items,
                published_at=pm.published_at,
            )
            for pm, title, severity in pm_rows
        ],
        brand_color=org.brand_color,
        logo_url=org.logo_url,
        announcement_banner=org.announcement_banner,
        upcoming_maintenance=await _upcoming_maintenance(
            db, org.id, datetime.now(UTC) + timedelta(days=UPCOMING_MAINTENANCE_DAYS)
        ),
    )


# --- Subscriptions (public, rate-limited in RateLimitMiddleware) -----------------
@router.post(
    "/{slug}/subscribe",
    response_model=SubscribeResponse,
    status_code=201,
)
async def subscribe(
    slug: str,
    body: SubscribeRequest,
    response: Response,
    db: AsyncSession = Depends(get_db),
) -> SubscribeResponse:
    org = await _get_org(db, slug)
    email = body.email.lower()

    existing = await find_subscriber(db, org.id, "email", email)
    if existing is not None:
        # Issue #98: never silently reactivate. Whether the row is a plain
        # unsubscribe or an earlier pending subscription, re-subscribing
        # only rotates the confirmation token (killing any stale link) —
        # the address stays inactive until its owner proves ownership via
        # the freshly emailed confirm link.
        return await apply_existing_subscription(
            db, org, existing, response, EMAIL_ALREADY_SUBSCRIBED_MESSAGE
        )

    # Issue #98: brand-new email subscriptions start pending (double
    # opt-in) — the row is activated only by the confirmation link.
    # Issue #403: the link carries a plaintext that is never persisted — the
    # row stores its digest and the mailer receives the plaintext directly.
    raw_confirm_token = secrets.token_urlsafe(32)
    sub = StatusSubscriber(
        org_id=org.id,
        channel="email",
        endpoint=email,
        # #418: only the digest is stored (see ``hash_unsubscribe_token``).
        unsubscribe_token=hash_unsubscribe_token(secrets.token_urlsafe(32)),
        confirm_token=hash_confirmation_token(raw_confirm_token),
        is_active=False,
    )
    db.add(sub)
    # Captured before the commit below: the rollback that follows an
    # IntegrityError expires ORM instances, and re-loading ``org`` from here
    # would need a greenlet sync (see :func:`find_subscriber`).
    org_id = org.id
    try:
        await db.commit()
    except IntegrityError as exc:
        # Issue #137: the SELECT above and this INSERT are not atomic. A
        # concurrent subscribe for the same address committed in between, so
        # the unique constraint rejected this row instead of stacking a
        # duplicate — roll back and settle against the winner's row with the
        # sequential path's own semantics. ``settle_race_loser`` returns None
        # when the collision was not this race, and the original error is
        # re-raised so a genuine constraint failure stays visible.
        await db.rollback()
        settled = await settle_race_loser(
            db,
            org_id,
            "email",
            email,
            response,
            EMAIL_ALREADY_SUBSCRIBED_MESSAGE,
            exc,
        )
        if settled is not None:
            return settled
        raise
    await send_subscription_confirmation(org, sub, raw_confirm_token)
    return SubscribeResponse(
        status="confirmation_sent", message=CONFIRMATION_SENT_MESSAGE
    )


@router.get("/{slug}/subscribe/confirm", response_model=SubscribeResponse)
async def confirm_subscription(
    slug: str, token: str, db: AsyncSession = Depends(get_db)
) -> SubscribeResponse:
    """Issue #98 double opt-in: activate a pending email subscription.

    GET with the single-use token from the confirmation email (mirrors the
    legacy GET unsubscribe so the link is clickable from any mail client,
    regardless of which subscribe endpoint created the row). The token is
    consumed on success — a replay 404s — and unsubscribing clears it, so
    a stale link can never undo an opt-out.
    """
    org = await _get_org(db, slug)
    # #403: ``confirm_token`` holds a digest, so the token from the link is
    # hashed before the lookup. Presenting the emailed plaintext still
    # activates the row; presenting anything else — including a value read
    # straight out of the database — matches nothing.
    sub = await db.scalar(
        select(StatusSubscriber).where(
            StatusSubscriber.org_id == org.id,
            StatusSubscriber.confirm_token == hash_confirmation_token(token),
        )
    )
    if sub is None:
        raise HTTPException(status_code=404, detail="Invalid confirmation token")
    sub.is_active = True
    sub.confirm_token = None
    await db.commit()
    return SubscribeResponse(
        status="confirmed",
        message=(
            "Subscription confirmed — you'll be emailed when incidents "
            "open or resolve."
        ),
    )


@router.get("/{slug}/unsubscribe", response_model=UnsubscribeResponse)
async def unsubscribe(
    slug: str, token: str, db: AsyncSession = Depends(get_db)
) -> UnsubscribeResponse:
    org = await _get_org(db, slug)
    # #418: ``unsubscribe_token`` holds a digest, so hash the presented
    # token before the lookup — the column's contents never redeem.
    sub = await db.scalar(
        select(StatusSubscriber).where(
            StatusSubscriber.org_id == org.id,
            StatusSubscriber.unsubscribe_token == hash_unsubscribe_token(token),
        )
    )
    if sub is None:
        raise HTTPException(status_code=404, detail="Invalid unsubscribe token")
    # Issue #98: opt-out also consumes any pending confirmation, so a stale
    # confirm link can never reactivate the address later.
    sub.is_active = False
    sub.confirm_token = None
    await db.commit()
    return UnsubscribeResponse(
        status="unsubscribed",
        message="You have been unsubscribed from status updates.",
    )


# --- SVG uptime badge --------------------------------------------------------------
def _badge_svg(message: str, color: str) -> str:
    """Render a crisp shields.io-style two-segment badge as SVG."""
    # ~6.6px per Verdana 11px character + 20px total horizontal padding.
    label_w = round(len(_BADGE_LABEL) * 6.6) + 20
    msg_w = round(len(message) * 6.6) + 20
    total_w = label_w + msg_w
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{total_w}" height="20" '
        f'role="img" aria-label="{xml_escape(_BADGE_LABEL)}: {xml_escape(message)}">'
        f'<linearGradient id="b" x2="0" y2="100%">'
        f'<stop offset="0" stop-color="#ffffff" stop-opacity=".1"/>'
        f'<stop offset="1" stop-opacity=".1"/>'
        f'</linearGradient>'
        f'<clipPath id="c"><rect width="{total_w}" height="20" rx="3" fill="#fff"/></clipPath>'
        f'<g clip-path="url(#c)">'
        f'<rect width="{total_w}" height="20" fill="{_BADGE_LEFT}"/>'
        f'<rect x="{label_w}" width="{msg_w}" height="20" fill="{color}"/>'
        f'<rect width="{total_w}" height="20" fill="url(#b)"/>'
        f'</g>'
        f'<g fill="#fff" text-anchor="middle" '
        f'font-family="Verdana,DejaVu Sans,sans-serif" font-size="11">'
        f'<text x="{label_w // 2}" y="14" textLength="{len(_BADGE_LABEL) * 6.6}" '
        f'lengthAdjust="spacingAndGlyphs">{xml_escape(_BADGE_LABEL)}</text>'
        f'<text x="{label_w + msg_w // 2}" y="14" '
        f'textLength="{len(message) * 6.6}" lengthAdjust="spacingAndGlyphs">'
        f'{xml_escape(message)}</text>'
        f'</g></svg>'
    )


@router.get("/{slug}/badge.svg", include_in_schema=False)
async def status_badge(slug: str, db: AsyncSession = Depends(get_db)) -> Response:
    org = await _get_org(db, slug)

    monitors = (
        await db.scalars(select(Monitor).where(Monitor.org_id == org.id))
    ).all()
    if not monitors:
        return Response(
            content=_badge_svg("No Data", _BADGE_GRAY),
            media_type="image/svg+xml",
            headers={"Cache-Control": "max-age=60"},
        )

    severities = set(
        (
            await db.scalars(
                select(Incident.severity).where(
                    Incident.org_id == org.id, Incident.status != "resolved"
                )
            )
        ).all()
    )
    if severities & {"critical", "major"}:
        message, color = "Major Outage", _BADGE_BAD
    elif severities:
        message, color = "Degraded", _BADGE_WARN
    elif any(m.last_status == "down" for m in monitors):
        # Worst component first (issue #176): down outranks degraded,
        # matching _WORST_RANK — check down before degraded so a
        # degraded monitor cannot understate a major outage.
        message, color = "Major Outage", _BADGE_BAD
    elif any(m.last_status == "degraded" for m in monitors):
        message, color = "Degraded", _BADGE_WARN
    else:
        # Org-wide 24h uptime across every monitor.
        since = datetime.now(UTC) - timedelta(hours=24)
        row = (
            await db.execute(
                select(
                    func.sum(
                        case(
                            (CheckResult.status.in_(("up", "degraded")), 1),
                            else_=0,
                        )
                    ),
                    func.count(),
                )
                .join(Monitor, Monitor.id == CheckResult.monitor_id)
                .where(Monitor.org_id == org.id, CheckResult.checked_at >= since)
            )
        ).one()
        good, total = row[0] or 0, row[1] or 0
        if total:
            pct = round(100.0 * good / total, 2)
            message, color = f"{pct}% uptime", _BADGE_OK
        else:
            message, color = "No Data", _BADGE_GRAY

    return Response(
        content=_badge_svg(message, color),
        media_type="image/svg+xml",
        headers={"Cache-Control": "max-age=60"},
    )


# --- RSS 2.0 feed (V4.4) ----------------------------------------------------------------
FEED_ITEM_LIMIT = 25
FEED_WINDOW_DAYS = 30


def _rfc822(value: datetime | None) -> str:
    """RFC 822 pubDate for RSS 2.0 (naive datetimes are treated as UTC)."""
    dt = value if value is not None else datetime.now(UTC)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC).strftime("%a, %d %b %Y %H:%M:%S +0000")


def _rss_text(parent: ET.Element, tag: str, value: str) -> None:
    el = ET.SubElement(parent, tag)
    el.text = value


@router.get("/{slug}/feed.xml", include_in_schema=False)
async def status_feed(
    slug: str, request: Request, db: AsyncSession = Depends(get_db)
) -> Response:
    """RSS 2.0 feed of recent incidents and published postmortems (V4.4).

    Public — no auth. Items are the incidents started (or resolved) within
    the last 30 days plus every published postmortem, newest first within
    each group, capped at ``FEED_ITEM_LIMIT`` per group.
    """
    org = await _get_org(db, slug)
    base = str(request.base_url)  # ends with "/" — e.g. https://host/
    feed_link = f"{base}status/{org.slug}"

    cutoff = datetime.now(UTC) - timedelta(days=FEED_WINDOW_DAYS)
    incident_rows = (
        await db.scalars(
            select(Incident)
            .where(
                Incident.org_id == org.id,
                Incident.started_at >= cutoff,
                or_(
                    Incident.status != "resolved",
                    Incident.resolved_at >= cutoff,
                ),
            )
            .order_by(Incident.started_at.desc())
            .limit(FEED_ITEM_LIMIT)
        )
    ).all()

    pm_rows = (
        await db.execute(
            select(Postmortem, Incident.title, Incident.severity)
            .join(Incident, Incident.id == Postmortem.incident_id)
            .where(
                Postmortem.org_id == org.id,
                Postmortem.is_public.is_(True),
                Postmortem.published_at.isnot(None),
            )
            .order_by(Postmortem.published_at.desc())
            .limit(FEED_ITEM_LIMIT)
        )
    ).all()

    rss = ET.Element("rss", {"version": "2.0"})
    channel = ET.SubElement(rss, "channel")
    _rss_text(channel, "title", f"{org.name} — status updates")
    _rss_text(channel, "link", feed_link)
    _rss_text(
        channel,
        "description",
        f"Recent incidents and published postmortems for {org.name}.",
    )
    _rss_text(channel, "language", "en")
    _rss_text(channel, "lastBuildDate", _rfc822(datetime.now(UTC)))

    for inc in incident_rows:
        item = ET.SubElement(channel, "item")
        _rss_text(item, "title", f"Incident: {inc.title}")
        _rss_text(
            item,
            "description",
            f"{inc.severity} incident — status: {inc.status}.",
        )
        _rss_text(item, "link", f"{feed_link}#incident-{inc.id}")
        guid = ET.SubElement(item, "guid")
        guid.text = f"pulsegrid:incident:{inc.id}"
        guid.set("isPermaLink", "false")
        _rss_text(item, "pubDate", _rfc822(inc.started_at))

    for pm, title, severity in pm_rows:
        item = ET.SubElement(channel, "item")
        _rss_text(item, "title", f"Postmortem: {title}")
        _rss_text(
            item,
            "description",
            pm.summary or f"{severity} incident postmortem published.",
        )
        _rss_text(item, "link", f"{feed_link}#postmortem-{pm.id}")
        guid = ET.SubElement(item, "guid")
        guid.text = f"pulsegrid:postmortem:{pm.id}"
        guid.set("isPermaLink", "false")
        _rss_text(item, "pubDate", _rfc822(pm.published_at))

    return Response(
        content=ET.tostring(rss, encoding="UTF-8", xml_declaration=True),
        media_type="application/rss+xml",
        headers={"Cache-Control": "max-age=60"},
    )


# --- V11.4: Incident history archive & uptime calendar --------------------------------

HISTORY_MONTHS_DEFAULT = 3
HISTORY_MONTHS_MAX = 12
# Issue #188: bound the unauthenticated history payload like the feed's
# FEED_ITEM_LIMIT — the newest entries win and the response reports
# ``truncated`` when anything was dropped.
HISTORY_INCIDENT_LIMIT = 500
HISTORY_UPDATE_LIMIT = 1000
CALENDAR_DAYS_DEFAULT = 90
CALENDAR_DAYS_MAX = 365


def _month_floor(months: int, today: date) -> date:
    """First day of the oldest month in a window of ``months`` calendar months.

    The current month counts as one, so ``months=3`` spans the current month
    plus the two before it.
    """
    total = today.year * 12 + (today.month - 1) - (months - 1)
    year, month0 = divmod(total, 12)
    return date(year, month0 + 1, 1)


async def _history_payload(
    db: AsyncSession, org: Organization, months: int
) -> StatusHistoryResponse:
    """Incidents grouped by calendar month, newest month first.

    Public surface: every org incident inside the window travels with only
    its ``is_public`` timeline updates — internal notes never leave the API.
    Months without incidents are omitted from ``months``.

    Issue #188: the payload is bounded — at most ``HISTORY_INCIDENT_LIMIT``
    incidents (newest first within the window) and ``HISTORY_UPDATE_LIMIT``
    public updates (newest kept across the window, then re-grouped
    chronologically per incident). ``truncated`` is true whenever entries
    were dropped, so clients can tell the archive is partial.
    """
    today = datetime.now(UTC).date()
    window_start = _month_floor(months, today)
    cutoff = datetime.combine(window_start, datetime.min.time()).replace(tzinfo=UTC)

    # Outer join: heartbeat incidents (null monitor_id) stay in the archive,
    # they just have no monitor name. Fetch one row past the cap so the
    # truncation flag is exact rather than "might have been truncated".
    rows = (
        await db.execute(
            select(Incident, Monitor.name)
            .outerjoin(Monitor, Monitor.id == Incident.monitor_id)
            .where(Incident.org_id == org.id, Incident.started_at >= cutoff)
            .order_by(Incident.started_at.desc())
            .limit(HISTORY_INCIDENT_LIMIT + 1)
        )
    ).unique().all()
    truncated = len(rows) > HISTORY_INCIDENT_LIMIT
    rows = rows[:HISTORY_INCIDENT_LIMIT]

    # Public timeline updates for every incident in the window, one query.
    # Newest-first with the same +1 trick; the per-incident lists are
    # re-sorted chronologically below so the archive still reads in order.
    updates_by_incident: dict[int, list[IncidentUpdate]] = {}
    if rows:
        update_rows = (
            await db.scalars(
                select(IncidentUpdate)
                .where(
                    IncidentUpdate.incident_id.in_([inc.id for inc, _ in rows]),
                    IncidentUpdate.is_public.is_(True),
                )
                .order_by(IncidentUpdate.created_at.desc())
                .limit(HISTORY_UPDATE_LIMIT + 1)
            )
        ).all()
        if len(update_rows) > HISTORY_UPDATE_LIMIT:
            truncated = True
            update_rows = update_rows[:HISTORY_UPDATE_LIMIT]
        for u in sorted(update_rows, key=lambda u: u.created_at):
            updates_by_incident.setdefault(u.incident_id, []).append(u)

    by_month: dict[str, list[StatusArchiveIncident]] = {}
    for inc, monitor_name in rows:
        by_month.setdefault(inc.started_at.strftime("%Y-%m"), []).append(
            StatusArchiveIncident(
                id=inc.id,
                monitor_id=inc.monitor_id,
                monitor_name=monitor_name,
                title=inc.title,
                severity=inc.severity,
                status=inc.status,
                started_at=inc.started_at,
                resolved_at=inc.resolved_at,
                updates=[
                    StatusIncidentUpdate(
                        id=u.id,
                        message=u.message,
                        status=u.status,
                        created_at=u.created_at,
                    )
                    for u in updates_by_incident.get(inc.id, [])
                ],
            )
        )

    return StatusHistoryResponse(
        org_slug=org.slug,
        org_name=org.name,
        brand_color=org.brand_color,
        months_returned=months,
        window_start=str(window_start),
        generated_at=datetime.now(UTC),
        truncated=truncated,
        months=[
            StatusArchiveMonth(month=key, incidents=items)
            for key, items in sorted(by_month.items(), reverse=True)
        ],
    )


async def _uptime_calendar(
    db: AsyncSession, monitors: list[Monitor], days: int
) -> list[StatusCalendarComponent]:
    """Per-day check aggregates for every monitor, oldest first.

    Always exactly ``days`` entries per component ending today; days without
    checks emit ``status="none"`` so the frontend renders a fixed-width grid.
    Uptime follows the house convention (status page / SLOs): degraded
    checks count as good, i.e. ``100 * (checks - downs) / checks``.
    """
    today = datetime.now(UTC).date()
    cutoff = datetime.combine(
        today - timedelta(days=days - 1), datetime.min.time()
    ).replace(tzinfo=UTC)

    per_monitor: dict[int, dict[str, dict[str, int]]] = {}
    monitor_ids = [m.id for m in monitors]
    if monitor_ids:
        rows = (
            await db.execute(
                select(
                    CheckResult.monitor_id,
                    func.date(CheckResult.checked_at),
                    CheckResult.status,
                    func.count(),
                )
                .where(
                    CheckResult.monitor_id.in_(monitor_ids),
                    CheckResult.checked_at >= cutoff,
                )
                .group_by(
                    CheckResult.monitor_id,
                    func.date(CheckResult.checked_at),
                    CheckResult.status,
                )
            )
        ).unique().all()
        for monitor_id, day, status_, count in rows:
            # SQLite returns 'YYYY-MM-DD' strings; Postgres returns date objects.
            per_monitor.setdefault(monitor_id, {}).setdefault(str(day), {})[status_] = count

    components: list[StatusCalendarComponent] = []
    for m in monitors:
        by_day = per_monitor.get(m.id, {})
        cal_days: list[StatusCalendarDay] = []
        good_total = checks_total = 0
        for i in range(days - 1, -1, -1):
            day = today - timedelta(days=i)
            counts = by_day.get(str(day), {})
            checks = sum(counts.values())
            downs = counts.get("down", 0)
            good = checks - downs  # degraded counts as good
            worst = max(counts, key=lambda s: _WORST_RANK.get(s, 0)) if checks else "none"
            cal_days.append(
                StatusCalendarDay(
                    date=str(day),
                    status=worst,
                    checks=checks,
                    downs=downs,
                    uptime_percent=round(100.0 * good / checks, 2) if checks else None,
                )
            )
            good_total += good
            checks_total += checks
        components.append(
            StatusCalendarComponent(
                monitor_id=m.id,
                name=m.name,
                is_active=m.is_active,
                uptime_percent=(
                    round(100.0 * good_total / checks_total, 2) if checks_total else None
                ),
                days=cal_days,
            )
        )
    return components


@public_router.get("/{slug}/history", response_model=StatusHistoryResponse)
async def public_status_history(
    slug: str,
    response: Response,
    months: int = Query(default=HISTORY_MONTHS_DEFAULT, ge=1, le=HISTORY_MONTHS_MAX),
    db: AsyncSession = Depends(get_db),
) -> StatusHistoryResponse:
    """Incident archive grouped by calendar month (V11.4) — public, no auth.

    Bounded per issue #188: at most ``HISTORY_INCIDENT_LIMIT`` incidents and
    ``HISTORY_UPDATE_LIMIT`` public updates, ``truncated=true`` when entries
    were dropped. Short-cached like the mirror/feed/badge to blunt repeated
    unauthenticated loads.
    """
    org = await _get_org(db, slug)
    payload = await _history_payload(db, org, months)
    response.headers["Cache-Control"] = "max-age=60"
    return payload


@public_router.get("/{slug}/calendar", response_model=StatusCalendarResponse)
async def public_status_calendar(
    slug: str,
    days: int = Query(default=CALENDAR_DAYS_DEFAULT, ge=1, le=CALENDAR_DAYS_MAX),
    db: AsyncSession = Depends(get_db),
) -> StatusCalendarResponse:
    """Per-day uptime percent & worst status per component (V11.4) — public."""
    org = await _get_org(db, slug)
    monitors = list(
        (
            await db.scalars(
                select(Monitor).where(Monitor.org_id == org.id).order_by(Monitor.name)
            )
        ).all()
    )
    components = await _uptime_calendar(db, monitors, days)
    today = datetime.now(UTC).date()
    return StatusCalendarResponse(
        org_slug=org.slug,
        org_name=org.name,
        brand_color=org.brand_color,
        days=days,
        window_start=str(today - timedelta(days=days - 1)),
        window_end=str(today),
        generated_at=datetime.now(UTC),
        components=components,
    )


@public_router.get("/{slug}/maintenance", response_model=list[StatusUpcomingMaintenance])
async def public_status_maintenance(
    slug: str,
    days: int = Query(
        default=MAINTENANCE_LIST_DAYS_DEFAULT,
        ge=1,
        le=MAINTENANCE_LIST_DAYS_MAX,
        description="Look-ahead window in days (1-90)",
    ),
    db: AsyncSession = Depends(get_db),
) -> list[StatusUpcomingMaintenance]:
    """Public maintenance windows intersecting [now, now+days] (V13.2).

    Includes windows active right now. Org derived from the slug; other
    orgs' windows never appear.
    """
    org = await _get_org(db, slug)
    return await _upcoming_maintenance(db, org.id, datetime.now(UTC) + timedelta(days=days))


# --- V13.3: public maintenance ICS feed ------------------------------------------------

#: ICS feed window: this far back and this far ahead, in days.
ICS_LOOKBACK_DAYS = 30
ICS_LOOKAHEAD_DAYS = 180


@public_router.get("/{slug}/maintenance.ics", include_in_schema=False)
async def public_status_maintenance_ics(
    slug: str, db: AsyncSession = Depends(get_db)
) -> Response:
    """RFC 5545 ``text/calendar`` feed of public maintenance windows (V13.3).

    Public — no auth. Covers windows ending within the last 30 days and
    starting within the next 180 days; only ``is_public`` windows appear.
    One VEVENT per window row with a stable UID, so calendar clients
    de-duplicate repeats. nginx maps the pretty
    ``/status/{slug}/maintenance.ics`` URL onto this path.
    """
    org = await _get_org(db, slug)
    now = datetime.now(UTC)
    rows = (
        await db.execute(
            select(MaintenanceWindow, Monitor.name)
            .outerjoin(Monitor, Monitor.id == MaintenanceWindow.monitor_id)
            .where(
                MaintenanceWindow.org_id == org.id,
                MaintenanceWindow.is_public.is_(True),
                MaintenanceWindow.ends_at >= now - timedelta(days=ICS_LOOKBACK_DAYS),
                MaintenanceWindow.starts_at
                <= now + timedelta(days=ICS_LOOKAHEAD_DAYS),
            )
            .order_by(MaintenanceWindow.starts_at)
        )
    ).unique().all()

    events = [
        IcsEvent(
            uid=(
                f"pulsegrid-{org.id}-{window.id}-"
                f"{as_utc(window.starts_at):%Y%m%dT%H%M%SZ}@pulsegrid"
            ),
            dtstart=window.starts_at,
            dtend=window.ends_at,
            summary=window.title,
            description=(
                "Scope: all monitors."
                if monitor_name is None
                else f"Scope: monitor {monitor_name}."
            ),
        )
        for window, monitor_name in rows
    ]
    return Response(
        content=to_ics(events, org.name),
        media_type="text/calendar; charset=utf-8",
        headers={
            "Content-Disposition": (
                'attachment; filename="pulsegrid-maintenance.ics"'
            ),
            "Cache-Control": "max-age=60",
        },
    )


@router.get("/{slug}/history.json", include_in_schema=False)
async def status_history_json(
    slug: str,
    response: Response,
    months: int = Query(default=HISTORY_MONTHS_DEFAULT, ge=1, le=HISTORY_MONTHS_MAX),
    db: AsyncSession = Depends(get_db),
) -> StatusHistoryResponse:
    """JSON mirror of the public history endpoint (V11.4).

    nginx maps the pretty ``/status/{slug}/history.json`` URL onto this
    path; external consumers get the same archive payload as
    ``/api/v1/public/status/{slug}/history``.
    """
    org = await _get_org(db, slug)
    payload = await _history_payload(db, org, months)
    response.headers["Cache-Control"] = "max-age=60"
    return payload
