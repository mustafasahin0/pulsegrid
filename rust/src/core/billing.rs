//! Port of `backend/app/core/billing.py`.
//!
//! Plan catalog and subscription state machine. Monitor limits live
//! here (no `plans` table); Stripe Price IDs live in `Config`. The
//! only write path to the billing-owned `organizations.plan` /
//! `max_monitors` is [`apply_subscription_state`], driven by
//! verified webhooks.
//!
//! Status mapping:
//! - `active` / `trialing` — grant the catalog limits for the
//!   subscription's price and clear grace fields.
//! - `past_due` / `incomplete` / `unpaid` — leave plan/limits
//!   unchanged and set `grace_until` on first entry, anchored on the
//!   event's `created`; the worker downgrades past the deadline.
//! - `canceled` / `incomplete_expired` — downgrade to `free` / 3
//!   immediately, no grace.
//!
//! Parsing is defensive: `current_period_end` is read top-level
//! first, then per item; `items` may be a list or `{data: [...]}`.
//! Unknown fields are skipped, never raised on.

use chrono::{DateTime, Duration, Utc};
use serde_json::Value;
use sqlx::{PgPool, Transaction};
use tracing::{info, warn};

use crate::config::Config;
use crate::core::stripe_client::{StripeApiError, StripeClient};

#[derive(Debug, Clone, Copy)]
pub struct PlanDef {
    pub max_monitors: i32,
    pub max_browser_monitors: i32,
    pub price_attr: Option<&'static str>,
    pub seat_price_attr: Option<&'static str>,
}

impl PlanDef {
    pub fn per_seat(self) -> bool {
        self.seat_price_attr.is_some()
    }
}

pub fn plan_catalog() -> &'static [(&'static str, PlanDef)] {
    &[
        (
            "free",
            PlanDef {
                max_monitors: 3,
                max_browser_monitors: 0,
                price_attr: None,
                seat_price_attr: None,
            },
        ),
        (
            "pro",
            PlanDef {
                max_monitors: 25,
                max_browser_monitors: 3,
                price_attr: Some("stripe_price_pro_monthly"),
                seat_price_attr: Some("stripe_price_pro_per_seat_monthly"),
            },
        ),
        (
            "enterprise",
            PlanDef {
                max_monitors: 100,
                max_browser_monitors: 10,
                price_attr: Some("stripe_price_enterprise_monthly"),
                seat_price_attr: Some("stripe_price_enterprise_per_seat_monthly"),
            },
        ),
    ]
}

pub fn plan_label(plan_id: &str) -> Option<&'static str> {
    match plan_id {
        "free" => Some("Free"),
        "pro" => Some("Pro"),
        "enterprise" => Some("Enterprise"),
        _ => None,
    }
}

pub const GRANT_STATUSES: &[&str] = &["active", "trialing"];
pub const DOWNGRADE_STATUSES: &[&str] = &["canceled", "incomplete_expired"];
pub const DUNNING_STATUSES: &[&str] = &["past_due", "incomplete", "unpaid"];

pub fn is_stripe_configured(config: &Config) -> bool {
    !config.stripe_secret_key.trim().is_empty()
}

pub fn is_webhook_configured(config: &Config) -> bool {
    !config.stripe_webhook_secret.trim().is_empty()
}

fn attr_value<'a>(config: &'a Config, attr: Option<&'static str>) -> Option<&'a str> {
    let value = match attr? {
        "stripe_price_pro_monthly" => &config.stripe_price_pro_monthly,
        "stripe_price_enterprise_monthly" => &config.stripe_price_enterprise_monthly,
        "stripe_price_pro_per_seat_monthly" => &config.stripe_price_pro_per_seat_monthly,
        "stripe_price_enterprise_per_seat_monthly" => {
            &config.stripe_price_enterprise_per_seat_monthly
        }
        _ => return None,
    };
    let trimmed = value.trim();
    if trimmed.is_empty() {
        None
    } else {
        Some(trimmed)
    }
}

pub fn seat_price<'a>(config: &'a Config, plan_id: &str) -> Option<&'a str> {
    let (_, plan) = plan_catalog().iter().find(|(id, _)| *id == plan_id)?;
    attr_value(config, plan.seat_price_attr)
}

pub fn plan_price<'a>(config: &'a Config, plan_id: &str) -> Option<&'a str> {
    let (_, plan) = plan_catalog().iter().find(|(id, _)| *id == plan_id)?;
    seat_price(config, plan_id).or_else(|| attr_value(config, plan.price_attr))
}

