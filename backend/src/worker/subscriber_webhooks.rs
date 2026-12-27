//! `deliver_subscriber_webhooks` (V14.3) from `backend/app/worker.py`:
//! queued status-subscriber webhook broadcasts, oldest first, bounded
//! to 50 per cycle. Picks `channel='webhook'` rows that are `queued`
//! or due `retry_scheduled`, POSTs
//!
//! ```json
//! {"event_type": ..., "incident": {...public payload...},
//!  "status_page": <org slug>}
//! ```
//!
//! with `X-PulseGrid-Event` and `X-PulseGrid-Source:
//! status-subscription` headers, SSRF-pinned and unsigned (subscribers
//! have no signing secret; receivers verify by source/allowlist).
//!
//! Outcomes mutate the row in place: 2xx → `sent` (`delivered_at` set,
//! `attempts` incremented); retryable failure (transport error, 429,
//! 5xx) → `retry_scheduled` with the shared backoff (max 4 attempts);
//! SSRF-blocked, non-retryable or exhausted → terminal `failed`;
//! inactive subscriber → `failed` "subscriber inactive", no POST.
//! Email rows are never touched. The sweep never raises: a failure on
//! one row is logged and the rest still go out.

use chrono::{DateTime, Duration as ChronoDuration, Utc};
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool};
use tracing::{info, warn};

use crate::config::Config;
use crate::core::delivery::{
    compute_backoff_seconds, is_retryable, post_json_pinned_detailed, PinnedPostOutcome,
};

const SWEEP_LIMIT: i64 = 50;
const SUBSCRIBER_WEBHOOK_MAX_ATTEMPTS: i32 = 4;
const MAX_ERROR_LEN: usize = 500;

