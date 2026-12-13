"""Issue #170: concurrent runbook attaches duplicate incident runs.

``POST /incidents/{id}/runbooks/{rid}/attach`` promised "409 if already
attached" with a check-then-insert guard and nothing behind it: two
concurrent attaches for the same (incident, runbook) could each observe
"no run" and both insert, stacking two live ``in_progress`` checklists
for one runbook (the run-list endpoint then shows both, and a responder
checking steps off one copy leaves the other stale). The same window
applies between a manual attach and ``auto_attach_runbooks`` running on
a fresh incident.

The fix adds a plain unique constraint ``uq_incident_runbook_runs_pair``
on ``(incident_id, runbook_id)`` (migration 0065 — plain, not partial
like #169's invite index: the guard counts runs of ANY status and there
is no detach flow, so no legitimate second row exists for a pair), wraps
the attach endpoint's INSERT in a SAVEPOINT whose ``IntegrityError``
fallback re-reads the pair and returns the same 409 the sequential guard
gives (#150's pattern, as implemented for #169), and makes
``auto_attach_runbooks`` tolerate a losing INSERT per candidate in its
own SAVEPOINT — skipping the candidate is fail-open, not suppression:
the winning run already exists, which is exactly what auto-attach wanted,
and an uncaught IntegrityError there would 500 incident creation (which
commits the incident *before* calling auto-attach; there is no global
IntegrityError handler).

Coverage here:

* the database constraint fires on a direct duplicate INSERT (the repro —
  fails on the unfixed head with "DID NOT RAISE IntegrityError");
* the ordinary sequential duplicate still gets the same 409;
* the race itself at the endpoint: a blinded guard SELECT lets a committed
  winner stand; the constraint rejects the loser's INSERT and the
  SAVEPOINT-fallback re-read returns the same 409 — winner intact, no
  audit row for the loser, and the sequential guard still fires afterwards;
* an unattributable collision stays visible (bare re-raise, #150's pattern);
* auto-attach fail-open, by execution: every guard blinded to empty, a
  committed winner for one candidate and a clean second candidate — the
  loser's INSERT is skipped without raising, the winner is untouched, the
  clean candidate still commits, and the expunged loser never poisons the
  final commit (a mutated handler without the SAVEPOINT/expunge fails this
  test with a raw IntegrityError).
"""
import pytest
import pytest_asyncio
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.api.v1.runbooks import auto_attach_runbooks
from app.core.database import AsyncSessionLocal, get_db
from app.main import app
from app.models import AuditLog, Incident, IncidentRunbookRun, Organization

STEPS = [
    {"title": "Acknowledge the incident"},
    {"title": "Check database replicas"},
    {"title": "Failover if needed"},
]


# --- Helpers -----------------------------------------------------------------


async def _create_runbook(auth_client, **overrides):
    payload = {"name": "Database outage", "steps": STEPS}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/runbooks", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str = "Website", **overrides):
    payload = {"name": name, "url": "https://example.com", "monitor_type": "http"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id: int, **overrides):
    payload = {"monitor_id": monitor_id, "title": "DB is down", "severity": "critical"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/incidents", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _org_id(client) -> int:
    """The id of the authenticated client's org."""
    resp = await client.get("/api/v1/orgs/current")
    assert resp.status_code == 200
    return resp.json()["id"]


async def _pair_rows(incident_id: int, runbook_id: int) -> list[dict]:
    """Every run row for one (incident, runbook) pair, as plain dicts so
    assertions never touch detached ORM state."""
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(IncidentRunbookRun).where(
                    IncidentRunbookRun.incident_id == incident_id,
                    IncidentRunbookRun.runbook_id == runbook_id,
                )
            )
        ).all()
        return [
            {
                "id": row.id,
                "status": row.status,
                "completed_steps_json": row.completed_steps_json,
            }
            for row in rows
        ]


# --- Race machinery (#169's pattern, adapted to ``session.scalar``) -----------

#: Sentinel: this lookup position runs for real (no blinding).
_REAL = object()


