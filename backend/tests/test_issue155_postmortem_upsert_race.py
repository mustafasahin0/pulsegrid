"""Regression tests for #155: concurrent first-time postmortem PUTs racing
the upsert.

``put_postmortem`` (PUT /incidents/{id}/postmortem) is documented as an
upsert (create-or-replace), but its create branch is check-then-insert:
it probes for an existing postmortem and inserts one when none is seen.
Two concurrent first-time PUTs for the same incident (two editors saving
the blank form, or a client retry racing the original) both see None,
both INSERT, and the loser's commit violates the unique constraint on
``postmortems.incident_id`` — an unhandled IntegrityError 500 with
traceback that loses the second writer's payload entirely. The sequential
path works; only the concurrent-first-save race breaks.

The fix runs the INSERT inside a SAVEPOINT (mirroring #150's dependency
fix, #147's cluster upsert, and the quota provisioning in usage.py), so
a collision rolls back only the losing insert; the loser then re-reads
the winner's row and applies this request's fields as an update —
last-writer-wins — committing exactly one postmortem row. The audit
action reflects the effective outcome (``postmortem.update`` after a
retry, not ``postmortem.create``). A collision the re-read cannot
attribute to the race is re-raised to stay visible, never masked.

SQLite serializes writes (tests/conftest.py forces in-memory SQLite on a
single StaticPool connection), so a "two concurrent PUTs race" test would
pass at the unfixed head and prove nothing. These tests instead FORCE the
conflict the way #150's tests do: the winner's postmortem row is committed
up front and the endpoint's existence probe is blinded to miss it —
exactly the window a concurrent saver exploits — so the INSERT genuinely
collides on the unique constraint and the handling branches execute. The
blinding wraps ``session.scalar`` on the request's own DB session (via a
``get_db`` dependency override), keyed to ``Postmortem`` selects so the
auth/membership and incident lookups run for real; the collision, the
savepoint, and the re-read are all real.
"""
import pytest
import pytest_asyncio
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.database import AsyncSessionLocal, get_db
from app.main import app
from app.models import AuditLog, Incident, Postmortem

# Sentinel: this blinding position runs for real (no canned result).
_REAL = object()


def _blind_postmortem_scalar(session, rules, monkeypatch) -> None:
    """Wrap ``session.scalar`` so ``Postmortem`` selects return canned values.

    ``rules`` is a list of canned results indexed by the 1-based call count
    for statements selecting the ``Postmortem`` entity (``_REAL`` entries and
    positions past the end run for real). This simulates the race window:
    the endpoint's existence probe misses the postmortem a concurrent winner
    has already committed, while the fix's post-collision re-read (a later
    call) sees the committed truth. Every other lookup — including the auth
    membership read and the incident ``db.get`` — runs for real.
    """
    real_scalar = session.scalar
    counts = {"n": 0}

    async def blinded(statement, *args, **kwargs):
        entities = {
            d.get("entity")
            for d in getattr(statement, "column_descriptions", None) or []
        }
        if Postmortem in entities:
            idx = counts["n"]
            counts["n"] = idx + 1
            if idx < len(rules):
                rule = rules[idx]
                if rule is not _REAL:
                    return rule
        return await real_scalar(statement, *args, **kwargs)

    monkeypatch.setattr(session, "scalar", blinded)


@pytest_asyncio.fixture
async def race_db(client, monkeypatch):
    """Install a ``get_db`` override whose session's ``scalar`` is blinded
    for ``Postmortem`` selects.

    Call ``install(rules)`` immediately before the raced request so only
    that request (and any later one) sees the blinded session; the override
    is removed on teardown.
    """

    def install(rules):
        async def overridden_get_db():
            async with AsyncSessionLocal() as session:
                _blind_postmortem_scalar(session, rules, monkeypatch)
                yield session

        app.dependency_overrides[get_db] = overridden_get_db

    yield install
    app.dependency_overrides.pop(get_db, None)


async def _resolved_incident(auth_client, title: str):
    """Create a monitor + incident and resolve it (the normal postmortem
    target). Returns the incident dict."""
    monitor = await auth_client.post(
        "/api/v1/monitors",
        json={
            "name": f"Race155-{title}",
            "url": "https://race155.test.io/health",
        },
    )
    assert monitor.status_code == 201, monitor.text
    created = await auth_client.post(
        "/api/v1/incidents",
        json={
            "monitor_id": monitor.json()["id"],
            "title": title,
            "severity": "critical",
        },
    )
    assert created.status_code == 201, created.text
    incident = created.json()
    resolved = await auth_client.patch(
        f"/api/v1/incidents/{incident['id']}", json={"status": "resolved"}
    )
    assert resolved.status_code == 200, resolved.text
    return incident


async def _org_of_incident(incident_id: int) -> int:
    async with AsyncSessionLocal() as s:
        org_id = await s.scalar(
            select(Incident.org_id).where(Incident.id == incident_id)
        )
    assert org_id is not None
    return org_id


