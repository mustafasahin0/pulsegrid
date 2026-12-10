"""Issue #77: HTTP checks and workflow steps must not buffer unbounded
response bodies.

The worker sweep, the check-now endpoint, and the workflow run-now endpoint
all read monitor/workflow responses through the same bounded reader, which
enforces a hard byte cap (bytes past the cap are never buffered) plus an
overall read deadline — httpx's own timeout is per-operation and cannot stop
a slow-trickle body. These tests drive the real check/step runners against
in-memory streaming transports emulating oversized and slow-trickling
bodies, and assert the read terminates having pulled a bounded number of
bytes.
"""

import asyncio
import json
import time

import httpx

from app import worker
from app.models import Monitor, SyntheticWorkflow


class _BodyStream(httpx.AsyncByteStream):
    """Async response body yielding *total* bytes in *chunk_size* pieces,
    optionally pausing *delay* seconds between pieces.

    ``pulled`` records how many bytes were actually drawn from the stream
    and ``closed`` whether the response was closed, so tests can prove the
    reader stopped early instead of buffering everything.
    """

    def __init__(
        self,
        total: int,
        chunk_size: int = 65536,
        delay: float = 0.0,
        byte: bytes = b"x",
    ) -> None:
        self.total = total
        self.chunk_size = chunk_size
        self.delay = delay
        self.byte = byte
        self.pulled = 0
        self.closed = False
        self._sent = 0

    async def __aiter__(self):
        while self._sent < self.total:
            if self.delay:
                await asyncio.sleep(self.delay)
            data = self.byte * min(self.chunk_size, self.total - self._sent)
            self._sent += len(data)
            self.pulled += len(data)
            yield data

    async def aclose(self) -> None:
        self.closed = True


def _streaming_response(stream: _BodyStream, status_code: int = 200) -> httpx.Response:
    return httpx.Response(
        status_code, headers={"Content-Type": "text/plain"}, stream=stream
    )


def _monitor(url: str = "http://example.test/body", **overrides) -> Monitor:
    base = {
        "name": "body cap",
        "url": url,
        "method": "GET",
        "expected_status": 200,
        "keyword": None,
        "monitor_type": "http",
        "timeout_ms": 10000,
    }
    base.update(overrides)
    return Monitor(**base)


def _workflow(steps, workflow_id: int = 1) -> SyntheticWorkflow:
    return SyntheticWorkflow(
        id=workflow_id,
        org_id=1,
        name="cap flow",
        interval_seconds=300,
        steps_json=json.dumps(steps),
        is_active=True,
    )


async def _check(monitor: Monitor, stream: _BodyStream):
    """Run the real HTTP check against a streaming transport; returns
    (result, elapsed_seconds)."""

    def handler(request: httpx.Request) -> httpx.Response:
        return _streaming_response(stream)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        started = time.perf_counter()
        result = await worker._http_check(client, monitor)
        return result, time.perf_counter() - started


# --- Monitor checks ------------------------------------------------------------


async def test_http_check_oversized_body_fails_with_bounded_read():
    # 8 MiB body against the 1 MiB cap: the check must fail with a clear
    # cap error without buffering — or even pulling — more than the cap
    # plus a chunk of slack.
    stream = _BodyStream(total=8 * 1024 * 1024)
    result, elapsed = await _check(_monitor(), stream)
    assert result.status == "down"
    error = result.error_message or ""
    assert "cap" in error
    assert str(worker.MAX_HTTP_BODY_BYTES) in error
    assert stream.closed, "response must be closed to release the connection"
    assert stream.pulled <= worker.MAX_HTTP_BODY_BYTES + 2 * 65536
    assert elapsed < 5


async def test_http_check_body_exactly_at_cap_is_read_in_full():
    # The cap is inclusive: a body of exactly MAX_HTTP_BODY_BYTES bytes is
    # read in full and evaluated normally.
    cap = worker.MAX_HTTP_BODY_BYTES
    stream = _BodyStream(total=cap, chunk_size=4096, byte=b"k")
    result, _ = await _check(_monitor(keyword="k"), stream)
    assert result.status == "up", result.error_message
    assert stream.pulled == cap
    assert stream.closed


async def test_http_check_slow_trickle_stops_at_read_deadline():
    # 40 KiB trickling in over ~2 s. Every piece arrives well within httpx's
    # per-operation timeout, so only an overall read deadline can stop it.
    stream = _BodyStream(total=40 * 1024, chunk_size=1024, delay=0.05)
    result, elapsed = await _check(_monitor(timeout_ms=500), stream)
    assert result.status == "down"
    assert "deadline" in (result.error_message or "")
    assert elapsed < 1.5  # stopped at the 0.5 s deadline, not after the trickle
    assert stream.closed


async def test_http_check_small_body_evaluation_unchanged():
    # Guard: canned (content-set) responses keep working through the
    # streaming path — keyword and JSON-path assertions evaluate as before.
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"healthy": True}, "msg": "ok"})

    monitor = _monitor(keyword="ok", json_path_assertion="data.healthy=true")
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        result = await worker._http_check(client, monitor)
    assert result.status == "up", result.error_message
    assert result.assertion_error is None


# --- Workflow steps -------------------------------------------------------------


async def test_workflow_step_oversized_body_fails_with_bounded_read():
    stream = _BodyStream(total=8 * 1024 * 1024)

    def handler(request: httpx.Request) -> httpx.Response:
        return _streaming_response(stream)

    workflow = _workflow(
        [
            {
                "name": "probe",
                "method": "GET",
                "url": "http://example.test/body",
                "expected_status": 200,
            }
        ]
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        started = time.perf_counter()
        run = await worker.run_synthetic_workflow(client, workflow)
        elapsed = time.perf_counter() - started
    assert run.status == "down"
    step = json.loads(run.step_results_json)[0]
    assert step["status"] == "fail"
    error = step["error"] or ""
    assert "cap" in error
    assert str(worker.MAX_HTTP_BODY_BYTES) in error
    assert step["status_code"] == 200  # recorded before the body read failed
    assert stream.closed
    assert stream.pulled <= worker.MAX_HTTP_BODY_BYTES + 2 * 65536
    assert elapsed < 5


async def test_workflow_step_slow_trickle_stops_at_read_deadline(monkeypatch):
    # Shortened step timeout so the deadline fires inside the test runtime;
    # the trickle itself (40 KiB over ~2 s) would otherwise complete.
    monkeypatch.setattr(worker, "WORKFLOW_STEP_TIMEOUT_S", 0.5)
    stream = _BodyStream(total=40 * 1024, chunk_size=1024, delay=0.05)

    def handler(request: httpx.Request) -> httpx.Response:
        return _streaming_response(stream)

    workflow = _workflow(
        [
            {
                "name": "probe",
                "method": "GET",
                "url": "http://example.test/body",
                "expected_status": 200,
            }
        ]
    )
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        started = time.perf_counter()
        run = await worker.run_synthetic_workflow(client, workflow)
        elapsed = time.perf_counter() - started
    assert run.status == "down"
    step = json.loads(run.step_results_json)[0]
    assert step["status"] == "fail"
    assert "deadline" in (step["error"] or "")
    assert elapsed < 1.5
    assert stream.closed
