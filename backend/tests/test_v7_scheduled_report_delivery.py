"""Issue #126 regression tests: scheduled reports are actually delivered.

The bug: scheduled reports were never sent on cadence or to their recipients,
yet the manual run endpoint stamped ``last_sent_at`` as if they had been. The
fix delivers from both sides:

- the worker cadence sweep (``app.worker.run_due_reports``) emails every due
  active report to its recipients and stamps ``last_sent_at`` (and records a
  run) only when the digest actually reached them;
- the manual run endpoint (``POST /scheduled-reports/{id}/run``) emails the
  report's recipients and returns 502 — with no run and no stamp — when
  delivery fails.

The held-out test
(:func:`test_heldout_report_is_sent_on_cadence_to_recipients`) is derived from
the issue text and fails at the merge-base, where neither the cadence sweep nor
recipient delivery exists.
"""
from datetime import UTC, datetime, timedelta

from sqlalchemy import select

from app import worker
from app.api.v1 import scheduled_reports as scheduled_reports_api
from app.core.database import AsyncSessionLocal
from app.models import CheckResult, ReportRun, ScheduledReport


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str = "Website"):
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": name, "url": "https://example.com", "monitor_type": "http"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_report(
    auth_client,
    name: str = "Daily digest",
    cadence: str = "daily",
    report_type: str = "uptime_summary",
    recipients: list[str] | None = None,
):
    resp = await auth_client.post(
        "/api/v1/scheduled-reports",
        json={
            "name": name,
            "cadence": cadence,
            "report_type": report_type,
            "recipients": recipients if recipients is not None else [],
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_checks(
    monitor_id: int, *, up: int = 0, degraded: int = 0, down: int = 0, age_hours: float = 1.0
) -> None:
    """Check results inside a 1-day (daily) cadence window."""
    now = datetime.now(UTC).replace(tzinfo=None)
    rows = []
    i = 0
    for status, count in (("up", up), ("degraded", degraded), ("down", down)):
        for _ in range(count):
            rows.append(
                CheckResult(
                    monitor_id=monitor_id,
                    status=status,
                    latency_ms=10,
                    status_code=200 if status != "down" else 500,
                    checked_at=now - timedelta(minutes=age_hours * 60, seconds=i),
                )
            )
            i += 1
    async with AsyncSessionLocal() as db:
        db.add_all(rows)
        await db.commit()


async def _last_sent_at(report_id: int):
    """The report's ``last_sent_at`` as persisted (None until a real send)."""
    async with AsyncSessionLocal() as db:
        report = await db.get(ScheduledReport, report_id)
        return report.last_sent_at if report else "MISSING"


async def _run_count(report_id: int) -> int:
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(select(ReportRun).where(ReportRun.report_id == report_id))
        ).all()
    return len(rows)


async def _run_sweep(now: datetime | None = None) -> int:
    """One worker cadence sweep, in its own session like the real worker."""
    async with AsyncSessionLocal() as db:
        return await worker.run_due_reports(db, now=now)


def _recorder(result: bool = True):
    """A ``send_email_alert`` stand-in that records calls and returns *result*."""
    calls: list[dict] = []

    async def fake(to_addrs, subject, body):
        calls.append({"to": to_addrs, "subject": subject, "body": body})
        return result

    return calls, fake


# --- Held-out test (derived from the issue text) ---------------------------------
async def test_heldout_report_is_sent_on_cadence_to_recipients(auth_client, monkeypatch):
    """Issue #126: "Scheduled reports are never sent on cadence or to
    recipients, yet manual run stamps ``last_sent_at``."

    A due active report with recipients must actually be emailed on cadence by
    the worker, a run must be recorded, and ``last_sent_at`` must advance only
    because the digest reached them. At the merge-base neither the cadence
    sweep nor recipient delivery exists, so this fails there."""
    monitor = await _create_monitor(auth_client, "API")
    await _seed_checks(monitor["id"], up=5, down=1)
    report = await _create_report(
        auth_client,
        name="Exec daily",
        cadence="daily",
        recipients=["ceo@test.io", "cto@test.io"],
    )
    assert report["last_sent_at"] is None

    calls, fake = _recorder(True)
    monkeypatch.setattr(worker, "send_email_alert", fake)

    sent = await _run_sweep(datetime.now(UTC))

    # Delivered to the report's recipients on cadence…
    assert sent == 1
    assert len(calls) == 1
    assert calls[0]["to"] == ["ceo@test.io", "cto@test.io"]
    assert "Exec daily" in calls[0]["subject"]
    # …a run was recorded…
    assert await _run_count(report["id"]) == 1
    # …and last_sent_at advanced only because it actually reached them.
    assert await _last_sent_at(report["id"]) is not None


# --- Worker cadence sweep ---------------------------------------------------------
async def test_worker_sweep_is_idempotent_within_period(auth_client, monkeypatch):
    monitor = await _create_monitor(auth_client)
    await _seed_checks(monitor["id"], up=3)
    report = await _create_report(auth_client, recipients=["ops@test.io"])

    calls, fake = _recorder(True)
    monkeypatch.setattr(worker, "send_email_alert", fake)

    now = datetime.now(UTC)
    assert await _run_sweep(now) == 1
    # Same instant again: last_sent_at is now inside the period → not due.
    assert await _run_sweep(now) == 0
    assert len(calls) == 1
    assert await _run_count(report["id"]) == 1


async def test_worker_does_not_stamp_on_failed_send(auth_client, monkeypatch):
    """A failed delivery must not stamp ``last_sent_at`` or record a run —
    the report stays due so the next sweep retries it."""
    monitor = await _create_monitor(auth_client)
    await _seed_checks(monitor["id"], up=3)
    report = await _create_report(auth_client, recipients=["ops@test.io"])

    calls, fake = _recorder(False)  # delivery fails
    monkeypatch.setattr(worker, "send_email_alert", fake)

    assert await _run_sweep(datetime.now(UTC)) == 0
    assert len(calls) == 1  # it tried
    assert await _last_sent_at(report["id"]) is None  # no false stamp
    assert await _run_count(report["id"]) == 0  # no run recorded

    # Still due: a later sweep with a working sender delivers it.
    ok_calls, ok_fake = _recorder(True)
    monkeypatch.setattr(worker, "send_email_alert", ok_fake)
    assert await _run_sweep(datetime.now(UTC)) == 1
    assert len(ok_calls) == 1
    assert await _last_sent_at(report["id"]) is not None


async def test_worker_skips_inactive_report(auth_client, monkeypatch):
    monitor = await _create_monitor(auth_client)
    await _seed_checks(monitor["id"], up=3)
    report = await _create_report(auth_client, recipients=["ops@test.io"])
    resp = await auth_client.patch(
        f"/api/v1/scheduled-reports/{report['id']}", json={"is_active": False}
    )
    assert resp.status_code == 200, resp.text

    calls, fake = _recorder(True)
    monkeypatch.setattr(worker, "send_email_alert", fake)
    assert await _run_sweep(datetime.now(UTC)) == 0
    assert calls == []
    assert await _last_sent_at(report["id"]) is None


async def test_worker_records_run_when_no_recipients(auth_client, monkeypatch):
    """A report with no recipients has nobody to reach: the digest is still
    computed and stored for the dashboard's run history, and the run is
    recorded — but no email is attempted."""
    monitor = await _create_monitor(auth_client)
    await _seed_checks(monitor["id"], up=3)
    report = await _create_report(auth_client, recipients=[])

    calls, fake = _recorder(True)
    monkeypatch.setattr(worker, "send_email_alert", fake)
    assert await _run_sweep(datetime.now(UTC)) == 1
    assert calls == []  # nobody to email
    assert await _run_count(report["id"]) == 1  # digest stored
    assert await _last_sent_at(report["id"]) is not None


# --- Manual run endpoint delivery --------------------------------------------------
async def test_manual_run_emails_recipients(auth_client, monkeypatch):
    monitor = await _create_monitor(auth_client)
    await _seed_checks(monitor["id"], up=4)
    report = await _create_report(
        auth_client, recipients=["ops@test.io", "sec@test.io"]
    )

    calls, fake = _recorder(True)
    # The endpoint imported send_email_alert into its own namespace.
    monkeypatch.setattr(scheduled_reports_api, "send_email_alert", fake)

    resp = await auth_client.post(f"/api/v1/scheduled-reports/{report['id']}/run")
    assert resp.status_code == 200, resp.text
    assert len(calls) == 1
    assert calls[0]["to"] == ["ops@test.io", "sec@test.io"]
    assert await _run_count(report["id"]) == 1
    assert await _last_sent_at(report["id"]) is not None


async def test_manual_run_502_on_failed_send_leaves_no_stamp(auth_client, monkeypatch):
    """A manual run whose digest never reaches its recipients must not stamp
    ``last_sent_at`` or record a run — it returns 502 so the caller retries."""
    monitor = await _create_monitor(auth_client)
    await _seed_checks(monitor["id"], up=4)
    report = await _create_report(auth_client, recipients=["ops@test.io"])

    async def fake(to_addrs, subject, body):
        return False

    monkeypatch.setattr(scheduled_reports_api, "send_email_alert", fake)

    resp = await auth_client.post(f"/api/v1/scheduled-reports/{report['id']}/run")
    assert resp.status_code == 502, resp.text
    assert await _last_sent_at(report["id"]) is None
    assert await _run_count(report["id"]) == 0
