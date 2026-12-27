"""Playwright adapter for the browser service — the only module that
imports Playwright.

``run_browser_steps`` owns the browser/context/page lifecycle (closed
in a ``finally``, even on crash) and installs the run-time SSRF route
interception before any navigation. The step engine itself lives in
``runner.py`` against the duck-typed page protocol implemented here by
:class:`_PlaywrightPage` / :class:`_PlaywrightLocator`.
"""

from __future__ import annotations

import asyncio
import logging
import time
from typing import Any
from urllib.parse import urlparse

from app.browser_service.runner import (
    MAX_SCREENSHOT_BYTES,
    BrowserRunOutcome,
    run_steps,
)
from app.core.ssrf import validate_http_url

logger = logging.getLogger(__name__)


class _PlaywrightLocator:
    def __init__(self, locator: Any) -> None:
        self._locator = locator

    async def text_content(self, timeout: int = 10000) -> str | None:
        return await self._locator.text_content(timeout=timeout)

    async def is_visible(self) -> bool:
        return await self._locator.is_visible()


class _PlaywrightPage:
    """Duck-typed wrapper around a Playwright ``Page``."""

    def __init__(self, page: Any) -> None:
        self._page = page
        self.ssrf_blocked = False

    async def goto(self, url: str, timeout: int = 10000) -> Any:
        return await self._page.goto(url, timeout=timeout)

    async def click(self, selector: str, timeout: int = 10000) -> None:
        await self._page.click(selector, timeout=timeout)

    async def fill(self, selector: str, value: str, timeout: int = 10000) -> None:
        await self._page.fill(selector, value, timeout=timeout)

    async def wait_for_selector(self, selector: str, timeout: int = 10000) -> Any:
        return await self._page.wait_for_selector(selector, timeout=timeout)

    async def wait_for_timeout(self, ms: int) -> None:
        await self._page.wait_for_timeout(ms)

    def locator(self, selector: str) -> _PlaywrightLocator:
        return _PlaywrightLocator(self._page.locator(selector))

    async def screenshot(self) -> bytes:
        return await self._page.screenshot()


async def _install_ssrf_interception(page: _PlaywrightPage) -> None:
    """Validate every request Chromium makes (initial navigation,
    redirects, subresources, XHR/fetch) through the shared SSRF guard.

    Non-HTTP(S) schemes (``file:``, ``data:``, ``blob:``, ``chrome:``,
    ...) are aborted outright; HTTP(S) URLs are checked off the event
    loop with ``validate_http_url``. Blocked requests set
    ``page.ssrf_blocked`` so the runner aborts the run ``down``.
    """

    async def _handler(route: Any) -> None:
        request_url = route.request.url
        if urlparse(request_url).scheme not in ("http", "https"):
            page.ssrf_blocked = True
            await route.abort("blockedbyclient")
            return
        try:
            await asyncio.to_thread(validate_http_url, request_url)
        except ValueError:
            page.ssrf_blocked = True
            await route.abort("blockedbyclient")
            return
        await route.continue_()

    await page._page.route("**/*", _handler)


async def run_browser_steps(
    *,
    monitor_id: int,
    steps: list[dict[str, Any]],
    timeout_ms: int,
    degraded_threshold_ms: int | None = None,
) -> tuple[BrowserRunOutcome, bytes | None]:
    """Run *steps* in a fresh headless Chromium context.

    Returns ``(outcome, screenshot)``; ``screenshot`` is only captured
    when the outcome is ``down`` and is dropped (with a monitor-id-only
    log line) when it exceeds the 2 MiB cap. Playwright is imported
    lazily so backend tests that monkeypatch this function run without
    Playwright installed.
    """
    from playwright.async_api import async_playwright

    deadline = time.monotonic() + timeout_ms / 1000.0
    playwright = await async_playwright().start()
    browser = None
    context = None
    try:
        browser = await playwright.chromium.launch(
            headless=True,
            args=["--no-sandbox", "--disable-dev-shm-usage"],
        )
        context = await browser.new_context(
            viewport={"width": 1280, "height": 800},
            ignore_https_errors=False,
        )
        raw_page = await context.new_page()
        page = _PlaywrightPage(raw_page)
        await _install_ssrf_interception(page)
        outcome = await run_steps(
            page,
            steps,
            deadline,
            degraded_threshold_ms=degraded_threshold_ms,
        )
        screenshot: bytes | None = None
        if outcome.status == "down":
            try:
                # Bound the capture: it runs after the overall deadline,
                # so an unbounded call would hold the concurrency
                # semaphore (and the worker's timeout budget) open.
                captured = await asyncio.wait_for(page.screenshot(), timeout=5.0)
            except Exception:  # noqa: BLE001 — screenshot is best-effort
                logger.warning(
                    "browser: screenshot capture failed for monitor %s",
                    monitor_id,
                )
            else:
                if len(captured) <= MAX_SCREENSHOT_BYTES:
                    screenshot = captured
                else:
                    logger.warning(
                        "browser: screenshot for monitor %s exceeds %d bytes; "
                        "dropping",
                        monitor_id,
                        MAX_SCREENSHOT_BYTES,
                    )
        return outcome, screenshot
    finally:
        if context is not None:
            await context.close()
        if browser is not None:
            await browser.close()
        await playwright.stop()
