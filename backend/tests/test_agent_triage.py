"""Agentic incident triage: the trace, the proposals, and every guard around them.

The feature is human-in-the-loop by design: the agent reads telemetry, writes
one step row per tool, and *proposes* mutations — a writer approves or rejects
each one, and only an approval ever touches tenant data. The tests below
follow that loop over HTTP and pin the invariants the feature spec calls
non-negotiable:

* **Trace shape** — six bounded tools in a fixed order, one persisted step
  each, with evidence scrubbed and size-capped *before* it is stored.
* **Reads are member-open, writes are writer-only** — a read-only member can
  read the trace (its evidence is already redacted at rest) but gets a 403 on
  trigger, approve, and reject.
* **Isolation is a 404, never a 403** — another org's incident,
  investigation, or proposal is indistinguishable from a missing one, so the
  API never confirms that a foreign row exists.
* **Decisions are claimed atomically** — a second approve or reject 409s, and
  a proposal whose executor declines is parked ``failed`` rather than left
  ``approved`` with nothing executed behind it.
* **The model never widens the blast radius** — it may replace the narrative
  but never the proposals, ``AGENT_LLM_API_KEY`` never appears in a response
  or an audit row, and a blocked or broken endpoint falls back to
  deterministic synthesis with a bounded reason token.
* **The attach-runbook deviation** — the plan asked for "idempotent if
  already attached" while the codebase's attach endpoint answers 409; the
  executor reuses the existing run instead, and both the sequential path and
  the unique-constraint collision path are pinned here.

Outbound HTTP for the inference endpoint is faked through the
``app.core.agent_triage._make_llm_client`` seam — the convention established
by ``app.core.remediation._make_client`` — so no real socket is opened.
"""

import contextlib
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core import agent_triage, redact
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import (
    ActionItem,
    AgentInvestigation,
    AgentInvestigationStep,
    AgentProposedAction,
    AnomalyEvent,
    AnomalyRule,
    AuditLog,
    CheckResult,
    Deployment,
    Incident,
    IncidentRunbookRun,
    IncidentUpdate,
    Monitor,
    MonitorDependency,
    Organization,
    Runbook,
)

TRIGGER = "/api/v1/incidents/{incident_id}/investigations"
INVESTIGATIONS = "/api/v1/agent-investigations"
PROPOSALS = "/api/v1/agent-proposed-actions"

#: Tool order is part of the persisted contract (``step_order``), so the list
#: is spelled out here rather than read back from the engine's tuple — a test
#: that imports ``_TOOLS`` would pass even if the order changed.
EXPECTED_TOOLS = (
    "inspect_monitor_checks",
    "correlate_deployments",
    "check_dependencies",
    "detect_anomalies_and_recurrence",
    "match_runbooks",
    "synthesize_triage",
)

#: A credential that must never be visible anywhere. Written so a leak is
#: obvious in a failure diff and cannot collide with a real key.
FAKE_LLM_KEY = "sk-FAKE-TRIAGE-KEY-DO-NOT-LEAK-0123456789"
FAKE_LLM_URL = "https://llm.test.invalid/v1/chat/completions"
#: The metadata-service address the SSRF guard exists to block.
METADATA_URL = "http://169.254.169.254/latest/meta-data/"


# --- Helpers ---------------------------------------------------------------------


async def _register_org(email: str, org_name: str) -> AsyncClient:
    """A second, unrelated org — the isolation half of every guard test."""
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await ac.post(
        "/api/v1/auth/register",
        json={
            "email": email,
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": org_name,
        },
    )
    assert resp.status_code == 201, resp.text
    ac.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"
    return ac


async def _member_client(auth_client, email: str, name: str) -> AsyncClient:
    """Invite + accept a read-only ``member`` of the *same* org."""
    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": email, "role": "member"}
    )
    assert invite.status_code == 201, invite.text
    ac = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    accept = await ac.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": invite.json()["token"],
            "password": "teammatepass1",
            "name": name,
        },
    )
    assert accept.status_code == 200, accept.text
    ac.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return ac


