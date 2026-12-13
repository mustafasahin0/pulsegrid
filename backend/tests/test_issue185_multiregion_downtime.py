"""Issue #185 regression tests: multi-region monitors must not multi-count
downtime in SLO, SLA-export, scheduled-report, scorecard and dashboard budgets.

The worker writes one ``CheckResult`` row per configured region per cycle and
every row of a cycle shares one ``checked_at`` stamp (V4.3 — see
``worker.run_monitor_checks`` and ``worker._consecutive_down_cycles``). The
reporting math used to price downtime per REGION ROW (``down_checks *
interval_seconds``), so a 3-region monitor down for one physical cycle burned
three intervals of error budget — budgets read exhausted ~3x too early while
``uptime_pct`` (a pooled ratio over checks) stayed correct.

Downtime is now counted per CYCLE: the distinct ``checked_at`` stamps that
carry a ``down`` row in the window, mirroring the worker's own cycle
convention. Each surface below is checked with a 3-region monitor and its
1-region equivalent seeded with the SAME cycle pattern: both must report the
same downtime minutes / remaining budget, equal to the hand-computed
``DOWN_CYCLES * INTERVAL / 60``. Pooled check counts and uptime percentages
are deliberately NOT equalised per region — they keep the historical pooled
ratio semantics (3x rows, identical ratio) and must not change.
"""
from datetime import UTC, datetime, timedelta

from app.core.database import AsyncSessionLocal
from app.models import CheckResult

REGIONS_3 = ["us-east", "eu-west", "ap-south"]
INTERVAL = 60  # seconds — one down cycle == 1.0 minute of downtime
DOWN_CYCLES = 2
UP_CYCLES = 3
# 99.9% target over a 30-day SLO window: budget 43.2 min, 2 cycles -> 41.2 left.
SLO_BUDGET_MINUTES = 43.2
SLO_REMAINING_MINUTES = 41.2
SLO_REMAINING_PCT = 95.37  # round(100 * 41.2 / 43.2, 2)
# 99.9% target over a 7-day scorecard week: budget 10.08 min, 2 min down.
WEEK_BUDGET_PCT = 80.16  # round(100 * (10.08 - 2) / 10.08, 2)
EXPECTED_DOWNTIME_MINUTES = 2.0  # DOWN_CYCLES * INTERVAL / 60


# --- Helpers ---------------------------------------------------------------------
async def _create_monitor(auth_client, name: str, *, regions: list[str], **overrides):
    payload = {
        "name": name,
        "url": "https://example.com",
        "interval_seconds": INTERVAL,
        "regions": regions,
    }
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_cycles(monitor_id: int, regions: list[str]) -> None:
    """Seed ``DOWN_CYCLES`` fully-down + ``UP_CYCLES`` fully-up cycles.

    Every region of a cycle shares one ``checked_at`` stamp — the worker's
    V4.3 convention — so the 3-region monitor produces 3x the rows of the
    1-region monitor for the SAME physical downtime. Naive UTC: SQLite
    strips tz on bind (same pattern as the other seeded-check helpers).
    """
    now = datetime.now(UTC).replace(tzinfo=None)
    rows = []
    for i in range(DOWN_CYCLES + UP_CYCLES):
        stamp = now - timedelta(minutes=5 * (i + 1))
        status = "down" if i < DOWN_CYCLES else "up"
        for region in regions:
            rows.append(
                CheckResult(
                    monitor_id=monitor_id,
                    status=status,
                    latency_ms=10,
                    status_code=500 if status == "down" else 200,
                    region=region,
                    checked_at=stamp,
                )
            )
    async with AsyncSessionLocal() as db:
        db.add_all(rows)
        await db.commit()


async def _create_slo(auth_client, monitor_id: int) -> None:
    resp = await auth_client.post(
        "/api/v1/slos",
        json={"name": "API SLO", "monitor_id": monitor_id, "target_pct": 99.9},
    )
    assert resp.status_code == 201, resp.text


