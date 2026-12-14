"""Recurring incidents (V11.2): similar-incident lookup & clusters.

Two routers, registered side by side (the same split heartbeats.py and
runbooks.py use):

* ``similar_router`` (``/incidents``) — ``GET /incidents/{id}/similar``
  ranks the org's other incidents by how much they look like the given
  one: exact fingerprint matches first, then title-token Jaccard
  similarity. Top 5, never including the incident itself. Both
  candidate sources are bounded (issue #197): fingerprint matches are
  fetched directly by their indexed fingerprint within
  ``SIMILAR_FP_GROUP_CAP``, and the Jaccard pool is capped at the
  ``SIMILAR_CANDIDATE_CAP`` most recent incidents.
* ``router`` (``/incident-clusters``) — the recurring-pattern list
  (sorted by ``occurrence_count``, optional ``days`` window on
  ``last_seen``) and single-cluster fetch.

Both routers are read-only and open to every org member; every query is
scoped to the caller's org, so another org's rows 404 rather than leak.
"""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_org
from app.core.database import get_db
from app.core.recurrence import title_similarity
from app.models import Incident, IncidentCluster, Organization
from app.schemas import IncidentClusterRead, SimilarIncidentRead

similar_router = APIRouter(prefix="/incidents", tags=["incidents"])
router = APIRouter(prefix="/incident-clusters", tags=["incident-clusters"])

# How many similar incidents the panel shows (spec: top 5).
SIMILAR_LIMIT = 5
# Issue #197: bound on the Jaccard-ranking pool. Incident history is
# append-only and grows without bound, so the endpoint must not score
# every incident the org ever recorded to return five rows: the pool
# is the ``SIMILAR_CANDIDATE_CAP`` most recent other incidents (exact
# fingerprint matches are fetched separately by their indexed
# fingerprint, bounded by ``SIMILAR_FP_GROUP_CAP``). Trade-off: an
# incident whose only claim to similarity is older than the most recent
# SIMILAR_CANDIDATE_CAP non-matching incidents is no longer considered
# — a top-5 panel does not justify O(history) work per request.
SIMILAR_CANDIDATE_CAP = 500
# Issue #338: bound on the group-0 (exact fingerprint match) fetch.
#
# This is a COST bound, not a selection rule, and the distinction is
# the whole fix. Group 0 is ranked by descending similarity *after*
# the fetch, and the ``[:SIMILAR_LIMIT]`` slice happens after that
# sort, so the response is "the N most similar" only if the fetch
# delivers every member the ranking has to choose between. Bounding
# this fetch at ``SIMILAR_LIMIT`` made the endpoint return the N
# *newest* matches as soon as a group outgrew N, silently preferring
# recency over similarity — the "most slots group 0 can occupy in the
# top-5" argument is true of the slot count and says nothing about
# which incidents fill those slots.
#
# Group 0 is therefore read under a bound far above the response size.
# It is a much smaller set than the pool this endpoint already scores:
# one recurrence group is a single monitor/heartbeat target plus one
# normalized title, whereas ``SIMILAR_CANDIDATE_CAP`` guards the
# org-wide append-only history.
#
# Trade-off, stated rather than implied: a group larger than this cap
# is still truncated newest-first, so recency can still beat similarity
# for a group of more than SIMILAR_FP_GROUP_CAP same-fingerprint
# incidents whose titles have diverged (a title PATCH does not
# recompute the fingerprint, so patched rows stay in the group at a
# lower similarity than their group-mates). Raising the cap narrows
# that window; it cannot close it, because ``title_similarity`` is a
# Python-side Jaccard over normalized tokens and cannot be expressed in
# SQL, so no query can order a fingerprint group by similarity.
#
# A separate constant from ``SIMILAR_CANDIDATE_CAP`` even though both
# are 500 today: they bound different sets and must stay free to move
# independently.
SIMILAR_FP_GROUP_CAP = 500
# Default window for the cluster list; ?days= narrows it.
DEFAULT_CLUSTER_DAYS = 90


