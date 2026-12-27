//! RFC 5545 rendering for public calendar feeds, ported from the
//! `to_ics` family in `backend/app/core/maintenance.py` (V13.3 / V15.4).
//!
//! Byte-level parity matters: calendar clients de-duplicate on `UID`
//! and parse CRLF-delimited, 75-octet-folded lines. `dtstamp` is
//! injectable so tests can pin the output.

use chrono::{DateTime, Datelike, Timelike, Utc};

/// One VEVENT in a public calendar feed.
///
/// `uid` must be stable across calls for the same window. `all_day`
/// renders DATE-valued DTSTART/DTEND (the UTC calendar dates of
/// `dtstart`/`dtend`) for per-day events; the default timed rendering is
/// the original V13.3 maintenance-feed behavior.
#[derive(Debug, Clone)]
pub struct IcsEvent {
    pub uid: String,
    pub dtstart: DateTime<Utc>,
    pub dtend: DateTime<Utc>,
    pub summary: String,
    pub description: String,
    pub all_day: bool,
}

impl IcsEvent {
    pub fn new(
        uid: impl Into<String>,
        dtstart: DateTime<Utc>,
        dtend: DateTime<Utc>,
        summary: impl Into<String>,
    ) -> Self {
        Self {
            uid: uid.into(),
            dtstart,
            dtend,
            summary: summary.into(),
            description: String::new(),
            all_day: false,
        }
    }

    pub fn with_description(mut self, description: impl Into<String>) -> Self {
        self.description = description.into();
        self
    }

    pub fn all_day(mut self) -> Self {
        self.all_day = true;
        self
    }
}

/// Escape RFC 5545 TEXT values: backslash, semicolon, comma, newlines.
///
/// Python replaces `\r\n` first, then lone `\n` and `\r`, so a CRLF
/// pair collapses to a single `\n` escape — the peekable scan below
/// mirrors that ordering.
pub fn ics_escape(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    let mut chars = text.chars().peekable();
    while let Some(ch) = chars.next() {
        match ch {
            '\\' => out.push_str("\\\\"),
            ';' => out.push_str("\\;"),
            ',' => out.push_str("\\,"),
            '\r' => {
                if chars.peek() == Some(&'\n') {
                    chars.next();
                }
                out.push_str("\\n");
            }
            '\n' => out.push_str("\\n"),
            other => out.push(other),
        }
    }
    out
}

/// RFC 5545 line-length limit in octets (continuation lines lose one
/// byte to the leading space).
const MAX_LINE_OCTETS: usize = 75;

/// Split `line` into RFC 5545 folded lines (<= 75 octets each).
/// Continuation lines are prefixed with a single space by the caller.
/// Splits never break a multi-byte UTF-8 character.
fn fold(line: &str) -> Vec<String> {
    if line.len() <= MAX_LINE_OCTETS {
        return vec![line.to_string()];
    }
    let mut parts: Vec<String> = Vec::new();
    let mut current = String::new();
    let mut current_octets = 0usize;
    let mut limit = MAX_LINE_OCTETS;
    for ch in line.chars() {
        let char_octets = ch.len_utf8();
        if current_octets + char_octets > limit {
            parts.push(std::mem::take(&mut current));
            current.push(ch);
            current_octets = char_octets;
            limit = MAX_LINE_OCTETS - 1; // continuation starts with a space
        } else {
            current.push(ch);
            current_octets += char_octets;
        }
    }
    if !current.is_empty() {
        parts.push(current);
    }
    parts
}

fn ics_dt(value: DateTime<Utc>) -> String {
    value.format("%Y%m%dT%H%M%SZ").to_string()
}

fn ics_date(value: DateTime<Utc>) -> String {
    value.format("%Y%m%d").to_string()
}