pub fn is_seat_price(config: &Config, price_id: Option<&str>) -> bool {
    let Some(price_id) = price_id.filter(|p| !p.is_empty()) else {
        return false;
    };
    plan_catalog()
        .iter()
        .any(|(plan_id, _)| seat_price(config, plan_id) == Some(price_id))
}

pub fn plan_for_price_id(config: &Config, price_id: Option<&str>) -> Option<&'static str> {
    let price_id = price_id.filter(|p| !p.is_empty())?;
    plan_catalog().iter().find_map(|(plan_id, plan)| {
        if seat_price(config, plan_id) == Some(price_id)
            || attr_value(config, plan.price_attr) == Some(price_id)
        {
            Some(*plan_id)
        } else {
            None
        }
    })
}

/// Python `_as_int`: reject bools; accept ints and ASCII digit
/// strings (Python's `str.isdigit` also accepts non-ASCII digits;
/// Stripe payloads are ASCII, so the stricter check is safe here).
pub fn as_int(value: &Value) -> Option<i64> {
    match value {
        Value::Number(n) => n.as_i64(),
        Value::String(s) if !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()) => {
            s.parse::<i64>().ok()
        }
        _ => None,
    }
}

pub fn epoch_to_datetime(value: &Value) -> Option<DateTime<Utc>> {
    DateTime::from_timestamp(as_int(value)?, 0)
}

#[derive(Debug, Clone, Default, PartialEq, Eq)]
pub struct ParsedSubscription {
    pub subscription_id: Option<String>,
    pub customer_id: Option<String>,
    pub status: Option<String>,
    pub price_id: Option<String>,
    pub quantity: Option<i64>,
    pub current_period_end: Option<DateTime<Utc>>,
    pub trial_end: Option<DateTime<Utc>>,
    pub cancel_at_period_end: bool,
    pub metadata: std::collections::BTreeMap<String, String>,
}

fn str_field(value: Option<&Value>) -> Option<String> {
    value.and_then(Value::as_str).map(str::to_string)
}

fn first_item(subscription: &Value) -> &Value {
    let Some(items) = subscription.get("items") else {
        return &Value::Null;
    };
    match items {
        Value::Array(list) => list.first().unwrap_or(&Value::Null),
        Value::Object(_) => items
            .get("data")
            .and_then(Value::as_array)
            .and_then(|data| data.first())
            .unwrap_or(&Value::Null),
        _ => &Value::Null,
    }
}

fn json_scalar_string(value: &Value) -> String {
    match value {
        Value::String(s) => s.clone(),
        Value::Bool(b) => b.to_string(),
        Value::Number(n) => n.to_string(),
        Value::Null => "None".to_string(),
        other => serde_json::to_string(other).unwrap_or_default(),
    }
}

/// Parse a Stripe Subscription object defensively (never panics).
pub fn parse_subscription(payload: &Value) -> ParsedSubscription {
    if !payload.is_object() {
        return ParsedSubscription::default();
    }
    let item = first_item(payload);
    let price_id = item
        .get("price")
        .and_then(Value::as_object)
        .and_then(|p| p.get("id").and_then(Value::as_str).map(str::to_string));
    let current_period_end =
        epoch_to_datetime(payload.get("current_period_end").unwrap_or(&Value::Null))
            .or_else(|| epoch_to_datetime(item.get("current_period_end").unwrap_or(&Value::Null)));
    let mut metadata = std::collections::BTreeMap::new();
    if let Some(Value::Object(map)) = payload.get("metadata") {
        for (k, v) in map {
            metadata.insert(k.clone(), json_scalar_string(v));
        }
    }
    ParsedSubscription {
        subscription_id: str_field(payload.get("id")),
        customer_id: str_field(payload.get("customer")),
        status: str_field(payload.get("status")),
        price_id,
        quantity: item.get("quantity").and_then(as_int),
        current_period_end,
        trial_end: epoch_to_datetime(payload.get("trial_end").unwrap_or(&Value::Null)),
        cancel_at_period_end: payload
            .get("cancel_at_period_end")
            .and_then(Value::as_bool)
            .unwrap_or(false),
        metadata,
    }
}