async def _create_monitor(client, name, url="https://triage-target.example.com"):
    resp = await client.post("/api/v1/monitors", json={"name": name, "url": url})
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(client, monitor_id, title="Triage target is down"):
    resp = await client.post(
        "/api/v1/incidents",
        json={"monitor_id": monitor_id, "title": title, "severity": "major"},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_runbook(client, name, *, monitor_id=None, auto_attach=False):
    """A runbook relevant to ``monitor_id`` when one is given."""
    payload = {"name": name, "auto_attach": auto_attach}
    if monitor_id is not None:
        payload["trigger_monitor_id"] = monitor_id
    resp = await client.post("/api/v1/runbooks", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed(auth_client, name="Triage Target"):
    """One monitor with one live incident; returns both API payloads."""
    monitor = await _create_monitor(auth_client, name)
    incident = await _create_incident(auth_client, monitor["id"])
    return monitor, incident


async def _trigger(client, incident_id) -> dict:
    resp = await client.post(TRIGGER.format(incident_id=incident_id))
    assert resp.status_code == 201, resp.text
    return resp.json()


def _proposal(investigation: dict, action_type: str) -> dict:
    """The one proposal of ``action_type`` in a triggered run."""
    matches = [
        action
        for action in investigation["proposed_actions"]
        if action["action_type"] == action_type
    ]
    assert len(matches) == 1, (action_type, investigation["proposed_actions"])
    return matches[0]


async def _owner_user_id(auth_client) -> int:
    resp = await auth_client.get("/api/v1/orgs/members")
    assert resp.status_code == 200, resp.text
    return resp.json()["members"][0]["id"]


async def _add_checks(
    monitor_id: int,
    rows: list[tuple[str, int | None]],
    *,
    checked_at: datetime | None = None,
):
    """Insert synthetic check history (``(status, latency_ms)`` per row).

    Rows are stamped one second apart, oldest first, ending at ``checked_at``
    (default: now), so the newest row is also the last one inserted — the
    insertion order the tool's ``checked_at DESC, id DESC`` ordering depends
    on.

    The explicit instant exists for the #415 window tests. The triage engine
    now reads only ``[started_at - CHECK_WINDOW_HOURS, started_at]``, so rows
    seeded at "now" against an incident opened moments earlier land *after*
    the incident started and are correctly ignored; a test that wants them
    read has to say when they were taken.
    """
    base = checked_at if checked_at is not None else datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        for offset, (status, latency) in enumerate(rows):
            db.add(
                CheckResult(
                    monitor_id=monitor_id,
                    status=status,
                    latency_ms=latency,
                    error_message="connection refused" if status == "down" else None,
                    checked_at=base - timedelta(seconds=len(rows) - 1 - offset),
                )
            )
        await db.commit()


async def _org_id_for_incident(incident_id: int) -> int:
    """The org that owns an incident — read straight from the row."""
    async with AsyncSessionLocal() as db:
        incident = await db.get(Incident, incident_id)
        assert incident is not None, incident_id
        return incident.org_id


async def _add_deployment(org_id: int, version: str, minutes_before: int) -> None:
    """A deployment ``minutes_before`` ago, used to exercise the window."""
    async with AsyncSessionLocal() as db:
        db.add(
            Deployment(
                org_id=org_id,
                version=version,
                environment="production",
                status="succeeded",
                deployed_at=datetime.now(UTC) - timedelta(minutes=minutes_before),
            )
        )
        await db.commit()


async def _backdate_incident(incident_id: int, minutes: int) -> None:
    """Move an incident's ``started_at`` ``minutes`` into the past.

    Lets a test seed a deployment that is ordinary past data (minutes ago)
    yet still lands *after* the incident started, without inventing future
    timestamps.
    """
    async with AsyncSessionLocal() as db:
        incident = await db.get(Incident, incident_id)
        assert incident is not None, incident_id
        incident.started_at = datetime.now(UTC) - timedelta(minutes=minutes)
        await db.commit()


async def _set_incident_started_at(incident_id: int, started_at: datetime) -> None:
    """Pin an incident's ``started_at`` to one exact instant.

    ``_backdate_incident`` derives its own ``now()``, which cannot be
    reproduced to the microsecond from the caller. The window-bound tests
    below need an event and an incident start that are *exactly* equal, so
    they name the instant explicitly and seed both rows from it.
    """
    async with AsyncSessionLocal() as db:
        incident = await db.get(Incident, incident_id)
        assert incident is not None, incident_id
        incident.started_at = started_at
        await db.commit()


async def _add_anomaly_rule(org_id: int, monitor_id: int) -> int:
    """One active anomaly rule for ``monitor_id``; returns its id.

    ``AnomalyEvent.rule_id`` is a non-null FK, so an event needs a rule to
    hang off. The rule itself is irrelevant to the window under test — only
    the event's ``detected_at`` matters.
    """
    async with AsyncSessionLocal() as db:
        rule = AnomalyRule(
            org_id=org_id,
            monitor_id=monitor_id,
            metric="latency_ms",
            z_score_threshold=2.0,
            baseline_window_hours=24,
            is_active=True,
        )
        db.add(rule)
        await db.commit()
        return rule.id


async def _add_anomaly_event(
    org_id: int, monitor_id: int, rule_id: int, detected_at: datetime
) -> None:
    """One anomaly hit at an exact instant, used to exercise the window.

    Stands in for the only production writer of an ``AnomalyEvent`` — the
    manual ``POST /api/v1/anomalies/evaluate/{monitor_id}`` — so its
    ``detected_at`` is whenever an on-call operator happened to run the
    evaluation, which is not constrained to be before an incident started.
    """
    async with AsyncSessionLocal() as db:
        db.add(
            AnomalyEvent(
                org_id=org_id,
                rule_id=rule_id,
                monitor_id=monitor_id,
                observed_value=420.0,
                baseline_mean=100.0,
                baseline_stddev=20.0,
                z_score=16.0,
                status="open",
                detected_at=detected_at,
            )
        )
        await db.commit()


async def _incident_fingerprint(incident_id: int) -> str | None:
    """The recurrence fingerprint stored on an incident row.

    Read back so the recurrence tests can prove their precondition — that
    the two incidents really do share a fingerprint — instead of passing
    vacuously if it ever stops holding.
    """
    async with AsyncSessionLocal() as db:
        incident = await db.get(Incident, incident_id)
        assert incident is not None, incident_id
        return incident.fingerprint


async def _add_dependency(
    org_id: int, monitor_id: int, name: str, last_status: str
) -> int:
    """An upstream monitor ``monitor_id`` depends on, with a set health."""
    async with AsyncSessionLocal() as db:
        upstream = Monitor(
            org_id=org_id,
            name=name,
            url=f"https://{name.lower().replace(' ', '-')}.example.com",
            last_status=last_status,
            monitor_type="http",
        )
        db.add(upstream)
        await db.flush()
        db.add(
            MonitorDependency(
                org_id=org_id,
                monitor_id=monitor_id,
                depends_on_monitor_id=upstream.id,
            )
        )
        await db.commit()
        return upstream.id


async def _investigation_row(investigation_id: int) -> dict:
    """The persisted investigation as primitives (the session is closed)."""
    async with AsyncSessionLocal() as db:
        row = await db.get(AgentInvestigation, investigation_id)
        return {
            "id": row.id,
            "org_id": row.org_id,
            "incident_id": row.incident_id,
            "status": row.status,
            "provider": row.provider,
            "model_name": row.model_name,
            "fallback_reason": row.fallback_reason,
            "summary": row.summary,
            "root_cause_hypothesis": row.root_cause_hypothesis,
            "confidence_score": row.confidence_score,
            "completed_at": row.completed_at,
            "triggered_by_user_id": row.triggered_by_user_id,
        }


async def _proposal_row(action_id: int) -> dict:
    async with AsyncSessionLocal() as db:
        row = await db.get(AgentProposedAction, action_id)
        return {
            "id": row.id,
            "status": row.status,
            "action_type": row.action_type,
            "execution_result": row.execution_result,
            "executed_resource_id": row.executed_resource_id,
            "decided_by_user_id": row.decided_by_user_id,
            "decided_at": row.decided_at,
            "payload": row.payload,
        }


async def _step_evidence(investigation_id: int, tool_name: str) -> dict:
    """The parsed ``evidence`` of one persisted step."""
    async with AsyncSessionLocal() as db:
        row = (
            await db.scalars(
                select(AgentInvestigationStep)
                .where(
                    AgentInvestigationStep.investigation_id == investigation_id,
                    AgentInvestigationStep.tool_name == tool_name,
                )
                .order_by(AgentInvestigationStep.step_order)
            )
        ).first()
        return row.evidence


async def _patch_proposal(action_id: int, **fields) -> None:
    """Hand-edit a proposal row, to reach an executor's decline branches."""
    async with AsyncSessionLocal() as db:
        row = await db.get(AgentProposedAction, action_id)
        for key, value in fields.items():
            setattr(row, key, value)
        await db.commit()


# --- The trace -----------------------------------------------------------------------


async def test_trigger_runs_six_tools_in_order_and_persists_the_trace(auth_client):
    """One run, six ordered steps, one synthesis — all committed together."""
    _, incident = await _seed(auth_client)

    body = await _trigger(auth_client, incident["id"])

    assert body["incident_id"] == incident["id"]
    assert body["incident_title"] == incident["title"]
    assert body["status"] == "completed"
    assert body["provider"] == "deterministic"
    # Nothing is configured, so no model was consulted and there is nothing to
    # fall back *from*.
    assert body["model_name"] is None
    assert body["fallback_reason"] is None
    assert body["completed_at"] is not None
    assert body["step_count"] == len(EXPECTED_TOOLS)
    assert body["pending_action_count"] == len(body["proposed_actions"])

    steps = body["steps"]
    assert [step["step_order"] for step in steps] == list(range(1, 7))
    assert [step["tool_name"] for step in steps] == list(EXPECTED_TOOLS)
    assert all(step["status"] == "completed" for step in steps)
    assert all(step["duration_ms"] >= 0 for step in steps)
    assert all(step["org_id"] == body["org_id"] for step in steps)
    assert all(step["investigation_id"] == body["id"] for step in steps)

    assert body["summary"]
    assert body["root_cause_hypothesis"]
    assert agent_triage.CONFIDENCE_MIN <= body["confidence_score"] <= (
        agent_triage.CONFIDENCE_MAX
    )

    persisted = await _investigation_row(body["id"])
    assert persisted["status"] == "completed"
    assert persisted["provider"] == "deterministic"
    assert persisted["triggered_by_user_id"] == await _owner_user_id(auth_client)


async def test_step_evidence_is_persisted_and_scoped_to_the_org(auth_client):
    """The first step echoes the monitor it read, and every row is org-scoped."""
    monitor, incident = await _seed(auth_client)

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][0]["evidence"]
    assert evidence["monitor_id"] == monitor["id"]
    assert evidence["monitor_name"] == monitor["name"]
    assert evidence["window"] == 0
    assert evidence["status_counts"] == {}
    assert evidence["recent"] == []

    stored = await _step_evidence(body["id"], "inspect_monitor_checks")
    assert stored == evidence

    async with AsyncSessionLocal() as db:
        steps = (
            await db.scalars(
                select(AgentInvestigationStep).where(
                    AgentInvestigationStep.investigation_id == body["id"]
                )
            )
        ).all()
        assert len(steps) == len(EXPECTED_TOOLS)
        # Every child row carries the org id, so a cross-tenant read of the
        # step table can never surface this run's telemetry.
        assert {step.org_id for step in steps} == {body["org_id"]}


async def test_check_history_is_capped_and_summarised(auth_client):
    """Telemetry volume is bounded: the window and the echoed detail both cap."""
    monitor, incident = await _seed(auth_client)
    # Seeded inside the causal window (#415): the newest row lands exactly at
    # the incident start, which is where the worker stamps ``started_at`` from
    # the check that opened the incident.
    started = datetime.now(UTC) - timedelta(minutes=30)
    await _set_incident_started_at(incident["id"], started)
    await _add_checks(
        monitor["id"],
        [("down", 5000), ("up", 120), ("down", 4999), ("up", 130), ("up", 125), ("down", 5)],
        checked_at=started,
    )

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][0]["evidence"]
    assert evidence["window"] == 6
    assert evidence["status_counts"] == {"down": 3, "up": 3}
    assert evidence["max_latency_ms"] == 5000
    # The window is larger than the echoed detail, which caps separately.
    assert len(evidence["recent"]) == agent_triage.RECENT_DETAIL_LIMIT
    assert evidence["latest_error"].startswith("down: connection refused")
    assert body["confidence_score"] >= agent_triage.CONFIDENCE_MIN

    async with AsyncSessionLocal() as db:
        row = (
            await db.scalars(
                select(AgentInvestigationStep).where(
                    AgentInvestigationStep.investigation_id == body["id"],
                    AgentInvestigationStep.tool_name == "inspect_monitor_checks",
                )
            )
        ).first()
        assert "connection refused" in row.evidence_json


async def test_check_window_is_bounded_by_the_history_limit(auth_client):
    """More history than ``CHECK_HISTORY_LIMIT`` rows is never read into Python."""
    monitor, incident = await _seed(auth_client)
    started = datetime.now(UTC) - timedelta(minutes=30)
    await _set_incident_started_at(incident["id"], started)
    await _add_checks(
        monitor["id"],
        [("up", 100)] * (agent_triage.CHECK_HISTORY_LIMIT + 9),
        checked_at=started,
    )

    body = await _trigger(auth_client, incident["id"])

    assert body["steps"][0]["evidence"]["window"] == agent_triage.CHECK_HISTORY_LIMIT


