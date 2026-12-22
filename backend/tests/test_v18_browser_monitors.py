"""V18 Phase 2a: multi-step browser (synthetics) monitors.

Covers, without installing Playwright (the backend pytest environment
does not have it):

- Create/update validation (step shape, first-step-goto, <=10 steps,
  per-step timeout <= monitor timeout, wait selector/ms xor, interval
  >= 60s, regions locked to us-east, probe-agent rejection, masked
  fill sentinel, clearing convention), plus save-time SSRF on the
  start URL and every goto.
- Fill-value masking on member reads / exports; RBAC (403 writes);
  foreign-org 404s; anonymous 401s.
- Plan caps: ``max_browser_monitors`` (free 0 / pro 3) and browser
  monitors counting toward ``max_monitors``.
- Worker ``_browser_check`` against an ``httpx.MockTransport`` fake of
  the internal browser service; ``execute_check`` dispatch.
- The duck-typed step engine (``runner.run_steps``) against a fake
  page: happy path, assertion failure (no secret leakage), timeouts,
  overall-deadline expiry, SSRF-block flag.
- Run-time SSRF route interception in the Playwright adapter.
- The internal browser-service HTTP API with a monkeypatched adapter:
  token fail-closed / 403, busy 503, persistence of ``BrowserRun``.
- ``browser-runs`` + screenshot endpoints (writer-only, private
  no-store, cross-tenant 404), check-now through the worker seam,
  config-as-code round-trip, and browser-run retention purging.
"""
import asyncio
import json
import time
from datetime import UTC, datetime, timedelta

import httpx
import pytest
import pytest_asyncio
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app import worker
from app.browser_service import main as browser_service_main
from app.browser_service import playwright_adapter
from app.browser_service.runner import MAX_SCREENSHOT_BYTES, run_steps
from app.core import retention as retention_module
from app.core.config import settings
from app.core.database import AsyncSessionLocal, engine
from app.main import app as main_app
from app.models import (
    Base,
    BrowserRun,
    CheckResult,
    Monitor,
    MonitorRevision,
    Organization,
)

MONITORS = "/api/v1/monitors"
CONFIG = "/api/v1/config"

GOTO_STEP = {
    "name": "Load page",
    "action": "goto",
    "url": "https://example.com",
    "timeout_ms": 10000,
}


def _steps(**overrides) -> list[dict]:
    steps = [
        dict(GOTO_STEP),
        {
            "name": "Sign in",
            "action": "fill",
            "selector": "#password",
            "value": "hunter2-secret",
            "timeout_ms": 5000,
        },
        {
            "name": "Greeting present",
            "action": "assert_text",
            "selector": "#greeting",
            "text": "Welcome back",
            "timeout_ms": 5000,
        },
    ]
    return steps


def _browser_payload(**overrides) -> dict:
    payload = {
        "name": "Browser checkout",
        "url": "https://example.com",
        "monitor_type": "browser",
        "interval_seconds": 60,
        "timeout_ms": 10000,
        "regions": ["us-east"],
        "browser_steps": _steps(),
    }
    payload.update(overrides)
    return payload


async def _raise_plan(auth_client, plan: str = "pro", max_monitors: int = 10) -> None:
    """Plan/quota are billing-owned; raise them the way billing would."""
    org_id = (await auth_client.get("/api/v1/orgs/current")).json()["id"]
    async with AsyncSessionLocal() as db:
        org = await db.get(Organization, org_id)
        org.plan = plan
        org.max_monitors = max_monitors
        await db.commit()


async def _create(auth_client, payload) -> dict:
    resp = await auth_client.post(MONITORS, json=payload)
    assert resp.status_code == 201, resp.text
    return resp.json()


async def _register_extra_client(email: str, org_name: str) -> AsyncClient:
    ac = AsyncClient(transport=ASGITransport(app=main_app), base_url="http://testserver")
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


async def _member_client(auth_client) -> AsyncClient:
    invite = await auth_client.post(
        "/api/v1/orgs/invites", json={"email": "v18-member@test.io", "role": "member"}
    )
    assert invite.status_code == 201, invite.text
    member = AsyncClient(transport=ASGITransport(app=main_app), base_url="http://testserver")
    accept = await member.post(
        "/api/v1/auth/accept-invite",
        json={
            "token": invite.json()["token"],
            "password": "memberpass1",
            "name": "V18 Member",
        },
    )
    assert accept.status_code == 200, accept.text
    member.headers["Authorization"] = f"Bearer {accept.json()['access_token']}"
    return member


def _browser_monitor(**overrides) -> Monitor:
    """An unattached Monitor row for direct worker-level tests."""
    base = dict(
        id=1,
        org_id=1,
        name="Browser Test",
        url="https://example.com",
        method="GET",
        interval_seconds=60,
        timeout_ms=10000,
        expected_status=200,
        monitor_type="browser",
        degraded_threshold_ms=None,
    )
    base.update(overrides)
    monitor = Monitor(**base)
    if "browser_steps" not in overrides:
        monitor.browser_steps = _steps()
    return monitor


# --- Create & validation ------------------------------------------------------


