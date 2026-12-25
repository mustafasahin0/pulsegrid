//! Incident open/resolve transitions on check results. Port of
//! `backend/app/worker.py` `apply_check_results` and
//! `_apply_ssl_warning`:
//!
//! - Row-lock the monitor (`SELECT ... FOR UPDATE`), then re-check the
//!   claim token in-transaction: a stale apply (peer took over the
//!   lease) rolls back and emits nothing; a matching claim is cleared
//!   in the same transaction.
//! - Persist one `check_results` row per region, update the monitor's
//!   last-status/latency/checked-at, always emit a `check.completed`
//: live event, and gate everything else on maintenance suppression.
//! - Down: open a `monitor_down` incident only when no open non-SSL
//!   incident exists and consecutive down cycles reach
//!   `failure_threshold`; dependency-down monitors open the incident
//!   with `suppressed_by_dependency` and no webhook events.
//! - Up: resolve open worker-opened down incidents (Issue #140/#280
//!   worker-opened predicate when the previous status was not `down`),
//!   with a `check.status_changed` webhook only on a genuine down→up.
//! - SSL: warn-threshold incidents keyed on `kind == 'ssl_warning'`
//!   (never title), opened and resolved independently of down/up.
//!
//! Never raises past the pool: callers decide claim release on error.

use chrono::{DateTime, Utc};
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool, Transaction};

use crate::core::recurrence::{incident_fingerprint, record_incident_recurrence};

use super::{
    aggregate_results, monitor_payload, CheckEvent, CheckEvents, CheckOutcome, WorkerMonitor,
};

const SSL_INCIDENT_KIND: &str = "ssl_warning";
const MONITOR_DOWN_INCIDENT_KIND: &str = "monitor_down";
const WORKER_DOWN_NOTE_PREFIX: &str = "Automated check detected DOWN: ";

fn truncate_chars(text: &str, max: usize) -> String {
    if text.chars().count() > max {
        text.chars().take(max).collect()
    } else {
        text.to_string()
    }
}

fn timestamp(checked_at: DateTime<Utc>) -> String {
    checked_at.to_rfc3339()
}

fn incident_event(
    name: &'static str,
    incident_id: i32,
    title: &str,
    severity: &str,
    status: &str,
    monitor: &WorkerMonitor,
    checked_at: DateTime<Utc>,
) -> CheckEvent {
    CheckEvent {
        name,
        payload: json!({
            "event": name,
            "incident": {
                "id": incident_id,
                "title": title,
                "severity": severity,
                "status": status,
                "monitor": monitor_payload(monitor),
            },
            "timestamp": timestamp(checked_at),
        }),
    }
}

async fn maintenance_suppresses(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    monitor: &WorkerMonitor,
    now: DateTime<Utc>,
) -> Result<bool, sqlx::Error> {
    let row = sqlx::query(
        "SELECT id FROM maintenance_windows WHERE org_id = $1 AND starts_at <= $3 \
         AND ends_at >= $3 AND (monitor_id = $2 OR monitor_id IS NULL) LIMIT 1",
    )
    .bind(monitor.org_id)
    .bind(monitor.id)
    .bind(now)
    .fetch_optional(&mut **tx)
    .await?;
    Ok(row.is_some())
}

/// Stamp-grouped consecutive down cycles, port of
/// `_consecutive_down_cycles` (limit 1000, newest first).
async fn consecutive_down_cycles(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    monitor_id: i32,
) -> Result<i64, sqlx::Error> {
    let rows = sqlx::query_as::<_, (DateTime<Utc>, String)>(
        "SELECT checked_at, status FROM check_results WHERE monitor_id = $1 \
         ORDER BY checked_at DESC, id DESC LIMIT 1000",
    )
    .bind(monitor_id)
    .fetch_all(&mut **tx)
    .await?;
    let mut count: i64 = 0;
    let mut previous_stamp: Option<DateTime<Utc>> = None;
    let mut cycle_down = false;
    for (checked_at, status) in rows {
        if let Some(previous) = previous_stamp {
            if checked_at != previous {
                if !cycle_down {
                    break;
                }
                count += 1;
                cycle_down = false;
            }
        }
        previous_stamp = Some(checked_at);
        if status == "down" {
            cycle_down = true;
        }
    }
    if cycle_down {
        count += 1;
    }
    Ok(count)
}

