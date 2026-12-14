"""Issue #197: the similar-incidents endpoint must bound the incident
history it loads and scores, not materialise the org's entire history
to return five rows.

The old handler loaded every other incident the org had ever recorded
(no LIMIT, no time window), Jaccard-scored each one, sorted, and only
then sliced ``[:SIMILAR_LIMIT]`` — and recomputed the similarity for
the five rows it returned. The fix fetches exact fingerprint matches
directly by the indexed ``fingerprint`` column (bounded at
``SIMILAR_LIMIT`` when #197 landed; issue #338 re-attributed that fetch
to ``SIMILAR_FP_GROUP_CAP``, because it is a cost bound and not a
selection rule) and caps the Jaccard pool at the
``SIMILAR_CANDIDATE_CAP`` most recent other incidents, reusing each
candidate's computed similarity for the returned rows.

Three assertions:

1. ``test_similar_top5_matches_full_history_order`` — with 550 filler
   incidents far beyond the cap, the top-5 output is exactly the
   full-history ranking of the seeded cases (fingerprint matches first
   newest-first, then Jaccard order), so the bound did not change the
   result for in-window candidates. This one also passes at the
   unfixed head — it pins the semantics the bound must preserve.
2. ``test_similar_incident_queries_carry_limit`` — every org-scoped
   SELECT the request issues against the incidents table carries a
   LIMIT. This FAILS at the unfixed head (the candidate query had no
   LIMIT at all), so it is the load-bound regression proof.
3. ``test_similar_scoring_calls_are_bounded`` — a spy on
   ``title_similarity`` shows at most ``SIMILAR_CANDIDATE_CAP +
   SIMILAR_LIMIT`` scoring calls per request for this seed, and no
   candidate is scored twice (the old handler re-scored the five
   returned rows). At the unfixed head the cap constant does not
   exist and the spy would record one call per historical candidate
   plus five re-scores, so this fails there too.

   Issue #338 deliberately does NOT widen that ``+ SIMILAR_LIMIT`` term
   to ``+ SIMILAR_FP_GROUP_CAP``, even though it widened the group-0
   fetch: this seed holds only two same-fingerprint rows, so the bound
   it measures is pool-determined and the tighter number is still a
   real ceiling here. Writing the looser sum would let the assertion
   pass at the pre-#197 head (~560 recorded calls), turning a regression
   proof into a tautology. The general per-request ceiling under #338 is
   pinned behaviourally instead, by
   ``test_issue338_similar_group0_similarity_selection.py``.

Seed layout: the target plus five named candidates carry distinct
``started_at`` ages (minutes 1-6) and real fingerprints (the two exact
matches share the target's; the partials have their own), and 550
legacy-style filler incidents (NULL fingerprint, zero similarity) sit
at minutes 10-559 — entirely beyond the candidate cap — so the
expected order is fully deterministic and the filler volume exercises
the bound.
"""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import event, select

from app.api.v1 import incident_recurrence
from app.api.v1.incident_recurrence import SIMILAR_LIMIT
from app.core.database import AsyncSessionLocal, engine
from app.core.recurrence import (
    incident_fingerprint,
)
from app.core.recurrence import (
    title_similarity as real_title_similarity,
)
from app.models import Incident, Membership, User

SIMILAR_URL = "/api/v1/incidents/{id}/similar"
NOW = datetime.now(UTC)
FILLER_COUNT = 550  # far beyond SIMILAR_CANDIDATE_CAP (500)


def _at(minutes: int) -> datetime:
    return (NOW - timedelta(minutes=minutes)).replace(tzinfo=None)


async def _org_id() -> int:
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "owner@test.io"))
        member = await db.scalar(
            select(Membership).where(Membership.user_id == user.id)
        )
        return member.org_id


async def _seed_history(auth_client) -> dict:
    """Target + five named candidates + 550 filler incidents.

    Returns the target's id and the named candidates' ids keyed by
    their seed name. The named rows exercise the pool query's
    NULL-safe fingerprint exclusion (the exact matches are excluded,
    the partials' own fingerprints are kept); the filler rows have
    NULL fingerprints (pre-V11.2 style) so the ``IS NULL`` branch is
    exercised too.
    """
    monitor = await auth_client.post(
        "/api/v1/monitors",
        json={"name": "API", "url": "https://api.test.io/health"},
    )
    assert monitor.status_code == 201, monitor.text
    monitor_id = monitor.json()["id"]
    target = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": "API is down", "severity": "major"},
    )
    assert target.status_code == 201, target.text
    target_fp = target.json()["fingerprint"]
    org_id = await _org_id()

    def fp_of(title: str) -> str:
        return incident_fingerprint(monitor_id, None, title)

    # (name, title, fingerprint, minutes_ago) — Jaccard similarities
    # against the target ("API is down"): f1/f2 exact matches (1.0),
    # p3 "is API" 2/3, p1 "API is slow" 1/2, p2 "database API slow"
    # 1/5, u1 "Disk full on node" 0.0 (dropped).
    rows = [
        ("f1", "is DOWN api!", target_fp, 1),
        ("p1", "API is slow", fp_of("API is slow"), 2),
        ("p2", "database API slow", fp_of("database API slow"), 3),
        ("u1", "Disk full on node", fp_of("Disk full on node"), 4),
        ("f2", "API down is", target_fp, 5),
        ("p3", "is API", fp_of("is API"), 6),
    ]
    seeded = [
        Incident(
            org_id=org_id,
            monitor_id=monitor_id,
            title=title,
            severity="major",
            status="investigating",
            fingerprint=fingerprint,
            started_at=_at(minutes),
        )
        for _name, title, fingerprint, minutes in rows
    ]
    fillers = [
        Incident(
            org_id=org_id,
            monitor_id=None,
            title=f"Volume filler {i} disk",
            severity="major",
            status="investigating",
            fingerprint=None,
            started_at=_at(10 + i),
        )
        for i in range(FILLER_COUNT)
    ]
    async with AsyncSessionLocal() as db:
        db.add_all(seeded + fillers)
        await db.flush()
        ids = {rows[i][0]: row.id for i, row in enumerate(seeded)}
        await db.commit()
    ids["target"] = target.json()["id"]
    return ids


