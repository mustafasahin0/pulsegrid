"""Issue #166 regression tests: explicit-null PATCH on an incident runbook run.

``PATCH /api/v1/incidents/{id}/runbooks/{run_id}`` takes
``IncidentRunbookRunPatchRequest``, whose two fields are both typed
``... | None = None``. Both map to ``NOT NULL`` columns on
``IncidentRunbookRun`` (``completed_steps_json`` — ``Text``, ``server_default
"[]"`` — and ``status`` — ``String(20)``, ``server_default "in_progress"``),
and neither is clearable by design.

The handler guards each assignment with ``is not None``
(``app/api/v1/runbooks.py``, ``update_incident_runbook_run``), so an explicit
null fell through both guards: the row was left untouched, but the handler
still wrote a ``runbook_run.update`` audit row whose ``changed`` metadata
listed the nulled field, committed, and answered **200 with the unchanged
run**. A client could not tell a rejected request from a successful
no-op, and the audit trail claimed a change that never happened. This is the
silent-ignore (200 no-op) variant of the explicit-null PATCH family — the
500-variant issues (#133/#135) cover endpoints whose handlers assign through
a ``setattr`` loop and hit ``IntegrityError`` at commit, which is a different
failure mode on a different endpoint.

The fix is a ``_no_null_*`` model validator on the request schema (the repo's
established pattern — ``ServicePatchRequest._no_null_required``,
``CertificatePatchRequest._no_null_fields``, and ~23 others in
``app/schemas.py``), so the null is rejected with 422 before the handler runs.
Nothing in the handler changed: once the schema 422s, its ``is not None``
guards simply never see a null, and no audit row is written.

These tests pin three things, in this order of importance:

1. **422, and the body names the nulled field** — tying the rejection to this
   guard rather than to an unrelated schema error that happens to reject nulls.
2. **The stored row is byte-identical afterwards** (every mapped column, read
   straight from the ORM) **and no ``runbook_run.update`` audit row was
   written** — the second half is what makes the test red at the unfixed head:
   at base the PATCH answers 200 *and* auditions the field as changed.
3. **The validator is not over-broad.** Omitting a field still no-ops with
   200, ``completed_steps: []`` still clears the checklist (an empty list is
   not null — rejecting it would be a silent regression), and valid
   ``status`` values still apply. A blanket "reject every null-ish payload"
   would pass tests 1 and 2 while breaking the endpoint.

Seed conventions follow ``test_v7_runbooks.py`` / ``test_issue135_*.py``.
"""
import json

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import ValidationError
from sqlalchemy import select

from app.core.database import AsyncSessionLocal
from app.main import app
from app.models import AuditLog, IncidentRunbookRun
from app.schemas import IncidentRunbookRunPatchRequest

STEPS = [
    {"title": "Acknowledge the incident"},
    {"title": "Check database replicas", "description": "Look at replication lag"},
    {"title": "Failover if needed"},
]