/// Active dependencies of this monitor that are themselves down
/// (V12.2 cascade suppression). Port of `_down_dependencies`.
async fn down_dependencies(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    monitor: &WorkerMonitor,
) -> Result<Vec<String>, sqlx::Error> {
    let names = sqlx::query_scalar::<_, String>(
        "SELECT m.name FROM monitor_dependencies md \
         JOIN monitors m ON md.depends_on_monitor_id = m.id \
         WHERE md.org_id = $1 AND md.monitor_id = $2 AND m.last_status = 'down' AND m.is_active",
    )
    .bind(monitor.org_id)
    .bind(monitor.id)
    .fetch_all(&mut **tx)
    .await?;
    Ok(names)
}

#[derive(FromRow)]
struct OpenIncidentRow {
    id: i32,
    title: String,
    severity: String,
    suppressed_by_dependency: Option<bool>,
}

async fn insert_incident(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    monitor: &WorkerMonitor,
    title: &str,
    kind: &str,
    severity: &str,
    started_at: DateTime<Utc>,
    suppressed_by_dependency: Option<bool>,
) -> Result<i32, sqlx::Error> {
    sqlx::query_scalar::<_, i32>(
        "INSERT INTO incidents (org_id, monitor_id, title, kind, severity, status, \
         started_at, suppressed_by_dependency) VALUES ($1, $2, $3, $4, $5, 'investigating', $6, $7) \
         RETURNING id",
    )
    .bind(monitor.org_id)
    .bind(monitor.id)
    .bind(truncate_chars(title, 255))
    .bind(kind)
    .bind(severity)
    .bind(started_at)
    .bind(suppressed_by_dependency)
    .fetch_one(&mut **tx)
    .await
}

/// Stamp the fingerprint, record recurrence, and write the opening
/// incident update. `record_incident_recurrence` does not stamp the
/// incidents row itself, so the UPDATE must happen first.
async fn finalize_open_incident(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    monitor: &WorkerMonitor,
    incident_id: i32,
    title: &str,
    update_message: &str,
) -> Result<(), sqlx::Error> {
    let fingerprint = incident_fingerprint(Some(monitor.id), None, title);
    sqlx::query("UPDATE incidents SET fingerprint = $1 WHERE id = $2")
        .bind(&fingerprint)
        .bind(incident_id)
        .execute(&mut **tx)
        .await?;
    record_incident_recurrence(&mut *tx, monitor.org_id, &fingerprint, title).await;
    sqlx::query(
        "INSERT INTO incident_updates (incident_id, message, is_public, status) \
         VALUES ($1, $2, TRUE, 'investigating')",
    )
    .bind(incident_id)
    .bind(update_message)
    .execute(&mut **tx)
    .await?;
    Ok(())
}

async fn resolve_incident(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    incident: &OpenIncidentRow,
    message: &str,
    resolved_at: DateTime<Utc>,
) -> Result<(), sqlx::Error> {
    sqlx::query("UPDATE incidents SET status = 'resolved', resolved_at = $2 WHERE id = $1")
        .bind(incident.id)
        .bind(resolved_at)
        .execute(&mut **tx)
        .await?;
    sqlx::query(
        "INSERT INTO incident_updates (incident_id, message, is_public, status) \
         VALUES ($1, $2, TRUE, 'resolved')",
    )
    .bind(incident.id)
    .bind(message)
    .execute(&mut **tx)
    .await?;
    Ok(())
}

