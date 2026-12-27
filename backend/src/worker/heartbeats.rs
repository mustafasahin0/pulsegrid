//! Heartbeat missed-check-in scan. Port of `backend/app/worker.py`
//! `check_heartbeats` (V4.1), with the Issue #121 silent-skip guard and
//! the Issue #284 two-layer race guard against the ping endpoint.
//!
//! - Overdue selection pushes distinct `(expected_interval_seconds,
//!   grace_seconds)` pairs into SQL with Python-computed cutoffs, then
//!   re-applies the `heartbeat_is_overdue` predicate in Rust.
//! - An open (non-resolved) incident for the heartbeat dedupes the scan.
//! - An org-wide maintenance window flips the state to `down` but
//!   suppresses the incident and derived alerts; a repeat scan inside
//!   such a window for an already-down heartbeat is silent (#121).
//! - The transition re-reads the baseline/interval columns and recomputes
//!   the deadline, then writes `status` through a conditional UPDATE
//!   whose `WHERE` carries the same `coalesce(last_ping_at, created_at)
//!   < cutoff` bound, so a ping landing mid-scan matches zero rows and
//!   the row is dropped (#284).
//! - One commit for all results (Python commits only when `results` is
//!   non-empty); callers dispatch webhooks/alerts/live events in fresh
//!   sessions, like `_process_monitor`.
//!
//! Never raises past the pool in a way that fails a cycle: callers
//! guard the scan.

use chrono::{DateTime, Duration as ChronoDuration, Utc};
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool, Transaction};

use crate::core::recurrence::{incident_fingerprint, record_incident_recurrence};

use super::{CheckEvent, CheckEvents};

