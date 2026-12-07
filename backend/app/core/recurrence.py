"""Incident recurrence: fingerprints & cluster upserts (V11.2).

Shared by every incident-creation path — the manual incidents API, the
incident-template trigger, inbound alert ingest and the check worker —
so the helpers live in ``app.core`` (the worker imports only from
``app.core`` / ``app.models``, never ``app.api.*``).

A fingerprint is ``"<source>:<hash>"`` where the source says what the
incident is about (``m<monitor_id>`` / ``h<heartbeat_id>`` / ``none``
for standalone inbound alerts) and the hash covers the normalized
title tokens: lowercased ``[a-z0-9]+`` words, deduped and sorted. Two
incidents with the same target and the same word set — in any order,
case or punctuation — fingerprint identically and land in the same
``incident_clusters`` row. Incidents carry no separate cause field, so
the title is the normalization target.
"""

import hashlib
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Incident, IncidentCluster

_TOKEN_RE = re.compile(r"[a-z0-9]+")


def normalize_tokens(text: str) -> tuple[str, ...]:
    """The normalized word tokens of ``text`` (or a title/cause string).

    Lowercased ``[a-z0-9]+`` runs — punctuation and whitespace are
    separators, so "API-500s!!" and "api 500s" normalize identically.
    Deduped and sorted so token *order* never affects the result.
    """
    return tuple(sorted(set(_TOKEN_RE.findall((text or "").lower()))))


def incident_fingerprint(
    monitor_id: int | None, heartbeat_id: int | None, title: str
) -> str:
    """Stable recurrence fingerprint for one incident.

    Exactly one of ``monitor_id`` / ``heartbeat_id`` is set for monitor
    and heartbeat incidents; inbound-alert incidents set neither. The
    hash covers the title tokens joined with single spaces, prefixed by
    the source so the same title on two monitors (or on no monitor)
    never clusters together.
    """
    if monitor_id is not None:
        source = f"m{monitor_id}"
    elif heartbeat_id is not None:
        source = f"h{heartbeat_id}"
    else:
        source = "none"
    tokens = " ".join(normalize_tokens(title))
    digest = hashlib.sha1(f"{source}|{tokens}".encode()).hexdigest()[:16]
    return f"{source}:{digest}"


def title_similarity(a: str, b: str) -> float:
    """Jaccard similarity (0.0–1.0) of two titles' normalized tokens."""
    tokens_a = set(normalize_tokens(a))
    tokens_b = set(normalize_tokens(b))
    if not tokens_a and not tokens_b:
        # Degenerate: two titles with no alphanumerics at all — treat
        # them as identical rather than undefined.
        return 1.0
    if not tokens_a or not tokens_b:
        return 0.0
    return len(tokens_a & tokens_b) / len(tokens_a | tokens_b)


async def record_incident_recurrence(
    db: AsyncSession, org_id: int, incident: Incident
) -> IncidentCluster:
    """Stamp ``incident.fingerprint`` and upsert its cluster row.

    Call right after the incident has been flushed (so it carries an
    id) and *before* the caller's commit — the fingerprint, the cluster
    and the incident land in one transaction. First sighting creates
    the cluster (``occurrence_count=1``, ``first_seen`` = ``last_seen``
    = now); every repeat increments the count and advances
    ``last_seen``. ``now`` is used rather than ``incident.started_at``
    because that column is a server default on some creation paths and
    reading it back post-flush would need an extra refresh.
    """
    fingerprint = incident_fingerprint(
        incident.monitor_id, incident.heartbeat_id, incident.title
    )
    incident.fingerprint = fingerprint
    now = datetime.now(UTC)
    cluster = await db.scalar(
        select(IncidentCluster).where(
            IncidentCluster.org_id == org_id,
            IncidentCluster.fingerprint == fingerprint,
        )
    )
    if cluster is None:
        cluster = IncidentCluster(
            org_id=org_id,
            fingerprint=fingerprint,
            title=incident.title[:255],
            occurrence_count=1,
            first_seen=now,
            last_seen=now,
        )
        db.add(cluster)
    else:
        cluster.occurrence_count += 1
        cluster.last_seen = now
    return cluster