async def test_deployment_correlation_reaches_the_hypothesis(auth_client):
    """A release inside the window becomes the leading suspect."""
    monitor, incident = await _seed(auth_client)
    await _add_deployment(await _org_id_for_incident(incident["id"]), "v2.1.0", 30)

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][1]["evidence"]
    assert evidence["deployment_count"] == 1
    assert evidence["deployments"][0]["version"] == "v2.1.0"
    # Seeded 30 minutes before "now" and truncated to whole minutes, so the
    # value lands on 29 or 30 depending on how long the run took.
    assert 29 <= evidence["deployments"][0]["minutes_before_incident"] <= 30
    assert "v2.1.0" in body["root_cause_hypothesis"]
    # A correlated release is the strongest deterministic signal after a
    # failing upstream, so the follow-up item is about the release.
    item = _proposal(body, "create_action_item")
    assert "v2.1.0" in item["title"]
    # 65 for the release lead + 15 for the correlation bonus clears the 75
    # threshold that makes a follow-up item high priority.
    assert item["payload"]["priority"] == "high"


async def test_out_of_window_deployment_is_not_correlated(auth_client):
    """Deployments older than the window are outside the evidence entirely."""
    monitor, incident = await _seed(auth_client)
    await _add_deployment(
        await _org_id_for_incident(incident["id"]),
        "v1.0.0",
        agent_triage.DEPLOYMENT_WINDOW_HOURS * 60 + 60,
    )

    body = await _trigger(auth_client, incident["id"])

    assert body["steps"][1]["evidence"]["deployment_count"] == 0
    assert "v1.0.0" not in body["root_cause_hypothesis"]


async def test_post_incident_deployment_is_not_blamed_as_the_cause(auth_client):
    """Upper window bound: a release that landed AFTER the incident started.

    Regression for #411. The correlate endpoint documents the window as the
    closed interval ``[started_at - window, started_at]`` — "deployments
    after the incident started are not 'before' it" — and the triage engine
    claims the same narrowing, but its predicate was open above, so a routine
    post-incident release was reported as the incident's root cause (with a
    negative ``minutes_before_incident`` in the persisted evidence).
    """
    monitor, incident = await _seed(auth_client)
    org_id = await _org_id_for_incident(incident["id"])
    # The incident began 30 minutes ago. Two routine releases bracket its
    # start: one well inside the window (a genuine suspect) and one 5
    # minutes ago — ordinary past data, but AFTER the incident began, so it
    # must never be correlated as its cause.
    await _backdate_incident(incident["id"], 30)
    await _add_deployment(org_id, "v9.9.9", 5)
    await _add_deployment(org_id, "v8.8.0", 185)

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][1]["evidence"]
    assert evidence["deployment_count"] == 1
    assert [row["version"] for row in evidence["deployments"]] == ["v8.8.0"]
    # No self-contradicting persisted evidence: the correlated deployment
    # landed before the incident start, so its delta is positive — a
    # post-incident release used to persist negative minutes here.
    minutes = evidence["deployments"][0]["minutes_before_incident"]
    assert minutes is not None and minutes >= 0
    # The narrative and the follow-up item name the genuine pre-incident
    # release, never the post-incident one.
    assert "v9.9.9" not in body["root_cause_hypothesis"]
    assert "v8.8.0" in body["root_cause_hypothesis"]
    item = _proposal(body, "create_action_item")
    assert "v8.8.0" in item["title"]
    assert "v9.9.9" not in item["title"]


# --- Issue #413: the anomaly and recurrence windows are closed at the start ----
#
# ``_tool_deployments`` already narrows to the closed interval
# ``[started_at - window, started_at]`` because a release that landed after
# the incident began did not cause it (#411). The two queries in
# ``_tool_anomalies_and_recurrence`` feed *stronger* temporal claims —
# "a latency or error-rate shift preceded the incident" and "matches N
# earlier incident(s) ... a known recurring pattern rather than a new
# failure mode" — and were open above, so evidence that post-dates the
# incident drove both hypotheses and their confidence bonuses.


async def test_post_incident_anomaly_is_not_counted_as_prior_evidence(auth_client):
    """Upper anomaly bound: a rule evaluated AFTER the incident started.

    Regression for #413. ``POST /api/v1/anomalies/evaluate/{monitor_id}`` is
    the only production path that creates an ``AnomalyEvent`` — there is no
    worker-side sweep — so evaluating a rule while an incident is live is
    ordinary on-call behaviour. That event used to be counted into
    ``anomaly_count`` and reported as a shift that *preceded* the incident.
    """
    monitor, incident = await _seed(auth_client)
    org_id = await _org_id_for_incident(incident["id"])
    rule_id = await _add_anomaly_rule(org_id, monitor["id"])
    # The incident began 30 minutes ago; the evaluation ran 5 minutes ago,
    # i.e. while the incident was already live — inside the 24h lower bound,
    # which is exactly what made it count before.
    await _backdate_incident(incident["id"], 30)
    await _add_anomaly_event(org_id, monitor["id"], rule_id, datetime.now(UTC))

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][3]["evidence"]
    assert evidence["anomaly_count"] == 0
    assert evidence["anomalies"] == []
    # The fabricated causal claim is gone from the narrative, not merely from
    # the count: no hypothesis may assert a pre-incident shift it never saw.
    assert "tripped anomaly rules" not in body["root_cause_hypothesis"]
    assert "anomaly event(s) were detected" not in body["summary"]


async def test_pre_incident_anomaly_is_still_correlated(auth_client):
    """The lower anomaly bound still works: narrowing is not disabling.

    The mirror of the regression above. The same event, one hour before the
    incident started, is inside ``[started_at - 24h, started_at]`` and must
    still be counted, still drive the hypothesis, and still earn the bonus.
    """
    monitor, incident = await _seed(auth_client)
    org_id = await _org_id_for_incident(incident["id"])
    rule_id = await _add_anomaly_rule(org_id, monitor["id"])
    await _backdate_incident(incident["id"], 30)
    await _add_anomaly_event(
        org_id, monitor["id"], rule_id, datetime.now(UTC) - timedelta(minutes=60)
    )

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][3]["evidence"]
    assert evidence["anomaly_count"] == 1
    assert len(evidence["anomalies"]) == 1
    assert "tripped anomaly rules" in body["root_cause_hypothesis"]
    # The window is now stated relative to the incident start rather than to
    # "now", which the closed interval makes true.
    window = f"{agent_triage.ANOMALY_WINDOW_HOURS}h before the incident"
    assert window in body["root_cause_hypothesis"]
    assert window in body["summary"]


async def test_anomaly_at_the_incident_start_instant_is_still_counted(auth_client):
    """Tie-break: the anomaly bound is CLOSED (``<= started_at``).

    A measurement taken at the incident's start instant reflects a condition
    already present then — it did not post-date the incident — so it stays
    inside the window, exactly as ``_tool_deployments`` keeps a release that
    landed at the start instant. Seeding both rows from one ``datetime``
    makes the tie exact on either dialect.
    """
    monitor, incident = await _seed(auth_client)
    org_id = await _org_id_for_incident(incident["id"])
    rule_id = await _add_anomaly_rule(org_id, monitor["id"])
    started = datetime.now(UTC) - timedelta(minutes=30)
    await _set_incident_started_at(incident["id"], started)
    await _add_anomaly_event(org_id, monitor["id"], rule_id, started)

    body = await _trigger(auth_client, incident["id"])

    assert body["steps"][3]["evidence"]["anomaly_count"] == 1


async def test_later_same_fingerprint_incident_is_not_prior_evidence(auth_client):
    """Upper recurrence bound: a same-fingerprint incident that started LATER.

    Regression for #413. Triaging an older incident whose fingerprint later
    recurred used to call it "a known recurring pattern rather than a new
    failure mode" on the strength of incidents that post-date it — which can
    dismiss a genuinely novel failure.
    """
    monitor, incident = await _seed(auth_client)
    # The incident under triage began 3 days ago, and this monitor raised the
    # same fingerprint again since — well inside the 30-day lower bound.
    await _backdate_incident(incident["id"], 3 * 24 * 60)
    later = await _create_incident(auth_client, monitor["id"])
    assert await _incident_fingerprint(later["id"]) == await _incident_fingerprint(
        incident["id"]
    )

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][3]["evidence"]
    assert evidence["recurrence_count"] == 0
    assert evidence["prior_incident_ids"] == []
    assert "known recurring pattern" not in body["root_cause_hypothesis"]
    assert "prior incident(s) share this" not in body["summary"]


