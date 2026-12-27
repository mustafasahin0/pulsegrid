//! Process-local degradation detector for the worker itself.
//!
//! Port of `backend/app/core/self_alerting.py`. PulseGrid monitors other
//! systems but used to be blind to its own degradation: a worker failing
//! every `run_cycle` looked identical to a healthy one. This module
//! detects *sustained* degradation — consecutive bad cycles (exceptions,
//! over-long cycles, or a due-monitor backlog) — and produces alert
//! decisions the worker delivers, operator-only, via the existing
//! `send_email_alert` SMTP boundary.
//!
//! Design constraints (mirroring the Python module):
//!
//! - **Pure and testable.** [`evaluate`] takes an explicit `now` and a
//!   settings snapshot; it does no I/O. Delivery lives in
//!   `worker::self_alert::maybe_self_alert`.
//! - **State is process-local.** A restart clears it; detection
//!   re-accumulates within `SELF_ALERT_CONSECUTIVE_FAILURES` cycles.
//! - **Debounced and cooldown-gated.** A degraded alert fires only after
//!   enough consecutive bad cycles *and* at least
//!   `SELF_ALERT_COOLDOWN_SECONDS` since the last alert; a recovery
//!   alert fires once, on the first clean cycle after a degraded
//!   episode, also cooldown-gated.
//! - **Fail open.** Thresholds of `0` disable that signal.
//! - **Payloads contain only signal facts** — signal name, consecutive
//!   count, cycle duration, due count, timestamps. Never exception text
//!   (tracebacks can quote URLs), never monitor URLs, headers, or org
//!   names.

use chrono::{DateTime, SecondsFormat, Utc};

use crate::config::Config;

/// Degradation signal for one bad cycle.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum DegradationSignal {
    CycleFailed,
    CycleOverDuration,
    DueBacklog,
}

impl DegradationSignal {
    pub fn as_str(&self) -> &'static str {
        match self {
            Self::CycleFailed => "cycle_failed",
            Self::CycleOverDuration => "cycle_over_duration",
            Self::DueBacklog => "due_backlog",
        }
    }
}

/// In-memory detector state, held as a local in `worker_loop`.
#[derive(Debug, Default)]
pub struct DetectorState {
    pub consecutive_bad_cycles: i64,
    pub degraded: bool,
    pub last_alert_at: Option<DateTime<Utc>>,
    pub last_signal: Option<DegradationSignal>,
    pub last_duration_seconds: Option<f64>,
    pub last_due_count: Option<i32>,
}

/// An alert that should be delivered: degraded or recovery.
#[derive(Debug, Clone, PartialEq)]
pub struct AlertDecision {
    /// `"degraded"` | `"recovery"`.
    pub kind: &'static str,
    pub signal: Option<DegradationSignal>,
    pub consecutive_bad_cycles: i64,
    pub duration_seconds: f64,
    pub due_count: Option<i32>,
    pub now: DateTime<Utc>,
}

/// Return the degradation signal for one cycle, or `None` if clean.
///
/// Precedence: failure > duration > backlog. A threshold of `0`
/// disables that signal (the shipped defaults). A `due_count` of `None`
/// (cycle failed before returning a count) never triggers the backlog
/// signal.
#[allow(clippy::too_many_arguments)]
pub fn classify_cycle(
    failed: bool,
    duration_seconds: f64,
    due_count: Option<i32>,
    max_cycle_seconds: i64,
    due_backlog_threshold: i64,
) -> Option<DegradationSignal> {
    if failed {
        return Some(DegradationSignal::CycleFailed);
    }
    if max_cycle_seconds != 0 && duration_seconds > max_cycle_seconds as f64 {
        return Some(DegradationSignal::CycleOverDuration);
    }
    if due_backlog_threshold != 0
        && due_count.is_some_and(|count| i64::from(count) > due_backlog_threshold)
    {
        return Some(DegradationSignal::DueBacklog);
    }
    None
}

/// Fold one cycle outcome into `state`; return an alert decision or
/// `None`.
///
/// A bad cycle increments `consecutive_bad_cycles` and, once the
/// threshold is reached and the cooldown has elapsed, yields a
/// `"degraded"` decision. A clean cycle resets the counter; the first
/// clean cycle after a degraded episode yields one `"recovery"`
/// decision (cooldown-gated against the degraded alert it pairs with).
#[allow(clippy::too_many_arguments)]
pub fn evaluate(
    state: &mut DetectorState,
    failed: bool,
    duration_seconds: f64,
    due_count: Option<i32>,
    now: DateTime<Utc>,
    consecutive_failures: i64,
    cooldown_seconds: i64,
    max_cycle_seconds: i64,
    due_backlog_threshold: i64,
) -> Option<AlertDecision> {
    let signal = classify_cycle(
        failed,
        duration_seconds,
        due_count,
        max_cycle_seconds,
        due_backlog_threshold,
    );
    state.last_signal = signal;
    state.last_duration_seconds = Some(duration_seconds);
    state.last_due_count = due_count;

    if signal.is_some() {
        state.consecutive_bad_cycles += 1;
        if state.consecutive_bad_cycles >= consecutive_failures
            && cooldown_elapsed(state, now, cooldown_seconds)
        {
            state.degraded = true;
            state.last_alert_at = Some(now);
            return Some(AlertDecision {
                kind: "degraded",
                signal,
                consecutive_bad_cycles: state.consecutive_bad_cycles,
                duration_seconds,
                due_count,
                now,
            });
        }
        return None;
    }

    // Clean cycle.
    let was_degraded = state.degraded;
    state.consecutive_bad_cycles = 0;
    state.degraded = false;
    if was_degraded && cooldown_elapsed(state, now, cooldown_seconds) {
        state.last_alert_at = Some(now);
        return Some(AlertDecision {
            kind: "recovery",
            signal: None,
            consecutive_bad_cycles: 0,
            duration_seconds,
            due_count,
            now,
        });
    }
    None
}

