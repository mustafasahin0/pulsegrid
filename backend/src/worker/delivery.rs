//! Delivery of `CheckEvents` produced by `incidents::apply_check_results`:
//! webhook fan-out, alert dispatch (silence gate, status-subscriber
//! fan-out and notify, routing-rule dispatch, alert-channel fan-out),
//! and fail-open realtime publication. Port of the delivery half of
//! `backend/app/worker.py` (`fire_webhook`, `dispatch_alerts`,
//! `fan_out_incident_notifications`, `_notify_status_subscribers`,
//! `_dispatch_routing_rules`, `is_alert_silenced`) and
//! `backend/app/core/events.py` `publish_org_event`. Remediation runs
//! from the same events in `loop_::process_monitor` (Python's
//! `run_remediation_from_events`), after `dispatch_alerts`.

use chrono::Utc;
use serde_json::Value;
use sqlx::{FromRow, PgPool, Row};

use crate::config::Config;
use crate::core::delivery::{
    alert_subject_and_body, dispatch_alert_channels, fire_webhooks, post_json_pinned,
    send_email_alert, PostOutcome,
};
use crate::core::routing::{rules_firing, RuleMatchInput};

use super::{CheckEvent, CheckEvents};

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

/// Queue one broadcast row per (active subscriber, incident) (V6.3).
/// Port of `fan_out_incident_notifications`. Best-effort; commits itself.
async fn fan_out_incident_notifications(pool: &PgPool, org_id: i32, incident_ids: &[i32]) {
    if incident_ids.is_empty() {
        return;
    }
    let subscriber_ids: Vec<i32> =
        sqlx::query_scalar("SELECT id FROM status_subscribers WHERE org_id = $1 AND is_active")
            .bind(org_id)
            .fetch_all(pool)
            .await
            .unwrap_or_default();
    if subscriber_ids.is_empty() {
        return;
    }
    let mut tx = match pool.begin().await {
        Ok(tx) => tx,
        Err(err) => {
            tracing::warn!(%err, org_id, "subscriber fan-out transaction failed");
            return;
        }
    };
    for &subscriber_id in &subscriber_ids {
        for &incident_id in incident_ids {
            if let Err(err) = sqlx::query(
                "INSERT INTO subscriber_notifications \
                 (subscriber_id, incident_id, event_type) \
                 VALUES ($1, $2, 'incident.opened')",
            )
            .bind(subscriber_id)
            .bind(incident_id)
            .execute(&mut *tx)
            .await
            {
                tracing::warn!(%err, "subscriber fan-out insert failed");
            }
        }
    }
    if let Err(err) = tx.commit().await {
        tracing::warn!(%err, org_id, "subscriber fan-out commit failed");
    }
}

/// Stamp queued email-channel broadcast rows for these incidents.
/// Port of `_mark_subscriber_notifications`; webhook rows and anything
/// already delivered are left alone.
async fn mark_subscriber_notifications(pool: &PgPool, incident_ids: &[i32], status: &str) {
    if incident_ids.is_empty() {
        return;
    }
    if let Err(err) = sqlx::query(
        "UPDATE subscriber_notifications SET status = $1 \
         WHERE incident_id = ANY($2) AND status = 'queued' \
         AND subscriber_id IN (SELECT id FROM status_subscribers WHERE channel = 'email')",
    )
    .bind(status)
    .bind(incident_ids)
    .execute(pool)
    .await
    {
        tracing::warn!(%err, "subscriber notification stamp failed");
    }
}

