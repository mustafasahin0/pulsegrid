"""Recurring maintenance-window expansion (V13.1).

Pure functions, unit-testable without a database. The template row is
occurrence #1; :func:`expand_occurrences` computes the *later* occurrences
of a recurrence rule so the worker (and the API preview endpoint) can
materialize or show them. Occurrence rows are ordinary
``maintenance_windows`` rows, so the existing suppression query keeps
working without changes.

Rules:

* ``daily`` — every ``interval`` days, preserving time-of-day.
* ``weekly`` — every ``interval`` weeks; within a stride week the selected
  weekdays fire in chronological order (Mon-first) at the template's time.
* ``monthly`` — the same day-of-month every ``interval`` months, clamped to
  the last valid day of the month (Jan 31 + 1 month = Feb 28/29).

Every occurrence keeps the template's duration. Expansion stops at
``until`` (default now + 90 days) or ``recurrence_until`` (inclusive) and
is capped at ``limit`` (default 100) occurrences *after* the optional
``after`` anchor — which bounds the returned window rather than the
series' lifetime occurrences (Issue #160). Invalid rules never raise —
they expand to ``[]``.

V13.3 adds the RFC 5545 renderer for the public maintenance ICS feed:
:func:`to_ics` turns :class:`IcsEvent` rows into a ``text/calendar``
document (CRLF line endings, UTC timestamps, escaped text, 75-octet
line folding) so it stays unit-testable without a database.
"""

import calendar
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

#: Valid weekday tokens for weekly rules, in chronological (Mon-first) order.
WEEKDAYS: tuple[str, ...] = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")

_WEEKDAY_ORDER = {name: i for i, name in enumerate(WEEKDAYS)}

#: Recurrence rules that actually repeat (``none`` does not).
RECURRING_RECURRENCES = ("daily", "weekly", "monthly")

#: Default expansion horizon when the caller does not pass ``until``.
DEFAULT_HORIZON = timedelta(days=90)

#: Default cap on the number of returned occurrences.
DEFAULT_LIMIT = 100


def as_utc(value: datetime) -> datetime:
    """Treat naive timestamps as UTC (SQLite returns naive UTC)."""
    return value if value.tzinfo is not None else value.replace(tzinfo=UTC)


def normalize_weekdays(raw: str | Iterable[str] | None) -> tuple[str, ...]:
    """Parse a weekday CSV (or sequence) into a normalized tuple.

    Lowercased, deduped, invalid/blank tokens dropped, sorted Mon-first.
    Returns an empty tuple when nothing valid remains — callers decide
    whether that is an error (the API rejects weekly windows without days;
    the expansion just returns ``[]``).
    """
    if raw is None:
        return ()
    if isinstance(raw, str):
        tokens: Iterable[str] = raw.split(",")
    else:
        tokens = raw
    seen: set[str] = set()
    for token in tokens:
        cleaned = token.strip().lower()
        if cleaned in _WEEKDAY_ORDER:
            seen.add(cleaned)
    return tuple(sorted(seen, key=_WEEKDAY_ORDER.__getitem__))


def normalize_days_csv(raw: str | Iterable[str] | None) -> str | None:
    """The stored-CSV form of :func:`normalize_weekdays` (None when empty)."""
    days = normalize_weekdays(raw)
    return ",".join(days) if days else None


def _month_add(start: datetime, months: int) -> datetime:
    """``start`` advanced by ``months`` months, day clamped to month length.

    Time-of-day is preserved; a day that does not exist in the target month
    clamps to its last day (Jan 31 + 1 month = Feb 28, or Feb 29 in leap
    years).
    """
    total = start.year * 12 + (start.month - 1) + months
    year, month = divmod(total, 12)
    month += 1
    day = min(start.day, calendar.monthrange(year, month)[1])
    return start.replace(year=year, month=month, day=day)


