//! Escalation sweep: advance escalation policies for open,
//! unacknowledged incidents. Port of `backend/app/worker.py`
//! `escalate_incidents` (plus its `next_escalation_step`,
//! `escalation_step_due`, `_escalation_suppression`, and
//! `_send_channel_message` helpers).
//!
//! Parity invariants:
//!
//! - One step per incident per sweep. The first step is measured from
//!   `started_at`; later steps from `last_escalated_at`.
//! - A step is held (no advance, no page) when an active silence,
//!   maintenance window, or currently-down upstream dependency
//!   suppresses it, or when the step's channel is missing/inactive.
//!   Silence holds bump `suppressed_count`, exactly like the alert
//!   dispatch path. The dependency leg reads *current* upstream state
//!   (issue #292), not the creation-time `suppressed_by_dependency`
//!   stamp. Suppression checks fail open: an evaluation error logs and
//!   pages anyway.
//! - All state changes (incident advance, internal IncidentUpdate,
//!   silence tallies) commit in one transaction; channel delivery
//!   happens only after that commit, so a slow channel can never leave
//!   the escalation state half-written.
//! - Steps are loaded once per distinct policy per sweep (issue #202).

use std::collections::HashMap;

use chrono::{DateTime, Duration as ChronoDuration, Utc};
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool, Transaction};

use crate::config::Config;
use crate::core::delivery::{deliver_alert_notification, AlertChannelRow};

use super::{delivery, CheckEvent, CheckEvents};

#[derive(FromRow)]
struct CandidateRow {
    id: i32,
    org_id: i32,
    title: String,
    severity: String,
    status: String,
    monitor_id: i32,
    current_escalation_step: i32,
    last_escalated_at: Option<DateTime<Utc>>,
    started_at: DateTime<Utc>,
    monitor_name: String,
    escalation_policy_id: i32,
    policy_name: String,
}

#[derive(Debug, Clone, FromRow)]
struct EscalationStepRow {
    step_order: i32,
    delay_minutes: i32,
    alert_channel_id: i32,
}

/// The lowest-ordered step above `current_step`, or `None` when the
/// policy is exhausted. Port of `next_escalation_step`.
fn next_escalation_step(
    steps: &[EscalationStepRow],
    current_step: i32,
) -> Option<&EscalationStepRow> {
    steps
        .iter()
        .filter(|step| step.step_order > current_step)
        .min_by_key(|step| step.step_order)
}

/// True when `step` may fire for `incident` at `now`. Port of
/// `escalation_step_due`.
fn escalation_step_due(
    incident: &CandidateRow,
    step: &EscalationStepRow,
    now: DateTime<Utc>,
) -> bool {
    if step.step_order <= incident.current_escalation_step {
        return false;
    }
    let baseline = if incident.current_escalation_step == 0 {
        Some(incident.started_at)
    } else {
        incident.last_escalated_at
    };
    let Some(baseline) = baseline else {
        return false;
    };
    baseline + ChronoDuration::minutes(step.delay_minutes as i64) <= now
}

enum Suppression {
    Silence(i32),
    Maintenance,
    Dependency,
}

/// The suppression holding this incident's next step, or `None` when
/// it should page. Mirrors `_escalation_suppression`: silence, then
/// maintenance, then current-state down dependencies. Errors propagate
/// so the caller can fail open (log and page anyway).
async fn escalation_suppression(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    incident: &CandidateRow,
    now: DateTime<Utc>,
) -> Result<Option<Suppression>, sqlx::Error> {
    if let Some(silence_id) = delivery::silenced_silence_id(
        &mut **tx,
        incident.org_id,
        Some(incident.monitor_id),
        &incident.severity,
    )
    .await
    {
        return Ok(Some(Suppression::Silence(silence_id)));
    }
    let window_id: Option<i32> = sqlx::query_scalar(
        "SELECT id FROM maintenance_windows WHERE org_id = $1 \
         AND starts_at <= $2 AND ends_at >= $2 \
         AND (monitor_id = $3 OR monitor_id IS NULL) LIMIT 1",
    )
    .bind(incident.org_id)
    .bind(now)
    .bind(incident.monitor_id)
    .fetch_optional(&mut **tx)
    .await?;
    if window_id.is_some() {
        return Ok(Some(Suppression::Maintenance));
    }
    let down_count: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM monitor_dependencies \
         JOIN monitors ON monitors.id = monitor_dependencies.depends_on_monitor_id \
         WHERE monitor_dependencies.org_id = $1 AND monitor_dependencies.monitor_id = $2 \
         AND monitors.last_status = 'down' AND monitors.is_active",
    )
    .bind(incident.org_id)
    .bind(incident.monitor_id)
    .fetch_one(&mut **tx)
    .await?;
    Ok(if down_count > 0 {
        Some(Suppression::Dependency)
    } else {
        None
    })
}