async def test_earlier_same_fingerprint_incident_is_still_prior_evidence(auth_client):
    """The lower recurrence bound still works: a genuinely earlier match.

    One earlier incident sharing the fingerprint is the signal the hypothesis
    is about, so it must survive the narrowing — count, ids, narrative, and
    the +5 bonus (45 base + 5 = 50).
    """
    monitor, incident = await _seed(auth_client)
    earlier = await _create_incident(auth_client, monitor["id"])
    await _backdate_incident(earlier["id"], 3 * 24 * 60)
    assert await _incident_fingerprint(earlier["id"]) == await _incident_fingerprint(
        incident["id"]
    )

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][3]["evidence"]
    assert evidence["recurrence_count"] == 1
    assert evidence["prior_incident_ids"] == [earlier["id"]]
    assert "known recurring pattern" in body["root_cause_hypothesis"]
    assert body["confidence_score"] == 45 + 5


async def test_simultaneous_same_fingerprint_incident_is_not_prior_evidence(
    auth_client,
):
    """Tie-break: the recurrence bound is STRICT (``< started_at``).

    A same-fingerprint incident sharing this one's exact start instant is
    simultaneous, not earlier — and since the fingerprint hashes the source
    plus the title tokens, that is most plausibly a second record of the same
    event. "Prior" has to mean prior, so unlike the anomaly bound this one
    excludes the tie.
    """
    monitor, incident = await _seed(auth_client)
    started = datetime.now(UTC) - timedelta(minutes=30)
    await _set_incident_started_at(incident["id"], started)
    twin = await _create_incident(auth_client, monitor["id"])
    await _set_incident_started_at(twin["id"], started)
    assert await _incident_fingerprint(twin["id"]) == await _incident_fingerprint(
        incident["id"]
    )

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][3]["evidence"]
    assert evidence["recurrence_count"] == 0
    assert evidence["prior_incident_ids"] == []


# --- Issue #415: the check-history read is anchored at the incident start ------
#
# ``_tool_deployments`` (#411) and the anomaly and recurrence predicates in
# ``_tool_anomalies_and_recurrence`` (#413) all narrow to a closed interval
# ending at ``started_at``, because telemetry that post-dates an incident
# cannot explain it. ``_tool_monitor_checks`` was the one read left open above:
# it took the ``CHECK_HISTORY_LIMIT`` newest ``check_results`` rows for the
# monitor as of *now*. Those rows are the only source of ``window`` and
# ``status_counts``, which feed both the "full outage of this service" and the
# "the cause is likely local to this service" hypotheses and the ``down``
# confidence bonus — so for any incident not a few minutes old, the conclusion
# was built entirely from checks taken after it began.
#
# The bound is CLOSED (``<= started_at``), unlike the strict recurrence bound:
# the worker stamps ``Incident.started_at`` *from* a check result's
# ``checked_at``, so the row at the start instant is the check that opened the
# incident and must not be dropped.


async def test_post_incident_checks_are_not_read_as_the_incidents_evidence(auth_client):
    """Upper check bound: telemetry taken AFTER the incident started.

    Regression for #415. With the default ``interval_seconds = 60``,
    ``CHECK_HISTORY_LIMIT`` rows span about ten minutes, so essentially every
    incident that is not a few minutes old — every long-running
    ``investigating`` incident and every resolved incident re-triaged — was
    triaged on checks taken entirely after it began, and its own evidence was
    never read at all.
    """
    monitor, incident = await _seed(auth_client)
    # The incident began 10 hours ago; these checks ran moments ago, i.e. long
    # after it. Nothing else is seeded, so the honest conclusion is "unknown".
    started = datetime.now(UTC) - timedelta(hours=10)
    await _set_incident_started_at(incident["id"], started)
    await _add_checks(monitor["id"], [("down", 5000)] * agent_triage.CHECK_HISTORY_LIMIT)

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][0]["evidence"]
    assert evidence["window"] == 0
    assert evidence["status_counts"] == {}
    assert evidence["recent"] == []
    # The evidence states which period it describes.
    assert evidence["check_window_hours"] == agent_triage.CHECK_WINDOW_HOURS
    # Present state is read off the monitor row rather than the excluded
    # rows, so the narrowing does not lose it.
    assert "monitor_last_status" in evidence
    # The fabricated causal claim is gone from the conclusion, not merely from
    # the counts: the full-outage branch must not fire on evidence that cannot
    # describe the incident.
    assert "full outage of this service" not in body["root_cause_hypothesis"]
    assert "No corroborating telemetry signal" in body["root_cause_hypothesis"]
    assert body["confidence_score"] == agent_triage.CONFIDENCE_MIN
    assert "has no check history in the examined window" in body["summary"]


async def test_pre_incident_checks_are_still_correlated(auth_client):
    """The window still works: narrowing is not disabling.

    The mirror of the regression above. Checks inside
    ``[started_at - CHECK_WINDOW_HOURS, started_at]`` are the incident's own
    evidence, so they must still be read, still drive the hypothesis, and
    still earn the bonus.
    """
    monitor, incident = await _seed(auth_client)
    started = datetime.now(UTC) - timedelta(minutes=30)
    await _set_incident_started_at(incident["id"], started)
    await _add_checks(monitor["id"], [("down", 5000)] * 6, checked_at=started)

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][0]["evidence"]
    assert evidence["window"] == 6
    assert evidence["status_counts"] == {"down": 6}
    # Every in-window check failed, so the full-outage branch is the honest
    # conclusion: 55 for the branch plus the capped +15 ``down`` bonus.
    assert "full outage of this service" in body["root_cause_hypothesis"]
    assert body["confidence_score"] == 55 + 15
    # The narrative says which checks it counted, now that "the last N" is no
    # longer the most recent N overall.
    assert "before the incident" in body["summary"]


async def test_check_at_the_incident_start_instant_is_still_counted(auth_client):
    """Tie-break: the check bound is CLOSED (``<= started_at``).

    The strict recurrence bound (#413) excludes its tie because that count
    feeds an ordinal claim about *earlier* incidents. This read makes no such
    claim, and the worker stamps ``Incident.started_at`` from a check result's
    ``checked_at`` when it opens a monitor-down or SSL incident — so the row at
    the start instant is the check that opened the incident, the most
    causally relevant row there is, and a strict ``<`` would silently drop it.
    """
    monitor, incident = await _seed(auth_client)
    started = datetime.now(UTC) - timedelta(minutes=30)
    await _set_incident_started_at(incident["id"], started)
    # One row stamped at exactly the incident start.
    await _add_checks(monitor["id"], [("down", 5000)], checked_at=started)

    body = await _trigger(auth_client, incident["id"])

    assert body["steps"][0]["evidence"]["window"] == 1


async def test_check_older_than_the_window_is_not_read(auth_client):
    """Lower bound: a check taken before ``started_at - CHECK_WINDOW_HOURS``.

    The same below-anchor the sibling tools apply, and paired with an
    inside-window control in this one run so a passing assertion cannot mean
    "the bound excluded everything".
    """
    monitor, incident = await _seed(auth_client)
    started = datetime.now(UTC) - timedelta(minutes=30)
    await _set_incident_started_at(incident["id"], started)
    stale = started - timedelta(hours=agent_triage.CHECK_WINDOW_HOURS + 1)
    await _add_checks(monitor["id"], [("down", 5000)], checked_at=stale)
    await _add_checks(
        monitor["id"], [("up", 100)], checked_at=started - timedelta(minutes=5)
    )

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][0]["evidence"]
    # Only the recent row survives. The stale one plainly pre-dates the
    # incident, but it is outside the stated window and says nothing about the
    # conditions this incident opened under.
    assert evidence["window"] == 1
    assert evidence["status_counts"] == {"up": 1}


async def test_window_horizon_is_pinned_at_both_ends(auth_client):
    """The horizon's VALUE, pinned by behaviour rather than by the constant.

    The two tests above derive their fixtures from ``CHECK_WINDOW_HOURS``, so
    they prove a lower bound exists but cannot notice the horizon moving: widen
    the constant and their stale row moves with it. This test uses absolute
    offsets instead — 12 hours back must still be the incident's evidence, 48
    hours back must not be — so widening the window (a 720h constant would
    admit the 48h row) or narrowing it (a 1h constant would drop the 12h row)
    both fail here.

    It also pins the invariant the constant's own comment claims: the check
    horizon and the anomaly horizon are deliberately equal, so one triage run
    cannot describe two different causal periods.
    """
    monitor, incident = await _seed(auth_client)
    started = datetime.now(UTC) - timedelta(minutes=30)
    await _set_incident_started_at(incident["id"], started)
    # Inside a 24h horizon, outside anything shorter. Marked ``down`` so a
    # leak of the stale row is visible in the counts rather than hidden.
    await _add_checks(monitor["id"], [("down", 5000)], checked_at=started - timedelta(hours=12))
    # Outside a 24h horizon, well inside a much wider one.
    await _add_checks(monitor["id"], [("up", 100)], checked_at=started - timedelta(hours=48))

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][0]["evidence"]
    # Exactly the 12h row. If the 48h row leaked in the counts would read
    # ``{"down": 1, "up": 1}``; if the 12h row were dropped they would read
    # ``{}``.
    assert evidence["window"] == 1
    assert evidence["status_counts"] == {"down": 1}
    assert evidence["check_window_hours"] == agent_triage.ANOMALY_WINDOW_HOURS


