"""V5.1 synthetic multi-step API workflow tests: CRUD endpoints, the step
runner ({{var}} substitution, JSON extraction, status/contains assertions,
fail-fast reporting), worker scheduling, and run history."""
import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import select

from app import worker
from app.core.database import AsyncSessionLocal
from app.models import SyntheticRun, SyntheticWorkflow

# A step pointing at a port nothing listens on: connection is refused
# instantly, so run-now tests are deterministic without a live server.
DEAD_URL = "http://127.0.0.1:1/unreachable"


def _workflow(steps, workflow_id=1, name="test flow"):
    """An unsaved SyntheticWorkflow carrying *steps* as its steps_json."""
    return SyntheticWorkflow(
        id=workflow_id,
        org_id=1,
        name=name,
        interval_seconds=300,
        steps_json=json.dumps(steps),
        is_active=True,
    )


async def _create_workflow(client, name="Checkout flow", **kwargs):
    payload = {
        "name": name,
        "interval_seconds": 300,
        "steps": [{"name": "probe", "method": "GET", "url": "https://svc.test/ping"}],
        **kwargs,
    }
    resp = await client.post("/api/v1/workflows", json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _run_with_mock(workflow, handler):
    """Run *workflow* through the real runner against a mocked transport."""
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        return await worker.run_synthetic_workflow(client, workflow)


# --- Step runner: variable extraction & substitution -------------------------------
async def test_workflow_extracts_variable_and_substitutes_everywhere():
    captured = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(
            {
                "url": str(request.url),
                "headers": dict(request.headers),
                "content": request.content,
            }
        )
        if request.url.path == "/login":
            return httpx.Response(200, json={"token": "abc123"})
        return httpx.Response(200, json={"ok": True})

    workflow = _workflow(
        [
            {
                "name": "login",
                "method": "POST",
                "url": "https://api.test/login",
                "body": '{"user": "u", "pass": "p"}',
                "expected_status": 200,
                "extract_var": "token",
                "extract_path": "token",
            },
            {
                "name": "orders",
                "method": "GET",
                "url": "https://api.test/orders/{{token}}",
                "headers": {"Authorization": "Bearer {{token}}"},
                "body": '{"token": "{{ token }}"}',
                "expected_status": 200,
                "assert_contains": "ok",
            },
        ]
    )
    run = await _run_with_mock(workflow, handler)

    assert run.status == "up"
    assert run.error_message is None
    results = run.step_results
    assert [r["name"] for r in results] == ["login", "orders"]
    assert all(r["status"] == "pass" for r in results)
    assert all(r["duration_ms"] >= 0 for r in results)
    assert results[0]["status_code"] == 200

    # URL, header, and body all received the token extracted by step 1.
    assert captured[1]["url"] == "https://api.test/orders/abc123"
    assert captured[1]["headers"]["authorization"] == "Bearer abc123"
    assert json.loads(captured[1]["content"]) == {"token": "abc123"}


async def test_workflow_nested_path_extraction():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(str(request.url))
        if request.url.path == "/orders":
            return httpx.Response(200, json={"data": {"items": [{"id": 42}]}})
        return httpx.Response(200, json={"found": True})

    workflow = _workflow(
        [
            {
                "name": "list",
                "method": "GET",
                "url": "https://api.test/orders",
                "extract_var": "first_id",
                "extract_path": "data.items.0.id",
            },
            {"name": "detail", "method": "GET", "url": "https://api.test/item/{{first_id}}"},
        ]
    )
    run = await _run_with_mock(workflow, handler)

    assert run.status == "up"
    # The extracted integer renders as "42" in the second step's URL.
    assert seen[1] == "https://api.test/item/42"


def test_extract_json_path_traversal_and_errors():
    body = '{"a": [10, {"b": true}, null]}'
    assert worker.extract_json_path(body, "a.0") == 10
    assert worker.extract_json_path(body, "a.1.b") is True
    assert worker.extract_json_path(body, "a.2") is None
    with pytest.raises(ValueError):
        worker.extract_json_path("not json", "a")
    with pytest.raises(ValueError):
        worker.extract_json_path(body, "a.9")


def test_substitute_workflow_vars_renders_json_types():
    out = worker.substitute_workflow_vars(
        "{{a}}|{{b}}|{{c}}", {"a": True, "b": {"x": 1}, "c": 7}
    )
    assert out == 'true|{"x": 1}|7'
    with pytest.raises(KeyError):
        worker.substitute_workflow_vars("{{missing}}", {})


# --- Step runner: assertions & failure reporting ------------------------------------
async def test_workflow_expected_status_failure_stops_run():
    called = []

    def handler(request: httpx.Request) -> httpx.Response:
        called.append(str(request.url))
        if request.url.path == "/second":
            return httpx.Response(500, text="boom")
        return httpx.Response(200)

    workflow = _workflow(
        [
            {"name": "first", "method": "GET", "url": "https://api.test/first"},
            {"name": "second", "method": "GET", "url": "https://api.test/second"},
            {"name": "third", "method": "GET", "url": "https://api.test/third"},
        ]
    )
    run = await _run_with_mock(workflow, handler)

    assert run.status == "down"
    # Fail-fast: the third step never ran.
    assert len(called) == 2
    results = run.step_results
    assert [r["name"] for r in results] == ["first", "second"]
    assert results[0]["status"] == "pass"
    assert results[1]["status"] == "fail"
    assert results[1]["status_code"] == 500
    assert results[1]["error"] == "Expected status 200, got 500"
    assert run.error_message == "Step 'second' failed: Expected status 200, got 500"
    assert run.total_duration_ms >= 0


async def test_workflow_assert_contains_failure():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>maintenance</html>")

    workflow = _workflow(
        [
            {
                "name": "probe",
                "method": "GET",
                "url": "https://svc.test/",
                "assert_contains": "healthy",
            }
        ]
    )
    run = await _run_with_mock(workflow, handler)

    assert run.status == "down"
    assert run.step_results[0]["status"] == "fail"
    assert run.step_results[0]["error"] == "Expected body to contain 'healthy'"
    assert run.error_message.startswith("Step 'probe' failed")


async def test_workflow_extract_path_missing_fails_step():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"other": 1})

    workflow = _workflow(
        [
            {
                "name": "login",
                "method": "GET",
                "url": "https://api.test/login",
                "extract_var": "token",
                "extract_path": "data.token",
            }
        ]
    )
    run = await _run_with_mock(workflow, handler)

    assert run.status == "down"
    assert run.step_results[0]["error"] == (
        "Extract failed: path 'data.token' not found in response"
    )


