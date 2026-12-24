//! RFC 5545 rendering for public calendar feeds, ported from the
//! `to_ics` family in `backend/app/core/maintenance.py` (V13.3 / V15.4).
//!
//! Byte-level parity matters: calendar clients de-duplicate on `UID`
//! and parse CRLF-delimited, 75-octet-folded lines. `dtstamp` is
//! injectable so tests can pin the output.

use chrono::{DateTime, Utc};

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
}
