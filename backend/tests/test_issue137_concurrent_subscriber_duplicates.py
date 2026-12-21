"""Issue #137: concurrent public subscribes must not stack duplicate rows.

Issue text (abridged): "Both public subscribe endpoints deduplicate by first
SELECTing an existing (org_id, channel, endpoint) row and only INSERTing when
none exists, but there is no unique constraint backing that check ... Two
concurrent subscribe requests for the same address (double-click, retrying
client, or deliberate parallel posts — both endpoints are unauthenticated and
only per-IP rate limited) both observe no existing row and both insert,
minting two active subscriber rows with different unsubscribe_tokens.
Consequences: every incident broadcast is delivered twice to that
address/endpoint ..., and unsubscribing via the token in one copy ... leaves
the duplicate row active, so mail/webhook delivery continues after opt-out
until the victim finds and unsubscribes each token." Suggested fix direction:
"Add a UniqueConstraint on (org_id, channel, endpoint) ... and make both
subscribe handlers catch IntegrityError on insert/flush and fall back to the
already-subscribed response (re-reading the winner row), keeping the
sequential already_subscribed/reactivate semantics intact."

Every behavioural test here is derived from that issue text — not from the
fix — and fails at the merge base (c8200df), where the check-then-insert race
stacks a second row.

Reproducing a race on the SQLite-forced suite (tests/conftest.py pins
``sqlite+aiosqlite:///:memory:``, where a real second writer would serialise
behind the first) uses the seam-injection pattern the repo already settled on
for #82 (test_issue82_incident_open_race.py) and #78: a patched session
method that runs *after* the handler's SELECT and *before* its INSERT commits
a competitor row — exactly what a committed competitor looks like to a
lock-less re-check. :func:`_race_competitor_select` patches
``AsyncSession.scalar`` and fires once, on the first ``SELECT`` of a
``StatusSubscriber`` that comes back empty: the window between the two
statements. Every test asserts ``fired`` so "no duplicate" stays
distinguishable from "never raced", and the competitor row carries a pinned
``unsubscribe_token`` so a test can prove the *winner* survived rather than
merely that "a" row did.

Scope note (#98 landed inside the issue's drift window, so the two channels
are NOT symmetric here): a fresh *email* row starts pending with a
``confirm_token`` and worker fan-out filters ``is_active``, so concurrent
email subscribes no longer double-broadcast immediately — but the issue's
"incomplete unsubscribe" consequence still holds for them, because two pending
rows each carry a live confirm link and unsubscribing one leaves the other
confirmable. Webhook rows start active, so the duplicate-broadcast consequence
is fully un-mitigated there. Both channels violate the one-row-per-(org_id,
channel, endpoint) invariant and both are covered.
"""
import secrets

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1 import status_subscribers
from app.core.database import AsyncSessionLocal
from app.core.security import hash_confirmation_token, hash_unsubscribe_token
from app.models import Organization, StatusSubscriber, SubscriberNotification

LEGACY_SUBSCRIBE_URL = "/api/v1/status/test-org/subscribe"
LEGACY_UNSUBSCRIBE_URL = "/api/v1/status/test-org/unsubscribe"
CONFIRM_URL = "/api/v1/status/test-org/subscribe/confirm"
PUBLIC_SUBSCRIBE_URL = "/api/v1/public/status/test-org/subscribe"
PUBLIC_UNSUBSCRIBE_BASE = "/api/v1/public/status/test-org/unsubscribe"

WEBHOOK_ENDPOINT = "https://hooks.test.io/status"
#: A pinned token for the competitor row: the surviving row must carry it,
#: which proves the winner survived instead of the loser's fresh row.
WINNER_TOKEN = "winner-token-pinned-by-the-test"


# --- Helpers ---------------------------------------------------------------------
def _selects_status_subscriber(statement) -> bool:
    """True for an ORM ``select(StatusSubscriber)`` — the handler's dedup read."""
    return any(
        desc.get("entity") is StatusSubscriber
        for desc in getattr(statement, "column_descriptions", None) or []
    )