async def test_workflow_unknown_variable_fails_without_request():
    called = []

    def handler(request: httpx.Request) -> httpx.Response:
        called.append(str(request.url))
        return httpx.Response(200)

    workflow = _workflow(
        [{"name": "orphan", "method": "GET", "url": "https://api.test/{{missing}}"}]
    )
    run = await _run_with_mock(workflow, handler)

    assert run.status == "down"
    assert called == []  # substitution fails before any request goes out
    assert run.step_results[0]["error"] == (
        "Variable 'missing' was not extracted by an earlier step"
    )


async def test_workflow_connection_error_fails_step():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused")

    workflow = _workflow(
        [{"name": "probe", "method": "GET", "url": DEAD_URL}]
    )
    run = await _run_with_mock(workflow, handler)

    assert run.status == "down"
    assert run.step_results[0]["status_code"] is None
    assert "ConnectError" in run.step_results[0]["error"]


# --- Worker scheduling ---------------------------------------------------------------
async def test_run_due_workflows_executes_and_stamps(auth_client):
    wf = await _create_workflow(
        auth_client,
        steps=[
            {
                "name": "probe",
                "method": "GET",
                "url": "https://svc.test/ping",
                "assert_contains": "pong",
            }
        ],
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="pong")

    async with AsyncSessionLocal() as db:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            executed = await worker.run_due_workflows(client, db)
    assert executed == 1

    async with AsyncSessionLocal() as db:
        row = await db.get(SyntheticWorkflow, wf["id"])
        assert row.last_status == "up"
        assert row.last_duration_ms is not None
        assert row.last_run_at is not None
        runs = list(
            (
                await db.scalars(
                    select(SyntheticRun).where(SyntheticRun.workflow_id == wf["id"])
                )
            ).all()
        )
    assert len(runs) == 1
    assert runs[0].status == "up"
    assert runs[0].step_results[0]["status"] == "pass"

    # Not due again immediately (interval is 300s).
    async with AsyncSessionLocal() as db:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            assert await worker.run_due_workflows(client, db) == 0