async def test_create_browser_monitor_persists_steps(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    assert created["monitor_type"] == "browser"
    assert created["browser_steps"] == _steps()
    assert created["regions"] == ["us-east"]
    # The write response reveals what the request submitted.
    assert created["browser_steps"][1]["value"] == "hunter2-secret"


async def test_create_browser_monitor_writer_get_reveals_fill(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    fetched = await auth_client.get(f"{MONITORS}/{created['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["browser_steps"][1]["value"] == "hunter2-secret"


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p.pop("browser_steps"),
        lambda p: p.update(browser_steps=[]),
        lambda p: p.update(browser_steps=[_steps()[1]]),  # first not goto
        lambda p: p.update(browser_steps=_steps() + [dict(GOTO_STEP)] * 8),  # 11 steps
        lambda p: p.update(browser_steps=[dict(GOTO_STEP, extra="x")]),
        lambda p: p.update(browser_steps=[dict(GOTO_STEP, action="hover")]),
        lambda p: p.update(interval_seconds=30),
        lambda p: p.update(regions=["eu-west"]),
        lambda p: p.update(probe_agent_id=1),
    ],
)
async def test_create_browser_monitor_invalid_422(auth_client, mutate):
    payload = _browser_payload()
    mutate(payload)
    resp = await auth_client.post(MONITORS, json=payload)
    assert resp.status_code == 422, resp.text


async def test_create_browser_monitor_step_timeout_above_monitor_422(auth_client):
    resp = await auth_client.post(
        MONITORS,
        json=_browser_payload(browser_steps=[dict(GOTO_STEP, timeout_ms=20000)]),
    )
    assert resp.status_code == 422, resp.text


async def test_create_browser_monitor_masked_fill_422(auth_client):
    steps = _steps()
    steps[1]["value"] = "***"
    resp = await auth_client.post(MONITORS, json=_browser_payload(browser_steps=steps))
    assert resp.status_code == 422, resp.text


@pytest.mark.parametrize(
    "wait_step",
    [
        {"name": "W", "action": "wait", "selector": "#ready", "ms": 1000},
        {"name": "W", "action": "wait"},  # neither selector nor ms
    ],
)
async def test_create_browser_monitor_bad_wait_422(auth_client, wait_step):
    resp = await auth_client.post(
        MONITORS, json=_browser_payload(browser_steps=[dict(GOTO_STEP), wait_step])
    )
    assert resp.status_code == 422, resp.text


async def test_http_create_clears_browser_steps(auth_client):
    resp = await auth_client.post(
        MONITORS,
        json={
            "name": "Plain HTTP",
            "url": "https://example.com/health",
            "monitor_type": "http",
            "browser_steps": _steps(),
        },
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["browser_steps"] is None


async def test_patch_browser_to_http_clears_steps(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    patched = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"monitor_type": "http"}
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["browser_steps"] is None


async def test_patch_http_to_browser_with_steps(auth_client):
    await _raise_plan(auth_client)
    created = await _create(
        auth_client,
        {"name": "Was HTTP", "url": "https://example.com/health", "interval_seconds": 60},
    )
    patched = await auth_client.patch(
        f"{MONITORS}/{created['id']}",
        json={
            "monitor_type": "browser",
            "url": "https://example.com",
            "browser_steps": _steps(),
        },
    )
    assert patched.status_code == 200, patched.text
    assert patched.json()["monitor_type"] == "browser"
    assert patched.json()["browser_steps"] == _steps()


async def test_patch_browser_interval_below_60_422(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"interval_seconds": 30}
    )
    assert resp.status_code == 422, resp.text


async def test_patch_masked_fill_sentinel_422(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    steps = _steps()
    steps[1]["value"] = "***"
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"browser_steps": steps}
    )
    assert resp.status_code == 422, resp.text


async def test_patch_only_steps_revalidates_goto_url(auth_client, monkeypatch):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    steps = _steps()
    steps[0]["url"] = "http://169.254.169.254/latest/meta-data/"
    resp = await auth_client.patch(
        f"{MONITORS}/{created['id']}", json={"browser_steps": steps}
    )
    assert resp.status_code == 422, resp.text


# --- Save-time SSRF -------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    ["http://127.0.0.1:9/", "http://169.254.169.254/latest/meta-data/"],
)
async def test_create_browser_start_url_ssrf_422(auth_client, monkeypatch, url):
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    resp = await auth_client.post(
        MONITORS, json=_browser_payload(url=url, browser_steps=[dict(GOTO_STEP, url=url)])
    )
    assert resp.status_code == 422, resp.text


