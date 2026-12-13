"""Issue #156 regression tests: explicit-null PATCH fields must 422, not a
misleading 200 no-op — probe agents and escalation policies.

The bug, as reported in the issue: ``PATCH /probe-agents/{id}`` with
``{"name": null}`` or ``{"is_active": null}``, and ``PATCH
/escalation-policies/{id}`` with ``{"name": null}`` or ``{"steps": null}``,
return **200 with the unchanged row** instead of a 422. Both request schemas
type the fields ``str | None`` / ``bool | None`` / ``list[...] | None`` with
no ``_no_null_*`` validator, and the handlers guard each assignment with
``is not None``, so the null is silently dropped — the client believes the
rename/disable/steps-replacement happened (and for probe agents an update
audit row is still written for the no-op).

This is the *third* failure mode of the explicit-null-PATCH class, distinct
from #133/#135 (which covered endpoints that 500 on the same payload shape —
IntegrityError at commit, silent JSON data loss, or a wrong 404). Here
nothing crashes: the response is a clean 200 that lies.

The fix mirrors the repo's own convention — ``CertificatePatchRequest`` /
``ScheduledReportPatchRequest`` and the other ``_no_null_*`` validators in
``app/schemas.py`` 422 the same payload shape at the request-schema layer,
before the handler runs. There is no global ``IntegrityError`` handler and
none is added.

The nullable-field trap is load-bearing and must keep working:
``EscalationPolicy.description`` is a ``nullable=True`` column and
``description: null`` is the documented "clear this" path (the handler
assigns it via ``model_fields_set``, not ``is not None``). A blanket
"reject every explicit null" on ``EscalationPolicyUpdateRequest`` would be a
silent regression, so ``test_escalation_policy_description_null_still_clears``
pins it. ``steps`` is the opposite: a wholesale-replace collection that is
required (``min_length=1``) at creation, so an explicit null is a client
error — and the preservation assertion checks the stored step rows, because
a 422 that still wiped them would satisfy a status-code-only test.

Seed conventions follow ``test_api.py`` / ``test_issue135_*.py`` /
``test_escalation_policies.py``.
"""

import pytest
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.models import EscalationPolicy, EscalationStep, ProbeAgent

AGENTS = "/api/v1/probe-agents"
POLICIES = "/api/v1/escalation-policies"
CHANNELS = "/api/v1/alert-channels"


# --- Helpers ---------------------------------------------------------------------


async def _snapshot(model, row_id: int) -> dict:
    """Every mapped column of a stored row, read straight from the ORM.

    Comparing the whole row (not a hand-picked subset) means a rejected
    patch cannot slip a collateral write past the assertion.
    """
    attrs = [a.key for a in model.__mapper__.column_attrs]
    async with AsyncSessionLocal() as db:
        row = await db.get(model, row_id)
        assert row is not None, f"{model.__name__} {row_id} vanished"
        return {name: getattr(row, name) for name in attrs}


async def _policy_steps(policy_id: int) -> list[tuple]:
    """The policy's stored step rows, in display order.

    ``steps`` is a relationship, not a column, so ``_snapshot`` cannot see
    it — this pins the wholesale-replace collection directly.
    """
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(EscalationStep)
                .where(EscalationStep.policy_id == policy_id)
                .order_by(EscalationStep.step_order)
            )
        ).all()
        return [
            (r.id, r.step_order, r.delay_minutes, r.alert_channel_id) for r in rows
        ]


def _assert_422(resp, field: str) -> None:
    """The rejection must be a 422 that names the field that was nulled.

    Asserting the field appears in the body ties the 422 to *this* guard
    rather than to some unrelated schema error that happens to reject nulls.
    (A ``mode="after"`` model validator reports ``loc: ["body"]`` — the
    offending field only reaches the client inside the ``msg``.)
    """
    assert resp.status_code == 422, f"{field}=null -> {resp.status_code}: {resp.text}"
    assert field in resp.text, f"{field}=null -> 422 but the body never names it: {resp.text}"


