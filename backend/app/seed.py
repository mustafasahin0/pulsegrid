"""Demo tenant seed — runs at startup when the database is empty.

Creates organization 'acme-cloud' (plan: pro), user demo@pulsegrid.io /
demo1234, three monitors, ~8h of synthetic check history and one resolved
incident with timeline updates. Deterministic (fixed RNG seed).
"""
import logging
import random
from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select

from app.core.config import PRODUCTION_ENVIRONMENTS, settings
from app.core.database import AsyncSessionLocal
from app.core.security import hash_password
from app.models import (
    CheckResult,
    Incident,
    IncidentUpdate,
    Membership,
    Monitor,
    Organization,
    User,
)

logger = logging.getLogger("pulsegrid.seed")

DEMO_EMAIL = "demo@pulsegrid.io"
DEMO_PASSWORD = "demo1234"

CHECKS_PER_MONITOR = 96  # 8 hours at 5-minute resolution
STEP = timedelta(minutes=5)


def _demo_monitors() -> list[dict]:
    return [
        {
            "name": "Acme Website",
            "url": "https://acme.example.com",
            "method": "GET",
            "interval_seconds": 60,
            "timeout_ms": 10000,
            "expected_status": 200,
            "keyword": None,
            "base_latency": 120,
        },
        {
            "name": "Acme API Health",
            "url": "https://api.acme.example.com/healthz",
            "method": "GET",
            "interval_seconds": 30,
            "timeout_ms": 5000,
            "expected_status": 200,
            "keyword": "ok",
            "base_latency": 60,
        },
        {
            "name": "Acme Docs",
            "url": "https://docs.acme.example.com",
            "method": "GET",
            "interval_seconds": 300,
            "timeout_ms": 15000,
            "expected_status": 200,
            "keyword": None,
            "base_latency": 200,
        },
    ]


async def seed_demo_data() -> bool:
    """Seed the demo tenant if the database has no organizations.

    Returns True if seeding happened. Never seeds in production: the demo
    tenant is a known owner login (demo@pulsegrid.io / demo1234).
    """
    if settings.environment.strip().lower() in PRODUCTION_ENVIRONMENTS:
        logger.warning("demo seeding skipped in production")
        return False
    async with AsyncSessionLocal() as db:
        org_count = await db.scalar(
            select(func.count()).select_from(Organization)
        )
        if org_count:
            return False

        rng = random.Random(42)
        now = datetime.now(UTC).replace(microsecond=0)

        org = Organization(
            name="Acme Cloud",
            slug="acme-cloud",
            plan="pro",
            max_monitors=25,
        )
        db.add(org)

        user = User(
            email=DEMO_EMAIL,
            hashed_password=hash_password(DEMO_PASSWORD),
            full_name="Demo User",
        )
        db.add(user)
        await db.flush()

        db.add(Membership(user_id=user.id, org_id=org.id, role="owner"))

        # Monitor #2 (API Health) gets an outage window near the end of history
        outage = {1: (80, 89)}  # monitor index -> (start_step, end_step) inclusive

        for index, spec in enumerate(_demo_monitors()):
            monitor = Monitor(
                org_id=org.id,
                name=spec["name"],
                url=spec["url"],
                method=spec["method"],
                interval_seconds=spec["interval_seconds"],
                timeout_ms=spec["timeout_ms"],
                expected_status=spec["expected_status"],
                keyword=spec["keyword"],
                is_active=True,
            )
            db.add(monitor)
            await db.flush()

            in_outage = index in outage
            down_range = outage.get(index)
            last_status = "up"
            last_latency = spec["base_latency"]
            last_checked = now

            for step in range(CHECKS_PER_MONITOR):
                checked_at = now - STEP * (CHECKS_PER_MONITOR - 1 - step)
                is_down = bool(
                    down_range and down_range[0] <= step <= down_range[1]
                )
                if is_down:
                    last_status = "down"
                    result = CheckResult(
                        monitor_id=monitor.id,
                        status="down",
                        latency_ms=None,
                        status_code=503,
                        error_message="Expected status 200, got 503",
                        checked_at=checked_at,
                    )
                else:
                    last_status = "up"
                    last_latency = max(
                        20, int(rng.gauss(spec["base_latency"], 30))
                    )
                    result = CheckResult(
                        monitor_id=monitor.id,
                        status="up",
                        latency_ms=last_latency,
                        status_code=200,
                        error_message=None,
                        checked_at=checked_at,
                    )
                    last_checked = checked_at
                db.add(result)

            monitor.last_status = last_status
            monitor.last_latency_ms = last_latency
            monitor.last_checked_at = last_checked

            if in_outage:
                started_at = now - STEP * (CHECKS_PER_MONITOR - 1 - down_range[0])
                resolved_at = now - STEP * (
                    CHECKS_PER_MONITOR - 1 - down_range[1]
                ) + STEP
                incident = Incident(
                    org_id=org.id,
                    monitor_id=monitor.id,
                    title=f"{monitor.name} is down",
                    severity="major",
                    status="resolved",
                    started_at=started_at,
                    resolved_at=resolved_at,
                )
                db.add(incident)
                await db.flush()
                db.add_all(
                    [
                        IncidentUpdate(
                            incident_id=incident.id,
                            message="Automated check detected DOWN: expected "
                            "status 200, got 503",
                            status="investigating",
                        ),
                        IncidentUpdate(
                            incident_id=incident.id,
                            message="Root cause identified: upstream provider "
                            "incident. Engineers engaged.",
                            status="identified",
                        ),
                        IncidentUpdate(
                            incident_id=incident.id,
                            message="Provider recovered; watching for stable "
                            "checks before resolving.",
                            status="monitoring",
                        ),
                        IncidentUpdate(
                            incident_id=incident.id,
                            message="Monitor recovered; incident auto-resolved.",
                            status="resolved",
                        ),
                    ]
                )

        await db.commit()
        logger.info(
            "Seeded demo tenant 'acme-cloud' (login: %s / %s)",
            DEMO_EMAIL,
            DEMO_PASSWORD,
        )
        return True
