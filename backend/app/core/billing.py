"""Billing plan catalog and subscription state machine (Phases 1-2).

The catalog is config-defined: monitor limits live here (matching the
frontend plan cards and the ``pro`` seed) and Stripe Price IDs live in
``Settings`` — there is no ``plans`` table and no second source of
truth. The only write path to the billing-owned
``Organization.plan`` / ``Organization.max_monitors`` is
:func:`apply_subscription_state`, driven by verified webhooks.

Phase 2 adds per-seat pricing (seat Price ID preferred over the flat
one, quantity = membership count), post-commit seat-quantity sync
(:func:`sync_seat_quantity`), and first-checkout trials; plan grants
and the webhook state machine are unchanged.

Status mapping (Phase 3 adds dunning/grace bookkeeping):

* ``active`` / ``trialing`` — grant the catalog limits for the
  subscription's price and clear any grace deadline / reminder stamp.
* ``past_due`` / ``incomplete`` / ``unpaid`` (``DUNNING_STATUSES``) —
  leave plan/limits unchanged (billing row still records the new
  status) and set ``grace_until`` on first entry, anchored on the
  event's ``created``; the worker downgrades past the deadline.
* ``canceled`` / ``incomplete_expired`` — downgrade to ``free`` / 3
  immediately, no grace period, and clear the grace fields.

Subscription payload parsing is defensive by design: the current API
version (``2026-12-16.endive``, re-probed 2026-12-21) puts
``current_period_end`` on ``items.data[0]`` (with a top-level copy
sometimes present) and ``items[].price.id`` on each item, but the
parser accepts both shapes and never raises on a schema-drifted
field — it skips the field instead.
"""
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.core.stripe_client import StripeApiError, StripeClient
from app.models import Membership, Organization, OrgBilling

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class PlanDef:
    """One catalog entry. ``price_attr`` names the ``Settings``
    attribute holding the flat Stripe Price ID (``None`` for the free
    plan); ``seat_price_attr`` names the per-seat Price ID (Phase 2).
    ``seats`` stays ``None`` — per-seat pricing bills per member, it
    does not cap seats."""

    max_monitors: int
    #: Synthetics Phase 2a: per-plan cap on ``browser`` monitors (heavier
    #: than ordinary monitors — they drive Chromium). Free plans get 0.
    max_browser_monitors: int = 0
    price_attr: str | None = None
    seats: int | None = None
    seat_price_attr: str | None = None

    @property
    def per_seat(self) -> bool:
        return self.seat_price_attr is not None


PLAN_CATALOG: dict[str, PlanDef] = {
    "free": PlanDef(max_monitors=3),
    "pro": PlanDef(
        max_monitors=25,
        max_browser_monitors=3,
        price_attr="stripe_price_pro_monthly",
        seat_price_attr="stripe_price_pro_per_seat_monthly",
    ),
    "enterprise": PlanDef(
        max_monitors=100,
        max_browser_monitors=10,
        price_attr="stripe_price_enterprise_monthly",
        seat_price_attr="stripe_price_enterprise_per_seat_monthly",
    ),
}

PLAN_LABELS: dict[str, str] = {
    "free": "Free",
    "pro": "Pro",
    "enterprise": "Enterprise",
}

#: Statuses that grant the subscription's plan.
GRANT_STATUSES = frozenset({"active", "trialing"})
#: Statuses that downgrade immediately (no grace period).
DOWNGRADE_STATUSES = frozenset({"canceled", "incomplete_expired"})
#: Statuses holding paid access through a grace deadline (Phase 3).
DUNNING_STATUSES = frozenset({"past_due", "incomplete", "unpaid"})


def is_stripe_configured(settings: Settings) -> bool:
    return bool(settings.stripe_secret_key.strip())


def is_webhook_configured(settings: Settings) -> bool:
    return bool(settings.stripe_webhook_secret.strip())


def _attr_value(settings: Settings, attr: str | None) -> str | None:
    if attr is None:
        return None
    value = getattr(settings, attr, "") or ""
    return value.strip() or None


def seat_price(settings: Settings, plan_id: str) -> str | None:
    """Configured per-seat Stripe Price ID for a plan, or None."""
    plan = PLAN_CATALOG.get(plan_id)
    return _attr_value(settings, plan.seat_price_attr if plan else None)