async def _commit_winner_postmortem(org_id: int, incident_id: int) -> int:
    """The concurrent winner's committed postmortem — exactly what a
    competing first-time saver would have committed by the time our INSERT
    lands. Returns the winner row's id."""
    async with AsyncSessionLocal() as s:
        winner = Postmortem(
            org_id=org_id,
            incident_id=incident_id,
            summary="Winner's summary",
            root_cause="Winner's root cause",
            impact="Winner's impact",
            action_items_json="[]",
            is_public=False,
        )
        s.add(winner)
        await s.commit()
        return winner.id


async def _postmortem_snapshot(incident_id: int) -> list[tuple]:
    """(id, summary, root_cause, impact, action_items_json, is_public) for
    every postmortem row of the incident, read on a fresh session."""
    async with AsyncSessionLocal() as s:
        rows = (
            await s.scalars(
                select(Postmortem).where(Postmortem.incident_id == incident_id)
            )
        ).all()
        return [
            (
                r.id,
                r.summary,
                r.root_cause,
                r.impact,
                r.action_items_json,
                r.is_public,
            )
            for r in rows
        ]


async def _audit_actions(incident_id: int) -> list[str]:
    async with AsyncSessionLocal() as s:
        rows = (
            await s.scalars(
                select(AuditLog.action).where(
                    AuditLog.resource_type == "postmortem",
                    AuditLog.resource_id == str(incident_id),
                )
            )
        ).all()
        return list(rows)


LOSER_PAYLOAD = {
    "summary": "Loser's summary",
    "root_cause": "Loser's root cause",
    "impact": "Loser's impact",
    "action_items": [{"title": "Loser's action item"}],
    "is_public": False,
}


async def test_raced_first_postmortem_put_is_last_writer_wins(auth_client, race_db):
    """The loser of a concurrent first-time postmortem PUT completes the
    documented upsert as an update of the winner's row (last-writer-wins) —
    not an unhandled IntegrityError 500 that loses its payload.

    Simulated winner: the postmortem row is committed before the request;
    the endpoint's existence probe is blinded to miss it, so the INSERT
    genuinely collides on the unique ``postmortems.incident_id``. The fix's
    post-collision re-read runs for real, finds the winner, and applies this
    request's fields to it. The audit action reflects the effective outcome
    (``postmortem.update``, not ``postmortem.create``). At the unfixed head
    the collision escapes as an unhandled IntegrityError at the commit.
    """
    incident = await _resolved_incident(auth_client, title="Raced first save")
    incident_id = incident["id"]
    org_id = await _org_of_incident(incident_id)
    winner_id = await _commit_winner_postmortem(org_id, incident_id)

    # Blind the endpoint's existence probe; the fix's re-read (2nd
    # Postmortem lookup) runs for real and finds the winner.
    race_db([None])

    resp = await auth_client.put(
        f"/api/v1/incidents/{incident_id}/postmortem", json=LOSER_PAYLOAD
    )

    assert resp.status_code == 200, resp.text
    pm = resp.json()
    # Last-writer-wins: the winner's row, carrying this request's payload.
    assert pm["id"] == winner_id
    assert pm["incident_id"] == incident_id
    assert pm["summary"] == "Loser's summary"
    assert pm["root_cause"] == "Loser's root cause"
    assert pm["impact"] == "Loser's impact"
    assert pm["action_items"] == [
        {"title": "Loser's action item", "owner": None, "done": False}
    ]

    # Exactly one postmortem row is stored — the winner's, overwritten,
    # with no twin from the losing insert.
    rows = await _postmortem_snapshot(incident_id)
    assert len(rows) == 1
    assert rows[0][0] == winner_id
    assert rows[0][1] == "Loser's summary"
    assert rows[0][2] == "Loser's root cause"
    assert rows[0][3] == "Loser's impact"

    # The audit reflects the effective outcome after the retry: an update,
    # never a create that did not stick.
    assert await _audit_actions(incident_id) == ["postmortem.update"]


async def test_unattributable_collision_is_not_masked(auth_client, race_db):
    """A collision the post-collision re-read cannot attribute (the re-read
    is blinded too) is a genuine integrity failure and must stay visible —
    not be swallowed as a clean upsert. Mirrors #150's non-race test.

    (At the unfixed head the raw escape is also an IntegrityError, so this
    test passes there too; its job is to pin the re-raise branch so a
    blanket last-writer-wins "fix" fails it.)
    """
    incident = await _resolved_incident(auth_client, title="Unattributable race")
    incident_id = incident["id"]
    org_id = await _org_of_incident(incident_id)
    winner_id = await _commit_winner_postmortem(org_id, incident_id)

    # Blind the probe AND the fix's re-read: the collision cannot be
    # attributed, so it must propagate.
    race_db([None, None])

    with pytest.raises(IntegrityError):
        await auth_client.put(
            f"/api/v1/incidents/{incident_id}/postmortem",
            json={"summary": "Must not land"},
        )

    # The failed request committed nothing; the winner's row is untouched
    # and no audit row was staged-and-committed for it.
    rows = await _postmortem_snapshot(incident_id)
    assert len(rows) == 1
    assert rows[0][0] == winner_id
    assert rows[0][1] == "Winner's summary"
    assert await _audit_actions(incident_id) == []
