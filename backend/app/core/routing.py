"""Notification routing rule matching (V9.3, issue #129).

One source of truth for *"would this rule fire for this candidate alert?"*,
shared by the two callers that must never disagree about it:

* the route simulator (``app.api.v1.routing_rules``), which reports the
  rules that would fire in the order a dispatch would walk them, and
* the real dispatch path (``app.worker.dispatch_alerts``), which delivers
  to the targets of the rules that fire.

Before issue #129 the matcher lived only inside the simulator's router, so
the simulator could promise a routing that no dispatch path performed and
``target_config`` destinations received nothing. It lives in ``app.core``
because the worker imports only from ``app.core`` / ``app.models``, never
``app.api.*`` — the same reason :mod:`app.core.recurrence` exists.

Match semantics are ``RoutingRule``'s documented contract: a rule fires when
it is active *and* every filter that is **set** is satisfied — a NULL
``match_severity`` covers any severity, a NULL ``match_tag`` covers any tag
set (a set ``match_tag`` must be one of the payload's tags). Rules fire in
``priority`` ascending order, ties broken on ``id``.
"""
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import RoutingRule

#: The order rules fire in — lower priority first, ties on id.
RULE_ORDER = (RoutingRule.priority.asc(), RoutingRule.id.asc())


def rule_matches(rule: RoutingRule, severity: str | None, tags: list[str]) -> bool:
    """Would *rule* fire for a candidate payload of this severity and tags?

    Every filter that is *set* must be satisfied; an unset filter matches
    anything, so a rule with neither set is the catch-all. Inactive rules
    never match.
    """
    if not rule.is_active:
        return False
    if rule.match_severity is not None and rule.match_severity != severity:
        return False
    if rule.match_tag is not None and rule.match_tag not in tags:
        return False
    return True


async def org_rules(db: AsyncSession, org_id: int) -> list[RoutingRule]:
    """Every routing rule of *org_id* — active and inactive — in fire order.

    Inactive rules are fetched too because the routing table's own reads
    list them; :func:`rules_firing` is what excludes them.
    """
    stmt = (
        select(RoutingRule)
        .where(RoutingRule.org_id == org_id)
        .order_by(*RULE_ORDER)
    )
    return list((await db.scalars(stmt)).all())


def rules_firing(
    rules: list[RoutingRule], severity: str | None, tags: list[str]
) -> list[RoutingRule]:
    """The subset of *rules* that fire for this candidate, in fire order."""
    return [rule for rule in rules if rule_matches(rule, severity, tags)]
