"""Self-metrics: ready gauge, fail-open setters, duplicate-import guard."""
import importlib

from prometheus_client import REGISTRY

from app.core import self_metrics
from app.core.config import settings


def test_set_ready_component_updates_gauge():
    self_metrics.set_ready_component("database", True)
    assert REGISTRY.get_sample_value(
        "pulsegrid_ready_component_up", {"component": "database"}
    ) == 1.0
    self_metrics.set_ready_component("redis", False)
    assert REGISTRY.get_sample_value(
        "pulsegrid_ready_component_up", {"component": "redis"}
    ) == 0.0


def test_double_module_import_does_not_raise():
    reloaded = importlib.reload(self_metrics)
    # Same instruments, recovered from the registry rather than re-created.
    reloaded.set_ready_component("database", True)
    assert REGISTRY.get_sample_value(
        "pulsegrid_ready_component_up", {"component": "database"}
    ) == 1.0


def test_setters_swallow_exceptions(monkeypatch):
    monkeypatch.setattr(self_metrics.ready_component_up, "labels", _boom)
    self_metrics.set_ready_component("database", True)  # must not raise
    monkeypatch.setattr(self_metrics.worker_due_monitors, "set", _boom)
    self_metrics.set_worker_due_monitors(3)
    monkeypatch.setattr(self_metrics.worker_cycle_duration_seconds, "observe", _boom)
    self_metrics.observe_worker_cycle_duration(1.0)
    monkeypatch.setattr(self_metrics.worker_cycle_failures_total, "inc", _boom)
    self_metrics.increment_worker_cycle_failures()
    monkeypatch.setattr(
        self_metrics.worker_last_cycle_timestamp_seconds, "set", _boom
    )
    self_metrics.set_worker_last_cycle_timestamp()


def _boom(*args, **kwargs):
    raise RuntimeError("prometheus exploded")


async def test_ready_call_updates_gauge_and_metrics_endpoint_exposes_it(
    client, monkeypatch
):
    monkeypatch.setattr(
        settings, "metrics_token", "test-metrics-scrape-token", raising=False
    )
    resp = await client.get("/api/ready")
    assert resp.status_code in (200, 503)
    # Database is up on SQLite; redis is a dead port in tests.
    assert (
        REGISTRY.get_sample_value(
            "pulsegrid_ready_component_up", {"component": "database"}
        )
        == 1.0
    )
    metrics = await client.get(
        "/api/metrics",
        headers={"Authorization": "Bearer test-metrics-scrape-token"},
    )
    assert metrics.status_code == 200
    assert "pulsegrid_ready_component_up" in metrics.text
    assert 'component="database"' in metrics.text


def test_worker_series_registered():
    names = set(REGISTRY._names_to_collectors)
    assert "pulsegrid_worker_cycle_duration_seconds" in names
    assert "pulsegrid_worker_last_cycle_timestamp_seconds" in names
    assert "pulsegrid_worker_due_monitors" in names
    assert "pulsegrid_worker_cycle_failures_total" in names