def _blind_scalar(session, rules, monkeypatch) -> None:
    """Wrap ``session.scalar`` so selected lookups return canned values.

    ``rules`` maps a model entity to a per-entity list of canned results,
    indexed by the 1-based call count for statements selecting that entity
    (``_REAL`` entries and positions past the end run for real). A canned
    ``None`` simulates the race window: the handler's guard misses a row a
    concurrent winner has already committed, while the fix's post-collision
    re-read (a later call) sees the committed truth.
    """
    real_scalar = session.scalar
    counts: dict = {}

    async def blinded(statement, *args, **kwargs):
        entities = {
            d.get("entity")
            for d in getattr(statement, "column_descriptions", None) or []
        }
        for entity in entities & rules.keys():
            idx = counts.get(entity, 0)
            counts[entity] = idx + 1
            if idx < len(rules[entity]):
                rule = rules[entity][idx]
                if rule is not _REAL:
                    return rule
        return await real_scalar(statement, *args, **kwargs)

    monkeypatch.setattr(session, "scalar", blinded)


@pytest_asyncio.fixture
async def race_db(auth_client, monkeypatch):
    """Install a ``get_db`` override whose session's ``scalar`` is blinded.

    Call ``install(rules)`` immediately before the raced request so only
    that request (and any later one) sees the blinded session; the override
    is removed on teardown.
    """

    def install(rules):
        async def overridden_get_db():
            async with AsyncSessionLocal() as session:
                _blind_scalar(session, rules, monkeypatch)
                yield session

        app.dependency_overrides[get_db] = overridden_get_db

    yield install
    app.dependency_overrides.pop(get_db, None)


# --- Reproduction: the database does not reject duplicate runs ----------------


async def test_duplicate_run_pair_is_rejected_at_db_level(auth_client):
    """#170 core repro: two runs for one (incident, runbook) must not both
    be storable — the app-level guard is check-then-act, so only a database
    constraint makes the race safe.

    On the unfixed head the second INSERT commits silently (no unique
    constraint exists on ``incident_runbook_runs``); after the fix the
    ``uq_incident_runbook_runs_pair`` constraint fires.
    """
    runbook = await _create_runbook(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])
    first = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
    )
    assert first.status_code == 201, first.text

    async with AsyncSessionLocal() as db:
        db.add(
            IncidentRunbookRun(
                incident_id=incident["id"], runbook_id=runbook["id"]
            )
        )
        with pytest.raises(IntegrityError):
            await db.commit()


# --- The sequential guard is unchanged -----------------------------------------


async def test_sequential_duplicate_attach_still_409s(auth_client):
    """The ordinary sequential duplicate (the pre-existing guard's case)
    still returns the same 409 and exactly one row — the fix must not
    change the non-race path."""
    runbook = await _create_runbook(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])

    first = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
    )
    assert first.status_code == 201, first.text
    second = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
    )
    assert second.status_code == 409
    assert second.json()["detail"] == "Runbook already attached to this incident"

    rows = await _pair_rows(incident["id"], runbook["id"])
    assert len(rows) == 1
    assert rows[0]["id"] == first.json()["id"]


# --- The race itself: constraint rejects, SAVEPOINT-fallback returns the 409 ---


async def test_concurrent_attach_collision_returns_409(auth_client, race_db):
    """#170's race at the endpoint: the guard's SELECT misses a winner that
    commits between the check and the INSERT (blinded here, per #169's
    pattern); the unique constraint then rejects the loser's INSERT and the
    fallback re-read returns the same 409 the sequential guard would. The
    SAVEPOINT rolled back, so the winner survives untouched, no audit row
    is written for the loser, and the session stays usable.
    """
    org_id = await _org_id(auth_client)
    runbook = await _create_runbook(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])
    url = f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"

    winner = await auth_client.post(url)
    assert winner.status_code == 201, winner.text
    winner_id = winner.json()["id"]

    # Guard sees nothing (winner not yet visible to this request); the
    # post-collision re-read runs for real and finds the committed winner.
    race_db({IncidentRunbookRun: [None, _REAL]})
    resp = await auth_client.post(url)
    assert resp.status_code == 409
    assert resp.json()["detail"] == "Runbook already attached to this incident"

    rows = await _pair_rows(incident["id"], runbook["id"])
    assert len(rows) == 1  # the loser's row was rolled back
    assert rows[0]["id"] == winner_id  # the winner survived
    assert rows[0]["status"] == "in_progress"
    assert rows[0]["completed_steps_json"] == "[]"

    async with AsyncSessionLocal() as db:
        audit_count = await db.scalar(
            select(func.count())
            .select_from(AuditLog)
            .where(
                AuditLog.org_id == org_id,
                AuditLog.action == "runbook.attach",
            )
        )
    assert audit_count == 1  # only the winner's attach wrote an audit row

    # The sequential guard still fires afterwards (fresh, unblinded session):
    # the savepoint rollback left no half-state behind.
    app.dependency_overrides.pop(get_db, None)
    resp = await auth_client.post(url)
    assert resp.status_code == 409


