"""Shared outbound-delivery retry helpers (V14.1).

Used by webhook delivery now and reusable by later V14 delivery paths
(alert notifications, status-subscriber webhooks). The helpers are pure and
deterministic (no randomness) so tests can assert exact schedules:

* ``compute_backoff_seconds(attempt, base=30, cap=3600)`` — exponential
  ``base * 2**(attempt-1)`` seconds, capped at ``cap``. The default base of
  30 s matches the worker cycle (``check_interval_seconds``), so the first
  retry lands on the next cycle.
* ``is_retryable(status_code)`` — transport errors (``None``), HTTP 429 and
  5xx are retryable; other 4xx are terminal; 2xx is success (not retryable).
"""


def compute_backoff_seconds(attempt: int, base: int = 30, cap: int = 3600) -> int:
    """Backoff in seconds after attempt *attempt* (1-based), capped."""
    exponent = max(int(attempt), 1) - 1
    return min(cap, base * (2**exponent))


def is_retryable(status_code: int | None) -> bool:
    """True when a failed delivery with this HTTP status may be retried."""
    if status_code is None:
        return True
    if status_code == 429 or 500 <= status_code < 600:
        return True
    return False
