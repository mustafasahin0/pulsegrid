"""Issue #378: ``GET /incidents/{id}/similar`` must DROP zero-similarity
group-0 rows, not merely rank them last.

``list_similar_incidents`` builds two candidate groups and concatenates
them. Group 0 is the exact-``fingerprint`` matches; group 1 is the Jaccard
pool. Group 1 has always discarded candidates scoring ``similarity <= 0.0``,
which is the contract the endpoint itself documents — "Zero-similarity
incidents are dropped" (``incident_recurrence.py:107``) and "the response
holds the five most similar matches" (``:116``) — and which
``test_v11_incident_recurrence.py``'s module docstring states a third time
with no group-0 carve-out. Group 0 did not: every fingerprint match was
appended unconditionally, and ``ranked.sort(key=lambda row: (row[0],
row[1]))`` orders group 0 ahead of group 1 *before* the ``[:SIMILAR_LIMIT]``
slice. Two consequences, both reachable in production:

* a zero-similarity group-0 row outranks every positive-similarity row, so
  the triage panel leads with incidents badged "Same pattern" at "0% match"
  (``frontend/src/app/dashboard/incidents/page.tsx`` renders ``similarity``
  and ``same_fingerprint`` with no client-side filtering); and
* once one fingerprint group holds ``SIMILAR_LIMIT`` (5) or more such rows
  they fill the entire response and the identical incident is **crowded out
  of it altogether** — during an active outage.

The state is produced by shipped endpoints only. ``record_incident_recurrence``
is the only writer of ``Incident.fingerprint`` and ``patch_incident`` writes
``title`` through a bare ``setattr`` loop, so ``PATCH /incidents/{id}``
leaves the row in its original fingerprint group while its *current* title
scores ``0.0`` against it. Every fixture below is
``POST /monitors`` -> ``POST /incidents`` -> ``PATCH /incidents/{id}``, and
each rename is checked two ways (the PATCH response title changed, and a
read-back GET shows the stored fingerprint did not move) so a future fix
that recomputes the fingerprint on PATCH cannot make this file pass by
quietly changing the subject.

The held-out property is in test 1: it asserts the response holds
**exactly one** row, so a plausible alternative fix that re-orders group 0
below group 1 instead of dropping the zero rows — which also puts the
identical incident first, and so passes an ordering-only assertion — still
fails. Tests 1 and 2 FAIL at the pre-fix head and PASS at the fixed one;
test 3 is the invariant guard that must hold at *both* heads, pinning that
the new filter cannot drop a legitimately identical incident.
"""
import pytest

from app.core.recurrence import incident_fingerprint, title_similarity

SIMILAR_URL = "/api/v1/incidents/{id}/similar"
INCIDENT_URL = "/api/v1/incidents/{id}"

TARGET_TITLE = "API is down"
# Normalizes to ("api", "down", "is") — the same token set as
# ``TARGET_TITLE`` in a different order and case, so it fingerprints
# identically on one monitor and scores exactly 1.0.
SAME_TOKENS_TITLE = "is DOWN api!"
# Ticket references, the shape a real operator renames an incident to.
# "PROJ-4471" normalizes to ("proj", "4471"): token-disjoint from
# {api, down, is}, so the Jaccard ratio is 0 shared / 5 unioned = 0.0.
# That is the *non-degenerate* zero — both sides tokenize, so the
# ``title_similarity`` branch that returns 1.0 for two empty token tuples
# is not involved.
RENAME_TITLES = [f"PROJ-{number}" for number in range(4471, 4477)]

#: Response fragments meaning the request never reached its handler. A load
#: error or an unhandled exception also yields a non-2xx / non-JSON answer,
#: so without this guard a broken harness could be mistaken for a verdict
#: about the ranking. Mirrors the ``_HARNESS_BREAKAGE`` list
#: ``test_issue263_alembic_percent_encoded_url`` uses for its alembic
#: subprocess.
_HARNESS_BREAKAGE = (
    "No module named",
    "ModuleNotFoundError",
    "ImportError",
    "Cannot find module",
    "Internal Server Error",
    "Traceback (most recent call last)",
)


def _answered(resp, *, status: int, label: str):
    """Assert ``resp`` is the endpoint's real answer and return its JSON."""
    assert resp.status_code == status, (
        f"{label}: expected HTTP {status}, got {resp.status_code}: {resp.text[:500]}"
    )
    for fragment in _HARNESS_BREAKAGE:
        assert fragment not in resp.text, (
            f"{label}: the endpoint never answered ({fragment!r} in the body), "
            f"so this says nothing about the ranking.\n{resp.text[:800]}"
        )
    payload = resp.json()
    assert payload is not None, f"{label}: the endpoint returned a null JSON body"
    return payload


async def _create_monitor(auth_client, name: str, url: str) -> int:
    resp = await auth_client.post("/api/v1/monitors", json={"name": name, "url": url})
    return _answered(resp, status=201, label=f"POST /monitors {name}")["id"]