async def _create_group(auth_client, name: str) -> dict:
    resp = await auth_client.post("/api/v1/monitor-groups", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_pair(auth_client, *, grouped: bool = False):
    """Create the 1-region and 3-region monitors + their SLOs, seed cycles."""
    single_kwargs: dict = {}
    multi_kwargs: dict = {}
    if grouped:
        g1 = await _create_group(auth_client, "Alpha")
        g2 = await _create_group(auth_client, "Beta")
        single_kwargs["group_id"] = g1["id"]
        multi_kwargs["group_id"] = g2["id"]
    single = await _create_monitor(
        auth_client, "Single region", regions=["us-east"], **single_kwargs
    )
    multi = await _create_monitor(
        auth_client, "Three regions", regions=REGIONS_3, **multi_kwargs
    )
    await _seed_cycles(single["id"], ["us-east"])
    await _seed_cycles(multi["id"], REGIONS_3)
    await _create_slo(auth_client, single["id"])
    await _create_slo(auth_client, multi["id"])
    return single, multi


# --- SLO error budget (backend/app/api/v1/slos.py) --------------------------------
async def test_slo_budget_counts_down_cycles_not_region_rows(auth_client):
    single, multi = await _seed_pair(auth_client)

    resp = await auth_client.get("/api/v1/slos")
    assert resp.status_code == 200, resp.text
    by_monitor = {s["monitor_id"]: s for s in resp.json()}
    s_single = by_monitor[single["id"]]
    s_multi = by_monitor[multi["id"]]

    # Hand-computed: 2 down cycles x 60s = 2.0 min of the 43.2 min budget —
    # the 3-region monitor must NOT burn 6.0 min (one per region row).
    assert s_single["error_budget_remaining_minutes"] == SLO_REMAINING_MINUTES
    assert s_multi["error_budget_remaining_minutes"] == SLO_REMAINING_MINUTES
    assert (
        s_multi["error_budget_remaining_pct"]
        == s_single["error_budget_remaining_pct"]
        == SLO_REMAINING_PCT
    )
    # Pooled uptime stays correct and identical (3x rows, same ratio), and
    # both monitors share the same burn-rate status.
    assert s_single["current_uptime_pct"] == s_multi["current_uptime_pct"] == 60.0
    assert s_single["status"] == s_multi["status"] == "warning"


# --- SLA export (backend/app/api/v1/reports.py) ------------------------------------
async def test_sla_export_downtime_counts_down_cycles(auth_client):
    single, multi = await _seed_pair(auth_client)

    resp = await auth_client.get(
        "/api/v1/reports/sla", params={"days": 30, "format": "json"}
    )
    assert resp.status_code == 200, resp.text
    rows = {r["monitor_id"]: r for r in resp.json()["monitors"]}

    assert rows[single["id"]]["downtime_minutes"] == EXPECTED_DOWNTIME_MINUTES
    assert rows[multi["id"]]["downtime_minutes"] == EXPECTED_DOWNTIME_MINUTES
    # Pooled check census and uptime ratio keep the historical semantics.
    assert rows[single["id"]]["total_checks"] == DOWN_CYCLES + UP_CYCLES
    assert rows[multi["id"]]["total_checks"] == 3 * (DOWN_CYCLES + UP_CYCLES)
    assert rows[single["id"]]["uptime_percent"] == rows[multi["id"]]["uptime_percent"]


# --- Scheduled uptime_summary report (backend/app/core/reports.py) -----------------
async def test_scheduled_uptime_report_downtime_counts_down_cycles(auth_client):
    single, multi = await _seed_pair(auth_client)

    resp = await auth_client.post(
        "/api/v1/scheduled-reports",
        json={
            "name": "Daily uptime",
            "cadence": "daily",
            "report_type": "uptime_summary",
            "recipients": [],
        },
    )
    assert resp.status_code == 201, resp.text
    report_id = resp.json()["id"]

    resp = await auth_client.post(f"/api/v1/scheduled-reports/{report_id}/run")
    assert resp.status_code == 200, resp.text
    digest = resp.json()["summary"]
    rows = {r["monitor_id"]: r for r in digest["monitors"]}

    assert rows[single["id"]]["downtime_minutes"] == EXPECTED_DOWNTIME_MINUTES
    assert rows[multi["id"]]["downtime_minutes"] == EXPECTED_DOWNTIME_MINUTES
    assert (
        digest["summary"]["total_downtime_minutes"]
        == round(2 * EXPECTED_DOWNTIME_MINUTES, 1)
    )


# --- Scorecard error budget (backend/app/api/v1/scorecards.py) ---------------------
async def test_scorecard_budget_counts_down_cycles(auth_client):
    single, multi = await _seed_pair(auth_client, grouped=True)

    resp = await auth_client.get("/api/v1/scorecards", params={"weeks": 1})
    assert resp.status_code == 200, resp.text
    cards = {c["name"]: c for c in resp.json()["scorecards"]}
    alpha = cards["Alpha"]["weeks"][-1]
    beta = cards["Beta"]["weeks"][-1]

    # 2 down cycles x 60s = 2.0 min of the 10.08 min weekly budget (99.9%).
    assert alpha["error_budget_remaining_pct"] == WEEK_BUDGET_PCT
    assert beta["error_budget_remaining_pct"] == WEEK_BUDGET_PCT
    # checks_down stays the pooled row census (unchanged semantics).
    assert alpha["checks_down"] == DOWN_CYCLES
    assert beta["checks_down"] == 3 * DOWN_CYCLES


# --- Dashboard SLO widget (backend/app/api/v1/dashboards.py) -----------------------
async def test_dashboard_slo_widget_budget_counts_down_cycles(auth_client):
    single, multi = await _seed_pair(auth_client)

    resp = await auth_client.post(
        "/api/v1/dashboards",
        json={"name": "Ops overview", "widgets": [{"type": "slo_summary"}]},
    )
    assert resp.status_code == 201, resp.text
    dashboard_id = resp.json()["id"]

    resp = await auth_client.get(f"/api/v1/dashboards/{dashboard_id}/data")
    assert resp.status_code == 200, resp.text
    widgets = resp.json()["widgets"]
    slo_widget = next(w for w in widgets if w["type"] == "slo_summary")
    by_name = {s["monitor_name"]: s for s in slo_widget["data"]["slos"]}

    assert (
        by_name["Single region"]["error_budget_remaining_pct"]
        == by_name["Three regions"]["error_budget_remaining_pct"]
        == SLO_REMAINING_PCT
    )
    assert (
        by_name["Single region"]["current_uptime_pct"]
        == by_name["Three regions"]["current_uptime_pct"]
        == 60.0
    )