async def test_create_browser_goto_ssrf_422(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    steps = [dict(GOTO_STEP), dict(GOTO_STEP, name="Metadata", url="http://169.254.169.254/")]
    resp = await auth_client.post(MONITORS, json=_browser_payload(browser_steps=steps))
    assert resp.status_code == 422, resp.text


async def test_create_browser_public_url_passes_ssrf(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    assert created["url"] == "https://example.com"


# --- Masking, RBAC, isolation ----------------------------------------------------


async def test_member_read_masks_fill_values(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    member = await _member_client(auth_client)
    fetched = await member.get(f"{MONITORS}/{created['id']}")
    assert fetched.status_code == 200, fetched.text
    assert fetched.json()["browser_steps"][1]["value"] == "***"
    listed = (await member.get(MONITORS)).json()
    match = [m for m in listed if m["id"] == created["id"]][0]
    assert match["browser_steps"][1]["value"] == "***"


async def test_member_cannot_write_browser_monitors(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    member = await _member_client(auth_client)
    assert (await member.post(MONITORS, json=_browser_payload(name="Member made"))).status_code == 403
    assert (
        await member.patch(f"{MONITORS}/{created['id']}", json={"timeout_ms": 5000})
    ).status_code == 403
    assert (
        await member.post(f"{MONITORS}/{created['id']}/check-now")
    ).status_code == 403


async def test_browser_anonymous_401(client):
    assert (await client.get(MONITORS)).status_code == 401
    assert (await client.post(MONITORS, json=_browser_payload())).status_code == 401
    assert (await client.get(f"{MONITORS}/1/browser-runs")).status_code == 401
    assert (await client.get(f"{MONITORS}/1/browser-runs/1/screenshot")).status_code == 401


async def test_browser_foreign_org_isolated(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    other = await _register_extra_client("v18-foreign@test.io", "V18 Foreign")
    mid = created["id"]
    assert (await other.get(f"{MONITORS}/{mid}")).status_code == 404
    assert (await other.patch(f"{MONITORS}/{mid}", json={"timeout_ms": 5000})).status_code == 404
    assert (await other.delete(f"{MONITORS}/{mid}")).status_code == 404
    assert (await other.post(f"{MONITORS}/{mid}/check-now")).status_code == 404
    assert (await other.get(f"{MONITORS}/{mid}/browser-runs")).status_code == 404
    assert (await other.get(f"{MONITORS}/{mid}/browser-runs/1/screenshot")).status_code == 404
    listed = (await other.get(MONITORS)).json()
    assert all(m["id"] != mid for m in listed)


# --- Plan caps ---------------------------------------------------------------------


async def test_free_plan_browser_create_400(auth_client):
    resp = await auth_client.post(MONITORS, json=_browser_payload())
    assert resp.status_code == 400, resp.text
    assert "Browser monitor limit" in resp.json()["detail"]


async def test_pro_browser_cap_three(auth_client):
    await _raise_plan(auth_client, plan="pro", max_monitors=10)
    for i in range(3):
        await _create(auth_client, _browser_payload(name=f"Browser {i}"))
    resp = await auth_client.post(MONITORS, json=_browser_payload(name="Browser 4"))
    assert resp.status_code == 400, resp.text
    assert "max 3" in resp.json()["detail"]


async def test_browser_switch_at_cap_400(auth_client):
    await _raise_plan(auth_client, plan="pro", max_monitors=10)
    for i in range(3):
        await _create(auth_client, _browser_payload(name=f"Browser {i}"))
    plain = await _create(
        auth_client,
        {"name": "Plain", "url": "https://example.com/health", "interval_seconds": 60},
    )
    resp = await auth_client.patch(
        f"{MONITORS}/{plain['id']}",
        json={
            "monitor_type": "browser",
            "url": "https://example.com",
            "browser_steps": _steps(),
        },
    )
    assert resp.status_code == 400, resp.text


async def test_browser_monitors_count_toward_max_monitors(auth_client):
    await _raise_plan(auth_client, plan="pro", max_monitors=4)
    for i in range(3):
        await _create(
            auth_client,
            {"name": f"HTTP {i}", "url": f"https://example{i}.com/health"},
        )
    await _create(auth_client, _browser_payload())
    resp = await auth_client.post(
        MONITORS,
        json={"name": "One too many", "url": "https://example9.com/health"},
    )
    assert resp.status_code == 400, resp.text
    assert "Monitor limit" in resp.json()["detail"]


# --- Worker: _browser_check ---------------------------------------------------------


def _service_client(handler) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.MockTransport(handler))


async def test_browser_check_up_maps_service_response():
    seen = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["url"] = str(request.url)
        seen["token"] = request.headers.get("x-browser-internal-token")
        seen["body"] = json.loads(request.content)
        return httpx.Response(
            200,
            json={
                "run_id": 7,
                "status": "up",
                "latency_ms": 321,
                "status_code": 200,
                "error_message": None,
                "assertion_error": None,
            },
        )

    async with _service_client(handler) as client:
        result = await worker._browser_check(client, _browser_monitor())

    assert result.status == "up"
    assert result.latency_ms == 321
    assert result.status_code == 200
    assert seen["url"].endswith("/v1/runs")
    assert seen["token"] == settings.browser_internal_token
    assert seen["body"]["steps"] == _steps()
    assert seen["body"]["url"] == "https://example.com"


async def test_browser_check_down_maps_assertion_error():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "run_id": 8,
                "status": "down",
                "latency_ms": 99,
                "status_code": 200,
                "error_message": None,
                "assertion_error": "Assertion failed for step 'Greeting present'",
            },
        )

    async with _service_client(handler) as client:
        result = await worker._browser_check(client, _browser_monitor())

    assert result.status == "down"
    assert result.assertion_error == "Assertion failed for step 'Greeting present'"


async def test_browser_check_degraded_maps():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            200,
            json={
                "run_id": 9,
                "status": "degraded",
                "latency_ms": 5000,
                "status_code": 200,
                "error_message": None,
                "assertion_error": None,
            },
        )

    async with _service_client(handler) as client:
        result = await worker._browser_check(
            client, _browser_monitor(degraded_threshold_ms=4000)
        )
    assert result.status == "degraded"


@pytest.mark.parametrize("status_code", [403, 503, 500])
async def test_browser_check_non_200_is_generic_down(status_code):
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(status_code, json={"detail": "internal detail"})

    async with _service_client(handler) as client:
        result = await worker._browser_check(client, _browser_monitor())
    assert result.status == "down"
    assert result.error_message == "Browser check unavailable"
    assert result.status_code is None


async def test_browser_check_transport_error_never_raises():
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("boom", request=request)

    async with _service_client(handler) as client:
        result = await worker._browser_check(client, _browser_monitor())
    assert result.status == "down"
    assert result.error_message == "Browser check unavailable"


async def test_browser_check_invalid_status_is_generic_down():
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"status": "weird", "latency_ms": 1})

    async with _service_client(handler) as client:
        result = await worker._browser_check(client, _browser_monitor())
    assert result.status == "down"
    assert result.error_message == "Browser check unavailable"


async def test_execute_check_dispatches_browser(monkeypatch):
    sentinel = CheckResult(monitor_id=1, status="up", latency_ms=1)
    calls = []

    async def fake_browser_check(client, monitor):
        calls.append(monitor.monitor_type)
        return sentinel

    monkeypatch.setattr(worker, "_browser_check", fake_browser_check)
    async with httpx.AsyncClient() as client:
        result = await worker.execute_check(client, _browser_monitor())
    assert result is sentinel
    assert calls == ["browser"]


# --- Step engine (runner) -----------------------------------------------------------


class FakeResponse:
    def __init__(self, status: int) -> None:
        self.status = status


class FakeLocator:
    def __init__(self, page, selector: str) -> None:
        self._page = page
        self._selector = selector

    async def text_content(self, timeout: int = 10000):
        return self._page.texts.get(self._selector)

    async def is_visible(self) -> bool:
        return self._selector in self._page.visible


class FakePage:
    """Duck-typed page implementing the runner's protocol."""

    def __init__(self, *, texts=None, visible=(), hang_on=None) -> None:
        self.texts = texts or {}
        self.visible = set(visible)
        self.hang_on = hang_on
        self.ssrf_blocked = False
        self.fills: list[tuple[str, str]] = []
        self.visited: list[str] = []

    async def goto(self, url, timeout=10000):
        self.visited.append(url)
        if self.hang_on == "goto":
            await asyncio.sleep(5)
        return FakeResponse(200)

    async def click(self, selector, timeout=10000):
        if self.hang_on == "click":
            await asyncio.sleep(5)

    async def fill(self, selector, value, timeout=10000):
        self.fills.append((selector, value))

    async def wait_for_selector(self, selector, timeout=10000):
        if self.hang_on == "wait_for_selector":
            await asyncio.sleep(5)

    async def wait_for_timeout(self, ms):
        if self.hang_on == "wait_for_timeout":
            await asyncio.sleep(5)

    def locator(self, selector):
        return FakeLocator(self, selector)


def _deadline(seconds: float = 5.0) -> float:
    return time.monotonic() + seconds