async def test_post_incident_recovery_does_not_mask_the_full_outage_claim(auth_client):
    """The second wrong outcome: post-incident rows diluting the window.

    Where the monitor recovered after the incident, the post-incident ``up``
    rows used to be counted alongside the pre-incident ones, so
    ``down == check_window`` stopped holding and the stronger full-outage
    branch was suppressed in favour of the weaker "cause is likely local to
    this service" one — with the bonus computed from a pre/post mix.
    """
    monitor, incident = await _seed(auth_client)
    started = datetime.now(UTC) - timedelta(hours=10)
    await _set_incident_started_at(incident["id"], started)
    # Five failures inside the window, then a recovery ten hours after the
    # incident began.
    await _add_checks(
        monitor["id"], [("down", 5000)] * 5, checked_at=started - timedelta(hours=1)
    )
    await _add_checks(monitor["id"], [("up", 100)] * 5)

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][0]["evidence"]
    assert evidence["window"] == 5
    assert evidence["status_counts"] == {"down": 5}
    # The incident's own evidence was 100% down, so the full-outage branch is
    # the one that holds — not the diluted reading the recovery produced.
    assert "full outage of this service" in body["root_cause_hypothesis"]
    assert "likely local to this service" not in body["root_cause_hypothesis"]
    assert body["confidence_score"] == 55 + 15


async def test_failing_upstream_dependency_is_the_leading_hypothesis(auth_client):
    """Upstream-only correlation: a failing upstream explains the incident."""
    monitor, incident = await _seed(auth_client)
    await _add_dependency(
        await _org_id_for_incident(incident["id"]), monitor["id"], "Payments API", "down"
    )

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][2]["evidence"]
    assert evidence["upstream_count"] == 1
    assert [row["name"] for row in evidence["failing_upstream"]] == ["Payments API"]
    assert "Payments API" in body["root_cause_hypothesis"]
    item = _proposal(body, "create_action_item")
    assert "Payments API" in item["title"]


async def test_healthy_upstream_is_not_a_hypothesis(auth_client):
    """A dependency that is up is reported as healthy, not as a suspect."""
    monitor, incident = await _seed(auth_client)
    await _add_dependency(
        await _org_id_for_incident(incident["id"]),
        monitor["id"],
        "Healthy Upstream",
        "up",
    )

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][2]["evidence"]
    assert evidence["upstream_count"] == 1
    assert evidence["failing_upstream"] == []
    assert "Healthy Upstream" not in body["root_cause_hypothesis"]


async def test_runbook_matching_proposes_only_an_unattached_runbook(auth_client):
    """Relevance is ``trigger_monitor_id``; attached pairs are not re-proposed."""
    monitor, incident = await _seed(auth_client)
    runbook_id = (
        await _create_runbook(auth_client, "Restart the edge", monitor_id=monitor["id"])
    )["id"]
    # A runbook for a *different* monitor is not relevant to this incident.
    other = await _create_monitor(
        auth_client, "Unrelated Target", "https://other.example.com"
    )
    unrelated = await _create_runbook(
        auth_client, "Unrelated runbook", monitor_id=other["id"]
    )

    body = await _trigger(auth_client, incident["id"])

    evidence = body["steps"][4]["evidence"]
    matched = {row["runbook_id"] for row in evidence["runbooks"]}
    assert matched == {runbook_id}
    assert evidence["runbooks"][0]["already_attached"] is False
    proposal = _proposal(body, "attach_runbook")
    assert proposal["payload"] == {"runbook_id": runbook_id}
    # The unrelated monitor's runbook is not offered, under any proposal.
    assert all(
        row["payload"].get("runbook_id") != unrelated["id"]
        for row in body["proposed_actions"]
    )


# --- Reads ---------------------------------------------------------------------------


async def test_incident_history_is_newest_first_with_derived_counts(auth_client):
    _, incident = await _seed(auth_client)

    first = await _trigger(auth_client, incident["id"])
    second = await _trigger(auth_client, incident["id"])

    resp = await auth_client.get(f"/api/v1/incidents/{incident['id']}/investigations")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["total"] == 2
    assert body["limit"] == 20
    assert body["offset"] == 0
    assert [item["id"] for item in body["items"]] == [second["id"], first["id"]]
    for item, run in ((body["items"][0], second), (body["items"][1], first)):
        assert item["step_count"] == len(EXPECTED_TOOLS)
        assert item["pending_action_count"] == len(run["proposed_actions"])
        assert item["incident_title"] == incident["title"]
        # A list row never carries the full trace.
        assert "steps" not in item
        assert "proposed_actions" not in item


async def test_org_wide_list_filters_by_incident_and_status(auth_client):
    monitor, incident = await _seed(auth_client)
    other_monitor = await _create_monitor(
        auth_client, "Second Target", "https://second-target.example.com"
    )
    other_incident = await _create_incident(
        auth_client, other_monitor["id"], "Second target is down"
    )
    wanted = await _trigger(auth_client, incident["id"])
    await _trigger(auth_client, other_incident["id"])

    everything = await auth_client.get(INVESTIGATIONS)
    assert everything.status_code == 200, everything.text
    assert everything.json()["total"] == 2

    scoped = await auth_client.get(INVESTIGATIONS, params={"incident_id": incident["id"]})
    assert scoped.status_code == 200, scoped.text
    assert [item["id"] for item in scoped.json()["items"]] == [wanted["id"]]

    completed = await auth_client.get(INVESTIGATIONS, params={"status": "completed"})
    assert completed.json()["total"] == 2
    failed = await auth_client.get(INVESTIGATIONS, params={"status": "failed"})
    assert failed.json()["total"] == 0

    paged = await auth_client.get(INVESTIGATIONS, params={"limit": 1, "offset": 1})
    assert paged.status_code == 200, paged.text
    assert len(paged.json()["items"]) == 1
    assert paged.json()["total"] == 2
    assert paged.json()["offset"] == 1

    bad = await auth_client.get(INVESTIGATIONS, params={"status": "nonsense"})
    assert bad.status_code == 422, bad.text


async def test_detail_endpoint_returns_the_whole_run(auth_client):
    _, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])

    resp = await auth_client.get(f"{INVESTIGATIONS}/{body['id']}")
    assert resp.status_code == 200, resp.text
    detail = resp.json()
    assert detail["id"] == body["id"]
    assert [step["tool_name"] for step in detail["steps"]] == list(EXPECTED_TOOLS)
    assert len(detail["proposed_actions"]) == body["pending_action_count"]
    assert detail["incident_title"] == incident["title"]


async def test_unknown_investigation_is_404(auth_client):
    resp = await auth_client.get(f"{INVESTIGATIONS}/999999999")
    assert resp.status_code == 404, resp.text


# --- Isolation & RBAC ----------------------------------------------------------------


async def test_foreign_org_cannot_reach_any_agent_triage_surface(auth_client):
    """A row in another org is a 404, never a 403 that confirms it exists."""
    monitor, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "create_action_item")
    other = await _register_org("intruder-triage@example.com", "Intruder Org")
    try:
        reads = [
            f"/api/v1/incidents/{incident['id']}/investigations",
            f"{INVESTIGATIONS}/{body['id']}",
        ]
        writes = [
            TRIGGER.format(incident_id=incident["id"]),
            f"{PROPOSALS}/{action['id']}/approve",
            f"{PROPOSALS}/{action['id']}/reject",
        ]
        for path in reads:
            resp = await other.get(path)
            assert resp.status_code == 404, (path, resp.status_code, resp.text)
        for path in writes:
            resp = await other.post(path)
            assert resp.status_code == 404, (path, resp.status_code, resp.text)
            # A 404 must not even echo the foreign identifiers.
            assert str(body["id"]) not in resp.text
            assert str(action["id"]) not in resp.text

        listed = await other.get(INVESTIGATIONS)
        assert listed.status_code == 200, listed.text
        assert listed.json()["total"] == 0
        assert listed.json()["items"] == []
    finally:
        await other.aclose()


