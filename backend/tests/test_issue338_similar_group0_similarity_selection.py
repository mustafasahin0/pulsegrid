"""Issue #338: group-0 (exact fingerprint match) candidates must be
chosen by SIMILARITY, not by recency.

``GET /incidents/{id}/similar`` ranks exact fingerprint matches (group
0) ahead of the Jaccard pool, and within group 0 by descending
similarity. Issue #197 added a SQL ``LIMIT`` to the group-0 fetch to
bound the request's cost — but it applied that ``LIMIT`` to a
newest-first query *before* the similarity ranking ran, with
``SIMILAR_LIMIT`` (5) as the bound. The bound was justified as "the
most slots group 0 can occupy in the top-5", which is true of the
*number of slots* and silent about *which* incidents fill them: as
soon as a fingerprint group holds more members than that, and its
members' titles have diverged, the endpoint returned the N **newest**
rather than the N **most similar**, dropping exact-title matches
(similarity 1.0) in favour of weaker ones.

A diverged title inside a same-fingerprint group is reachable through
shipped endpoints: ``record_incident_recurrence`` — the only writer of
``Incident.fingerprint`` in ``app/`` — is called from the create paths
(``incidents.py``, ``inbound.py``, ``incident_templates.py``, three
worker sites), never from ``patch_incident``, which does
``setattr(incident, field, value)`` over ``model_dump(exclude_unset=
True)``. So ``PATCH /incidents/{id}`` setting ``title`` leaves the row's
fingerprint pointing at the tokens it was created with. This file seeds
exactly that stored state.

Two tests:

1. ``test_group0_larger_than_the_cap_returns_the_most_similar`` —
   thirteen same-fingerprint incidents: the six NEWEST title-patched to
   similarity 0.5, the seven OLDER ones still at 1.0. The group is
   larger than the bound that caused the defect, so a newest-first
   fetch of five sees only 0.5 rows and never reaches a 1.0 row; the
   fixed fetch reads the whole group and returns the five most
   similar. This is the regression proof — it FAILS at the pre-fix head
   and PASSES at the fixed one.
2. ``test_group0_window_is_deep_enough_to_rank_a_buried_match`` — a
   group one row larger than the new bound, with no other incidents in
   the org, so the Jaccard pool is empty and every recorded scoring call
   is a group-0 call. The similarity-1.0 row is buried at age
   ``SIMILAR_FP_GROUP_CAP``, the oldest row still inside the window, so
   a newest-first fetch bounded at ``SIMILAR_LIMIT`` never reaches it
   and the response is five weaker rows. Pins that the group-0 fetch is
   still bounded (issue #197's load bound must not regress), that the
   bound is the generous one rather than ``SIMILAR_LIMIT``, and the
   general per-request scoring ceiling — without pinning the constant's
   literal value, so legitimate retuning does not break it.

Seed layout: the target is created through the API so it carries a real
fingerprint; every group-0 row is inserted directly carrying that same
fingerprint and a title of its own. Inserting the state is deliberate —
the defect is about the *stored* shape a PATCH leaves behind, and
seeding it directly keeps this file independent of the PATCH endpoint's
lifecycle behavior (reopen transitions, audit notes, dispatch).
``started_at`` ages are distinct whole minutes, newest-first, so the
fetch order and the recency tie-break are both deterministic.
"""
from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select

from app.api.v1 import incident_recurrence
from app.api.v1.incident_recurrence import (
    SIMILAR_CANDIDATE_CAP,
    SIMILAR_FP_GROUP_CAP,
    SIMILAR_LIMIT,
)
from app.core.database import AsyncSessionLocal
from app.core.recurrence import title_similarity as real_title_similarity
from app.models import Incident, Membership, User

SIMILAR_URL = "/api/v1/incidents/{id}/similar"
NOW = datetime.now(UTC)