async def test_run_due_workflows_skips_inactive_and_fresh(auth_client):
    inactive = await _create_workflow(auth_client, name="Paused", is_active=False)
    fresh = await _create_workflow(auth_client, name="Fresh")
    stale = await _create_workflow(auth_client, name="Stale")

    now = datetime.now(UTC)
    async with AsyncSessionLocal() as db:
        # SQLite strips tz info — store naive UTC like the rest of the suite.
        for wf_id, when in ((fresh["id"], now), (stale["id"], now - timedelta(hours=1))):
            row = await db.get(SyntheticWorkflow, wf_id)
            row.last_run_at = when.replace(tzinfo=None)
        await db.commit()

    called = []

    def handler(request: httpx.Request) -> httpx.Response:
        called.append(str(request.url))
        return httpx.Response(200)

    async with AsyncSessionLocal() as db:
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            executed = await worker.run_due_workflows(client, db)

    # Only the stale active workflow is due; the paused one is skipped.
    assert executed == 1
    assert len(called) == 1
    async with AsyncSessionLocal() as db:
        paused = await db.get(SyntheticWorkflow, inactive["id"])
        assert paused.last_run_at is None


# --- CRUD API ------------------------------------------------------------------------
async def test_workflow_crud(auth_client):
    steps = [
        {
            "name": "login",
            "method": "POST",
            "url": "https://api.test/login",
            "body": '{"user": "u"}',
            "expected_status": 201,
            "extract_var": "token",
            "extract_path": "data.token",
        },
        {
            "name": "orders",
            "method": "GET",
            "url": "https://api.test/orders",
            "headers": {"Authorization": "Bearer {{token}}"},
            "assert_contains": "ok",
        },
    ]
    created = await _create_workflow(
        auth_client, name="Checkout", steps=steps, interval_seconds=600
    )
    assert created["name"] == "Checkout"
    assert created["interval_seconds"] == 600
    assert created["is_active"] is True
    assert created["last_status"] is None
    assert created["last_run_at"] is None
    # Steps round-trip through steps_json with defaults filled in.
    assert len(created["steps"]) == 2
    assert created["steps"][0]["extract_var"] == "token"
    assert created["steps"][0]["extract_path"] == "data.token"
    assert created["steps"][0]["expected_status"] == 201
    assert created["steps"][1]["headers"] == {"Authorization": "Bearer {{token}}"}
    assert created["steps"][1]["assert_contains"] == "ok"
    assert created["steps"][1]["expected_status"] == 200

    listing = await auth_client.get("/api/v1/workflows")
    assert listing.status_code == 200
    assert [w["id"] for w in listing.json()] == [created["id"]]

    patched = await auth_client.patch(
        f"/api/v1/workflows/{created['id']}",
        json={
            "name": "Checkout v2",
            "steps": [{"name": "only", "method": "HEAD", "url": "https://api.test"}],
            "is_active": False,
        },
    )
    assert patched.status_code == 200, patched.text
    data = patched.json()
    assert data["name"] == "Checkout v2"
    assert data["is_active"] is False
    assert len(data["steps"]) == 1
    assert data["steps"][0]["method"] == "HEAD"

    deleted = await auth_client.delete(f"/api/v1/workflows/{created['id']}")
    assert deleted.status_code == 204
    assert (await auth_client.get("/api/v1/workflows")).json() == []


async def test_workflow_crud_requires_auth(client):
    assert (await client.get("/api/v1/workflows")).status_code == 401
    assert (
        await client.post(
            "/api/v1/workflows",
            json={"name": "Nope", "steps": [{"name": "s", "url": "https://x.test"}]},
        )
    ).status_code == 401
    assert (await client.patch("/api/v1/workflows/1", json={"name": "x"})).status_code == 401
    assert (await client.post("/api/v1/workflows/1/run-now")).status_code == 401
    assert (await client.get("/api/v1/workflows/1/runs")).status_code == 401
    assert (await client.delete("/api/v1/workflows/1")).status_code == 401


