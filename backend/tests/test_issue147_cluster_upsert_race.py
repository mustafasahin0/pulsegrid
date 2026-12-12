"""Regression tests for #147: concurrent same-fingerprint incident creation.

``record_incident_recurrence`` is a check-then-insert upsert: it SELECTs the
``(org_id, fingerprint)`` cluster row and only increments ``occurrence_count``
when one is found. Two concurrent creations with the same fingerprint both
observed no cluster and both INSERTed; the loser's flush violated
``uq_incident_clusters_org_fingerprint`` and raised an *unhandled*
``IntegrityError`` that rolled back the whole transaction — inbound ingest
returned 500 to the sending system, a manual/template create 500ed, and a
worker cycle lost the incident (a missed page, whose failure the gather then
swallowed). No incident was created at all.

The fix runs the cluster INSERT inside a SAVEPOINT, so a collision rolls back
*only* the cluster insert — never the caller's incident, already flushed in the
outer transaction — then re-reads the winner's row and increments it.

SQLite serializes writes (tests/conftest.py forces in-memory SQLite), so a
"two concurrent inserts → one row" test would pass at the unfixed head and
prove nothing. These tests instead FORCE the conflict: a committed winner row
exists, but the helper's initial lookup is made to miss it — exactly the window
a concurrent creator exploits — so the INSERT genuinely collides on the unique
constraint and the ``IntegrityError`` branch executes.
"""
from datetime import UTC, datetime

import pytest
from sqlalchemy import func, select

from app.core.database import AsyncSessionLocal
from app.core.recurrence import incident_fingerprint, record_incident_recurrence
from app.models import Incident, IncidentCluster, Monitor

NOW = datetime.now(UTC)
TITLE = "API is down"
# Same normalized tokens in a different case/order → identical fingerprint.
RACING_TITLE = "is DOWN api!!"


async def _org_and_monitor(auth_client) -> tuple[int, int]:
    """A real org (via registration) and one of its monitors."""
    resp = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "Racy147", "url": "https://racy147.test.io/health"},
    )
    assert resp.status_code == 201, resp.text
    monitor_id = resp.json()["id"]
    async with AsyncSessionLocal() as db:
        org_id = await db.scalar(
            select(Monitor.org_id).where(Monitor.id == monitor_id)
        )
    assert org_id is not None
    return org_id, monitor_id


def _miss_the_first_lookup(session, monkeypatch) -> None:
    """Make the helper's first ``db.scalar`` (the cluster SELECT) return None.

    This is the race window: a concurrent creator has committed the
    ``(org_id, fingerprint)`` row, but our SELECT has not seen it yet. Only
    the first lookup is blinded; every later ``scalar`` (the post-conflict
    re-read) runs for real, exactly as it would against a committed winner.
    """
    real_scalar = session.scalar
    state = {"blinded": False}

    async def blinded_scalar(statement, *args, **kwargs):
        if not state["blinded"]:
            state["blinded"] = True
            return None
        return await real_scalar(statement, *args, **kwargs)

    monkeypatch.setattr(session, "scalar", blinded_scalar)


async def test_same_fingerprint_race_upserts_and_keeps_the_incident(
    auth_client, monkeypatch
):
    """The loser of a same-fingerprint race upserts the winner's cluster and
    still commits its incident — no unhandled IntegrityError, no lost page."""
    org_id, monitor_id = await _org_and_monitor(auth_client)
    fingerprint = incident_fingerprint(monitor_id, None, TITLE)

    async with AsyncSessionLocal() as session:
        # The concurrent creator that won the race: its cluster row is
        # committed, exactly as a competitor's would be by the time our
        # INSERT lands. occurrence_count=7 so an increment is unambiguous.
        winner = IncidentCluster(
            org_id=org_id,
            fingerprint=fingerprint,
            title=TITLE,
            occurrence_count=7,
            first_seen=NOW,
            last_seen=NOW,
        )
        session.add(winner)
        await session.commit()

        # Our incident, flushed by its caller before the helper runs (the
        # contract every call site follows). A different title casing still
        # fingerprints identically, so it targets the winner's row.
        incident = Incident(
            org_id=org_id,
            monitor_id=monitor_id,
            title=RACING_TITLE,
            severity="major",
            status="investigating",
        )
        session.add(incident)
        await session.flush()
        assert incident.id is not None

        # Force the race: our SELECT misses the committed winner, so the
        # INSERT collides on uq_incident_clusters_org_fingerprint.
        _miss_the_first_lookup(session, monkeypatch)

        # (a) No exception escapes — at the unfixed head this raises
        # IntegrityError and the test errors out here.
        cluster = await record_incident_recurrence(session, org_id, incident)

        # The helper settled on the winner's row, not a fresh one.
        assert cluster.id == winner.id
        assert cluster.occurrence_count == 8

        await session.commit()

    # Verify the committed end state in a clean session.
    async with AsyncSessionLocal() as verify:
        # (b) The winner's row was incremented, not lost, and no duplicate
        # cluster row was created by the losing INSERT.
        count = await verify.scalar(
            select(func.count())
            .select_from(IncidentCluster)
            .where(
                IncidentCluster.org_id == org_id,
                IncidentCluster.fingerprint == fingerprint,
            )
        )
        assert count == 1
        occurrence = await verify.scalar(
            select(IncidentCluster.occurrence_count).where(
                IncidentCluster.org_id == org_id,
                IncidentCluster.fingerprint == fingerprint,
            )
        )
        assert occurrence == 8

        # (c) The caller's incident survived the savepoint rollback — a bare
        # db.rollback() here would have discarded it (the missed page).
        stored = await verify.scalar(
            select(Incident).where(Incident.id == incident.id)
        )
        assert stored is not None
        assert stored.fingerprint == fingerprint


async def test_non_race_constraint_failure_is_not_masked(
    auth_client, monkeypatch
):
    """A collision the re-read cannot attribute to the fingerprint is a
    genuine constraint failure and must stay visible, not be swallowed as a
    successful upsert (mirrors status_subscribers.settle_race_loser).

    We simulate it by blinding BOTH the initial lookup and the post-conflict
    re-read, so the helper sees an IntegrityError but no winner row to adopt.
    """
    org_id, monitor_id = await _org_and_monitor(auth_client)
    fingerprint = incident_fingerprint(monitor_id, None, TITLE)

    async with AsyncSessionLocal() as session:
        winner = IncidentCluster(
            org_id=org_id,
            fingerprint=fingerprint,
            title=TITLE,
            occurrence_count=7,
            first_seen=NOW,
            last_seen=NOW,
        )
        session.add(winner)
        await session.commit()

        incident = Incident(
            org_id=org_id,
            monitor_id=monitor_id,
            title=TITLE,
            severity="major",
            status="investigating",
        )
        session.add(incident)
        await session.flush()

        # Blind every cluster lookup: the initial SELECT misses the winner
        # (forcing the conflict) AND the re-read returns None even though the
        # row exists — i.e. "this was not the race I can settle".
        async def blind_all(statement, *args, **kwargs):
            return None

        monkeypatch.setattr(session, "scalar", blind_all)

        from sqlalchemy.exc import IntegrityError

        with pytest.raises(IntegrityError):
            await record_incident_recurrence(session, org_id, incident)

        # The failed transaction is rolled back; the winner is untouched.
        await session.rollback()

    async with AsyncSessionLocal() as verify:
        occurrence = await verify.scalar(
            select(IncidentCluster.occurrence_count).where(
                IncidentCluster.org_id == org_id,
                IncidentCluster.fingerprint == fingerprint,
            )
        )
        assert occurrence == 7