/// Advance escalation policies for open, unacknowledged incidents.
/// Returns `(org_id, events)` per fired step for live-event dispatch.
/// Channel delivery happens inside, after the state commit.
pub async fn escalate_incidents(pool: &PgPool, config: &Config) -> Vec<(i32, CheckEvents)> {
    let now = Utc::now();
    let candidates = match sqlx::query_as::<_, CandidateRow>(
        "SELECT i.id, i.org_id, i.title, i.severity, i.status, i.monitor_id, \
         i.current_escalation_step, i.last_escalated_at, i.started_at, \
         m.name AS monitor_name, m.escalation_policy_id, p.name AS policy_name \
         FROM incidents i \
         JOIN monitors m ON m.id = i.monitor_id \
         JOIN escalation_policies p ON p.id = m.escalation_policy_id \
         WHERE i.status != 'resolved' AND i.acknowledged_at IS NULL \
         ORDER BY i.id",
    )
    .fetch_all(pool)
    .await
    {
        Ok(rows) => rows,
        Err(err) => {
            tracing::warn!(%err, "escalation candidate scan failed");
            return Vec::new();
        }
    };
    if candidates.is_empty() {
        return Vec::new();
    }
    let mut tx = match pool.begin().await {
        Ok(tx) => tx,
        Err(err) => {
            tracing::warn!(%err, "escalation transaction failed to start");
            return Vec::new();
        }
    };
    let mut steps_by_policy: HashMap<i32, Vec<EscalationStepRow>> = HashMap::new();
    let mut dispatches: Vec<(AlertChannelRow, String, String, i32)> = Vec::new();
    let mut results: Vec<(i32, CheckEvents)> = Vec::new();
    let mut suppressed_any = false;
    for incident in &candidates {
        let steps = match steps_by_policy.get(&incident.escalation_policy_id) {
            Some(steps) => steps.clone(),
            None => {
                let fetched = match sqlx::query_as::<_, EscalationStepRow>(
                    "SELECT step_order, delay_minutes, alert_channel_id \
                     FROM escalation_steps WHERE policy_id = $1 ORDER BY step_order",
                )
                .bind(incident.escalation_policy_id)
                .fetch_all(&mut *tx)
                .await
                {
                    Ok(steps) => steps,
                    Err(err) => {
                        tracing::warn!(%err, policy_id = incident.escalation_policy_id, "escalation step load failed");
                        continue;
                    }
                };
                steps_by_policy.insert(incident.escalation_policy_id, fetched.clone());
                fetched
            }
        };
        let Some(step) = next_escalation_step(&steps, incident.current_escalation_step) else {
            continue;
        };
        if !escalation_step_due(incident, step, now) {
            continue;
        }
        match escalation_suppression(&mut tx, incident, now).await {
            Ok(Some(Suppression::Silence(silence_id))) => {
                if let Err(err) = sqlx::query(
                    "UPDATE alert_silences SET suppressed_count = suppressed_count + 1 \
                     WHERE id = $1",
                )
                .bind(silence_id)
                .execute(&mut *tx)
                .await
                {
                    tracing::warn!(%err, silence_id, "failed to count suppressed escalation");
                }
                suppressed_any = true;
                tracing::info!(
                    incident_id = incident.id,
                    step = step.step_order,
                    "escalation step suppressed by silence — held"
                );
                continue;
            }
            Ok(Some(Suppression::Maintenance)) => {
                tracing::info!(
                    incident_id = incident.id,
                    step = step.step_order,
                    "escalation step suppressed by maintenance — held"
                );
                continue;
            }
            Ok(Some(Suppression::Dependency)) => {
                tracing::info!(
                    incident_id = incident.id,
                    step = step.step_order,
                    "escalation step suppressed by down dependency — held"
                );
                continue;
            }
            Ok(None) => {}
            Err(err) => {
                // Fail open: an unevaluable suppression check pages
                // rather than silently dropping the alert.
                tracing::warn!(
                    %err,
                    incident_id = incident.id,
                    "escalation suppression check failed — paging anyway"
                );
            }
        }
        let channel: Option<AlertChannelRow> =
            sqlx::query_as("SELECT * FROM alert_channels WHERE id = $1")
                .bind(step.alert_channel_id)
                .fetch_optional(&mut *tx)
                .await
                .ok()
                .flatten();
        let Some(channel) = channel else {
            tracing::info!(
                incident_id = incident.id,
                step = step.step_order,
                "escalation step has no channel — held"
            );
            continue;
        };
        if !channel.is_active {
            tracing::info!(
                incident_id = incident.id,
                step = step.step_order,
                "escalation step has inactive channel — held"
            );
            continue;
        }
        if let Err(err) = sqlx::query(
            "UPDATE incidents SET current_escalation_step = $2, last_escalated_at = $3 \
             WHERE id = $1",
        )
        .bind(incident.id)
        .bind(step.step_order)
        .bind(now)
        .execute(&mut *tx)
        .await
        {
            tracing::warn!(%err, incident_id = incident.id, "escalation advance failed");
            continue;
        }
        if let Err(err) = sqlx::query(
            "INSERT INTO incident_updates (incident_id, message, status, is_public) \
             VALUES ($1, $2, $3, FALSE)",
        )
        .bind(incident.id)
        .bind(format!(
            "Escalation step {}/{} ({}): notified the {} alert channel.",
            step.step_order,
            steps.len(),
            incident.policy_name,
            channel.channel_type
        ))
        .bind(&incident.status)
        .execute(&mut *tx)
        .await
        {
            tracing::warn!(%err, incident_id = incident.id, "escalation update write failed");
            continue;
        }
        let subject = format!(
            "[PulseGrid] Escalation step {}/{}: {}",
            step.step_order,
            steps.len(),
            incident.title
        );
        let body = format!(
            "[PulseGrid] Escalation step {}/{} ({}): incident \"{}\" is still open \
             and unacknowledged (monitor: {}, severity: {}).",
            step.step_order,
            steps.len(),
            incident.policy_name,
            incident.title,
            incident.monitor_name,
            incident.severity
        );
        dispatches.push((channel, subject, body, incident.id));
        results.push((
            incident.org_id,
            CheckEvents {
                webhook_events: Vec::new(),
                live_events: vec![CheckEvent {
                    name: "incident.escalated",
                    payload: json!({
                        "event": "incident.escalated",
                        "incident": {
                            "id": incident.id,
                            "title": incident.title,
                            "severity": incident.severity,
                            "status": incident.status,
                            "monitor": {"id": incident.monitor_id, "name": incident.monitor_name},
                            "heartbeat": Value::Null,
                        },
                        "escalation_step": step.step_order,
                        "timestamp": now.to_rfc3339(),
                    }),
                }],
            },
        ));
    }
    if !results.is_empty() || suppressed_any {
        if let Err(err) = tx.commit().await {
            tracing::warn!(%err, "escalation commit failed; dropping dispatches");
            return Vec::new();
        }
    }
    // Deliver after commit so a slow or failing channel can never
    // leave the escalation state half-written. Python's
    // `_send_channel_message` maps every channel type onto the shared
    // `deliver_alert_notification` ledger helper with the same
    // attempt / retry / active-hours defaults.
    for (channel, subject, body, incident_id) in dispatches {
        let payload = if channel.channel_type == "email" {
            json!({"subject": subject, "body": body})
        } else {
            json!({"text": body})
        };
        if let Err(err) = deliver_alert_notification(
            pool,
            config,
            &channel,
            "incident.escalated",
            &payload,
            Some(incident_id),
            1,
            None,
            true,
            true,
        )
        .await
        {
            tracing::warn!(%err, channel_id = channel.id, "escalation alert delivery failed");
        }
    }
    results
}

