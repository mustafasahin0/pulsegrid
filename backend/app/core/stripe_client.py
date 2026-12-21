"""Thin Stripe REST client over ``httpx`` — no Stripe SDK (Phases 1-2).

The surface is small (create customer, create Checkout Session, Billing
Portal sessions, subscription retrieve/quantity updates, verify webhook
signatures), so this module owns form-encoding and defensive response
parsing directly instead of pulling in a dependency.
Every request pins ``Stripe-Version`` and sends the secret only in the
``Authorization`` header; logs carry method, path, HTTP status, and the
Stripe ``request_id`` only — never headers, keys, or response bodies.

Webhook verification follows the manual scheme documented at
``docs.stripe.com/webhooks.md`` (re-probed 2026-12-21): the signed
payload is ``f"{timestamp}.{raw_body}"`` (the timestamp string exactly
as it appears in the header, followed by the unmodified request body),
HMAC-SHA256 keyed by the endpoint signing secret, compared in constant
time against *every* ``v1`` entry in the ``Stripe-Signature`` header;
``v0``/``secret``/``destination``/``payload`` entries never
authenticate. The official libraries' default tolerance is 5 minutes,
pinned here as ``DEFAULT_TOLERANCE_SECONDS``.
"""
import hashlib
import hmac
import logging
from collections.abc import Mapping
from typing import Any

import httpx

logger = logging.getLogger(__name__)

#: The official Stripe libraries' default signature tolerance (5 minutes).
DEFAULT_TOLERANCE_SECONDS = 300


class StripeApiError(Exception):
    """A Stripe API failure, carrying only the HTTP status.

    ``status_code`` is ``None`` for transport-level failures (connect
    errors, timeouts) where no HTTP response exists. Deliberately
    excludes the response body and any request data so callers can
    safely log or surface the error without leaking upstream detail.
    """

    def __init__(self, status_code: int | None) -> None:
        if status_code is None:
            super().__init__("Stripe API request failed (transport error)")
        else:
            super().__init__(f"Stripe API request failed with status {status_code}")
        self.status_code = status_code


def verify_webhook_signature(
    payload: bytes,
    signature_header: str | None,
    secret: str,
    *,
    now: int | None = None,
    tolerance_seconds: int = DEFAULT_TOLERANCE_SECONDS,
) -> bool:
    """Return True only for a correctly signed, fresh webhook delivery.

    ``now`` is injectable for tests; it defaults to the current epoch
    second. Any malformed header, unparseable timestamp, stale/future
    timestamp outside the tolerance, or missing ``v1`` match returns
    False — callers must treat that as 400 and change no state.
    """
    if not secret or not signature_header:
        return False
    timestamp_token: str | None = None
    signatures: list[str] = []
    for part in signature_header.split(","):
        key, sep, value = part.partition("=")
        if not sep:
            continue
        if key == "t" and timestamp_token is None:
            timestamp_token = value
        elif key == "v1" and value:
            signatures.append(value)
    if timestamp_token is None or not signatures:
        return False
    # Strict ASCII digits only: Python's int() also accepts Unicode
    # decimal digits, signs, underscores, and surrounding whitespace,
    # none of which Stripe ever sends — and a non-ASCII token would
    # raise UnicodeEncodeError on the encode below instead of 400ing.
    if not timestamp_token.isascii() or not timestamp_token.isdigit():
        return False
    timestamp = int(timestamp_token)
    if now is None:
        import time

        now = int(time.time())
    if abs(now - timestamp) > tolerance_seconds:
        return False
    signed_payload = timestamp_token.encode("ascii") + b"." + payload
    expected = hmac.new(
        secret.encode("utf-8"), signed_payload, hashlib.sha256
    ).hexdigest()
    # compare_digest raises TypeError on non-ASCII str operands; only
    # ASCII signatures can ever match a hex digest.
    return any(
        hmac.compare_digest(expected, sig)
        for sig in signatures
        if sig.isascii()
    )


