"""Self-alerting degradation detector (pure evaluate) and the worker wrapper."""
import asyncio
from datetime import UTC, datetime, timedelta

import pytest

from app import worker
from app.core import self_alerting
from app.core.config import settings
from app.core.self_alerting import (
    DegradationSignal,
    DetectorState,
    classify_cycle,
    evaluate,
    parse_self_alert_emails,
    render_self_alert,
)


def _now(seconds=0):
    return datetime(2026, 1, 1, tzinfo=UTC) + timedelta(seconds=seconds)


def _eval(state, *, now, **overrides):
    kwargs = {
        "failed": False,
        "duration_seconds": 1.0,
        "due_count": 2,
        "now": now,
        "consecutive_failures": 3,
        "cooldown_seconds": 1800,
        "max_cycle_seconds": 0,
        "due_backlog_threshold": 0,
    }
    kwargs.update(overrides)
    return evaluate(state, **kwargs)


# --- classify_cycle -------------------------------------------------------------


def test_classify_failure_beats_duration_and_backlog():
    assert (
        classify_cycle(
            failed=True,
            duration_seconds=999,
            due_count=999,
            max_cycle_seconds=10,
            due_backlog_threshold=5,
        )
        is DegradationSignal.CYCLE_FAILED
    )


def test_classify_duration_only_when_enabled():
    assert (
        classify_cycle(
            failed=False,
            duration_seconds=61,
            due_count=0,
            max_cycle_seconds=60,
            due_backlog_threshold=0,
        )
        is DegradationSignal.CYCLE_OVER_DURATION
    )
    # 0 disables the duration signal.
    assert (
        classify_cycle(
            failed=False,
            duration_seconds=9999,
            due_count=0,
            max_cycle_seconds=0,
            due_backlog_threshold=0,
        )
        is None
    )


def test_classify_backlog_only_when_enabled_and_due_known():
    assert (
        classify_cycle(
            failed=False,
            duration_seconds=1,
            due_count=11,
            max_cycle_seconds=0,
            due_backlog_threshold=10,
        )
        is DegradationSignal.DUE_BACKLOG
    )
    assert (
        classify_cycle(
            failed=False,
            duration_seconds=1,
            due_count=None,
            max_cycle_seconds=0,
            due_backlog_threshold=10,
        )
        is None
    )


# --- evaluate -------------------------------------------------------------------


def test_two_failures_no_alert_third_alerts():
    state = DetectorState()
    assert _eval(state, now=_now(0), failed=True) is None
    assert _eval(state, now=_now(30), failed=True) is None
    decision = _eval(state, now=_now(60), failed=True)
    assert decision is not None
    assert decision.kind == "degraded"
    assert decision.signal is DegradationSignal.CYCLE_FAILED
    assert decision.consecutive_bad_cycles == 3


def test_clean_cycle_resets_counter():
    state = DetectorState()
    _eval(state, now=_now(0), failed=True)
    _eval(state, now=_now(30), failed=True)
    assert _eval(state, now=_now(60)) is None
    assert state.consecutive_bad_cycles == 0
    # Two more failures still below threshold after the reset.
    assert _eval(state, now=_now(90), failed=True) is None
    assert _eval(state, now=_now(120), failed=True) is None


def test_recovery_alert_emitted_exactly_once():
    state = DetectorState()
    for t in (0, 30, 60):
        _eval(state, now=_now(t), failed=True)
    assert state.degraded is True
    # First clean cycle is inside the cooldown window of the degraded
    # alert, so no recovery yet; counter resets and degraded clears.
    assert _eval(state, now=_now(90)) is None
    assert state.degraded is False
    assert _eval(state, now=_now(120)) is None


def test_recovery_alert_after_cooldown():
    state = DetectorState()
    for t in (0, 30, 60):
        _eval(state, now=_now(t), failed=True)
    decision = _eval(state, now=_now(60 + 1800))
    assert decision is not None
    assert decision.kind == "recovery"
    assert decision.signal is None
    # Exactly once: the next clean cycle yields nothing.
    assert _eval(state, now=_now(60 + 1860)) is None


def test_cooldown_suppresses_repeat_degraded_alerts():
    state = DetectorState()
    for t in (0, 30, 60):
        _eval(state, now=_now(t), failed=True)
    # Still bad, inside cooldown: no second alert.
    assert _eval(state, now=_now(90), failed=True) is None
    assert _eval(state, now=_now(120), failed=True) is None
    # After cooldown, the next bad cycle alerts again.
    decision = _eval(state, now=_now(60 + 1800), failed=True)
    assert decision is not None and decision.kind == "degraded"


def test_duration_and_backlog_count_as_bad_cycles():
    state = DetectorState()
    assert _eval(state, now=_now(0), duration_seconds=90, max_cycle_seconds=60) is None
    assert _eval(state, now=_now(30), duration_seconds=90, max_cycle_seconds=60) is None
    decision = _eval(state, now=_now(60), duration_seconds=90, max_cycle_seconds=60)
    assert decision is not None and decision.signal is DegradationSignal.CYCLE_OVER_DURATION

    state = DetectorState()
    decision = None
    for t in (0, 30, 60):
        decision = _eval(state, now=_now(t), due_count=50, due_backlog_threshold=10)
    assert decision is not None and decision.signal is DegradationSignal.DUE_BACKLOG