async def test_runner_happy_path_all_actions():
    steps = _steps() + [
        {"name": "Ready", "action": "wait", "selector": "#ready", "timeout_ms": 5000},
        {"name": "Pause", "action": "wait", "ms": 100, "timeout_ms": 5000},
        {
            "name": "Banner visible",
            "action": "assert_visible",
            "selector": "#banner",
            "timeout_ms": 5000,
        },
        {
            "name": "Submit",
            "action": "click",
            "selector": "#submit",
            "timeout_ms": 5000,
        },
    ]
    page = FakePage(
        texts={"#greeting": "Welcome back, friend"},
        visible={"#banner"},
    )
    outcome = await run_steps(page, steps, _deadline())
    assert outcome.status == "up"
    assert outcome.status_code == 200
    assert outcome.error_message is None
    assert outcome.assertion_error is None
    assert all(r["status"] == "pass" for r in outcome.step_results)
    assert page.visited == ["https://example.com"]
    assert page.fills == [("#password", "hunter2-secret")]


async def test_runner_degraded_when_slow_but_passing():
    page = FakePage(texts={"#greeting": "Welcome back"})
    outcome = await run_steps(page, _steps(), _deadline(), degraded_threshold_ms=-1)
    assert outcome.status == "degraded"


async def test_runner_assert_text_failure_no_secret_leak():
    page = FakePage(texts={"#greeting": "Goodbye"})
    outcome = await run_steps(page, _steps(), _deadline())
    assert outcome.status == "down"
    assert outcome.assertion_error is not None
    assert "Greeting present" in outcome.assertion_error
    # No expected/page text and no fill value anywhere in the outcome.
    blob = json.dumps(outcome.step_results) + (outcome.assertion_error or "")
    assert "Welcome back" not in blob
    assert "Goodbye" not in blob
    assert "hunter2-secret" not in blob
    assert outcome.error_message is None
    assert outcome.step_results[1]["status"] == "pass"
    assert outcome.step_results[2]["status"] == "fail"


async def test_runner_assert_visible_failure():
    steps = [
        dict(GOTO_STEP),
        {
            "name": "Banner",
            "action": "assert_visible",
            "selector": "#banner",
            "timeout_ms": 1000,
        },
    ]
    outcome = await run_steps(FakePage(), steps, _deadline())
    assert outcome.status == "down"
    assert outcome.assertion_error == "Assertion failed for step 'Banner'"


async def test_runner_step_timeout_is_down():
    page = FakePage(hang_on="click")
    steps = [
        dict(GOTO_STEP),
        {
            "name": "Click slow",
            "action": "click",
            "selector": "#x",
            "timeout_ms": 100,
        },
    ]
    outcome = await run_steps(page, steps, _deadline())
    assert outcome.status == "down"
    assert "timed out" in (outcome.step_results[1]["error"] or "")


async def test_runner_overall_deadline_exceeded_is_down():
    page = FakePage()
    outcome = await run_steps(page, _steps(), time.monotonic() - 1)
    assert outcome.status == "down"
    assert outcome.step_results[0]["status"] == "fail"
    assert "deadline" in (outcome.step_results[0]["error"] or "")


async def test_runner_ssrf_blocked_flag_aborts_run():
    page = FakePage(texts={"#greeting": "Welcome back"})
    page.ssrf_blocked = True
    outcome = await run_steps(page, _steps(), _deadline())
    assert outcome.status == "down"
    # Exception text is never persisted (it may embed locators / fill
    # arguments) — only the sanitized class name survives.
    assert outcome.error_message == "Step 'Load page' failed: PermissionError"
    # The blocked URL is never quoted.
    assert "169.254" not in json.dumps(outcome.step_results)
    assert "169.254" not in (outcome.error_message or "")


async def test_runner_unknown_action_is_down():
    outcome = await run_steps(FakePage(), [dict(GOTO_STEP, action="hover")], _deadline())
    assert outcome.status == "down"


# --- Adapter SSRF interception --------------------------------------------------------


class FakeRawPage:
    def __init__(self) -> None:
        self.handler = None

    async def route(self, pattern, handler):
        assert pattern == "**/*"
        self.handler = handler


class FakeRoute:
    def __init__(self, url: str) -> None:
        self.request = type("Req", (), {"url": url})()
        self.aborted = None
        self.continued = False

    async def abort(self, reason):
        self.aborted = reason

    async def continue_(self):
        self.continued = True


async def test_ssrf_interception_blocks_file_scheme():
    raw = FakeRawPage()
    page = playwright_adapter._PlaywrightPage(raw)
    await playwright_adapter._install_ssrf_interception(page)
    route = FakeRoute("file:///etc/passwd")
    await raw.handler(route)
    assert page.ssrf_blocked is True
    assert route.aborted == "blockedbyclient"
    assert route.continued is False


async def test_ssrf_interception_continues_public_url(monkeypatch):
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", True)
    raw = FakeRawPage()
    page = playwright_adapter._PlaywrightPage(raw)
    await playwright_adapter._install_ssrf_interception(page)
    route = FakeRoute("https://example.com/page")
    await raw.handler(route)
    assert page.ssrf_blocked is False
    assert route.continued is True


async def test_ssrf_interception_blocks_private_url(monkeypatch):
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    raw = FakeRawPage()
    page = playwright_adapter._PlaywrightPage(raw)
    await playwright_adapter._install_ssrf_interception(page)
    route = FakeRoute("http://169.254.169.254/latest/meta-data/")
    await raw.handler(route)
    assert page.ssrf_blocked is True
    assert route.aborted == "blockedbyclient"


def test_screenshot_cap_constant():
    assert MAX_SCREENSHOT_BYTES == 2 * 1024 * 1024


# --- Browser service HTTP API ------------------------------------------------------------


@pytest_asyncio.fixture(autouse=False)
async def _reset_schema():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    yield


def _service_client_for(main_app) -> AsyncClient:
    return AsyncClient(
        transport=ASGITransport(app=main_app), base_url="http://browser"
    )


def _run_payload(**overrides) -> dict:
    payload = {
        "monitor_id": 1,
        "org_id": 1,
        "url": "https://example.com",
        "steps": _steps(),
        "timeout_ms": 10000,
        "degraded_threshold_ms": None,
    }
    payload.update(overrides)
    return payload


async def test_service_health():
    async with _service_client_for(browser_service_main.app) as ac:
        resp = await ac.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


async def test_service_token_fail_closed_when_unconfigured(monkeypatch):
    monkeypatch.setattr(settings, "browser_internal_token", "")
    async with _service_client_for(browser_service_main.app) as ac:
        resp = await ac.post("/v1/runs", json=_run_payload())
    assert resp.status_code == 503


