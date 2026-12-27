//! Self-alert delivery wrapper. Port of `backend/app/worker.py`
//! `maybe_self_alert` — folds one cycle outcome into the process-local
//! [`DetectorState`] and delivers operator-only alerts through the
//! SMTP boundary.
//!
//! Gate order, all fail-open: enabled → operator emails non-empty →
//! detector decision → dry-run (log only) or `send_email_alert`. This
//! function never returns an error and never panics into
//! `worker_loop`: the detector must not interrupt the sleep cadence.
//! Self-alerts go only to operator addresses; they never touch tenant
//! alert channels, webhooks, incidents, or the audit log.

use chrono::Utc;
use tracing::warn;

use crate::config::Config;
use crate::core::delivery::send_email_alert;
use crate::core::self_alerting::{
    evaluate, parse_self_alert_emails, render_self_alert, sanitize_recipient, DetectorState,
    SelfAlertSettings,
};

pub async fn maybe_self_alert(
    config: &Config,
    state: &mut DetectorState,
    failed: bool,
    duration_seconds: f64,
    due_count: Option<i32>,
) {
    let snapshot = SelfAlertSettings::from(config);
    if !snapshot.enabled {
        return;
    }
    let recipients: Vec<String> = parse_self_alert_emails(&snapshot.emails)
        .into_iter()
        .map(|addr| sanitize_recipient(&addr))
        .filter(|addr| !addr.is_empty())
        .collect();
    if recipients.is_empty() {
        return;
    }
    let Some(decision) = evaluate(
        state,
        failed,
        duration_seconds,
        due_count,
        Utc::now(),
        snapshot.consecutive_failures,
        snapshot.cooldown_seconds,
        snapshot.max_cycle_seconds,
        snapshot.due_backlog_threshold,
    ) else {
        return;
    };
    let (subject, body) = render_self_alert(&decision);
    if snapshot.dry_run {
        warn!("[self-alert dry-run] recipients={recipients:?} subject={subject:?} body={body:?}");
        return;
    }
    let _ = send_email_alert(config, &recipients, &subject, &body).await;
}