class StripeClient:
    """Async form-encoded client for the Phase 1 Stripe endpoints."""

    def __init__(
        self,
        secret_key: str,
        api_version: str = "2026-12-16.endive",
        base_url: str = "https://api.stripe.com",
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 10.0,
    ) -> None:
        self._secret_key = secret_key
        self._api_version = api_version
        self._base_url = base_url.rstrip("/")
        self._transport = transport
        self._timeout = timeout

    async def _request(
        self,
        method: str,
        path: str,
        *,
        data: Mapping[str, Any] | None = None,
        idempotency_key: str | None = None,
    ) -> dict[str, Any]:
        headers = {
            "Authorization": f"Bearer {self._secret_key}",
            "Stripe-Version": self._api_version,
        }
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key
        async with httpx.AsyncClient(
            base_url=self._base_url,
            transport=self._transport,
            timeout=self._timeout,
        ) as client:
            try:
                response = await client.request(
                    method, path, data=data, headers=headers
                )
            except httpx.TransportError as exc:
                # Connect errors / timeouts must surface as StripeApiError
                # so every caller maps them to its documented fallback
                # (generic 502 / return False) instead of an unhandled 500.
                logger.warning("stripe %s %s transport error", method, path)
                raise StripeApiError(None) from exc
        request_id = response.headers.get("Request-Id") or response.headers.get(
            "request-id"
        )
        logger.info(
            "stripe %s %s -> %s%s",
            method,
            path,
            response.status_code,
            f" request_id={request_id}" if request_id else "",
        )
        if response.status_code < 200 or response.status_code >= 300:
            raise StripeApiError(response.status_code)
        try:
            parsed = response.json()
        except ValueError as exc:
            raise StripeApiError(response.status_code) from exc
        if not isinstance(parsed, dict):
            raise StripeApiError(response.status_code)
        return parsed

    async def create_customer(
        self,
        *,
        email: str | None,
        name: str | None,
        metadata: Mapping[str, str],
    ) -> dict[str, Any]:
        """Create a Stripe Customer keyed by ``metadata`` (org_id).

        Email is passed for Stripe-side display only — identity is the
        org id in metadata, never the (mutable) email address.
        """
        data: dict[str, Any] = {}
        if email:
            data["email"] = email
        if name:
            data["name"] = name
        for key, value in metadata.items():
            data[f"metadata[{key}]"] = value
        return await self._request("POST", "/v1/customers", data=data)

    async def create_checkout_session(
        self,
        *,
        customer_id: str,
        price_id: str,
        success_url: str,
        cancel_url: str,
        org_id: int,
        plan_id: str,
        idempotency_key: str,
        quantity: int = 1,
        trial_period_days: int | None = None,
    ) -> dict[str, Any]:
        """Create a hosted Checkout Session (``mode=subscription``).

        Returns the raw session dict; callers surface only ``url``.
        ``quantity`` is the membership count for per-seat prices and 1
        for flat prices; ``trial_period_days`` is set only on first
        checkout when trials are configured. ``metadata`` and
        ``subscription_data[metadata]`` both carry ``org_id`` so the
        webhook can resolve the org from either the session or the
        subscription event. A card is always collected.
        """
        data: dict[str, Any] = {
            "mode": "subscription",
            "customer": customer_id,
            "line_items[0][price]": price_id,
            "line_items[0][quantity]": str(quantity),
            "success_url": success_url,
            "cancel_url": cancel_url,
            "metadata[org_id]": str(org_id),
            "subscription_data[metadata][org_id]": str(org_id),
            "subscription_data[metadata][plan_id]": plan_id,
        }
        if trial_period_days is not None:
            data["subscription_data[trial_period_days]"] = str(trial_period_days)
        return await self._request(
            "POST",
            "/v1/checkout/sessions",
            data=data,
            idempotency_key=idempotency_key,
        )

    async def create_billing_portal_session(
        self, *, customer_id: str, return_url: str
    ) -> dict[str, Any]:
        """Create a Billing Portal session; returns the raw dict.

        Callers surface only ``url``. No Idempotency-Key: each click
        mints a fresh, short-lived session. The ``/v1/billing_portal/
        sessions`` contract (``customer`` + ``return_url`` -> ``url``)
        is the long-standing documented shape; the current docs page
        404'd on every probed path on 2026-12-21 (see plan §11.1).
        """
        return await self._request(
            "POST",
            "/v1/billing_portal/sessions",
            data={"customer": customer_id, "return_url": return_url},
        )

    async def retrieve_subscription(self, *, subscription_id: str) -> dict[str, Any]:
        """Fetch a subscription (used to learn the first item's id)."""
        return await self._request("GET", f"/v1/subscriptions/{subscription_id}")

    async def update_subscription_quantity(
        self, *, subscription_id: str, item_id: str, quantity: int
    ) -> dict[str, Any]:
        """Quantity-only subscription update with explicit proration.

        Price/price_data are deliberately omitted (changing price
        resets quantity to 1 upstream). The deterministic
        Idempotency-Key makes a retry of the same desired quantity a
        no-op upstream.
        """
        return await self._request(
            "POST",
            f"/v1/subscriptions/{subscription_id}",
            data={
                "items[0][id]": item_id,
                "items[0][quantity]": str(quantity),
                "proration_behavior": "create_prorations",
            },
            idempotency_key=f"seat-sync:{subscription_id}:{quantity}",
        )
