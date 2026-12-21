"""Stripe billing — plan catalog, Checkout, signed webhook ingestion.

Phase 1 only: ``GET /plans`` and ``GET /subscription`` are reads open
to any authenticated org member (mirroring ``GET /usage/summary``);
``POST /checkout`` is owner/admin + human-JWT only (members and API-key
principals get 403); ``POST /webhook`` is unauthenticated by design and
self-authenticating via Stripe's HMAC signature, verified over the raw
body *before* any parsing. Plans/limits are only ever written by
``app.core.billing.apply_subscription_state`` from verified events —
no endpoint accepts a plan field from a tenant.

Stripe unconfigured (empty ``STRIPE_SECRET_KEY`` / ``STRIPE_WEBHOOK_SECRET``)
fails closed: checkout and webhook answer 503 and no other feature is
affected (VAPID precedent). No Stripe secret, full session object, or
payload ever appears in a response, audit row, or log line.
"""
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_org,
    get_current_user,
    require_human_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.billing import (
    PLAN_CATALOG,
    PLAN_LABELS,
    apply_subscription_state,
    count_members,
    epoch_to_datetime,
    get_or_create_billing_row,
    is_seat_price,
    is_stripe_configured,
    is_webhook_configured,
    parse_subscription,
    plan_for_price_id,
    plan_price,
    resolve_org_id_from_subscription,
)
from app.core.config import settings
from app.core.database import get_db
from app.core.request_body import read_bounded_request_body
from app.core.stripe_client import (
    StripeApiError,
    StripeClient,
    verify_webhook_signature,
)
from app.models import Organization, OrgBilling, StripeWebhookEvent, User
from app.schemas import (
    BillingPlanRead,
    BillingSubscriptionRead,
    CheckoutRequest,
    CheckoutResponse,
    PortalSessionResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/billing", tags=["billing"])

#: Webhook bodies are small; cap well below nginx's default 1 MiB so
#: the application cap is the authoritative one (§11.7: no
#: ``client_max_body_size`` is set anywhere, so the default applies).
WEBHOOK_MAX_BODY_BYTES = 256 * 1024

SUBSCRIPTION_EVENT_TYPES = frozenset(
    {
        "customer.subscription.created",
        "customer.subscription.updated",
        "customer.subscription.deleted",
    }
)


def _build_stripe_client() -> StripeClient | None:
    """Construct the Stripe client from settings, or None if unconfigured."""
    if not is_stripe_configured(settings):
        return None
    return StripeClient(
        secret_key=settings.stripe_secret_key,
        api_version=settings.stripe_api_version,
    )


@router.get("/plans", response_model=list[BillingPlanRead])
async def list_plans(org: Organization = Depends(get_current_org)) -> list[BillingPlanRead]:
    """The config-defined plan catalog; no Stripe call is made."""
    del org  # org scoping is via the dependency; the catalog is global
    return [
        BillingPlanRead(
            plan_id=plan_id,
            label=PLAN_LABELS.get(plan_id, plan_id),
            max_monitors=plan_def.max_monitors,
            seat_limit=None,
            available=plan_id == "free" or plan_price(settings, plan_id) is not None,
            trial_days=settings.stripe_trial_days or None,
        )
        for plan_id, plan_def in PLAN_CATALOG.items()
    ]


@router.get("/subscription", response_model=BillingSubscriptionRead)
async def get_subscription(
    db: AsyncSession = Depends(get_db),
    org: Organization = Depends(get_current_org),
) -> BillingSubscriptionRead:
    """The org's billing row plus live member count; no Stripe call."""
    org_id = org.id
    plan = org.plan
    max_monitors = org.max_monitors
    member_count = await count_members(db, org_id)
    row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
    if row is None:
        return BillingSubscriptionRead(
            org_id=org_id,
            plan=plan,
            max_monitors=max_monitors,
            status="none",
            plan_tier=plan,
            member_count=member_count or 0,
        )
    return BillingSubscriptionRead(
        org_id=org_id,
        plan=plan,
        max_monitors=max_monitors,
        status=row.status or "none",
        plan_tier=row.plan_tier if row.plan_tier is not None else plan,
        price_id=row.price_id,
        current_period_end=row.current_period_end,
        trial_end=row.trial_end,
        grace_until=row.grace_until,
        cancel_at_period_end=row.cancel_at_period_end,
        seat_limit=row.seat_limit,
        quantity=row.quantity,
        member_count=member_count or 0,
    )


@router.post("/checkout", response_model=CheckoutResponse)
async def create_checkout(
    payload: CheckoutRequest,
    request: Request,
    db: AsyncSession = Depends(get_db),
    org: Organization = Depends(get_current_org),
    user: User = Depends(get_current_user),
    actor_user_id: int | None = Depends(get_actor_id),
    ip_address: str | None = Depends(client_ip),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
) -> CheckoutResponse:
    """Start a Stripe-hosted Checkout Session for a paid plan.

    Returns only the hosted-page ``url``; no plan changes happen
    client-side — the webhook is the only grant path.
    """
    plan_id = payload.plan_id
    if plan_id == "free" or plan_id not in PLAN_CATALOG:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unknown plan or free plan (no checkout needed)",
        )
    price_id = plan_price(settings, plan_id)
    if not is_stripe_configured(settings) or price_id is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Billing is not configured",
        )
    client = _build_stripe_client()
    if client is None:  # pragma: no cover - guarded by is_stripe_configured
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Billing is not configured",
        )
    # Capture scalars before any provisioning call that may roll back
    # the session (and expire ORM instances).
    org_id = org.id
    org_name = org.name
    user_email = user.email
    billing_row = await get_or_create_billing_row(db, org_id)
    customer_id = billing_row.stripe_customer_id
    # Phase 2: seat-priced plans bill per Membership; trials only on
    # the first subscription (no subscription id yet). Capture scalars
    # before any call that may roll back the session.
    has_subscription = bool(billing_row.stripe_subscription_id)
    quantity = (
        max(1, await count_members(db, org_id))
        if is_seat_price(settings, price_id)
        else 1
    )
    trial_period_days = (
        settings.stripe_trial_days
        if not has_subscription and settings.stripe_trial_days > 0
        else None
    )
    try:
        if not customer_id:
            created = await client.create_customer(
                email=user_email,
                name=org_name,
                metadata={"org_id": str(org_id)},
            )
            customer_id = created.get("id")
            if not isinstance(customer_id, str) or not customer_id:
                raise StripeApiError(502)
            billing_row.stripe_customer_id = customer_id
            await db.flush()
        base_url = settings.public_base_url.strip().rstrip("/")
        if not base_url:
            base_url = str(request.base_url).rstrip("/")
        session = await client.create_checkout_session(
            customer_id=customer_id,
            price_id=price_id,
            success_url=f"{base_url}/dashboard/settings?billing=success",
            cancel_url=f"{base_url}/dashboard/settings?billing=cancelled",
            org_id=org_id,
            plan_id=plan_id,
            idempotency_key=f"checkout:{org_id}:{plan_id}:{quantity}",
            quantity=quantity,
            trial_period_days=trial_period_days,
        )
    except StripeApiError:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Billing service error",
        ) from None
    url = session.get("url")
    if not isinstance(url, str) or not url:
        await db.rollback()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Billing service error",
        )
    await record_audit(
        db,
        org_id,
        "billing.checkout_started",
        resource_type="org_billing",
        resource_id=org_id,
        actor_user_id=actor_user_id,
        metadata={"plan_id": plan_id},
        ip_address=ip_address,
    )
    await db.commit()
    return CheckoutResponse(url=url)


