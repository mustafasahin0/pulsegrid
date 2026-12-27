//! Maintenance-window sweeps: recurrence materialization (V13.1) and
//! planned subscriber notices (V13.2). Port of `backend/app/worker.py`
//! `materialize_maintenance_occurrences`, `plan_maintenance_notices`,
//! `send_due_maintenance_notices` and `_deliver_maintenance_notice`,
//! reusing `crate::core::maintenance::expand_occurrences` /
//! `normalize_weekdays`.
//!
//! Parity invariants:
//!
//! - Materialization expands from `now - duration` (issue #160 anchor),
//!   sizes the limit to the horizon density, never re-inserts the template
//!   row, and is idempotent on `(parent_id, starts_at)`; invalid rules
//!   expand to nothing, warn once, and never abort the sweep.
//! - Notice planning only covers windows starting within the 7-day horizon
//!   and no more than 5 minutes in the past (`NOTICE_PAST_GRACE`); kinds
//!   whose scheduled time is past the grace cutoff are skipped, and
//!   planning is idempotent on `(window_id, kind)`.
//! - Due notices deliver one email per active email subscriber (sorted,
//!   deduped); `sent` only when every send succeeds, `skipped` when there
//!   is nobody to email or the window vanished, `failed` otherwise.

use chrono::{DateTime, Duration as ChronoDuration, Utc};
use sqlx::{FromRow, PgPool};
use tracing::warn;

use crate::config::Config;
use crate::core::delivery::send_email_alert;
use crate::core::maintenance::{expand_occurrences, normalize_weekdays, RECURRING_RECURRENCES};

const MATERIALIZE_HORIZON_DAYS: i64 = 90;
const PLAN_HORIZON_DAYS: i64 = 7;
const NOTICE_PAST_GRACE: ChronoDuration = ChronoDuration::minutes(5);
const DUE_NOTICE_LIMIT: i64 = 50;

/// `(kind, offset before window start)` in Python order.
const NOTICE_KINDS: [(&str, ChronoDuration); 3] = [
    ("reminder_24h", ChronoDuration::hours(24)),
    ("starting_1h", ChronoDuration::hours(1)),
    ("started", ChronoDuration::zero()),
];

#[derive(FromRow)]
struct TemplateRow {
    id: i32,
    org_id: i32,
    monitor_id: Option<i32>,
    title: String,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    created_by: Option<i32>,
    recurrence: String,
    recurrence_interval: i32,
    recurrence_days: Option<String>,
    recurrence_until: Option<DateTime<Utc>>,
    is_public: bool,
    notify_subscribers: bool,
}

#[derive(FromRow)]
struct WindowRow {
    id: i32,
    org_id: i32,
    monitor_id: Option<i32>,
    title: String,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
}

#[derive(FromRow)]
struct NoticeRow {
    id: i32,
    org_id: i32,
    window_id: i32,
}

