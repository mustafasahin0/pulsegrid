"""Issue #135 regression tests: explicit-null PATCH fields must 422, not 500.

The bug, as reported in the issue: eight ``PATCH`` endpoints accept an
explicit ``null`` for a column that is ``NOT NULL`` in the database, because
their request schemas type the field ``str | None`` / ``int | None`` /
``bool | None`` and carry no ``_no_null_*`` validator. The handlers then apply
``model_dump(exclude_unset=True)`` through a ``setattr`` loop, so the null
reaches the ORM attribute and ``commit()`` raises an unhandled
``sqlalchemy.exc.IntegrityError`` — a 500 with a traceback instead of the
repo's own 422 contract. There is no global ``IntegrityError`` handler in
``app/main.py`` (only local unique-constraint catches in ``auth.py`` and
``usage.py``), so nothing converts it.

The issue is not one failure mode but four, and a test that exercises only
the first proves nothing about the other three:

1. **IntegrityError at commit (500)** — the common case: monitors, alert
   channels, incidents, remediation actions, SLO scalars, silence
   ``name``/``is_active``, and the maintenance-window scalars.
2. **Silent data loss (200), not a 500** — ``PATCH /workflows/{id}`` with
   ``steps: null``. ``workflows.py`` stores ``json.dumps(None)``, i.e. the
   four-character string ``"null"``, into the ``NOT NULL`` ``steps_json``
   column, and the model's defensive ``steps`` property then reads that back
   as ``[]`` — the workflow silently loses every step and answers 200. The
   tests for this mode assert the raw ``steps_json`` column is *preserved*,
   not merely that a 422 comes back: a 422 that still wiped the column would
   pass a naive test.
3. **AttributeError before any commit (500)** — ``PATCH /maintenance-windows/{id}``
   with ``starts_at``/``ends_at`` null. ``patch_maintenance_window`` merges
   the patch onto the stored row and calls ``as_utc(merged["starts_at"])``
   (``app/core/maintenance.py``), which dereferences ``None.tzinfo`` and
   crashes before the ``setattr`` loop ever runs, so the row is trivially
   untouched — the defect is the unhandled 500 on a required bound.
4. **Wrong 404, not a 500** — ``PATCH /slos/{id}`` with ``monitor_id`` null
   reaches the org-scoped ``_get_org_monitor`` lookup before any null check,
   finds nothing, and raises 404 "Monitor not found" for a row that exists.

Nullable clear semantics are load-bearing and must keep working — the issue
names them explicitly (monitor ``keyword``/``headers``/``body``/group/agent
links, silence ``monitor_id``/``match_severity``/``reason``, remediation
``monitor_id``/``headers``/``body_template``, channel ``active_hours``,
maintenance ``monitor_id``/``recurrence_days``/``recurrence_until``). A
blanket "reject every explicit null" on these schemas would be a silent
regression, so the ``*_still_clear`` tests pin each one.

Seed conventions follow ``test_api.py`` / ``test_issue132_*.py``.
"""

import json
from datetime import UTC, datetime, timedelta

import pytest

from app.core.database import AsyncSessionLocal
from app.models import (
    AlertChannel,
    AlertSilence,
    Incident,
    MaintenanceWindow,
    Monitor,
    RemediationAction,
    SloTarget,
    SyntheticWorkflow,
)
from app.schemas import AlertSilencePatchRequest

MONITORS = "/api/v1/monitors"
WORKFLOWS = "/api/v1/workflows"
SLOS = "/api/v1/slos"
SILENCES = "/api/v1/silences"
REMEDIATION = "/api/v1/remediation-actions"
CHANNELS = "/api/v1/alert-channels"
INCIDENTS = "/api/v1/incidents"
WINDOWS = "/api/v1/maintenance-windows"


# --- Helpers ---------------------------------------------------------------------


def _now() -> datetime:
    return datetime.now(UTC)


def _window(start_h: int = -2, end_h: int = 2) -> dict[str, str]:
    """A valid, already-in-progress maintenance/silence window."""
    return {
        "starts_at": (_now() + timedelta(hours=start_h)).isoformat(),
        "ends_at": (_now() + timedelta(hours=end_h)).isoformat(),
    }