async def test_service_wrong_token_403(monkeypatch):
    monkeypatch.setattr(settings, "browser_internal_token", "right-token")
    async with _service_client_for(browser_service_main.app) as ac:
        resp = await ac.post(
            "/v1/runs",
            json=_run_payload(),
            headers={"X-Browser-Internal-Token": "wrong"},
        )
    assert resp.status_code == 403


async def test_service_busy_503(monkeypatch):
    monkeypatch.setattr(settings, "browser_internal_token", "tok")
    browser_service_main._semaphore = asyncio.Semaphore(1)
    await browser_service_main._semaphore.acquire()  # hold the only slot
    try:
        async with _service_client_for(browser_service_main.app) as ac:
            resp = await ac.post(
                "/v1/runs",
                json=_run_payload(timeout_ms=100),
                headers={"X-Browser-Internal-Token": "tok"},
            )
    finally:
        browser_service_main._semaphore.release()
        browser_service_main._semaphore = None
    assert resp.status_code == 503
    assert resp.json()["detail"] == "browser service busy"


async def test_service_run_persists_browser_run(monkeypatch, _reset_schema):
    monkeypatch.setattr(settings, "browser_internal_token", "tok")
    browser_service_main._semaphore = None

    async def fake_adapter(*, monitor_id, steps, timeout_ms, degraded_threshold_ms=None):
        return (
            type(
                "Outcome",
                (),
                {
                    "status": "down",
                    "step_results": [
                        {"name": "Load page", "action": "goto", "status": "fail",
                         "duration_ms": 12, "error": "boom"},
                    ],
                    "error_message": "boom",
                    "assertion_error": None,
                    "status_code": 500,
                    "total_duration_ms": 12,
                },
            )(),
            b"\x89PNG-fake",
        )

    monkeypatch.setattr(
        "app.browser_service.playwright_adapter.run_browser_steps", fake_adapter
    )
    async with _service_client_for(browser_service_main.app) as ac:
        resp = await ac.post(
            "/v1/runs",
            json=_run_payload(),
            headers={"X-Browser-Internal-Token": "tok"},
        )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "down"
    assert body["latency_ms"] == 12
    assert body["status_code"] == 500
    assert body["run_id"] is not None

    async with AsyncSessionLocal() as db:
        row = await db.get(BrowserRun, body["run_id"])
    assert row is not None
    assert row.monitor_id == 1 and row.org_id == 1
    assert row.screenshot_png == b"\x89PNG-fake"
    assert json.loads(row.step_results_json)[0]["action"] == "goto"


# --- browser-runs + screenshot endpoints --------------------------------------------------


async def _seed_browser_run(auth_client, monitor_id: int, **overrides) -> BrowserRun:
    org_id = (await auth_client.get("/api/v1/orgs/current")).json()["id"]
    values = dict(
        monitor_id=monitor_id,
        org_id=org_id,
        status="down",
        total_duration_ms=123,
        step_results_json=json.dumps(
            [
                {
                    "name": "Load page",
                    "action": "goto",
                    "status": "fail",
                    "duration_ms": 123,
                    "error": "boom",
                }
            ]
        ),
        error_message="boom",
        screenshot_png=b"\x89PNG-fake",
    )
    values.update(overrides)
    async with AsyncSessionLocal() as db:
        row = BrowserRun(**values)
        db.add(row)
        await db.commit()
        await db.refresh(row)
        return row