async def test_member_can_read_but_never_decide(auth_client):
    """Reads are member-open (evidence is redacted); writes need a writer."""
    monitor, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "create_action_item")
    member = await _member_client(auth_client, "triage-member@example.com", "Triager")
    try:
        for path in (
            f"/api/v1/incidents/{incident['id']}/investigations",
            INVESTIGATIONS,
            f"{INVESTIGATIONS}/{body['id']}",
        ):
            resp = await member.get(path)
            assert resp.status_code == 200, (path, resp.status_code, resp.text)

        triggered = await member.post(TRIGGER.format(incident_id=incident["id"]))
        assert triggered.status_code == 403, triggered.text

        approved = await member.post(f"{PROPOSALS}/{action['id']}/approve")
        assert approved.status_code == 403, approved.text
        rejected = await member.post(
            f"{PROPOSALS}/{action['id']}/reject", json={"reason": "not now"}
        )
        assert rejected.status_code == 403, rejected.text
    finally:
        await member.aclose()

    # A denied write must leave the row untouched, not half-decided.
    row = await _proposal_row(action["id"])
    assert row["status"] == "pending"
    assert row["decided_by_user_id"] is None
    assert row["decided_at"] is None


# --- Decisions -----------------------------------------------------------------------


async def test_approve_acknowledge_stamps_the_incident_once(auth_client):
    """The agent's acknowledgement is attributed and cannot be repeated."""
    monitor, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "acknowledge_incident")
    owner_id = await _owner_user_id(auth_client)

    resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert resp.status_code == 200, resp.text
    decided = resp.json()
    assert decided["status"] == "approved"
    assert decided["decided_by_user_id"] == owner_id
    assert decided["decided_at"] is not None
    assert decided["execution_result"].startswith("acknowledged at ")

    async with AsyncSessionLocal() as db:
        row = await db.get(Incident, incident["id"])
        assert row.acknowledged_at is not None
        assert row.acknowledged_by == owner_id

    again = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert again.status_code == 409, again.text
    assert "already approved" in again.json()["detail"]

    audit = await auth_client.get(
        "/api/v1/audit-logs", params={"action": "agent_action.approved"}
    )
    assert audit.status_code == 200, audit.text
    entries = audit.json()["items"]
    assert [entry["resource_id"] for entry in entries] == [str(action["id"])]
    assert entries[0]["resource_type"] == "agent_proposed_action"


async def test_approve_acknowledge_keeps_a_human_stamp(auth_client):
    """Losing the acknowledgement race is a success, not a conflict."""
    monitor, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "acknowledge_incident")

    human = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/acknowledge"
    )
    assert human.status_code == 200, human.text
    human_stamp = human.json()["acknowledged_at"]

    resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "approved"
    assert resp.json()["execution_result"] == "already acknowledged; existing stamp kept"

    async with AsyncSessionLocal() as db:
        row = await db.get(Incident, incident["id"])
        assert row.acknowledged_at.isoformat() == human_stamp


async def test_approve_post_update_is_internal_never_public(auth_client):
    """The triage note lands on the timeline with ``is_public`` false."""
    monitor, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "post_incident_update")
    assert action["payload"]["message"]

    resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "approved"
    note_id = resp.json()["executed_resource_id"]
    assert note_id is not None

    async with AsyncSessionLocal() as db:
        note = await db.get(IncidentUpdate, note_id)
        assert note.incident_id == incident["id"]
        # Machine-authored telemetry must not reach the public status page.
        assert note.is_public is False
        assert note.status == "investigating"
        assert note.message == action["payload"]["message"]


async def test_approve_create_action_item_links_the_incident(auth_client):
    monitor, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "create_action_item")
    org_id = await _org_id_for_incident(incident["id"])

    resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert resp.status_code == 200, resp.text
    item_id = resp.json()["executed_resource_id"]
    assert resp.json()["execution_result"].endswith(")")

    async with AsyncSessionLocal() as db:
        item = await db.get(ActionItem, item_id)
        assert item.org_id == org_id
        assert item.incident_id == incident["id"]
        assert item.title == action["payload"]["title"]
        assert item.priority == action["payload"]["priority"]
        assert item.status == "open"


async def test_approve_attach_runbook_creates_the_run(auth_client):
    monitor, incident = await _seed(auth_client)
    created = await auth_client.post(
        "/api/v1/runbooks",
        json={"name": "Failover now", "trigger_monitor_id": monitor["id"]},
    )
    assert created.status_code == 201, created.text
    runbook_id = created.json()["id"]
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "attach_runbook")
    assert action["payload"] == {"runbook_id": runbook_id}

    resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert resp.status_code == 200, resp.text
    assert "Failover now" in resp.json()["execution_result"]
    run_id = resp.json()["executed_resource_id"]

    async with AsyncSessionLocal() as db:
        run = await db.get(IncidentRunbookRun, run_id)
        assert run.incident_id == incident["id"]
        assert run.runbook_id == runbook_id
        assert run.status == "in_progress"


async def test_approve_attach_runbook_is_idempotent_when_already_attached(auth_client):
    """A hand-attached pair is reused, not rejected — see the executor note.

    The existing attach endpoint answers 409 here because an interactive
    caller can pick another runbook. A *proposal* cannot: it sits in the
    queue until a human decides, so a 409 would make it undeclarable except
    by rejecting it. The executor reuses the run and says so.
    """
    monitor, incident = await _seed(auth_client)
    created = await auth_client.post(
        "/api/v1/runbooks",
        json={"name": "Rollback first", "trigger_monitor_id": monitor["id"]},
    )
    assert created.status_code == 201, created.text
    runbook_id = created.json()["id"]
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "attach_runbook")

    attached = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook_id}/attach"
    )
    assert attached.status_code == 201, attached.text
    existing_run_id = attached.json()["id"]

    resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "approved"
    assert resp.json()["execution_result"] == (
        f"already attached (run #{existing_run_id}, status=in_progress); "
        "reused, no duplicate created"
    )
    assert resp.json()["executed_resource_id"] == existing_run_id

    async with AsyncSessionLocal() as db:
        runs = (
            await db.scalars(
                select(IncidentRunbookRun).where(
                    IncidentRunbookRun.incident_id == incident["id"],
                    IncidentRunbookRun.runbook_id == runbook_id,
                )
            )
        ).all()
    assert len(runs) == 1


async def test_reject_records_the_reason_on_the_row_not_in_the_audit(auth_client):
    """Free text from the decider never enters the audit metadata."""
    monitor, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "create_action_item")
    reason = "We already know: the CDN certificate expired last week."

    resp = await auth_client.post(
        f"{PROPOSALS}/{action['id']}/reject", json={"reason": reason}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "rejected"
    assert reason in resp.json()["execution_result"]

    row = await _proposal_row(action["id"])
    assert row["status"] == "rejected"
    assert row["execution_result"].startswith("rejected: ")
    assert row["executed_resource_id"] is None

    async with AsyncSessionLocal() as db:
        audits = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.action == "agent_action.rejected",
                    AuditLog.resource_id == str(action["id"]),
                )
            )
        ).all()
    assert len(audits) == 1
    assert audits[0].resource_type == "agent_proposed_action"
    assert audits[0].org_id == body["org_id"]
    assert audits[0].metadata_json is not None
    assert "certificate" not in audits[0].metadata_json
    assert audits[0].actor_user_id == await _owner_user_id(auth_client)

    # Nothing was executed, so no follow-up item exists.
    async with AsyncSessionLocal() as db:
        items = (
            await db.scalars(
                select(ActionItem).where(ActionItem.incident_id == incident["id"])
            )
        ).all()
    assert items == []

    again = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert again.status_code == 409, again.text


async def test_reject_without_a_reason_still_records_a_decision(auth_client):
    monitor, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "acknowledge_incident")

    resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/reject", json={})
    assert resp.status_code == 200, resp.text
    assert resp.json()["execution_result"] == "rejected: no reason given"

    # A bare POST with no body at all is the same decision, not a 422.
    other = _proposal(await _trigger(auth_client, incident["id"]), "create_action_item")
    bare = await auth_client.post(f"{PROPOSALS}/{other['id']}/reject")
    assert bare.status_code == 200, bare.text
    assert bare.json()["execution_result"] == "rejected: no reason given"

    async with AsyncSessionLocal() as db:
        row = await db.get(Incident, incident["id"])
        assert row.acknowledged_at is None


async def test_approve_unsupported_action_type_parks_the_row(auth_client):
    """An unknown type is stamped ``failed`` and answered with 422, not 500."""
    monitor, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "create_action_item")
    await _patch_proposal(action["id"], action_type="send_pager_duty")

    resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert resp.status_code == 422, resp.text
    assert "send_pager_duty" in resp.json()["detail"]

    row = await _proposal_row(action["id"])
    assert row["status"] == "failed"
    assert "unsupported action type" in row["execution_result"]


async def test_approve_invalid_payload_parks_the_row(auth_client):
    """A proposal whose payload no longer satisfies its executor is 422."""
    monitor, incident = await _seed(auth_client)
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "post_incident_update")
    await _patch_proposal(action["id"], payload_json=json.dumps({"message": "   "}))

    resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert resp.status_code == 422, resp.text
    assert "no incident-update message" in resp.json()["detail"]

    row = await _proposal_row(action["id"])
    assert row["status"] == "failed"
    assert "no incident-update message" in row["execution_result"]


