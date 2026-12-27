//! Due-delivery retry sweeps: `retry_due_webhook_deliveries` (V14.1)
//! and `retry_due_notifications` (V14.2) from `backend/app/worker.py`.
//!
//! Both sweeps re-fire the *stored* payload verbatim as a new attempt
//! row (`attempt + 1`, same `group_id`) through the shared delivery
//! primitives, so the recomputed webhook signature covers identical
//! bytes and slack URLs are re-read from the channel's current config.
//! Rows already superseded by a higher attempt in their group are
//! skipped, so a scheduled row is never fired twice. A webhook endpoint
//! that is inactive (or gone) when its retry comes due yields a terminal
//! `dead` attempt row ("endpoint inactive") and no POST; a notification
//! channel that was deleted or is inactive at retry time dead-letters
//! the notification (terminal `dead` row, no send), as does a channel
//! whose config became invalid. Retries ignore active-hours gates
//! (V15.3: retries complete an already-ledgered notification).
//!
//! Sweeps never raise: a failure on one delivery is logged and the rest
//! still go out. Each returns the number of deliveries processed.

use chrono::{DateTime, Utc};
use serde_json::Value;
use sqlx::{FromRow, PgPool};
use tracing::warn;
use uuid::Uuid;

use crate::config::Config;
use crate::core::delivery::{
    deliver_alert_notification, deliver_webhook, AlertChannelRow, WebhookEndpointRow,
};

const RETRY_LIMIT: i64 = 50;

#[derive(Debug, FromRow)]
struct ScheduledWebhook {
    id: i32,
    endpoint_id: i32,
    event_type: String,
    payload_json: String,
    attempt: i32,
    group_id: Option<String>,
}

#[derive(Debug, FromRow)]
struct ScheduledNotification {
    id: i32,
    org_id: i32,
    channel_id: Option<i32>,
    incident_id: Option<i32>,
    channel_type: String,
    event_type: String,
    payload_json: String,
    attempt: i32,
    group_id: Option<String>,
}

/// `max(int(scheduled.attempt or 1), 1)` in Python.
fn retry_attempt(scheduled_attempt: i32) -> i32 {
    scheduled_attempt.max(1)
}

/// `scheduled.group_id or str(uuid.uuid4())` in Python.
fn retry_group_id(group_id: Option<&str>) -> String {
    group_id
        .filter(|id| !id.is_empty())
        .map(str::to_string)
        .unwrap_or_else(|| Uuid::new_v4().to_string())
}

/// Due webhook deliveries: oldest first, bounded to 50, excluding rows
/// already superseded by a higher attempt in their group.
async fn due_webhook_deliveries(pool: &PgPool, now: DateTime<Utc>) -> Vec<ScheduledWebhook> {
    match sqlx::query_as::<_, ScheduledWebhook>(
        "SELECT id, endpoint_id, event_type, payload_json, attempt, group_id \
         FROM webhook_deliveries \
         WHERE next_attempt_at IS NOT NULL \
           AND next_attempt_at <= $1 \
           AND status NOT IN ('delivered', 'dead') \
           AND NOT EXISTS ( \
               SELECT 1 FROM webhook_deliveries later \
               WHERE later.group_id = webhook_deliveries.group_id \
                 AND webhook_deliveries.group_id IS NOT NULL \
                 AND later.attempt > webhook_deliveries.attempt \
           ) \
         ORDER BY next_attempt_at, id LIMIT $2",
    )
    .bind(now)
    .bind(RETRY_LIMIT)
    .fetch_all(pool)
    .await
    {
        Ok(rows) => rows,
        Err(err) => {
            warn!(%err, "webhook retry sweep query failed");
            Vec::new()
        }
    }
}

/// Due notification deliveries: same shape and ordering as the webhook
/// sweep, over `notification_deliveries`.
async fn due_notifications(pool: &PgPool, now: DateTime<Utc>) -> Vec<ScheduledNotification> {
    match sqlx::query_as::<_, ScheduledNotification>(
        "SELECT id, org_id, channel_id, incident_id, channel_type, event_type, \
         payload_json, attempt, group_id \
         FROM notification_deliveries \
         WHERE next_attempt_at IS NOT NULL \
           AND next_attempt_at <= $1 \
           AND status NOT IN ('delivered', 'dead') \
           AND NOT EXISTS ( \
               SELECT 1 FROM notification_deliveries later \
               WHERE later.group_id = notification_deliveries.group_id \
                 AND notification_deliveries.group_id IS NOT NULL \
                 AND later.attempt > notification_deliveries.attempt \
           ) \
         ORDER BY next_attempt_at, id LIMIT $2",
    )
    .bind(now)
    .bind(RETRY_LIMIT)
    .fetch_all(pool)
    .await
    {
        Ok(rows) => rows,
        Err(err) => {
            warn!(%err, "notification retry sweep query failed");
            Vec::new()
        }
    }
}