async def _snapshot(model, row_id: int) -> dict:
    """Every mapped column of a stored row, read straight from the ORM.

    Comparing the whole row (not a hand-picked subset) means a rejected
    patch cannot slip a collateral write past the assertion.

    Keys are the *mapper attribute* names, not the DB column names: they
    differ for remapped columns (``RemediationAction.headers_json`` is the
    column ``"headers"``, ``Monitor.tags_json`` is the column ``"tags"``),
    where ``getattr(row, column_name)`` would hand back the parsed
    ``headers``/``tags`` property — or raise — instead of the stored JSON.
    """
    attrs = [a.key for a in model.__mapper__.column_attrs]
    async with AsyncSessionLocal() as db:
        row = await db.get(model, row_id)
        assert row is not None, f"{model.__name__} {row_id} vanished"
        return {name: getattr(row, name) for name in attrs}


def _assert_422(resp, field: str) -> None:
    """The rejection must be a 422 that names the field that was nulled.

    Asserting the field appears in the body ties the 422 to *this* guard
    rather than to some unrelated schema error that happens to reject nulls.

    The field name is searched for in the whole response text rather than in
    ``detail[].loc`` because a ``mode="after"`` model validator reports
    ``loc: ["body"]`` — the offending field only reaches the client inside the
    ``msg`` (``"Value error, name cannot be null"``) and the echoed ``input``.
    """
    assert resp.status_code == 422, f"{field}=null -> {resp.status_code}: {resp.text}"
    assert field in resp.text, f"{field}=null -> 422 but the body never names it: {resp.text}"


async def _create(auth_client, url: str, payload: dict) -> dict:
    resp = await auth_client.post(url, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, **overrides) -> dict:
    payload = {"name": "Web", "url": "https://example.com"}
    payload.update(overrides)
    return await _create(auth_client, MONITORS, payload)


async def _create_workflow(auth_client, **overrides) -> dict:
    payload = {"name": "Flow", "steps": [{"name": "login", "url": "https://example.com"}]}
    payload.update(overrides)
    return await _create(auth_client, WORKFLOWS, payload)


async def _create_slo(auth_client, monitor_id: int, **overrides) -> dict:
    payload = {"name": "Availability", "monitor_id": monitor_id, "target_pct": 99.9}
    payload.update(overrides)
    return await _create(auth_client, SLOS, payload)


async def _create_silence(auth_client, **overrides) -> dict:
    payload = {"name": "Planned outage", **_window()}
    payload.update(overrides)
    return await _create(auth_client, SILENCES, payload)


async def _create_action(auth_client, **overrides) -> dict:
    payload = {"name": "Restart pod", "url": "https://example.com/hook"}
    payload.update(overrides)
    return await _create(auth_client, REMEDIATION, payload)


async def _create_channel(auth_client, **overrides) -> dict:
    payload = {"type": "email", "config": {"emails": ["ops@example.com"]}}
    payload.update(overrides)
    return await _create(auth_client, CHANNELS, payload)


async def _create_incident(auth_client, monitor_id: int, **overrides) -> dict:
    payload = {"monitor_id": monitor_id, "title": "Outage", "severity": "major"}
    payload.update(overrides)
    return await _create(auth_client, INCIDENTS, payload)


async def _create_window(auth_client, **overrides) -> dict:
    payload = {"title": "DB migration", **_window(start_h=1, end_h=3)}
    payload.update(overrides)
    return await _create(auth_client, WINDOWS, payload)


async def _listed(auth_client, url: str, row_id: int) -> dict:
    resp = await auth_client.get(url)
    assert resp.status_code == 200, resp.text
    for row in resp.json():
        if row["id"] == row_id:
            return row
    raise AssertionError(f"{url} no longer lists id {row_id}")


# --- Mode 1: IntegrityError at commit -> must be 422, row untouched ----------------
#
# ``regions``, ``tags`` and ``failure_threshold`` already had their own guards
# at the merge-base (``_check_regions`` / ``_check_tags`` in
# ``MonitorUpdateRequest``); the fix extends that existing structure rather
# than adding a competing validator, so those three are asserted here too —
# they must keep rejecting after the change.

MONITOR_NOT_NULL_FIELDS = (
    "name",
    "url",
    "method",
    "interval_seconds",
    "timeout_ms",
    "expected_status",
    "monitor_type",
    "dns_record_type",
    "regions",
    "tags",
    "failure_threshold",
    "is_active",
)

CHANNEL_NOT_NULL_FIELDS = ("is_active",)

INCIDENT_NOT_NULL_FIELDS = ("title", "severity", "status")

WINDOW_NOT_NULL_FIELDS = (
    "title",
    "starts_at",
    "ends_at",
    "recurrence",
    "recurrence_interval",
    "is_public",
    "notify_subscribers",
)

