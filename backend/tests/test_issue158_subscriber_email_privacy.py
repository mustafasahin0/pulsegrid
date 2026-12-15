"""Issue #158: incident emails to public status subscribers must not disclose
the rest of the subscriber list to every recipient.

Issue scope (verbatim): "Public status-page subscribers are unauthenticated
internet users who subscribe an email address (or webhook URL) to receive
incident notifications. When an incident opens/resolves,
_notify_status_subscribers gathers every active email subscriber of the org
and dispatches a single SMTP message addressed to all of them, so every
recipient's mail client shows every other subscriber's email address in the
To: header. Subscribers never consented to disclosure to each other."

The fix mirrors the repo's own maintenance-notice path
(``_deliver_maintenance_notice``): one ``send_email_alert([email], ...)``
call per recipient. Two properties are pinned below —

* **no cross-recipient disclosure**: every captured message carries exactly
  one address, and no confirmed subscriber is dropped (the per-recipient
  loop must not lose delivery), while webhook subscribers stay out of the
  email path entirely;
* **stamping preserved**: the V6.3 sent/failed stamping of the queued
  broadcast-log rows still happens exactly as before (bulk, all-or-nothing
  per incident). Email rows are never retried by the V14.3 sweep — it
  filters ``channel == 'webhook'`` — so this stamp is audit-only and
  cannot suppress or duplicate a delivery either way.

The per-recipient loop also makes delivery *more* robust: previously one
unreachable mailbox poisoned the single batched send for everybody, now a
failure is isolated to that recipient. That improvement is pinned too.
"""
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import StatusSubscriber, SubscriberNotification
from tests.conftest import captured_confirmation_mails, confirm_token_in

SUBSCRIBE_URL = "/api/v1/public/status/test-org/subscribe"
CONFIRM_URL = "/api/v1/status/test-org/subscribe/confirm"

ALICE = "alice@test.io"
BOB = "bob@test.io"
HOOK = "https://hooks.test.io/p"


# --- Helpers ---------------------------------------------------------------------
async def _subscribe(client, endpoint, channel=None):
    body = {"endpoint": endpoint}
    if channel is not None:
        body["channel"] = channel
    return await client.post(SUBSCRIBE_URL, json=body)


async def _get_subscriber(endpoint: str):
    async with AsyncSessionLocal() as db:
        return await db.scalar(
            select(StatusSubscriber).where(StatusSubscriber.endpoint == endpoint)
        )


async def _confirm(client, endpoint: str, mails):
    """Follow the emailed double-opt-in link (#98) so an email row activates.

    ``mails`` is a ``captured_confirmation_mails()`` capture: since #403 the row
    holds only a digest of the token, so the only token worth presenting is the
    one that was mailed."""
    sub = await _get_subscriber(endpoint)
    assert sub is not None
    resp = await client.get(
        CONFIRM_URL, params={"token": confirm_token_in(mails, endpoint)}
    )
    assert resp.status_code == 200, resp.text
    return resp


async def _create_monitor(client, name="Website", url="https://example.com"):
    resp = await client.post("/api/v1/monitors", json={"name": name, "url": url})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(client, monitor_id, title="DB down"):
    resp = await client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _row_statuses() -> dict[str, str]:
    """{subscriber endpoint: broadcast-row status} for every row."""
    async with AsyncSessionLocal() as db:
        rows = (
            await db.execute(
                select(
                    SubscriberNotification.status, StatusSubscriber.endpoint
                ).join(
                    StatusSubscriber,
                    SubscriberNotification.subscriber_id == StatusSubscriber.id,
                )
            )
        ).all()
    return {endpoint: status for status, endpoint in rows}


async def _subscribe_two_emails_and_hook(client):
    with captured_confirmation_mails() as mails:
        await _subscribe(client, ALICE)
        await _confirm(client, ALICE, mails)
        await _subscribe(client, BOB)
        await _confirm(client, BOB, mails)
    await _subscribe(client, HOOK, channel="webhook")


# --- Regression --------------------------------------------------------------------
async def test_each_subscriber_gets_a_single_recipient_message(auth_client, monkeypatch):
    """Every incident email names exactly one subscriber (#158)."""
    sent: list[tuple[list[str], str]] = []

    async def fake_send(to_addrs, subject, body):
        sent.append((list(to_addrs), subject))
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)

    await _subscribe_two_emails_and_hook(auth_client)
    mon = await _create_monitor(auth_client)
    await _create_incident(auth_client, mon["id"])

    assert sent, "expected status-subscriber incident emails"
    for to_addrs, _subject in sent:
        assert len(to_addrs) == 1, (
            f"status-subscriber email disclosed {len(to_addrs)} addresses to "
            f"each other: {to_addrs}"
        )
    # Nobody was dropped by the per-recipient loop, and the webhook
    # subscriber never entered the email path.
    recipients = {addr for to_addrs, _ in sent for addr in to_addrs}
    assert {ALICE, BOB} <= recipients
    assert HOOK not in recipients
    # The incident text still reaches every recipient.
    assert any("OPENED" in subject and "DB down" in subject for _, subject in sent)
    # V6.3 stamping preserved: email rows sent, webhook row still queued.
    assert await _row_statuses() == {ALICE: "sent", BOB: "sent", HOOK: "queued"}


async def test_one_failing_recipient_does_not_suppress_the_others(
    auth_client, monkeypatch
):
    """A rejected mailbox is isolated; the bulk stamp stays all-or-nothing."""
    sent: list[list[str]] = []

    async def flaky_send(to_addrs, subject, body):
        sent.append(list(to_addrs))
        return list(to_addrs) != [BOB]  # BOB's mailbox rejects

    monkeypatch.setattr(worker, "send_email_alert", flaky_send)

    await _subscribe_two_emails_and_hook(auth_client)
    mon = await _create_monitor(auth_client)
    await _create_incident(auth_client, mon["id"])

    # ALICE is still delivered her own single-recipient message even though
    # BOB's send failed — the old batched call lost both.
    assert [ALICE] in sent
    assert [BOB] in sent
    for to_addrs in sent:
        assert len(to_addrs) == 1
    # Unchanged V6.3 semantics: one failed send stamps the incident's queued
    # email rows 'failed' (audit-only — the webhook sweep never retries them).
    assert await _row_statuses() == {ALICE: "failed", BOB: "failed", HOOK: "queued"}


async def test_resolve_also_goes_per_recipient(auth_client, monkeypatch):
    """Resolve events reuse the same loop — no batched To: there either."""
    sent: list[list[str]] = []

    async def fake_send(to_addrs, subject, body):
        sent.append(list(to_addrs))
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)

    await _subscribe_two_emails_and_hook(auth_client)
    mon = await _create_monitor(auth_client)
    inc = await _create_incident(auth_client, mon["id"])
    sent.clear()  # only the resolve event from here on

    resp = await auth_client.patch(
        f"/api/v1/incidents/{inc['id']}", json={"status": "resolved"}
    )
    assert resp.status_code == 200, resp.text

    assert sent, "expected a resolve notification per subscriber"
    for to_addrs in sent:
        assert len(to_addrs) == 1, f"resolve email leaked recipients: {to_addrs}"
    assert {ALICE, BOB} <= {addr for to_addrs in sent for addr in to_addrs}
