"""Issue #84: CSV exports must not write unsanitized user-controlled strings.

Spreadsheet applications (Excel, LibreOffice Calc, Google Sheets) evaluate
CSV cells that begin with ``=``, ``+``, ``-``, ``@``, TAB or CR as formulas
or DDE commands when a user opens the file. PulseGrid's CSV exports embed
user-controlled strings — monitor, group, organization and user names,
webhook labels, delivery error messages — so a WriterRole member could
plant a payload like ``+2+2+cmd|'/C calc'!A0`` and every member who
downloads the report would get formula/DDE evaluation in their spreadsheet
(``csv.writer`` only quotes fields containing delimiters/quotes/newlines,
so a comma-free payload is emitted bare).

All four CSV writers — the SLA report (``reports.py``), the alert-fatigue
and delivery-health exports (``analytics.py``) and the scorecards export
(``scorecards.py``) — pass every cell through one shared neutralization
helper that prefixes formula-leading *string* cells with a single quote
(OWASP CSV-injection guidance). Non-string cells pass through untouched,
so numeric columns keep their numeric typing.

The API-level tests below create formula-leading names through the real
endpoints and assert on the parsed CSV: no non-numeric cell may begin with
a dangerous character, payload cells must carry the quote prefix, and
numeric cells must stay bare numbers.
"""
import csv
import io
from datetime import UTC, datetime, timedelta

from app.core.csv_sanitize import (
    SanitizingCsvWriter,
    neutralize_csv_cell,
    neutralize_csv_row,
)
from app.core.database import AsyncSessionLocal
from app.models import CheckResult, WebhookDelivery

BASE = "/api/v1"

# Spreadsheet formula/DDE starters per the OWASP CSV-injection guidance.
DANGEROUS_PREFIXES = ("=", "+", "-", "@", "\t", "\r")

# Comma-free payloads: csv.writer emits these bare (no quoting), which is
# exactly how a spreadsheet app would see a formula/DDE command.
DDE_PAYLOAD = "+2+2+cmd|'/C calc'!A0"
EQ_PAYLOAD = "=1+1"
AT_PAYLOAD = "@SUM(A1:A9)"
MINUS_PAYLOAD = "-2+3"


# --- Helpers ---------------------------------------------------------------------
def _parse_csv(text: str) -> list[list[str]]:
    return list(csv.reader(io.StringIO(text)))


def _is_pure_number(cell: str) -> bool:
    try:
        float(cell)
    except ValueError:
        return False
    return True


def _assert_no_formula_cells(rows: list[list[str]], *, where: str) -> None:
    """No non-numeric cell may start with a formula-leading character.

    Numeric cells (counts, percents, deltas) are exempt: a bare ``-5.3``
    is parsed as a number by spreadsheet apps, never as a formula.
    """
    for row in rows:
        for cell in row:
            if cell.startswith(DANGEROUS_PREFIXES):
                assert _is_pure_number(cell), (
                    f"{where}: unneutralized formula cell {cell!r}"
                )