WORKFLOW_NOT_NULL_FIELDS = ("name", "interval_seconds", "steps", "is_active")

SLO_NOT_NULL_FIELDS = (
    "name",
    "monitor_id",
    "target_pct",
    "window_days",
    "burn_rate_threshold",
)

SILENCE_NOT_NULL_FIELDS = ("name", "is_active")

ACTION_NOT_NULL_FIELDS = ("name", "url", "method", "cooldown_seconds", "enabled")


@pytest.mark.parametrize("field", MONITOR_NOT_NULL_FIELDS)
async def test_monitor_explicit_null_422_and_row_unchanged(auth_client, field):
    """One case per NOT NULL field, so a single bad guard cannot hide the rest.

    Parametrizing (rather than looping inside one test) is deliberate: a loop
    aborts at the first field that still 500s and never reaches the others,
    which would make the mutation proof per-field meaningless.

    Three of these — ``regions``, ``tags`` and ``failure_threshold`` — already
    had guards at the merge-base and pass there too; they are pinned here so
    the new validator cannot quietly drop them.
    """
    monitor = await _create_monitor(auth_client)
    mid = monitor["id"]
    before = await _snapshot(Monitor, mid)
    resp = await auth_client.patch(f"{MONITORS}/{mid}", json={field: None})
    _assert_422(resp, field)
    assert await _snapshot(Monitor, mid) == before, f"{field}=null wrote to the row"


async def test_dns_monitor_dns_record_type_null_is_422(auth_client):
    """Mode 1 on the DNS path — the one monitor patch the handler cannot save.

    ``update_monitor`` overwrites ``dns_record_type`` with the default only
    when the *effective* type is not DNS, so on a stored DNS monitor an
    explicit null survives into the ``setattr`` loop and hits the NOT NULL
    column. Seeding an http monitor here would prove nothing (the handler
    normalizes it away), which is exactly why this is a separate test.
    """
    dns_monitor = await _create_monitor(
        auth_client,
        name="DNS example.com",
        url="example.com",
        monitor_type="dns",
        dns_record_type="MX",
        dns_expected_value="mail.example.com",
    )
    mid = dns_monitor["id"]
    before = await _snapshot(Monitor, mid)
    assert before["dns_record_type"] == "MX"

    resp = await auth_client.patch(f"{MONITORS}/{mid}", json={"dns_record_type": None})
    _assert_422(resp, "dns_record_type")
    assert await _snapshot(Monitor, mid) == before

    # The nullable DNS sibling still clears (the documented convention).
    cleared = await auth_client.patch(
        f"{MONITORS}/{mid}", json={"dns_expected_value": None}
    )
    assert cleared.status_code == 200, cleared.text
    assert cleared.json()["dns_expected_value"] is None


@pytest.mark.parametrize("field", CHANNEL_NOT_NULL_FIELDS)
async def test_alert_channel_explicit_null_422_and_row_unchanged(auth_client, field):
    channel = await _create_channel(auth_client)
    cid = channel["id"]
    before = await _snapshot(AlertChannel, cid)
    resp = await auth_client.patch(f"{CHANNELS}/{cid}", json={field: None})
    _assert_422(resp, field)
    assert await _snapshot(AlertChannel, cid) == before


async def test_alert_channel_config_null_stays_422(auth_client):
    """Pins the pre-existing handler guard so the fix cannot regress it.

    ``config_json`` is NOT NULL too, but ``update_alert_channel`` pops
    ``config`` and runs ``validate_alert_channel_config``, which rejects a
    non-dict with a 422 before any commit. No schema guard is needed (and
    none is added) — this test keeps that true.
    """
    channel = await _create_channel(auth_client)
    before = await _snapshot(AlertChannel, channel["id"])
    resp = await auth_client.patch(
        f"/api/v1/alert-channels/{channel['id']}", json={"config": None}
    )
    assert resp.status_code == 422, resp.text
    assert await _snapshot(AlertChannel, channel["id"]) == before


@pytest.mark.parametrize("field", INCIDENT_NOT_NULL_FIELDS)
async def test_incident_explicit_null_422_and_row_unchanged(auth_client, field):
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])
    iid = incident["id"]
    before = await _snapshot(Incident, iid)
    resp = await auth_client.patch(f"{INCIDENTS}/{iid}", json={field: None})
    _assert_422(resp, field)
    assert await _snapshot(Incident, iid) == before