def _race_competitor_select(monkeypatch, rival: StatusSubscriber):
    """Commit *rival* in the SELECT→INSERT window of the next subscribe call.

    Returns the ``fired`` flag list so a test can tell "the race happened and
    produced one row" from "the race never happened".
    """
    fired = [False]
    real_scalar = AsyncSession.scalar

    async def racing_scalar(self, statement, *args, **kwargs):
        result = await real_scalar(self, statement, *args, **kwargs)
        if not fired[0] and result is None and _selects_status_subscriber(statement):
            fired[0] = True
            # The competitor's row is committed before the handler's INSERT is
            # ever flushed, so the handler faces a row it cannot see — exactly
            # the PostgreSQL READ COMMITTED outcome the issue describes.
            self.add(rival)
            await self.commit()
        return result

    monkeypatch.setattr(AsyncSession, "scalar", racing_scalar)
    return fired


def _blind_reread_find_subscriber(monkeypatch, rival: StatusSubscriber):
    """Fire the race, then make the loser's re-read blind to the winner.

    :func:`settle_race_loser` answers only a conflict it can explain: it
    re-reads the ``(org_id, channel, endpoint)`` row and settles against it.
    This makes that re-read return nothing, which is what a collision on some
    *other* unique column looks like — the only other unique columns on the
    table are 256-bit random tokens, so such a conflict is a genuine constraint
    failure rather than the subscriber race, and answering it with a success
    would tell the caller they are subscribed with no row to deliver to.
    """
    real_find = status_subscribers.find_subscriber
    calls = [0]

    async def blind_find(db, org_id, channel, endpoint):
        calls[0] += 1
        if calls[0] > 1:
            return None
        row = await real_find(db, org_id, channel, endpoint)
        if row is None:
            # The competitor commits in the SELECT→INSERT window, exactly as
            # :func:`_race_competitor_select` does — the handler cannot see it.
            db.add(rival)
            await db.commit()
        return row

    monkeypatch.setattr(status_subscribers, "find_subscriber", blind_find)
    return calls


def _broken_reread_select(monkeypatch, rival: StatusSubscriber):
    """Fire the race, then make the loser's re-read raise.

    Returns the read counter: 1 is the handler's dedup SELECT, 2 is the
    ``settle_race_loser`` re-read that this makes fail.
    """
    reads = [0]
    real_scalar = AsyncSession.scalar

    async def racing_scalar(self, statement, *args, **kwargs):
        result = await real_scalar(self, statement, *args, **kwargs)
        if _selects_status_subscriber(statement):
            reads[0] += 1
            if reads[0] == 1:
                self.add(rival)
                await self.commit()
            elif reads[0] == 2:
                raise OperationalError(
                    "SELECT", {}, Exception("simulated re-read failure")
                )
        return result

    monkeypatch.setattr(AsyncSession, "scalar", racing_scalar)
    return reads


async def _org_id(slug: str = "test-org") -> int:
    async with AsyncSessionLocal() as db:
        return await db.scalar(select(Organization.id).where(Organization.slug == slug))


async def _rows(endpoint: str) -> list[StatusSubscriber]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(StatusSubscriber)
                    .where(StatusSubscriber.endpoint == endpoint)
                    .order_by(StatusSubscriber.id)
                )
            ).all()
        )


async def _notifications(endpoint: str) -> list[SubscriberNotification]:
    async with AsyncSessionLocal() as db:
        return list(
            (
                await db.scalars(
                    select(SubscriberNotification)
                    .join(
                        StatusSubscriber,
                        SubscriberNotification.subscriber_id == StatusSubscriber.id,
                    )
                    .where(StatusSubscriber.endpoint == endpoint)
                    .order_by(SubscriberNotification.id)
                )
            ).all()
        )