def expand_occurrences(
    starts_at: datetime,
    ends_at: datetime,
    recurrence: str,
    interval: int = 1,
    days: str | Iterable[str] | None = None,
    recurrence_until: datetime | None = None,
    until: datetime | None = None,
    limit: int = DEFAULT_LIMIT,
    after: datetime | None = None,
) -> list[tuple[datetime, datetime]]:
    """Later occurrences of a maintenance rule as ``(start, end)`` pairs.

    The template row itself (``starts_at``) is occurrence #1 and is *not*
    returned; every returned start is strictly after ``starts_at`` and
    ``<= min(until, recurrence_until)``. Each occurrence preserves the
    template's duration. ``after`` (optional) raises that lower bound:
    occurrences starting at or before ``after`` are skipped entirely — not
    emitted and not counted against ``limit`` — so ``limit`` bounds the
    returned window rather than the series' lifetime occurrences (callers
    working an old series should anchor near their horizon instead of
    leaving the cap anchored at ``starts_at``). Invalid rules (unknown
    recurrence, ``interval`` < 1, weekly without valid weekdays,
    ``ends_at <= starts_at``, ``limit`` < 1) return ``[]`` instead of
    raising.
    """
    if recurrence not in RECURRING_RECURRENCES:
        return []
    if interval < 1 or limit < 1:
        return []
    starts_at = as_utc(starts_at)
    ends_at = as_utc(ends_at)
    duration = ends_at - starts_at
    if duration <= timedelta(0):
        return []

    now = datetime.now(UTC)
    cutoff = as_utc(until if until is not None else now + DEFAULT_HORIZON)
    if recurrence_until is not None:
        cutoff = min(cutoff, as_utc(recurrence_until))
    anchor = as_utc(after) if after is not None else None

    occurrences: list[tuple[datetime, datetime]] = []

    def emit(candidate: datetime) -> bool:
        """Record one occurrence; False means the caller should stop."""
        if candidate <= starts_at:
            return True  # skip the template's own start, keep scanning
        if anchor is not None and candidate <= anchor:
            # Below the anchor: not emitted and not counted against the
            # limit, so the cap bounds the post-anchor window (Issue #160).
            return True
        if candidate > cutoff or len(occurrences) >= limit:
            return False
        occurrences.append((candidate, candidate + duration))
        return len(occurrences) < limit

    if recurrence == "daily":
        step = timedelta(days=interval)
        candidate = starts_at
        while True:
            candidate += step
            if not emit(candidate):
                break

    elif recurrence == "weekly":
        selected = normalize_weekdays(days)
        if not selected:
            return []
        # Anchor on the Monday of the template's week so each stride week
        # emits its selected weekdays in chronological order.
        week_start = starts_at - timedelta(days=starts_at.weekday())
        offsets = [_WEEKDAY_ORDER[name] for name in selected]
        week = 0
        while True:
            base = week_start + timedelta(weeks=interval * week)
            for offset in offsets:
                if not emit(base + timedelta(days=offset)):
                    return occurrences
            # Stop once even the earliest candidate of the next stride week
            # would pass the cutoff (candidates only grow from here).
            if base + timedelta(weeks=interval) > cutoff:
                break
            week += 1

    else:  # monthly
        step = 0
        while True:
            step += interval
            if not emit(_month_add(starts_at, step)):
                break

    return occurrences


def next_occurrence_at(
    starts_at: datetime,
    ends_at: datetime,
    recurrence: str,
    interval: int = 1,
    days: str | Iterable[str] | None = None,
    recurrence_until: datetime | None = None,
    now: datetime | None = None,
) -> datetime | None:
    """The next time this series actually runs at or after ``now``.

    The template's own ``starts_at`` counts when it is still in the
    future; otherwise the first expanded occurrence after ``now``. None
    for non-recurring rules or when the rule has no future occurrence.
    """
    if recurrence not in RECURRING_RECURRENCES:
        return None
    now = as_utc(now if now is not None else datetime.now(UTC))
    starts_at = as_utc(starts_at)
    if starts_at > now:
        return starts_at
    # Look far enough ahead for the sparsest rule (monthly, interval 12)
    # and cap the scan at a generous bound covering every occurrence
    # between starts_at and the horizon (daily interval 1 is the densest).
    horizon = now + timedelta(days=400)
    span_days = max((horizon - starts_at).days, 0)
    occurrences = expand_occurrences(
        starts_at,
        ends_at,
        recurrence,
        interval,
        days,
        recurrence_until,
        until=horizon,
        limit=span_days + 10,
    )
    for start, _end in occurrences:
        if start > now:
            return start
    return None