async def _create_incident(auth_client, monitor_id: int, title: str) -> dict:
    resp = await auth_client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    return _answered(
        resp, status=201, label=f"POST /incidents {title!r} on monitor {monitor_id}"
    )


async def _rename_incident(
    auth_client, incident: dict, new_title: str, *, fingerprint: str
) -> None:
    """PATCH an incident's title, proving the stored fingerprint stayed put.

    Both halves matter: the title must have changed (otherwise the fixture
    never leaves the identical state) and the fingerprint must not have
    (otherwise the row leaves group 0 and the test stops reproducing #378).
    """
    incident_id = incident["id"]
    resp = await auth_client.patch(
        INCIDENT_URL.format(id=incident_id), json={"title": new_title}
    )
    patched = _answered(resp, status=200, label=f"PATCH /incidents/{incident_id}")
    assert patched["title"] == new_title, (
        f"PATCH /incidents/{incident_id} did not apply the title: "
        f"expected {new_title!r}, got {patched['title']!r}"
    )
    assert patched["fingerprint"] == fingerprint, (
        f"PATCH /incidents/{incident_id} recomputed the fingerprint "
        f"({patched['fingerprint']!r} != {fingerprint!r}), so this row is no "
        f"longer in the target's fingerprint group and the fixture no longer "
        f"reproduces #378"
    )
    # Read the row back rather than trusting the PATCH response alone: the
    # endpoint under test ranks the *stored* row.
    stored = _answered(
        await auth_client.get(INCIDENT_URL.format(id=incident_id)),
        status=200,
        label=f"GET /incidents/{incident_id} (read-back)",
    )
    assert stored["title"] == new_title, (
        f"GET /incidents/{incident_id} returned title {stored['title']!r}, "
        f"expected {new_title!r}"
    )
    assert stored["fingerprint"] == fingerprint, (
        f"the stored fingerprint of /incidents/{incident_id} moved to "
        f"{stored['fingerprint']!r}; #378 needs it unchanged at {fingerprint!r}"
    )


async def _get_similar(auth_client, incident_id: int) -> list[dict]:
    payload = _answered(
        await auth_client.get(SIMILAR_URL.format(id=incident_id)),
        status=200,
        label=f"GET /incidents/{incident_id}/similar",
    )
    assert isinstance(payload, list), (
        f"GET /incidents/{incident_id}/similar returned "
        f"{type(payload).__name__}, expected a list"
    )
    for row in payload:
        assert {"incident", "similarity", "same_fingerprint"} <= set(row), (
            f"GET /incidents/{incident_id}/similar returned a row missing "
            f"documented fields: {sorted(row)}"
        )
    return payload


async def test_zero_similarity_group0_row_is_dropped_not_merely_reordered(auth_client):
    """One renamed same-fingerprint row + one identical-title row (issue repro).

    Pre-fix the response is ``[renamed @ 0.0, identical @ 1.0]``: the row
    badged "Same pattern" at "0% match" ranks ahead of the incident that
    actually matches. Post-fix the zero-similarity row is dropped and the
    response holds exactly the identical incident — asserting the *length*,
    not just the order, is what makes this held-out: a fix that sorted
    group 0 below group 1 without dropping anything also puts the identical
    incident first, and returns two rows.
    """
    monitor_a = await _create_monitor(
        auth_client, "API", "https://api-378.test.io/health"
    )
    monitor_b = await _create_monitor(
        auth_client, "API secondary", "https://api-secondary-378.test.io/health"
    )

    target = await _create_incident(auth_client, monitor_a, TARGET_TITLE)
    renamed = await _create_incident(auth_client, monitor_a, TARGET_TITLE)
    await _rename_incident(
        auth_client, renamed, RENAME_TITLES[0], fingerprint=target["fingerprint"]
    )
    # Same title on a *different* monitor: the fingerprint covers the
    # target, so this row is group 1 (Jaccard) at similarity 1.0 — the
    # identical incident the panel must not lose to a renamed group mate.
    identical = await _create_incident(auth_client, monitor_b, TARGET_TITLE)
    assert identical["fingerprint"] != target["fingerprint"], (
        "the fixture depends on the identical-title row having a different "
        "fingerprint (different monitor), so that it lands in group 1"
    )

    results = await _get_similar(auth_client, target["id"])
    result_ids = [row["incident"]["id"] for row in results]

    assert results, (
        "the endpoint returned no similar incidents at all, so this says "
        "nothing about ranking"
    )
    assert len(results) == 1, (
        f"zero-similarity same-fingerprint rows were returned rather than "
        f"dropped: got {[(row['incident']['id'], row['similarity']) for row in results]}, "
        f"expected only the identical incident {identical['id']} at similarity 1.0"
    )
    assert result_ids == [identical["id"]], (
        f"expected [{identical['id']}], got {result_ids}"
    )
    assert results[0]["similarity"] == pytest.approx(1.0), results[0]
    # The dropped row was a group-0 row: it is the one that carried the
    # "Same pattern" badge at "0% match" in the triage panel.
    assert renamed["id"] not in result_ids, (
        f"the renamed row {renamed['id']} (similarity 0.0, same fingerprint) "
        f"was returned"
    )
    # The incident itself is never a candidate.
    assert target["id"] not in result_ids, result_ids
    # The documented contract, stated directly.
    assert all(row["similarity"] > 0.0 for row in results), results