fn cooldown_elapsed(state: &DetectorState, now: DateTime<Utc>, cooldown_seconds: i64) -> bool {
    match state.last_alert_at {
        None => true,
        Some(last) => (now - last).num_seconds() >= cooldown_seconds,
    }
}

/// Split the comma-separated `SELF_ALERT_EMAILS` value, dropping blanks.
pub fn parse_self_alert_emails(raw: &str) -> Vec<String> {
    raw.split(',')
        .map(str::trim)
        .filter(|part| !part.is_empty())
        .map(ToString::to_string)
        .collect()
}

/// Format a duration the way Python's `str(float)` does: integral
/// values keep a trailing `.0` (`2.0`, not `2`).
fn py_float(value: f64) -> String {
    if value.fract() == 0.0 {
        format!("{value:.1}")
    } else {
        format!("{value}")
    }
}

/// Build the `(subject, body)` for `decision` — signal facts only.
pub fn render_self_alert(decision: &AlertDecision) -> (String, String) {
    let subject = if decision.kind == "recovery" {
        "[PulseGrid self-alert] worker recovered".to_string()
    } else {
        let signal = decision.signal.map_or("unknown", |s| s.as_str());
        format!(
            "[PulseGrid self-alert] worker degraded ({signal}, {} consecutive bad cycles)",
            decision.consecutive_bad_cycles
        )
    };
    let lines = [
        format!("kind: {}", decision.kind),
        format!("signal: {}", decision.signal.map_or("none", |s| s.as_str())),
        format!(
            "consecutive_bad_cycles: {}",
            decision.consecutive_bad_cycles
        ),
        format!(
            "last_cycle_duration_seconds: {}",
            py_float(decision.duration_seconds)
        ),
        format!(
            "last_due_count: {}",
            decision
                .due_count
                .map_or_else(|| "None".to_string(), |n| n.to_string())
        ),
        format!(
            "detected_at: {}",
            // `use_z: false` keeps Python's `+00:00` offset form.
            decision.now.to_rfc3339_opts(SecondsFormat::AutoSi, false)
        ),
        String::new(),
        "PulseGrid's own worker is degrading. This is a self-alert to \
         operators only: no tenant alert channel, webhook, incident, or \
         audit row was created. Investigate via /api/ready and \
         /api/metrics (pulsegrid_ready_component_up, \
         pulsegrid_worker_cycle_duration_seconds)."
            .to_string(),
    ];
    (subject, lines.join("\n"))
}

/// Snapshot of the `SELF_ALERT_*` settings, decoupled from `Config`.
#[derive(Debug, Clone)]
pub struct SelfAlertSettings {
    pub enabled: bool,
    pub emails: String,
    pub dry_run: bool,
    pub consecutive_failures: i64,
    pub cooldown_seconds: i64,
    pub max_cycle_seconds: i64,
    pub due_backlog_threshold: i64,
}

impl From<&Config> for SelfAlertSettings {
    fn from(config: &Config) -> Self {
        Self {
            enabled: config.self_alert_enabled,
            emails: config.self_alert_emails.clone(),
            dry_run: config.self_alert_dry_run,
            consecutive_failures: config.self_alert_consecutive_failures,
            cooldown_seconds: config.self_alert_cooldown_seconds,
            max_cycle_seconds: config.self_alert_max_cycle_seconds,
            due_backlog_threshold: config.self_alert_due_backlog_threshold,
        }
    }
}

impl Default for SelfAlertSettings {
    fn default() -> Self {
        Self {
            enabled: false,
            emails: String::new(),
            dry_run: true,
            consecutive_failures: 3,
            cooldown_seconds: 1800,
            max_cycle_seconds: 0,
            due_backlog_threshold: 0,
        }
    }
}