/// Materialize later occurrences of recurring maintenance templates.
/// Returns the number of rows inserted; never fails the cycle.
pub async fn materialize_occurrences(pool: &PgPool) -> usize {
    let now = Utc::now();
    let horizon = now + ChronoDuration::days(MATERIALIZE_HORIZON_DAYS);
    let templates = match sqlx::query_as::<_, TemplateRow>(
        "SELECT id, org_id, monitor_id, title, starts_at, ends_at, created_by, \
         recurrence, recurrence_interval, recurrence_days, recurrence_until, \
         is_public, notify_subscribers \
         FROM maintenance_windows \
         WHERE recurrence = ANY($1) AND parent_id IS NULL",
    )
    .bind(RECURRING_RECURRENCES)
    .fetch_all(pool)
    .await
    {
        Ok(rows) => rows,
        Err(err) => {
            warn!("maintenance materialization query failed: {err}");
            return 0;
        }
    };

    let mut inserted = 0usize;
    let mut tx = match pool.begin().await {
        Ok(tx) => tx,
        Err(err) => {
            warn!("maintenance materialization transaction failed: {err}");
            return 0;
        }
    };
    for template in &templates {
        let duration = template.ends_at - template.starts_at;
        let limit = MATERIALIZE_HORIZON_DAYS as usize + duration.num_days().max(0) as usize + 2;
        let occurrences = expand_occurrences(
            template.starts_at,
            template.ends_at,
            &template.recurrence,
            template.recurrence_interval,
            template.recurrence_days.as_deref(),
            template.recurrence_until,
            Some(horizon),
            limit,
            Some(now - duration),
        );
        if occurrences.is_empty() {
            if template.recurrence == "weekly"
                && normalize_weekdays(template.recurrence_days.as_deref()).is_empty()
            {
                warn!(
                    "maintenance window {}: weekly rule has no valid weekdays; skipped",
                    template.id
                );
            }
            continue;
        }
        let existing: Vec<DateTime<Utc>> = match sqlx::query_scalar(
            "SELECT starts_at FROM maintenance_windows WHERE parent_id = $1",
        )
        .bind(template.id)
        .fetch_all(&mut *tx)
        .await
        {
            Ok(rows) => rows,
            Err(err) => {
                warn!("maintenance existing-occurrences query failed: {err}");
                continue;
            }
        };
        for (start, end) in occurrences {
            if existing.contains(&start) {
                continue;
            }
            let result = sqlx::query(
                "INSERT INTO maintenance_windows \
                 (org_id, monitor_id, title, starts_at, ends_at, created_by, \
                  recurrence, recurrence_interval, parent_id, is_public, \
                  notify_subscribers) \
                 VALUES ($1, $2, $3, $4, $5, $6, 'none', 1, $7, $8, $9) \
                 ON CONFLICT (parent_id, starts_at) DO NOTHING",
            )
            .bind(template.org_id)
            .bind(template.monitor_id)
            .bind(&template.title)
            .bind(start)
            .bind(end)
            .bind(template.created_by)
            .bind(template.id)
            .bind(template.is_public)
            .bind(template.notify_subscribers)
            .execute(&mut *tx)
            .await;
            match result {
                Ok(outcome) if outcome.rows_affected() == 1 => inserted += 1,
                Ok(_) => {}
                Err(err) => {
                    warn!("maintenance occurrence insert failed: {err}");
                }
            }
        }
    }
    if let Err(err) = tx.commit().await {
        warn!("maintenance materialization commit failed: {err}");
        return 0;
    }
    inserted
}

/// Plan subscriber notices for upcoming windows. Returns the number of
/// rows inserted; never fails the cycle.
pub async fn plan_notices(pool: &PgPool) -> usize {
    let now = Utc::now();
    let horizon = now + ChronoDuration::days(PLAN_HORIZON_DAYS);
    let grace_cutoff = now - NOTICE_PAST_GRACE;
    let windows = match sqlx::query_as::<_, WindowRow>(
        "SELECT id, org_id, monitor_id, title, starts_at, ends_at \
         FROM maintenance_windows \
         WHERE notify_subscribers = TRUE \
           AND starts_at >= $1 AND starts_at <= $2",
    )
    .bind(grace_cutoff)
    .bind(horizon)
    .fetch_all(pool)
    .await
    {
        Ok(rows) => rows,
        Err(err) => {
            warn!("maintenance notice planning query failed: {err}");
            return 0;
        }
    };

    let mut inserted = 0usize;
    let mut tx = match pool.begin().await {
        Ok(tx) => tx,
        Err(err) => {
            warn!("maintenance notice planning transaction failed: {err}");
            return 0;
        }
    };
    for window in &windows {
        let existing: Vec<String> =
            match sqlx::query_scalar("SELECT kind FROM maintenance_notices WHERE window_id = $1")
                .bind(window.id)
                .fetch_all(&mut *tx)
                .await
            {
                Ok(rows) => rows,
                Err(err) => {
                    warn!("maintenance existing-notices query failed: {err}");
                    continue;
                }
            };
        for (kind, offset) in NOTICE_KINDS {
            let scheduled_for = window.starts_at - offset;
            if existing.iter().any(|k| k == kind) || scheduled_for < grace_cutoff {
                continue;
            }
            let result = sqlx::query(
                "INSERT INTO maintenance_notices \
                 (org_id, window_id, kind, scheduled_for) \
                 VALUES ($1, $2, $3, $4) \
                 ON CONFLICT (window_id, kind) DO NOTHING",
            )
            .bind(window.org_id)
            .bind(window.id)
            .bind(kind)
            .bind(scheduled_for)
            .execute(&mut *tx)
            .await;
            match result {
                Ok(outcome) if outcome.rows_affected() == 1 => inserted += 1,
                Ok(_) => {}
                Err(err) => {
                    warn!("maintenance notice insert failed: {err}");
                }
            }
        }
    }
    if inserted > 0 {
        if let Err(err) = tx.commit().await {
            warn!("maintenance notice planning commit failed: {err}");
            return 0;
        }
    } else {
        let _ = tx.rollback().await;
    }
    inserted
}