def _rival(
    org_id: int,
    channel: str,
    endpoint: str,
    *,
    token: str = WINNER_TOKEN,
    **extra,
) -> StatusSubscriber:
    """A competitor row, exactly as a concurrent request would have inserted it.

    Callers pass *plaintext* tokens and they are hashed here, because that is
    what the handler does since #403 (``confirm_token``) and #418
    (``unsubscribe_token``): the row a concurrent writer leaves behind holds
    digests, never the tokens its links carry. ``token`` is the plaintext
    ``WINNER_TOKEN``; the stored value is its digest.
    """
    if extra.get("confirm_token"):
        extra["confirm_token"] = hash_confirmation_token(extra["confirm_token"])
    return StatusSubscriber(
        org_id=org_id,
        channel=channel,
        endpoint=endpoint,
        unsubscribe_token=hash_unsubscribe_token(token),
        **extra,
    )


async def _create_monitor(client) -> dict:
    resp = await client.post(
        "/api/v1/monitors",
        json={"name": "Website", "url": "https://example.com"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(client, monitor_id: int) -> dict:
    resp = await client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": "DB down", "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _race_webhook_subscribe(auth_client, monkeypatch, **rival_kwargs):
    """Run the issue's race against the public webhook subscribe endpoint and
    return ``(fired, response)``."""
    org_id = await _org_id()
    fired = _race_competitor_select(
        monkeypatch,
        _rival(org_id, "webhook", WEBHOOK_ENDPOINT, **rival_kwargs),
    )
    resp = await auth_client.post(
        PUBLIC_SUBSCRIBE_URL,
        json={"channel": "webhook", "endpoint": WEBHOOK_ENDPOINT},
    )
    assert fired[0], "race seam never fired"
    assert resp.status_code in (200, 201), resp.text
    return fired, resp


# --- The issue's reproduction: one row per (org, channel, endpoint) ----------------
async def test_concurrent_webhook_subscribe_keeps_one_row(auth_client, monkeypatch):
    """Issue: "both observe no existing row and both insert, minting two ...
    subscriber rows with different unsubscribe_tokens". A concurrent webhook
    subscribe for the same endpoint must leave exactly one row, active, with
    one opt-out token — and it must be the competitor's, so the loser's row is
    gone rather than merged.
    """
    _, resp = await _race_webhook_subscribe(auth_client, monkeypatch, is_active=True)

    rows = await _rows(WEBHOOK_ENDPOINT)
    assert len(rows) == 1, [r.unsubscribe_token for r in rows]
    assert rows[0].is_active is True
    # One row means one opt-out token — the issue's "different
    # unsubscribe_tokens" pair cannot exist.
    assert rows[0].unsubscribe_token == hash_unsubscribe_token(WINNER_TOKEN)


async def test_race_loser_reports_already_subscribed_for_active_winner(
    auth_client, monkeypatch
):
    """The loser's answer must be the sequential path's answer for the winner's
    state — "already_subscribed" — not a second fresh subscription. The issue's
    fix direction asks to "fall back to the already-subscribed response
    (re-reading the winner row), keeping the sequential ... semantics intact".
    """
    _, resp = await _race_webhook_subscribe(auth_client, monkeypatch, is_active=True)

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "already_subscribed"
    assert len(await _rows(WEBHOOK_ENDPOINT)) == 1


async def test_race_loser_reactivates_an_inactive_webhook_row(
    auth_client, monkeypatch
):
    """The sequential webhook path reactivates an inactive row (#98 scopes the
    confirmation requirement to email). A race loser must return the same answer
    for the same row state — not collapse it into a generic 200, and not stack a
    second row.
    """
    _, resp = await _race_webhook_subscribe(
        auth_client, monkeypatch, is_active=False
    )

    assert resp.json()["status"] == "subscribed"
    rows = await _rows(WEBHOOK_ENDPOINT)
    assert len(rows) == 1, [r.unsubscribe_token for r in rows]
    assert rows[0].is_active is True
    assert rows[0].unsubscribe_token == hash_unsubscribe_token(WINNER_TOKEN)


async def test_concurrent_email_subscribe_keeps_one_pending_row(
    auth_client, monkeypatch
):
    """Same invariant on the email channel through the public endpoint. Since
    #98 a fresh email row is pending, so the immediate harm is not a duplicate
    broadcast but two rows each holding a live confirm link — and an unsubscribe
    that only clears one of them ("incomplete unsubscribe").
    """
    org_id = await _org_id()
    endpoint = "raced@test.io"
    fired = _race_competitor_select(
        monkeypatch,
        _rival(
            org_id,
            "email",
            endpoint,
            is_active=False,
            confirm_token=secrets.token_urlsafe(32),
        ),
    )

    resp = await auth_client.post(
        PUBLIC_SUBSCRIBE_URL, json={"channel": "email", "endpoint": endpoint}
    )

    assert fired[0], "race seam never fired"
    assert resp.status_code in (200, 201), resp.text
    assert resp.json()["status"] == "confirmation_sent"
    rows = await _rows(endpoint)
    assert len(rows) == 1, [r.confirm_token for r in rows]
    assert rows[0].is_active is False
    # Exactly one live opt-in link can exist for the address.
    assert len({r.confirm_token for r in rows if r.confirm_token}) == 1


async def test_concurrent_legacy_email_subscribe_keeps_one_pending_row(
    auth_client, monkeypatch
):
    """The same race through the legacy ``POST /status/{slug}/subscribe``
    router, which the issue names as the second affected handler
    (status.py select-then-insert).
    """
    org_id = await _org_id()
    endpoint = "legacy-raced@test.io"
    fired = _race_competitor_select(
        monkeypatch,
        _rival(
            org_id,
            "email",
            endpoint,
            is_active=False,
            confirm_token=secrets.token_urlsafe(32),
        ),
    )

    resp = await auth_client.post(LEGACY_SUBSCRIBE_URL, json={"email": endpoint})

    assert fired[0], "race seam never fired"
    assert resp.status_code in (200, 201), resp.text
    assert resp.json()["status"] == "confirmation_sent"
    rows = await _rows(endpoint)
    assert len(rows) == 1, [r.confirm_token for r in rows]
    assert rows[0].is_active is False


# --- The issue's two stated consequences ------------------------------------------
async def test_raced_subscriber_is_broadcast_once(auth_client, monkeypatch):
    """"every incident broadcast is delivered twice to that address/endpoint" —
    worker fan-out queues one row per *subscriber row*, so a duplicate row is a
    duplicate delivery. After the race an incident must queue exactly one
    broadcast for the endpoint.
    """
    await _race_webhook_subscribe(auth_client, monkeypatch, is_active=True)

    monitor = await _create_monitor(auth_client)
    await _create_incident(auth_client, monitor["id"])

    rows = await _notifications(WEBHOOK_ENDPOINT)
    assert len(rows) == 1, f"broadcast queued {len(rows)} times"


async def test_one_unsubscribe_ends_delivery_after_the_race(
    auth_client, monkeypatch
):
    """"unsubscribing via the token in one copy ... leaves the duplicate row
    active, so mail/webhook delivery continues after opt-out". With one row per
    endpoint the survivor's token is the whole story: after the race, opting out
    through it must leave no active row, and a later incident must queue
    nothing.
    """
    await _race_webhook_subscribe(auth_client, monkeypatch, is_active=True)

    rows = await _rows(WEBHOOK_ENDPOINT)
    assert len(rows) == 1
    # #418: the row holds the digest; present the plaintext it was issued as.
    token = WINNER_TOKEN

    resp = await auth_client.post(f"{PUBLIC_UNSUBSCRIBE_BASE}/{token}")
    assert resp.status_code == 200, resp.text

    assert all(r.is_active is False for r in await _rows(WEBHOOK_ENDPOINT))

    monitor = await _create_monitor(auth_client)
    await _create_incident(auth_client, monitor["id"])
    assert await _notifications(WEBHOOK_ENDPOINT) == []


async def test_one_confirm_link_ends_delivery_after_the_race(
    auth_client, monkeypatch, emailed_confirm_token
):
    """The email half of "incomplete unsubscribe": a raced pending subscription
    must have exactly one confirmable row, so following the emailed link (or
    opting out) settles the whole subscription rather than leaving a second row
    confirmable behind it.
    """
    org_id = await _org_id()
    endpoint = "settle@test.io"
    fired = _race_competitor_select(
        monkeypatch,
        _rival(
            org_id,
            "email",
            endpoint,
            is_active=False,
            confirm_token=secrets.token_urlsafe(32),
        ),
    )
    resp = await auth_client.post(
        PUBLIC_SUBSCRIBE_URL, json={"channel": "email", "endpoint": endpoint}
    )
    assert fired[0], "race seam never fired"
    assert resp.status_code in (200, 201), resp.text

    rows = await _rows(endpoint)
    assert len(rows) == 1
    # The link the subscriber actually received (#403: the surviving row holds
    # only its digest, so the token has to come out of the mail).
    token = emailed_confirm_token(endpoint)
    assert token, "the surviving pending row must carry a live confirm link"
    assert rows[0].confirm_token != token

    resp = await auth_client.get(CONFIRM_URL, params={"token": token})
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "confirmed"

    rows = await _rows(endpoint)
    assert len(rows) == 1
    assert rows[0].is_active is True
    assert rows[0].confirm_token is None

    # Opting out through the same row's token settles it for good (#418:
    # present the plaintext; the row holds only its digest).
    resp = await auth_client.get(
        LEGACY_UNSUBSCRIBE_URL, params={"token": WINNER_TOKEN}
    )
    assert resp.status_code == 200, resp.text
    assert (await _rows(endpoint))[0].is_active is False


# --- The fallback's two limits: fail open, but never fake a subscription ------------
async def test_reread_failure_after_the_race_still_answers_accepted(
    auth_client, monkeypatch
):
    """The ``IntegrityError`` fallback FAILS OPEN when it cannot re-read.

    A duplicate-key error is positive evidence that a conflicting row exists,
    so "you are on the list" is far likelier true than false. On an alerting
    path a subscription silently discarded behind a 200 is the worse failure:
    the address never learns to retry, whereas a 500 does. So a broken re-read
    must not turn a lost race into a 500 — the caller still gets an accepted
    response, and the winner's row is still the only one.
    """
    org_id = await _org_id()
    reads = _broken_reread_select(monkeypatch, _rival(org_id, "webhook", WEBHOOK_ENDPOINT))

    resp = await auth_client.post(
        PUBLIC_SUBSCRIBE_URL,
        json={"channel": "webhook", "endpoint": WEBHOOK_ENDPOINT},
    )

    assert reads[0] == 2, "expected the dedup read plus the fallback's re-read"
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "subscribed"
    rows = await _rows(WEBHOOK_ENDPOINT)
    assert len(rows) == 1
    assert rows[0].unsubscribe_token == hash_unsubscribe_token(WINNER_TOKEN)


async def test_a_conflict_that_is_not_the_subscriber_race_is_not_swallowed(
    auth_client, monkeypatch
):
    """The fallback answers only the race it can explain.

    When the re-read finds no ``(org_id, channel, endpoint)`` row, the unique
    index that rejected the INSERT was something else — and the only other
    unique columns on the table are 256-bit random tokens, so this is a genuine
    constraint failure. Returning success here would tell the caller they are
    subscribed with no row to deliver to; the original ``IntegrityError`` is
    re-raised instead, so it stays visible and retryable.
    """
    org_id = await _org_id()
    calls = _blind_reread_find_subscriber(
        monkeypatch, _rival(org_id, "webhook", WEBHOOK_ENDPOINT)
    )

    with pytest.raises(IntegrityError):
        await auth_client.post(
            PUBLIC_SUBSCRIBE_URL,
            json={"channel": "webhook", "endpoint": WEBHOOK_ENDPOINT},
        )

    assert calls[0] >= 2, "expected the dedup read plus the fallback's re-read"
    assert len(await _rows(WEBHOOK_ENDPOINT)) == 1