def plan_price(settings: Settings, plan_id: str) -> str | None:
    """Configured Stripe Price ID Checkout should use for a plan.

    Per-seat price first (seat-billed, quantity = member count), then
    the flat price (quantity 1, Phase 1 behavior), else None.
    """
    plan = PLAN_CATALOG.get(plan_id)
    if plan is None:
        return None
    return seat_price(settings, plan_id) or _attr_value(settings, plan.price_attr)


def is_seat_price(settings: Settings, price_id: str | None) -> bool:
    """True when ``price_id`` is a configured per-seat price for any plan."""
    if not price_id:
        return False
    return any(seat_price(settings, plan_id) == price_id for plan_id in PLAN_CATALOG)


def plan_for_price_id(settings: Settings, price_id: str | None) -> str | None:
    """Map either the seat or the flat price of a plan back to its id."""
    if not price_id:
        return None
    for plan_id, plan in PLAN_CATALOG.items():
        if (
            seat_price(settings, plan_id) == price_id
            or _attr_value(settings, plan.price_attr) == price_id
        ):
            return plan_id
    return None


def _as_int(value: Any) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, str) and value.isdigit():
        return int(value)
    return None


def epoch_to_datetime(value: Any) -> datetime | None:
    epoch = _as_int(value)
    if epoch is None:
        return None
    return datetime.fromtimestamp(epoch, tz=UTC)


@dataclass
class ParsedSubscription:
    subscription_id: str | None = None
    customer_id: str | None = None
    status: str | None = None
    price_id: str | None = None
    quantity: int | None = None
    current_period_end: datetime | None = None
    trial_end: datetime | None = None
    cancel_at_period_end: bool = False
    metadata: dict[str, str] = field(default_factory=dict)


def _first_item(subscription: dict[str, Any]) -> dict[str, Any]:
    items = subscription.get("items")
    if isinstance(items, list):
        first = items[0] if items else None
    elif isinstance(items, dict):
        data = items.get("data")
        first = data[0] if isinstance(data, list) and data else None
    else:
        first = None
    return first if isinstance(first, dict) else {}


def parse_subscription(payload: dict[str, Any]) -> ParsedSubscription:
    """Parse a Stripe Subscription object defensively (never raises)."""
    if not isinstance(payload, dict):
        return ParsedSubscription()
    item = _first_item(payload)
    price = item.get("price")
    price_id = price.get("id") if isinstance(price, dict) else None
    # current_period_end: top-level first, then the item (current API
    # versions carry it per item; older snapshots carried it top-level).
    current_period_end = epoch_to_datetime(payload.get("current_period_end"))
    if current_period_end is None:
        current_period_end = epoch_to_datetime(item.get("current_period_end"))
    metadata_raw = payload.get("metadata")
    metadata = {
        str(k): str(v)
        for k, v in metadata_raw.items()
        if isinstance(metadata_raw, dict)
    }
    subscription_id = payload.get("id")
    customer_id = payload.get("customer")
    status = payload.get("status")
    return ParsedSubscription(
        subscription_id=subscription_id if isinstance(subscription_id, str) else None,
        customer_id=customer_id if isinstance(customer_id, str) else None,
        status=status if isinstance(status, str) else None,
        price_id=price_id if isinstance(price_id, str) else None,
        quantity=_as_int(item.get("quantity")),
        current_period_end=current_period_end,
        trial_end=epoch_to_datetime(payload.get("trial_end")),
        cancel_at_period_end=bool(payload.get("cancel_at_period_end", False)),
        metadata=metadata,
    )


async def _lock_org(db: AsyncSession, org_id: int) -> Organization | None:
    """Re-fetch the Organization row under a write lock.

    Same race guard as monitor creation: a plan downgrade and a
    monitor create must not interleave into an over-limit state.
    """
    return await db.scalar(
        select(Organization).where(Organization.id == org_id).with_for_update()
    )