#[derive(Debug, Clone, sqlx::FromRow)]
pub struct BillingRow {
    pub id: i32,
    pub org_id: i32,
    pub stripe_customer_id: Option<String>,
    pub stripe_subscription_id: Option<String>,
    pub status: Option<String>,
    pub price_id: Option<String>,
    pub plan_tier: Option<String>,
    pub current_period_end: Option<DateTime<Utc>>,
    pub trial_end: Option<DateTime<Utc>>,
    pub cancel_at_period_end: bool,
    pub seat_limit: Option<i32>,
    pub quantity: Option<i32>,
    pub last_event_created: Option<i64>,
    pub grace_until: Option<DateTime<Utc>>,
    pub grace_reminder_sent_at: Option<DateTime<Utc>>,
    pub trial_reminder_sent_at: Option<DateTime<Utc>>,
}

const BILLING_COLUMNS: &str = "id, org_id, stripe_customer_id, stripe_subscription_id, \
     status, price_id, plan_tier, current_period_end, trial_end, \
     cancel_at_period_end, seat_limit, quantity, last_event_created, \
     grace_until, grace_reminder_sent_at, trial_reminder_sent_at";

fn apply_grace_transition(
    row: &mut BillingRow,
    parsed: &ParsedSubscription,
    event_created: Option<i64>,
    config: &Config,
    prev_status: Option<&str>,
) {
    match parsed.status.as_deref() {
        Some(status) if DUNNING_STATUSES.contains(&status) => {
            if row.grace_until.is_none() {
                let anchor = event_created
                    .and_then(|epoch| DateTime::from_timestamp(epoch, 0))
                    .unwrap_or_else(Utc::now);
                row.grace_until = Some(anchor + Duration::days(config.stripe_grace_days));
                row.grace_reminder_sent_at = None;
            }
            row.trial_reminder_sent_at = None;
        }
        Some(status)
            if GRANT_STATUSES.contains(&status) || DOWNGRADE_STATUSES.contains(&status) =>
        {
            row.grace_until = None;
            row.grace_reminder_sent_at = None;
            if status == "trialing" {
                if prev_status != Some("trialing") {
                    row.trial_reminder_sent_at = None;
                }
            } else {
                row.trial_reminder_sent_at = None;
            }
        }
        Some(_) => {
            // Unknown, non-trialing status: preserve grace, clear trial stamp.
            row.trial_reminder_sent_at = None;
        }
        None => {}
    }
}

async fn write_billing_row(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    row: &BillingRow,
) -> Result<(), sqlx::Error> {
    sqlx::query(
        "UPDATE org_billing SET \
         stripe_customer_id = $2, stripe_subscription_id = $3, status = $4, \
         price_id = $5, plan_tier = $6, current_period_end = $7, trial_end = $8, \
         cancel_at_period_end = $9, quantity = $10, last_event_created = $11, \
         grace_until = $12, grace_reminder_sent_at = $13, \
         trial_reminder_sent_at = $14 WHERE id = $1",
    )
    .bind(row.id)
    .bind(&row.stripe_customer_id)
    .bind(&row.stripe_subscription_id)
    .bind(&row.status)
    .bind(&row.price_id)
    .bind(&row.plan_tier)
    .bind(row.current_period_end)
    .bind(row.trial_end)
    .bind(row.cancel_at_period_end)
    .bind(row.quantity)
    .bind(row.last_event_created)
    .bind(row.grace_until)
    .bind(row.grace_reminder_sent_at)
    .bind(row.trial_reminder_sent_at)
    .execute(&mut **tx)
    .await?;
    Ok(())
}