/// Render a complete `text/calendar` document (CRLF line endings).
///
/// One `VEVENT` per event with `STATUS:CONFIRMED`; the calendar carries
/// a stable `PRODID` and an `X-WR-CALNAME` derived from the org name.
/// `dtstamp` defaults to now (pass it in tests for stable output).
/// Callers may pass an explicit `calname` instead of the default
/// `"<org_name> maintenance"` label.
pub fn to_ics(
    events: &[IcsEvent],
    org_name: &str,
    dtstamp: Option<DateTime<Utc>>,
    calname: Option<&str>,
) -> String {
    let stamp = ics_dt(dtstamp.unwrap_or_else(Utc::now));
    let calname = match calname {
        Some(name) => name.to_string(),
        None => format!("{org_name} maintenance"),
    };
    let mut lines: Vec<String> = vec![
        "BEGIN:VCALENDAR".to_string(),
        "VERSION:2.0".to_string(),
        "PRODID:-//PulseGrid//Maintenance//EN".to_string(),
        "CALSCALE:GREGORIAN".to_string(),
        format!("X-WR-CALNAME:{}", ics_escape(&calname)),
    ];
    for event in events {
        let (dtstart_line, dtend_line) = if event.all_day {
            (
                format!("DTSTART;VALUE=DATE:{}", ics_date(event.dtstart)),
                format!("DTEND;VALUE=DATE:{}", ics_date(event.dtend)),
            )
        } else {
            (
                format!("DTSTART:{}", ics_dt(event.dtstart)),
                format!("DTEND:{}", ics_dt(event.dtend)),
            )
        };
        lines.extend([
            "BEGIN:VEVENT".to_string(),
            format!("UID:{}", event.uid),
            format!("DTSTAMP:{stamp}"),
            dtstart_line,
            dtend_line,
            format!("SUMMARY:{}", ics_escape(&event.summary)),
            format!("DESCRIPTION:{}", ics_escape(&event.description)),
            "STATUS:CONFIRMED".to_string(),
            "END:VEVENT".to_string(),
        ]);
    }
    lines.push("END:VCALENDAR".to_string());
    let mut folded: Vec<String> = Vec::new();
    for line in lines {
        let parts = fold(&line);
        folded.push(parts[0].clone());
        for part in parts.iter().skip(1) {
            folded.push(format!(" {part}"));
        }
    }
    let mut out = folded.join("\r\n");
    out.push_str("\r\n");
    out
}

// --- Recurrence expansion (V13.1) -----------------------------------------
//
// Port of the pure recurrence helpers in `backend/app/core/maintenance.py`
// (the template row is occurrence #1 and is never returned; invalid rules
// expand to `[]` rather than raising; `after` skips without counting
// against `limit` — issue #160).

pub const WEEKDAYS: [&str; 7] = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];

pub const RECURRING_RECURRENCES: [&str; 3] = ["daily", "weekly", "monthly"];

pub const DEFAULT_HORIZON_DAYS: i64 = 90;
pub const DEFAULT_LIMIT: usize = 100;

fn weekday_order(name: &str) -> Option<usize> {
    WEEKDAYS.iter().position(|d| *d == name)
}

/// Parse a weekday CSV (or sequence) into a normalized Mon-first tuple:
/// lowercased, deduped, invalid/blank tokens dropped.
pub fn normalize_weekdays(raw: Option<&str>) -> Vec<&'static str> {
    let mut seen = [false; 7];
    if let Some(raw) = raw {
        for token in raw.split(',') {
            let cleaned = token.trim().to_ascii_lowercase();
            if let Some(idx) = WEEKDAYS.iter().position(|d| *d == cleaned) {
                seen[idx] = true;
            }
        }
    }
    WEEKDAYS
        .iter()
        .enumerate()
        .filter(|(i, _)| seen[*i])
        .map(|(_, d)| *d)
        .collect()
}

/// Stored-CSV form of `normalize_weekdays` (`None` when empty).
pub fn normalize_days_csv(raw: Option<&str>) -> Option<String> {
    let days = normalize_weekdays(raw);
    if days.is_empty() {
        None
    } else {
        Some(days.join(","))
    }
}

fn days_in_month(year: i32, month: u32) -> u32 {
    match month {
        1 | 3 | 5 | 7 | 8 | 10 | 12 => 31,
        4 | 6 | 9 | 11 => 30,
        2 => {
            if (year % 4 == 0 && year % 100 != 0) || year % 400 == 0 {
                29
            } else {
                28
            }
        }
        _ => 30,
    }
}

/// `start` advanced by `months` months, day clamped to month length,
/// time-of-day preserved.
pub fn month_add(start: DateTime<Utc>, months: i64) -> DateTime<Utc> {
    let total = i64::from(start.year()) * 12 + i64::from(start.month() - 1) + months;
    let year = total.div_euclid(12) as i32;
    let month = total.rem_euclid(12) as u32 + 1;
    let day = start.day().min(days_in_month(year, month));
    use chrono::TimeZone;
    Utc.with_ymd_and_hms(
        year,
        month,
        day,
        start.hour(),
        start.minute(),
        start.second(),
    )
    .single()
    .map(|d| d + chrono::Duration::nanoseconds(start.timestamp_subsec_nanos() as i64))
    .unwrap_or(start)
}