async fn apply_ssl_warning(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    monitor: &WorkerMonitor,
    aggregate: &CheckOutcome,
    checked_at: DateTime<Utc>,
    events: &mut CheckEvents,
) -> Result<(), sqlx::Error> {
    let Some(days) = aggregate.ssl_expiry_days else {
        return Ok(());
    };
    let Some(warn) = monitor.ssl_expiry_warn_days.filter(|warn| *warn != 0) else {
        return Ok(());
    };
    let title = format!("{}: SSL certificate expiring soon", monitor.name);
    if days < warn {
        let existing = sqlx::query_scalar::<_, i32>(
            "SELECT id FROM incidents WHERE monitor_id = $1 AND status != 'resolved' \
             AND kind = $2 LIMIT 1",
        )
        .bind(monitor.id)
        .bind(SSL_INCIDENT_KIND)
        .fetch_optional(&mut **tx)
        .await?;
        if existing.is_some() {
            return Ok(());
        }
        let incident_id = insert_incident(
            tx,
            monitor,
            &title,
            SSL_INCIDENT_KIND,
            "minor",
            checked_at,
            None,
        )
        .await?;
        finalize_open_incident(
            tx,
            monitor,
            incident_id,
            &title,
            &format!(
                "Automated TLS inspection: certificate expires in {days} day(s) \
                 (warning threshold: {warn} days)."
            ),
        )
        .await?;
        let event = incident_event(
            "incident.opened",
            incident_id,
            &title,
            "minor",
            "investigating",
            monitor,
            checked_at,
        );
        events.webhook_events.push(event.clone());
        events.live_events.push(event);
    } else {
        let open = sqlx::query_as::<_, OpenIncidentRow>(
            "SELECT id, title, severity, suppressed_by_dependency FROM incidents \
             WHERE monitor_id = $1 AND status != 'resolved' AND kind = $2",
        )
        .bind(monitor.id)
        .bind(SSL_INCIDENT_KIND)
        .fetch_all(&mut **tx)
        .await?;
        for incident in &open {
            resolve_incident(
                tx,
                incident,
                &format!(
                    "Certificate renewed or validity restored to {days} day(s); \
                     warning auto-resolved."
                ),
                checked_at,
            )
            .await?;
            let event = incident_event(
                "incident.resolved",
                incident.id,
                &incident.title,
                &incident.severity,
                "resolved",
                monitor,
                checked_at,
            );
            events.webhook_events.push(event.clone());
            events.live_events.push(event);
        }
    }
    Ok(())
}

