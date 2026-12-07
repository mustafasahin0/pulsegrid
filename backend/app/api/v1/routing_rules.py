"""Notification routing rules & route simulator (V9.3).

Org-scoped CRUD for an org's ordered notification-routing table, plus
``POST /api/v1/routing-rules/simulate`` — the route simulator. Given a
candidate alert payload (``{severity, tags}``) it returns every rule that
would fire, in the order they would fire:

* the rule must be ``is_active``,
* its ``match_severity`` — when set — must equal the payload's severity,
  and
* its ``match_tag`` — when set — must be one of the payload's tags.

A filter that is unset matches anything, so a rule with neither set is the
catch-all. Matching runs after the priority-ordered fetch so the
"NULL means any" semantics stay readable and dialect-independent (the
number of rules per org is small).

Reads are open to every authenticated org member; mutations (and the
simulator's writes — there are none) require owner/admin. Simulation is
read-only, so members may run it too.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import WriterRole, get_current_org
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.models import Organization, RoutingRule
from app.schemas import (
    RouteSimulateRequest,
    RoutingRuleCreateRequest,
    RoutingRulePatchRequest,
    RoutingRuleRead,
)

router = APIRouter(prefix="/routing-rules", tags=["routing-rules"])

#: Rules are reported in this order — lower priority fires first, ties on id.
_ORDER = (RoutingRule.priority.asc(), RoutingRule.id.asc())


async def _get_org_rule(
    db: AsyncSession, org: Organization, rule_id: int
) -> RoutingRule:
    rule = await db.get(RoutingRule, rule_id)
    if rule is None or rule.org_id != org.id:
        raise HTTPException(status_code=404, detail="Routing rule not found")
    return rule


def _rule_matches(rule: RoutingRule, severity: str | None, tags: list[str]) -> bool:
    """Would ``rule`` fire for this candidate alert payload?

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


def _audit_metadata(rule: RoutingRule) -> dict[str, object]:
    """Audit fields for a rule.

    ``target_config`` is deliberately left out — it holds webhook URLs and
    email addresses (same reasoning as alert channels).
    """
    return {
        "name": rule.name,
        "priority": rule.priority,
        "target_channel": rule.target_channel,
        "is_active": rule.is_active,
    }


# --- CRUD ---------------------------------------------------------------------
@router.get("", response_model=list[RoutingRuleRead])
async def list_routing_rules(
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[RoutingRule]:
    """The routing table — active and inactive, priority ascending."""
    query = select(RoutingRule).where(RoutingRule.org_id == org.id)
    return list((await db.scalars(query.order_by(*_ORDER))).all())


@router.post(
    "", response_model=RoutingRuleRead, status_code=status.HTTP_201_CREATED
)
async def create_routing_rule(
    body: RoutingRuleCreateRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> RoutingRule:
    rule = RoutingRule(
        org_id=org.id,
        name=body.name,
        priority=body.priority,
        match_severity=body.match_severity,
        match_tag=body.match_tag,
        target_channel=body.target_channel,
        is_active=body.is_active,
    )
    rule.target_config = body.target_config  # property serializes to JSON
    db.add(rule)
    await db.flush()  # assign the PK so the audit row can reference it
    await record_audit(
        db,
        org.id,
        "routing_rule.create",
        resource_type="routing_rule",
        resource_id=rule.id,
        actor_user_id=actor_id,
        metadata=_audit_metadata(rule),
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(rule)
    return rule


# NOTE: declared before ``/{rule_id}`` so the literal ``simulate`` segment
# is never captured by that route's int path converter.
@router.post("/simulate", response_model=list[RoutingRuleRead])
async def simulate_routing(
    body: RouteSimulateRequest,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> list[RoutingRule]:
    """Return the rules that would fire for a candidate alert payload.

    Active rules only, priority ascending (ties on id) — the order a real
    dispatch would walk them. An empty payload (no severity, no tags)
    matches exactly the rules whose filters are all unset.
    """
    rules = (
        await db.scalars(
            select(RoutingRule)
            .where(RoutingRule.org_id == org.id)
            .order_by(*_ORDER)
        )
    ).all()
    return [rule for rule in rules if _rule_matches(rule, body.severity, body.tags)]


@router.get("/{rule_id}", response_model=RoutingRuleRead)
async def get_routing_rule(
    rule_id: int,
    org: Organization = Depends(get_current_org),
    db: AsyncSession = Depends(get_db),
) -> RoutingRule:
    return await _get_org_rule(db, org, rule_id)


@router.patch("/{rule_id}", response_model=RoutingRuleRead)
async def update_routing_rule(
    rule_id: int,
    body: RoutingRulePatchRequest,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> RoutingRule:
    rule = await _get_org_rule(db, org, rule_id)
    updates = body.model_dump(exclude_unset=True)
    for field, value in updates.items():
        setattr(rule, field, value)
    await record_audit(
        db,
        org.id,
        "routing_rule.update",
        resource_type="routing_rule",
        resource_id=rule.id,
        actor_user_id=actor_id,
        metadata={"changed": sorted(updates), **_audit_metadata(rule)},
        ip_address=ip_addr,
    )
    await db.commit()
    await db.refresh(rule)
    return rule


@router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_routing_rule(
    rule_id: int,
    org: Organization = Depends(get_current_org),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> None:
    rule = await _get_org_rule(db, org, rule_id)
    name = rule.name
    await db.delete(rule)
    await record_audit(
        db,
        org.id,
        "routing_rule.delete",
        resource_type="routing_rule",
        resource_id=rule.id,
        actor_user_id=actor_id,
        metadata={"name": name},
        ip_address=ip_addr,
    )
    await db.commit()