# Similarity 1.0 against the target title "API is down": the same three
# normalized tokens {api, down, is}, spelled differently so every
# candidate title is a distinct string. #197 asserts no title pair is
# scored twice, and its spy keys on the pair.
SAME_TOKENS = [
    "is DOWN api!",
    "down is API",
    "API! is down",
    "down API is",
    "is api DOWN",
    "API is down.",
    "API  is   down",
]
# Similarity 0.5 against the target: {api, is, <word>} shares api+is
# with {api, down, is} over a union of four tokens. Swapping "down" for
# another word is exactly how a real row diverges from the fingerprint
# it was stamped with.
PATCHED_TOKENS = [
    "API is slow",
    "API is late",
    "API is degraded",
    "API is flaky",
    "API is queued",
    "API is throttled",
]


def _at(minutes: int) -> datetime:
    return (NOW - timedelta(minutes=minutes)).replace(tzinfo=None)


async def _org_id() -> int:
    async with AsyncSessionLocal() as db:
        user = await db.scalar(select(User).where(User.email == "owner@test.io"))
        member = await db.scalar(
            select(Membership).where(Membership.user_id == user.id)
        )
        return member.org_id


async def _seed_group0(
    auth_client, rows_oldest_first: list[tuple[str, int]]
) -> dict:
    """Create the target through the API, then insert group-0 rows.

    ``rows_oldest_first`` is ``(title, minutes_ago)``, oldest first.
    Returns ``{"target": id, "id_of": {title: id}}``.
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

    seeded = [
        Incident(
            org_id=org_id,
            monitor_id=monitor_id,
            title=title,
            severity="major",
            status="investigating",
            # The same fingerprint the target was stamped with, while
            # the title has since diverged: the post-PATCH state.
            fingerprint=target_fp,
            started_at=_at(minutes_ago),
        )
        for title, minutes_ago in rows_oldest_first
    ]
    async with AsyncSessionLocal() as db:
        db.add_all(seeded)
        await db.flush()
        id_of = {
            title: row.id
            for (title, _age), row in zip(rows_oldest_first, seeded, strict=True)
        }
        await db.commit()
    return {"target": target.json()["id"], "id_of": id_of}


async def test_group0_larger_than_the_cap_returns_the_most_similar(auth_client):
    # Oldest first. The seven similarity-1.0 rows occupy ages 13..7;
    # the six similarity-0.5 rows occupy ages 6..1, so every patched row
    # is NEWER than every unpatched one. Thirteen members is larger than
    # the bound that caused the defect, and a newest-first fetch of five
    # therefore reaches nothing but 0.5 rows.
    unpatched_ages = list(range(13, 6, -1))  # 13, 12, ..., 7 (oldest -> newest)
    patched_ages = list(range(6, 0, -1))  # 6, 5, ..., 1 (newest six)
    assert len(unpatched_ages) == len(SAME_TOKENS)
    assert len(patched_ages) == len(PATCHED_TOKENS)
    rows_oldest_first = (
        [(t, a) for t, a in zip(SAME_TOKENS, unpatched_ages, strict=True)]
        + [(t, a) for t, a in zip(PATCHED_TOKENS, patched_ages, strict=True)]
    )
    assert len(rows_oldest_first) > SIMILAR_LIMIT
    seeded = await _seed_group0(auth_client, rows_oldest_first)
    id_of = seeded["id_of"]

    resp = await auth_client.get(SIMILAR_URL.format(id=seeded["target"]))
    assert resp.status_code == 200, resp.text
    results = resp.json()

    assert len(results) == SIMILAR_LIMIT, results
    # Group 0 outranks the (empty here) Jaccard pool, so every row is
    # an exact fingerprint match.
    assert [r["same_fingerprint"] for r in results] == [True] * SIMILAR_LIMIT

    result_ids = [r["incident"]["id"] for r in results]
    # The five MOST SIMILAR. All seven 1.0 rows tie, so recency is the
    # tie-break *within* equal similarity — the five newest of them,
    # ages 7, 8, 9, 10, 11 — not the five oldest and not any 0.5 row.
    expected = [id_of[t] for t in reversed(SAME_TOKENS[-5:])]
    assert result_ids == expected, (
        f"group-0 selection ignored similarity: got {result_ids}, "
        f"expected the five newest similarity-1.0 rows {expected}"
    )
    assert [r["similarity"] for r in results] == pytest.approx([1.0] * SIMILAR_LIMIT)

    # The defect's signature stated directly: no title-patched row may
    # be returned while exact-title matches with the same fingerprint
    # exist. At the pre-fix head the five newest rows are all patched,
    # so this fails there as well as above.
    patched_ids = {id_of[t] for t in PATCHED_TOKENS}
    assert not (patched_ids & set(result_ids)), (
        "patched (similarity 0.5) rows were returned while "
        "similarity-1.0 rows sharing their fingerprint were dropped"
    )
    # The target itself is never a candidate.
    assert seeded["target"] not in result_ids


async def test_group0_window_is_deep_enough_to_rank_a_buried_match(
    auth_client, monkeypatch
):
    """The group-0 bound must be a cost bound, not a selection bound.

    This is the behavioural proof that ``SIMILAR_FP_GROUP_CAP`` is
    enforced at a value far above the response size, without pinning
    the constant's literal number: a similarity-1.0 row is buried at
    age ``SIMILAR_FP_GROUP_CAP`` — the *oldest* row still inside the
    window — while every newer row is a weaker 0.4 match. A newest-
    first fetch bounded at ``SIMILAR_LIMIT`` never reaches it, so at
    the pre-fix head the response is five 0.4 rows and this fails; at
    the fixed head the deep row is fetched, outranks every newer match
    on similarity, and leads the response.

    The org holds nothing but this one fingerprint group, so the Jaccard
    pool is empty (its query excludes fingerprint matches in SQL) and
    every recorded scoring call is a group-0 call — which makes the
    documented per-request ceiling directly checkable.
    """
    group_size = SIMILAR_FP_GROUP_CAP + 1
    deep_title = "is DOWN api!"  # similarity 1.0 against "API is down"
    # Every other row scores 0.4: "API is slow <n>" tokenizes to
    # {api, is, slow, n} (4) against the target's {api, is, down} (3), so
    # the Jaccard ratio is 2 shared / 5 unioned. The per-row counter keeps
    # the titles distinct without changing that ratio.
    rows_oldest_first: list[tuple[str, int]] = [
        (deep_title if age == SIMILAR_FP_GROUP_CAP else f"API is slow {age}", age)
        for age in range(group_size, 0, -1)
    ]
    assert len(rows_oldest_first) == group_size
    seeded = await _seed_group0(auth_client, rows_oldest_first)
    id_of = seeded["id_of"]

    calls: list[tuple[str, str]] = []

    def _counting(a: str, b: str) -> float:
        calls.append((a, b))
        return real_title_similarity(a, b)

    monkeypatch.setattr(incident_recurrence, "title_similarity", _counting)

    resp = await auth_client.get(SIMILAR_URL.format(id=seeded["target"]))
    assert resp.status_code == 200, resp.text
    results = resp.json()

    assert len(results) == SIMILAR_LIMIT, results
    assert [r["same_fingerprint"] for r in results] == [True] * SIMILAR_LIMIT

    # The buried exact-title match leads: it is older than every other
    # returned row, so reaching it is only possible if the group-0
    # window is deeper than the response.
    result_ids = [r["incident"]["id"] for r in results]
    assert result_ids[0] == id_of[deep_title], (
        f"the similarity-1.0 row buried at age {SIMILAR_FP_GROUP_CAP} was "
        f"not fetched; got {result_ids}"
    )
    assert results[0]["similarity"] == pytest.approx(1.0)
    # The remaining slots go to the newest 0.4 matches, recency breaking
    # the tie within equal similarity.
    assert [r["similarity"] for r in results[1:]] == pytest.approx(
        [0.4] * (SIMILAR_LIMIT - 1)
    )
    assert result_ids[1:] == [id_of[f"API is slow {age}"] for age in range(1, 5)]

    # Per-request scoring ceiling, now that group 0 contributes up to
    # SIMILAR_FP_GROUP_CAP calls instead of SIMILAR_LIMIT (#338) on top
    # of issue #197's pool bound. The pool is empty here, so the group-0
    # bound is the whole of it.
    assert len(calls) <= SIMILAR_CANDIDATE_CAP + SIMILAR_FP_GROUP_CAP
    # No candidate is scored twice (#197's no-re-score property).
    assert len(calls) == len(set(calls))