async def test_approve_runbook_from_another_org_is_a_404(auth_client):
    """The runbook lookup is org-scoped, so a foreign id looks missing."""
    monitor, incident = await _seed(auth_client)
    # A legitimate proposal exists first; its payload is then hand-edited to a
    # runbook owned by another org, which is what a stale or tampered queue
    # row would look like.
    own = await _create_runbook(auth_client, "Owned runbook", monitor_id=monitor["id"])
    other = await _register_org("runbook-thief@example.com", "Thief Org")
    try:
        stolen = await other.post("/api/v1/runbooks", json={"name": "Stolen runbook"})
        assert stolen.status_code == 201, stolen.text
        body = await _trigger(auth_client, incident["id"])
        action = _proposal(body, "attach_runbook")
        assert action["payload"] == {"runbook_id": own["id"]}
        await _patch_proposal(
            action["id"],
            payload_json=json.dumps({"runbook_id": stolen.json()["id"]}),
        )

        resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
        assert resp.status_code == 404, resp.text
        assert "no longer exists" in resp.json()["detail"]

        row = await _proposal_row(action["id"])
        assert row["status"] == "failed"
    finally:
        await other.aclose()


async def test_approve_runbook_with_a_non_integer_id_is_invalid(auth_client):
    """A hand-edited payload cannot smuggle a string id into the query."""
    monitor, incident = await _seed(auth_client)
    own = await _create_runbook(auth_client, "Owned runbook", monitor_id=monitor["id"])
    body = await _trigger(auth_client, incident["id"])
    action = _proposal(body, "attach_runbook")
    assert action["payload"] == {"runbook_id": own["id"]}
    await _patch_proposal(
        action["id"], payload_json=json.dumps({"runbook_id": "1 OR 1=1"})
    )

    resp = await auth_client.post(f"{PROPOSALS}/{action['id']}/approve")
    assert resp.status_code == 422, resp.text
    assert "no valid runbook id" in resp.json()["detail"]


# --- The collision branch -----------------------------------------------------------


class _StubResult:
    """The slice of a SQLAlchemy result the attach executor actually reads."""

    def __init__(self, value):
        self._value = value

    def scalar_one_or_none(self):
        return self._value


class _StubSession:
    """A session that replays canned results in order.

    The ``IntegrityError`` collision branch of ``_execute_attach_runbook``
    cannot be reached over HTTP under SQLite's single shared connection: the
    competing writer's row has to become visible *after* the savepoint opened,
    and a same-session uncommitted insert would either be autoflushed by the
    pre-check SELECT or rolled back with the savepoint. This stub drives the
    executor with exactly the result sequence a real race produces.
    """

    def __init__(self, results, *, flush_error: Exception | None = None):
        self._results = list(results)
        self._flush_error = flush_error
        self.added: list = []

    async def execute(self, _stmt):
        item = self._results.pop(0)
        if isinstance(item, Exception):
            raise item
        return _StubResult(item)

    def add(self, obj):
        self.added.append(obj)

    async def flush(self):
        if self._flush_error is not None:
            raise self._flush_error
        return None

    @contextlib.asynccontextmanager
    async def begin_nested(self):
        yield None


def _attach_context(db, *, runbook, incident, action):
    """An execution context for :func:`_execute_attach_runbook` alone."""
    return agent_triage._ExecutionContext(
        db=db,
        org=Organization(id=7, name="Stub Org", slug="stub-org"),
        actor_user_id=9,
        action=action,
        incident=incident,
    )


def _attach_action(runbook_id) -> AgentProposedAction:
    return AgentProposedAction(
        id=1,
        investigation_id=2,
        org_id=7,
        action_type="attach_runbook",
        title="Attach runbook",
        rationale="",
        payload_json=json.dumps({"runbook_id": runbook_id}),
        status="pending",
    )


async def test_attach_runbook_reuses_a_row_lost_to_a_race():
    """Losing the unique-constraint race is a reuse, not a 500."""
    runbook = Runbook(id=5, org_id=7, name="Stub runbook")
    incident = Incident(id=11, org_id=7, title="Stub", status="investigating")
    winner = IncidentRunbookRun(
        id=4242, incident_id=11, runbook_id=5, status="in_progress"
    )
    db = _StubSession(
        [runbook, None, winner],
        flush_error=IntegrityError(
            "INSERT INTO incident_runbook_runs ...", {}, Exception("UNIQUE")
        ),
    )
    ctx = _attach_context(
        db, runbook=runbook, incident=incident, action=_attach_action(5)
    )

    outcome = await agent_triage._execute_attach_runbook(ctx)

    assert outcome.execution_result == "already attached concurrently (run #4242); reused"
    assert outcome.executed_resource_id == 4242
    # Exactly one row was attempted: the loser did not queue a second insert.
    assert len(db.added) == 1


async def test_attach_runbook_reraises_when_the_winner_is_not_visible():
    """A constraint hit on an invisible row is re-raised rather than guessed."""
    runbook = Runbook(id=5, org_id=7, name="Stub runbook")
    incident = Incident(id=11, org_id=7, title="Stub", status="investigating")
    db = _StubSession(
        [runbook, None, None],
        flush_error=IntegrityError(
            "INSERT INTO incident_runbook_runs ...", {}, Exception("UNIQUE")
        ),
    )
    ctx = _attach_context(
        db, runbook=runbook, incident=incident, action=_attach_action(5)
    )

    with pytest.raises(IntegrityError):
        await agent_triage._execute_attach_runbook(ctx)


# --- Secrets ------------------------------------------------------------------------


def _use_llm(monkeypatch, handler) -> list:
    """Point the engine at a fake inference endpoint; returns requests seen."""
    seen: list[httpx.Request] = []

    def _handle(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    def factory(timeout):
        return httpx.AsyncClient(
            transport=httpx.MockTransport(_handle), timeout=timeout
        )

    monkeypatch.setattr(settings, "agent_llm_api_url", FAKE_LLM_URL)
    monkeypatch.setattr(settings, "agent_llm_api_key", FAKE_LLM_KEY)
    monkeypatch.setattr(agent_triage, "_make_llm_client", factory)
    return seen


def _chat_completion(summary, hypothesis, confidence, *, model="triage-mini"):
    """A well-formed OpenAI-compatible chat-completion response."""
    content = json.dumps(
        {
            "summary": summary,
            "root_cause_hypothesis": hypothesis,
            "confidence_score": confidence,
        }
    )
    return httpx.Response(
        200,
        json={"model": model, "choices": [{"message": {"role": "assistant", "content": content}}]},
    )


async def test_credential_bearing_urls_are_stripped_before_persistence(auth_client):
    """Telemetry text is scrubbed *before* it lands on a member-readable row."""
    monitor, incident = await _seed(auth_client)
    # Seeded inside the causal window (#415): the engine now reads only
    # ``[started_at - CHECK_WINDOW_HOURS, started_at]``, so a leak stamped at
    # "now" against an incident opened moments earlier falls outside the
    # window, is never read, and the scrub would go unexercised.
    started = datetime.now(UTC) - timedelta(minutes=30)
    await _set_incident_started_at(incident["id"], started)
    leaky = f"TLS handshake failed for {METADATA_URL}?token={FAKE_LLM_KEY}"
    async with AsyncSessionLocal() as db:
        db.add(
            CheckResult(
                monitor_id=monitor["id"],
                status="down",
                latency_ms=None,
                error_message=leaky,
                checked_at=started,
            )
        )
        await db.commit()

    body = await _trigger(auth_client, incident["id"])

    assert FAKE_LLM_KEY not in json.dumps(body)
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AgentInvestigationStep).where(
                    AgentInvestigationStep.investigation_id == body["id"]
                )
            )
        ).all()
        blob = "".join(row.evidence_json for row in rows)
    assert METADATA_URL not in blob
    assert FAKE_LLM_KEY not in blob
    assert redact.REDACTED_URL in blob
    assert "TLS handshake failed" in blob  # diagnosable, minus the destination


async def test_llm_key_never_reaches_the_trace_or_the_audit(auth_client, monkeypatch):
    """The credential is sent as a header and nowhere else — not even in a DB row."""
    monitor, incident = await _seed(auth_client)

    def handler(request):
        return httpx.Response(
            401, json={"error": {"message": f"invalid key {FAKE_LLM_KEY}"}}
        )

    seen = _use_llm(monkeypatch, handler)

    body = await _trigger(auth_client, incident["id"])

    assert body["provider"] == "deterministic"
    assert body["fallback_reason"] == "http_error:401"
    assert FAKE_LLM_KEY not in json.dumps(body)

    assert len(seen) == 1
    assert seen[0].headers["Authorization"] == f"Bearer {FAKE_LLM_KEY}"
    assert FAKE_LLM_KEY not in str(seen[0].url)
    assert FAKE_LLM_KEY not in seen[0].content.decode()

    async with AsyncSessionLocal() as db:
        blob = "".join(
            row.evidence_json
            for row in (
                await db.scalars(
                    select(AgentInvestigationStep).where(
                        AgentInvestigationStep.investigation_id == body["id"]
                    )
                )
            ).all()
        )
        audits = (
            await db.scalars(
                select(AuditLog).where(
                    AuditLog.action == "agent_investigation.triggered"
                )
            )
        ).all()
    assert FAKE_LLM_KEY not in blob
    assert audits, "the trigger must be audited"
    assert all(FAKE_LLM_KEY not in (row.metadata_json or "") for row in audits)


