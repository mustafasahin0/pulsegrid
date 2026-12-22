"""Duck-typed browser step engine for multi-step monitors (V18).

``run_steps`` executes a validated step list against any page object
implementing the async protocol used by
``app.browser_service.playwright_adapter`` (``goto`` / ``click`` /
``fill`` / ``wait_for_selector`` / ``wait_for_timeout`` /
``locator(...).text_content()`` / ``locator(...).is_visible()``).
Keeping the engine free of Playwright imports makes it unit-testable
with a fake page in the backend pytest environment, which does not
install Playwright.

Security invariants:
- Step results carry ``{name, action, status, duration_ms, error}``
  only — never selectors, fill values, or expected/page text.
- ``assertion_error`` is set only for ``assert_text`` /
  ``assert_visible`` failures and never quotes the expected text or
  the page's text.
- A page-level ``ssrf_blocked`` flag (set by the adapter's route
  handler) aborts the run ``down`` without quoting the blocked URL.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

MAX_ERROR_CHARS = 500
MAX_SCREENSHOT_BYTES = 2 * 1024 * 1024  # 2 MiB

_ASSERT_ACTIONS = ("assert_text", "assert_visible")


@dataclass
class BrowserRunOutcome:
    """Result of one ``run_steps`` execution."""

    status: str  # "up" | "down" | "degraded"
    step_results: list[dict[str, Any]] = field(default_factory=list)
    error_message: str | None = None
    assertion_error: str | None = None
    status_code: int | None = None
    total_duration_ms: int = 0


def _truncate(text: str) -> str:
    return text[:MAX_ERROR_CHARS]


def _step_error(exc: BaseException, name: str = "") -> str:
    """Sanitized failure message — exception class only, never raw text.

    Playwright exception messages embed a call log naming locators and
    ``fill(...)`` arguments, which would leak credentials into member-
    readable run history. Only the exception class (``Error``,
    ``TimeoutError``, ...) is safe to persist.
    """
    label = f"Step '{name}'" if name else "Step"
    return _truncate(f"{label} failed: {type(exc).__name__}")


async def _run_step(page: Any, step: dict[str, Any]) -> int | None:
    """Execute one step; returns the goto response status, else None."""
    action = step.get("action")
    timeout_ms = step.get("timeout_ms", 10000)
    if action == "goto":
        response = await page.goto(step["url"], timeout=timeout_ms)
        if response is not None and isinstance(
            getattr(response, "status", None), int
        ):
            return response.status
        return None
    if action == "click":
        await page.click(step["selector"], timeout=timeout_ms)
        return None
    if action == "fill":
        await page.fill(step["selector"], step["value"], timeout=timeout_ms)
        return None
    if action == "assert_text":
        selector = step.get("selector") or "body"
        actual = await page.locator(selector).text_content(timeout=timeout_ms)
        if actual is None or step["text"] not in actual:
            raise AssertionError(f"Assertion failed for step '{step['name']}'")
        return None
    if action == "assert_visible":
        if not await page.locator(step["selector"]).is_visible():
            raise AssertionError(f"Assertion failed for step '{step['name']}'")
        return None
    if action == "wait":
        if step.get("selector"):
            await page.wait_for_selector(step["selector"], timeout=timeout_ms)
        else:
            await page.wait_for_timeout(step["ms"])
        return None
    raise ValueError(f"Unknown browser step action: {action!r}")


async def run_steps(
    page: Any,
    steps: list[dict[str, Any]],
    overall_deadline: float,
    *,
    degraded_threshold_ms: int | None = None,
) -> BrowserRunOutcome:
    """Run *steps* sequentially against *page* until one fails.

    ``overall_deadline`` is a ``time.monotonic()`` timestamp bounding
    the whole run; each step's own ``timeout_ms`` is additionally
    bounded by the remaining time. The first failure ends the run.
    """
    started = time.monotonic()
    step_results: list[dict[str, Any]] = []
    status_code: int | None = None
    error_message: str | None = None
    assertion_error: str | None = None
    failed = False

    for step in steps:
        name = step.get("name", "")
        action = step.get("action", "")
        step_started = time.monotonic()
        remaining_ms = int((overall_deadline - step_started) * 1000)
        if remaining_ms <= 0:
            step_results.append(
                {
                    "name": name,
                    "action": action,
                    "status": "fail",
                    "duration_ms": 0,
                    "error": f"Step '{name}' timed out: overall deadline exceeded",
                }
            )
            error_message = f"Step '{name}' timed out: overall deadline exceeded"
            failed = True
            break
        timeout_ms = min(step.get("timeout_ms", 10000), remaining_ms)
        try:
            goto_status = await asyncio.wait_for(
                _run_step(page, {**step, "timeout_ms": timeout_ms}),
                timeout=timeout_ms / 1000.0,
            )
            if goto_status is not None:
                status_code = goto_status
            if getattr(page, "ssrf_blocked", False):
                raise PermissionError(
                    "SSRFBlocked: request blocked by SSRF guard"
                )
        except TimeoutError:
            step_results.append(
                {
                    "name": name,
                    "action": action,
                    "status": "fail",
                    "duration_ms": int((time.monotonic() - step_started) * 1000),
                    "error": f"Step '{name}' timed out after {timeout_ms}ms",
                }
            )
            error_message = f"Step '{name}' timed out after {timeout_ms}ms"
            failed = True
            break
        except Exception as exc:  # noqa: BLE001 — one step must not raise
            duration_ms = int((time.monotonic() - step_started) * 1000)
            if isinstance(exc, AssertionError):
                message = _truncate(str(exc) or f"Assertion failed for step '{name}'")
                assertion_error = message
                step_error = message
            else:
                step_error = _step_error(exc, name)
                error_message = step_error
            step_results.append(
                {
                    "name": name,
                    "action": action,
                    "status": "fail",
                    "duration_ms": duration_ms,
                    "error": step_error,
                }
            )
            failed = True
            break
        step_results.append(
            {
                "name": name,
                "action": action,
                "status": "pass",
                "duration_ms": int((time.monotonic() - step_started) * 1000),
                "error": None,
            }
        )

    total_duration_ms = int((time.monotonic() - started) * 1000)
    if failed:
        status = "down"
    elif degraded_threshold_ms is not None and total_duration_ms > degraded_threshold_ms:
        status = "degraded"
    else:
        status = "up"
    return BrowserRunOutcome(
        status=status,
        step_results=step_results,
        error_message=error_message,
        assertion_error=assertion_error,
        status_code=status_code,
        total_duration_ms=total_duration_ms,
    )
