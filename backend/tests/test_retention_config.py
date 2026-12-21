"""Config validation for the RETENTION_* global defaults (feature/data-retention).

The same bounds are enforced in the PATCH schema and defensively in
``app.core.retention.resolve_effective_days``; these tests pin the config
layer, which is what operators set via environment.
"""
import pytest
from pydantic import ValidationError

from app.core.config import Settings


def _settings(monkeypatch, **kwargs):
    # Isolate from the suite-wide env (conftest sets SECRET_KEY /
    # SEED_DEMO_DATA) and from any local .env file.
    for var in ("SECRET_KEY", "SEED_DEMO_DATA", "DATABASE_URL", "ENVIRONMENT"):
        monkeypatch.delenv(var, raising=False)
    kwargs.setdefault("_env_file", None)
    kwargs.setdefault("environment", "development")
    return Settings(**kwargs)


def test_retention_defaults(monkeypatch):
    s = _settings(monkeypatch)
    assert s.retention_enabled is True
    assert s.retention_dry_run is False
    assert s.retention_interval_seconds == 3600
    assert s.retention_batch_size == 500
    assert s.retention_max_rows_per_org_per_run == 2000
    assert s.retention_check_results_days == 90
    assert s.retention_audit_logs_days == 365
    assert s.retention_report_runs_days == 180
    assert s.retention_remediation_runs_days == 180
    assert s.retention_monitor_revisions_days == 90


def test_window_below_min_rejected(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(monkeypatch, retention_check_results_days=29)


def test_window_above_max_rejected(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(monkeypatch, retention_audit_logs_days=1826)


def test_monitor_revisions_min_is_seven(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(monkeypatch, retention_monitor_revisions_days=6)
    assert _settings(monkeypatch, retention_monitor_revisions_days=7).retention_monitor_revisions_days == 7


def test_interval_bounds(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(monkeypatch, retention_interval_seconds=299)
    with pytest.raises(ValidationError):
        _settings(monkeypatch, retention_interval_seconds=86401)


def test_batch_size_bounds(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(monkeypatch, retention_batch_size=0)
    with pytest.raises(ValidationError):
        _settings(monkeypatch, retention_batch_size=5001)


def test_max_rows_must_cover_batch(monkeypatch):
    with pytest.raises(ValidationError):
        _settings(monkeypatch, retention_batch_size=500, retention_max_rows_per_org_per_run=499)
    with pytest.raises(ValidationError):
        _settings(monkeypatch, retention_max_rows_per_org_per_run=100001)