async def test_workflow_create_validation(auth_client):
    base = {"name": "Bad", "steps": [{"name": "s", "url": "https://x.test"}]}
    # Empty step list.
    resp = await auth_client.post("/api/v1/workflows", json={**base, "steps": []})
    assert resp.status_code == 422
    # extract_var without extract_path (the pair must be set together).
    steps = [{"name": "s", "url": "https://x.test", "extract_var": "t"}]
    resp = await auth_client.post("/api/v1/workflows", json={**base, "steps": steps})
    assert resp.status_code == 422
    # Interval below the 60s floor.
    resp = await auth_client.post(
        "/api/v1/workflows", json={**base, "interval_seconds": 10}
    )
    assert resp.status_code == 422
    # Unknown HTTP method.
    steps = [{"name": "s", "url": "https://x.test", "method": "BREW"}]
    resp = await auth_client.post("/api/v1/workflows", json={**base, "steps": steps})
    assert resp.status_code == 422


async def test_workflow_unknown_id_is_404(auth_client):
    assert (await auth_client.patch("/api/v1/workflows/999", json={"name": "x"})).status_code == 404
    assert (await auth_client.delete("/api/v1/workflows/999")).status_code == 404
    assert (await auth_client.post("/api/v1/workflows/999/run-now")).status_code == 404
    assert (await auth_client.get("/api/v1/workflows/999/runs")).status_code == 404


async def test_workflow_audit_actions_recorded(auth_client):
    created = await _create_workflow(auth_client)
    await auth_client.delete(f"/api/v1/workflows/{created['id']}")
    logs = await auth_client.get("/api/v1/audit-logs", params={"limit": 10})
    assert logs.status_code == 200
    actions = {item["action"] for item in logs.json()["items"]}
    assert "workflow.create" in actions
    assert "workflow.delete" in actions


# --- Run-now & history -----------------------------------------------------------------
async def test_run_now_persists_run_and_stamps_workflow(auth_client):
    wf = await _create_workflow(
        auth_client,
        steps=[{"name": "probe", "method": "GET", "url": DEAD_URL}],
    )
    resp = await auth_client.post(f"/api/v1/workflows/{wf['id']}/run-now")
    assert resp.status_code == 200, resp.text
    run = resp.json()
    assert run["workflow_id"] == wf["id"]
    assert run["status"] == "down"
    assert run["error_message"].startswith("Step 'probe' failed")
    assert run["step_results"][0]["name"] == "probe"
    assert run["step_results"][0]["status"] == "fail"
    assert run["step_results"][0]["status_code"] is None
    assert run["ran_at"] is not None

    listing = await auth_client.get("/api/v1/workflows")
    row = next(w for w in listing.json() if w["id"] == wf["id"])
    assert row["last_status"] == "down"
    assert row["last_duration_ms"] is not None
    assert row["last_run_at"] is not None

    history = await auth_client.get(f"/api/v1/workflows/{wf['id']}/runs")
    assert history.status_code == 200
    runs = history.json()
    assert [r["id"] for r in runs] == [run["id"]]
    assert runs[0]["step_results"][0]["error"]


async def test_run_now_history_is_newest_first(auth_client):
    wf = await _create_workflow(
        auth_client, steps=[{"name": "probe", "method": "GET", "url": DEAD_URL}]
    )
    first = (await auth_client.post(f"/api/v1/workflows/{wf['id']}/run-now")).json()
    second = (await auth_client.post(f"/api/v1/workflows/{wf['id']}/run-now")).json()
    assert second["id"] != first["id"]

    runs = (await auth_client.get(f"/api/v1/workflows/{wf['id']}/runs")).json()
    assert [r["id"] for r in runs] == [second["id"], first["id"]]


async def test_deleting_workflow_deletes_its_runs(auth_client):
    wf = await _create_workflow(
        auth_client, steps=[{"name": "probe", "method": "GET", "url": DEAD_URL}]
    )
    await auth_client.post(f"/api/v1/workflows/{wf['id']}/run-now")
    await auth_client.delete(f"/api/v1/workflows/{wf['id']}")

    async with AsyncSessionLocal() as db:
        runs = list((await db.scalars(select(SyntheticRun))).all())
    assert runs == []