pub async fn apply_check_results(
    pool: &PgPool,
    monitor: &WorkerMonitor,
    results: Vec<(String, CheckOutcome, DateTime<Utc>)>,
    claim_token: Option<&str>,
) -> Result<CheckEvents, sqlx::Error> {
    let mut tx = pool.begin().await?;
    let locked = sqlx::query("SELECT id FROM monitors WHERE id = $1 FOR UPDATE")
        .bind(monitor.id)
        .fetch_optional(&mut *tx)
        .await?;
    if locked.is_none() {
        tx.rollback().await?;
        return Ok(CheckEvents::default());
    }
    if let Some(token) = claim_token {
        let current = sqlx::query_scalar::<_, Option<String>>(
            "SELECT claim_token FROM monitors WHERE id = $1 FOR UPDATE",
        )
        .bind(monitor.id)
        .fetch_optional(&mut *tx)
        .await?
        .flatten();
        if current.as_deref() != Some(token) {
            // A peer took over the lease after this check ran: drop the
            // stale apply entirely.
            tx.rollback().await?;
            return Ok(CheckEvents::default());
        }
        sqlx::query(
            "UPDATE monitors SET claim_token = NULL, claim_worker_id = NULL, \
             claim_expires_at = NULL WHERE id = $1",
        )
        .bind(monitor.id)
        .execute(&mut *tx)
        .await?;
    }
    let previous_status = monitor.last_status.clone();
    let refs: Vec<(String, &CheckOutcome, DateTime<Utc>)> = results
        .iter()
        .map(|(region, outcome, checked_at)| (region.clone(), outcome, *checked_at))
        .collect();
    let aggregate = aggregate_results(&refs);
    let checked_at = results
        .iter()
        .map(|(_, _, checked_at)| *checked_at)
        .max()
        .unwrap_or_else(Utc::now);
    sqlx::query(
        "UPDATE monitors SET last_status = $2, last_latency_ms = $3, last_checked_at = $4 \
         WHERE id = $1",
    )
    .bind(monitor.id)
    .bind(aggregate.status)
    .bind(aggregate.latency_ms)
    .bind(checked_at)
    .execute(&mut *tx)
    .await?;
    for (region, outcome, checked_at) in &results {
        sqlx::query(
            "INSERT INTO check_results (monitor_id, status, region, latency_ms, status_code, \
             error_message, assertion_error, ssl_expiry_days, checked_at) \
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9)",
        )
        .bind(monitor.id)
        .bind(outcome.status)
        .bind(region)
        .bind(outcome.latency_ms)
        .bind(outcome.status_code)
        .bind(&outcome.error_message)
        .bind(
            outcome
                .assertion_error
                .as_deref()
                .map(|text| truncate_chars(text, 500)),
        )
        .bind(outcome.ssl_expiry_days)
        .bind(*checked_at)
        .execute(&mut *tx)
        .await?;
    }
    let mut events = CheckEvents::default();
    events.live_events.push(CheckEvent {
        name: "check.completed",
        payload: json!({
            "event": "check.completed",
            "monitor": monitor_payload(monitor),
            "status": aggregate.status,
            "latency_ms": aggregate.latency_ms,
            "status_code": aggregate.status_code,
            "error": aggregate.error_message,
            "assertion_error": aggregate.assertion_error,
            "timestamp": timestamp(checked_at),
        }),
    });
    if maintenance_suppresses(&mut tx, monitor, checked_at).await? {
        tx.commit().await?;
        return Ok(events);
    }
    match aggregate.status {
        "down" => {
            let threshold = monitor.failure_threshold.unwrap_or(1).max(1);
            let open_exists = sqlx::query_scalar::<_, i32>(
                "SELECT id FROM incidents WHERE monitor_id = $1 AND status != 'resolved' \
                 AND (kind IS NULL OR kind != $2) LIMIT 1",
            )
            .bind(monitor.id)
            .bind(SSL_INCIDENT_KIND)
            .fetch_optional(&mut *tx)
            .await?;
            if open_exists.is_none() {
                let failures = consecutive_down_cycles(&mut tx, monitor.id).await?;
                if failures >= threshold as i64 {
                    let dependencies = down_dependencies(&mut tx, monitor).await?;
                    let suppressed_by_dependency = if dependencies.is_empty() {
                        None
                    } else {
                        Some(true)
                    };
                    let title = format!("{} is down", monitor.name);
                    let incident_id = insert_incident(
                        &mut tx,
                        monitor,
                        &title,
                        MONITOR_DOWN_INCIDENT_KIND,
                        "major",
                        checked_at,
                        suppressed_by_dependency,
                    )
                    .await?;
                    let competitor = sqlx::query_scalar::<_, i32>(
                        "SELECT id FROM incidents WHERE monitor_id = $1 AND status != 'resolved' \
                         AND (kind IS NULL OR kind != $3) AND id != $2 LIMIT 1",
                    )
                    .bind(monitor.id)
                    .bind(incident_id)
                    .bind(SSL_INCIDENT_KIND)
                    .fetch_optional(&mut *tx)
                    .await?;
                    if competitor.is_none() {
                        let mut message = format!(
                            "{WORKER_DOWN_NOTE_PREFIX}{}",
                            aggregate
                                .error_message
                                .as_deref()
                                .unwrap_or("unhealthy response")
                        );
                        if threshold > 1 {
                            message.push_str(&format!(
                                " (confirmed after {failures} consecutive failed checks)"
                            ));
                        }
                        if !dependencies.is_empty() {
                            let mut sorted = dependencies.clone();
                            sorted.sort();
                            message.push_str(&format!(
                                " (suppressed: upstream dependency {} is down — alerts, webhooks and remediation skipped)",
                                sorted.join(", ")
                            ));
                        }
                        finalize_open_incident(&mut tx, monitor, incident_id, &title, &message)
                            .await?;
                        if suppressed_by_dependency != Some(true) {
                            events.webhook_events.push(CheckEvent {
                                name: "check.status_changed",
                                payload: json!({
                                    "event": "check.status_changed",
                                    "monitor": monitor_payload(monitor),
                                    "previous_status": previous_status,
                                    "status": "down",
                                    "latency_ms": aggregate.latency_ms,
                                    "status_code": aggregate.status_code,
                                    "error": aggregate.error_message,
                                    "incident_id": incident_id,
                                    "timestamp": timestamp(checked_at),
                                }),
                            });
                            let opened = incident_event(
                                "incident.opened",
                                incident_id,
                                &title,
                                "major",
                                "investigating",
                                monitor,
                                checked_at,
                            );
                            events.webhook_events.push(opened.clone());
                            events.live_events.push(opened);
                        } else {
                            events.live_events.push(incident_event(
                                "incident.opened",
                                incident_id,
                                &title,
                                "major",
                                "investigating",
                                monitor,
                                checked_at,
                            ));
                        }
                    } else {
                        sqlx::query("DELETE FROM incidents WHERE id = $1")
                            .bind(incident_id)
                            .execute(&mut *tx)
                            .await?;
                    }
                }
            }
        }
        "up" => {
            let mut query = String::from(
                "SELECT id, title, severity, suppressed_by_dependency FROM incidents \
                 WHERE monitor_id = $1 AND status != 'resolved' \
                 AND (kind IS NULL OR kind != 'ssl_warning')",
            );
            if previous_status.as_deref() != Some("down") {
                // Issue #140/#280: only incidents this worker opened.
                query.push_str(
                    " AND (kind = 'monitor_down' OR (kind IS NULL AND EXISTS (SELECT 1 \
                     FROM incident_updates iu WHERE iu.incident_id = incidents.id \
                     AND iu.message LIKE 'Automated check detected DOWN: %')))",
                );
            }
            let open = sqlx::query_as::<_, OpenIncidentRow>(sqlx::AssertSqlSafe(query))
                .bind(monitor.id)
                .fetch_all(&mut *tx)
                .await?;
            let suppressed_resolve = open
                .iter()
                .any(|incident| incident.suppressed_by_dependency == Some(true));
            for incident in &open {
                resolve_incident(
                    &mut tx,
                    incident,
                    "Monitor recovered; incident auto-resolved.",
                    checked_at,
                )
                .await?;
                let event = incident_event(
                    "incident.resolved",
                    incident.id,
                    &incident.title,
                    &incident.severity,
                    "resolved",
                    monitor,
                    checked_at,
                );
                if !suppressed_resolve {
                    events.webhook_events.push(event.clone());
                }
                events.live_events.push(event);
            }
            if !suppressed_resolve && previous_status.as_deref() == Some("down") {
                events.webhook_events.push(CheckEvent {
                    name: "check.status_changed",
                    payload: json!({
                        "event": "check.status_changed",
                        "monitor": monitor_payload(monitor),
                        "previous_status": previous_status,
                        "status": "up",
                        "latency_ms": aggregate.latency_ms,
                        "status_code": aggregate.status_code,
                        "error": Value::Null,
                        "timestamp": timestamp(checked_at),
                    }),
                });
            }
        }
        _ => {}
    }
    apply_ssl_warning(&mut tx, monitor, &aggregate, checked_at, &mut events).await?;
    tx.commit().await?;
    Ok(events)
}
