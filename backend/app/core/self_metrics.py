"""PulseGrid self-metrics: Prometheus series about PulseGrid itself.

Exposed through the existing token-gated ``/api/metrics`` endpoint
(``app.main.metrics``), which reads the default ``REGISTRY`` — no
registry juggling here.

Backend and worker are separate processes, each with its own registry.
The ``pulsegrid_ready_component_up`` gauge is updated by every
``/api/ready`` call and is the immediately scrapeable signal (alert on
``pulsegrid_ready_component_up{component="redis"} == 0``). The worker
series are defined and updated by ``worker_loop`` but are not yet
scrapeable: the worker has no HTTP server. They become visible only
when a worker ``/metrics`` surface or a shared registry file lands —
deferred, not added here.

Every setter is a total function: failures are swallowed so metrics can
never take down a readiness response or a worker cycle (the
``app.core.ratelimit`` fail-open posture).
"""
import logging
import time
from typing import Any

from prometheus_client import Counter, Gauge, Histogram

logger = logging.getLogger("pulsegrid.metrics")


# --- Instrument creation -------------------------------------------------------
# prometheus_client keys the registry by metric name and raises
# ValueError on duplicate registration; the helpers below recover the
# already-registered collector on re-import (tests import the app
# repeatedly) instead of crashing.


def _existing_collector(name: str) -> Any:  # noqa: ANN401
    from prometheus_client import REGISTRY

    return REGISTRY._names_to_collectors.get(name)


def _gauge(name: str, description: str, **kwargs: Any) -> Gauge:  # noqa: ANN401
    try:
        return Gauge(name, description, **kwargs)
    except ValueError:
        existing = _existing_collector(name)
        if existing is not None:
            return existing  # type: ignore[return-value]
        raise


def _histogram(name: str, description: str, **kwargs: Any) -> Histogram:  # noqa: ANN401
    try:
        return Histogram(name, description, **kwargs)
    except ValueError:
        existing = _existing_collector(name)
        if existing is not None:
            return existing  # type: ignore[return-value]
        raise


def _counter(name: str, description: str, **kwargs: Any) -> Counter:  # noqa: ANN401
    try:
        return Counter(name, description, **kwargs)
    except ValueError:
        existing = _existing_collector(name)
        if existing is not None:
            return existing  # type: ignore[return-value]
        raise


ready_component_up = _gauge(
    "pulsegrid_ready_component_up",
    "Whether a /api/ready component check passed on the most recent probe.",
    labelnames=("component",),
)

worker_last_cycle_timestamp_seconds = _gauge(
    "pulsegrid_worker_last_cycle_timestamp_seconds",
    "Unix timestamp of the most recent completed worker cycle attempt.",
)

worker_cycle_duration_seconds = _histogram(
    "pulsegrid_worker_cycle_duration_seconds",
    "Duration of a single worker run_cycle invocation, in seconds.",
    buckets=(1, 5, 10, 30, 60, 120, 300),
)

worker_due_monitors = _gauge(
    "pulsegrid_worker_due_monitors",
    "Number of due monitors checked in the most recent worker cycle.",
)

worker_cycle_failures_total = _counter(
    "pulsegrid_worker_cycle_failures_total",
    "Total worker cycles that raised an unhandled exception.",
)


# --- Total (never-raising) setters ---------------------------------------------


def set_ready_component(component: str, up: bool) -> None:
    """Record the latest ``/api/ready`` result for *component*."""
    try:
        ready_component_up.labels(component=component).set(1 if up else 0)
    except Exception:  # noqa: BLE001 — metrics must never fail a probe
        pass


def set_worker_last_cycle_timestamp() -> None:
    """Record that a worker cycle attempt completed just now."""
    try:
        worker_last_cycle_timestamp_seconds.set(time.time())
    except Exception:  # noqa: BLE001
        pass


def observe_worker_cycle_duration(duration_seconds: float) -> None:
    """Observe one worker cycle's duration."""
    try:
        worker_cycle_duration_seconds.observe(duration_seconds)
    except Exception:  # noqa: BLE001
        pass


def set_worker_due_monitors(due_count: int) -> None:
    """Record the due-monitor count of the most recent cycle."""
    try:
        worker_due_monitors.set(due_count)
    except Exception:  # noqa: BLE001
        pass


def increment_worker_cycle_failures() -> None:
    """Count one unhandled worker-cycle failure."""
    try:
        worker_cycle_failures_total.inc()
    except Exception:  # noqa: BLE001
        pass
