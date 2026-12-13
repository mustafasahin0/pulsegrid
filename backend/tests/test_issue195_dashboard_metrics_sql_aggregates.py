"""Issue #195 regression tests: dashboard stats and incident metrics are
bounded SQL aggregates, not full-history loads.

GET /dashboard/stats and GET /incidents/metrics used to materialise EVERY
Monitor and Incident row the org ever had — full ORM entities — and count
and average them in Python (len/sum over the lists, per-incident duration
math). Incidents are append-only history, so the per-request memory and DB
cost grew forever on two of the hottest authenticated endpoints.

The fix pushes the counting and averaging into SQL — grouped monitor
counts, an open-incident count predicate, AVG over per-dialect timestamp
deltas, and the SLA targets folded into the CASE predicates via COALESCE —
so each request receives at most a handful of aggregated rows. These tests
guard the invariant two ways:

- structural: every captured statement that reads the monitors/incidents
  tables must be an aggregate (fails on the pre-fix full-row loads);
- behavioral: the aggregates cover the FULL history and match an
  independent Python oracle on seeds well beyond any page size, across
  mixed monitor states, missing timestamps, an SLA policy override, and a
  second org (isolation, including the policy join's org scoping).
"""

import re
from datetime import UTC, datetime, timedelta

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import event, select

from app.core.database import AsyncSessionLocal, engine
from app.main import app
from app.models import Incident, Monitor, Organization, SlaPolicy
from app.schemas import (
    DEFAULT_ACK_TARGET_MINUTES,
    DEFAULT_RESOLVE_TARGET_MINUTES,
    SLA_SEVERITIES,
)

BASE = "/api/v1"

# Fixed base timestamps keep every seeded delta exact and deterministic.
BASE_TIME = datetime(2026, 12, 1, 12, 0, 0, tzinfo=UTC)


# --- SQL capture (same technique as the #194 alert-fatigue tests) ----------


