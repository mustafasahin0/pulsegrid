"""Incident recurrence: fingerprints & cluster upserts (V11.2).

Shared by every incident-creation path — the manual incidents API, the
incident-template trigger, inbound alert ingest and the check worker —
so the helpers live in ``app.core`` (the worker imports only from
``app.core`` / ``app.models``, never ``app.api.*``).

A fingerprint is ``"<source>:<hash>"`` where the source says what the
incident is about (``m<monitor_id>`` / ``h<heartbeat_id>`` / ``none``
for standalone inbound alerts) and the hash covers the normalized
title tokens: lowercased Unicode word runs, deduped and sorted. Two
incidents with the same target and the same word set — in any order,
case or punctuation — fingerprint identically and land in the same
``incident_clusters`` row. Incidents carry no separate cause field, so
the title is the normalization target.
"""

import hashlib
import logging
import re
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Incident, IncidentCluster

logger = logging.getLogger("pulsegrid.recurrence")

# Unicode-aware word runs: ``\w`` minus the underscore, i.e. exactly the
# characters ``str.isalnum()`` accepts, in any script. ``str`` patterns are
# Unicode by default in Python 3, so no ``re.UNICODE`` flag is needed.
#
# Two properties this pattern is chosen for, both measured (#246):
#
# 1. It is *identical* to the previous ASCII-only ``[a-z0-9]+`` on every
#    pure-ASCII input — verified over all 1-, 2- and 3-character
#    combinations of printable ASCII plus the punctuation-bearing titles
#    the suite exercises (839,528 samples; zero mismatches for both
#    ``normalize_tokens`` and ``incident_fingerprint``). So the
#    fingerprint of every already-stored ASCII incident is unchanged.
# 2. It yields real tokens for CJK, Cyrillic, Greek, Arabic, Hebrew,
#    Thai and Devanagari titles, which the ASCII class collapsed to an
#    empty tuple — and an empty tuple fingerprints to the *same* digest
#    for every non-Latin title on a target, merging unrelated
#    incidents into one ``incident_clusters`` row.
#
# Deliberately *not* ``\w+``: ``\w`` includes the underscore, so it would
# turn ``database_down`` into one token instead of two and silently
# re-tokenize every underscore-containing ASCII title — a far more common
# input than the non-Latin case this fixes.
_TOKEN_RE = re.compile(r"[^\W_]+")