/// Email active public status-page subscribers about incident events.
/// Port of `_notify_status_subscribers` (issue #158: one email per
/// recipient, never a shared `To:` list). Stamps the queued email
/// broadcast rows for `incident.opened` events only.
async fn notify_status_subscribers(
    pool: &PgPool,
    config: &Config,
    org_id: i32,
    delivered: &[&CheckEvent],
) {
    let endpoints: Vec<(String, String)> = sqlx::query_as(
        "SELECT channel, endpoint FROM status_subscribers \
         WHERE org_id = $1 AND is_active",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .unwrap_or_default();
    let mut emails: Vec<String> = endpoints
        .into_iter()
        .filter(|(channel, _)| channel == "email")
        .map(|(_, endpoint)| endpoint)
        .filter(|endpoint| !endpoint.trim().is_empty())
        .collect();
    if emails.is_empty() {
        return;
    }
    emails.sort();
    emails.dedup();
    let slug: Option<String> = sqlx::query_scalar("SELECT slug FROM organizations WHERE id = $1")
        .bind(org_id)
        .fetch_optional(pool)
        .await
        .ok()
        .flatten();
    let suffix = match &slug {
        Some(slug) => format!("\n\nView the status page: /status/{slug}"),
        None => String::new(),
    };
    for event in delivered {
        let (subject, body) = alert_subject_and_body(event.name, &event.payload);
        let mut sent = true;
        for email in &emails {
            if !send_email_alert(
                config,
                std::slice::from_ref(email),
                &subject,
                &format!("{body}{suffix}"),
            )
            .await
            {
                sent = false;
            }
        }
        if event.name != "incident.opened" {
            continue;
        }
        let Some(incident_id) = event
            .payload
            .get("incident")
            .and_then(|value| value.get("id"))
            .and_then(Value::as_i64)
            .map(|value| value as i32)
        else {
            continue;
        };
        mark_subscriber_notifications(pool, &[incident_id], if sent { "sent" } else { "failed" })
            .await;
    }
}

#[derive(FromRow)]
struct RoutingRuleRow {
    id: i32,
    is_active: bool,
    match_severity: Option<String>,
    match_tag: Option<String>,
    target_channel: String,
    target_config_json: String,
}

/// The tags of an incident's monitor, `[]` when it has none. Port of
/// `_monitor_tags`: the monitor row is re-read scoped to `org_id`, so a
/// monitor-less incident or another tenant's monitor yields `[]`.
async fn monitor_tags(pool: &PgPool, org_id: i32, incident: &Value) -> Vec<String> {
    let Some(monitor_id) = incident
        .get("monitor")
        .and_then(|value| value.get("id"))
        .and_then(Value::as_i64)
    else {
        return Vec::new();
    };
    let tags_json: Option<String> =
        sqlx::query_scalar("SELECT tags_json FROM monitors WHERE id = $1 AND org_id = $2")
            .bind(monitor_id)
            .bind(org_id)
            .fetch_optional(pool)
            .await
            .ok()
            .flatten();
    match tags_json.as_deref().filter(|text| !text.trim().is_empty()) {
        Some(text) => serde_json::from_str::<Vec<Value>>(text)
            .ok()
            .map(|values| {
                values
                    .iter()
                    .map(|value| match value {
                        Value::String(text) => text.clone(),
                        other => other.to_string(),
                    })
                    .collect()
            })
            .unwrap_or_default(),
        None => Vec::new(),
    }
}

/// Deliver one event to a rule's `target_config` destinations. Port of
/// `_deliver_rule_target`: email destinations and a webhook destination
/// both fire when present; destinations are never quoted in logs.
async fn deliver_rule_target(config: &Config, rule: &RoutingRuleRow, event: &CheckEvent) {
    let target_config: Value = serde_json::from_str::<Value>(&rule.target_config_json)
        .ok()
        .filter(|value: &Value| value.is_object())
        .unwrap_or_else(|| Value::Object(Default::default()));
    let mut sent_to = 0usize;
    if let Some(Value::Array(emails)) = target_config.get("emails") {
        let addrs: Vec<String> = emails
            .iter()
            .filter_map(|entry| entry.as_str())
            .map(str::trim)
            .filter(|addr| !addr.is_empty())
            .map(str::to_string)
            .collect();
        if !addrs.is_empty() {
            let (subject, body) = alert_subject_and_body(event.name, &event.payload);
            let sent = send_email_alert(config, &addrs, &subject, &body).await;
            sent_to += 1;
            tracing::info!(
                rule_id = rule.id,
                channel = %rule.target_channel,
                event = event.name,
                outcome = if sent { "sent" } else { "failed" },
                "routing rule delivered to email"
            );
        }
    }
    if let Some(Value::String(url)) = target_config.get("webhook_url") {
        if !url.trim().is_empty() {
            let outcome =
                post_json_pinned(config, url.trim(), &[], &event.payload, "routing-rule").await;
            sent_to += 1;
            tracing::info!(
                rule_id = rule.id,
                channel = %rule.target_channel,
                event = event.name,
                outcome = match outcome {
                    PostOutcome::Status(status) if (200..300).contains(&status) => "delivered",
                    _ => "failed",
                },
                "routing rule delivered to webhook"
            );
        }
    }
    if sent_to == 0 {
        tracing::warn!(
            rule_id = rule.id,
            "routing rule has no usable target_config — skipped"
        );
    }
}

/// Deliver each event to the routing rules that fire for it. Port of
/// `_dispatch_routing_rules`: rules are fetched once, in fire order,
/// and matched per event; additive, never a gate.
async fn dispatch_routing_rules(
    pool: &PgPool,
    config: &Config,
    org_id: i32,
    delivered: &[&CheckEvent],
) {
    let rule_rows = sqlx::query_as::<_, RoutingRuleRow>(
        "SELECT id, is_active, match_severity, match_tag, target_channel, target_config_json \
         FROM routing_rules WHERE org_id = $1 ORDER BY priority, id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .unwrap_or_default();
    if rule_rows.is_empty() {
        return;
    }
    let inputs: Vec<RuleMatchInput<'_>> = rule_rows
        .iter()
        .map(|rule| RuleMatchInput {
            is_active: rule.is_active,
            match_severity: rule.match_severity.as_deref(),
            match_tag: rule.match_tag.as_deref(),
        })
        .collect();
    let refs: Vec<&RuleMatchInput<'_>> = inputs.iter().collect();
    for event in delivered {
        let incident = event
            .payload
            .get("incident")
            .cloned()
            .unwrap_or(Value::Null);
        let severity = incident.get("severity").and_then(Value::as_str);
        let tags = monitor_tags(pool, org_id, &incident).await;
        // `rules_firing` preserves fire order; map each firing input back
        // to its row by identity (inputs were built from rule_rows in
        // the same order).
        for firing in rules_firing(&refs, severity, &tags) {
            let Some(index) = refs
                .iter()
                .position(|candidate| std::ptr::eq(*candidate, firing))
            else {
                continue;
            };
            deliver_rule_target(config, &rule_rows[index], event).await;
        }
    }
}

/// Dispatch `incident.opened` / `incident.resolved` events to the org's
/// status subscribers, routing rules, and active alert channels, in
/// Python `dispatch_alerts` order: silence gate → subscriber fan-out →
/// subscriber notify → routing rules → channel fan-out. Routing rules
/// are additive, never a gate; every stage is best-effort.
pub async fn dispatch_alerts(pool: &PgPool, config: &Config, org_id: i32, events: &CheckEvents) {
    let relevant: Vec<&CheckEvent> = events
        .webhook_events
        .iter()
        .filter(|event| ALERT_EVENTS.contains(&event.name))
        .collect();
    if relevant.is_empty() {
        return;
    }
    let mut delivered: Vec<&CheckEvent> = Vec::new();
    for event in &relevant {
        let incident = event.payload.get("incident");
        let monitor_id = incident
            .and_then(|value| value.get("monitor"))
            .and_then(|value| value.get("id"))
            .and_then(Value::as_i64)
            .map(|value| value as i32);
        let severity = incident
            .and_then(|value| value.get("severity"))
            .and_then(Value::as_str)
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
        delivered.push(event);
    }
    if delivered.is_empty() {
        return;
    }
    let opened_ids: Vec<i32> = delivered
        .iter()
        .filter(|event| event.name == "incident.opened")
        .filter_map(|event| {
            event
                .payload
                .get("incident")
                .and_then(|value| value.get("id"))
                .and_then(Value::as_i64)
                .map(|value| value as i32)
        })
        .collect();
    if !opened_ids.is_empty() {
        fan_out_incident_notifications(pool, org_id, &opened_ids).await;
    }
    notify_status_subscribers(pool, config, org_id, &delivered).await;
    dispatch_routing_rules(pool, config, org_id, &delivered).await;
    for event in &delivered {
        let incident_id = event
            .payload
            .get("incident")
            .and_then(|value| value.get("id"))
            .and_then(Value::as_i64)
            .map(|value| value as i32);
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