# --- RFC 5545 rendering for the public ICS feed (V13.3) --------------------------


@dataclass(frozen=True)
class IcsEvent:
    """One VEVENT in a public calendar feed.

    ``uid`` must be stable across calls for the same window (calendar
    clients de-duplicate on it); the API builds it from
    ``org_id``/``window_id``/start time. ``all_day`` (V15.4) renders
    DATE-valued DTSTART/DTEND (the UTC calendar dates of
    ``dtstart``/``dtend``) for per-day events; the default timed
    rendering is the original V13.3 maintenance-feed behavior.
    """

    uid: str
    dtstart: datetime
    dtend: datetime
    summary: str
    description: str = ""
    all_day: bool = False


def ics_escape(text: str) -> str:
    """Escape RFC 5545 TEXT values: backslash, semicolon, comma, newlines."""
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def _ics_dt(value: datetime) -> str:
    """UTC timestamp in ICS date-time form (``YYYYMMDDTHHMMSSZ``)."""
    return as_utc(value).strftime("%Y%m%dT%H%M%SZ")


#: RFC 5545 line-length limit in octets (continuation lines lose one byte
#: to the leading space).
_MAX_LINE_OCTETS = 75


def _fold(line: str) -> list[str]:
    """Split ``line`` into RFC 5545 folded lines (<= 75 octets each).

    Continuation lines are prefixed with a single space by the caller's
    join. Splits never break a multi-byte UTF-8 character.
    """
    if len(line.encode("utf-8")) <= _MAX_LINE_OCTETS:
        return [line]
    parts: list[str] = []
    current = ""
    current_octets = 0
    limit = _MAX_LINE_OCTETS
    for char in line:
        char_octets = len(char.encode("utf-8"))
        if current_octets + char_octets > limit:
            parts.append(current)
            current = char
            current_octets = char_octets
            limit = _MAX_LINE_OCTETS - 1  # continuation starts with a space
        else:
            current += char
            current_octets += char_octets
    if current:
        parts.append(current)
    return parts


def _ics_date(value: datetime) -> str:
    """UTC date in ICS DATE form (``YYYYMMDD``) for all-day events."""
    return as_utc(value).strftime("%Y%m%d")


def to_ics(
    events: Iterable[IcsEvent],
    org_name: str,
    *,
    dtstamp: datetime | None = None,
    calname: str | None = None,
) -> str:
    """Render a complete ``text/calendar`` document (CRLF line endings).

    One ``VEVENT`` per event with ``STATUS:CONFIRMED``; the calendar
    carries a stable ``PRODID`` and an ``X-WR-CALNAME`` derived from the
    org name. ``dtstamp`` defaults to now (pass it in tests for stable
    output). V15.4 callers may pass an explicit ``calname`` instead of
    the default ``"<org_name> maintenance"`` label.
    """
    stamp = _ics_dt(dtstamp if dtstamp is not None else datetime.now(UTC))
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//PulseGrid//Maintenance//EN",
        "CALSCALE:GREGORIAN",
        f"X-WR-CALNAME:{ics_escape(calname if calname is not None else f'{org_name} maintenance')}",
    ]
    for event in events:
        if event.all_day:
            dtstart_line = f"DTSTART;VALUE=DATE:{_ics_date(event.dtstart)}"
            dtend_line = f"DTEND;VALUE=DATE:{_ics_date(event.dtend)}"
        else:
            dtstart_line = f"DTSTART:{_ics_dt(event.dtstart)}"
            dtend_line = f"DTEND:{_ics_dt(event.dtend)}"
        lines += [
            "BEGIN:VEVENT",
            f"UID:{event.uid}",
            f"DTSTAMP:{stamp}",
            dtstart_line,
            dtend_line,
            f"SUMMARY:{ics_escape(event.summary)}",
            f"DESCRIPTION:{ics_escape(event.description)}",
            "STATUS:CONFIRMED",
            "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    folded: list[str] = []
    for line in lines:
        parts = _fold(line)
        folded.extend([parts[0]] + [f" {p}" for p in parts[1:]])
    return "\r\n".join(folded) + "\r\n"