def normalize_tokens(text: str) -> tuple[str, ...]:
    r"""The normalized word tokens of ``text`` (or a title/cause string).

    Lowercased Unicode word runs (``[^\W_]+``) — punctuation, whitespace
    and the underscore are separators, so "API-500s!!" and "api 500s"
    normalize identically. Deduped and sorted so token *order* never
    affects the result.

    The tuple is empty only when ``text`` has no alphanumeric character
    in *any* script ("", "!!! ???"); every non-Latin-script title now
    yields real tokens rather than an empty tuple (#246).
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

    The fingerprint carries **no scheme version**: ``<source>:<digest>``
    is the whole string and nothing parses it — every consumer compares
    it for equality (``Incident.fingerprint`` /
    ``IncidentCluster.fingerprint``, both opaque ``String`` columns) and
    the API surfaces it as an opaque string. So changing
    ``normalize_tokens`` silently changes the digest of any title whose
    tokens change, and old and new digests are indistinguishable in the
    stored data.

    That was measured and accepted deliberately for the #246 tokenizer
    fix rather than papered over with a version prefix:

    * Pure-ASCII titles are *provably* unchanged (see ``_TOKEN_RE``), so
      every existing ASCII cluster keeps its fingerprint and its whole
      occurrence history. Those are the only clusters that were ever
      correct.
    * Non-Latin titles all collapsed onto one digest per target, so
      their clusters were already wrong — merging distinct incidents.
      Re-forming them is strictly an improvement, not a loss.
    * Accented-Latin titles change digest too. Their tokens were already
      mangled by the ASCII class ("réseau" → ``('r', 'seau')``), so such
      a cluster was built on corrupted tokens; its history re-forms from
      the next occurrence. This is the one real cost, and it is disclosed
      in the PR rather than claimed away.

    A version prefix would orphan *every* existing cluster, including the
    healthy ASCII ones, to fix the incorrect ones — a strictly worse
    trade. Clusters therefore re-form from the next incident of a changed
    title, and no migration is required.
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
        # Degenerate, and now *intentional* rather than incidental (#246).
        #
        # Before the Unicode tokenizer this branch also caught titles that
        # merely *failed* to tokenize — any non-Latin-script title, which
        # is how two unrelated incidents came back as similarity 1.0.
        # Now an empty tuple means only what it always claimed: the title
        # has no alphanumeric character in any script ("", "!!!", "???").
        #
        # For that residual case 1.0 is kept deliberately. Jaccard is
        # 0/0 — undefined — and a value must be chosen; 0.0 would assert
        # that the two titles *differ*, which is just as unevidenced as
        # asserting they match. 1.0 also stays consistent with the caller
        # (`incident_recurrence.list_similar_incidents`), where a pair
        # reaching this branch necessarily shares a fingerprint and is
        # reported with ``same_fingerprint=true``. Such pairs are ranked
        # by recency, which is the endpoint's documented tie-break.
        return 1.0
    if not tokens_a or not tokens_b:
        # Exactly one side tokenized: the intersection is empty, so the
        # Jaccard value is 0.0 — not the degenerate "identical" above.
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

    Race-safe upsert (#147). The SELECT-then-INSERT below can collide
    with a concurrent creator that committed the same
    ``(org_id, fingerprint)`` row in between; the loser's INSERT then
    violates ``uq_incident_clusters_org_fingerprint``. The INSERT runs
    inside a SAVEPOINT, so a collision rolls back *only* the cluster
    insert — never the caller's incident, which is already flushed in
    the outer transaction and whose loss on a worker check path would be
    a missed page (strictly worse than a stale ``occurrence_count``).
    The loser then re-reads the winner's row and increments it, so the
    occurrence is counted and the incident still commits. This is the
    mid-transaction analogue of ``usage._get_or_provision_quota`` minus
    its ``rollback``/``commit``: a bare rollback here would discard the
    incident and a commit would publish the caller's half-built
    transaction, so the savepoint is the only safe unit.

    A collision the re-read cannot attribute to this fingerprint (no row
    found) is *not* the race — ``(org_id, fingerprint)`` is the table's
    only unique constraint besides the primary key — so it is a genuine
    constraint failure (e.g. an ``org_id`` FK violation) and is
    re-raised to stay visible, mirroring
    ``status_subscribers.settle_race_loser``. That helper also fails
    **open** when the re-read itself raises, and so does this: the
    ``IntegrityError`` is positive evidence a conflicting cluster row
    exists, and on this alerting path a lost incident (a missed page) is
    strictly worse than a stale ``occurrence_count``. We cannot
    increment a winner we cannot read, so the caller's already-flushed
    incident is left to commit un-counted instead of raising and rolling
    the whole transaction back. (The returned cluster is inert in this
    branch — no call site reads this helper's return value.)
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
    if cluster is not None:
        # Sequential repeat of an existing pattern: increment it.
        cluster.occurrence_count += 1
        cluster.last_seen = now
        return cluster

    # First sighting in this transaction. Build the row, then insert it
    # under a SAVEPOINT so a concurrent-commit collision rolls back only
    # this insert and leaves the caller's flushed incident intact.
    new_cluster = IncidentCluster(
        org_id=org_id,
        fingerprint=fingerprint,
        title=incident.title[:255],
        occurrence_count=1,
        first_seen=now,
        last_seen=now,
    )
    try:
        async with db.begin_nested():
            db.add(new_cluster)
            await db.flush()
    except IntegrityError:
        # The savepoint has been released; settle the race by adopting
        # the winner's row — the sequential path's behaviour — so this
        # occurrence is counted rather than dropped.
        try:
            winner = await db.scalar(
                select(IncidentCluster).where(
                    IncidentCluster.org_id == org_id,
                    IncidentCluster.fingerprint == fingerprint,
                )
            )
        except SQLAlchemyError as exc:
            # Fail open, mirroring status_subscribers.settle_race_loser:
            # the IntegrityError proves a conflicting cluster row exists,
            # and a lost incident (missed page) is worse than a stale
            # count. We cannot increment a winner we cannot read, so the
            # caller's flushed incident is left to commit un-counted
            # rather than raising and rolling the transaction back. Only
            # exception types are logged — the driver message can embed
            # row values on PostgreSQL. The returned cluster is inert:
            # no call site reads this helper's return value.
            logger.warning(
                "Incident-cluster race re-read failed after a "
                "duplicate-key error (org_id=%s conflict=%s re-read=%s); "
                "letting the incident commit un-counted rather than "
                "discarding it.",
                org_id,
                type(exc).__name__,
                type(exc).__name__,
            )
            return new_cluster
        if winner is None:
            # Not the (org_id, fingerprint) race: a genuine constraint
            # failure. Re-raise so it stays visible and retryable.
            raise
        winner.occurrence_count += 1
        winner.last_seen = now
        return winner
    return new_cluster
