"""Internal browser service HTTP API (Synthetics Phase 2a).

Internal-network only: no host port, no nginx route, no middleware.
The check worker calls ``POST /v1/runs`` synchronously with an
internal token; the service runs the steps in Chromium, persists its
own ``BrowserRun`` row before responding, and returns the outcome for
the worker to map onto a ``CheckResult``.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import logging
from typing import Any

from fastapi import FastAPI, Header, HTTPException, status
from pydantic import BaseModel, Field, model_validator

from app.browser_service.runner import BrowserRunOutcome
from app.core.config import settings
from app.core.database import AsyncSessionLocal
from app.models import BrowserRun

logger = logging.getLogger(__name__)

app = FastAPI(title="PulseGrid Browser Service", docs_url=None, redoc_url=None)

# Bound concurrent Chromium runs (plan §4.3); created lazily per event
# loop via _get_semaphore so tests can reset it.
_semaphore: asyncio.Semaphore | None = None


def _get_semaphore() -> asyncio.Semaphore:
    global _semaphore
    if _semaphore is None:
        _semaphore = asyncio.Semaphore(max(1, settings.browser_concurrency))
    return _semaphore


class BrowserRunRequest(BaseModel):
    """Run payload from the worker — plain dicts, decoupled from
    ``app.schemas`` so the service stays independently testable."""

    monitor_id: int
    org_id: int
    url: str
    steps: list[dict[str, Any]]
    timeout_ms: int = Field(ge=100, le=60000)
    degraded_threshold_ms: int | None = None

    @model_validator(mode="after")
    def _validate_steps(self) -> BrowserRunRequest:
        """Shape-check step dicts at the service boundary.

        Defense in depth: the worker is the sole caller and the API
        validates on save, but a stale worker or hand-edited row must
        not crash the runner with a malformed step.
        """
        if not self.steps:
            raise ValueError("steps must be a non-empty list")
        if len(self.steps) > 10:
            raise ValueError("at most 10 browser steps are supported")
        if not isinstance(self.steps[0], dict) or self.steps[0].get(
            "action"
        ) != "goto":
            raise ValueError("the first browser step must be a goto step")
        for step in self.steps:
            if not isinstance(step, dict):
                raise ValueError("each browser step must be an object")
            action = step.get("action")
            if action not in {
                "goto",
                "click",
                "fill",
                "assert_text",
                "assert_visible",
                "wait",
            }:
                raise ValueError(f"unknown browser step action: {action!r}")
            timeout = step.get("timeout_ms", 10000)
            if not isinstance(timeout, int) or not 100 <= timeout <= 30000:
                raise ValueError("step timeout_ms must be between 100 and 30000")
            if action == "goto" and not step.get("url"):
                raise ValueError("goto steps require a url")
            if action in ("click", "fill", "assert_visible") and not step.get(
                "selector"
            ):
                raise ValueError(f"{action} steps require a selector")
            if action == "fill" and step.get("value") is None:
                raise ValueError("fill steps require a value")
            if action == "assert_text" and step.get("text") is None:
                raise ValueError("assert_text steps require text")
            if action == "wait":
                has_selector = bool(step.get("selector"))
                has_ms = step.get("ms") is not None
                if has_selector == has_ms:
                    raise ValueError(
                        "wait steps require exactly one of selector or ms"
                    )
        return self


class BrowserRunResponse(BaseModel):
    run_id: int | None
    status: str  # "up" | "down" | "degraded"
    latency_ms: int
    status_code: int | None
    error_message: str | None
    assertion_error: str | None


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok"}


def _check_internal_token(token: str | None) -> None:
    """Fail closed: an unconfigured token rejects every run request."""
    if not settings.browser_internal_token:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="browser service not configured",
        )
    if token is None or not hmac.compare_digest(
        token, settings.browser_internal_token
    ):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden"
        )


async def _persist_run(
    request: BrowserRunRequest,
    outcome: BrowserRunOutcome,
    screenshot: bytes | None,
) -> int | None:
    """Persist the ``BrowserRun`` row; never fail the check on error."""
    try:
        async with AsyncSessionLocal() as db:
            row = BrowserRun(
                monitor_id=request.monitor_id,
                org_id=request.org_id,
                status=outcome.status,
                total_duration_ms=outcome.total_duration_ms,
                step_results_json=json.dumps(outcome.step_results),
                error_message=outcome.error_message,
                screenshot_png=screenshot,
            )
            db.add(row)
            await db.commit()
            await db.refresh(row)
            return row.id
    except Exception:  # noqa: BLE001 — artifact persistence is best-effort
        logger.exception(
            "browser: failed to persist BrowserRun for monitor %s",
            request.monitor_id,
        )
        return None


@app.post("/v1/runs", response_model=BrowserRunResponse)
async def run_browser_check(
    request: BrowserRunRequest,
    x_browser_internal_token: str | None = Header(default=None),
) -> BrowserRunResponse:
    _check_internal_token(x_browser_internal_token)
    budget = request.timeout_ms / 1000.0 + 5
    try:
        await asyncio.wait_for(
            _get_semaphore().acquire(), timeout=budget
        )
    except TimeoutError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="browser service busy",
        ) from exc
    try:
        # Lazy import: the adapter is the only Playwright consumer, so
        # tests monkeypatching it run without Playwright installed.
        from app.browser_service.playwright_adapter import run_browser_steps

        outcome, screenshot = await run_browser_steps(
            monitor_id=request.monitor_id,
            steps=request.steps,
            timeout_ms=request.timeout_ms,
            degraded_threshold_ms=request.degraded_threshold_ms,
        )
    finally:
        _get_semaphore().release()
    run_id = await _persist_run(request, outcome, screenshot)
    return BrowserRunResponse(
        run_id=run_id,
        status=outcome.status,
        latency_ms=outcome.total_duration_ms,
        status_code=outcome.status_code,
        error_message=outcome.error_message,
        assertion_error=outcome.assertion_error,
    )