/// Apply a verified subscription state to the org's billing row,
/// inside the caller's transaction (the caller commits). Returns
/// `true` when the billing row was written (caller may audit);
/// `false` when skipped as out-of-order or unknown-price.
pub async fn apply_subscription_state(
    tx: &mut Transaction<'_, sqlx::Postgres>,
    org_id: i32,
    parsed: &ParsedSubscription,
    config: &Config,
    event_created: Option<i64>,
) -> Result<bool, sqlx::Error> {
    // Re-fetch the Organization row under a write lock: a plan
    // downgrade and a monitor create must not interleave into an
    // over-limit state (Python `_lock_org`).
    let org_exists: bool = sqlx::query_scalar::<_, bool>(
        "SELECT EXISTS(SELECT 1 FROM organizations WHERE id = $1 FOR UPDATE)",
    )
    .bind(org_id)
    .fetch_one(&mut **tx)
    .await?;
    if !org_exists {
        return Ok(false);
    }
    let row = sqlx::query_as::<_, BillingRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {BILLING_COLUMNS} FROM org_billing WHERE org_id = $1 FOR UPDATE"
    )))
    .bind(org_id)
    .fetch_optional(&mut **tx)
    .await?;
    if let Some(row) = &row {
        if let (Some(event_created), Some(last_event_created)) =
            (event_created, row.last_event_created)
        {
            if event_created < last_event_created {
                info!(org_id, "billing: ignoring out-of-order subscription event");
                return Ok(false);
            }
        }
    }
    let mut row = match row {
        Some(row) => row,
        None => {
            let id = sqlx::query_scalar::<_, i32>(
                "INSERT INTO org_billing (org_id) VALUES ($1) RETURNING id",
            )
            .bind(org_id)
            .fetch_one(&mut **tx)
            .await?;
            BillingRow {
                id,
                org_id,
                stripe_customer_id: None,
                stripe_subscription_id: None,
                status: None,
                price_id: None,
                plan_tier: None,
                current_period_end: None,
                trial_end: None,
                cancel_at_period_end: false,
                seat_limit: None,
                quantity: None,
                last_event_created: None,
                grace_until: None,
                grace_reminder_sent_at: None,
                trial_reminder_sent_at: None,
            }
        }
    };
    let prev_status = row.status.clone();
    let mut granted_plan: Option<&'static str> = None;
    if let Some(status) = &parsed.status {
        if GRANT_STATUSES.contains(&status.as_str()) {
            match plan_for_price_id(config, parsed.price_id.as_deref()) {
                Some(plan) => {
                    granted_plan = Some(plan);
                }
                None => {
                    warn!(
                        org_id,
                        "billing: subscription has unknown price; leaving plan unchanged"
                    );
                    if let Some(customer_id) = &parsed.customer_id {
                        row.stripe_customer_id = Some(customer_id.clone());
                    }
                    if let Some(subscription_id) = &parsed.subscription_id {
                        row.stripe_subscription_id = Some(subscription_id.clone());
                    }
                    if let Some(status) = &parsed.status {
                        row.status = Some(status.clone());
                    }
                    if let Some(price_id) = &parsed.price_id {
                        row.price_id = Some(price_id.clone());
                    }
                    if let Some(event_created) = event_created {
                        if row
                            .last_event_created
                            .is_none_or(|last| event_created > last)
                        {
                            row.last_event_created = Some(event_created);
                        }
                    }
                    apply_grace_transition(
                        &mut row,
                        parsed,
                        event_created,
                        config,
                        prev_status.as_deref(),
                    );
                    // The row was inserted above (or fetched) already;
                    // persist the state update with a plain UPDATE.
                    write_billing_row(tx, &row).await?;
                    return Ok(false);
                }
            }
        } else if DOWNGRADE_STATUSES.contains(&status.as_str()) {
            granted_plan = Some("free");
        }
    }
    if let Some(customer_id) = &parsed.customer_id {
        row.stripe_customer_id = Some(customer_id.clone());
    }
    if let Some(subscription_id) = &parsed.subscription_id {
        row.stripe_subscription_id = Some(subscription_id.clone());
    }
    if let Some(status) = &parsed.status {
        row.status = Some(status.clone());
    }
    if let Some(price_id) = &parsed.price_id {
        row.price_id = Some(price_id.clone());
    }
    if let Some(period_end) = parsed.current_period_end {
        row.current_period_end = Some(period_end);
    }
    if let Some(trial_end) = parsed.trial_end {
        row.trial_end = Some(trial_end);
    }
    row.cancel_at_period_end = parsed.cancel_at_period_end;
    if let Some(quantity) = parsed.quantity {
        row.quantity = Some(quantity as i32);
    }
    if let Some(event_created) = event_created {
        if row
            .last_event_created
            .is_none_or(|last| event_created >= last)
        {
            row.last_event_created = Some(event_created);
        }
    }
    if let Some(granted_plan) = granted_plan {
        let plan_def = plan_catalog()
            .iter()
            .find(|(id, _)| *id == granted_plan)
            .map(|(_, def)| *def)
            .expect("granted plan is in the catalog");
        sqlx::query("UPDATE organizations SET plan = $2, max_monitors = $3 WHERE id = $1")
            .bind(org_id)
            .bind(granted_plan)
            .bind(plan_def.max_monitors)
            .execute(&mut **tx)
            .await?;
        row.plan_tier = Some(granted_plan.to_string());
    }
    apply_grace_transition(
        &mut row,
        parsed,
        event_created,
        config,
        prev_status.as_deref(),
    );
    write_billing_row(tx, &row).await?;
    Ok(true)
}