async def _create_monitor(auth_client, name: str, **overrides) -> dict:
    payload = {"name": name, "url": "https://safe-84.test.io/health"}
    payload.update(overrides)
    resp = await auth_client.post(f"{BASE}/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _set_org_name(auth_client, name: str) -> None:
    resp = await auth_client.patch(f"{BASE}/orgs/current", json={"name": name})
    assert resp.status_code == 200, resp.text


async def _seed_check(monitor_id: int, minutes_ago: int = 5) -> None:
    """One up-check inside the trailing window (direct DB insert)."""
    checked_at = (datetime.now(UTC) - timedelta(minutes=minutes_ago)).replace(
        tzinfo=None
    )
    async with AsyncSessionLocal() as db:
        db.add(
            CheckResult(
                monitor_id=monitor_id, status="up", checked_at=checked_at
            )
        )
        await db.commit()


# --- SLA report CSV ----------------------------------------------------------------
async def test_sla_report_csv_neutralizes_formula_payloads(auth_client):
    # The org name lands in the summary row; monitor names in the data rows.
    await _set_org_name(auth_client, f"{MINUS_PAYLOAD} org")
    monitors = [
        await _create_monitor(auth_client, EQ_PAYLOAD),
        await _create_monitor(auth_client, DDE_PAYLOAD),
        await _create_monitor(auth_client, AT_PAYLOAD),
    ]

    resp = await auth_client.get(
        f"{BASE}/reports/sla", params={"days": 30, "format": "csv"}
    )
    assert resp.status_code == 200, resp.text
    assert resp.headers["content-type"].startswith("text/csv")
    rows = _parse_csv(resp.text)
    _assert_no_formula_cells(rows, where="sla csv")

    by_id = {row[0]: row for row in rows[1:] if row and row[0].isdigit()}
    # Every payload name must carry the single-quote neutralizer prefix.
    for mon in monitors:
        row = by_id.get(str(mon["id"]))
        assert row is not None, f"monitor {mon['id']} missing from CSV"
        assert row[1] == f"'{mon['name']}", f"name not neutralized: {row[1]!r}"
    # The org name in the summary row is neutralized too.
    summary = next(row for row in rows if row and row[0] == "summary")
    assert summary[1] == f"'{MINUS_PAYLOAD} org — last 30 days"
    # Numeric cells stay bare numbers (no quote prefix on real data).
    data_row = by_id[str(monitors[0]["id"])]
    assert data_row[2] == "0"  # total_checks
    assert data_row[4] == "0.0"  # downtime_minutes
    assert data_row[5] == "0"  # incident_count


# --- Alert-fatigue CSV ---------------------------------------------------------------
async def test_alert_fatigue_csv_neutralizes_names(client):
    # Register an org whose name and owner display name are both payloads.
    resp = await client.post(
        f"{BASE}/auth/register",
        json={
            "email": "owner84@test.io",
            "password": "supersecret1",
            "full_name": f"{EQ_PAYLOAD} owner",
            "org_name": f"{AT_PAYLOAD} fatigue org",
        },
    )
    assert resp.status_code == 201, resp.text
    client.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"

    monitor = await _create_monitor(client, DDE_PAYLOAD)
    inc = await client.post(
        f"{BASE}/incidents",
        json={
            "monitor_id": monitor["id"],
            "title": "fatigue blip",
            "severity": "major",
        },
    )
    assert inc.status_code == 201, inc.text

    resp = await client.get(f"{BASE}/analytics/alert-fatigue/export.csv")
    assert resp.status_code == 200, resp.text
    rows = _parse_csv(resp.text)
    _assert_no_formula_cells(rows, where="alert-fatigue csv")

    # Meta row: the org-name cell is neutralized.
    meta = next(row for row in rows if row and row[0] == "alert_fatigue_report")
    assert meta[1] == f"'{AT_PAYLOAD} fatigue org"
    # Monitor section: the payload name is neutralized.
    mon_row = next(row for row in rows if row and row[0] == str(monitor["id"]))
    assert mon_row[1] == f"'{DDE_PAYLOAD}"
    # User section: full_name neutralized; the email stays a plain address.
    user_row = next(row for row in rows if row and len(row) > 2
                    and row[2] == "owner84@test.io")
    assert user_row[1] == f"'{EQ_PAYLOAD} owner"
    assert user_row[2] == "owner84@test.io"


# --- Scorecards CSV -------------------------------------------------------------------
async def test_scorecards_csv_neutralizes_group_name(auth_client):
    grp = await auth_client.post(
        f"{BASE}/monitor-groups",
        json={"name": f"{EQ_PAYLOAD} evil group", "slug": "evil-group-84"},
    )
    assert grp.status_code == 201, grp.text
    group_id = grp.json()["id"]
    # An empty group is excluded from the report — give it one scored monitor.
    mon = await _create_monitor(
        auth_client, "Grouped monitor", group_id=group_id
    )
    await _seed_check(mon["id"])

    resp = await auth_client.get(
        f"{BASE}/scorecards/export.csv", params={"weeks": 1}
    )
    assert resp.status_code == 200, resp.text
    rows = _parse_csv(resp.text)
    _assert_no_formula_cells(rows, where="scorecards csv")

    # Columns: group_id,name,monitor_count,week_start,...
    card_row = next(row for row in rows if row and row[0] == str(group_id))
    assert card_row[1] == f"'{EQ_PAYLOAD} evil group"
    assert card_row[2] == "1"  # monitor_count stays numeric


# --- Delivery-health CSV ----------------------------------------------------------------
async def test_delivery_health_csv_neutralizes_labels_and_errors(auth_client):
    await _set_org_name(auth_client, f"{EQ_PAYLOAD} dh org")
    ep = await auth_client.post(
        f"{BASE}/webhooks",
        json={
            "url": "https://hooks.example.com/x84",
            "secret": "whsec_84",
            "name": DDE_PAYLOAD,
        },
    )
    assert ep.status_code == 201, ep.text
    # Seed one failed attempt with a formula-leading error message; the
    # window filter keys on delivered_at, so it must be set.
    async with AsyncSessionLocal() as db:
        db.add(
            WebhookDelivery(
                endpoint_id=ep.json()["id"],
                event_type="incident.opened",
                payload_json='{"event":"incident.opened"}',
                response_status=500,
                success=False,
                error_message=f"{EQ_PAYLOAD} boom",
                delivered_at=(datetime.now(UTC) - timedelta(minutes=5)).replace(
                    tzinfo=None
                ),
                attempt=1,
                status="failed",
                group_id="grp84",
            )
        )
        await db.commit()

    resp = await auth_client.get(f"{BASE}/analytics/delivery-health/export.csv")
    assert resp.status_code == 200, resp.text
    rows = _parse_csv(resp.text)
    _assert_no_formula_cells(rows, where="delivery-health csv")

    # Meta row: org name neutralized.
    meta = next(row for row in rows if row and row[0] == "delivery_health_report")
    assert meta[1] == f"'{EQ_PAYLOAD} dh org"
    # Totals row: last_error neutralized.
    totals_error = next(row for row in rows if row and row[0] == "last_error")
    assert totals_error[1] == f"'{EQ_PAYLOAD} boom"
    # Target row: columns source,target_id,target_label,attempts,delivered,
    # failed,success_rate,last_error,last_delivered_at.
    target = next(row for row in rows if row and row[0] == "webhook")
    assert target[2] == f"'{DDE_PAYLOAD}"
    assert target[3] == "1"  # attempts stays numeric
    assert target[7] == f"'{EQ_PAYLOAD} boom"


# --- Helper unit tests -------------------------------------------------------------------
def test_neutralize_csv_cell_prefixes_every_formula_starter():
    for prefix in DANGEROUS_PREFIXES:
        payload = f"{prefix}SUM(A1)"
        neutralized = neutralize_csv_cell(payload)
        assert neutralized == f"'{payload}"
        # The quote prefix means the cell no longer starts a formula.
        assert not neutralized.startswith(DANGEROUS_PREFIXES)


def test_neutralize_csv_cell_leaves_safe_values_unchanged():
    assert neutralize_csv_cell("plain text") == "plain text"
    assert neutralize_csv_cell("") == ""
    assert neutralize_csv_cell("already 'quoted") == "already 'quoted"
    # A dangerous character *inside* the string is not a formula starter.
    assert neutralize_csv_cell("a=1+b") == "a=1+b"
    # Non-string cells pass through so numbers keep their numeric typing.
    assert neutralize_csv_cell(42) == 42
    assert neutralize_csv_cell(3.5) == 3.5
    assert neutralize_csv_cell(-5.3) == -5.3
    assert neutralize_csv_cell(None) is None
    assert neutralize_csv_cell(True) is True


def test_neutralize_csv_row_maps_every_cell():
    row = [EQ_PAYLOAD, 7, DDE_PAYLOAD, None, 1.25, "safe"]
    assert neutralize_csv_row(row) == [
        f"'{EQ_PAYLOAD}",
        7,
        f"'{DDE_PAYLOAD}",
        None,
        1.25,
        "safe",
    ]


def test_sanitizing_csv_writer_neutralizes_strings_and_keeps_numbers():
    buf = io.StringIO()
    writer = SanitizingCsvWriter(buf)
    writer.writerow([EQ_PAYLOAD, 2, 3.5, None, "plain"])
    writer.writerow([DDE_PAYLOAD, AT_PAYLOAD, -5.3, "comma,value"])
    rows = _parse_csv(buf.getvalue())
    assert rows[0] == [f"'{EQ_PAYLOAD}", "2", "3.5", "", "plain"]
    # The numeric -5.3 stays a bare number; quoting of the comma cell is
    # the underlying csv.writer's doing and parses back unchanged.
    assert rows[1] == [f"'{DDE_PAYLOAD}", f"'{AT_PAYLOAD}", "-5.3", "comma,value"]


def test_sanitizing_csv_writerows_neutralizes_each_row():
    buf = io.StringIO()
    writer = SanitizingCsvWriter(buf)
    writer.writerows([[MINUS_PAYLOAD, 1], ["safe", 2]])
    assert _parse_csv(buf.getvalue()) == [[f"'{MINUS_PAYLOAD}", "1"], ["safe", "2"]]