/// Plain-text notice body. Port of `_maintenance_notice_body`.
pub fn notice_body(
    title: &str,
    monitor_name: Option<&str>,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
) -> String {
    let scope = monitor_name.unwrap_or("All monitors");
    let start_human = starts_at.format("%Y-%m-%d %H:%M");
    let end_human = ends_at.format("%Y-%m-%d %H:%M");
    format!(
        "Maintenance window: {title}\n\
         Scope: {scope}\n\
         Starts: {} ({start_human} UTC)\n\
         Ends: {} ({end_human} UTC)\n\
         \n\
         Checks keep running; incident alerts are suppressed while the\n\
         window is active.\n\
         \n\
         \u{2014} PulseGrid",
        starts_at.to_rfc3339(),
        ends_at.to_rfc3339(),
    )
}

/// Deliver one due notice; returns `(status, error_message)`. Port of
/// `_deliver_maintenance_notice`.
async fn deliver_notice(
    pool: &PgPool,
    config: &Config,
    notice: &NoticeRow,
) -> (String, Option<String>) {
    let window = sqlx::query_as::<_, WindowRow>(
        "SELECT id, org_id, monitor_id, title, starts_at, ends_at \
         FROM maintenance_windows WHERE id = $1",
    )
    .bind(notice.window_id)
    .fetch_optional(pool)
    .await
    .ok()
    .flatten();
    let Some(window) = window else {
        return ("skipped".into(), None);
    };
    let endpoints: Vec<String> = match sqlx::query_scalar(
        "SELECT endpoint FROM status_subscribers \
         WHERE org_id = $1 AND channel = 'email' AND is_active = TRUE",
    )
    .bind(notice.org_id)
    .fetch_all(pool)
    .await
    {
        Ok(rows) => rows,
        Err(err) => {
            warn!("maintenance notice subscriber query failed: {err}");
            return ("failed".into(), Some("subscriber lookup failed".into()));
        }
    };
    let mut emails: Vec<String> = endpoints
        .into_iter()
        .filter(|e| !e.trim().is_empty())
        .collect();
    emails.sort();
    emails.dedup();
    if emails.is_empty() {
        return ("skipped".into(), None);
    }
    let monitor_name = match window.monitor_id {
        Some(monitor_id) => {
            sqlx::query_scalar::<_, String>("SELECT name FROM monitors WHERE id = $1")
                .bind(monitor_id)
                .fetch_optional(pool)
                .await
                .ok()
                .flatten()
        }
        None => None,
    };
    let subject = format!("[PulseGrid] Scheduled maintenance: {}", window.title);
    let body = notice_body(
        &window.title,
        monitor_name.as_deref(),
        window.starts_at,
        window.ends_at,
    );
    let mut ok = true;
    let mut error_message: Option<String> = None;
    for email in &emails {
        let sent = send_email_alert(config, std::slice::from_ref(email), &subject, &body).await;
        if !sent {
            if error_message.is_none() {
                error_message = Some("email delivery failed".into());
            }
            ok = false;
        }
    }
    if ok {
        ("sent".into(), None)
    } else {
        ("failed".into(), error_message)
    }
}