@router.post("/portal", response_model=PortalSessionResponse)
async def create_portal_session(
    request: Request,
    db: AsyncSession = Depends(get_db),
    org: Organization = Depends(get_current_org),
    actor_user_id: int | None = Depends(get_actor_id),
    ip_address: str | None = Depends(client_ip),
    _writer: None = Depends(WriterRole),
    _human: None = Depends(require_human_principal),
) -> PortalSessionResponse:
    """Open the Stripe-hosted Billing Portal for the caller's org.

    Returns only the hosted-page ``url``. Unconfigured Stripe fails
    closed (503); an org without a Stripe customer yet is 409 (not a
    misconfiguration). The customer id is resolved from the caller's
    own billing row — never a client-supplied value.
    """
    if not is_stripe_configured(settings):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Billing is not configured",
        )
    client = _build_stripe_client()
    if client is None:  # pragma: no cover - guarded by is_stripe_configured
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Billing is not configured",
        )
    org_id = org.id
    row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
    customer_id = row.stripe_customer_id if row is not None else None
    if not customer_id:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="No billing customer yet — complete checkout first",
        )
    base_url = settings.public_base_url.strip().rstrip("/")
    if not base_url:
        base_url = str(request.base_url).rstrip("/")
    try:
        session = await client.create_billing_portal_session(
            customer_id=customer_id,
            return_url=f"{base_url}/dashboard/settings?billing=portal",
        )
    except StripeApiError:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Billing service error",
        ) from None
    url = session.get("url")
    if not isinstance(url, str) or not url:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Billing service error",
        )
    await record_audit(
        db,
        org_id,
        "billing.portal_opened",
        resource_type="org_billing",
        resource_id=org_id,
        actor_user_id=actor_user_id,
        metadata={},
        ip_address=ip_address,
    )
    await db.commit()
    return PortalSessionResponse(url=url)