@pytest.mark.parametrize("field", WINDOW_NOT_NULL_FIELDS)
async def test_maintenance_window_explicit_null_422_and_row_unchanged(
    auth_client, field
):
    window = await _create_window(auth_client)
    wid = window["id"]
    before = await _snapshot(MaintenanceWindow, wid)
    resp = await auth_client.patch(f"{WINDOWS}/{wid}", json={field: None})
    _assert_422(resp, field)
    assert await _snapshot(MaintenanceWindow, wid) == before


@pytest.mark.parametrize("field", ACTION_NOT_NULL_FIELDS)
async def test_remediation_action_explicit_null_422_and_row_unchanged(
    auth_client, field
):
    action = await _create_action(auth_client)
    aid = action["id"]
    before = await _snapshot(RemediationAction, aid)
    resp = await auth_client.patch(f"{REMEDIATION}/{aid}", json={field: None})
    _assert_422(resp, field)
    assert await _snapshot(RemediationAction, aid) == before


@pytest.mark.parametrize("field", SILENCE_NOT_NULL_FIELDS)
async def test_silence_explicit_null_422_and_row_unchanged(auth_client, field):
    """Only ``name`` / ``is_active`` — the scope filters are deliberately clearable.

    ``monitor_id`` / ``match_severity`` / ``reason`` are nullable columns the
    schema docstring documents as clearable, and the window bounds are
    covered by their own mode-3 test plus the endpoint's existing no-op
    convention (``test_v6_silences``), so they are not in this list.
    """
    silence = await _create_silence(auth_client)
    sid = silence["id"]
    before = await _snapshot(AlertSilence, sid)
    resp = await auth_client.patch(f"{SILENCES}/{sid}", json={field: None})
    _assert_422(resp, field)
    assert await _snapshot(AlertSilence, sid) == before


# --- Mode 2: workflow steps:null silently wipes every step -------------------------


async def test_workflow_steps_null_is_422_and_steps_json_preserved(auth_client):
    """The highest-severity item in the issue: silent data loss, not a 500.

    At the merge-base ``{"steps": null}`` returns **200** and stores the
    literal four-character string ``"null"`` in ``steps_json``; the model's
    defensive ``steps`` property then parses it as ``[]``, so the workflow
    quietly stops running every step. The load-bearing assertion is the raw
    column comparison below — a 422 that still wiped ``steps_json`` would
    satisfy a test that only checked the status code.
    """
    workflow = await _create_workflow(
        auth_client,
        steps=[
            {"name": "login", "url": "https://example.com/login"},
            {"name": "dashboard", "url": "https://example.com/"},
        ],
    )
    wid = workflow["id"]
    before = await _snapshot(SyntheticWorkflow, wid)
    assert json.loads(before["steps_json"]) != []

    resp = await auth_client.patch(f"{WORKFLOWS}/{wid}", json={"steps": None})
    _assert_422(resp, "steps")

    after = await _snapshot(SyntheticWorkflow, wid)
    assert after == before, "steps:null wrote to the row"
    # Explicitly: the column must not have become the string "null" or "[]".
    assert after["steps_json"] == before["steps_json"]
    assert after["steps_json"] != "null"
    assert json.loads(after["steps_json"]) == json.loads(before["steps_json"])
    assert len(json.loads(after["steps_json"])) == 2

    # …and the read model still reports both steps.
    listed = await _listed(auth_client, WORKFLOWS, wid)
    assert [s["name"] for s in listed["steps"]] == ["login", "dashboard"]


@pytest.mark.parametrize("field", WORKFLOW_NOT_NULL_FIELDS)
async def test_workflow_explicit_null_422_and_row_unchanged(auth_client, field):
    workflow = await _create_workflow(auth_client)
    wid = workflow["id"]
    before = await _snapshot(SyntheticWorkflow, wid)
    resp = await auth_client.patch(f"{WORKFLOWS}/{wid}", json={field: None})
    _assert_422(resp, field)
    assert await _snapshot(SyntheticWorkflow, wid) == before


async def test_workflow_steps_replacement_still_works(auth_client):
    """Control: a *valid* steps list must still replace wholesale."""
    workflow = await _create_workflow(auth_client)
    wid = workflow["id"]
    resp = await auth_client.patch(
        f"{WORKFLOWS}/{wid}",
        json={"steps": [{"name": "only", "url": "https://example.com/only"}]},
    )
    assert resp.status_code == 200, resp.text
    assert [s["name"] for s in resp.json()["steps"]] == ["only"]
    stored = await _snapshot(SyntheticWorkflow, wid)
    steps = json.loads(stored["steps_json"])
    assert isinstance(steps, list) and len(steps) == 1
    assert steps[0]["name"] == "only"
    assert stored["steps_json"] != "null"


