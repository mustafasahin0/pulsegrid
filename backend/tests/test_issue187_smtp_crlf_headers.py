"""Issue #187: CR/LF (and every other splitlines() boundary) in email
header values must not silently kill delivery.

The default ``email`` policy raises ``ValueError`` on a header value whose
``len(value.splitlines()) > 1`` — NOT just values containing CR or LF, as
the error message suggests (CPython issue 22233 admits it).
``str.splitlines()`` splits on ten characters: LF, CR, VT, FF, FS, GS, RS,
NEL (U+0085), LINE SEPARATOR (U+2028), PARAGRAPH SEPARATOR (U+2029). Every
subject builder embeds tenant-controlled text verbatim (monitor name ->
incident title, maintenance-window title, org name, report name), so one
such character used to make every email delivery for the affected incident
fail at header construction — before any SMTP traffic — retried to
dead-letter while Slack/webhook channels for the same incident kept
working. The loose email-channel config check (only ``@`` required) also
let CR/LF, whitespace, and commas into the ``To`` header at save time.

The fix sanitizes at the single SMTP boundary (``worker._send_smtp_email``
— every email path passes through it) with a character class covering the
full ``splitlines()`` boundary set, and rejects whitespace/comma/control
characters in email-channel recipients at save time
(``schemas.validate_alert_channel_config`` — whose whitespace class
already matches the three Unicode separators). These tests run the real
``_send_smtp_email`` against a fake ``smtplib.SMTP`` that captures the
constructed ``EmailMessage``, so they fail at the unfixed head (the
ValueError propagates out of ``_send_smtp_email``; the ledger row lands
``retry_scheduled`` instead of ``delivered``; the config validator
accepts the tainted recipients).
"""
import smtplib
import uuid
from datetime import UTC, datetime, timedelta

import pytest

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import (
    AlertChannel,
    MaintenanceNotice,
    MaintenanceWindow,
    StatusSubscriber,
)
from app.schemas import validate_alert_channel_config
from app.worker import deliver_alert_notification

TAINTED_SUBJECT = "DOWN: prod-api\nBcc: evil@attacker.test\nX-Injected: yes"

#: The ten codepoints ``str.splitlines()`` splits on — the set the email
#: policy actually refuses in header values (its check is
#: ``len(value.splitlines()) > 1``, not "contains CR or LF"). Spelled as
#: codepoints so this source stays plain ASCII; the set was verified by
#: an exhaustive scan over the whole Unicode range.
SPLITLINE_BOUNDARY_CODEPOINTS = [
    0x0A,  # LF
    0x0D,  # CR
    0x0B,  # VT
    0x0C,  # FF
    0x1C,  # FS
    0x1D,  # GS
    0x1E,  # RS
    0x85,  # NEL
    0x2028,  # LINE SEPARATOR
    0x2029,  # PARAGRAPH SEPARATOR
]


class _FakeSMTP:
    """Captures the EmailMessage handed to send_message; no network."""

    sent: list = []

    def __init__(self, host, port, timeout=None):
        self.host = host
        self.port = port
        self.timeout = timeout

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def send_message(self, msg):
        type(self).sent.append(msg)


@pytest.fixture
def fake_smtp(monkeypatch):
    _FakeSMTP.sent = []
    monkeypatch.setattr(worker.settings, "smtp_host", "smtp.test.io")
    monkeypatch.setattr(smtplib, "SMTP", _FakeSMTP)
    return _FakeSMTP


# --- Boundary: _send_smtp_email sanitizes header values ---------------------------


def test_subject_with_crlf_delivers_single_line(fake_smtp):
    # At the unfixed head this raises ValueError at the message["Subject"]
    # assignment (the email policy refuses CR/LF in header values) before
    # any SMTP traffic; the fix collapses control characters to spaces.
    assert (
        worker._send_smtp_email(["ops@example.com"], TAINTED_SUBJECT, "body")
        is True
    )
    msg = fake_smtp.sent[-1]
    subject = msg["Subject"]
    assert "\n" not in subject and "\r" not in subject
    assert subject == "DOWN: prod-api Bcc: evil@attacker.test X-Injected: yes"
    assert msg["To"] == "ops@example.com"
    # The injected values stayed inside the Subject value — no extra headers.
    assert msg.get("Bcc") is None
    assert msg.get("X-Injected") is None


def test_recipient_with_crlf_is_sanitized(fake_smtp):
    assert (
        worker._send_smtp_email(
            ["ops@example.com\r\nBcc: evil@attacker.test"], "S", "B"
        )
        is True
    )
    msg = fake_smtp.sent[-1]
    to = msg["To"]
    assert "\n" not in to and "\r" not in to
    # The legitimate address survives (no silent under-delivery); the
    # injected header text can no longer break out of the To value.
    assert to.startswith("ops@example.com")
    assert msg.get("Bcc") is None