/// Fetch the org's billing row, provisioning an empty one if needed.
/// Idempotent under races via `ON CONFLICT DO NOTHING`.
pub async fn get_or_create_billing_row(
    pool: &PgPool,
    org_id: i32,
) -> Result<BillingRow, sqlx::Error> {
    sqlx::query("INSERT INTO org_billing (org_id) VALUES ($1) ON CONFLICT (org_id) DO NOTHING")
        .bind(org_id)
        .execute(pool)
        .await?;
    sqlx::query_as::<_, BillingRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {BILLING_COLUMNS} FROM org_billing WHERE org_id = $1"
    )))
    .bind(org_id)
    .fetch_one(pool)
    .await
}

/// Resolve the org for a subscription event (verified payload only):
/// `metadata.org_id` wins when the organization exists; otherwise
/// fall back to the billing row keyed by customer, then subscription.
pub async fn resolve_org_id_from_subscription(
    pool: &PgPool,
    parsed: &ParsedSubscription,
) -> Result<Option<i32>, sqlx::Error> {
    if let Some(raw) = parsed.metadata.get("org_id") {
        if let Ok(org_id) = raw.parse::<i32>() {
            let exists = sqlx::query_scalar::<_, bool>(
                "SELECT EXISTS(SELECT 1 FROM organizations WHERE id = $1)",
            )
            .bind(org_id)
            .fetch_one(pool)
            .await?;
            if exists {
                return Ok(Some(org_id));
            }
            return Ok(None);
        }
    }
    if let Some(customer_id) = &parsed.customer_id {
        if let Some(org_id) = sqlx::query_scalar::<_, i32>(
            "SELECT org_id FROM org_billing WHERE stripe_customer_id = $1",
        )
        .bind(customer_id)
        .fetch_optional(pool)
        .await?
        {
            return Ok(Some(org_id));
        }
    }
    if let Some(subscription_id) = &parsed.subscription_id {
        return sqlx::query_scalar::<_, i32>(
            "SELECT org_id FROM org_billing WHERE stripe_subscription_id = $1",
        )
        .bind(subscription_id)
        .fetch_optional(pool)
        .await;
    }
    Ok(None)
}

/// Active member count for an org (every `Membership` row; the owner
/// counts). Single source of truth for subscription reads and seat sync.
pub async fn count_members(pool: &PgPool, org_id: i32) -> Result<i32, sqlx::Error> {
    let count: i64 = sqlx::query_scalar("SELECT COUNT(*) FROM memberships WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(pool)
        .await?;
    Ok(count as i32)
}

/// Best-effort post-commit quantity sync for seat-priced subscriptions.
/// Returns `true` only when Stripe accepted the new quantity and the
/// local row was updated. Every guard returns `false` without raising
/// on Stripe errors; the webhook remains authoritative.
pub async fn sync_seat_quantity(pool: &PgPool, org_id: i32, config: &Config) -> bool {
    if !is_stripe_configured(config) {
        return false;
    }
    let Ok(Some(row)) = sqlx::query_as::<_, BillingRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {BILLING_COLUMNS} FROM org_billing WHERE org_id = $1"
    )))
    .bind(org_id)
    .fetch_optional(pool)
    .await
    else {
        return false;
    };
    let (Some(subscription_id), Some(price_id)) =
        (row.stripe_subscription_id.clone(), row.price_id.clone())
    else {
        return false;
    };
    if !row
        .status
        .as_deref()
        .is_some_and(|status| GRANT_STATUSES.contains(&status))
    {
        return false;
    }
    if !is_seat_price(config, Some(&price_id)) {
        return false;
    }
    let Ok(members) = count_members(pool, org_id).await else {
        return false;
    };
    let quantity = members.max(1);
    if row.quantity == Some(quantity) {
        return false;
    }
    let client = StripeClient::with_options(
        &config.stripe_secret_key,
        &config.stripe_api_version,
        "https://api.stripe.com",
        10.0,
    );
    let retrieved = match client.retrieve_subscription(&subscription_id).await {
        Ok(value) => value,
        Err(StripeApiError { .. }) => {
            warn!(org_id, "billing: seat sync failed (Stripe error)");
            return false;
        }
    };
    let Some(item_id) = first_item(&retrieved)
        .get("id")
        .and_then(Value::as_str)
        .filter(|id| !id.is_empty())
        .map(str::to_string)
    else {
        warn!(org_id, "billing: seat sync found no item id");
        return false;
    };
    if client
        .update_subscription_quantity(&subscription_id, &item_id, quantity as i64)
        .await
        .is_err()
    {
        warn!(org_id, "billing: seat sync failed (Stripe error)");
        return false;
    }
    if let Err(err) = sqlx::query("UPDATE org_billing SET quantity = $2 WHERE org_id = $1")
        .bind(org_id)
        .bind(quantity)
        .execute(pool)
        .await
    {
        warn!(%err, org_id, "billing: seat sync local update failed");
        return false;
    }
    true
}