async def test_unattributable_collision_is_not_masked(auth_client, race_db):
    """A constraint collision the re-read cannot attribute (here: guard and
    re-read both blinded to empty, as an unrelated uniqueness race would
    behave) must stay visible — the bare ``raise`` re-raises the
    IntegrityError instead of masking it as a spurious 409 (#150's pattern,
    as for #169)."""
    runbook = await _create_runbook(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])
    url = f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"

    winner = await auth_client.post(url)
    assert winner.status_code == 201, winner.text

    race_db({IncidentRunbookRun: [None, None]})
    with pytest.raises(IntegrityError):
        await auth_client.post(url)

    rows = await _pair_rows(incident["id"], runbook["id"])
    assert len(rows) == 1
    assert rows[0]["id"] == winner.json()["id"]


# --- Auto-attach fail-open: the loser is skipped, nothing else is suppressed ---


async def test_auto_attach_race_skips_loser_and_keeps_attaching(
    auth_client, monkeypatch
):
    """The auto-attach side of the race (#170), proven by execution.

    A committed winner stands for candidate A (a concurrent attach landed
    it first) while every guard SELECT is blinded to empty; candidate B is
    clean. ``auto_attach_runbooks`` must not raise (an uncaught
    IntegrityError here would 500 incident creation, which commits the
    incident before calling auto-attach): A's losing INSERT is skipped —
    fail-open, because the winning run already exists, which is exactly
    what auto-attach wanted — and B still starts and commits. The expunge
    of the loser is load-bearing: without it the final commit would retry
    the losing INSERT and raise (a mutated handler fails this test).
    """
    org_id = await _org_id(auth_client)
    monitor = await _create_monitor(auth_client, name="Race DB")
    incident = await _create_incident(auth_client, monitor["id"])
    # Runbooks created AFTER the incident: its auto-attach pass could not
    # have seen them, so no runs exist yet for the incident.
    runbook_a = await _create_runbook(
        auth_client,
        name="Auto A",
        trigger_monitor_id=monitor["id"],
        auto_attach=True,
    )
    runbook_b = await _create_runbook(
        auth_client,
        name="Auto B",
        trigger_monitor_id=monitor["id"],
        auto_attach=True,
    )

    # The "concurrent" winner of runbook A's pair, committed by another
    # session before this function's guards run.
    async with AsyncSessionLocal() as db:
        winner = IncidentRunbookRun(
            incident_id=incident["id"], runbook_id=runbook_a["id"]
        )
        db.add(winner)
        await db.flush()
        winner_id = winner.id
        await db.commit()

    # Every guard lookup misses the committed winner (the race window).
    rules = {IncidentRunbookRun: [None] * 10}
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        incident_obj = await db.get(Incident, incident["id"])
        _blind_scalar(db, rules, monkeypatch)
        started = await auto_attach_runbooks(db, org, incident_obj)

    assert started == 1  # only B started; A's loser was skipped, not raised

    rows = await _pair_rows(incident["id"], runbook_a["id"])
    assert len(rows) == 1
    assert rows[0]["id"] == winner_id  # the winner survived untouched
    assert rows[0]["status"] == "in_progress"
    assert rows[0]["completed_steps_json"] == "[]"

    rows_b = await _pair_rows(incident["id"], runbook_b["id"])
    assert len(rows_b) == 1  # the clean candidate committed despite the loser

    async with AsyncSessionLocal() as db:
        total = await db.scalar(
            select(func.count())
            .select_from(IncidentRunbookRun)
            .where(IncidentRunbookRun.incident_id == incident["id"])
        )
    assert total == 2  # winner + B; no duplicate rows anywhere