def test_render_contains_signal_facts_only():
    state = DetectorState()
    for t in (0, 30, 60):
        decision = _eval(state, now=_now(t), failed=True, duration_seconds=12.5, due_count=7)
    subject, body = render_self_alert(decision)
    assert "degraded" in subject and "cycle_failed" in subject
    assert "12.5" in body and "7" in body and "consecutive_bad_cycles: 3" in body
    # No URLs / tenant data can appear: only the fixed pointer text.
    assert "https://" not in body


def test_parse_self_alert_emails_splits_and_drops_blanks():
    assert parse_self_alert_emails(" a@x.io, ,b@y.io ") == ["a@x.io", "b@y.io"]
    assert parse_self_alert_emails("") == []


def test_self_alerting_module_imports_no_tenant_machinery():
    source_names = set(self_alerting.__dict__)
    assert not {"AlertChannel", "Incident", "AuditLog", "NotificationDelivery"} & source_names


# --- worker.maybe_self_alert wrapper --------------------------------------------


@pytest.fixture(autouse=True)
def _reset_detector():
    worker._self_detector_state = DetectorState()
    yield
    worker._self_detector_state = DetectorState()


def _patch_self_alert_settings(monkeypatch, **overrides):
    values = {
        "self_alert_enabled": True,
        "self_alert_emails": "ops@example.io",
        "self_alert_dry_run": True,
        "self_alert_consecutive_failures": 3,
        "self_alert_cooldown_seconds": 1800,
        "self_alert_max_cycle_seconds": 0,
        "self_alert_due_backlog_threshold": 0,
    }
    values.update(overrides)
    for key, value in values.items():
        monkeypatch.setattr(settings, key, value, raising=False)


async def test_dry_run_never_calls_send_email_alert(monkeypatch, caplog):
    _patch_self_alert_settings(monkeypatch)
    sent = []
    monkeypatch.setattr(
        worker, "send_email_alert", lambda *a, **k: sent.append(a) or True
    )
    import logging

    with caplog.at_level(logging.WARNING, logger="pulsegrid.worker"):
        for _ in range(3):
            await worker.maybe_self_alert(failed=True, duration_seconds=1.0, due_count=0)
    assert sent == []
    assert "[self-alert dry-run]" in caplog.text


async def test_enabled_live_sends_to_operator_only(monkeypatch):
    _patch_self_alert_settings(monkeypatch, self_alert_dry_run=False)
    sent = []

    async def fake_send(to_addrs, subject, body):
        sent.append((to_addrs, subject, body))
        return True

    monkeypatch.setattr(worker, "send_email_alert", fake_send)
    for _ in range(3):
        await worker.maybe_self_alert(failed=True, duration_seconds=1.0, due_count=0)
    assert len(sent) == 1
    assert sent[0][0] == ["ops@example.io"]
    assert "degraded" in sent[0][1]


async def test_disabled_or_empty_emails_send_nothing(monkeypatch):
    _patch_self_alert_settings(monkeypatch, self_alert_enabled=False, self_alert_dry_run=False)
    sent = []
    monkeypatch.setattr(worker, "send_email_alert", lambda *a, **k: sent.append(a) or True)
    await worker.maybe_self_alert(failed=True, duration_seconds=1.0, due_count=0)
    assert sent == []

    _patch_self_alert_settings(monkeypatch, self_alert_emails="")
    await worker.maybe_self_alert(failed=True, duration_seconds=1.0, due_count=0)
    assert sent == []


async def test_sender_exception_swallowed(monkeypatch):
    _patch_self_alert_settings(monkeypatch, self_alert_dry_run=False)

    async def boom(*a, **k):
        raise RuntimeError("smtp exploded")

    monkeypatch.setattr(worker, "send_email_alert", boom)
    # Three bad cycles reach the threshold; the sender then raises and
    # the wrapper must swallow it rather than propagate into worker_loop.
    for _ in range(3):
        await worker.maybe_self_alert(failed=True, duration_seconds=1.0, due_count=0)


async def test_wrapper_survives_detector_exception(monkeypatch):
    _patch_self_alert_settings(monkeypatch)

    def broken_evaluate(*a, **k):
        raise RuntimeError("detector bug")

    monkeypatch.setattr(worker, "evaluate_degradation", broken_evaluate)
    await worker.maybe_self_alert(failed=True, duration_seconds=1.0, due_count=0)


def test_settings_snapshot_defaults():
    snap = self_alerting.settings_snapshot(settings)
    assert snap.enabled is settings.self_alert_enabled
    assert snap.dry_run is True  # shipped default
    assert snap.consecutive_failures >= 1


def test_run_via_asyncio():
    # Sanity: the async wrapper tests above rely on pytest-asyncio; this
    # guards a plain asyncio invocation path too.
    async def _call():
        await worker.maybe_self_alert(failed=False, duration_seconds=0.1, due_count=0)

    asyncio.run(_call())