async def test_browser_runs_list_and_screenshot(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    row = await _seed_browser_run(auth_client, created["id"])
    await _seed_browser_run(
        auth_client, created["id"], status="up", screenshot_png=None, error_message=None
    )

    listed = await auth_client.get(f"{MONITORS}/{created['id']}/browser-runs")
    assert listed.status_code == 200, listed.text
    runs = listed.json()
    assert len(runs) == 2
    assert runs[0]["status"] == "up"  # newest first
    assert runs[0]["screenshot_available"] is False
    assert runs[1]["id"] == row.id
    assert runs[1]["screenshot_available"] is True
    assert "screenshot" not in runs[1]  # blob is never serialized here
    assert runs[1]["step_results"][0]["action"] == "goto"

    shot = await auth_client.get(
        f"{MONITORS}/{created['id']}/browser-runs/{row.id}/screenshot"
    )
    assert shot.status_code == 200, shot.text
    assert shot.headers["content-type"] == "image/png"
    assert shot.headers["cache-control"] == "private, no-store"
    assert shot.content == b"\x89PNG-fake"


async def test_screenshot_without_blob_404_and_member_403(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    row = await _seed_browser_run(
        auth_client, created["id"], status="up", screenshot_png=None
    )
    assert (
        await auth_client.get(
            f"{MONITORS}/{created['id']}/browser-runs/{row.id}/screenshot"
        )
    ).status_code == 404

    shot_row = await _seed_browser_run(auth_client, created["id"])
    member = await _member_client(auth_client)
    assert (
        await member.get(f"{MONITORS}/{created['id']}/browser-runs/{shot_row.id}/screenshot")
    ).status_code == 403
    # Members may still list runs (read-only surface).
    assert (await member.get(f"{MONITORS}/{created['id']}/browser-runs")).status_code == 200


async def test_screenshot_wrong_monitor_pairing_404(auth_client):
    await _raise_plan(auth_client)
    first = await _create(auth_client, _browser_payload(name="First"))
    second = await _create(auth_client, _browser_payload(name="Second"))
    row = await _seed_browser_run(auth_client, first["id"])
    assert (
        await auth_client.get(
            f"{MONITORS}/{second['id']}/browser-runs/{row.id}/screenshot"
        )
    ).status_code == 404


async def test_browser_runs_empty_list(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    resp = await auth_client.get(f"{MONITORS}/{created['id']}/browser-runs")
    assert resp.status_code == 200
    assert resp.json() == []


async def test_check_now_persists_browser_result(auth_client, monkeypatch):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())

    async def fake_browser_check(client, monitor):
        return CheckResult(
            monitor_id=monitor.id,
            status="up",
            latency_ms=42,
            status_code=200,
            checked_at=datetime.now(UTC),
        )

    monkeypatch.setattr(worker, "_browser_check", fake_browser_check)
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/check-now")
    assert resp.status_code == 200, resp.text
    assert resp.json()["status"] == "up"
    history = await auth_client.get(f"{MONITORS}/{created['id']}/history")
    assert any(r["status"] == "up" for r in history.json())


# --- Config-as-code ------------------------------------------------------------------------


async def test_config_import_export_round_trips_browser(auth_client):
    await _raise_plan(auth_client)
    resp = await auth_client.post(
        f"{CONFIG}/import",
        json={
            "name": "browser-config",
            "dry_run": False,
            "monitors": [
                {
                    "name": "Imported Browser",
                    "url": "https://example.com",
                    "monitor_type": "browser",
                    "interval_seconds": 60,
                    "timeout_ms": 10000,
                    "regions": ["us-east"],
                    "browser_steps": _steps(),
                }
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["monitors_created"] == 1, resp.text

    exported = (await auth_client.get(f"{CONFIG}/export")).json()
    by_name = {m["name"]: m for m in exported["monitors"]}
    assert by_name["Imported Browser"]["browser_steps"] == _steps()
    assert by_name["Imported Browser"]["monitor_type"] == "browser"


async def test_member_export_masks_browser_fill_values(auth_client):
    await _raise_plan(auth_client)
    await _create(auth_client, _browser_payload())
    owner_export = (await auth_client.get(f"{CONFIG}/export")).json()
    assert owner_export["monitors"][0]["browser_steps"][1]["value"] == "hunter2-secret"

    member = await _member_client(auth_client)
    member_export = await member.get(f"{CONFIG}/export")
    assert member_export.status_code == 200, member_export.text
    masked = member_export.json()["monitors"][0]["browser_steps"]
    assert masked[1]["value"] == "***"


# --- Retention -------------------------------------------------------------------------------


async def test_browser_runs_retention_purge(_reset_schema):
    now = datetime(2026, 6, 1, tzinfo=UTC)
    async with AsyncSessionLocal() as db:
        org = Organization(name="Retention Org", slug="retention-org")
        db.add(org)
        await db.commit()
        monitor = Monitor(org_id=org.id, name="M", url="https://example.com")
        db.add(monitor)
        await db.commit()
        db.add_all(
            [
                BrowserRun(
                    monitor_id=monitor.id,
                    org_id=org.id,
                    status="down",
                    ran_at=now - timedelta(days=31),
                ),
                BrowserRun(
                    monitor_id=monitor.id,
                    org_id=org.id,
                    status="up",
                    ran_at=now - timedelta(days=10),
                ),
            ]
        )
        await db.commit()
        results = await retention_module.purge_org(db, org.id, now=now)
    assert results["browser_runs"] == 1
    async with AsyncSessionLocal() as db:
        remaining = await db.scalar(select(func.count()).select_from(BrowserRun))
    assert remaining == 1


# --- Review-fix regressions ------------------------------------------------------


class _LeakyPage(FakePage):
    """A page whose fill raises a Playwright-style call log embedding the
    selector and the submitted value — the leak the sanitizer must stop."""

    async def fill(self, selector, value, timeout=10000):
        raise RuntimeError(
            f"Timeout {timeout}ms exceeded.\n"
            f"Call log:\n  - fill('#password', 'hunter2-secret')\n"
            f"  - waiting for locator('text=hunter2-secret')"
        )


async def test_runner_step_error_never_persists_exception_text():
    outcome = await run_steps(_LeakyPage(texts={"#greeting": "Welcome back"}), _steps(), _deadline())
    assert outcome.status == "down"
    assert outcome.error_message == "Step 'Sign in' failed: RuntimeError"
    blob = json.dumps(outcome.step_results) + (outcome.error_message or "")
    assert "hunter2-secret" not in blob
    assert "#password" not in blob
    assert "Call log" not in blob


async def test_service_rejects_malformed_step_shapes(monkeypatch):
    monkeypatch.setattr(settings, "browser_internal_token", "tok")
    bad_payloads = [
        _run_payload(steps=[]),  # empty
        _run_payload(steps=[_steps()[1]]),  # first step not goto
        _run_payload(steps=[dict(GOTO_STEP, action="hover")]),  # unknown action
        _run_payload(  # wait with both selector and ms
            steps=[dict(GOTO_STEP), {"name": "W", "action": "wait", "selector": "#x", "ms": 100, "timeout_ms": 1000}]
        ),
        _run_payload(  # wait with neither selector nor ms
            steps=[dict(GOTO_STEP), {"name": "W", "action": "wait", "timeout_ms": 1000}]
        ),
        _run_payload(steps=[dict(GOTO_STEP, timeout_ms=99999)]),  # step timeout out of bounds
        _run_payload(steps=[dict(GOTO_STEP), {"name": "F", "action": "fill", "selector": "#x", "timeout_ms": 1000}]),  # fill without value
    ]
    async with _service_client_for(browser_service_main.app) as ac:
        for payload in bad_payloads:
            resp = await ac.post(
                "/v1/runs",
                json=payload,
                headers={"X-Browser-Internal-Token": "tok"},
            )
            assert resp.status_code == 422, (payload, resp.status_code, resp.text)


async def _hand_edit_snapshot(monitor_id: int, **changes) -> None:
    """Edit the monitor's latest revision snapshot directly (as a
    hand-edited / pre-guard snapshot would look)."""
    async with AsyncSessionLocal() as db:
        rev = await db.scalar(
            select(MonitorRevision)
            .where(MonitorRevision.monitor_id == monitor_id)
            .order_by(MonitorRevision.version.desc())
        )
        assert rev is not None
        snapshot = json.loads(rev.snapshot_json)
        snapshot.update(changes)
        rev.snapshot_json = json.dumps(snapshot)
        await db.commit()


async def _latest_revision(auth_client, monitor_id: int) -> dict:
    resp = await auth_client.get(f"{MONITORS}/{monitor_id}/revisions")
    assert resp.status_code == 200, resp.text
    return resp.json()[-1]


async def test_revision_restore_rejects_agent_assigned_browser(auth_client):
    await _raise_plan(auth_client)
    agent = await auth_client.post("/api/v1/probe-agents", json={"name": "v18-agent"})
    assert agent.status_code == 201, agent.text
    created = await _create(auth_client, _browser_payload())
    # A snapshot carrying probe_agent_id alongside browser type is the
    # effective (browser, assigned) pair create/PATCH reject — restore
    # must reject it too, even though the monitor is currently unassigned.
    await _hand_edit_snapshot(created["id"], probe_agent_id=agent.json()["id"])
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    assert "cannot be assigned to a probe agent" in resp.json()["detail"]


async def test_revision_restore_rejects_private_goto(auth_client, monkeypatch):
    monkeypatch.setattr(settings, "ssrf_allow_private_targets", False)
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    steps = _steps()
    steps[0] = dict(steps[0], url="http://169.254.169.254/latest/meta-data/")
    await _hand_edit_snapshot(created["id"], browser_steps=steps)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text


@pytest.mark.parametrize(
    "changes",
    [
        {"interval_seconds": 30},  # < 60s
        {"regions": ["eu-west"]},  # not us-east
        {"timeout_ms": 1000},  # step timeouts (10000/5000) exceed monitor timeout
    ],
)
async def test_revision_restore_rejects_invalid_browser_effective_row(auth_client, changes):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], **changes)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text


@pytest.mark.parametrize(
    "changes",
    [
        {"timeout_ms": None},
        {"timeout_ms": "10000"},
        {"timeout_ms": True},
        {"interval_seconds": None},
        {"interval_seconds": "60"},
        {"browser_steps": "not-a-list"},
        {"browser_steps": 42},
        {"regions": "us-east"},
        {"regions": None},
    ],
)
async def test_revision_restore_malformed_types_are_422_not_500(auth_client, changes):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], **changes)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    # The stored row is untouched by a rejected restore.
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["interval_seconds"] == 60
    assert current["timeout_ms"] == 10000


@pytest.mark.parametrize(
    "bad_step",
    [
        {"name": "Load page", "action": "goto", "url": None, "timeout_ms": 10000},
        {"name": "Load page", "action": "goto", "url": 42, "timeout_ms": 10000},
        {"name": "Load page", "action": "goto", "url": "https://example.com", "timeout_ms": None},
        {"name": "Load page", "action": "goto", "url": "https://example.com", "timeout_ms": "10000"},
        {"name": "Load page", "action": "goto", "url": "https://example.com", "timeout_ms": 50},
    ],
)
async def test_revision_restore_malformed_step_types_are_422(auth_client, bad_step):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], browser_steps=[bad_step])
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text