def _apply_grace_transition(
    row: OrgBilling,
    parsed: ParsedSubscription,
    *,
    event_created: int | None,
    settings: Settings,
    prev_status: str | None = None,
) -> None:
    """Phase 3 grace bookkeeping, shared by both apply paths.

    First failure wins: a dunning status sets ``grace_until`` only when
    unset, anchored on the event's ``created``. Recovery / downgrade
    clears the grace fields; leaving (or freshly entering) a trial
    clears the trial reminder stamp. Unknown statuses (e.g. ``paused``)
    are not authoritative evidence of recovery or downgrade, so an
    existing grace deadline is preserved; only the trial stamp is
    cleared, since the org is no longer in a trial.
    """
    status = parsed.status
    if status in DUNNING_STATUSES:
        if row.grace_until is None:
            anchor = epoch_to_datetime(event_created)
            if anchor is None:
                anchor = datetime.now(UTC)
            row.grace_until = anchor + timedelta(days=settings.stripe_grace_days)
            row.grace_reminder_sent_at = None
        row.trial_reminder_sent_at = None
    elif status in GRANT_STATUSES or status in DOWNGRADE_STATUSES:
        row.grace_until = None
        row.grace_reminder_sent_at = None
        if status == "trialing":
            if prev_status != "trialing":
                row.trial_reminder_sent_at = None
        elif status is not None:
            row.trial_reminder_sent_at = None
    elif status is not None:
        # Unknown, non-trialing status: preserve grace, clear trial stamp.
        row.trial_reminder_sent_at = None


async def apply_subscription_state(
    db: AsyncSession,
    *,
    org_id: int,
    parsed: ParsedSubscription,
    settings: Settings,
    event_created: int | None = None,
) -> bool:
    """Apply a verified subscription state to the org's billing row.

    Returns True when the billing row was written (caller may audit);
    False when the event was skipped — either as out-of-order
    (``event_created`` strictly older than the stored monotonic guard)
    or because the subscription's price is unknown to the catalog
    (operator misconfiguration: log, leave plan/limits unchanged).
    The caller commits; this function only flushes.
    """
    org = await _lock_org(db, org_id)
    if org is None:
        return False
    row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
    if row is not None and (
        event_created is not None
        and row.last_event_created is not None
        and event_created < row.last_event_created
    ):
        logger.info(
            "billing: ignoring out-of-order subscription event for org %s",
            org_id,
        )
        return False

    if row is None:
        row = OrgBilling(org_id=org_id)
        db.add(row)
    prev_status = row.status

    # Resolve the plan action. Unknown prices never grant a plan.
    action: str | None = None
    granted_plan: str | None = None
    if parsed.status in GRANT_STATUSES:
        granted_plan = plan_for_price_id(settings, parsed.price_id)
        if granted_plan is None:
            logger.warning(
                "billing: subscription for org %s has unknown price; "
                "leaving plan unchanged",
                org_id,
            )
            # Record last-seen identity/status but grant nothing and
            # do not advance the plan mirror.
            if parsed.customer_id:
                row.stripe_customer_id = parsed.customer_id
            if parsed.subscription_id:
                row.stripe_subscription_id = parsed.subscription_id
            if parsed.status:
                row.status = parsed.status
            if parsed.price_id:
                row.price_id = parsed.price_id
            if event_created is not None and (
                row.last_event_created is None or event_created > row.last_event_created
            ):
                row.last_event_created = event_created
            _apply_grace_transition(
                row,
                parsed,
                event_created=event_created,
                settings=settings,
                prev_status=prev_status,
            )
            await db.flush()
            return False
        action = "grant"
    elif parsed.status in DOWNGRADE_STATUSES:
        action = "downgrade"
        granted_plan = "free"

    if parsed.customer_id:
        row.stripe_customer_id = parsed.customer_id
    if parsed.subscription_id:
        row.stripe_subscription_id = parsed.subscription_id
    if parsed.status:
        row.status = parsed.status
    if parsed.price_id:
        row.price_id = parsed.price_id
    if parsed.current_period_end is not None:
        row.current_period_end = parsed.current_period_end
    if parsed.trial_end is not None:
        row.trial_end = parsed.trial_end
    row.cancel_at_period_end = parsed.cancel_at_period_end
    if parsed.quantity is not None:
        row.quantity = parsed.quantity
    if event_created is not None and (
        row.last_event_created is None or event_created >= row.last_event_created
    ):
        row.last_event_created = event_created

    if action is not None and granted_plan is not None:
        plan_def = PLAN_CATALOG[granted_plan]
        org.plan = granted_plan
        org.max_monitors = plan_def.max_monitors
        row.plan_tier = granted_plan
    _apply_grace_transition(
        row,
        parsed,
        event_created=event_created,
        settings=settings,
        prev_status=prev_status,
    )
    await db.flush()
    return True


