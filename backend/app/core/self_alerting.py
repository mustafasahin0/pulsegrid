"""Process-local degradation detector for the worker itself.

PulseGrid monitors other systems but used to be blind to its own
degradation: a worker failing every ``run_cycle`` looked identical to a
healthy one. This module detects *sustained* degradation — consecutive
bad cycles (exceptions, over-long cycles, or a due-monitor backlog) —
and produces alert decisions the worker delivers, operator-only, via the
existing ``send_email_alert`` SMTP boundary.

Design constraints (see ``.claude/plans/self-observability.md`` §4.4):

- **Pure and testable.** ``evaluate()`` takes an explicit ``now`` and a
  settings snapshot; it does no I/O and imports no models, alert
  channels, incidents, or audit stores. Delivery lives in
  ``app.worker.maybe_self_alert``.
- **State is process-local.** A restart clears it; detection
  re-accumulates within ``SELF_ALERT_CONSECUTIVE_FAILURES`` cycles.
- **Debounced and cooldown-gated.** A degraded alert fires only after
  enough consecutive bad cycles *and* at least
  ``SELF_ALERT_COOLDOWN_SECONDS`` since the last alert; a recovery
  alert fires once, on the first clean cycle after a degraded episode,
  also cooldown-gated.
- **Fail open.** Thresholds of ``0`` disable that signal; the wrapper
  never propagates an exception into ``worker_loop``.
- **Payloads contain only signal facts** — signal name, consecutive
  count, cycle duration, due count, timestamps. Never exception text
  (tracebacks can quote URLs), never monitor URLs, headers, or org
  names.
"""
import logging
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from typing import Any

logger = logging.getLogger("pulsegrid.self_alerting")


class DegradationSignal(StrEnum):
    CYCLE_FAILED = "cycle_failed"
    CYCLE_OVER_DURATION = "cycle_over_duration"
    DUE_BACKLOG = "due_backlog"


@dataclass
class DetectorState:
    """In-memory detector state, held as a module-level instance in the worker."""

    consecutive_bad_cycles: int = 0
    degraded: bool = False
    last_alert_at: datetime | None = None
    last_signal: DegradationSignal | None = None
    last_duration_seconds: float | None = None
    last_due_count: int | None = None


@dataclass
class AlertDecision:
    """An alert that should be delivered: degraded or recovery."""

    kind: str  # "degraded" | "recovery"
    signal: DegradationSignal | None
    consecutive_bad_cycles: int
    duration_seconds: float | None
    due_count: int | None
    now: datetime


def classify_cycle(
    *,
    failed: bool,
    duration_seconds: float,
    due_count: int | None,
    max_cycle_seconds: int,
    due_backlog_threshold: int,
) -> DegradationSignal | None:
    """Return the degradation signal for one cycle, or ``None`` if clean.

    Precedence: failure > duration > backlog. A threshold of ``0``
    disables that signal (the shipped defaults). A ``due_count`` of
    ``None`` (cycle failed before returning a count) never triggers the
    backlog signal.
    """
    if failed:
        return DegradationSignal.CYCLE_FAILED
    if max_cycle_seconds and duration_seconds > max_cycle_seconds:
        return DegradationSignal.CYCLE_OVER_DURATION
    if (
        due_backlog_threshold
        and due_count is not None
        and due_count > due_backlog_threshold
    ):
        return DegradationSignal.DUE_BACKLOG
    return None


