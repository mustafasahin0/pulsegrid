"""Async synthetic monitoring worker.

Run via `python -m app.worker`. Polls due monitors with httpx.AsyncClient,
persists CheckResults, auto-opens/resolves Incidents on failure/recovery and
fires HMAC-SHA256 signed webhooks on status transitions.
"""
import asyncio
import hashlib
import hmac
import json
import logging
import time
from datetime import datetime, timedelta, timezone
from typing import Any

import httpx
from sqlalchemy import select

from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import (
    CheckResult,
    Incident,
    IncidentUpdate,
    Monitor,
    WebhookEndpoint,
)

logger = logging.getLogger("pulsegrid.worker")

# Events emitted on check processing: (event_name, payload)
WorkerEvent = tuple[str, dict[str, Any]]


async def execute_check(client: httpx.AsyncClient, monitor: Monitor) -> CheckResult:
    """Perform one HTTP check against a monitor; never raises."""
    started = time.perf_counter()
    timeout = max(monitor.timeout_ms, 100) / 1000.0
    try:
        resp = await client.request(
            monitor.method, monitor.url, timeout=timeout, follow_redirects=True
        )
        latency_ms = int((time.perf_counter() - started) * 1000)
        status_ok = resp.status_code == monitor.expected_status
        error: str | None = None
        if not status_ok:
            error = f"Expected status {monitor.expected_status}, got {resp.status_code}"
        elif monitor.keyword and monitor.keyword not in resp.text:
            status_ok = False
            error = f"Keyword '{monitor.keyword}' not found in response body"
        return CheckResult(
            monitor_id=monitor.id,
            status="up" if status_ok else "down",
            latency_ms=latency_ms,
            status_code=resp.status_code,
            error_message=error,
            checked_at=datetime.now(timezone.utc),
        )
    except Exception as exc:  # noqa: BLE001 — worker must survive any target error
        latency_ms = int((time.perf_counter() - started) * 1000)
        return CheckResult(
            monitor_id=monitor.id,
            status="down",
            latency_ms=latency_ms,
            status_code=None,
            error_message=f"{type(exc).__name__}: {exc}",
            checked_at=datetime.now(timezone.utc),
        )


async def apply_check_result(
    db, monitor: Monitor, result: CheckResult
) -> list[WorkerEvent]:
    """Persist a check result, update monitor state, open/resolve incidents.

    Returns webhook events triggered by this check (status transitions and
    incident lifecycle changes).
    """
    previous_status = monitor.last_status
    events: list[WorkerEvent] = []

    monitor.last_status = result.status
    monitor.last_latency_ms = result.latency_ms
    monitor.last_checked_at = result.checked_at
    db.add(result)

    monitor_payload = {
        "id": monitor.id,
        "name": monitor.name,
        "url": monitor.url,
        "method": monitor.method,
    }

    if result.status == "down" and previous_status != "down":
        incident = Incident(
            org_id=monitor.org_id,
            monitor_id=monitor.id,
            title=f"{monitor.name} is down",
            severity="major",
            status="investigating",
            started_at=result.checked_at,
        )
        db.add(incident)
        await db.flush()
        db.add(
            IncidentUpdate(
                incident_id=incident.id,
                message=(
                    "Automated check detected DOWN: "
                    f"{result.error_message or 'unhealthy response'}"
                ),
                status="investigating",
            )
        )
        events.append(
            (
                "check.status_changed",
                {
                    "event": "check.status_changed",
                    "monitor": monitor_payload,
                    "previous_status": previous_status,
                    "status": "down",
                    "latency_ms": result.latency_ms,
                    "status_code": result.status_code,
                    "error": result.error_message,
                    "incident_id": incident.id,
                    "timestamp": result.checked_at.isoformat(),
                },
            )
        )
        events.append(
            (
                "incident.opened",
                {
                    "event": "incident.opened",
                    "incident": {
                        "id": incident.id,
                        "title": incident.title,
                        "severity": incident.severity,
                        "status": incident.status,
                        "monitor": monitor_payload,
                    },
                    "timestamp": result.checked_at.isoformat(),
                },
            )
        )

    elif result.status == "up" and previous_status == "down":
        open_incidents = (
            await db.scalars(
                select(Incident).where(
                    Incident.monitor_id == monitor.id,
                    Incident.status != "resolved",
                )
            )
        ).all()
        for incident in open_incidents:
            incident.status = "resolved"
            incident.resolved_at = result.checked_at
            db.add(
                IncidentUpdate(
                    incident_id=incident.id,
                    message="Monitor recovered; incident auto-resolved.",
                    status="resolved",
                )
            )
            events.append(
                (
                    "incident.resolved",
                    {
                        "event": "incident.resolved",
                        "incident": {
                            "id": incident.id,
                            "title": incident.title,
                            "severity": incident.severity,
                            "status": "resolved",
                            "monitor": monitor_payload,
                        },
                        "timestamp": result.checked_at.isoformat(),
                    },
                )
            )
        events.append(
            (
                "check.status_changed",
                {
                    "event": "check.status_changed",
                    "monitor": monitor_payload,
                    "previous_status": previous_status,
                    "status": "up",
                    "latency_ms": result.latency_ms,
                    "status_code": result.status_code,
                    "error": None,
                    "timestamp": result.checked_at.isoformat(),
                },
            )
        )

    return events