# --- Mode 3: maintenance bounds null crash in as_utc(None) -------------------------


@pytest.mark.parametrize("field", ["starts_at", "ends_at"])
async def test_maintenance_window_bounds_null_is_422_not_500(auth_client, field):
    """Mode 3 on its own: ``as_utc(None)`` raises AttributeError *before* commit.

    ``patch_maintenance_window`` builds ``merged`` from the patch over the
    stored row and immediately calls ``as_utc(merged["starts_at"])`` /
    ``as_utc(merged["ends_at"])``. A null bound therefore never reaches the
    NOT NULL column at all — it dies dereferencing ``None.tzinfo`` in
    ``app/core/maintenance.py``, an unhandled 500. The row is untouched for
    free here; what the fix must change is the status code.
    """
    window = await _create_window(auth_client)
    wid = window["id"]
    before = await _snapshot(MaintenanceWindow, wid)
    resp = await auth_client.patch(f"{WINDOWS}/{wid}", json={field: None})
    assert resp.status_code == 422, (
        f"{field}=null -> {resp.status_code} (expected 422, not the "
        f"as_utc(None) 500): {resp.text}"
    )
    assert await _snapshot(MaintenanceWindow, wid) == before


# --- Mode 4: SLO monitor_id:null wrongly 404s --------------------------------------


async def test_slo_monitor_id_null_is_422_not_404(auth_client):
    """Mode 4: the wrong status code, on a row that plainly exists.

    ``update_slo`` resolves the monitor for the response *before* applying
    anything, so ``monitor_id: null`` reaches ``_get_org_monitor`` with None,
    finds nothing and raises 404 "Monitor not found" — blaming a missing
    monitor for a malformed body. ``monitor_id`` is a NOT NULL column, so
    the correct answer is 422 and the row must keep its monitor.
    """
    monitor = await _create_monitor(auth_client)
    slo = await _create_slo(auth_client, monitor["id"])
    sid = slo["id"]
    before = await _snapshot(SloTarget, sid)
    assert before["monitor_id"] == monitor["id"]

    resp = await auth_client.patch(f"{SLOS}/{sid}", json={"monitor_id": None})
    if resp.status_code == 404:
        pytest.fail(
            "monitor_id=null -> 404 'Monitor not found' for a row whose "
            f"monitor exists (the wrong 404): {resp.text}"
        )
    _assert_422(resp, "monitor_id")
    assert await _snapshot(SloTarget, sid) == before


@pytest.mark.parametrize("field", SLO_NOT_NULL_FIELDS)
async def test_slo_explicit_null_422_and_row_unchanged(auth_client, field):
    """Every ``SloTarget`` column is NOT NULL, so all five fields are guarded."""
    monitor = await _create_monitor(auth_client)
    slo = await _create_slo(auth_client, monitor["id"])
    sid = slo["id"]
    before = await _snapshot(SloTarget, sid)
    resp = await auth_client.patch(f"{SLOS}/{sid}", json={field: None})
    _assert_422(resp, field)
    assert await _snapshot(SloTarget, sid) == before