async def _get_org_incident(
    db: AsyncSession, org: Organization, incident_id: int
) -> Incident:
    incident = await db.get(Incident, incident_id)
    if incident is None or incident.org_id != org.id:
        raise HTTPException(status_code=404, detail="Incident not found")
    return incident


@similar_router.get("/{incident_id}/similar", response_model=list[SimilarIncidentRead])
async def list_similar_incidents(
    incident_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[SimilarIncidentRead]:
    """Top-5 incidents that look like the given one (V11.2).

    Ranking: incidents sharing the exact fingerprint (same monitor /
    heartbeat target *and* the same normalized title tokens) come
    first, most similar first with recency breaking ties; the rest are
    ranked by title-token Jaccard similarity, then recency.
    Zero-similarity incidents are dropped.

    Issue #197 bounded both candidate sources before scoring, so the
    request's cost no longer grows with the org's total incident
    history. Issue #338 corrects how the group-0 half of that bound was
    justified: exact fingerprint matches are fetched directly by the
    indexed ``fingerprint`` column, newest first, bounded by
    ``SIMILAR_FP_GROUP_CAP`` — a cost bound, not a selection rule. The
    ranking and the ``[:SIMILAR_LIMIT]`` slice both happen after the
    fetch, so the response holds the five most similar matches rather
    than the five newest for any group up to that bound. Bounding group
    0 at ``SIMILAR_LIMIT`` instead made a larger group return its
    newest members: the old "the most slots group 0 can occupy in the
    top-5" justification is true of the slot count and silent about
    which incidents fill them, and its fallback — "for unpatched titles
    a same-fingerprint pair always scores 1.0, so recency is the
    documented tie-break anyway" — only holds while titles are
    unpatched. The fingerprint is stamped at creation and never
    recomputed, and ``patch_incident`` sets ``title`` without
    recomputing it, so a PATCHed row stays in its group at a lower
    similarity than its group-mates; that is exactly the case the
    ranking exists to order. The residual trade-off is a group larger
    than ``SIMILAR_FP_GROUP_CAP``, still truncated newest-first. The
    Jaccard pool is the ``SIMILAR_CANDIDATE_CAP`` most recent other
    incidents, fingerprint matches excluded in SQL. Each candidate's
    similarity is computed once and reused for the returned rows (the
    old code recomputed it for the five rows it returned).
    """
    incident = await _get_org_incident(db, org, incident_id)

    # Group 0: exact fingerprint matches. Fetched newest-first under
    # SIMILAR_FP_GROUP_CAP, which bounds this request's cost and does
    # NOT select the response — the similarity sort below and the
    # [:SIMILAR_LIMIT] slice after it do that. Similarity is computed
    # per match (at most SIMILAR_FP_GROUP_CAP times) so a title patched
    # after creation reports its true current similarity, exactly as the
    # old code did. Capping this fetch at SIMILAR_LIMIT (issue #338) is
    # what made a larger group return its newest members instead of its
    # most similar ones.
    fp_rows: list[tuple[int, float, float, Incident]] = []
    if incident.fingerprint is not None:
        fp_matches = (
            await db.scalars(
                select(Incident)
                .where(
                    Incident.org_id == org.id,
                    Incident.fingerprint == incident.fingerprint,
                    Incident.id != incident.id,
                )
                .order_by(Incident.started_at.desc())
                .limit(SIMILAR_FP_GROUP_CAP)
            )
        ).all()
        for candidate in fp_matches:
            similarity = title_similarity(incident.title, candidate.title)
            # Issue #378: group 0 is not exempt from this endpoint's own
            # contract — "Zero-similarity incidents are dropped" (and "the
            # response holds the five most similar matches"). A row keeps the
            # fingerprint it was created with, because ``patch_incident`` sets
            # ``title`` without recomputing it, so a renamed incident can sit
            # in this group at similarity 0.0. Appending those unconditionally
            # meant the ``(group, -similarity)`` sort ranked a 0% match ahead
            # of every positive one — the panel led with "Same pattern"
            # incidents at "0% match" — and once the group held
            # ``SIMILAR_LIMIT`` of them they filled the whole response,
            # crowding the identical incident out of it entirely. The Jaccard
            # loop below has always filtered here; mirroring it makes the
            # sort and the ``[:SIMILAR_LIMIT]`` slice mean what they claim.
            #
            # The filter can only remove rows that are already wrong. A pair
            # sharing a fingerprint and an unchanged title scores exactly 1.0
            # — the fingerprint hashes the normalized tokens, and
            # ``title_similarity``'s degenerate branches return 1.0, never
            # 0.0 — so nothing legitimately identical is dropped, and
            # ``test_issue378_similar_zero_similarity_group0`` pins both halves.
            if similarity <= 0.0:
                continue
            fp_rows.append((0, -similarity, similarity, candidate))

    # Group 1: Jaccard ranking over a recency-capped pool of the org's
    # other incidents (issue #197). Fingerprint matches are excluded in
    # SQL so the LIMIT budget goes entirely to Jaccard candidates;
    # NULL fingerprints (pre-V11.2 rows) are kept — they can never
    # equal the target's fingerprint, exactly as the old Python
    # comparison treated them.
    pool = select(Incident).where(
        Incident.org_id == org.id,
        Incident.id != incident.id,
    )
    if incident.fingerprint is not None:
        pool = pool.where(
            or_(
                Incident.fingerprint.is_(None),
                Incident.fingerprint != incident.fingerprint,
            )
        )
    candidates = (
        await db.scalars(
            pool.order_by(Incident.started_at.desc()).limit(SIMILAR_CANDIDATE_CAP)
        )
    ).all()

    scored: list[tuple[int, float, float, Incident]] = []
    for candidate in candidates:
        similarity = title_similarity(incident.title, candidate.title)
        if similarity <= 0.0:
            continue
        # Group 1 = Jaccard candidate; within a group, higher
        # similarity first (the candidates are already newest-first).
        scored.append((1, -similarity, similarity, candidate))

    # Group 0 outranks group 1; within a group, higher similarity
    # first. The sort is stable and both lists are newest-first, so
    # recency breaks ties — the old code's order, over the bounded
    # candidate sets.
    ranked = fp_rows + scored
    ranked.sort(key=lambda row: (row[0], row[1]))

    return [
        SimilarIncidentRead(
            incident=candidate,
            similarity=similarity,
            same_fingerprint=group == 0,
        )
        for group, _neg_sim, similarity, candidate in ranked[:SIMILAR_LIMIT]
    ]


@router.get("", response_model=list[IncidentClusterRead])
async def list_incident_clusters(
    days: int = Query(default=DEFAULT_CLUSTER_DAYS, ge=1, le=3650),
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[IncidentCluster]:
    """Recurring-incident patterns, most-recurring first (V11.2).

    ``days`` bounds how far back ``last_seen`` may fall — a pattern
    whose latest occurrence is older than the window drops out.
    """
    cutoff = datetime.now(UTC) - timedelta(days=days)
    clusters = (
        await db.scalars(
            select(IncidentCluster)
            .where(
                IncidentCluster.org_id == org.id,
                IncidentCluster.last_seen >= cutoff,
            )
            .order_by(
                IncidentCluster.occurrence_count.desc(),
                IncidentCluster.last_seen.desc(),
            )
        )
    ).all()
    return list(clusters)


@router.get("/{cluster_id}", response_model=IncidentClusterRead)
async def get_incident_cluster(
    cluster_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> IncidentCluster:
    """One recurring-incident pattern (404 across orgs, V11.2)."""
    cluster = await db.get(IncidentCluster, cluster_id)
    if cluster is None or cluster.org_id != org.id:
        raise HTTPException(status_code=404, detail="Cluster not found")
    return cluster