async def get_or_create_billing_row(
    db: AsyncSession, org_id: int
) -> OrgBilling:
    """Fetch the org's billing row, provisioning an empty one if needed.

    The UNIQUE constraint on ``org_id`` keeps provisioning duplicate-free;
    on a race the loser's ``rollback()`` expires ORM instances, so
    callers must capture needed scalars before calling this.
    """
    row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
    if row is not None:
        return row
    row = OrgBilling(org_id=org_id)
    db.add(row)
    try:
        await db.flush()
    except IntegrityError:
        await db.rollback()
        row = await db.scalar(
            select(OrgBilling).where(OrgBilling.org_id == org_id)
        )
        if row is None:  # pragma: no cover - constraint implies a winner
            raise
    return row


async def resolve_org_id_from_subscription(
    db: AsyncSession, parsed: ParsedSubscription
) -> int | None:
    """Resolve the org for a subscription event, verified payload only.

    ``metadata.org_id`` (set at Checkout) wins; fall back to the
    billing row keyed by customer or subscription id. Never returns
    anything derived from an unauthenticated source.
    """
    metadata_org_id = _as_int(parsed.metadata.get("org_id"))
    if metadata_org_id is not None:
        if await db.get(Organization, metadata_org_id) is not None:
            return metadata_org_id
        return None
    if parsed.customer_id:
        org_id = await db.scalar(
            select(OrgBilling.org_id).where(
                OrgBilling.stripe_customer_id == parsed.customer_id
            )
        )
        if org_id is not None:
            return org_id
    if parsed.subscription_id:
        org_id = await db.scalar(
            select(OrgBilling.org_id).where(
                OrgBilling.stripe_subscription_id == parsed.subscription_id
            )
        )
    return org_id


async def count_members(db: AsyncSession, org_id: int) -> int:
    """Active member count for an org: every ``Membership`` row (there
    is no deactivated state; the owner counts). Single source of truth
    for ``GET /billing/subscription`` and seat sync."""
    return (
        await db.scalar(
            select(func.count()).select_from(Membership).where(Membership.org_id == org_id)
        )
        or 0
    )


async def sync_seat_quantity(
    db: AsyncSession,
    org_id: int,
    *,
    settings: Settings,
    client: StripeClient | None = None,
) -> bool:
    """Best-effort post-commit quantity sync for seat-priced subscriptions.

    Returns True only when Stripe accepted the new quantity and the
    local row was updated. Every guard returns False without raising
    on Stripe errors; callers wrap the call in ``try/except`` so a
    Stripe outage never fails the user-facing operation. The webhook
    remains authoritative — a later ``customer.subscription.updated``
    overwrites ``row.quantity`` from Stripe's truth.
    """
    if not is_stripe_configured(settings):
        return False
    row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
    if row is None or not row.stripe_subscription_id or not row.price_id:
        return False
    if row.status not in GRANT_STATUSES:
        return False
    if not is_seat_price(settings, row.price_id):
        return False
    quantity = max(1, await count_members(db, org_id))
    if row.quantity == quantity:
        return False
    subscription_id = row.stripe_subscription_id
    if client is None:
        client = StripeClient(
            settings.stripe_secret_key, api_version=settings.stripe_api_version
        )
    try:
        retrieved = await client.retrieve_subscription(subscription_id=subscription_id)
        item_id = _first_item(retrieved).get("id")
        if not isinstance(item_id, str) or not item_id:
            logger.warning("billing: seat sync for org %s found no item id", org_id)
            return False
        await client.update_subscription_quantity(
            subscription_id=subscription_id, item_id=item_id, quantity=quantity
        )
        row.quantity = quantity
        await db.flush()
        await db.commit()
    except StripeApiError:
        # No local writes happen before the Stripe call can fail, so no
        # rollback is needed — and rolling back would expire every
        # instance in the caller's session (including the user whose id
        # the endpoint still needs after this post-commit sync).
        logger.warning(
            "billing: seat sync for org %s failed (Stripe error)", org_id
        )
        return False
    return True