def evaluate(
    state: DetectorState,
    *,
    failed: bool,
    duration_seconds: float,
    due_count: int | None,
    now: datetime,
    consecutive_failures: int,
    cooldown_seconds: int,
    max_cycle_seconds: int,
    due_backlog_threshold: int,
) -> AlertDecision | None:
    """Fold one cycle outcome into *state*; return an alert decision or None.

    A bad cycle increments ``consecutive_bad_cycles`` and, once the
    threshold is reached and the cooldown has elapsed, yields a
    ``degraded`` decision. A clean cycle resets the counter; the first
    clean cycle after a degraded episode yields one ``recovery``
    decision (cooldown-gated against the degraded alert it pairs with).
    """
    signal = classify_cycle(
        failed=failed,
        duration_seconds=duration_seconds,
        due_count=due_count,
        max_cycle_seconds=max_cycle_seconds,
        due_backlog_threshold=due_backlog_threshold,
    )
    state.last_signal = signal
    state.last_duration_seconds = duration_seconds
    state.last_due_count = due_count

    if signal is not None:
        state.consecutive_bad_cycles += 1
        if state.consecutive_bad_cycles >= consecutive_failures:
            if _cooldown_elapsed(state, now, cooldown_seconds):
                state.degraded = True
                state.last_alert_at = now
                return AlertDecision(
                    kind="degraded",
                    signal=signal,
                    consecutive_bad_cycles=state.consecutive_bad_cycles,
                    duration_seconds=duration_seconds,
                    due_count=due_count,
                    now=now,
                )
        return None

    # Clean cycle.
    was_degraded = state.degraded
    state.consecutive_bad_cycles = 0
    state.degraded = False
    if was_degraded and _cooldown_elapsed(state, now, cooldown_seconds):
        state.last_alert_at = now
        return AlertDecision(
            kind="recovery",
            signal=None,
            consecutive_bad_cycles=0,
            duration_seconds=duration_seconds,
            due_count=due_count,
            now=now,
        )
    return None


def _cooldown_elapsed(
    state: DetectorState, now: datetime, cooldown_seconds: int
) -> bool:
    if state.last_alert_at is None:
        return True
    return (now - state.last_alert_at).total_seconds() >= cooldown_seconds


def parse_self_alert_emails(raw: str) -> list[str]:
    """Split the comma-separated ``SELF_ALERT_EMAILS`` value, dropping blanks."""
    return [part.strip() for part in raw.split(",") if part.strip()]


def render_self_alert(decision: AlertDecision) -> tuple[str, str]:
    """Build the ``(subject, body)`` for *decision* — signal facts only."""
    if decision.kind == "recovery":
        subject = "[PulseGrid self-alert] worker recovered"
    else:
        signal = decision.signal.value if decision.signal else "unknown"
        subject = (
            f"[PulseGrid self-alert] worker degraded ({signal}, "
            f"{decision.consecutive_bad_cycles} consecutive bad cycles)"
        )
    lines = [
        f"kind: {decision.kind}",
        f"signal: {decision.signal.value if decision.signal else 'none'}",
        f"consecutive_bad_cycles: {decision.consecutive_bad_cycles}",
        f"last_cycle_duration_seconds: {decision.duration_seconds}",
        f"last_due_count: {decision.due_count}",
        f"detected_at: {decision.now.isoformat()}",
        "",
        "PulseGrid's own worker is degrading. This is a self-alert to "
        "operators only: no tenant alert channel, webhook, incident, or "
        "audit row was created. Investigate via /api/ready and "
        "/api/metrics (pulsegrid_ready_component_up, "
        "pulsegrid_worker_cycle_duration_seconds).",
    ]
    return subject, "\n".join(lines)


@dataclass
class SelfAlertSettings:
    """Snapshot of the SELF_ALERT_* settings, decoupled from ``Settings``."""

    enabled: bool = False
    emails: str = ""
    dry_run: bool = True
    consecutive_failures: int = 3
    cooldown_seconds: int = 1800
    max_cycle_seconds: int = 0
    due_backlog_threshold: int = 0


def settings_snapshot(settings: Any) -> SelfAlertSettings:  # noqa: ANN401
    """Project the app ``Settings`` onto a ``SelfAlertSettings`` snapshot."""
    return SelfAlertSettings(
        enabled=bool(getattr(settings, "self_alert_enabled", False)),
        emails=str(getattr(settings, "self_alert_emails", "") or ""),
        dry_run=bool(getattr(settings, "self_alert_dry_run", True)),
        consecutive_failures=int(
            getattr(settings, "self_alert_consecutive_failures", 3)
        ),
        cooldown_seconds=int(getattr(settings, "self_alert_cooldown_seconds", 1800)),
        max_cycle_seconds=int(getattr(settings, "self_alert_max_cycle_seconds", 0)),
        due_backlog_threshold=int(
            getattr(settings, "self_alert_due_backlog_threshold", 0)
        ),
    )