@pytest.mark.parametrize(
    "bad_url", [None, 0, False, "", 42, "   "]
)
async def test_revision_restore_falsy_or_bad_top_level_url_is_422(auth_client, bad_url):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], url=bad_url)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["url"] == "https://example.com"


_GOOD_GOTO = {"name": "Load page", "action": "goto", "url": "https://example.com", "timeout_ms": 10000}


@pytest.mark.parametrize(
    "bad_steps",
    [
        # Unknown / non-string action
        [{**_GOOD_GOTO, "action": "hover"}],
        [{**_GOOD_GOTO, "action": 42}],
        [{**_GOOD_GOTO, "action": None}],
        # Missing / mistyped per-action fields
        [{**_GOOD_GOTO}, {"name": "Click", "action": "click", "timeout_ms": 10000}],
        [
            {**_GOOD_GOTO},
            {"name": "Click", "action": "click", "selector": 42, "timeout_ms": 10000},
        ],
        [
            {**_GOOD_GOTO},
            {"name": "Fill", "action": "fill", "selector": "#pw", "value": None, "timeout_ms": 10000},
        ],
        [
            {**_GOOD_GOTO},
            {"name": "Fill", "action": "fill", "selector": "#pw", "value": 123, "timeout_ms": 10000},
        ],
        [
            {**_GOOD_GOTO},
            {"name": "Fill", "action": "fill", "selector": "#pw", "timeout_ms": 10000},
        ],
        [
            {**_GOOD_GOTO},
            {"name": "Check", "action": "assert_text", "timeout_ms": 10000},
        ],
        [
            {**_GOOD_GOTO},
            {"name": "Check", "action": "assert_visible", "timeout_ms": 10000},
        ],
        # wait: both selector and ms, or neither
        [
            {**_GOOD_GOTO},
            {"name": "Wait", "action": "wait", "selector": ".x", "ms": 500, "timeout_ms": 10000},
        ],
        [{**_GOOD_GOTO}, {"name": "Wait", "action": "wait", "timeout_ms": 10000}],
        [
            {**_GOOD_GOTO},
            {"name": "Wait", "action": "wait", "ms": "500", "timeout_ms": 10000},
        ],
        # Empty name / extra field
        [{**_GOOD_GOTO, "name": ""}],
        [{**_GOOD_GOTO, "surprise": True}],
    ],
)
async def test_revision_restore_malformed_step_shapes_are_422(auth_client, bad_steps):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], browser_steps=bad_steps)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    # The stored row is untouched by a rejected restore.
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["browser_steps"] == _steps()


@pytest.mark.parametrize(
    "bad_type", [None, 0, "", 42, True, "bogus", "BROWSER"]
)
async def test_revision_restore_malformed_monitor_type_is_422(auth_client, bad_type):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], monitor_type=bad_type)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    # The stored row is untouched by a rejected restore.
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["monitor_type"] == "browser"


@pytest.mark.parametrize("bad_name", [None, 42, 3.5, ["x"], ""])
async def test_revision_restore_malformed_name_is_422(auth_client, bad_name):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], name=bad_name)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["name"] == "Browser checkout"


@pytest.mark.parametrize(
    "changes",
    [
        {"interval_seconds": 29},
        {"interval_seconds": 86401},
        {"timeout_ms": 99},
        {"timeout_ms": 60001},
        {"expected_status": 99},
        {"failure_threshold": 0},
        {"is_active": "yes"},
        {"method": "FETCH"},
        {"dns_record_type": "SRV"},
        {"regions": []},
        {"regions": ["us-east", 42]},
        {"tags": "not-a-list"},
        {"probe_agent_id": "1"},
        {"group_id": True},
    ],
)
async def test_revision_restore_malformed_scalar_shapes_are_422(auth_client, changes):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], **changes)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["interval_seconds"] == 60
    assert current["timeout_ms"] == 10000


async def test_revision_restore_http_with_malformed_browser_steps_is_422(auth_client):
    await _raise_plan(auth_client)
    created = await _create(
        auth_client,
        {
            "name": "Plain HTTP",
            "url": "https://example.com",
            "monitor_type": "http",
            "interval_seconds": 60,
            "timeout_ms": 10000,
        },
    )
    assert created["browser_steps"] is None
    await _hand_edit_snapshot(created["id"], browser_steps="not-a-list")
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["browser_steps"] is None
    assert current["monitor_type"] == "http"