async def test_five_renamed_group0_rows_do_not_crowd_out_the_identical_incident(
    auth_client,
):
    """The load-bearing case: 5 zero-similarity group-0 rows + 1 identical one.

    ``SIMILAR_LIMIT`` is 5, so pre-fix those five rows fill the whole
    response and the similarity-1.0 incident is absent from it entirely —
    not mis-ordered, *gone*. Asserted on ``incident.id`` rather than on
    ordering, because an ordering assertion cannot express absence.
    """
    monitor_a = await _create_monitor(
        auth_client, "API crowded", "https://api-crowded-378.test.io/health"
    )
    monitor_b = await _create_monitor(
        auth_client, "API crowded secondary",
        "https://api-crowded-secondary-378.test.io/health",
    )

    target = await _create_incident(auth_client, monitor_a, TARGET_TITLE)
    renamed_ids: list[int] = []
    for new_title in RENAME_TITLES[:5]:
        row = await _create_incident(auth_client, monitor_a, TARGET_TITLE)
        await _rename_incident(
            auth_client, row, new_title, fingerprint=target["fingerprint"]
        )
        renamed_ids.append(row["id"])
    identical = await _create_incident(auth_client, monitor_b, TARGET_TITLE)

    results = await _get_similar(auth_client, target["id"])
    result_ids = [row["incident"]["id"] for row in results]

    assert identical["id"] in result_ids, (
        f"the similarity-1.0 incident {identical['id']} was crowded out of "
        f"the response by {len(renamed_ids)} zero-similarity same-fingerprint "
        f"rows; got ids {result_ids} at similarities "
        f"{[row['similarity'] for row in results]}"
    )
    assert results[0]["incident"]["id"] == identical["id"], (
        f"the identical incident is present but not first: {result_ids}"
    )
    assert not (set(renamed_ids) & set(result_ids)), (
        f"zero-similarity renamed rows {sorted(set(renamed_ids) & set(result_ids))} "
        f"were returned"
    )
    assert len(results) == 1, (
        f"expected only the identical incident, got "
        f"{[(row['incident']['id'], row['similarity']) for row in results]}"
    )
    assert all(row["similarity"] > 0.0 for row in results), results
    assert target["id"] not in result_ids, result_ids


async def test_equal_fingerprint_and_unchanged_title_still_scores_one(auth_client):
    """The invariant that makes the filter safe: identical rows score 1.0.

    ``incident_fingerprint`` hashes the normalized title tokens, so two
    unpatched incidents on one monitor that share a fingerprint also share
    tokens and score exactly 1.0 — and the degenerate branches of
    ``title_similarity`` return 1.0, never 0.0. A row that is genuinely
    identical therefore survives the new group-0 filter, while a renamed row
    (same stored fingerprint, token-disjoint current title) is the only kind
    the filter removes. Asserted at the unit level and through the endpoint;
    this test passes at both heads and exists so the fix cannot be read as
    "drop group 0".
    """
    monitor = await _create_monitor(
        auth_client, "API invariant", "https://api-invariant-378.test.io/health"
    )
    target = await _create_incident(auth_client, monitor, TARGET_TITLE)
    same_tokens = await _create_incident(auth_client, monitor, SAME_TOKENS_TITLE)

    # Unit level: equal fingerprint + unchanged title set -> exactly 1.0.
    assert incident_fingerprint(monitor, None, TARGET_TITLE) == (
        incident_fingerprint(monitor, None, SAME_TOKENS_TITLE)
    ), "the fixture depends on these two titles sharing a fingerprint"
    assert title_similarity(TARGET_TITLE, SAME_TOKENS_TITLE) == pytest.approx(1.0)
    # The degenerate branches (both sides token-less) return 1.0, never 0.0,
    # so they can never be dropped by the new filter either.
    assert title_similarity("", "") == pytest.approx(1.0)
    assert title_similarity("", "!!! ???") == pytest.approx(1.0)
    # The zero the filter targets is the non-degenerate one: both sides
    # tokenize, intersection empty.
    assert title_similarity(TARGET_TITLE, RENAME_TITLES[0]) == pytest.approx(0.0)
    assert title_similarity("", TARGET_TITLE) == pytest.approx(0.0)

    # Endpoint level: the identical row is returned, badged same_fingerprint.
    assert same_tokens["fingerprint"] == target["fingerprint"], (
        "an unpatched same-token title on one monitor must fingerprint "
        "identically to the target"
    )
    results = await _get_similar(auth_client, target["id"])
    result_ids = [row["incident"]["id"] for row in results]
    assert result_ids == [same_tokens["id"]], results
    assert results[0]["similarity"] == pytest.approx(1.0), results[0]
    assert results[0]["same_fingerprint"] is True, results[0]