#[derive(Debug, FromRow)]
struct HeartbeatRow {
    id: i32,
    org_id: i32,
    name: String,
    expected_interval_seconds: i64,
    grace_seconds: i64,
    status: String,
    last_ping_at: Option<DateTime<Utc>>,
    created_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct CurrentRow {
    last_ping_at: Option<DateTime<Utc>>,
    created_at: Option<DateTime<Utc>>,
    expected_interval_seconds: i64,
    grace_seconds: i64,
}

fn truncate_chars(text: &str, max: usize) -> String {
    if text.chars().count() > max {
        text.chars().take(max).collect()
    } else {
        text.to_string()
    }
}

/// Port of `heartbeat_is_overdue`: baseline is `last_ping_at` falling
/// back to `created_at`; overdue only when `baseline + span < now`
/// (strict). A missing baseline is never overdue.
fn heartbeat_is_overdue(
    last_ping_at: Option<DateTime<Utc>>,
    created_at: Option<DateTime<Utc>>,
    expected_interval_seconds: i64,
    grace_seconds: i64,
    now: DateTime<Utc>,
) -> bool {
    let Some(baseline) = last_ping_at.or(created_at) else {
        return false;
    };
    baseline + ChronoDuration::seconds(expected_interval_seconds + grace_seconds) < now
}

fn heartbeat_incident_title(name: &str) -> String {
    format!("{name} missed its check-in")
}

async fn overdue_heartbeats(
    pool: &PgPool,
    now: DateTime<Utc>,
) -> Result<Vec<HeartbeatRow>, sqlx::Error> {
    let pairs: Vec<(i64, i64)> = sqlx::query_as(
        "SELECT DISTINCT expected_interval_seconds, grace_seconds \
         FROM heartbeats WHERE is_active",
    )
    .fetch_all(pool)
    .await?;
    if pairs.is_empty() {
        return Ok(Vec::new());
    }
    let mut sql = String::from(
        "SELECT id, org_id, name, expected_interval_seconds, grace_seconds, \
         status, last_ping_at, created_at FROM heartbeats \
         WHERE is_active AND (",
    );
    let mut binds: Vec<(i64, i64, DateTime<Utc>)> = Vec::with_capacity(pairs.len());
    for (index, (expected, grace)) in pairs.iter().enumerate() {
        if index > 0 {
            sql.push_str(" OR ");
        }
        let cutoff = now - ChronoDuration::seconds(expected + grace);
        // Placeholders are positional: $1..$3N are the per-branch
        // expected/grace/cutoff triples.
        let base = index * 3 + 1;
        sql.push_str(&format!(
            "(expected_interval_seconds = ${base} AND grace_seconds = ${} \
             AND COALESCE(last_ping_at, created_at) < ${})",
            base + 1,
            base + 2
        ));
        binds.push((*expected, *grace, cutoff));
    }
    sql.push(')');
    let mut query = sqlx::query_as::<_, HeartbeatRow>(sqlx::AssertSqlSafe(sql));
    for (expected, grace, cutoff) in binds {
        query = query.bind(expected).bind(grace).bind(cutoff);
    }
    let rows = query.fetch_all(pool).await?;
    Ok(rows
        .into_iter()
        .filter(|row| {
            heartbeat_is_overdue(
                row.last_ping_at,
                row.created_at,
                row.expected_interval_seconds,
                row.grace_seconds,
                now,
            )
        })
        .collect())
}

async fn org_wide_maintenance_active(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    org_id: i32,
    now: DateTime<Utc>,
) -> Result<bool, sqlx::Error> {
    let row = sqlx::query(
        "SELECT id FROM maintenance_windows WHERE org_id = $1 AND monitor_id IS NULL \
         AND starts_at <= $2 AND ends_at >= $2 LIMIT 1",
    )
    .bind(org_id)
    .bind(now)
    .fetch_optional(&mut **tx)
    .await?;
    Ok(row.is_some())
}

/// Scan active heartbeats for missed check-ins. Returns `(org_id,
/// events)` per heartbeat with activity, committing only when at
/// least one result was produced.
pub async fn check_heartbeats(pool: &PgPool) -> Result<Vec<(i32, CheckEvents)>, sqlx::Error> {
    let now = Utc::now();
    let overdue = overdue_heartbeats(pool, now).await?;
    let mut tx = pool.begin().await?;
    let mut results: Vec<(i32, CheckEvents)> = Vec::new();
    for heartbeat in &overdue {
        let open = sqlx::query(
            "SELECT id FROM incidents WHERE heartbeat_id = $1 AND status <> 'resolved' LIMIT 1",
        )
        .bind(heartbeat.id)
        .fetch_optional(&mut *tx)
        .await?;
        if open.is_some() {
            continue; // Already down with an open incident — don't duplicate.
        }
        let maintenance_active =
            org_wide_maintenance_active(&mut tx, heartbeat.org_id, now).await?;
        if maintenance_active && heartbeat.status == "down" {
            // Issue #121: a repeat scan inside an active org-wide
            // maintenance window. No incident is owed and the state is
            // already `down`, so report nothing.
            continue;
        }
        // Issue #284 layer 1: re-read the current baseline/interval and
        // recompute the deadline. A ping that moved the baseline past
        // the deadline drops the row here.
        let Some(current) = sqlx::query_as::<_, CurrentRow>(
            "SELECT last_ping_at, created_at, expected_interval_seconds, \
             grace_seconds FROM heartbeats WHERE id = $1",
        )
        .bind(heartbeat.id)
        .fetch_optional(&mut *tx)
        .await?
        else {
            continue; // Deleted mid-scan.
        };
        let Some(baseline) = current.last_ping_at.or(current.created_at) else {
            continue;
        };
        let span = current.expected_interval_seconds + current.grace_seconds;
        if !(baseline + ChronoDuration::seconds(span) < now) {
            continue; // A ping landed after selection.
        }
        // Layer 2: conditional UPDATE against the latest committed row.
        let applied = sqlx::query(
            "UPDATE heartbeats SET status = 'down' WHERE id = $1 \
             AND COALESCE(last_ping_at, created_at) < $2",
        )
        .bind(heartbeat.id)
        .bind(now - ChronoDuration::seconds(span))
        .execute(&mut *tx)
        .await?;
        if applied.rows_affected() == 0 {
            // A ping committed between the re-read and the write.
            continue;
        }
        let heartbeat_payload = json!({ "id": heartbeat.id, "name": heartbeat.name });
        let mut events = CheckEvents::default();
        events.live_events.push(CheckEvent {
            name: "heartbeat.down",
            payload: json!({
                "event": "heartbeat.down",
                "heartbeat": heartbeat_payload,
                "timestamp": now.to_rfc3339(),
            }),
        });
        if !maintenance_active {
            let title = heartbeat_incident_title(&heartbeat.name);
            let incident_id: i32 = sqlx::query_scalar(
                "INSERT INTO incidents (org_id, heartbeat_id, title, severity, status, \
                 started_at) VALUES ($1, $2, $3, 'major', 'investigating', $4) RETURNING id",
            )
            .bind(heartbeat.org_id)
            .bind(heartbeat.id)
            .bind(truncate_chars(&title, 255))
            .bind(now)
            .fetch_one(&mut *tx)
            .await?;
            let fingerprint = incident_fingerprint(None, Some(heartbeat.id), &title);
            sqlx::query("UPDATE incidents SET fingerprint = $1 WHERE id = $2")
                .bind(&fingerprint)
                .bind(incident_id)
                .execute(&mut *tx)
                .await?;
            record_incident_recurrence(&mut tx, heartbeat.org_id, &fingerprint, &title).await;
            sqlx::query(
                "INSERT INTO incident_updates (incident_id, message, status) \
                 VALUES ($1, $2, 'investigating')",
            )
            .bind(incident_id)
            .bind(format!(
                "Missed check-in window: expected a ping every {}s (+{}s grace).",
                heartbeat.expected_interval_seconds, heartbeat.grace_seconds
            ))
            .execute(&mut *tx)
            .await?;
            let opened = CheckEvent {
                name: "incident.opened",
                payload: json!({
                    "event": "incident.opened",
                    "incident": {
                        "id": incident_id,
                        "title": title,
                        "severity": "major",
                        "status": "investigating",
                        "monitor": Value::Null,
                        "heartbeat": heartbeat_payload,
                    },
                    "timestamp": now.to_rfc3339(),
                }),
            };
            events.webhook_events.push(opened.clone());
            events.live_events.push(opened);
            events.webhook_events.push(CheckEvent {
                name: "heartbeat.missed",
                payload: json!({
                    "event": "heartbeat.missed",
                    "heartbeat": heartbeat_payload,
                    "timestamp": now.to_rfc3339(),
                }),
            });
        }
        results.push((heartbeat.org_id, events));
    }
    if results.is_empty() {
        tx.rollback().await?;
    } else {
        tx.commit().await?;
    }
    Ok(results)
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::TimeZone;

    #[test]
    fn overdue_uses_created_at_when_never_pinged() {
        let now = Utc.with_ymd_and_hms(2026, 12, 25, 12, 0, 0).unwrap();
        let created = now - ChronoDuration::seconds(61);
        assert!(heartbeat_is_overdue(None, Some(created), 60, 0, now));
        assert!(!heartbeat_is_overdue(None, Some(now), 60, 0, now));
    }

    #[test]
    fn overdue_is_strict_at_the_deadline() {
        let now = Utc.with_ymd_and_hms(2026, 12, 25, 12, 0, 0).unwrap();
        let pinged = now - ChronoDuration::seconds(60);
        // baseline + span == now is not overdue (Python `deadline < now`).
        assert!(!heartbeat_is_overdue(Some(pinged), None, 60, 0, now));
        assert!(heartbeat_is_overdue(
            Some(pinged - ChronoDuration::seconds(1)),
            None,
            60,
            0,
            now
        ));
    }

    #[test]
    fn missing_baseline_is_never_overdue() {
        let now = Utc.with_ymd_and_hms(2026, 12, 25, 12, 0, 0).unwrap();
        assert!(!heartbeat_is_overdue(None, None, 60, 0, now));
    }
}