async def test_revision_restore_http_with_malformed_step_shape_is_422(auth_client):
    await _raise_plan(auth_client)
    created = await _create(
        auth_client,
        {
            "name": "Plain HTTP 2",
            "url": "https://example.com",
            "monitor_type": "http",
            "interval_seconds": 60,
            "timeout_ms": 10000,
        },
    )
    await _hand_edit_snapshot(
        created["id"],
        browser_steps=[
            _GOOD_GOTO,
            {"name": "Click", "action": "click", "timeout_ms": 10000},
        ],
    )
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["browser_steps"] is None


async def test_revision_restore_unedited_snapshot_still_restores(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 200, resp.text
    assert resp.json()["browser_steps"] == _steps()
    assert resp.json()["monitor_type"] == "browser"


@pytest.mark.parametrize(
    "bad_url",
    [
        "http:/x",  # 7 chars — below the create-schema min_length=8
        "https://example.com/" + "a" * 2049,  # >2048: Postgres DataError, not 422
    ],
)
async def test_revision_restore_url_length_bounds_are_422(auth_client, bad_url):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], url=bad_url)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["url"] == "https://example.com"


async def test_revision_restore_unknown_region_is_422(auth_client):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], regions=["moon"])
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["regions"] == ["us-east"]


@pytest.mark.parametrize(
    "bad_tags",
    [
        ["  "],  # blank after strip
        ["ok", ""],  # empty entry
        ["x" * 51],  # over the 50-char create-schema limit
    ],
)
async def test_revision_restore_dirty_tags_are_422(auth_client, bad_tags):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], tags=bad_tags)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["tags"] == []


@pytest.mark.parametrize(
    "bad_headers",
    [
        "not json",
        '["x"]',  # JSON, but not an object
        '{"X-A": 1}',  # non-string header value
    ],
)
async def test_revision_restore_invalid_request_headers_json_is_422(auth_client, bad_headers):
    await _raise_plan(auth_client)
    created = await _create(auth_client, _browser_payload())
    await _hand_edit_snapshot(created["id"], request_headers_json=bad_headers)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["request_headers_json"] is None


@pytest.mark.parametrize("bad_method", ["bogus", "", None, 42])
async def test_revision_restore_grpc_method_format_is_422(auth_client, bad_method):
    await _raise_plan(auth_client)
    created = await _create(
        auth_client,
        {
            "name": "gRPC health",
            "url": "api.example.com:443",
            "monitor_type": "grpc",
            "grpc_method": "health.v1.Health/Check",
            "interval_seconds": 60,
            "timeout_ms": 10000,
        },
    )
    await _hand_edit_snapshot(created["id"], grpc_method=bad_method)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["grpc_method"] == "health.v1.Health/Check"


async def test_revision_restore_unedited_grpc_snapshot_still_restores(auth_client):
    await _raise_plan(auth_client)
    created = await _create(
        auth_client,
        {
            "name": "gRPC health 2",
            "url": "api.example.com:443",
            "monitor_type": "grpc",
            "grpc_method": "health.v1.Health/Check",
            "interval_seconds": 60,
            "timeout_ms": 10000,
        },
    )
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 200, resp.text
    assert resp.json()["grpc_method"] == "health.v1.Health/Check"


@pytest.mark.parametrize(
    "bad_steps",
    [
        # 11 click-first steps: over the cap AND first-step-not-goto.
        [
            {"name": f"Click {i}", "action": "click", "selector": "#x", "timeout_ms": 10000}
            for i in range(11)
        ],
        # A single well-formed step, but not a goto.
        [{"name": "Click", "action": "click", "selector": "#x", "timeout_ms": 10000}],
        # Empty list carried on a non-browser monitor.
        [],
    ],
)
async def test_revision_restore_http_with_count_or_first_step_violation_is_422(
    auth_client, bad_steps
):
    await _raise_plan(auth_client)
    created = await _create(
        auth_client,
        {
            "name": "Plain HTTP 3",
            "url": "https://example.com",
            "monitor_type": "http",
            "interval_seconds": 60,
            "timeout_ms": 10000,
        },
    )
    await _hand_edit_snapshot(created["id"], browser_steps=bad_steps)
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 422, resp.text
    current = (await auth_client.get(f"{MONITORS}/{created['id']}")).json()
    assert current["browser_steps"] is None


async def test_revision_restore_http_with_valid_carried_steps_still_restores(auth_client):
    await _raise_plan(auth_client)
    created = await _create(
        auth_client,
        {
            "name": "Plain HTTP 4",
            "url": "https://example.com",
            "monitor_type": "http",
            "interval_seconds": 60,
            "timeout_ms": 10000,
        },
    )
    await _hand_edit_snapshot(created["id"], browser_steps=[_GOOD_GOTO])
    rev = await _latest_revision(auth_client, created["id"])
    resp = await auth_client.post(f"{MONITORS}/{created['id']}/revisions/{rev['id']}/restore")
    assert resp.status_code == 200, resp.text
    assert resp.json()["browser_steps"] == [_GOOD_GOTO]


async def test_config_import_preserves_masked_fill_from_member_export(auth_client):
    await _raise_plan(auth_client)
    await _create(auth_client, _browser_payload())
    member = await _member_client(auth_client)
    member_export = (await member.get(f"{CONFIG}/export")).json()
    assert member_export["monitors"][0]["browser_steps"][1]["value"] == "***"
    # Re-importing the member's masked document must not clobber the
    # stored credential (Issue #228 pattern extended to browser steps).
    resp = await auth_client.post(
        f"{CONFIG}/import",
        json={"name": "reimport", "dry_run": False, "monitors": member_export["monitors"]},
    )
    assert resp.status_code == 200, resp.text
    exported = (await auth_client.get(f"{CONFIG}/export")).json()
    assert exported["monitors"][0]["browser_steps"][1]["value"] == "hunter2-secret"


async def test_config_import_create_with_masked_fill_is_item_error(auth_client):
    await _raise_plan(auth_client)
    steps = _steps()
    steps[1] = dict(steps[1], value="***")
    resp = await auth_client.post(
        f"{CONFIG}/import",
        json={
            "name": "masked-create",
            "dry_run": False,
            "monitors": [
                {
                    "name": "Masked Browser",
                    "url": "https://example.com",
                    "monitor_type": "browser",
                    "interval_seconds": 60,
                    "timeout_ms": 10000,
                    "regions": ["us-east"],
                    "browser_steps": steps,
                }
            ],
        },
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["monitors_created"] == 0
    assert body["items"][0]["action"] == "error"
    assert "fill value" in body["items"][0]["detail"]