#[cfg(test)]
mod tests {
    use super::*;

    fn step(order: i32, delay: i32) -> EscalationStepRow {
        EscalationStepRow {
            step_order: order,
            delay_minutes: delay,
            alert_channel_id: 10,
        }
    }

    fn candidate(current: i32, started_offset: i64, last: Option<i64>) -> CandidateRow {
        let now = Utc::now();
        CandidateRow {
            id: 1,
            org_id: 1,
            title: "t".to_string(),
            severity: "major".to_string(),
            status: "investigating".to_string(),
            monitor_id: 1,
            current_escalation_step: current,
            last_escalated_at: last.map(|offset| now + ChronoDuration::seconds(offset)),
            started_at: now + ChronoDuration::seconds(started_offset),
            monitor_name: "m".to_string(),
            escalation_policy_id: 1,
            policy_name: "p".to_string(),
        }
    }

    #[test]
    fn next_step_picks_lowest_above_current() {
        let steps = vec![step(1, 5), step(2, 10), step(3, 20)];
        assert_eq!(next_escalation_step(&steps, 0).unwrap().step_order, 1);
        assert_eq!(next_escalation_step(&steps, 1).unwrap().step_order, 2);
        assert!(next_escalation_step(&steps, 3).is_none());
        assert!(next_escalation_step(&[], 0).is_none());
    }

    #[test]
    fn due_first_step_measured_from_started_at() {
        let now = Utc::now();
        let started_10m_ago = candidate(0, -600, None);
        assert!(escalation_step_due(&started_10m_ago, &step(1, 5), now));
        assert!(!escalation_step_due(&started_10m_ago, &step(1, 15), now));
    }

    #[test]
    fn due_later_step_measured_from_last_escalated() {
        let now = Utc::now();
        // Started long ago but previous step fired 2 minutes ago.
        let inc = candidate(1, -86_400, Some(-120));
        assert!(escalation_step_due(&inc, &step(2, 1), now));
        assert!(!escalation_step_due(&inc, &step(2, 10), now));
        // No baseline for a later step: never due.
        let no_last = candidate(1, -86_400, None);
        assert!(!escalation_step_due(&no_last, &step(2, 1), now));
        // Step already passed: never due.
        assert!(!escalation_step_due(&inc, &step(1, 0), now));
    }
}
