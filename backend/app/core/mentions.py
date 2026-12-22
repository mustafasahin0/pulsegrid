"""Incident comment mention parsing and resolution.

Mention syntax is ``@[Display Name]:<user_id>`` (e.g. ``@[Jane Doe]:42``).
The bracket text is untrusted display text only — the numeric id is the
authoritative identity, and resolution keeps only ids that are current
members of the incident's org (excluding the author). No worker imports
here so the router and tests can both use this module.
"""
import re

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import Membership, User

MENTION_RE = re.compile(r"@\[([^\]\n]{1,120})\]:(\d+)")
MAX_MENTIONS = 20


def parse_mention_ids(body: str) -> list[int]:
    """Distinct parsed mention ids, first-appearance order."""
    seen: set[int] = set()
    ordered: list[int] = []
    for match in MENTION_RE.finditer(body):
        uid = int(match.group(2))
        if uid not in seen:
            seen.add(uid)
            ordered.append(uid)
    return ordered


def check_mention_cap(body: str) -> None:
    """Raise ValueError when distinct parsed tokens exceed the cap.

    The cap counts parsed tokens, not resolved ones, so a body full of
    bogus ids cannot bypass it. Callers map this to a 422.
    """
    if len(parse_mention_ids(body)) > MAX_MENTIONS:
        raise ValueError("Too many mentions (max 20)")


async def resolve_mentions(
    db: AsyncSession, org_id: int, body: str, author_id: int | None
) -> list[int]:
    """Resolve mention ids to current org members, first-appearance order.

    Silently drops unknown ids, non-members of ``org_id``, and the
    author. Assumes the mention cap has already been checked.
    """
    parsed = parse_mention_ids(body)
    candidates = [uid for uid in parsed if uid != author_id]
    if not candidates:
        return []
    rows = (
        await db.scalars(
            select(User.id)
            .join(Membership, Membership.user_id == User.id)
            .where(Membership.org_id == org_id, User.id.in_(candidates))
        )
    ).all()
    member_ids = set(rows)
    return [uid for uid in candidates if uid in member_ids]