@pytest.fixture
def captured_sql():
    """Record every statement the app engine executes during the test."""
    statements: list[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    event.listen(engine.sync_engine, "before_cursor_execute", _record)
    yield statements
    event.remove(engine.sync_engine, "before_cursor_execute", _record)


# ``from monitors`` / ``from incidents`` / ``join ...`` — statements that
# actually read the history tables. Schema DDL, first-use reflection
# PRAGMAs (``PRAGMA main.table_info("incidents")``) and seeding INSERTs do
# not match, so only real reads are judged.
_HISTORY_TABLE_RE = re.compile(r"\b(?:from|join)\s+(?:monitors|incidents)\b", re.I)
_AGGREGATE_RE = re.compile(r"\b(?:count|avg|sum)\s*\(", re.I)


def _assert_bounded_queries(statements: list[str], *, require_avg: bool) -> None:
    """Every history-table read must be an aggregate (issue #195)."""
    queries = [s for s in statements if _HISTORY_TABLE_RE.search(s)]
    assert queries, "no query touched the history tables — SQL capture is broken"
    for query in queries:
        assert _AGGREGATE_RE.search(query), (
            "history-table query is not an aggregate — the endpoint loaded "
            f"full rows (issue #195):\n{query}"
        )
    if require_avg:
        assert any("avg(" in query for query in queries), (
            "no AVG over incident timestamps — the averages are not in SQL"
        )


# --- Seed helpers -----------------------------------------------------------


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for isolation tests."""
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await ac.post(
        f"{BASE}/auth/register",
        json={
            "email": email,
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    ac.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    return ac


async def _org_id(name: str) -> int:
    async with AsyncSessionLocal() as db:
        return (
            await db.scalars(select(Organization.id).where(Organization.name == name))
        ).one()


# Every ``last_status`` / ``is_active`` combination the stats endpoint
# counts, including a never-checked monitor (NULL status).
_MONITOR_MIX = (
    (True, "up"),
    (True, "up"),
    (False, "up"),
    (True, "down"),
    (True, "degraded"),
    (True, "degraded"),
    (True, None),
    (False, "down"),
)


async def _seed_monitor_mix(org_id: int) -> int:
    """Seed ``_MONITOR_MIX`` for an org; returns the first monitor's id."""
    async with AsyncSessionLocal() as db:
        monitors = [
            Monitor(
                org_id=org_id,
                name=f"mix-{index}",
                url="https://example.com",
                is_active=is_active,
                last_status=last_status,
            )
            for index, (is_active, last_status) in enumerate(_MONITOR_MIX)
        ]
        db.add_all(monitors)
        await db.flush()
        first_id = monitors[0].id
        await db.commit()
    return first_id


def _minutes(base: datetime, minutes: int | None) -> datetime | None:
    return None if minutes is None else base + timedelta(minutes=minutes)


async def _seed_incidents(org_id: int, monitor_id: int, specs) -> None:
    """Seed incidents from ``(severity, status, acked_min, resolved_min,
    count)`` specs. All start at BASE_TIME so every delta stays exact."""
    async with AsyncSessionLocal() as db:
        incidents: list[Incident] = []
        for severity, status, acked_min, resolved_min, count in specs:
            for index in range(count):
                incidents.append(
                    Incident(
                        org_id=org_id,
                        monitor_id=monitor_id,
                        title=f"seed-{severity}-{status}-{index}",
                        severity=severity,
                        status=status,
                        started_at=BASE_TIME,
                        acknowledged_at=_minutes(BASE_TIME, acked_min),
                        resolved_at=_minutes(BASE_TIME, resolved_min),
                    )
                )
        db.add_all(incidents)
        await db.commit()


async def _seed_policies(org_id: int, policies: dict[str, tuple[int, int]]) -> None:
    """Seed SLA policies as ``{severity: (ack_target, resolve_target)}``."""
    async with AsyncSessionLocal() as db:
        db.add_all(
            SlaPolicy(
                org_id=org_id,
                severity=severity,
                ack_target_minutes=ack_target,
                resolve_target_minutes=resolve_target,
            )
            for severity, (ack_target, resolve_target) in policies.items()
        )
        await db.commit()


# --- Dashboard stats (#195, first endpoint) --------------------------------

# (status, acked_min, resolved_min, count) — 600 incidents total, well
# beyond the 200-incident list cap: the aggregates must cover ALL of it.
_DASHBOARD_INCIDENTS = (
    ("major", "resolved", 10, 60, 200),
    ("major", "monitoring", 30, None, 150),
    ("major", "resolved", None, 120, 100),
    ("major", "identified", None, None, 150),
)


def _expected_dashboard_stats() -> dict:
    """Independent oracle: the pre-fix counting semantics, in Python."""
    total = len(_MONITOR_MIX)
    active = sum(1 for is_active, _ in _MONITOR_MIX if is_active)
    up = sum(1 for _, status in _MONITOR_MIX if status == "up")
    down = sum(1 for _, status in _MONITOR_MIX if status == "down")
    degraded = sum(1 for _, status in _MONITOR_MIX if status == "degraded")

    open_incidents = 0
    mtta: list[float] = []
    mttr: list[float] = []
    for _severity, status, acked_min, resolved_min, count in _DASHBOARD_INCIDENTS:
        if status != "resolved":
            open_incidents += count
        if acked_min is not None:
            mtta.extend([acked_min * 60] * count)
        if resolved_min is not None:
            mttr.extend([resolved_min * 60] * count)
    return {
        "total_monitors": total,
        "active_monitors": active,
        "up_monitors": up,
        "down_monitors": down,
        "degraded_monitors": degraded,
        "open_incidents": open_incidents,
        "mtta_seconds": round(sum(mtta) / len(mtta), 1) if mtta else None,
        "mttr_seconds": round(sum(mttr) / len(mttr), 1) if mttr else None,
    }


async def test_dashboard_stats_queries_are_bounded_aggregates(
    auth_client, captured_sql
):
    """Structural guard for issue #195 — fails on the pre-fix code.

    The pre-fix endpoint selected every Monitor and Incident row as full
    ORM objects and counted/averaged them in Python; every read of those
    tables must now be an aggregate.
    """
    org_id = await _org_id("Test Org")
    monitor_id = await _seed_monitor_mix(org_id)
    await _seed_incidents(org_id, monitor_id, _DASHBOARD_INCIDENTS)

    resp = await auth_client.get(f"{BASE}/dashboard/stats")
    assert resp.status_code == 200, resp.text

    _assert_bounded_queries(captured_sql, require_avg=True)


async def test_dashboard_stats_matches_oracle_beyond_page_size(auth_client):
    """The aggregates cover the full 600-incident history and match the
    Python oracle exactly, including the NULL-status monitor bucket."""
    org_id = await _org_id("Test Org")
    monitor_id = await _seed_monitor_mix(org_id)
    await _seed_incidents(org_id, monitor_id, _DASHBOARD_INCIDENTS)

    resp = await auth_client.get(f"{BASE}/dashboard/stats")
    assert resp.status_code == 200, resp.text
    assert resp.json() == _expected_dashboard_stats()


async def test_dashboard_stats_org_isolation(auth_client):
    """A second org's monitors/incidents never leak into the first org's
    stats — the org_id filter survives the move into SQL."""
    org_id = await _org_id("Test Org")
    monitor_id = await _seed_monitor_mix(org_id)
    await _seed_incidents(org_id, monitor_id, _DASHBOARD_INCIDENTS)

    other = await _register_extra_client(
        "stats-isolation-195@test.io", "Stats Iso 195"
    )
    other_org_id = await _org_id("Stats Iso 195")
    other_monitor_id = await _seed_monitor_mix(other_org_id)
    await _seed_incidents(
        other_org_id, other_monitor_id, (("major", "resolved", 5, 10, 3),)
    )

    resp = await auth_client.get(f"{BASE}/dashboard/stats")
    assert resp.status_code == 200, resp.text
    assert resp.json() == _expected_dashboard_stats()

    other_resp = await other.get(f"{BASE}/dashboard/stats")
    assert other_resp.status_code == 200, other_resp.text
    other_body = other_resp.json()
    assert other_body["total_monitors"] == len(_MONITOR_MIX)
    assert other_body["open_incidents"] == 0  # the 3 seeded incidents are resolved
    assert other_body["mtta_seconds"] == 300.0  # 3 x 5 minutes
    assert other_body["mttr_seconds"] == 600.0  # 3 x 10 minutes


# --- Incident metrics (#195, second endpoint) -------------------------------

# Org A's SLA policy override: major gets tighter targets than the 15/120
# defaults, so the COALESCE(policy, default) path is exercised alongside
# the default path.
_METRICS_POLICIES = {"major": (5, 30)}

# (severity, status, acked_min, resolved_min, count) — 254 incidents
# across all three severities, well beyond the 200-incident list cap.
_METRICS_INCIDENTS = (
    ("critical", "resolved", 10, 60, 1),
    ("critical", "resolved", 30, 200, 1),
    ("critical", "monitoring", 5, None, 1),
    ("critical", "identified", None, 30, 1),
    ("critical", "resolved", 7, 50, 246),  # bulk beyond any page size
    ("major", "resolved", 3, 20, 1),
    ("major", "resolved", 10, 60, 1),
    ("major", "investigating", None, None, 1),
    ("minor", "resolved", 5, 10, 1),
)


def _rate(compliant: int, violations: int) -> float | None:
    total = compliant + violations
    return round(compliant / total * 100, 1) if total else None


def _expected_metrics(policies: dict[str, tuple[int, int]]) -> dict:
    """Independent oracle: the pre-fix metrics semantics, in Python."""
    ack_targets = {severity: targets[0] for severity, targets in policies.items()}
    resolve_targets = {severity: targets[1] for severity, targets in policies.items()}

    rows = [
        (severity, acked_min, resolved_min)
        for severity, _status, acked_min, resolved_min, count in _METRICS_INCIDENTS
        for _ in range(count)
    ]
    acked = [(severity, acked_min) for severity, acked_min, _ in rows if acked_min is not None]
    resolved = [
        (severity, resolved_min) for severity, _, resolved_min in rows if resolved_min is not None
    ]

    by_severity = []
    for severity in SLA_SEVERITIES:
        ack_target = ack_targets.get(severity, DEFAULT_ACK_TARGET_MINUTES)
        resolve_target = resolve_targets.get(
            severity, DEFAULT_RESOLVE_TARGET_MINUTES
        )
        bucket = [row for row in rows if row[0] == severity]
        ack_compliant = ack_violations = resolve_compliant = resolve_violations = 0
        for _row_severity, acked_min, resolved_min in bucket:
            if acked_min is not None:
                if acked_min <= ack_target:
                    ack_compliant += 1
                else:
                    ack_violations += 1
            if resolved_min is not None:
                if resolved_min <= resolve_target:
                    resolve_compliant += 1
                else:
                    resolve_violations += 1
        by_severity.append(
            {
                "severity": severity,
                "total_incidents": len(bucket),
                "ack_target_minutes": ack_target,
                "resolve_target_minutes": resolve_target,
                "ack_compliant": ack_compliant,
                "ack_violations": ack_violations,
                "ack_compliance_rate": _rate(ack_compliant, ack_violations),
                "resolve_compliant": resolve_compliant,
                "resolve_violations": resolve_violations,
                "resolve_compliance_rate": _rate(resolve_compliant, resolve_violations),
            }
        )

    return {
        "total_incidents": len(rows),
        "acknowledged_incidents": len(acked),
        "resolved_incidents": len(resolved),
        "mtta_minutes": round(sum(a for _, a in acked) / len(acked), 1)
        if acked
        else None,
        "mttr_minutes": round(sum(r for _, r in resolved) / len(resolved), 1)
        if resolved
        else None,
        "by_severity": by_severity,
    }


async def test_incident_metrics_queries_are_bounded_aggregates(
    auth_client, captured_sql
):
    """Structural guard for issue #195 on /incidents/metrics — fails on
    the pre-fix code, which loaded every Incident row and bucketed /
    averaged them in Python."""
    org_id = await _org_id("Test Org")
    monitor_id = await _seed_monitor_mix(org_id)
    await _seed_policies(org_id, _METRICS_POLICIES)
    await _seed_incidents(org_id, monitor_id, _METRICS_INCIDENTS)

    resp = await auth_client.get(f"{BASE}/incidents/metrics")
    assert resp.status_code == 200, resp.text

    _assert_bounded_queries(captured_sql, require_avg=True)


async def test_incident_metrics_matches_oracle_beyond_page_size(auth_client):
    """254 incidents across three severities (beyond the 200-incident
    list cap) with a policy override: the SQL aggregates match the Python
    oracle exactly — default and policy targets, None rates, and the
    unacked / unresolved incidents that count toward neither side."""
    org_id = await _org_id("Test Org")
    monitor_id = await _seed_monitor_mix(org_id)
    await _seed_policies(org_id, _METRICS_POLICIES)
    await _seed_incidents(org_id, monitor_id, _METRICS_INCIDENTS)

    resp = await auth_client.get(f"{BASE}/incidents/metrics")
    assert resp.status_code == 200, resp.text
    assert resp.json() == _expected_metrics(_METRICS_POLICIES)


async def test_incident_metrics_policy_join_is_org_scoped(auth_client):
    """A second org's SLA policy (1/1-minute targets) must not join into
    the first org's compliance counts — the join carries the org_id — and
    each org sees its own targets. The same 2-minute ack is a violation
    under the second org's policy but compliant under org A's 5-minute
    major target, so a leaked join would flip the counts."""
    org_id = await _org_id("Test Org")
    monitor_id = await _seed_monitor_mix(org_id)
    await _seed_policies(org_id, _METRICS_POLICIES)
    await _seed_incidents(org_id, monitor_id, _METRICS_INCIDENTS)

    other = await _register_extra_client(
        "metrics-isolation-195@test.io", "Metrics Iso 195"
    )
    other_org_id = await _org_id("Metrics Iso 195")
    other_monitor_id = await _seed_monitor_mix(other_org_id)
    await _seed_policies(other_org_id, {"major": (1, 1)})
    await _seed_incidents(
        other_org_id, other_monitor_id, (("major", "resolved", 2, 2, 2),)
    )

    resp = await auth_client.get(f"{BASE}/incidents/metrics")
    assert resp.status_code == 200, resp.text
    assert resp.json() == _expected_metrics(_METRICS_POLICIES)

    other_resp = await other.get(f"{BASE}/incidents/metrics")
    assert other_resp.status_code == 200, other_resp.text
    other_body = other_resp.json()
    assert other_body["total_incidents"] == 2
    major = next(s for s in other_body["by_severity"] if s["severity"] == "major")
    assert major["ack_target_minutes"] == 1
    assert major["ack_compliant"] == 0
    assert major["ack_violations"] == 2
    assert major["ack_compliance_rate"] == 0.0
    assert major["resolve_compliance_rate"] == 0.0