def _metadata_org_id(obj: Any) -> int | None:
    if not isinstance(obj, dict):
        return None
    metadata = obj.get("metadata")
    if not isinstance(metadata, dict):
        return None
    raw = metadata.get("org_id")
    if isinstance(raw, bool):
        return None
    if isinstance(raw, int):
        return raw
    if isinstance(raw, str) and raw.isdigit():
        return int(raw)
    return None


async def _resolve_checkout_org_id(db: AsyncSession, session_obj: Any) -> int | None:
    org_id = _metadata_org_id(session_obj)
    if org_id is not None:
        return org_id if await db.get(Organization, org_id) is not None else None
    # Fall back to the subscription's metadata embedded in the session.
    subscription = session_obj.get("subscription") if isinstance(session_obj, dict) else None
    if isinstance(subscription, dict):
        return _metadata_org_id(subscription)
    return None


async def _handle_checkout_completed(
    db: AsyncSession, session_obj: dict[str, Any]
) -> None:
    """Link customer/subscription ids only — plan grants come from
    ``customer.subscription.*`` events, never from checkout completion."""
    org_id = await _resolve_checkout_org_id(db, session_obj)
    if org_id is None:
        return
    customer_id = session_obj.get("customer")
    subscription = session_obj.get("subscription")
    subscription_id = (
        subscription if isinstance(subscription, str) else None
    )
    row = await get_or_create_billing_row(db, org_id)
    if isinstance(customer_id, str) and customer_id:
        row.stripe_customer_id = customer_id
    if subscription_id:
        row.stripe_subscription_id = subscription_id
    plan_id = None
    subscription_data = session_obj.get("subscription_data")
    if isinstance(subscription_data, dict):
        plan_id = _metadata_org_id_plan(subscription_data)
    await db.flush()
    await record_audit(
        db,
        org_id,
        "billing.checkout_completed",
        resource_type="org_billing",
        resource_id=org_id,
        metadata={"plan_id": plan_id} if plan_id else {},
    )


def _metadata_org_id_plan(subscription_data: dict[str, Any]) -> str | None:
    metadata = subscription_data.get("metadata")
    if isinstance(metadata, dict):
        plan_id = metadata.get("plan_id")
        if isinstance(plan_id, str) and plan_id:
            return plan_id
    return None