#[derive(Debug, FromRow)]
struct DueRow {
    id: i32,
    subscriber_id: i32,
    incident_id: i32,
    event_type: Option<String>,
    status: String,
    attempts: i32,
    next_attempt_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct SubscriberRow {
    org_id: i32,
    channel: String,
    endpoint: String,
    is_active: bool,
}

#[derive(Debug, FromRow)]
struct IncidentRow {
    id: i32,
    monitor_id: Option<i32>,
    title: String,
    severity: String,
    status: String,
    started_at: Option<DateTime<Utc>>,
    resolved_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct PublicUpdateRow {
    id: i32,
    message: String,
    status: String,
    created_at: DateTime<Utc>,
}

/// Python `truncate_to(error_message, 500)` on stored errors: `str[:500]`
/// (code points in Python, chars in Rust — identical for the ASCII
/// summaries stored here).
fn truncate_error(message: &str) -> String {
    message.chars().take(MAX_ERROR_LEN).collect()
}

/// Pure outcome decision, given the already-incremented `attempts`.
/// Returns `(status, next_attempt_at, last_error)`.
fn classify(
    now: DateTime<Utc>,
    attempts: i32,
    outcome: &PinnedPostOutcome,
) -> (&'static str, Option<DateTime<Utc>>, Option<String>) {
    match outcome {
        PinnedPostOutcome::Status(code) if (200..300).contains(code) => {
            info!("subscriber webhook delivered (HTTP {code})");
            ("sent", None, None)
        }
        PinnedPostOutcome::SsrfBlocked(message) => {
            warn!("subscriber webhook blocked by SSRF guard");
            ("failed", None, Some(truncate_error(message)))
        }
        PinnedPostOutcome::Status(code) => {
            let message = format!("HTTP {code}");
            if is_retryable(Some(*code)) && attempts < SUBSCRIBER_WEBHOOK_MAX_ATTEMPTS {
                (
                    "retry_scheduled",
                    Some(now + ChronoDuration::seconds(compute_backoff_seconds(attempts))),
                    Some(message),
                )
            } else {
                ("failed", None, Some(message))
            }
        }
        PinnedPostOutcome::Transport(message) => {
            if attempts < SUBSCRIBER_WEBHOOK_MAX_ATTEMPTS {
                (
                    "retry_scheduled",
                    Some(now + ChronoDuration::seconds(compute_backoff_seconds(attempts))),
                    Some(truncate_error(message)),
                )
            } else {
                ("failed", None, Some(truncate_error(message)))
            }
        }
    }
}

/// Public status-page shape of an incident (Python
/// `_public_incident_payload`): only public updates, ordered by
/// `created_at, id`, timestamps in RFC3339. The incident lookup is
/// org-scoped (Python relies on the FK invariant between
/// `subscriber.org_id` and `incident.org_id`).
async fn public_incident_payload(
    pool: &PgPool,
    org_id: i32,
    incident_id: i32,
) -> Result<Option<Value>, sqlx::Error> {
    let Some(incident) = sqlx::query_as::<_, IncidentRow>(
        "SELECT id, monitor_id, title, severity, status, started_at, resolved_at \
         FROM incidents WHERE id = $1 AND org_id = $2",
    )
    .bind(incident_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await?
    else {
        return Ok(None);
    };
    let monitor_name = match incident.monitor_id {
        Some(monitor_id) => sqlx::query_scalar::<_, Option<String>>(
            "SELECT name FROM monitors WHERE id = $1 AND org_id = $2",
        )
        .bind(monitor_id)
        .bind(org_id)
        .fetch_optional(pool)
        .await?
        .flatten(),
        None => None,
    };
    let updates = sqlx::query_as::<_, PublicUpdateRow>(
        "SELECT id, message, status, created_at FROM incident_updates \
         WHERE incident_id = $1 AND is_public = TRUE ORDER BY created_at, id",
    )
    .bind(incident.id)
    .fetch_all(pool)
    .await?;
    Ok(Some(json!({
        "id": incident.id,
        "monitor_id": incident.monitor_id,
        "monitor_name": monitor_name,
        "title": incident.title,
        "severity": incident.severity,
        "status": incident.status,
        "started_at": incident.started_at.map(|t| t.to_rfc3339()),
        "resolved_at": incident.resolved_at.map(|t| t.to_rfc3339()),
        "updates": updates.iter().map(|u| json!({
            "id": u.id,
            "message": u.message,
            "status": u.status,
            "created_at": u.created_at.to_rfc3339(),
        })).collect::<Vec<_>>(),
    })))
}

async fn mark_failed(pool: &PgPool, row_id: i32, error: &str) -> Result<(), sqlx::Error> {
    sqlx::query(
        "UPDATE subscriber_notifications \
         SET status = 'failed', last_error = $1, next_attempt_at = NULL WHERE id = $2",
    )
    .bind(error)
    .bind(row_id)
    .execute(pool)
    .await?;
    Ok(())
}

/// Port of `deliver_subscriber_webhooks`. Returns rows processed.
pub async fn deliver_subscriber_webhooks(pool: &PgPool, config: &Config) -> usize {
    let now = Utc::now();
    let due = match sqlx::query_as::<_, DueRow>(
        "SELECT sn.id, sn.subscriber_id, sn.incident_id, sn.event_type, sn.status, \
         sn.attempts, sn.next_attempt_at \
         FROM subscriber_notifications sn \
         JOIN status_subscribers s ON s.id = sn.subscriber_id \
         WHERE s.channel = 'webhook' \
           AND (sn.status = 'queued' \
             OR (sn.status = 'retry_scheduled' \
                 AND sn.next_attempt_at IS NOT NULL \
                 AND sn.next_attempt_at <= $1)) \
         ORDER BY sn.created_at, sn.id LIMIT $2",
    )
    .bind(now)
    .bind(SWEEP_LIMIT)
    .fetch_all(pool)
    .await
    {
        Ok(rows) => rows,
        Err(err) => {
            warn!(%err, "subscriber webhook sweep query failed");
            return 0;
        }
    };
    let mut processed = 0;
    for row in &due {
        match deliver_one(pool, config, now, row).await {
            Ok(true) => processed += 1,
            Ok(false) => {}
            Err(err) => {
                warn!(%err, delivery_id = row.id, "subscriber webhook delivery failed");
            }
        }
    }
    processed
}

/// Deliver one due row. `Ok(true)` when processed, `Ok(false)` when
/// skipped (subscriber gone / wrong channel), `Err` on database error.
async fn deliver_one(
    pool: &PgPool,
    config: &Config,
    now: DateTime<Utc>,
    row: &DueRow,
) -> Result<bool, sqlx::Error> {
    // Python-side due check too (naive/aware tolerance in SQLite; with
    // Postgres the SQL check is exact, but keep the guard cheap).
    if row.status == "retry_scheduled" {
        if let Some(next_attempt_at) = row.next_attempt_at {
            if next_attempt_at > now {
                return Ok(false);
            }
        }
    }
    let Some(subscriber) = sqlx::query_as::<_, SubscriberRow>(
        "SELECT org_id, channel, endpoint, is_active FROM status_subscribers WHERE id = $1",
    )
    .bind(row.subscriber_id)
    .fetch_optional(pool)
    .await?
    else {
        return Ok(false);
    };
    if subscriber.channel != "webhook" {
        return Ok(false);
    }
    if !subscriber.is_active {
        mark_failed(pool, row.id, "subscriber inactive").await?;
        return Ok(true);
    }
    let Some(incident) = public_incident_payload(pool, subscriber.org_id, row.incident_id).await?
    else {
        mark_failed(pool, row.id, "incident not found").await?;
        return Ok(true);
    };
    let org_slug =
        sqlx::query_scalar::<_, Option<String>>("SELECT slug FROM organizations WHERE id = $1")
            .bind(subscriber.org_id)
            .fetch_optional(pool)
            .await?
            .flatten();
    let event_type = row
        .event_type
        .as_deref()
        .filter(|value| !value.is_empty())
        .unwrap_or("incident.opened")
        .to_string();
    let payload = json!({
        "event_type": event_type,
        "incident": incident,
        "status_page": org_slug,
    });
    let attempts = row.attempts + 1;
    let outcome = post_json_pinned_detailed(
        config,
        &subscriber.endpoint,
        &[
            ("X-PulseGrid-Event", event_type.as_str()),
            ("X-PulseGrid-Source", "status-subscription"),
        ],
        &payload,
        "subscriber-webhook",
    )
    .await;
    let (status, next_attempt_at, last_error) = classify(now, attempts, &outcome);
    sqlx::query(
        "UPDATE subscriber_notifications \
         SET status = $1, attempts = $2, delivered_at = CASE WHEN $1 = 'sent' THEN $3 ELSE delivered_at END, \
             last_error = $4, next_attempt_at = $5 WHERE id = $6",
    )
    .bind(status)
    .bind(attempts)
    .bind(now)
    .bind(last_error)
    .bind(next_attempt_at)
    .bind(row.id)
    .execute(pool)
    .await?;
    Ok(true)
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::TimeZone;

    fn now() -> DateTime<Utc> {
        Utc.with_ymd_and_hms(2026, 12, 25, 12, 0, 0).unwrap()
    }

    #[test]
    fn two_xx_is_sent() {
        let (status, next, error) = classify(now(), 1, &PinnedPostOutcome::Status(200));
        assert_eq!(status, "sent");
        assert_eq!(next, None);
        assert_eq!(error, None);
    }

    #[test]
    fn retryable_status_schedules_backoff_until_max_attempts() {
        let (status, next, error) = classify(now(), 1, &PinnedPostOutcome::Status(503));
        assert_eq!(status, "retry_scheduled");
        assert_eq!(
            next,
            Some(now() + ChronoDuration::seconds(compute_backoff_seconds(1)))
        );
        assert_eq!(error.as_deref(), Some("HTTP 503"));

        let (status, next, _) = classify(now(), 4, &PinnedPostOutcome::Status(503));
        assert_eq!(status, "failed");
        assert_eq!(next, None);
    }

    #[test]
    fn non_retryable_status_fails_terminally() {
        let (status, next, error) = classify(now(), 1, &PinnedPostOutcome::Status(400));
        assert_eq!(status, "failed");
        assert_eq!(next, None);
        assert_eq!(error.as_deref(), Some("HTTP 400"));
    }

    #[test]
    fn transport_error_retries_then_fails() {
        let (status, _, _) = classify(now(), 2, &PinnedPostOutcome::Transport("Timeout: x".into()));
        assert_eq!(status, "retry_scheduled");
        let (status, next, _) =
            classify(now(), 4, &PinnedPostOutcome::Transport("Timeout: x".into()));
        assert_eq!(status, "failed");
        assert_eq!(next, None);
    }

    #[test]
    fn ssrf_blocked_is_terminal() {
        let (status, next, error) = classify(
            now(),
            1,
            &PinnedPostOutcome::SsrfBlocked("SSRFBlocked: refused".into()),
        );
        assert_eq!(status, "failed");
        assert_eq!(next, None);
        assert_eq!(error.as_deref(), Some("SSRFBlocked: refused"));
    }
}
