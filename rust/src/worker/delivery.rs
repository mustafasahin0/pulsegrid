//! Delivery of `CheckEvents` produced by `incidents::apply_check_results`:
//! webhook fan-out, alert-channel dispatch behind the silence gate, and
//! fail-open realtime publication. Port of the delivery half of
//! `backend/app/worker.py` (`fire_webhook`, `dispatch_alerts`,
//! `is_alert_silenced`) and `backend/app/core/events.py`
//! `publish_org_event`.
//!
//! Phase 7a scope: webhook + alert-channel delivery only. Subscriber
//! fan-out, routing rules, and remediation are 7b, so
//! `dispatch_alerts` here stops at the channel dispatch; silences still
//! gate it exactly as in Python.

use chrono::Utc;
use sqlx::{PgPool, Row};

use crate::config::Config;
use crate::core::delivery::{dispatch_alert_channels, fire_webhooks};

use super::CheckEvents;

const ALERT_EVENTS: [&str; 2] = ["incident.opened", "incident.resolved"];

const LIVE_EVENTS: [&str; 7] = [
    "check.completed",
    "incident.opened",
    "incident.resolved",
    "incident.updated",
    "incident.escalated",
    "heartbeat.down",
    "heartbeat.up",
];

/// Deliver every webhook event to the org's active webhooks.
pub async fn deliver_webhooks(pool: &PgPool, config: &Config, org_id: i32, events: &CheckEvents) {
    for event in &events.webhook_events {
        fire_webhooks(pool, config, org_id, event.name, &event.payload).await;
    }
}

/// The lowest-id active silence matching this alert, if any. Port of
/// `is_alert_silenced`: org-wide silences match every monitor;
/// heartbeat-style alerts (no monitor) match only org-wide ones.
/// Placeholders are numbered dynamically so the severity filter binds
/// `$3` when there is no monitor placeholder and `$4` when there is.
pub(crate) async fn silenced_silence_id<'e, E>(
    executor: E,
    org_id: i32,
    monitor_id: Option<i32>,
    severity: &str,
) -> Option<i32>
where
    E: sqlx::Executor<'e, Database = sqlx::Postgres>,
{
    let mut query = String::from(
        "SELECT id FROM alert_silences WHERE org_id = $1 AND is_active \
         AND starts_at <= $2 AND ends_at >= $2",
    );
    let mut next_placeholder = 3usize;
    match monitor_id {
        None => query.push_str(" AND monitor_id IS NULL"),
        Some(_) => {
            query.push_str(&format!(
                " AND (monitor_id = ${next_placeholder} OR monitor_id IS NULL)"
            ));
            next_placeholder += 1;
        }
    }
    if !severity.is_empty() {
        query.push_str(&format!(
            " AND (match_severity = ${next_placeholder} OR match_severity IS NULL)"
        ));
    }
    query.push_str(" ORDER BY id LIMIT 1");
    let mut builder = sqlx::query(sqlx::AssertSqlSafe(query))
        .bind(org_id)
        .bind(Utc::now());
    if let Some(id) = monitor_id {
        builder = builder.bind(id);
    }
    if !severity.is_empty() {
        builder = builder.bind(severity);
    }
    builder
        .fetch_optional(executor)
        .await
        .ok()
        .flatten()
        .and_then(|row| row.try_get::<i32, _>("id").ok())
}

/// Dispatch alert-channel notifications for `incident.opened` /
/// `incident.resolved` events, dropping (and counting) silenced ones.
pub async fn dispatch_alerts(pool: &PgPool, config: &Config, org_id: i32, events: &CheckEvents) {
    for event in &events.webhook_events {
        if !ALERT_EVENTS.contains(&event.name) {
            continue;
        }
        let incident = event.payload.get("incident");
        let incident_id = incident
            .and_then(|value| value.get("id"))
            .and_then(serde_json::Value::as_i64)
            .map(|value| value as i32);
        let monitor_id = incident
            .and_then(|value| value.get("monitor"))
            .and_then(|value| value.get("id"))
            .and_then(serde_json::Value::as_i64)
            .map(|value| value as i32);
        let severity = incident
            .and_then(|value| value.get("severity"))
            .and_then(serde_json::Value::as_str)
            .unwrap_or("");
        if let Some(silence_id) = silenced_silence_id(pool, org_id, monitor_id, severity).await {
            if let Err(err) = sqlx::query(
                "UPDATE alert_silences SET suppressed_count = suppressed_count + 1 WHERE id = $1",
            )
            .bind(silence_id)
            .execute(pool)
            .await
            {
                tracing::warn!(%err, silence_id, "failed to count suppressed alert");
            }
            tracing::info!(event = event.name, org_id, silence_id, "alert silenced");
            continue;
        }
        dispatch_alert_channels(
            pool,
            config,
            org_id,
            event.name,
            &event.payload,
            incident_id,
        )
        .await;
    }
}

/// Publish live events to the org realtime channel. Fail-open by
/// construction: Redis outages never fail a check cycle (Python's
/// `publish_org_event` never raises).
pub async fn publish_live_events(config: &Config, org_id: i32, events: &CheckEvents) {
    let live: Vec<_> = events
        .live_events
        .iter()
        .filter(|event| LIVE_EVENTS.contains(&event.name))
        .collect();
    let Some(redis_url) = config
        .redis_url
        .as_deref()
        .filter(|url| !url.trim().is_empty())
    else {
        return;
    };
    if live.is_empty() {
        return;
    }
    let client = match redis::Client::open(redis_url) {
        Ok(client) => client,
        Err(err) => {
            tracing::warn!(%err, "live event publish: redis client error");
            return;
        }
    };
    let mut connection = match client.get_multiplexed_async_connection().await {
        Ok(connection) => connection,
        Err(err) => {
            tracing::warn!(%err, "live event publish: redis connection failed");
            return;
        }
    };
    for event in live {
        let channel = format!("org:{org_id}:events");
        if let Err(err) = redis::cmd("PUBLISH")
            .arg(&channel)
            .arg(event.payload.to_string())
            .query_async::<i64>(&mut connection)
            .await
        {
            tracing::warn!(%err, "live event publish failed");
        }
    }
}