# --- Helpers ---------------------------------------------------------------------
async def _create_runbook(auth_client, **overrides):
    payload = {"name": "Database outage", "steps": STEPS}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/runbooks", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_monitor(auth_client, name: str = "Website", **overrides):
    payload = {"name": name, "url": "https://example.com", "monitor_type": "http"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/monitors", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _create_incident(auth_client, monitor_id: int, **overrides):
    payload = {"monitor_id": monitor_id, "title": "DB is down", "severity": "critical"}
    payload.update(overrides)
    resp = await auth_client.post("/api/v1/incidents", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _seed_run(auth_client) -> dict:
    """A runbook, a monitor, an incident, and one attached runbook run."""
    runbook = await _create_runbook(auth_client)
    monitor = await _create_monitor(auth_client)
    incident = await _create_incident(auth_client, monitor["id"])
    resp = await auth_client.post(
        f"/api/v1/incidents/{incident['id']}/runbooks/{runbook['id']}/attach"
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _run_url(run: dict) -> str:
    return f"/api/v1/incidents/{run['incident_id']}/runbooks/{run['id']}"


async def _snapshot(run_id: int) -> dict:
    """Every mapped column of the stored run, read straight from the ORM.

    Comparing the whole row (not a hand-picked subset) means a rejected patch
    cannot slip a collateral write past the assertion — ``completed_at`` is
    re-stamped on every successful PATCH, so it is exactly the kind of column
    a partial comparison would miss.
    """
    attrs = [a.key for a in IncidentRunbookRun.__mapper__.column_attrs]
    async with AsyncSessionLocal() as db:
        row = await db.get(IncidentRunbookRun, run_id)
        assert row is not None, f"IncidentRunbookRun {run_id} vanished"
        return {name: getattr(row, name) for name in attrs}


async def _update_audit_rows() -> list[dict]:
    """Every ``runbook_run.update`` audit row written so far, oldest first.

    The parsed ``metadata_json`` column, not ``AuditLog.metadata`` — the
    latter is SQLAlchemy's declarative ``MetaData`` registry inherited by
    every mapped class, so reading it off an instance hands back the schema
    object (``'MetaData' object is not iterable``) rather than the row's JSON.
    """
    async with AsyncSessionLocal() as db:
        rows = (
            await db.scalars(
                select(AuditLog)
                .where(
                    AuditLog.action == "runbook_run.update",
                    AuditLog.resource_type == "runbook_run",
                )
                .order_by(AuditLog.id)
            )
        ).all()
    out = []
    for row in rows:
        try:
            out.append(json.loads(row.metadata_json) if row.metadata_json else {})
        except ValueError:
            out.append({"_raw": row.metadata_json})
    return out


def _assert_422(resp, *fields: str) -> None:
    """422 whose body names at least one of ``fields``.

    The field name is searched for in the whole response text rather than in
    ``detail[].loc`` because a ``mode="after"`` model validator reports
    ``loc: ["body"]`` — the offending field only reaches the client inside the
    ``msg`` (``"Value error, status cannot be null"``).
    """
    assert resp.status_code == 422, f"-> {resp.status_code}: {resp.text}"
    assert "cannot be null" in resp.text, f"422 does not name a null field: {resp.text}"
    assert any(field in resp.text for field in fields), (
        f"422 body never names {fields}: {resp.text}"
    )


# --- Schema-level guard -----------------------------------------------------------
def test_schema_rejects_explicit_nulls_only():
    """The guard fires on an explicit null and stays out of the way otherwise.

    Pydantic v2 does not apply a field default without ``validate_default``, so
    an omitted field never lands in ``model_fields_set`` — that is what makes
    "omitted" and "explicit null" distinguishable here, and it is the whole
    basis of the fix.
    """
    with pytest.raises(ValidationError) as exc:
        IncidentRunbookRunPatchRequest(status=None)
    assert "status cannot be null" in str(exc.value)

    with pytest.raises(ValidationError) as exc:
        IncidentRunbookRunPatchRequest(completed_steps=None)
    assert "completed_steps cannot be null" in str(exc.value)

    with pytest.raises(ValidationError):
        IncidentRunbookRunPatchRequest(status=None, completed_steps=None)

    # Omitted entirely: valid, and neither field is "set".
    empty = IncidentRunbookRunPatchRequest()
    assert empty.model_fields_set == set()
    # An explicit empty list is a real value, not a null: it clears the checklist.
    cleared = IncidentRunbookRunPatchRequest(completed_steps=[])
    assert cleared.completed_steps == []
    # Happy paths still parse.
    assert IncidentRunbookRunPatchRequest(status="abandoned").status == "abandoned"
    assert IncidentRunbookRunPatchRequest(completed_steps=[0, 1]).completed_steps == [
        0,
        1,
    ]


# --- The bug: explicit null -> 422, row and audit trail untouched -------------------
async def test_explicit_null_status_422_and_run_unchanged(auth_client):
    run = await _seed_run(auth_client)
    url = _run_url(run)
    before = await _snapshot(run["id"])
    assert before["status"] == "in_progress"
    assert before["completed_steps_json"] == "[]"

    resp = await auth_client.patch(url, json={"status": None})

    _assert_422(resp, "status")
    after = await _snapshot(run["id"])
    assert after == before, f"rejected patch wrote to the row: {before} -> {after}"
    # The unfixed head answered 200 here *and* audited "status" as changed.
    assert await _update_audit_rows() == [], "a rejected patch still wrote an audit row"
    # What the API reads back is unchanged too.
    fetched = await auth_client.get(f"/api/v1/incidents/{run['incident_id']}/runbooks")
    assert fetched.status_code == 200, fetched.text
    listed = [r for r in fetched.json() if r["id"] == run["id"]][0]
    assert listed["status"] == "in_progress"
    assert listed["completed_steps"] == []


async def test_explicit_null_completed_steps_422_and_run_unchanged(auth_client):
    """Nulling the checklist on a run that has real progress to lose.

    Seeding completed steps first matters: on a freshly attached run every
    column already holds its default, so a "row unchanged" assertion would be
    vacuous. Here the stored ``completed_steps_json`` and ``status`` are both
    non-default, and a guard that let the null through (or one that wiped the
    column instead of rejecting it) would be caught.
    """
    run = await _seed_run(auth_client)
    url = _run_url(run)
    seeded = await auth_client.patch(url, json={"completed_steps": [0, 1]})
    assert seeded.status_code == 200, seeded.text
    assert seeded.json()["completed_steps"] == [0, 1]
    before = await _snapshot(run["id"])
    assert before["completed_steps_json"] == "[0, 1]"
    audits_before = await _update_audit_rows()
    assert len(audits_before) == 1, audits_before

    resp = await auth_client.patch(url, json={"completed_steps": None})

    _assert_422(resp, "completed_steps")
    after = await _snapshot(run["id"])
    assert after == before, f"rejected patch wrote to the row: {before} -> {after}"
    assert after["completed_steps_json"] == "[0, 1]", "the checklist was wiped"
    # Only the seeded patch is audited — the rejected one adds nothing.
    assert await _update_audit_rows() == audits_before, (
        "a rejected patch still wrote an audit row"
    )


async def test_explicit_null_both_fields_422_and_run_unchanged(auth_client):
    run = await _seed_run(auth_client)
    url = _run_url(run)
    before = await _snapshot(run["id"])

    resp = await auth_client.patch(url, json={"status": None, "completed_steps": None})

    _assert_422(resp, "status", "completed_steps")
    after = await _snapshot(run["id"])
    assert after == before, f"rejected patch wrote to the row: {before} -> {after}"
    assert await _update_audit_rows() == [], "a rejected patch still wrote an audit row"


# --- Not over-broad: omission, empty list, and valid statuses still work -----------
async def test_omitted_fields_still_noop_with_200(auth_client):
    """An empty patch body is still accepted — the guard must not reject it.

    ``{"status": null}`` is a client error, but ``{}`` is a legitimate
    (if pointless) no-op: the handler applies nothing, answers 200, and the
    audit row it writes lists no changed fields. Pinning this keeps the fix
    from sliding into "reject any patch that does not name a field".
    """
    run = await _seed_run(auth_client)
    url = _run_url(run)
    before = await _snapshot(run["id"])

    resp = await auth_client.patch(url, json={})

    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "in_progress"
    assert resp.json()["completed_steps"] == []
    after = await _snapshot(run["id"])
    assert after["status"] == before["status"]
    assert after["completed_steps_json"] == before["completed_steps_json"]
    audits = await _update_audit_rows()
    assert len(audits) == 1 and audits[0]["changed"] == [], audits


async def test_empty_completed_steps_list_still_clears(auth_client):
    """``completed_steps: []`` is a clear, not a null — it must still work.

    This is the over-rejection guard: an empty list is falsy, so a validator
    written as ``if not value`` instead of ``if value is None`` would reject
    it and silently break unchecking every step.
    """
    run = await _seed_run(auth_client)
    url = _run_url(run)
    seeded = await auth_client.patch(url, json={"completed_steps": [0, 1]})
    assert seeded.status_code == 200, seeded.text
    assert seeded.json()["completed_steps"] == [0, 1]
    assert seeded.json()["status"] == "in_progress"

    cleared = await auth_client.patch(url, json={"completed_steps": []})

    assert cleared.status_code == 200, cleared.text
    body = cleared.json()
    assert body["completed_steps"] == []
    # Two of three steps were checked, so the run is still in progress and
    # never had a completion stamp to clear.
    assert body["status"] == "in_progress"
    assert body["completed_at"] is None
    stored = await _snapshot(run["id"])
    assert stored["completed_steps_json"] == "[]"

    # Pre-existing handler semantics, pinned so this fix is not blamed for
    # them: clearing the list on a run that already auto-completed does NOT
    # un-complete it. The auto-complete flip only runs while the status is
    # ``in_progress``, and ``completed_at`` is cleared only when the status
    # moves away from ``completed`` — so un-completing means patching the
    # status too (see test_v7_runbooks.test_run_status_transitions).
    done = await auth_client.patch(url, json={"completed_steps": [0, 1, 2]})
    assert done.status_code == 200, done.text
    assert done.json()["status"] == "completed"
    assert done.json()["completed_at"] is not None
    unchecked = await auth_client.patch(url, json={"completed_steps": []})
    assert unchecked.status_code == 200, unchecked.text
    assert unchecked.json()["completed_steps"] == []
    assert unchecked.json()["status"] == "completed"
    assert unchecked.json()["completed_at"] is not None


async def test_valid_status_values_still_apply(auth_client):
    """The happy paths the guard sits next to still work."""
    run = await _seed_run(auth_client)
    url = _run_url(run)

    for status_value in ("abandoned", "in_progress", "completed"):
        resp = await auth_client.patch(url, json={"status": status_value})
        assert resp.status_code == 200, f"{status_value}: {resp.text}"
        assert resp.json()["status"] == status_value
        stored = await _snapshot(run["id"])
        assert stored["status"] == status_value

    # An unknown status is still rejected by the Literal, not by this guard.
    bad = await auth_client.patch(url, json={"status": "done"})
    assert bad.status_code == 422, bad.text
    assert "cannot be null" not in bad.text, bad.text


# --- Auth + org isolation are unaffected --------------------------------------------
async def test_null_patch_still_requires_auth_and_org_scope(auth_client):
    """The 422 guard must not become an unauthenticated probe.

    An anonymous client still gets 401 on the same null payload: FastAPI
    resolves the security sub-dependencies (``get_current_org``) before it
    validates the endpoint's own body, so the null guard is never reached
    unauthenticated.

    For an *authenticated* client from another org the answer depends on the
    body, and that ordering is pre-existing, not something this fix changes:
    FastAPI validates the request body before the handler runs, so an invalid
    body 422s (exactly as ``{"status": "done"}`` always has) while a valid one
    reaches the handler's org-scoped lookup and 404s. A null payload is
    therefore no more revealing cross-org than any other malformed one — it
    names only the field the client itself sent.
    """
    run = await _seed_run(auth_client)
    url = _run_url(run)

    anon = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    try:
        resp = await anon.patch(url, json={"status": None})
        assert resp.status_code == 401, resp.text
        assert "cannot be null" not in resp.text, resp.text
    finally:
        await anon.aclose()

    other = AsyncClient(transport=ASGITransport(app=app), base_url="http://testserver")
    try:
        reg = await other.post(
            "/api/v1/auth/register",
            json={
                "email": "other-org-166@test.io",
                "password": "supersecret1",
                "full_name": "Other Owner",
                "org_name": "Other Org 166",
            },
        )
        assert reg.status_code == 201, reg.text
        other.headers["Authorization"] = f"Bearer {reg.json()['access_token']}"
        # Invalid body -> 422 before the handler's org-scoped lookup...
        resp = await other.patch(url, json={"status": None})
        assert resp.status_code == 422, resp.text
        # ...same as any other invalid body, so nothing new is leaked.
        same = await other.patch(url, json={"status": "done"})
        assert same.status_code == 422, same.text
        # Valid body -> the handler runs and the run is not this org's: 404.
        valid = await other.patch(url, json={"status": "abandoned"})
        assert valid.status_code == 404, valid.text
    finally:
        await other.aclose()

    # The run is untouched by all of the above.
    stored = await _snapshot(run["id"])
    assert stored["status"] == "in_progress"
    assert stored["completed_steps_json"] == "[]"
