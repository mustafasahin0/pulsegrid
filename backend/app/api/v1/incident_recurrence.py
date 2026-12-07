"""Recurring incidents (V11.2): similar-incident lookup & clusters.

Two routers, registered side by side (the same split heartbeats.py and
runbooks.py use):

* ``similar_router`` (``/incidents``) — ``GET /incidents/{id}/similar``
  ranks the org's other incidents by how much they look like the given
  one: exact fingerprint matches first, then title-token Jaccard
  similarity. Top 5, never including the incident itself.
* ``router`` (``/incident-clusters``) — the recurring-pattern list
  (sorted by ``occurrence_count``, optional ``days`` window on
  ``last_seen``) and single-cluster fetch.

Both routers are read-only and open to every org member; every query is
scoped to the caller's org, so another org's rows 404 rather than leak.
"""

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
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
    first, newest first; the rest are ranked by title-token Jaccard
    similarity, then recency. Zero-similarity incidents are dropped.
    """
    incident = await _get_org_incident(db, org, incident_id)
    candidates = (
        await db.scalars(
            select(Incident)
            .where(Incident.org_id == org.id, Incident.id != incident.id)
            .order_by(Incident.started_at.desc())
        )
    ).all()

    scored: list[tuple[int, float, Incident]] = []
    for candidate in candidates:
        same_fp = (
            incident.fingerprint is not None
            and candidate.fingerprint == incident.fingerprint
        )
        similarity = title_similarity(incident.title, candidate.title)
        if not same_fp and similarity <= 0.0:
            continue
        # Group 0 = exact fingerprint match; within a group, higher
        # similarity first (the candidates are already newest-first).
        scored.append((0 if same_fp else 1, -similarity, candidate))
    scored.sort(key=lambda row: (row[0], row[1]))

    return [
        SimilarIncidentRead(
            incident=candidate,
            similarity=title_similarity(incident.title, candidate.title),
            same_fingerprint=group == 0,
        )
        for group, _neg_sim, candidate in scored[:SIMILAR_LIMIT]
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