/// Failure modes of one retry: a database error, or the delivery
/// primitive itself failing (Python's per-delivery `except` logs and
/// continues; nothing is rolled back because each primitive commits
/// its own ledger row).
enum RetryError {
    Sql(sqlx::Error),
    Delivery,
}

impl std::fmt::Display for RetryError {
    fn fmt(&self, f: &mut std::fmt::Formatter<'_>) -> std::fmt::Result {
        match self {
            Self::Sql(err) => write!(f, "{err}"),
            Self::Delivery => write!(f, "delivery failed"),
        }
    }
}

/// Port of `retry_due_webhook_deliveries`. Returns deliveries processed.
pub async fn retry_due_webhook_deliveries(pool: &PgPool, config: &Config) -> usize {
    let now = Utc::now();
    let mut processed = 0;
    for scheduled in due_webhook_deliveries(pool, now).await {
        match retry_webhook(pool, config, &scheduled).await {
            Ok(()) => processed += 1,
            Err(err) => {
                warn!(%err, delivery_id = scheduled.id, "webhook retry failed");
            }
        }
    }
    processed
}

/// Retry one scheduled webhook delivery.
async fn retry_webhook(
    pool: &PgPool,
    config: &Config,
    scheduled: &ScheduledWebhook,
) -> Result<(), RetryError> {
    let attempt = retry_attempt(scheduled.attempt) + 1;
    let group_id = retry_group_id(scheduled.group_id.as_deref());
    let hook =
        sqlx::query_as::<_, WebhookEndpointRow>("SELECT * FROM webhook_endpoints WHERE id = $1")
            .bind(scheduled.endpoint_id)
            .fetch_optional(pool)
            .await
            .map_err(RetryError::Sql)?;
    match hook {
        // Endpoint row is gone (its deliveries normally cascade away
        // with it); dead-letter the scheduled row in place rather than
        // inserting an orphan attempt row.
        None => {
            sqlx::query(
                "UPDATE webhook_deliveries \
                 SET group_id = $1, status = 'dead', success = FALSE, \
                     error_message = 'endpoint inactive', next_attempt_at = NULL \
                 WHERE id = $2",
            )
            .bind(&group_id)
            .bind(scheduled.id)
            .execute(pool)
            .await
            .map_err(RetryError::Sql)?;
            Ok(())
        }
        Some(hook) if !hook.is_active => {
            sqlx::query(
                "INSERT INTO webhook_deliveries \
                 (endpoint_id, event_type, payload_json, attempt, group_id, \
                  status, success, error_message) \
                 VALUES ($1, $2, $3, $4, $5, 'dead', FALSE, 'endpoint inactive')",
            )
            .bind(scheduled.endpoint_id)
            .bind(&scheduled.event_type)
            .bind(&scheduled.payload_json)
            .bind(attempt)
            .bind(&group_id)
            .execute(pool)
            .await
            .map_err(RetryError::Sql)?;
            Ok(())
        }
        Some(hook) => {
            if deliver_webhook(
                pool,
                config,
                &hook,
                &scheduled.event_type,
                &scheduled.payload_json,
                attempt,
                Some(&group_id),
                true,
            )
            .await
            .is_err()
            {
                return Err(RetryError::Delivery);
            }
            // Python stamps the generated group_id onto the scheduled
            // row in the same commit as the new attempt row.
            if scheduled.group_id.is_none() {
                sqlx::query("UPDATE webhook_deliveries SET group_id = $1 WHERE id = $2")
                    .bind(&group_id)
                    .bind(scheduled.id)
                    .execute(pool)
                    .await
                    .map_err(RetryError::Sql)?;
            }
            Ok(())
        }
    }
}