async def fire_webhook(
    db, org_id: int, event: str, payload: dict[str, Any]
) -> None:
    """Deliver an event to all active org webhooks with HMAC-SHA256 signature."""
    hooks = (
        await db.scalars(
            select(WebhookEndpoint).where(
                WebhookEndpoint.org_id == org_id,
                WebhookEndpoint.is_active.is_(True),
            )
        )
    ).all()
    if not hooks:
        return

    body = json.dumps(payload, separators=(",", ":"), default=str)
    async with httpx.AsyncClient(timeout=10) as client:
        for hook in hooks:
            signature = hmac.new(
                hook.secret.encode(), body.encode(), hashlib.sha256
            ).hexdigest()
            try:
                resp = await client.post(
                    hook.url,
                    content=body,
                    headers={
                        "Content-Type": "application/json",
                        "X-PulseGrid-Event": event,
                        "X-PulseGrid-Signature": f"sha256={signature}",
                    },
                )
                logger.info(
                    "webhook %s -> %s (%s)", hook.url, event, resp.status_code
                )
            except httpx.HTTPError as exc:
                logger.warning("webhook %s failed (%s): %s", hook.url, event, exc)


async def _process_monitor(
    client: httpx.AsyncClient, monitor_id: int, semaphore: asyncio.Semaphore
) -> None:
    async with semaphore:
        async with AsyncSessionLocal() as db:
            monitor = await db.get(Monitor, monitor_id)
            if monitor is None or not monitor.is_active:
                return
            result = await execute_check(client, monitor)
            events = await apply_check_result(db, monitor, result)
            await db.commit()
        for event_name, payload in events:
            async with AsyncSessionLocal() as db:
                await fire_webhook(db, monitor.org_id, event_name, payload)


async def run_cycle(client: httpx.AsyncClient, semaphore: asyncio.Semaphore) -> int:
    """One polling cycle: find due monitors and check them concurrently."""
    now = datetime.now(timezone.utc)
    async with AsyncSessionLocal() as db:
        monitors = (
            await db.scalars(select(Monitor).where(Monitor.is_active.is_(True)))
        ).all()
        due = [
            m
            for m in monitors
            if m.last_checked_at is None
            or m.last_checked_at <= now - timedelta(seconds=m.interval_seconds)
        ]
        due_ids = [m.id for m in due]

    if not due_ids:
        return 0

    logger.info("checking %d due monitor(s)", len(due_ids))
    await asyncio.gather(
        *(_process_monitor(client, mid, semaphore) for mid in due_ids),
        return_exceptions=True,
    )
    return len(due_ids)


async def worker_loop() -> None:
    logger.info(
        "PulseGrid worker started (concurrency=%d, interval=%ds)",
        settings.worker_concurrency,
        settings.check_interval_seconds,
    )
    semaphore = asyncio.Semaphore(settings.worker_concurrency)
    async with httpx.AsyncClient() as client:
        while True:
            try:
                await run_cycle(client, semaphore)
            except Exception:  # noqa: BLE001 — keep the loop alive
                logger.exception("worker cycle failed")
            await asyncio.sleep(settings.check_interval_seconds)


def main() -> None:
    logging.basicConfig(
        level=getattr(logging, settings.log_level.upper(), logging.INFO),
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    asyncio.run(worker_loop())


if __name__ == "__main__":
    main()