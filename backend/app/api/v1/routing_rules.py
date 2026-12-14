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

Issue #129: the matcher and the fire order live in :mod:`app.core.routing`,
shared with the real dispatch path (``app.worker.dispatch_alerts``) — the
simulator reports the rules a dispatch *would* walk, and since #129 it
reports exactly the ones it does.

Reads are open to every authenticated org member; mutations (and the
simulator's writes — there are none) require owner/admin. Simulation is
read-only, so members may run it too. Issue #87: because reads are
member-open while ``target_config`` holds channel credentials (the same
reasoning as the audit metadata below and alert channels, #69), the
member-facing reads mask the credential keys for everyone but a *human*
writer role — API keys of either scope included.
"""
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import (
    WriterRole,
    get_current_membership,
    get_current_org,
    is_api_key_principal,
)
from app.api.v1.audit import client_ip, get_actor_id, record_audit
from app.core.database import get_db
from app.core.redact import (
    REDACTED_VALUE,
    can_reveal_credentials,
    redacted_value_keys,
)
from app.core.routing import org_rules, rules_firing
from app.models import Membership, Organization, RoutingRule
from app.schemas import (
    RouteSimulateRequest,
    RoutingRuleCreateRequest,
    RoutingRulePatchRequest,
    RoutingRuleRead,
)

router = APIRouter(prefix="/routing-rules", tags=["routing-rules"])

#: ``target_config`` keys holding third-party credentials: the channel
#: webhook capability URL and the Telegram bot token — the same credential
#: set #69 masks for alert-channel config. A read-only member (and an API
#: key of either scope — #87, mirroring #64/#69/#70) must never receive
#: them on a member-facing read; only the writer roles that create and
#: rotate routing targets do.
_SECRET_CONFIG_KEYS = ("webhook_url", "bot_token")


def _rule_read(rule: RoutingRule, *, reveal_secrets: bool) -> RoutingRuleRead:
    """Serialize a rule row, masking credential values in ``target_config``.

    Issue #87: ``target_config`` holds webhook URLs / bot tokens, and the
    member-facing reads (list/get/simulate) are open to every org member
    while mutations are ``WriterRole``-gated. Full values go only to a
    *human* writer role (``can_reveal_credentials``); everyone else sees
    the mask, keys included, so the routing table's shape stays readable.
    The ``WriterRole``-gated create/update responses are the separate
    echo-back case and do not mask.

    The mask is applied to the response object, never to the ORM row —
    writing it back would mark the live instance dirty and could persist
    the mask over the real credential.
    """
    read = RoutingRuleRead.model_validate(rule)
    if not reveal_secrets:
        # Copy before masking so nothing downstream sees a mutated dict.
        read.target_config = {
            key: (REDACTED_VALUE if key in _SECRET_CONFIG_KEYS else value)
            for key, value in read.target_config.items()
        }
    return read


def _reveal_for(request: Request, membership: Membership) -> bool:
    """May this caller see full ``target_config`` credential values?

    A human writer role only — a write-scoped API key's synthetic
    ``admin`` membership passes ``WriterRole`` but must not harvest the
    org's stored channel credentials (#87; see ``can_reveal_credentials``).
    """
    return can_reveal_credentials(
        membership.role, is_api_key=is_api_key_principal(request)
    )


async def _get_org_rule(
    db: AsyncSession, org: Organization, rule_id: int
) -> RoutingRule:
    rule = await db.get(RoutingRule, rule_id)
    if rule is None or rule.org_id != org.id:
        raise HTTPException(status_code=404, detail="Routing rule not found")
    return rule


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


def _reject_masked_target_config(target_config: dict[str, Any] | None) -> None:
    """Refuse a routing target whose credential is the read-side mask.

    Issue #371. ``_rule_read`` masks every ``_SECRET_CONFIG_KEYS`` value in
    ``target_config`` for anyone but a human writer role (#87), so a
    read-modify-write round trip — GET the routing table, PATCH the rule
    back — stored ``********`` in place of the channel webhook URL or the
    Telegram bot token and answered **200**. The damage is invisible
    afterwards by construction: the next read masks the literal mask again,
    so the rule keeps matching and "succeeding" while every dispatch it
    routes fails against the third party, with nothing in the API reporting
    why.

    This surface is the least guarded of the five #371 names: alert-channel
    config at least runs ``validate_alert_channel_config`` (#69), whose URL
    parse happens to refuse a mask for slack/discord/teams, whereas
    ``target_config`` has **no** validator on either write — the value goes
    straight to the model's JSON property. So the mask is stored verbatim
    for every key here, and no existing check would ever notice.

    The scan is narrowed to the same tuple the read masks by, so the guard
    cannot reject — or miss — a key the mask does not; a non-secret target
    value that happened to equal the sentinel (an email list entry, a
    severity tag) is left alone. Whole-request rejection rather than
    ``config_as_code``'s drop-and-preserve (#228): a PATCH's response *is*
    the resource row, so silently keeping the old credential is the very
    failure shape #371 reports. Same contract as #234 (``remediation.url``)
    and #124 (``webhooks.url``), and it breaks no legitimate client — a
    human writer reads real values back.
    """
    masked = redacted_value_keys(target_config, only=_SECRET_CONFIG_KEYS)
    if masked:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=(
                ", ".join(f"target_config.{key}" for key in masked)
                + " cannot be set to a redacted value"
            ),
        )


# --- CRUD ---------------------------------------------------------------------
@router.get("", response_model=list[RoutingRuleRead])
async def list_routing_rules(
    request: Request,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[RoutingRuleRead]:
    """The routing table — active and inactive, priority ascending.

    Issue #87: member-facing read — ``target_config`` credential values
    are masked for everyone but a human writer role that configures them.
    """
    rules = await org_rules(db, org.id)
    reveal_secrets = _reveal_for(request, membership)
    return [_rule_read(rule, reveal_secrets=reveal_secrets) for rule in rules]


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
    # Issue #371: a fresh rule is a legitimate carrier for the mask too (a
    # client that round-trips a masked GET, or copies a rule it can only
    # read) — refuse before the row exists.
    _reject_masked_target_config(body.target_config)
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
    request: Request,
    body: RouteSimulateRequest,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> list[RoutingRuleRead]:
    """Return the rules that would fire for a candidate alert payload.

    Active rules only, priority ascending (ties on id) — the order a real
    dispatch would walk them. An empty payload (no severity, no tags)
    matches exactly the rules whose filters are all unset.

    Issue #87: the simulation serializes the same member-facing read
    schema, so ``target_config`` credential values are masked under the
    same rule as the list/get endpoints.
    """
    rules = await org_rules(db, org.id)
    reveal_secrets = _reveal_for(request, membership)
    return [
        _rule_read(rule, reveal_secrets=reveal_secrets)
        for rule in rules_firing(rules, body.severity, body.tags)
    ]


@router.get("/{rule_id}", response_model=RoutingRuleRead)
async def get_routing_rule(
    request: Request,
    rule_id: int,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    db: AsyncSession = Depends(get_db),
) -> RoutingRuleRead:
    # Issue #87: member-facing read — same credential mask as the list.
    rule = await _get_org_rule(db, org, rule_id)
    return _rule_read(rule, reveal_secrets=_reveal_for(request, membership))


@router.patch("/{rule_id}", response_model=RoutingRuleRead)
async def update_routing_rule(
    request: Request,
    rule_id: int,
    body: RoutingRulePatchRequest,
    org: Organization = Depends(get_current_org),
    membership: Membership = Depends(get_current_membership),
    _writer: None = Depends(WriterRole),
    actor_id: int = Depends(get_actor_id),
    ip_addr: str | None = Depends(client_ip),
    db: AsyncSession = Depends(get_db),
) -> RoutingRuleRead:
    rule = await _get_org_rule(db, org, rule_id)
    updates = body.model_dump(exclude_unset=True)
    # Issue #371: before the wholesale setattr loop below — a PATCH that
    # carries the target_config read back from a masked GET must not
    # overwrite the real webhook URL / bot token with ``********``. The
    # schema already rejects an explicit null (``target_config cannot be
    # null``, #135), so what is left here is a dict or an absent key.
    _reject_masked_target_config(updates.get("target_config"))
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
    # Issue #382: a PATCH need not carry ``target_config`` at all (e.g.
    # renaming a rule, toggling ``is_active``, reordering ``priority``), so
    # the credential values echoed back here are pre-existing rather than
    # submitted by this caller. Returning the raw row made the #87 read
    # mask trivially circumventable: a ``write``-scoped key resolves to a
    # synthetic ``admin`` membership, passes ``WriterRole``, and could
    # harvest the org's stored webhook URLs / bot tokens with one
    # unrelated-field edit. Only a human writer role sees them, on the
    # same helper the list/get/simulate reads use (#254's PATCH rule, as
    # on workflows.update and webhooks.update #124). The mask stays
    # response-side — the stored row is never touched. Create is
    # deliberately left as the echo-back case: there the caller supplied
    # the value it gets back.
    return _rule_read(rule, reveal_secrets=_reveal_for(request, membership))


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