/// Deliver pending notices whose time has come (oldest first, limit 50).
/// Returns the number of notices processed; never fails the cycle.
pub async fn send_due_notices(pool: &PgPool, config: &Config) -> usize {
    let now = Utc::now();
    let due = match sqlx::query_as::<_, NoticeRow>(
        "SELECT id, org_id, window_id \
         FROM maintenance_notices \
         WHERE status = 'pending' AND scheduled_for <= $1 \
         ORDER BY scheduled_for, id LIMIT $2",
    )
    .bind(now)
    .bind(DUE_NOTICE_LIMIT)
    .fetch_all(pool)
    .await
    {
        Ok(rows) => rows,
        Err(err) => {
            warn!("due maintenance notices query failed: {err}");
            return 0;
        }
    };
    let mut processed = 0usize;
    let mut tx = match pool.begin().await {
        Ok(tx) => tx,
        Err(err) => {
            warn!("due maintenance notices transaction failed: {err}");
            return 0;
        }
    };
    for notice in &due {
        let (status, error_message) = deliver_notice(pool, config, notice).await;
        let sent_at = (status == "sent").then_some(now);
        if let Err(err) = sqlx::query(
            "UPDATE maintenance_notices \
             SET status = $2, sent_at = $3, error_message = $4 WHERE id = $1",
        )
        .bind(notice.id)
        .bind(&status)
        .bind(sent_at)
        .bind(&error_message)
        .execute(&mut *tx)
        .await
        {
            warn!("maintenance notice stamp failed for {}: {err}", notice.id);
            continue;
        }
        processed += 1;
    }
    if processed > 0 {
        if let Err(err) = tx.commit().await {
            warn!("due maintenance notices commit failed: {err}");
            return 0;
        }
    } else {
        let _ = tx.rollback().await;
    }
    processed
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::TimeZone;

    fn at(hour: u32) -> DateTime<Utc> {
        Utc.with_ymd_and_hms(2026, 12, 25, hour, 0, 0)
            .single()
            .unwrap()
    }

    #[test]
    fn notice_body_matches_python_format() {
        let body = notice_body("DB upgrade", Some("api-1"), at(10), at(12));
        assert_eq!(
            body,
            "Maintenance window: DB upgrade\n\
             Scope: api-1\n\
             Starts: 2026-12-25T10:00:00+00:00 (2026-12-25 10:00 UTC)\n\
             Ends: 2026-12-25T12:00:00+00:00 (2026-12-25 12:00 UTC)\n\
             \n\
             Checks keep running; incident alerts are suppressed while the\n\
             window is active.\n\
             \n\
             \u{2014} PulseGrid"
        );
    }

    #[test]
    fn notice_body_org_wide_scope() {
        let body = notice_body("Core update", None, at(10), at(12));
        assert!(body.contains("Scope: All monitors\n"));
    }

    #[test]
    fn notice_kinds_offsets() {
        assert_eq!(NOTICE_KINDS[0].0, "reminder_24h");
        assert_eq!(NOTICE_KINDS[0].1, ChronoDuration::hours(24));
        assert_eq!(NOTICE_KINDS[1].0, "starting_1h");
        assert_eq!(NOTICE_KINDS[1].1, ChronoDuration::hours(1));
        assert_eq!(NOTICE_KINDS[2].0, "started");
        assert_eq!(NOTICE_KINDS[2].1, ChronoDuration::zero());
    }
}