def test_recipient_list_all_garbage_does_not_raise(fake_smtp):
    # A legacy row whose only recipient sanitizes to nothing must fail
    # loudly-but-safely (False, nothing sent) instead of raising inside
    # the email policy or sending an addressable-but-empty message.
    assert worker._send_smtp_email(["\r\n"], "S", "B") is False
    assert fake_smtp.sent == []


@pytest.mark.parametrize("cp", SPLITLINE_BOUNDARY_CODEPOINTS)
def test_subject_delivers_for_every_splitlines_boundary(fake_smtp, cp):
    # The email policy refuses ANY splitlines() boundary in a header value,
    # not just CR/LF — a sanitizer class limited to C0/DEL lets NEL
    # (U+0085), LINE SEPARATOR (U+2028) and PARAGRAPH SEPARATOR (U+2029)
    # through, and delivery dies at header construction exactly like the
    # CRLF case did (issue #187 review verdict).
    ch = chr(cp)
    tainted = f"DOWN: prod-api{ch}Bcc: evil@attacker.test"
    assert worker._send_smtp_email(["ops@example.com"], tainted, "body") is True
    msg = fake_smtp.sent[-1]
    subject = msg["Subject"]
    assert len(subject.splitlines()) == 1
    assert ch not in subject
    # The injected value stayed inside the Subject — no extra headers.
    assert msg.get("Bcc") is None


@pytest.mark.parametrize("cp", SPLITLINE_BOUNDARY_CODEPOINTS)
def test_recipient_sanitized_for_every_splitlines_boundary(fake_smtp, cp):
    # The boundary char sits inside the local part; removal must yield the
    # clean address (no silent under-delivery) and never break the To header.
    ch = chr(cp)
    assert worker._send_smtp_email([f"ops{ch}@example.com"], "S", "B") is True
    msg = fake_smtp.sent[-1]
    assert msg["To"] == "ops@example.com"
    assert len(msg["To"].splitlines()) == 1


# --- Dispatch level: a tainted incident title still delivers -----------------------


async def test_incident_title_crlf_still_delivers(auth_client, fake_smtp):
    # The subject the real incident-alert path builds from a monitor name /
    # incident title containing CR/LF (the title schemas impose only length
    # bounds, so a WriterRole member can store one).
    payload = {
        "event": "incident.opened",
        "incident": {
            "id": 7,
            "title": "prod-api\nBcc: evil@attacker.test",
            "severity": "critical",
            "status": "investigating",
            "monitor": {"id": 3, "name": "prod-api\nx"},
        },
    }
    subject, body = worker._alert_subject_and_body("incident.opened", payload)
    assert "\n" in subject  # the tainted source reaches the subject verbatim

    create = await auth_client.post(
        "/api/v1/alert-channels",
        json={"type": "email", "config": {"emails": ["oncall@test.io"]}},
    )
    assert create.status_code == 201, create.text
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, create.json()["id"])
        delivery = await deliver_alert_notification(
            db,
            row,
            "incident.opened",
            {"subject": subject, "body": body},
            incident_id=7,
        )
    # At the unfixed head: ValueError -> send_email_alert False ->
    # retry_scheduled (retried to dead, email never sent). With the fix:
    # delivered with a sanitized single-line subject.
    assert delivery is not None
    assert delivery.status == "delivered"
    msg = fake_smtp.sent[-1]
    sent_subject = msg["Subject"]
    assert "\n" not in sent_subject and "\r" not in sent_subject
    assert sent_subject == (
        "[PulseGrid] Incident OPENED: prod-api Bcc: evil@attacker.test (critical)"
    )


async def test_incident_title_unicode_separator_still_delivers(auth_client, fake_smtp):
    # Same dispatch path as the CRLF incident test, but with LINE
    # SEPARATOR (U+2028): a splitlines() boundary that is NOT a C0
    # control, so a C0/DEL-only sanitizer class lets it through and the
    # delivery dies at header construction exactly like the CRLF case did.
    sep = chr(0x2028)
    payload = {
        "event": "incident.opened",
        "incident": {
            "id": 7,
            "title": f"prod-api{sep}Bcc: evil@attacker.test",
            "severity": "critical",
            "status": "investigating",
            "monitor": {"id": 3, "name": f"prod-api{sep}x"},
        },
    }
    subject, body = worker._alert_subject_and_body("incident.opened", payload)
    assert len(subject.splitlines()) > 1  # tainted source reaches the subject

    create = await auth_client.post(
        "/api/v1/alert-channels",
        json={"type": "email", "config": {"emails": ["oncall@test.io"]}},
    )
    assert create.status_code == 201, create.text
    async with AsyncSessionLocal() as db:
        row = await db.get(AlertChannel, create.json()["id"])
        delivery = await deliver_alert_notification(
            db,
            row,
            "incident.opened",
            {"subject": subject, "body": body},
            incident_id=7,
        )
    # At the unfixed head: ValueError -> send_email_alert False ->
    # retry_scheduled (retried to dead, email never sent).
    assert delivery is not None
    assert delivery.status == "delivered"
    sent_subject = fake_smtp.sent[-1]["Subject"]
    assert len(sent_subject.splitlines()) == 1
    assert sent_subject == (
        "[PulseGrid] Incident OPENED: prod-api Bcc: evil@attacker.test (critical)"
    )