/// Later occurrences of a maintenance rule as `(start, end)` pairs.
/// `until` defaults to now + 90 days; `recurrence_until` caps the cutoff
/// inclusively; every start is strictly after `starts_at` and `<= cutoff`.
#[allow(clippy::too_many_arguments)] // mirrors Python's 9-arg signature
pub fn expand_occurrences(
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    recurrence: &str,
    interval: i32,
    days: Option<&str>,
    recurrence_until: Option<DateTime<Utc>>,
    until: Option<DateTime<Utc>>,
    limit: usize,
    after: Option<DateTime<Utc>>,
) -> Vec<(DateTime<Utc>, DateTime<Utc>)> {
    if !RECURRING_RECURRENCES.contains(&recurrence) || interval < 1 || limit < 1 {
        return Vec::new();
    }
    let duration = ends_at - starts_at;
    if duration <= chrono::Duration::zero() {
        return Vec::new();
    }
    let mut cutoff =
        until.unwrap_or_else(|| Utc::now() + chrono::Duration::days(DEFAULT_HORIZON_DAYS));
    if let Some(until) = recurrence_until {
        cutoff = cutoff.min(until);
    }
    let mut occurrences: Vec<(DateTime<Utc>, DateTime<Utc>)> = Vec::new();
    // Returns false when the caller should stop scanning.
    let mut emit = |candidate: DateTime<Utc>| -> bool {
        if candidate <= starts_at {
            return true;
        }
        if let Some(anchor) = after {
            if candidate <= anchor {
                return true;
            }
        }
        if candidate > cutoff || occurrences.len() >= limit {
            return false;
        }
        occurrences.push((candidate, candidate + duration));
        occurrences.len() < limit
    };

    match recurrence {
        "daily" => {
            let step = chrono::Duration::days(i64::from(interval));
            let mut candidate = starts_at;
            loop {
                candidate += step;
                if !emit(candidate) {
                    break;
                }
            }
        }
        "weekly" => {
            let selected = normalize_weekdays(days);
            if selected.is_empty() {
                return Vec::new();
            }
            let offsets: Vec<u32> = selected
                .iter()
                .filter_map(|d| weekday_order(d))
                .map(|i| i as u32)
                .collect();
            let week_start = starts_at
                - chrono::Duration::days(i64::from(starts_at.weekday().num_days_from_monday()));
            let mut week: i64 = 0;
            loop {
                let base = week_start + chrono::Duration::weeks(i64::from(interval) * week);
                let mut stop = false;
                for offset in &offsets {
                    if !emit(base + chrono::Duration::days(i64::from(*offset))) {
                        stop = true;
                        break;
                    }
                }
                if stop {
                    break;
                }
                if base + chrono::Duration::weeks(i64::from(interval)) > cutoff {
                    break;
                }
                week += 1;
            }
        }
        "monthly" => {
            let mut step: i64 = 0;
            loop {
                step += i64::from(interval);
                if !emit(month_add(starts_at, step)) {
                    break;
                }
            }
        }
        _ => unreachable!(),
    }
    occurrences
}

