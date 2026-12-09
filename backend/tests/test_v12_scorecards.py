"""V12.3: weekly reliability scorecards.

Covers the pure scoring math (grade boundaries, component curves,
weight renormalization), the API contract (weeks=1 scoring math with
hand-computed expectations, SLO error-budget component, trend delta,
no-data weeks, V12.2 suppressed-incident exclusion, CSV export shape,
empty org, org isolation, members can read, Ungrouped row, empty-group
exclusion) and the 1-26 weeks bound (422 outside it).

Checks and incidents are inserted directly via ``AsyncSessionLocal`` so
their timestamps are deterministic relative to the module-level ``NOW``;
the report buckets are anchored at request time, which only differs by
milliseconds, far inside every bucket margin used here.
"""
from datetime import UTC, datetime, timedelta

from httpx import ASGITransport, AsyncClient

from app.api.v1.scorecards import (
    grade_for_score,
    incident_component,
    mttr_component,
    weighted_score,
)
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import CheckResult, Incident, Monitor, Organization

NOW = datetime.now(UTC)


# --- Helpers ---------------------------------------------------------------------


async def _bump_monitor_limit(auth_client, count: int = 20) -> None:
    """Raise the org's monitor quota (free plan caps at 3).

    Direct DB write (#61): quota is no longer tenant-writable via
    PATCH /orgs/current, so tests raise it the way billing would.
    """
    org_id = (await auth_client.get("/api/v1/orgs/current")).json()["id"]
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        org.max_monitors = count
        await db.commit()