async def test_similar_top5_matches_full_history_order(auth_client):
    ids = await _seed_history(auth_client)

    resp = await auth_client.get(SIMILAR_URL.format(id=ids["target"]))
    assert resp.status_code == 200, resp.text
    results = resp.json()

    # Group 0: the two exact fingerprint matches, newest first (both
    # score 1.0). Group 1: Jaccard order p3 (2/3) > p1 (1/2) > p2
    # (1/5); u1 scores 0.0 and drops out. The 550 filler incidents sit
    # beyond the candidate cap and score 0.0 anyway — this is exactly
    # the full-history ranking of the seeded cases, so the bound
    # preserved the result for every in-window candidate.
    result_ids = [r["incident"]["id"] for r in results]
    assert result_ids == [ids["f1"], ids["f2"], ids["p3"], ids["p1"], ids["p2"]]
    assert [r["same_fingerprint"] for r in results] == [
        True,
        True,
        False,
        False,
        False,
    ]
    assert [r["similarity"] for r in results] == pytest.approx(
        [1.0, 1.0, 2 / 3, 1 / 2, 1 / 5]
    )
    # The zero-similarity candidate and the target itself never appear.
    assert ids["u1"] not in result_ids
    assert ids["target"] not in result_ids


async def test_similar_incident_queries_carry_limit(auth_client):
    ids = await _seed_history(auth_client)

    statements: list[str] = []

    def _record(conn, cursor, statement, parameters, context, executemany):
        statements.append(statement)

    sync_engine = engine.sync_engine
    event.listen(sync_engine, "before_cursor_execute", _record)
    try:
        resp = await auth_client.get(SIMILAR_URL.format(id=ids["target"]))
    finally:
        event.remove(sync_engine, "before_cursor_execute", _record)

    assert resp.status_code == 200, resp.text
    assert len(resp.json()) == 5

    # SQL keywords are uppercase, table names lowercase — match the
    # raw statement text, not an uppercased copy.
    incident_reads = [s for s in statements if "FROM incidents" in s]
    # Org-scoped history reads (WHERE on org_id). The target's
    # primary-key point lookup is not a history read and is excluded.
    # At the unfixed head the candidate query appears here with no
    # LIMIT at all, which fails the assertion below.
    history_reads = [s for s in incident_reads if "org_id =" in s]
    assert history_reads, "no org-scoped incident history query was issued"
    for s in history_reads:
        assert "LIMIT" in s.upper(), f"unbounded incident history query: {s}"


async def test_similar_scoring_calls_are_bounded(auth_client, monkeypatch):
    ids = await _seed_history(auth_client)

    cap = getattr(incident_recurrence, "SIMILAR_CANDIDATE_CAP", None)
    assert cap is not None, (
        "the similar-incidents endpoint has no candidate cap — "
        "issue #197 regression"
    )

    calls: list[tuple[str, str]] = []

    def _counting(a: str, b: str) -> float:
        calls.append((a, b))
        return real_title_similarity(a, b)

    monkeypatch.setattr(incident_recurrence, "title_similarity", _counting)

    resp = await auth_client.get(SIMILAR_URL.format(id=ids["target"]))
    assert resp.status_code == 200, resp.text

    # Bounded compute: at most the candidate window plus the
    # fingerprint matches are ever scored, even though 556 other
    # incidents exist. This seed holds two of them, so it sits under
    # either SIMILAR_LIMIT or issue #338's wider SIMILAR_FP_GROUP_CAP —
    # the bound stays written against SIMILAR_LIMIT on purpose, because
    # that is the number that still fails at the unfixed head (see the
    # module docstring). At the unfixed head this seed yields 555 loop
    # calls plus 5 re-scores of the returned rows.
    assert len(calls) <= cap + SIMILAR_LIMIT
    # The bound is not vacuous: 554 candidates are pool-eligible and
    # the window keeps only the 500 most recent, so it is the cap —
    # not a small history — that bounds the calls.
    # Every candidate is scored at most once: the seed's titles are
    # all distinct, so the old handler's re-score of the five returned
    # rows (duplicate pairs) cannot appear here.
    assert len(calls) == len(set(calls))