/// The next time this series runs at or after `now`: the template's own
/// `starts_at` counts when still in the future, else the first expanded
/// occurrence after `now` (400-day horizon).
pub fn next_occurrence_at(
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    recurrence: &str,
    interval: i32,
    days: Option<&str>,
    recurrence_until: Option<DateTime<Utc>>,
    now: DateTime<Utc>,
) -> Option<DateTime<Utc>> {
    if !RECURRING_RECURRENCES.contains(&recurrence) {
        return None;
    }
    if starts_at > now {
        return Some(starts_at);
    }
    let horizon = now + chrono::Duration::days(400);
    let span_days = (horizon - starts_at).num_days().max(0) as usize;
    let occurrences = expand_occurrences(
        starts_at,
        ends_at,
        recurrence,
        interval,
        days,
        recurrence_until,
        Some(horizon),
        span_days + 10,
        None,
    );
    occurrences
        .into_iter()
        .find(|(start, _)| *start > now)
        .map(|(s, _)| s)
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::TimeZone;

    fn stamp() -> DateTime<Utc> {
        Utc.with_ymd_and_hms(2026, 1, 2, 3, 4, 5).unwrap()
    }

    #[test]
    fn escape_matches_python_order() {
        assert_eq!(ics_escape("a\\b;c,d\ne"), "a\\\\b\\;c\\,d\\ne");
        assert_eq!(ics_escape("x\r\ny"), "x\\ny");
        assert_eq!(ics_escape("x\ry"), "x\\ny");
    }

    #[test]
    fn empty_calendar_has_default_calname() {
        let out = to_ics(&[], "Acme", Some(stamp()), None);
        assert_eq!(
            out,
            "BEGIN:VCALENDAR\r\nVERSION:2.0\r\nPRODID:-//PulseGrid//Maintenance//EN\r\n\
             CALSCALE:GREGORIAN\r\nX-WR-CALNAME:Acme maintenance\r\nEND:VCALENDAR\r\n"
        );
    }

    #[test]
    fn timed_event_rendering() {
        let event = IcsEvent::new(
            "org-1-20260102T090000Z@pulsegrid",
            Utc.with_ymd_and_hms(2026, 1, 2, 9, 0, 0).unwrap(),
            Utc.with_ymd_and_hms(2026, 1, 2, 10, 0, 0).unwrap(),
            "Maintenance: db, primary",
        )
        .with_description("Line1\nLine2; ok");
        let out = to_ics(&[event], "Acme", Some(stamp()), None);
        assert!(out.contains("UID:org-1-20260102T090000Z@pulsegrid\r\n"));
        assert!(out.contains("DTSTAMP:20260102T030405Z\r\n"));
        assert!(out.contains("DTSTART:20260102T090000Z\r\n"));
        assert!(out.contains("DTEND:20260102T100000Z\r\n"));
        assert!(out.contains("SUMMARY:Maintenance: db\\, primary\r\n"));
        assert!(out.contains("DESCRIPTION:Line1\\nLine2\\; ok\r\n"));
        assert!(out.contains("STATUS:CONFIRMED\r\n"));
    }

    #[test]
    fn all_day_event_uses_date_values() {
        let event = IcsEvent::new(
            "1-20260102@pulsegrid",
            Utc.with_ymd_and_hms(2026, 1, 2, 0, 0, 0).unwrap(),
            Utc.with_ymd_and_hms(2026, 1, 3, 0, 0, 0).unwrap(),
            "On call: Ada",
        )
        .all_day();
        let out = to_ics(&[event], "", Some(stamp()), Some("Acme on-call"));
        assert!(out.contains("X-WR-CALNAME:Acme on-call\r\n"));
        assert!(out.contains("DTSTART;VALUE=DATE:20260102\r\n"));
        assert!(out.contains("DTEND;VALUE=DATE:20260103\r\n"));
    }

    #[test]
    fn folding_never_exceeds_75_octets_and_keeps_utf8_intact() {
        // 80 'é' (2 octets each) in the summary: the line must fold
        // without splitting a character, and no physical line may
        // exceed 75 octets.
        let summary = "é".repeat(80);
        let event = IcsEvent::new(
            "u1",
            Utc.with_ymd_and_hms(2026, 1, 2, 9, 0, 0).unwrap(),
            Utc.with_ymd_and_hms(2026, 1, 2, 10, 0, 0).unwrap(),
            summary,
        );
        let out = to_ics(&[event], "Org", Some(stamp()), None);
        for physical in out.split("\r\n") {
            assert!(
                physical.len() <= 75,
                "line too long ({} octets): {physical:?}",
                physical.len()
            );
        }
        // Unfolding (remove CRLF + leading space) restores the summary.
        let unfolded: String = out
            .split("\r\n")
            .map(|l| l.strip_prefix(' ').unwrap_or(l))
            .collect::<Vec<_>>()
            .join("");
        assert!(unfolded.contains(&format!("SUMMARY:{}", "é".repeat(80))));
    }

    fn dt(y: i32, mo: u32, d: u32, h: u32) -> DateTime<Utc> {
        Utc.with_ymd_and_hms(y, mo, d, h, 0, 0).unwrap()
    }

    #[test]
    fn normalize_weekdays_dedupes_and_orders_mon_first() {
        assert_eq!(
            normalize_weekdays(Some("sun,MON, mon ,bogus,,")),
            vec!["mon", "sun"]
        );
        assert_eq!(normalize_days_csv(Some("")), None);
        assert_eq!(normalize_days_csv(None), None);
        assert_eq!(
            normalize_days_csv(Some("fri,mon")),
            Some("mon,fri".to_string())
        );
    }

    #[test]
    fn daily_expansion_excludes_template_and_preserves_duration() {
        let out = expand_occurrences(
            dt(2026, 1, 1, 9),
            dt(2026, 1, 1, 11),
            "daily",
            2,
            None,
            None,
            Some(dt(2026, 1, 8, 0)),
            10,
            None,
        );
        assert_eq!(out.len(), 3);
        assert_eq!(out[0], (dt(2026, 1, 3, 9), dt(2026, 1, 3, 11)));
        assert_eq!(out[2], (dt(2026, 1, 7, 9), dt(2026, 1, 7, 11)));
    }

    #[test]
    fn after_anchor_does_not_count_against_limit() {
        let out = expand_occurrences(
            dt(2026, 1, 1, 9),
            dt(2026, 1, 1, 10),
            "daily",
            1,
            None,
            None,
            Some(dt(2026, 1, 20, 0)),
            2,
            Some(dt(2026, 1, 10, 9)),
        );
        assert_eq!(
            out,
            vec![
                (dt(2026, 1, 11, 9), dt(2026, 1, 11, 10)),
                (dt(2026, 1, 12, 9), dt(2026, 1, 12, 10))
            ]
        );
    }

    #[test]
    fn weekly_expansion_chronological_within_stride_week() {
        // 2026-01-05 is a Monday.
        let out = expand_occurrences(
            dt(2026, 1, 5, 9),
            dt(2026, 1, 5, 10),
            "weekly",
            1,
            Some("fri,mon"),
            None,
            Some(dt(2026, 1, 13, 0)),
            10,
            None,
        );
        assert_eq!(
            out,
            vec![
                (dt(2026, 1, 9, 9), dt(2026, 1, 9, 10)),
                (dt(2026, 1, 12, 9), dt(2026, 1, 12, 10))
            ]
        );
        assert!(expand_occurrences(
            dt(2026, 1, 5, 9),
            dt(2026, 1, 5, 10),
            "weekly",
            1,
            None,
            None,
            Some(dt(2026, 1, 13, 0)),
            10,
            None
        )
        .is_empty());
    }

    #[test]
    fn monthly_clamps_day_of_month() {
        let out = expand_occurrences(
            dt(2026, 1, 31, 9),
            dt(2026, 1, 31, 10),
            "monthly",
            1,
            None,
            None,
            Some(dt(2026, 4, 1, 0)),
            10,
            None,
        );
        assert_eq!(
            out,
            vec![
                (dt(2026, 2, 28, 9), dt(2026, 2, 28, 10)),
                (dt(2026, 3, 31, 9), dt(2026, 3, 31, 10))
            ]
        );
    }

    #[test]
    fn invalid_rules_expand_to_empty() {
        assert!(expand_occurrences(
            dt(2026, 1, 1, 9),
            dt(2026, 1, 1, 10),
            "none",
            1,
            None,
            None,
            Some(dt(2026, 2, 1, 0)),
            10,
            None
        )
        .is_empty());
        assert!(expand_occurrences(
            dt(2026, 1, 1, 9),
            dt(2026, 1, 1, 10),
            "daily",
            0,
            None,
            None,
            Some(dt(2026, 2, 1, 0)),
            10,
            None
        )
        .is_empty());
        assert!(expand_occurrences(
            dt(2026, 1, 1, 10),
            dt(2026, 1, 1, 10),
            "daily",
            1,
            None,
            None,
            Some(dt(2026, 2, 1, 0)),
            10,
            None
        )
        .is_empty());
    }

    #[test]
    fn next_occurrence_prefers_future_template_then_expanded() {
        assert_eq!(
            next_occurrence_at(
                dt(2026, 1, 10, 9),
                dt(2026, 1, 10, 10),
                "daily",
                1,
                None,
                None,
                dt(2026, 1, 1, 0)
            ),
            Some(dt(2026, 1, 10, 9))
        );
        assert_eq!(
            next_occurrence_at(
                dt(2026, 1, 1, 9),
                dt(2026, 1, 1, 10),
                "daily",
                1,
                None,
                None,
                dt(2026, 1, 3, 12)
            ),
            Some(dt(2026, 1, 4, 9))
        );
        assert_eq!(
            next_occurrence_at(
                dt(2026, 1, 1, 9),
                dt(2026, 1, 1, 10),
                "none",
                1,
                None,
                None,
                dt(2026, 1, 1, 0)
            ),
            None
        );
    }
}