/// Drop header-breaking characters and surrounding whitespace from one
/// address (port of `_sanitize_recipient`): U+0000–U+001F, U+007F,
/// U+0085, U+2028, U+2029. Interior whitespace/commas are preserved.
pub fn sanitize_recipient(addr: &str) -> String {
    addr.chars()
        .filter(|ch| {
            !matches!(
                ch,
                '\u{0}'..='\u{1f}' | '\u{7f}' | '\u{85}' | '\u{2028}' | '\u{2029}'
            )
        })
        .collect::<String>()
        .trim()
        .to_string()
}

#[cfg(test)]
mod tests {
    use super::*;

    fn now() -> DateTime<Utc> {
        DateTime::parse_from_rfc3339("2026-12-25T10:00:00+00:00")
            .unwrap()
            .with_timezone(&Utc)
    }

    #[test]
    fn classify_precedence_failure_first() {
        assert_eq!(
            classify_cycle(true, 99.0, Some(99), 1, 1),
            Some(DegradationSignal::CycleFailed)
        );
        assert_eq!(
            classify_cycle(false, 99.0, Some(99), 1, 1),
            Some(DegradationSignal::CycleOverDuration)
        );
        assert_eq!(
            classify_cycle(false, 0.5, Some(99), 0, 10),
            Some(DegradationSignal::DueBacklog)
        );
        assert_eq!(classify_cycle(false, 0.5, None, 0, 10), None);
        assert_eq!(classify_cycle(false, 0.5, Some(10), 0, 10), None);
        assert_eq!(classify_cycle(false, 1.0, None, 1, 0), None);
    }

    #[test]
    fn degraded_fires_after_threshold_and_recovery_once() {
        let mut state = DetectorState::default();
        let base = now();
        let mut decision = None;
        for offset in 0..3 {
            decision = evaluate(
                &mut state,
                true,
                1.0,
                None,
                base + chrono::Duration::seconds(offset),
                3,
                1800,
                0,
                0,
            );
        }
        let decision = decision.expect("third bad cycle fires degraded");
        assert_eq!(decision.kind, "degraded");
        assert_eq!(decision.signal, Some(DegradationSignal::CycleFailed));
        assert_eq!(decision.consecutive_bad_cycles, 3);
        // Cooldown blocks an immediate repeat degraded alert.
        assert!(evaluate(
            &mut state,
            true,
            1.0,
            None,
            base + chrono::Duration::seconds(3),
            3,
            1800,
            0,
            0,
        )
        .is_none());
        // Clean cycle inside cooldown: resets but no recovery yet.
        assert!(evaluate(
            &mut state,
            false,
            1.0,
            Some(2),
            base + chrono::Duration::seconds(4),
            3,
            1800,
            0,
            0,
        )
        .is_none());
        assert!(!state.degraded);
    }

    #[test]
    fn recovery_fires_once_after_cooldown() {
        let mut state = DetectorState::default();
        let base = now();
        for offset in 0..2 {
            evaluate(
                &mut state,
                true,
                1.0,
                None,
                base + chrono::Duration::seconds(offset),
                2,
                1800,
                0,
                0,
            );
        }
        assert!(state.degraded);
        // The degraded alert fired at base+1s, so the cooldown only
        // elapses at base+1801s.
        let recovery = evaluate(
            &mut state,
            false,
            0.5,
            Some(1),
            base + chrono::Duration::seconds(1801),
            2,
            1800,
            0,
            0,
        )
        .expect("first clean cycle after cooldown recovers");
        assert_eq!(recovery.kind, "recovery");
        assert_eq!(recovery.signal, None);
        assert!(evaluate(
            &mut state,
            false,
            0.5,
            Some(1),
            base + chrono::Duration::seconds(1802),
            2,
            1800,
            0,
            0,
        )
        .is_none());
    }

    #[test]
    fn render_matches_python_shape() {
        let decision = AlertDecision {
            kind: "degraded",
            signal: Some(DegradationSignal::CycleFailed),
            consecutive_bad_cycles: 3,
            duration_seconds: 2.0,
            due_count: None,
            now: now(),
        };
        let (subject, body) = render_self_alert(&decision);
        assert_eq!(
            subject,
            "[PulseGrid self-alert] worker degraded (cycle_failed, 3 consecutive bad cycles)"
        );
        assert!(body.contains("kind: degraded"));
        assert!(body.contains("signal: cycle_failed"));
        assert!(body.contains("last_cycle_duration_seconds: 2.0"));
        assert!(body.contains("last_due_count: None"));
        assert!(body.contains("detected_at: 2026-12-25T10:00:00+00:00"));
        assert!(body.contains("pulsegrid_worker_cycle_duration_seconds"));
    }

    #[test]
    fn parse_and_sanitize_recipients() {
        assert_eq!(
            parse_self_alert_emails(" a@b.com , ,c@d.com "),
            vec!["a@b.com".to_string(), "c@d.com".to_string()]
        );
        assert_eq!(
            sanitize_recipient("  ops@x.com\r\nBcc: evil@y.com "),
            "ops@x.comBcc: evil@y.com"
        );
        assert_eq!(sanitize_recipient("\u{2028}a@b.com"), "a@b.com");
    }
}