/// Write a terminal `dead` attempt for a scheduled notification row.
/// `channel_id` may be reset to NULL first (channel gone, Python sets
/// `scheduled.channel_id = None` before dead-lettering).
async fn dead_notification_attempt(
    pool: &PgPool,
    scheduled: &ScheduledNotification,
    attempt: i32,
    group_id: &str,
    error_message: &str,
    channel_id: Option<i32>,
) -> Result<(), RetryError> {
    let mut tx = pool.begin().await.map_err(RetryError::Sql)?;
    sqlx::query("UPDATE notification_deliveries SET group_id = $1 WHERE id = $2")
        .bind(group_id)
        .bind(scheduled.id)
        .execute(&mut *tx)
        .await
        .map_err(RetryError::Sql)?;
    sqlx::query(
        "INSERT INTO notification_deliveries \
         (org_id, channel_id, incident_id, channel_type, event_type, status, \
          attempt, group_id, error_message, payload_json) \
         VALUES ($1, $2, $3, $4, $5, 'dead', $6, $7, $8, $9)",
    )
    .bind(scheduled.org_id)
    .bind(channel_id)
    .bind(scheduled.incident_id)
    .bind(&scheduled.channel_type)
    .bind(&scheduled.event_type)
    .bind(attempt)
    .bind(group_id)
    .bind(error_message)
    .bind(&scheduled.payload_json)
    .execute(&mut *tx)
    .await
    .map_err(RetryError::Sql)?;
    tx.commit().await.map_err(RetryError::Sql)?;
    Ok(())
}

/// Port of `retry_due_notifications`. Returns deliveries processed.
pub async fn retry_due_notifications(pool: &PgPool, config: &Config) -> usize {
    let now = Utc::now();
    let mut processed = 0;
    for scheduled in due_notifications(pool, now).await {
        match retry_notification(pool, config, &scheduled).await {
            Ok(()) => processed += 1,
            Err(err) => {
                warn!(%err, delivery_id = scheduled.id, "notification retry failed");
            }
        }
    }
    processed
}

/// Retry one scheduled notification delivery (including dead-letter
/// paths). `Err` when the retry failed and must be logged.
async fn retry_notification(
    pool: &PgPool,
    config: &Config,
    scheduled: &ScheduledNotification,
) -> Result<(), RetryError> {
    let attempt = retry_attempt(scheduled.attempt) + 1;
    let group_id = retry_group_id(scheduled.group_id.as_deref());
    let Some(channel_id) = scheduled.channel_id else {
        dead_notification_attempt(pool, scheduled, attempt, &group_id, "channel deleted", None)
            .await?;
        return Ok(());
    };
    let Some(channel) =
        sqlx::query_as::<_, AlertChannelRow>("SELECT * FROM alert_channels WHERE id = $1")
            .bind(channel_id)
            .fetch_optional(pool)
            .await
            .map_err(RetryError::Sql)?
    else {
        // Channel row is gone: null the reference first, as Python
        // does, so the dead row carries no dangling channel_id.
        sqlx::query("UPDATE notification_deliveries SET channel_id = NULL WHERE id = $1")
            .bind(scheduled.id)
            .execute(pool)
            .await
            .map_err(RetryError::Sql)?;
        dead_notification_attempt(pool, scheduled, attempt, &group_id, "channel deleted", None)
            .await?;
        return Ok(());
    };
    if !channel.is_active {
        dead_notification_attempt(
            pool,
            scheduled,
            attempt,
            &group_id,
            "channel inactive",
            Some(channel_id),
        )
        .await?;
        return Ok(());
    }
    // Invalid stored JSON degrades to `{}` (Python parity).
    let stored = serde_json::from_str::<Value>(&scheduled.payload_json)
        .ok()
        .filter(Value::is_object)
        .unwrap_or_else(|| Value::Object(serde_json::Map::new()));
    let result = match deliver_alert_notification(
        pool,
        config,
        &channel,
        &scheduled.event_type,
        &stored,
        scheduled.incident_id,
        attempt,
        Some(&group_id),
        true,
        // V15.3: retries complete an already-ledgered notification —
        // active hours gate new dispatches only, never retries.
        false,
    )
    .await
    {
        Ok(result) => result,
        Err(_) => return Err(RetryError::Delivery),
    };
    if result.is_none() {
        dead_notification_attempt(
            pool,
            scheduled,
            attempt,
            &group_id,
            "channel configuration invalid",
            Some(channel_id),
        )
        .await?;
    } else if scheduled.group_id.is_none() {
        // Python stamps the generated group_id onto the scheduled row
        // in the same commit as the new attempt row.
        sqlx::query("UPDATE notification_deliveries SET group_id = $1 WHERE id = $2")
            .bind(&group_id)
            .bind(scheduled.id)
            .execute(pool)
            .await
            .map_err(RetryError::Sql)?;
    }
    Ok(())
}