async def test_llm_exception_text_never_becomes_the_fallback_reason(
    auth_client, monkeypatch
):
    """``fallback_reason`` carries a type name, never ``str(exc)``."""
    monitor, incident = await _seed(auth_client)

    def handler(request):
        raise httpx.ConnectError(f"dial {FAKE_LLM_URL} failed for key {FAKE_LLM_KEY}")

    _use_llm(monkeypatch, handler)

    body = await _trigger(auth_client, incident["id"])

    assert body["fallback_reason"] == "ConnectError"
    assert FAKE_LLM_KEY not in json.dumps(body)
    assert FAKE_LLM_URL not in json.dumps(body)


async def test_metadata_endpoint_is_blocked_before_any_request(
    auth_client, monkeypatch
):
    """Even an operator-configured inference URL passes the SSRF guard."""
    monitor, incident = await _seed(auth_client)
    # Production posture: the suite-wide test opt-in is off for this run.
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    monkeypatch.setattr(settings, "ssrf_allowed_hosts", "")
    monkeypatch.setattr(settings, "agent_llm_api_url", METADATA_URL)
    monkeypatch.setattr(settings, "agent_llm_api_key", FAKE_LLM_KEY)
    built: list = []

    def factory(timeout):
        built.append(timeout)
        raise AssertionError("no client may be built for a blocked target")

    monkeypatch.setattr(agent_triage, "_make_llm_client", factory)

    body = await _trigger(auth_client, incident["id"])

    assert body["fallback_reason"] == "ssrf_blocked"
    assert body["provider"] == "deterministic"
    assert built == []
    assert METADATA_URL not in json.dumps(body)


async def test_unconfigured_engine_never_opens_a_socket(auth_client, monkeypatch):
    monitor, incident = await _seed(auth_client)

    def factory(timeout):
        raise AssertionError("the LLM client must not be built when unconfigured")

    monkeypatch.setattr(agent_triage, "_make_llm_client", factory)

    body = await _trigger(auth_client, incident["id"])

    assert body["provider"] == "deterministic"
    assert body["fallback_reason"] is None
    assert body["model_name"] is None
    assert body["steps"][-1]["evidence"]["llm_attempted"] is False


# --- The LLM provider switch --------------------------------------------------------


async def test_llm_synthesis_replaces_the_narrative_not_the_proposals(
    auth_client, monkeypatch
):
    """A model may re-word the conclusion; it may never widen the blast radius."""
    monitor, incident = await _seed(auth_client)
    seen = _use_llm(
        monkeypatch,
        lambda request: _chat_completion(
            "The edge cache expired its TLS certificate at 03:14.",
            "Certificate expiry on the edge cache, correlated with the 02:58 release.",
            88,
            model="triage-pro",
        ),
    )

    body = await _trigger(auth_client, incident["id"])

    assert body["provider"] == "llm"
    assert body["model_name"] == "triage-pro"
    assert body["fallback_reason"] is None
    assert body["summary"] == "The edge cache expired its TLS certificate at 03:14."
    assert body["root_cause_hypothesis"].startswith("Certificate expiry")
    assert body["confidence_score"] == 88
    assert body["status"] == "completed"
    assert body["steps"][-1]["evidence"]["llm_attempted"] is True
    assert body["steps"][-1]["evidence"]["provider"] == "llm"

    # The proposal set is exactly the deterministic one: the model invented
    # no new mutation for a human to approve.
    assert sorted(action["action_type"] for action in body["proposed_actions"]) == [
        "acknowledge_incident",
        "create_action_item",
        "post_incident_update",
    ]
    assert body["pending_action_count"] == 3

    request = seen[0]
    assert str(request.url) == FAKE_LLM_URL
    assert request.headers["Content-Type"] == "application/json"
    sent = json.loads(request.content)
    assert sent["response_format"] == {"type": "json_object"}
    assert [message["role"] for message in sent["messages"]] == ["system", "user"]
    assert FAKE_LLM_KEY not in request.content.decode()
    # The model is shown the incident and the deterministic baseline, so its
    # reply is a refinement of a real conclusion rather than a free invention.
    prompt = sent["messages"][1]["content"]
    assert incident["title"] in prompt
    assert "deterministic_baseline" in prompt
    # The synthesis step is deliberately *not* fed back into its own prompt.
    assert "synthesize_triage" not in prompt


@pytest.mark.parametrize(
    "payload",
    [
        b"not json at all",
        b'{"nope": 1}',
        b"[]",
        b'{"choices": []}',
        b'{"choices": [{"message": {"content": "no json here"}}]}',
    ],
    ids=["garbage", "no-choices", "not-an-object", "empty-choices", "no-json-in-content"],
)
async def test_unparseable_llm_response_falls_back(
    auth_client, monkeypatch, payload
):
    monitor, incident = await _seed(auth_client)
    _use_llm(monkeypatch, lambda request: httpx.Response(200, content=payload))

    body = await _trigger(auth_client, incident["id"])

    assert body["fallback_reason"] == "unparseable_response"
    assert body["provider"] == "deterministic"
    # The deterministic narrative is still there, so the run is useful.
    assert body["summary"].startswith("Incident '")
    assert body["pending_action_count"] == 3


async def test_llm_payload_missing_confidence_falls_back(auth_client, monkeypatch):
    monitor, incident = await _seed(auth_client)
    content = json.dumps({"summary": "s", "root_cause_hypothesis": "h"})
    _use_llm(
        monkeypatch,
        lambda request: httpx.Response(
            200,
            json={"choices": [{"message": {"content": content}}]},
        ),
    )

    body = await _trigger(auth_client, incident["id"])

    assert body["fallback_reason"] == "invalid_llm_payload"
    assert body["provider"] == "deterministic"


async def test_oversized_llm_response_is_bounded(auth_client, monkeypatch):
    """The response is streamed and stopped at the byte ceiling."""
    monitor, incident = await _seed(auth_client)
    huge = b"x" * (agent_triage.LLM_RESPONSE_MAX_BYTES + 4096)
    _use_llm(monkeypatch, lambda request: httpx.Response(200, content=huge))

    body = await _trigger(auth_client, incident["id"])

    assert body["fallback_reason"] == "response_too_large"
    assert body["provider"] == "deterministic"


async def test_llm_server_error_falls_back_and_stays_useful(auth_client, monkeypatch):
    monitor, incident = await _seed(auth_client)
    _use_llm(monkeypatch, lambda request: httpx.Response(500, text="boom"))

    body = await _trigger(auth_client, incident["id"])

    assert body["fallback_reason"] == "http_error:500"
    assert body["provider"] == "deterministic"
    assert body["status"] == "completed"
    assert len(body["steps"]) == len(EXPECTED_TOOLS)
    assert body["pending_action_count"] == 3
    assert "LLM unavailable (http_error:500)" in body["steps"][-1]["summary"]


async def test_llm_narrative_is_clipped_and_url_stripped(auth_client, monkeypatch):
    """Model output is untrusted text: bounded, and destinations removed."""
    monitor, incident = await _seed(auth_client)
    # The URL leads so it survives the length clip; the padding proves the
    # clip still applies to a reply that tries to exceed the ceiling.
    noisy = f"see {METADATA_URL} " + "x" * (agent_triage.SUMMARY_MAX + 500)
    _use_llm(
        monkeypatch,
        lambda request: _chat_completion(noisy, "hypothesis", 50),
    )

    body = await _trigger(auth_client, incident["id"])

    assert body["provider"] == "llm"
    assert len(body["summary"]) <= agent_triage.SUMMARY_MAX
    assert METADATA_URL not in body["summary"]
    assert redact.REDACTED_URL in body["summary"]


async def test_llm_model_name_is_bounded(auth_client, monkeypatch):
    """A hostile endpoint cannot stash arbitrary bytes in ``model_name``."""
    monitor, incident = await _seed(auth_client)
    _use_llm(
        monkeypatch,
        lambda request: _chat_completion(
            "s", "h", 50, model="m" * (agent_triage.LLM_MODEL_MAX_LENGTH + 200)
        ),
    )

    body = await _trigger(auth_client, incident["id"])

    assert body["provider"] == "llm"
    assert len(body["model_name"]) <= agent_triage.LLM_MODEL_MAX_LENGTH