# --- Dispatch level: a non-incident.opened entry point (maintenance notice) -------


@pytest.mark.parametrize("cp", [0x85, 0x2028, 0x2029])
async def test_maintenance_notice_splitlines_boundary_still_delivers(
    auth_client, fake_smtp, cp
):
    # The maintenance-window title is tenant-controlled with NO save-time
    # header validation at all, and _deliver_maintenance_notice embeds it
    # verbatim into the subject — the review verdict's required coverage
    # through an entry point other than incident.opened.
    ch = chr(cp)
    title = f"Patch Tuesday{ch}Reschedule"
    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        window = MaintenanceWindow(
            org_id=1,
            title=title,
            starts_at=now + timedelta(hours=1),
            ends_at=now + timedelta(hours=3),
            recurrence="none",
            notify_subscribers=True,
        )
        db.add(window)
        db.add(
            StatusSubscriber(
                org_id=1,
                channel="email",
                endpoint="oncall@test.io",
                unsubscribe_token=uuid.uuid4().hex,
                is_active=True,
            )
        )
        await db.commit()
        notice = MaintenanceNotice(
            org_id=1, window_id=window.id, kind="started", scheduled_for=now
        )
        db.add(notice)
        await db.commit()
        status, error = await worker._deliver_maintenance_notice(db, notice)
    # At the unfixed head: ValueError inside send_email_alert -> False ->
    # ("failed", ...), email never sent. With the fix: sent, single line.
    assert status == "sent", error
    sent_subject = fake_smtp.sent[-1]["Subject"]
    assert len(sent_subject.splitlines()) == 1
    assert sent_subject == (
        "[PulseGrid] Scheduled maintenance: Patch Tuesday Reschedule"
    )


# --- Save time: channel config recipients reject CR/LF/whitespace/commas -----------


@pytest.mark.parametrize(
    "bad",
    [
        ["ops@example.com\nBcc: evil@attacker.test"],  # LF injection
        ["ops@example.com\r\nBcc: evil@attacker.test"],  # CRLF injection
        ["ops@example.com, other@evil.test"],  # comma — extra recipient
        ["ops@example.com extra"],  # embedded whitespace
        ["ops@example.com\t"],  # trailing tab
        ["ops@example.com\x00"],  # NUL control character
        # The three splitlines() boundaries outside C0 — the save-time
        # validator's whitespace class must reject them too, keeping it
        # co-extensive with the widened boundary sanitizer (review verdict).
        ["ops@example.com" + chr(0x85)],  # NEL
        ["ops@example.com" + chr(0x2028)],  # LINE SEPARATOR
        ["ops@example.com" + chr(0x2029)],  # PARAGRAPH SEPARATOR
    ],
)
def test_channel_config_rejects_bad_recipients(bad):
    with pytest.raises(ValueError):
        validate_alert_channel_config("email", {"emails": bad})


def test_channel_config_still_accepts_clean_recipients():
    cfg = {"emails": ["oncall@test.io", "sre2@test.io"]}
    assert validate_alert_channel_config("email", cfg) is cfg


async def test_api_create_rejects_crlf_recipient(auth_client):
    resp = await auth_client.post(
        "/api/v1/alert-channels",
        json={
            "type": "email",
            "config": {"emails": ["ops@example.com\nBcc: evil@attacker.test"]},
        },
    )
    assert resp.status_code == 422, resp.text


async def test_api_patch_rejects_comma_recipient(auth_client):
    create = await auth_client.post(
        "/api/v1/alert-channels",
        json={"type": "email", "config": {"emails": ["oncall@test.io"]}},
    )
    assert create.status_code == 201, create.text
    resp = await auth_client.patch(
        f"/api/v1/alert-channels/{create.json()['id']}",
        json={"config": {"emails": ["ops@example.com, other@evil.test"]}},
    )
    assert resp.status_code == 422, resp.text