async def _create_agent(auth_client, name: str = "Office runner") -> dict:
    resp = await auth_client.post(AGENTS, json={"name": name})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_channel(auth_client, emails=("oncall@test.io",)) -> dict:
    resp = await auth_client.post(
        CHANNELS, json={"type": "email", "config": {"emails": list(emails)}}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_policy(auth_client, channel_id: int, delays=(0, 15), **kw) -> dict:
    resp = await auth_client.post(
        POLICIES,
        json={
            "name": "Primary on-call",
            "steps": [
                {"alert_channel_id": channel_id, "delay_minutes": d} for d in delays
            ],
            **kw,
        },
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


# --- Probe agents: explicit null must 422, not 200 no-op --------------------------


@pytest.mark.parametrize("field", ("name", "is_active"))
async def test_probe_agent_explicit_null_422_and_row_unchanged(auth_client, field):
    """``name`` and ``is_active`` are both NOT NULL columns.

    Parametrizing (rather than looping inside one test) keeps the mutation
    proof per-field: a loop aborts at the first field that still 200s and
    never reaches the other.
    """
    agent = await _create_agent(auth_client)
    aid = agent["id"]
    before = await _snapshot(ProbeAgent, aid)
    assert before[field] is not None

    resp = await auth_client.patch(f"{AGENTS}/{aid}", json={field: None})
    _assert_422(resp, field)

    after = await _snapshot(ProbeAgent, aid)
    assert after == before, f"{field}=null wrote to the row"
    # Explicitly: the value the client thinks it changed is still the old one.
    assert after["name"] == before["name"]
    assert after["is_active"] == before["is_active"]


async def test_probe_agent_empty_patch_still_noop_200(auth_client):
    """Omitted fields must keep the documented empty-body no-op convention.

    The validators only fire on a field that is *present and null*
    (``model_fields_set``), so a bare ``{}`` must not start 422ing — the
    mutation guard against ``if self.<field> is None`` without the
    ``model_fields_set`` check.
    """
    agent = await _create_agent(auth_client)
    aid = agent["id"]
    before = await _snapshot(ProbeAgent, aid)

    resp = await auth_client.patch(f"{AGENTS}/{aid}", json={})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == agent["name"]
    assert resp.json()["is_active"] is True
    assert await _snapshot(ProbeAgent, aid) == before


async def test_probe_agent_valid_patch_still_works(auth_client):
    """Control: populated values on the guarded fields must still apply.

    Proves the guards did not accidentally reject a real value (the failure
    mode where a validator lists the wrong attribute name and the field is
    skipped or ``getattr`` raises).
    """
    agent = await _create_agent(auth_client)
    resp = await auth_client.patch(
        f"{AGENTS}/{agent['id']}", json={"name": "Datacenter runner", "is_active": False}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "Datacenter runner"
    assert resp.json()["is_active"] is False
    stored = await _snapshot(ProbeAgent, agent["id"])
    assert stored["name"] == "Datacenter runner"
    assert stored["is_active"] is False


# --- Escalation policies: name/steps null must 422, description null must clear ----


@pytest.mark.parametrize("field", ("name", "steps"))
async def test_escalation_policy_explicit_null_422_and_row_unchanged(
    auth_client, field
):
    """``name`` is NOT NULL; ``steps`` is a required wholesale-replace collection.

    Both snapshots are compared: the policy row *and* its stored step rows.
    For ``steps`` this is the load-bearing half — a 422 that still wiped the
    collection would satisfy a status-code-only test.
    """
    channel = await _create_channel(auth_client)
    policy = await _create_policy(
        auth_client, channel["id"], delays=(0, 15), description="Follow the runbook"
    )
    pid = policy["id"]
    before_row = await _snapshot(EscalationPolicy, pid)
    before_steps = await _policy_steps(pid)
    assert len(before_steps) == 2

    resp = await auth_client.patch(f"{POLICIES}/{pid}", json={field: None})
    _assert_422(resp, field)

    assert await _snapshot(EscalationPolicy, pid) == before_row, (
        f"{field}=null wrote to the policy row"
    )
    assert await _policy_steps(pid) == before_steps, f"{field}=null wrote to the steps"


async def test_escalation_policy_description_null_still_clears(auth_client):
    """The critical non-regression pin: ``description`` is nullable.

    ``EscalationPolicy.description`` maps to ``Text, nullable=True`` and the
    handler assigns it through ``model_fields_set`` (not ``is not None``),
    so ``description: null`` is the documented "clear this" path and must
    stay a 200. Rejecting it would be the blanket-null silent regression
    this issue explicitly warns against. The NOT NULL siblings (name, steps)
    must survive a nullable-only patch untouched.
    """
    channel = await _create_channel(auth_client, ("clear@test.io",))
    policy = await _create_policy(
        auth_client, channel["id"], delays=(5,), description="Follow the runbook"
    )
    pid = policy["id"]
    assert policy["description"] == "Follow the runbook"
    before_steps = await _policy_steps(pid)

    resp = await auth_client.patch(f"{POLICIES}/{pid}", json={"description": None})
    assert resp.status_code == 200, resp.text
    assert resp.json()["description"] is None
    stored = await _snapshot(EscalationPolicy, pid)
    assert stored["description"] is None
    # Siblings untouched by a nullable-only patch.
    assert stored["name"] == "Primary on-call"
    assert await _policy_steps(pid) == before_steps


async def test_escalation_policy_empty_patch_still_noop_200(auth_client):
    """Omitted fields keep the empty-body no-op convention (no 422)."""
    channel = await _create_channel(auth_client, ("noop@test.io",))
    policy = await _create_policy(
        auth_client, channel["id"], delays=(0,), description="Keep me"
    )
    pid = policy["id"]
    before_row = await _snapshot(EscalationPolicy, pid)
    before_steps = await _policy_steps(pid)

    resp = await auth_client.patch(f"{POLICIES}/{pid}", json={})
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == policy["name"]
    assert resp.json()["description"] == "Keep me"
    assert await _snapshot(EscalationPolicy, pid) == before_row
    assert await _policy_steps(pid) == before_steps


async def test_escalation_policy_valid_patch_still_works(auth_client):
    """Control: rename + wholesale steps replacement must still apply.

    Pins that the new guards did not break the documented replace path
    (steps re-numbered from 1, old rows orphaned via the delete-orphan
    cascade).
    """
    ch1 = await _create_channel(auth_client, ("one@test.io",))
    ch2 = await _create_channel(auth_client, ("two@test.io",))
    policy = await _create_policy(auth_client, ch1["id"], delays=(0, 15))
    pid = policy["id"]

    resp = await auth_client.patch(
        f"{POLICIES}/{pid}",
        json={
            "name": "Renamed",
            "steps": [{"alert_channel_id": ch2["id"], "delay_minutes": 5}],
        },
    )
    assert resp.status_code == 200, resp.text
    updated = resp.json()
    assert updated["name"] == "Renamed"
    assert len(updated["steps"]) == 1
    assert updated["steps"][0]["step_order"] == 1
    assert updated["steps"][0]["alert_channel_id"] == ch2["id"]
    stored_steps = await _policy_steps(pid)
    assert len(stored_steps) == 1
    assert stored_steps[0][1:] == (1, 5, ch2["id"])


async def test_escalation_policy_mixed_null_body_is_rejected_wholesale(auth_client):
    """Request validation is all-or-nothing: one null field 422s the body.

    ``{"name": null, "description": null}`` must NOT half-apply — pydantic
    rejects the whole request before the handler runs, so the legitimate
    ``description`` clear does not happen either. This pins the semantics a
    field-by-field loop would get wrong.
    """
    channel = await _create_channel(auth_client, ("mixed@test.io",))
    policy = await _create_policy(
        auth_client, channel["id"], delays=(0,), description="Still here"
    )
    pid = policy["id"]
    before_row = await _snapshot(EscalationPolicy, pid)

    resp = await auth_client.patch(
        f"{POLICIES}/{pid}", json={"name": None, "description": None}
    )
    _assert_422(resp, "name")
    assert await _snapshot(EscalationPolicy, pid) == before_row, (
        "a rejected body must not write anything — description was not cleared"
    )