#[cfg(test)]
mod tests {
    use super::*;

    fn config_with_prices() -> Config {
        Config {
            stripe_secret_key: "sk_test".into(),
            stripe_webhook_secret: "whsec".into(),
            stripe_price_pro_monthly: "price_pro_flat".into(),
            stripe_price_enterprise_monthly: "price_ent_flat".into(),
            stripe_price_pro_per_seat_monthly: "price_pro_seat".into(),
            stripe_price_enterprise_per_seat_monthly: "price_ent_seat".into(),
            ..Default::default()
        }
    }

    #[test]
    fn price_resolution_prefers_seat_then_flat() {
        let config = config_with_prices();
        assert_eq!(plan_price(&config, "pro"), Some("price_pro_seat"));
        assert_eq!(plan_price(&config, "free"), None);
        assert_eq!(plan_price(&config, "unknown"), None);
        assert!(is_seat_price(&config, Some("price_pro_seat")));
        assert!(!is_seat_price(&config, Some("price_pro_flat")));
        assert!(!is_seat_price(&config, None));
        assert_eq!(
            plan_for_price_id(&config, Some("price_ent_flat")),
            Some("enterprise")
        );
        assert_eq!(plan_for_price_id(&config, Some("nope")), None);
    }

    #[test]
    fn parse_subscription_accepts_both_items_shapes() {
        let payload = serde_json::json!({
            "id": "sub_1", "customer": "cus_1", "status": "active",
            "trial_end": 1_700_000_000, "cancel_at_period_end": true,
            "metadata": {"org_id": 7, "plan_id": "pro"},
            "items": {"data": [{"id": "si_1", "quantity": 3, "current_period_end": 1_700_100_000,
                                 "price": {"id": "price_pro_seat"}}]}
        });
        let parsed = parse_subscription(&payload);
        assert_eq!(parsed.subscription_id.as_deref(), Some("sub_1"));
        assert_eq!(parsed.price_id.as_deref(), Some("price_pro_seat"));
        assert_eq!(parsed.quantity, Some(3));
        assert_eq!(
            parsed.current_period_end,
            DateTime::from_timestamp(1_700_100_000, 0)
        );
        assert_eq!(parsed.metadata.get("org_id").map(String::as_str), Some("7"));
        assert!(parsed.cancel_at_period_end);
    }

    #[test]
    fn parse_subscription_top_level_period_end_wins() {
        let payload = serde_json::json!({
            "id": "sub_2", "status": "trialing", "current_period_end": 111,
            "items": [{"quantity": "2", "current_period_end": 222, "price": {"id": "p"}}]
        });
        let parsed = parse_subscription(&payload);
        assert_eq!(parsed.current_period_end, DateTime::from_timestamp(111, 0));
        assert_eq!(parsed.quantity, Some(2));
    }

    #[test]
    fn parse_subscription_never_panics_on_drift() {
        assert_eq!(
            parse_subscription(&Value::Null),
            ParsedSubscription::default()
        );
        let parsed = parse_subscription(&serde_json::json!({"status": 42, "items": "nope"}));
        assert!(parsed.status.is_none());
        assert!(parsed.price_id.is_none());
    }

    #[test]
    fn as_int_rejects_bools_and_floats() {
        assert_eq!(as_int(&Value::from(true)), None);
        assert_eq!(as_int(&serde_json::json!(1.5)), None);
        assert_eq!(as_int(&Value::from(4)), Some(4));
        assert_eq!(as_int(&Value::from("42")), Some(42));
    }
}