async def _handle_subscription_event(
    db: AsyncSession, event_type: str, subscription_obj: dict[str, Any], event: dict[str, Any]
) -> None:
    parsed = parse_subscription(subscription_obj)
    if event_type == "customer.subscription.deleted" and not parsed.status:
        parsed.status = "canceled"
    org_id = await resolve_org_id_from_subscription(db, parsed)
    if org_id is None:
        return
    event_created = event.get("created")
    event_created_int = (
        event_created if isinstance(event_created, int) and not isinstance(event_created, bool) else None
    )
    applied = await apply_subscription_state(
        db,
        org_id=org_id,
        parsed=parsed,
        settings=settings,
        event_created=event_created_int,
    )
    if not applied:
        return
    metadata: dict[str, str] = {}
    if parsed.status:
        metadata["status"] = parsed.status
    plan_tier = plan_for_price_id(settings, parsed.price_id)
    if plan_tier is not None:
        metadata["plan_tier"] = plan_tier
    await record_audit(
        db,
        org_id,
        "billing.subscription_updated",
        resource_type="org_billing",
        resource_id=org_id,
        metadata=metadata,
    )


def _event_created_int(event: dict[str, Any]) -> int | None:
    created = event.get("created")
    if isinstance(created, int) and not isinstance(created, bool):
        return created
    return None


async def _resolve_org_id_from_invoice(
    db: AsyncSession, invoice_obj: dict[str, Any]
) -> int | None:
    """Resolve the org for an invoice event, customer first.

    Re-probed 2026-12-21: the invoice object under
    ``2026-12-16.endive`` shows no reliable top-level ``subscription``
    field (only ``parent`` as the generating parent), so ``customer``
    is the primary key and a top-level ``subscription`` string, when
    present, is only a defensive fallback.
    """
    customer_id = invoice_obj.get("customer")
    if isinstance(customer_id, str) and customer_id:
        org_id = await db.scalar(
            select(OrgBilling.org_id).where(
                OrgBilling.stripe_customer_id == customer_id
            )
        )
        if org_id is not None:
            return org_id
    subscription_id = invoice_obj.get("subscription")
    if isinstance(subscription_id, str) and subscription_id:
        return await db.scalar(
            select(OrgBilling.org_id).where(
                OrgBilling.stripe_subscription_id == subscription_id
            )
        )
    return None


async def _handle_invoice_payment_failed(
    db: AsyncSession, invoice_obj: dict[str, Any], event: dict[str, Any]
) -> None:
    """Phase 3: start a grace episode on first failure (first wins).

    Status is left to the subscription object; no email is sent from
    the API process (reminders are the worker sweep's job). Out-of-order
    guard: a stale ``payment_failed`` older than the last applied
    subscription event is ignored — a recovery event may already have
    cleared the grace. The monotonic guard is not advanced from invoice
    events, so a legitimately older ``past_due`` subscription event can
    still apply.
    """
    org_id = await _resolve_org_id_from_invoice(db, invoice_obj)
    if org_id is None:
        return
    row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
    if row is None:
        return
    event_created = _event_created_int(event)
    if (
        event_created is not None
        and row.last_event_created is not None
        and event_created < row.last_event_created
    ):
        logger.info(
            "billing: ignoring out-of-order invoice.payment_failed for org %s",
            org_id,
        )
        return
    if row.plan_tier not in (None, "free") and row.grace_until is None:
        anchor = epoch_to_datetime(_event_created_int(event))
        if anchor is None:
            anchor = datetime.now(UTC)
        row.grace_until = anchor + timedelta(days=settings.stripe_grace_days)
        row.grace_reminder_sent_at = None
    await db.flush()
    metadata: dict[str, str] = {}
    if row.status:
        metadata["status"] = row.status
    await record_audit(
        db,
        org_id,
        "billing.payment_failed",
        resource_type="org_billing",
        resource_id=org_id,
        metadata=metadata,
    )