async def test_slo_monitor_id_retarget_still_works(auth_client):
    """Control: a *valid* retarget must still move the SLO."""
    first = await _create_monitor(auth_client, name="First", url="https://one.example.com")
    second = await _create_monitor(auth_client, name="Second", url="https://two.example.com")
    slo = await _create_slo(auth_client, first["id"])
    resp = await auth_client.patch(
        f"/api/v1/slos/{slo['id']}", json={"monitor_id": second["id"]}
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["monitor_id"] == second["id"]
    stored = await _snapshot(SloTarget, slo["id"])
    assert stored["monitor_id"] == second["id"]


# --- Nullable clear semantics must keep working ------------------------------------


async def test_monitor_nullable_fields_still_clear(auth_client):
    """Control: the issue's named monitor clears must not become 422s.

    Every field here maps to a ``nullable=True`` column, so an explicit null
    is a legitimate "clear this" — over-rejecting them would be a silent
    regression of the documented convention. ``dns_expected_value`` is
    deliberately absent: ``_check_tcp_target`` normalizes it away on an
    http/tcp monitor, so it is exercised on a real DNS monitor in
    ``test_dns_monitor_dns_record_type_null_is_422`` instead.
    """
    monitor = await _create_monitor(
        auth_client,
        keyword="OK",
        request_headers_json='{"X-API-Key": "secret"}',
        request_body='{"a": 1}',
        json_path_assertion="data.id",
        degraded_threshold_ms=1500,
        ssl_expiry_warn_days=21,
    )
    mid = monitor["id"]
    assert monitor["keyword"] == "OK"

    resp = await auth_client.patch(
        f"{MONITORS}/{mid}",
        json={
            "keyword": None,
            "request_headers_json": None,
            "request_body": None,
            "json_path_assertion": None,
            "degraded_threshold_ms": None,
            "ssl_expiry_warn_days": None,
            # FK-linked clears: explicit null ungroups / unassigns / unlinks.
            "escalation_policy_id": None,
            "probe_agent_id": None,
            "group_id": None,
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    for field in (
        "keyword",
        "request_headers_json",
        "request_body",
        "json_path_assertion",
        "degraded_threshold_ms",
        "ssl_expiry_warn_days",
        "escalation_policy_id",
        "probe_agent_id",
        "group_id",
    ):
        assert body[field] is None, f"{field} was not cleared"
    stored = await _snapshot(Monitor, mid)
    assert stored["keyword"] is None
    assert stored["request_headers_json"] is None
    assert stored["request_body"] is None
    assert stored["group_id"] is None
    # The NOT NULL sibling is untouched by a nullable-only patch.
    assert stored["name"] == "Web"
    assert stored["is_active"] is True


async def test_silence_nullable_fields_still_clear(auth_client):
    """Control: silence scope filters clear, and the bounds no-op survives."""
    monitor = await _create_monitor(auth_client)
    silence = await _create_silence(
        auth_client,
        monitor_id=monitor["id"],
        match_severity="critical",
        reason="change freeze",
    )
    sid = silence["id"]
    resp = await auth_client.patch(
        f"{SILENCES}/{sid}",
        json={"monitor_id": None, "match_severity": None, "reason": None},
    )
    assert resp.status_code == 200, resp.text
    stored = await _snapshot(AlertSilence, sid)
    assert stored["monitor_id"] is None
    assert stored["match_severity"] is None
    assert stored["reason"] is None

    # ``test_v6_silences`` pins the endpoint's documented convention: an
    # explicit null on a required bound is a no-op, not a wipe and not a 422.
    # The schema fix must not turn that into a rejection.
    noop = await auth_client.patch(f"{SILENCES}/{sid}", json={"starts_at": None})
    assert noop.status_code == 200, noop.text
    assert noop.json()["starts_at"] == silence["starts_at"]


async def test_silence_patch_docstring_contract_holds(auth_client):
    """The schema docstring is the bug's cover — make it true, then test it.

    ``AlertSilencePatchRequest``'s docstring promised "Window bounds and
    name cannot be nulled" while enforcing neither. This test asserts the
    two mechanisms the (corrected) docstring now describes: ``name`` is
    rejected with 422 by the schema, and a null window bound is ignored by
    the endpoint so the stored bound survives.
    """
    doc = AlertSilencePatchRequest.__doc__ or ""
    assert "cannot be nulled" in doc, doc

    silence = await _create_silence(auth_client)
    sid = silence["id"]

    name_resp = await auth_client.patch(f"{SILENCES}/{sid}", json={"name": None})
    assert name_resp.status_code == 422, name_resp.text
    assert (await _snapshot(AlertSilence, sid))["name"] == silence["name"]

    for bound in ("starts_at", "ends_at"):
        resp = await auth_client.patch(f"{SILENCES}/{sid}", json={bound: None})
        assert resp.status_code == 200, resp.text
        assert resp.json()[bound] == silence[bound], f"{bound} was wiped"


async def test_remediation_action_nullable_fields_still_clear(auth_client):
    """Control: org-wide scoping and header/body clearing still work."""
    monitor = await _create_monitor(auth_client)
    action = await _create_action(
        auth_client,
        monitor_id=monitor["id"],
        headers={"X-Token": "abc"},
        body_template='{"id": {{incident.id}}}',
    )
    aid = action["id"]
    assert action["headers"] == {"X-Token": "abc"}

    resp = await auth_client.patch(
        f"{REMEDIATION}/{aid}",
        json={"monitor_id": None, "headers": None, "body_template": None},
    )
    assert resp.status_code == 200, resp.text
    stored = await _snapshot(RemediationAction, aid)
    # NULL monitor_id = org-wide, per the model docstring.
    assert stored["monitor_id"] is None
    assert stored["headers_json"] is None
    assert stored["body_template"] is None
    # The NOT NULL siblings survive a nullable-only patch.
    assert stored["name"] == "Restart pod"
    assert stored["enabled"] is True


async def test_alert_channel_active_hours_still_clears(auth_client):
    """Control: V15.3 receiving schedule — explicit null = always active."""
    channel = await _create_channel(
        auth_client,
        active_hours=[
            {
                "days": [0, 1, 2, 3, 4],
                "start": "09:00",
                "end": "17:00",
                "timezone": "UTC",
            }
        ],
    )
    cid = channel["id"]
    assert channel["active_hours"] is not None

    resp = await auth_client.patch(f"{CHANNELS}/{cid}", json={"active_hours": None})
    assert resp.status_code == 200, resp.text
    assert resp.json()["active_hours"] is None
    stored = await _snapshot(AlertChannel, cid)
    assert stored["active_hours_json"] is None
    assert stored["is_active"] is True


async def test_maintenance_window_nullable_fields_still_clear(auth_client):
    """Control: org-wide window + recurrence extras clear on a ``none`` rule."""
    monitor = await _create_monitor(auth_client)
    window = await _create_window(
        auth_client,
        monitor_id=monitor["id"],
        recurrence="daily",
        recurrence_interval=2,
        recurrence_until=(_now() + timedelta(days=10)).isoformat(),
    )
    wid = window["id"]

    # A ``daily`` rule may carry no weekday list; clearing the extras back
    # to a plain ``none``-shaped row is the documented clear path.
    resp = await auth_client.patch(
        f"{WINDOWS}/{wid}",
        json={
            "monitor_id": None,
            "recurrence_days": None,
            "recurrence_until": None,
        },
    )
    assert resp.status_code == 200, resp.text
    stored = await _snapshot(MaintenanceWindow, wid)
    assert stored["monitor_id"] is None
    assert stored["recurrence_days"] is None
    assert stored["recurrence_until"] is None
    # The recurrence rule itself is NOT NULL and must be untouched.
    assert stored["recurrence"] == "daily"
    assert stored["recurrence_interval"] == 2


async def test_maintenance_window_recurrence_extras_clear_on_none_rule(auth_client):
    """Control on a ``none`` window: the nullable recurrence extras clear."""
    window = await _create_window(auth_client)
    wid = window["id"]
    resp = await auth_client.patch(
        f"{WINDOWS}/{wid}",
        json={"monitor_id": None, "recurrence_days": None, "recurrence_until": None},
    )
    assert resp.status_code == 200, resp.text
    stored = await _snapshot(MaintenanceWindow, wid)
    assert stored["monitor_id"] is None
    assert stored["recurrence_days"] is None
    assert stored["recurrence_until"] is None
    assert stored["recurrence"] == "none"


# --- Guards must not swallow neighbouring behaviour --------------------------------


@pytest.mark.parametrize("path", [MONITORS, WORKFLOWS, SLOS, SILENCES, INCIDENTS])
async def test_empty_patch_body_is_still_accepted(auth_client, path):
    """A bare ``{}`` patch changes nothing and must stay a 2xx/4xx-free no-op.

    The new validators only fire on a field that is *present and null*
    (``model_fields_set``), so an empty body must not start 422ing. This is
    the mutation guard against a validator written as
    ``if self.<field> is None`` instead of
    ``if "<field>" in self.model_fields_set and self.<field> is None``.
    """
    monitor = await _create_monitor(auth_client)
    if path == MONITORS:
        row_id = monitor["id"]
    elif path == WORKFLOWS:
        row_id = (await _create_workflow(auth_client))["id"]
    elif path == SLOS:
        row_id = (await _create_slo(auth_client, monitor["id"]))["id"]
    elif path == SILENCES:
        row_id = (await _create_silence(auth_client))["id"]
    else:
        row_id = (await _create_incident(auth_client, monitor["id"]))["id"]

    resp = await auth_client.patch(f"{path}/{row_id}", json={})
    assert resp.status_code != 422, resp.text
    assert resp.status_code < 500, resp.text


async def test_unrelated_patch_still_succeeds_after_the_guards(auth_client):
    """A normal, fully-valid patch on each endpoint must still return 200.

    Proves the guards did not accidentally reject a populated field (which
    a null-only test cannot see) — the failure mode where a validator lists
    the wrong attribute name and ``getattr`` raises or the field is skipped.
    """
    monitor = await _create_monitor(auth_client)
    mid = monitor["id"]
    ok = await auth_client.patch(
        f"{MONITORS}/{mid}",
        json={"name": "Renamed", "interval_seconds": 120, "is_active": False},
    )
    assert ok.status_code == 200, ok.text
    assert ok.json()["name"] == "Renamed"

    workflow = await _create_workflow(auth_client)
    ok = await auth_client.patch(
        f"{WORKFLOWS}/{workflow['id']}",
        json={"name": "Renamed flow", "interval_seconds": 600, "is_active": True},
    )
    assert ok.status_code == 200, ok.text

    slo = await _create_slo(auth_client, mid)
    ok = await auth_client.patch(
        f"{SLOS}/{slo['id']}",
        json={"name": "Renamed slo", "target_pct": 99.5, "window_days": 14},
    )
    assert ok.status_code == 200, ok.text

    silence = await _create_silence(auth_client, name="Old name")
    ok = await auth_client.patch(
        f"{SILENCES}/{silence['id']}", json={"name": "New name", "is_active": False}
    )
    assert ok.status_code == 200, ok.text

    action = await _create_action(auth_client)
    ok = await auth_client.patch(
        f"{REMEDIATION}/{action['id']}",
        json={"name": "Renamed action", "cooldown_seconds": 60, "enabled": False},
    )
    assert ok.status_code == 200, ok.text

    channel = await _create_channel(auth_client)
    ok = await auth_client.patch(
        f"{CHANNELS}/{channel['id']}", json={"is_active": False}
    )
    assert ok.status_code == 200, ok.text

    incident = await _create_incident(auth_client, mid)
    ok = await auth_client.patch(
        f"{INCIDENTS}/{incident['id']}",
        json={"title": "Renamed incident", "severity": "minor", "status": "identified"},
    )
    assert ok.status_code == 200, ok.text

    window = await _create_window(auth_client)
    ok = await auth_client.patch(
        f"{WINDOWS}/{window['id']}",
        json={
            "title": "Renamed window",
            "recurrence": "weekly",
            "recurrence_days": "mon,tue",
            "is_public": False,
            "notify_subscribers": True,
        },
    )
    assert ok.status_code == 200, ok.text


async def test_foreign_org_row_is_still_404_and_null_body_leaks_no_id(auth_client):
    """Org scoping is unchanged by the guards, and a null body leaks no id.

    Two distinct properties are pinned here, because they behave differently
    and both are worth stating explicitly:

    * A patch with a **valid** body against another org's row is still a 404 —
      the row is not visible to them, so the guards did not widen access.
    * A null body is rejected by the schema *before* any lookup runs (FastAPI
      validates the request body while resolving dependencies, so the endpoint's
      org-scoped fetch never happens). That yields the same 422 whether the id
      belongs to another org or does not exist at all. This is not an
      information leak: the response describes the request body the client
      itself sent, and asserting the two responses are identical proves it
      confirms nothing about id existence.
    """
    from httpx import ASGITransport, AsyncClient

    from app.main import app

    other = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    resp = await other.post(
        "/api/v1/auth/register",
        json={
            "email": "other135@test.io",
            "password": "supersecret1",
            "full_name": "Other Owner",
            "org_name": "Other Org",
        },
    )
    assert resp.status_code == 201, resp.text
    other.headers["Authorization"] = f"Bearer {resp.json()['access_token']}"

    monitor = await _create_monitor(auth_client)
    other_org_id = monitor["id"]

    # Valid body against a row owned by another org: isolation is intact.
    hijack = await other.patch(f"{MONITORS}/{other_org_id}", json={"name": "Hijacked"})
    assert hijack.status_code == 404, hijack.text

    # Null body: identical 422 for a foreign-org id and for an id that does
    # not exist, so the earlier rejection reveals nothing about the row.
    null_body = {"name": None}
    foreign = await other.patch(f"{MONITORS}/{other_org_id}", json=null_body)
    missing = await other.patch(f"{MONITORS}/{999_999_999}", json=null_body)
    assert foreign.status_code == 422, foreign.text
    assert missing.status_code == 422, missing.text
    assert foreign.json() == missing.json(), (foreign.text, missing.text)
    assert str(other_org_id) not in foreign.text, foreign.text
    await other.aclose()