async def _create_group(auth_client, name: str) -> dict:
    resp = await auth_client.post("/api/v1/monitor-groups", json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name, "url": f"https://{name.lower()}.test.io/health"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _add_checks(monitor_id: int, days_ago: int, up: int = 0, down: int = 0) -> None:
    """Insert `up`/`down` checks spread over the minute before `days_ago`."""
    base = NOW - timedelta(days=days_ago)
    async with AsyncSessionLocal() as session:
        for i in range(up):
            session.add(
                CheckResult(
                    monitor_id=monitor_id,
                    status="up",
                    checked_at=base - timedelta(minutes=i),
                )
            )
        for i in range(down):
            session.add(
                CheckResult(
                    monitor_id=monitor_id,
                    status="down",
                    checked_at=base - timedelta(minutes=i),
                )
            )
        await session.commit()


async def _add_incident(
    monitor_id: int,
    *,
    started_minutes_ago: int,
    resolved_minutes_ago: int | None = None,
    suppressed: bool | None = None,
) -> None:
    """Direct incident insert with deterministic timestamps."""
    async with AsyncSessionLocal() as session:
        monitor = await session.get(Monitor, monitor_id)
        session.add(
            Incident(
                org_id=monitor.org_id,
                monitor_id=monitor_id,
                title="Scorecard test incident",
                status="resolved" if resolved_minutes_ago is not None else "investigating",
                started_at=NOW - timedelta(minutes=started_minutes_ago),
                resolved_at=(
                    NOW - timedelta(minutes=resolved_minutes_ago)
                    if resolved_minutes_ago is not None
                    else None
                ),
                suppressed_by_dependency=suppressed,
            )
        )
        await session.commit()


async def _get_scorecards(client, weeks: int = 8):
    resp = await client.get(f"/api/v1/scorecards?weeks={weeks}")
    assert resp.status_code == 200, resp.text
    return resp.json()


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    """A second authenticated client (different user/org) for isolation tests."""
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await ac.post(
        "/api/v1/auth/register",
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


async def _make_teammate(auth_client, email: str, name: str, role: str) -> AsyncClient:
    """Invite + accept as the given role; returns the client."""
    resp = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": role}
    )
    assert resp.status_code == 201, resp.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={"token": resp.json()["token"], "password": "teammatepass1", "name": name},
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


# --- Pure scoring math -------------------------------------------------------------


def test_grade_boundaries():
    """A >= 90, B >= 80, C >= 70, D >= 60, else F — evaluated on the score."""
    assert grade_for_score(100) == "A"
    assert grade_for_score(90) == "A"
    assert grade_for_score(89.9) == "B"
    assert grade_for_score(80) == "B"
    assert grade_for_score(79.9) == "C"
    assert grade_for_score(70) == "C"
    assert grade_for_score(69.9) == "D"
    assert grade_for_score(60) == "D"
    assert grade_for_score(59.9) == "F"
    assert grade_for_score(0) == "F"


def test_component_curves():
    """MTTR decays 100 -> 0 over 240 min; incidents cost 25 points each."""
    assert mttr_component(0) == 100.0
    assert mttr_component(120) == 50.0
    assert mttr_component(240) == 0.0
    assert mttr_component(600) == 0.0  # floored, never negative

    assert incident_component(0) == 100.0
    assert incident_component(2) == 50.0
    assert incident_component(4) == 0.0
    assert incident_component(9) == 0.0  # floored


def test_weighted_score_renormalizes_and_handles_none():
    """None components are dropped; remaining weights renormalize."""
    assert weighted_score({"uptime": None, "error_budget": None, "mttr": None,
                           "incident_count": None}) is None
    # Only uptime + incident volume observed: (40*90 + 15*75) / 55 = 85.9
    assert weighted_score({"uptime": 90.0, "error_budget": None, "mttr": None,
                           "incident_count": 75.0}) == 85.9
    # Everything observed and perfect: 100.0
    assert weighted_score({"uptime": 100.0, "error_budget": 100.0, "mttr": 100.0,
                           "incident_count": 100.0}) == 100.0


# --- API: scoring math ---------------------------------------------------------------


async def test_scoring_math(auth_client):
    """90% uptime + one resolved incident (MTTR 30m) + one started incident.

    uptime 90.0, mttr component 87.5 (30/240), incident component 75 (one
    started). Score = (40*90 + 20*87.5 + 15*75) / 75 = 86.3 -> grade B.
    """
    group = await _create_group(auth_client, "Core")
    monitor = await _create_monitor(auth_client, "API", group_id=group["id"],
                                    interval_seconds=60)
    await _add_checks(monitor["id"], days_ago=1, up=90, down=10)
    # Started 60m ago, resolved 30m ago -> counts as started AND resolved.
    await _add_incident(monitor["id"], started_minutes_ago=60, resolved_minutes_ago=30)

    report = await _get_scorecards(auth_client, weeks=1)
    assert report["weeks"] == 1
    assert len(report["scorecards"]) == 1
    card = report["scorecards"][0]
    assert card["group_id"] == group["id"]
    assert card["name"] == "Core"
    assert card["monitor_count"] == 1
    assert len(card["weeks"]) == 1
    week = card["weeks"][0]
    assert week["uptime_pct"] == 90.0
    assert week["checks_total"] == 100
    assert week["checks_down"] == 10
    assert week["incident_count"] == 1
    assert week["mttr_minutes"] == 30.0
    assert week["error_budget_remaining_pct"] is None  # no SLO
    assert week["score"] == 86.3
    assert week["grade"] == "B"
    assert card["current_score"] == 86.3
    assert card["current_grade"] == "B"
    assert card["trend_delta"] is None  # weeks=1 -> no previous week


async def test_error_budget_component(auth_client):
    """SLO 99.0%, 98 up / 2 down @ 60s interval: 2 min downtime of a 100.8
    min weekly budget -> 98.02% remaining; uptime 98.0; score
    (40*98 + 25*98.02 + 15*100) / 80 = 98.4 -> grade A."""
    group = await _create_group(auth_client, "Budgeted")
    monitor = await _create_monitor(auth_client, "Web", group_id=group["id"],
                                    interval_seconds=60)
    resp = await auth_client.post(
        "/api/v1/slos",
        json={"name": "99.0", "monitor_id": monitor["id"], "target_pct": 99.0},
    )
    assert resp.status_code in (200, 201), resp.text
    await _add_checks(monitor["id"], days_ago=1, up=98, down=2)

    report = await _get_scorecards(auth_client, weeks=1)
    week = report["scorecards"][0]["weeks"][0]
    assert week["uptime_pct"] == 98.0
    assert week["error_budget_remaining_pct"] == 98.02
    assert week["score"] == 98.4
    assert week["grade"] == "A"


async def test_trend_delta_vs_previous_week(auth_client):
    """Previous week all-up (score 100.0), current week 50/50 (score 63.6)
    -> trend_delta -36.4."""
    group = await _create_group(auth_client, "Trendy")
    monitor = await _create_monitor(auth_client, "Svc", group_id=group["id"])
    await _add_checks(monitor["id"], days_ago=8, up=100)  # previous bucket
    await _add_checks(monitor["id"], days_ago=1, up=25, down=25)  # current

    report = await _get_scorecards(auth_client, weeks=2)
    card = report["scorecards"][0]
    assert len(card["weeks"]) == 2
    assert card["weeks"][0]["score"] == 100.0
    assert card["weeks"][1]["score"] == 63.6
    assert card["current_score"] == 63.6
    assert card["trend_delta"] == -36.4


async def test_no_data_week(auth_client):
    """A week with no checks and no incidents scores None but still appears
    in the weeks array (so sparklines show the gap)."""
    group = await _create_group(auth_client, "Quiet")
    monitor = await _create_monitor(auth_client, "Api", group_id=group["id"])
    await _add_checks(monitor["id"], days_ago=1, up=100)  # only current bucket

    report = await _get_scorecards(auth_client, weeks=3)
    card = report["scorecards"][0]
    assert len(card["weeks"]) == 3
    for week in card["weeks"][:2]:
        assert week["score"] is None
        assert week["grade"] is None
        assert week["uptime_pct"] is None
        assert week["checks_total"] == 0
        assert week["incident_count"] == 0
    assert card["weeks"][2]["score"] == 100.0
    assert card["trend_delta"] is None  # previous week has no data


async def test_suppressed_incidents_excluded(auth_client):
    """V12.2 collateral (suppressed) incidents never count against the
    downstream service. 100% uptime + 2 suppressed resolved incidents +
    1 normal resolved (MTTR 60m): score = (40*100 + 20*75 + 15*75) / 75
    = 88.3 -> grade B (not penalized for the two suppressed ones)."""
    group = await _create_group(auth_client, "Downstream")
    monitor = await _create_monitor(auth_client, "Edge", group_id=group["id"])
    await _add_checks(monitor["id"], days_ago=1, up=100)
    await _add_incident(monitor["id"], started_minutes_ago=120,
                        resolved_minutes_ago=90, suppressed=True)
    await _add_incident(monitor["id"], started_minutes_ago=240,
                        resolved_minutes_ago=180, suppressed=True)
    await _add_incident(monitor["id"], started_minutes_ago=90,
                        resolved_minutes_ago=30)  # normal, MTTR 60m

    report = await _get_scorecards(auth_client, weeks=1)
    week = report["scorecards"][0]["weeks"][0]
    assert week["incident_count"] == 1  # suppressed ones excluded
    assert week["mttr_minutes"] == 60.0
    assert week["score"] == 88.3
    assert week["grade"] == "B"


# --- API: report shape, export, isolation ------------------------------------------


async def test_csv_export(auth_client):
    group = await _create_group(auth_client, "Exports")
    monitor = await _create_monitor(auth_client, "Csv", group_id=group["id"])
    await _add_checks(monitor["id"], days_ago=8, up=10)  # previous bucket
    await _add_checks(monitor["id"], days_ago=1, up=10, down=1)

    org_resp = await auth_client.get("/api/v1/orgs/current")
    assert org_resp.status_code == 200, org_resp.text
    slug = org_resp.json()["slug"]

    resp = await auth_client.get("/api/v1/scorecards/export.csv?weeks=2")
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    assert f"scorecards-{slug}-2w.csv" in resp.headers["content-disposition"]

    lines = resp.text.splitlines()
    assert lines[0] == f"scorecards_report,{org_resp.json()['name']}"
    assert "weeks,2" in lines
    assert "weight_uptime,40" in lines
    assert "weight_error_budget,25" in lines
    assert "weight_mttr,20" in lines
    assert "weight_incident_count,15" in lines
    header_idx = next(i for i, line in enumerate(lines) if line.startswith("group_id,"))
    header = lines[header_idx].split(",")
    assert header[0] == "group_id"
    assert "trend_delta" in header
    data_rows = [line for line in lines[header_idx + 1:] if line.strip()]
    # 1 scorecard x 2 week buckets (oldest -> newest)
    assert len(data_rows) == 2
    older, current = (row.split(",") for row in data_rows)
    assert older[0] == str(group["id"])
    assert older[1] == "Exports"
    assert older[5] == "100.0" and older[6] == "A"  # all-up week
    assert older[13] == ""  # first bucket has no previous to diff against
    # 10/11 up -> uptime 90.91 -> score 93.4 -> grade A
    assert current[5] == "93.4"
    assert current[6] == "A"
    assert current[13] == "-6.6"  # 93.4 - 100.0


async def test_csv_export_empty_org_has_header_only():
    """An org with no monitors: empty scorecards, CSV still exports with
    meta + header rows but no data rows."""
    other = await _register_extra_client("empty@test.io", "Empty Org")
    report = await _get_scorecards(other, weeks=8)
    assert report["scorecards"] == []
    assert report["weeks"] == 8
    assert report["weights"] == {
        "uptime": 40,
        "error_budget": 25,
        "mttr": 20,
        "incident_count": 15,
    }

    resp = await other.get("/api/v1/scorecards/export.csv?weeks=8")
    assert resp.status_code == 200, resp.text
    lines = resp.text.splitlines()
    header_idx = next(i for i, line in enumerate(lines) if line.startswith("group_id,"))
    assert [line for line in lines[header_idx + 1:] if line.strip()] == []
    await other.aclose()


async def test_org_isolation(auth_client):
    """Each org only ever sees its own groups/monitors."""
    group_a = await _create_group(auth_client, "Alpha Group")
    monitor_a = await _create_monitor(auth_client, "AlphaMon", group_id=group_a["id"])
    await _add_checks(monitor_a["id"], days_ago=1, up=5)

    other = await _register_extra_client("iso@test.io", "Iso Org")
    group_b = await _create_group(other, "Beta Group")
    monitor_b = await _create_monitor(other, "BetaMon", group_id=group_b["id"])
    await _add_checks(monitor_b["id"], days_ago=1, up=7)

    report_a = await _get_scorecards(auth_client, weeks=2)
    report_b = await _get_scorecards(other, weeks=2)

    assert [c["name"] for c in report_a["scorecards"]] == ["Alpha Group"]
    assert report_a["scorecards"][0]["monitor_count"] == 1
    assert [c["name"] for c in report_b["scorecards"]] == ["Beta Group"]
    assert report_b["scorecards"][0]["monitor_count"] == 1
    assert report_b["scorecards"][0]["group_id"] == group_b["id"]
    await other.aclose()


async def test_member_can_read_ungrouped_row_and_empty_group_excluded(auth_client):
    """Members (no writer role) can read; ungrouped monitors roll up into
    a synthetic 'Ungrouped' card; groups without monitors get no card."""
    group = await _create_group(auth_client, "Team")
    await _create_group(auth_client, "Nobody Here")  # stays empty
    grouped = await _create_monitor(auth_client, "InGroup", group_id=group["id"])
    ungrouped = await _create_monitor(auth_client, "Loose")
    await _add_checks(grouped["id"], days_ago=1, up=3)
    await _add_checks(ungrouped["id"], days_ago=1, up=4)

    member = await _make_teammate(auth_client, "reader@test.io", "Reader", "member")
    report = await _get_scorecards(member, weeks=1)

    names = [c["name"] for c in report["scorecards"]]
    assert names == ["Team", "Ungrouped"]  # "Nobody Here" excluded
    ungrouped_card = report["scorecards"][1]
    assert ungrouped_card["group_id"] is None
    assert ungrouped_card["color"] is None
    assert ungrouped_card["monitor_count"] == 1
    assert ungrouped_card["weeks"][0]["checks_total"] == 4
    await member.aclose()


async def test_weeks_bounds(auth_client):
    """weeks is bounded to 1..26 inclusive (422 outside)."""
    for bad in (0, 27, 100):
        resp = await auth_client.get(f"/api/v1/scorecards?weeks={bad}")
        assert resp.status_code == 422, resp.text
        resp = await auth_client.get(f"/api/v1/scorecards/export.csv?weeks={bad}")
        assert resp.status_code == 422, resp.text

    report = await _get_scorecards(auth_client, weeks=26)
    assert report["weeks"] == 26

    group = await _create_group(auth_client, "Long")
    monitor = await _create_monitor(auth_client, "LongMon", group_id=group["id"])
    await _add_checks(monitor["id"], days_ago=1, up=2)
    report = await _get_scorecards(auth_client, weeks=26)
    card = report["scorecards"][0]
    assert len(card["weeks"]) == 26