async def _handle_trial_will_end(
    db: AsyncSession, subscription_obj: dict[str, Any], event: dict[str, Any]
) -> None:
    """Phase 3: audit only, when the org is still trialing.

    The reminder email is sent by the worker sweep gated on the same
    live conditions; the webhook never sends mail and changes no
    plan state.
    """
    del event
    parsed = parse_subscription(subscription_obj)
    if parsed.status != "trialing" or parsed.trial_end is None:
        return
    if parsed.trial_end <= datetime.now(UTC):
        return
    org_id = await resolve_org_id_from_subscription(db, parsed)
    if org_id is None:
        return
    row = await db.scalar(select(OrgBilling).where(OrgBilling.org_id == org_id))
    if row is None or row.status != "trialing":
        return
    await record_audit(
        db,
        org_id,
        "billing.trial_will_end",
        resource_type="org_billing",
        resource_id=org_id,
        metadata={"trial_end": parsed.trial_end.isoformat()},
    )


@router.post("/webhook", status_code=status.HTTP_200_OK)
async def stripe_webhook(
    request: Request, db: AsyncSession = Depends(get_db)
) -> dict[str, str]:
    """Unauthenticated, signature-verified Stripe event ingestion.

    Verify-before-parse over the raw body; idempotent per event id via
    the ``stripe_webhook_events`` ledger; unknown event types are
    acknowledged as no-ops. Never logs the body, signature, or secrets.
    """
    raw_body = await read_bounded_request_body(
        request, max_bytes=WEBHOOK_MAX_BODY_BYTES
    )
    if not is_webhook_configured(settings):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Billing webhooks are not configured",
        )
    if not verify_webhook_signature(
        raw_body, request.headers.get("stripe-signature"), settings.stripe_webhook_secret
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook signature",
        )
    try:
        event = json.loads(raw_body.decode("utf-8"))
    except (ValueError, UnicodeDecodeError):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook payload",
        ) from None
    if not isinstance(event, dict):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook payload",
        )
    event_type = event.get("type")
    event_id = event.get("id")
    if not isinstance(event_type, str) or not event_type:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid webhook payload",
        )
    if not isinstance(event_id, str) or not event_id:
        # Stripe always sends an id; without one there is nothing safe
        # to dedupe on — acknowledge without changing state.
        return {"received": "true"}

    data = event.get("data")
    obj: Any = data.get("object") if isinstance(data, dict) else None

    # Resolve the org (for the ledger) before recording, without
    # applying any effect; handlers re-resolve for their own writes.
    ledger_org_id: int | None = None
    if event_type == "checkout.session.completed" and isinstance(obj, dict):
        ledger_org_id = await _resolve_checkout_org_id(db, obj)
    elif event_type in SUBSCRIPTION_EVENT_TYPES and isinstance(obj, dict):
        ledger_org_id = await resolve_org_id_from_subscription(
            db, parse_subscription(obj)
        )
    elif event_type == "invoice.payment_failed" and isinstance(obj, dict):
        ledger_org_id = await _resolve_org_id_from_invoice(db, obj)
    elif event_type == "customer.subscription.trial_will_end" and isinstance(
        obj, dict
    ):
        ledger_org_id = await resolve_org_id_from_subscription(
            db, parse_subscription(obj)
        )

    db.add(
        StripeWebhookEvent(
            stripe_event_id=event_id, event_type=event_type, org_id=ledger_org_id
        )
    )
    try:
        await db.flush()
    except IntegrityError:
        # Re-delivery of an already-processed event: acknowledge,
        # never re-apply.
        await db.rollback()
        return {"received": "true"}

    if event_type == "checkout.session.completed" and isinstance(obj, dict):
        await _handle_checkout_completed(db, obj)
    elif event_type in SUBSCRIPTION_EVENT_TYPES and isinstance(obj, dict):
        await _handle_subscription_event(db, event_type, obj, event)
    elif event_type == "invoice.payment_failed" and isinstance(obj, dict):
        await _handle_invoice_payment_failed(db, obj, event)
    elif event_type == "customer.subscription.trial_will_end" and isinstance(
        obj, dict
    ):
        await _handle_trial_will_end(db, obj, event)
    # Unknown event types: recorded in the ledger, otherwise a no-op.
    await db.commit()
    return {"received": "true"}
