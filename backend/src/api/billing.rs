//! Billing (Stripe) surface, ported from
//! `backend/app/api/v1/billing.py`.
//!
//! Plan catalog and subscription state live in
//! `crate::core::billing`. Checkout and portal are owner/admin +
//! human only (API keys and members get 403). The webhook is
//! unauthenticated and self-authenticating: the HMAC is verified over
//! the raw bytes *before* any parsing, with a 256 KiB body cap, and
//! events are idempotent per event id via the `stripe_webhook_events`
//! ledger. No Stripe secret, session, or payload ever appears in a
//! response, audit row, or log.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{Extension, State},
    http::{header, HeaderMap},
    Json,
};
use chrono::{DateTime, Duration, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::deps::{require_human, require_role, CurrentMembership, Principal};
use crate::api::validation::{parse_json_body, req_string_len};
use crate::core::billing::{
    apply_subscription_state, as_int, count_members, get_or_create_billing_row, is_seat_price,
    is_stripe_configured, is_webhook_configured, parse_subscription, plan_catalog,
    plan_for_price_id, plan_price, resolve_org_id_from_subscription, BillingRow,
};
use crate::core::stripe_client::{verify_webhook_signature, StripeApiError, StripeClient};
use crate::error::ApiError;
use crate::state::AppState;

pub const WEBHOOK_MAX_BODY_BYTES: usize = 256 * 1024;

const SUBSCRIPTION_EVENT_TYPES: [&str; 3] = [
    "customer.subscription.created",
    "customer.subscription.updated",
    "customer.subscription.deleted",
];

fn peer_ip(peer: &Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>) -> Option<String> {
    peer.as_ref().map(|Extension(info)| info.0.ip().to_string())
}

fn build_stripe_client(config: &crate::config::Config) -> Option<StripeClient> {
    if is_stripe_configured(config) {
        Some(StripeClient::with_options(
            &config.stripe_secret_key,
            &config.stripe_api_version,
            "https://api.stripe.com",
            10.0,
        ))
    } else {
        None
    }
}

fn base_url(config: &crate::config::Config, headers: &HeaderMap) -> Result<String, ApiError> {
    let public = config.public_base_url.trim();
    if !public.is_empty() {
        return Ok(public.trim_end_matches('/').to_string());
    }
    let Some(host) = headers
        .get(header::HOST)
        .and_then(|v| v.to_str().ok())
        .filter(|h| !h.is_empty())
    else {
        return Err(ApiError::service_unavailable("Billing is not configured"));
    };
    let scheme = headers
        .get("x-forwarded-proto")
        .and_then(|v| v.to_str().ok())
        .filter(|s| matches!(*s, "http" | "https"))
        .unwrap_or("http");
    Ok(format!("{scheme}://{host}")
        .trim_end_matches('/')
        .to_string())
}

fn metadata_org_id(obj: &Value) -> Option<i32> {
    let metadata = obj.get("metadata").and_then(Value::as_object)?;
    let raw = metadata.get("org_id")?;
    match raw {
        Value::Number(n) => n.as_i64().and_then(|v| i32::try_from(v).ok()),
        Value::String(s) if !s.is_empty() && s.bytes().all(|b| b.is_ascii_digit()) => {
            s.parse::<i32>().ok()
        }
        _ => None,
    }
}

async fn resolve_checkout_org_id(
    pool: &sqlx::PgPool,
    session: &Value,
) -> Result<Option<i32>, ApiError> {
    if let Some(org_id) = metadata_org_id(session) {
        let exists: bool = sqlx::query_scalar::<_, bool>(
            "SELECT EXISTS(SELECT 1 FROM organizations WHERE id = $1)",
        )
        .bind(org_id)
        .fetch_one(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        if exists {
            return Ok(Some(org_id));
        }
        return Ok(None);
    }
    // Fall back to the subscription's metadata embedded in the session.
    if let Some(subscription) = session.get("subscription") {
        return Ok(metadata_org_id(subscription));
    }
    Ok(None)
}

fn metadata_plan_id(subscription_data: &Value) -> Option<String> {
    let metadata = subscription_data
        .get("metadata")
        .and_then(Value::as_object)?;
    metadata
        .get("plan_id")
        .and_then(Value::as_str)
        .filter(|s| !s.is_empty())
        .map(str::to_string)
}

fn event_created_int(event: &Value) -> Option<i64> {
    as_int(event.get("created").unwrap_or(&Value::Null))
}

fn stripe_error() -> ApiError {
    ApiError::bad_gateway("Billing service error")
}

fn stripe_error_from(_: StripeApiError) -> ApiError {
    stripe_error()
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct BillingPlanRead {
    pub plan_id: String,
    pub label: String,
    pub max_monitors: i32,
    pub seat_limit: Option<i32>,
    pub available: bool,
    pub trial_days: Option<i64>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct BillingSubscriptionRead {
    pub org_id: i32,
    pub plan: String,
    pub max_monitors: i32,
    pub status: String,
    pub plan_tier: Option<String>,
    pub price_id: Option<String>,
    pub current_period_end: Option<DateTime<Utc>>,
    pub trial_end: Option<DateTime<Utc>>,
    pub grace_until: Option<DateTime<Utc>>,
    pub cancel_at_period_end: bool,
    pub seat_limit: Option<i32>,
    pub quantity: Option<i32>,
    pub member_count: i32,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct CheckoutResponse {
    pub url: String,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct PortalSessionResponse {
    pub url: String,
}

#[utoipa::path(
    get,
    path = "/api/v1/billing/plans",
    operation_id = "list_plans",
    responses(
        (status = 200, description = "List plans", body = Vec<BillingPlanRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_plans(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<Vec<BillingPlanRead>>, ApiError> {
    // Any authenticated org member may read the catalog (Python parity);
    // the catalog itself is config-defined and org-independent.
    let _ = membership.org_id;
    let trial_days = if state.config.stripe_trial_days > 0 {
        Some(state.config.stripe_trial_days)
    } else {
        None
    };
    Ok(Json(
        plan_catalog()
            .iter()
            .map(|(plan_id, plan_def)| BillingPlanRead {
                plan_id: (*plan_id).to_string(),
                label: crate::core::billing::plan_label(plan_id)
                    .unwrap_or(plan_id)
                    .to_string(),
                max_monitors: plan_def.max_monitors,
                seat_limit: None,
                available: *plan_id == "free" || plan_price(&state.config, plan_id).is_some(),
                trial_days,
            })
            .collect(),
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/billing/subscription",
    operation_id = "get_subscription",
    responses(
        (status = 200, description = "Get subscription", body = BillingSubscriptionRead),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_subscription(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<BillingSubscriptionRead>, ApiError> {
    let org_id = membership.org_id;
    let org = crate::api::deps::fetch_org(&state, org_id).await?;
    let pool = state.require_pool()?;
    let member_count = count_members(pool, org_id)
        .await
        .map_err(|_| ApiError::Internal)?;
    let row = sqlx::query_as::<_, BillingRow>(
        "SELECT id, org_id, stripe_customer_id, stripe_subscription_id, status, \
         price_id, plan_tier, current_period_end, trial_end, cancel_at_period_end, \
         seat_limit, quantity, last_event_created, grace_until, grace_reminder_sent_at, \
         trial_reminder_sent_at FROM org_billing WHERE org_id = $1",
    )
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(match row {
        None => BillingSubscriptionRead {
            org_id,
            plan: org.plan.clone(),
            max_monitors: org.max_monitors,
            status: "none".to_string(),
            plan_tier: Some(org.plan.clone()),
            price_id: None,
            current_period_end: None,
            trial_end: None,
            grace_until: None,
            cancel_at_period_end: false,
            seat_limit: None,
            quantity: None,
            member_count,
        },
        Some(row) => BillingSubscriptionRead {
            org_id,
            plan: org.plan.clone(),
            max_monitors: org.max_monitors,
            status: row.status.clone().unwrap_or_else(|| "none".to_string()),
            plan_tier: row.plan_tier.clone().or_else(|| Some(org.plan.clone())),
            price_id: row.price_id.clone(),
            current_period_end: row.current_period_end,
            trial_end: row.trial_end,
            grace_until: row.grace_until,
            cancel_at_period_end: row.cancel_at_period_end,
            seat_limit: row.seat_limit,
            quantity: row.quantity,
            member_count,
        },
    }))
}

#[utoipa::path(
    post,
    path = "/api/v1/billing/checkout",
    operation_id = "create_checkout",
    request_body(content = serde_json::Value, description = "Create checkout request"),
    responses(
        (status = 201, description = "Create checkout", body = CheckoutResponse),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_checkout(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body_bytes: Bytes,
) -> Result<Json<CheckoutResponse>, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    require_human(&principal)?;
    let body = parse_json_body(&body_bytes)?;
    let plan_id = req_string_len(&body, "plan_id", 1, 32)?;
    if plan_id == "free" || !plan_catalog().iter().any(|(id, _)| *id == plan_id) {
        return Err(ApiError::bad_request(
            "Unknown plan or free plan (no checkout needed)",
        ));
    }
    let Some(price_id) = plan_price(&state.config, &plan_id) else {
        return Err(ApiError::service_unavailable("Billing is not configured"));
    };
    let price_id = price_id.to_string();
    if !is_stripe_configured(&state.config) {
        return Err(ApiError::service_unavailable("Billing is not configured"));
    }
    let Some(client) = build_stripe_client(&state.config) else {
        return Err(ApiError::service_unavailable("Billing is not configured"));
    };
    let pool = state.require_pool()?;
    let org_id = membership.org_id;
    let org = crate::api::deps::fetch_org(&state, org_id).await?;
    let user_email = match &principal {
        Principal::Human(user) => user.email.clone(),
        Principal::ApiKey(_) => unreachable!("require_human gates API keys"),
    };
    let billing_row = get_or_create_billing_row(pool, org_id)
        .await
        .map_err(|_| ApiError::Internal)?;
    let mut customer_id = billing_row.stripe_customer_id.clone();
    let has_subscription = billing_row.stripe_subscription_id.is_some();
    let quantity = if is_seat_price(&state.config, Some(&price_id)) {
        count_members(pool, org_id)
            .await
            .map_err(|_| ApiError::Internal)?
            .max(1)
    } else {
        1
    };
    let trial_period_days = if !has_subscription && state.config.stripe_trial_days > 0 {
        Some(state.config.stripe_trial_days)
    } else {
        None
    };
    if customer_id.is_none() {
        let org_id_str = org_id.to_string();
        let created = client
            .create_customer(&user_email, &org.name, &[("org_id", org_id_str.as_str())])
            .await
            .map_err(stripe_error_from)?;
        customer_id = Some(
            created
                .get("id")
                .and_then(Value::as_str)
                .filter(|id| !id.is_empty())
                .map(str::to_string)
                .ok_or_else(stripe_error)?,
        );
        sqlx::query("UPDATE org_billing SET stripe_customer_id = $2 WHERE org_id = $1")
            .bind(org_id)
            .bind(&customer_id)
            .execute(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    }
    let base = base_url(&state.config, &headers)?;
    let session = client
        .create_checkout_session(
            customer_id.as_deref().expect("customer id resolved above"),
            &price_id,
            &format!("{base}/dashboard/settings?billing=success"),
            &format!("{base}/dashboard/settings?billing=cancelled"),
            org_id,
            &plan_id,
            &format!("checkout:{org_id}:{plan_id}:{quantity}"),
            quantity as i64,
            trial_period_days,
        )
        .await
        .map_err(stripe_error_from)?;
    let url = session
        .get("url")
        .and_then(Value::as_str)
        .filter(|url| !url.is_empty())
        .map(str::to_string)
        .ok_or_else(stripe_error)?;
    record_audit(
        pool,
        org_id,
        "billing.checkout_started",
        "org_billing",
        Some(&org_id.to_string()),
        membership.user_id,
        Some(&json!({"plan_id": plan_id})),
        peer_ip(&peer).as_deref(),
    )
    .await?;
    Ok(Json(CheckoutResponse { url }))
}

#[utoipa::path(
    post,
    path = "/api/v1/billing/portal",
    operation_id = "create_portal_session",
    request_body(content = serde_json::Value, description = "Create portal session request"),
    responses(
        (status = 201, description = "Create portal session", body = PortalSessionResponse),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_portal_session(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    _body_bytes: Bytes,
) -> Result<Json<PortalSessionResponse>, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    require_human(&principal)?;
    if !is_stripe_configured(&state.config) {
        return Err(ApiError::service_unavailable("Billing is not configured"));
    }
    let Some(client) = build_stripe_client(&state.config) else {
        return Err(ApiError::service_unavailable("Billing is not configured"));
    };
    let pool = state.require_pool()?;
    let org_id = membership.org_id;
    let customer_id: Option<String> = sqlx::query_scalar::<_, Option<String>>(
        "SELECT stripe_customer_id FROM org_billing WHERE org_id = $1",
    )
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .flatten()
    .filter(|id| !id.is_empty());
    let Some(customer_id) = customer_id else {
        return Err(ApiError::conflict(
            "No billing customer yet — complete checkout first",
        ));
    };
    let base = base_url(&state.config, &headers)?;
    let session = client
        .create_billing_portal_session(
            &customer_id,
            &format!("{base}/dashboard/settings?billing=portal"),
        )
        .await
        .map_err(stripe_error_from)?;
    let url = session
        .get("url")
        .and_then(Value::as_str)
        .filter(|url| !url.is_empty())
        .map(str::to_string)
        .ok_or_else(stripe_error)?;
    record_audit(
        pool,
        org_id,
        "billing.portal_opened",
        "org_billing",
        Some(&org_id.to_string()),
        membership.user_id,
        Some(&json!({})),
        peer_ip(&peer).as_deref(),
    )
    .await?;
    Ok(Json(PortalSessionResponse { url }))
}

// ---------------------------------------------------------------------------
// Webhook handlers (verified payload only)
// ---------------------------------------------------------------------------

async fn handle_checkout_completed(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    pool: &sqlx::PgPool,
    session: &Value,
) -> Result<(), ApiError> {
    let Some(org_id) = resolve_checkout_org_id(pool, session).await? else {
        return Ok(());
    };
    let customer_id = session
        .get("customer")
        .and_then(Value::as_str)
        .filter(|id| !id.is_empty())
        .map(str::to_string);
    let subscription_id = session
        .get("subscription")
        .and_then(Value::as_str)
        .filter(|id| !id.is_empty())
        .map(str::to_string);
    sqlx::query("INSERT INTO org_billing (org_id) VALUES ($1) ON CONFLICT (org_id) DO NOTHING")
        .bind(org_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let id: i32 = sqlx::query_scalar::<_, i32>("SELECT id FROM org_billing WHERE org_id = $1")
        .bind(org_id)
        .fetch_one(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    sqlx::query(
        "UPDATE org_billing SET stripe_customer_id = COALESCE($2, stripe_customer_id), \
         stripe_subscription_id = COALESCE($3, stripe_subscription_id) WHERE id = $1",
    )
    .bind(id)
    .bind(customer_id)
    .bind(subscription_id)
    .execute(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let plan_id = session.get("subscription_data").and_then(metadata_plan_id);
    let metadata = match &plan_id {
        Some(plan_id) => json!({"plan_id": plan_id}),
        None => json!({}),
    };
    record_audit(
        &mut **tx,
        org_id,
        "billing.checkout_completed",
        "org_billing",
        Some(&org_id.to_string()),
        None,
        Some(&metadata),
        None,
    )
    .await
}

async fn handle_subscription_event(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    pool: &sqlx::PgPool,
    config: &crate::config::Config,
    event_type: &str,
    subscription_obj: &Value,
    event: &Value,
) -> Result<(), ApiError> {
    let mut parsed = parse_subscription(subscription_obj);
    if event_type == "customer.subscription.deleted" && parsed.status.is_none() {
        parsed.status = Some("canceled".to_string());
    }
    let Some(org_id) = resolve_org_id_from_subscription(pool, &parsed)
        .await
        .map_err(|_| ApiError::Internal)?
    else {
        return Ok(());
    };
    let applied = apply_subscription_state(tx, org_id, &parsed, config, event_created_int(event))
        .await
        .map_err(|_| ApiError::Internal)?;
    if !applied {
        return Ok(());
    }
    let mut metadata = Map::new();
    if let Some(status) = &parsed.status {
        metadata.insert("status".to_string(), Value::from(status.clone()));
    }
    if let Some(plan_tier) = plan_for_price_id(config, parsed.price_id.as_deref()) {
        metadata.insert("plan_tier".to_string(), Value::from(plan_tier));
    }
    record_audit(
        &mut **tx,
        org_id,
        "billing.subscription_updated",
        "org_billing",
        Some(&org_id.to_string()),
        None,
        Some(&Value::Object(metadata)),
        None,
    )
    .await
}

async fn resolve_org_id_from_invoice(
    pool: &sqlx::PgPool,
    invoice: &Value,
) -> Result<Option<i32>, ApiError> {
    if let Some(customer_id) = invoice
        .get("customer")
        .and_then(Value::as_str)
        .filter(|id| !id.is_empty())
    {
        if let Some(org_id) = sqlx::query_scalar::<_, i32>(
            "SELECT org_id FROM org_billing WHERE stripe_customer_id = $1",
        )
        .bind(customer_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        {
            return Ok(Some(org_id));
        }
    }
    if let Some(subscription_id) = invoice
        .get("subscription")
        .and_then(Value::as_str)
        .filter(|id| !id.is_empty())
    {
        return sqlx::query_scalar::<_, i32>(
            "SELECT org_id FROM org_billing WHERE stripe_subscription_id = $1",
        )
        .bind(subscription_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal);
    }
    Ok(None)
}

async fn handle_invoice_payment_failed(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    pool: &sqlx::PgPool,
    config: &crate::config::Config,
    invoice: &Value,
    event: &Value,
) -> Result<(), ApiError> {
    let Some(org_id) = resolve_org_id_from_invoice(pool, invoice).await? else {
        return Ok(());
    };
    let Some(mut row) = sqlx::query_as::<_, BillingRow>(
        "SELECT id, org_id, stripe_customer_id, stripe_subscription_id, status, \
         price_id, plan_tier, current_period_end, trial_end, cancel_at_period_end, \
         seat_limit, quantity, last_event_created, grace_until, grace_reminder_sent_at, \
         trial_reminder_sent_at FROM org_billing WHERE org_id = $1",
    )
    .bind(org_id)
    .fetch_optional(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?
    else {
        return Ok(());
    };
    let event_created = event_created_int(event);
    if let (Some(event_created), Some(last_event_created)) = (event_created, row.last_event_created)
    {
        if event_created < last_event_created {
            tracing::info!(
                org_id,
                "billing: ignoring out-of-order invoice.payment_failed"
            );
            return Ok(());
        }
    }
    if row.plan_tier.as_deref().is_some_and(|tier| tier != "free") && row.grace_until.is_none() {
        let anchor = event_created
            .and_then(|epoch| DateTime::from_timestamp(epoch, 0))
            .unwrap_or_else(Utc::now);
        row.grace_until = Some(anchor + Duration::days(config.stripe_grace_days));
        row.grace_reminder_sent_at = None;
        sqlx::query(
            "UPDATE org_billing SET grace_until = $2, grace_reminder_sent_at = NULL \
             WHERE id = $1",
        )
        .bind(row.id)
        .bind(row.grace_until)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    }
    let mut metadata = Map::new();
    if let Some(status) = &row.status {
        metadata.insert("status".to_string(), Value::from(status.clone()));
    }
    record_audit(
        &mut **tx,
        org_id,
        "billing.payment_failed",
        "org_billing",
        Some(&org_id.to_string()),
        None,
        Some(&Value::Object(metadata)),
        None,
    )
    .await
}

async fn handle_trial_will_end(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    pool: &sqlx::PgPool,
    subscription_obj: &Value,
) -> Result<(), ApiError> {
    let parsed = parse_subscription(subscription_obj);
    if parsed.status.as_deref() != Some("trialing") {
        return Ok(());
    }
    let Some(trial_end) = parsed.trial_end else {
        return Ok(());
    };
    if trial_end <= Utc::now() {
        return Ok(());
    }
    let Some(org_id) = resolve_org_id_from_subscription(pool, &parsed)
        .await
        .map_err(|_| ApiError::Internal)?
    else {
        return Ok(());
    };
    let row_status: Option<Option<String>> =
        sqlx::query_scalar::<_, Option<String>>("SELECT status FROM org_billing WHERE org_id = $1")
            .bind(org_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    if row_status.flatten().as_deref() != Some("trialing") {
        return Ok(());
    }
    record_audit(
        &mut **tx,
        org_id,
        "billing.trial_will_end",
        "org_billing",
        Some(&org_id.to_string()),
        None,
        Some(&json!({"trial_end": trial_end.to_rfc3339()})),
        None,
    )
    .await
}

#[utoipa::path(
    post,
    path = "/api/v1/billing/webhook",
    operation_id = "stripe_webhook",
    request_body(content = serde_json::Value, description = "Stripe webhook request"),
    responses(
        (status = 201, description = "Stripe webhook", body = serde_json::Value),
    ),
)]
pub async fn stripe_webhook(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    body: Bytes,
) -> Result<Json<Value>, ApiError> {
    // 256 KiB cap, checked on the declared length first and again on
    // the materialised body (axum's DefaultBodyLimit enforces it
    // while streaming too).
    if let Some(declared) = headers
        .get(header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.parse::<usize>().ok())
    {
        if declared > WEBHOOK_MAX_BODY_BYTES {
            return Err(ApiError::payload_too_large(
                "Webhook body exceeds the maximum size",
            ));
        }
    }
    if body.len() > WEBHOOK_MAX_BODY_BYTES {
        return Err(ApiError::payload_too_large(
            "Webhook body exceeds the maximum size",
        ));
    }
    if !is_webhook_configured(&state.config) {
        return Err(ApiError::service_unavailable(
            "Billing webhooks are not configured",
        ));
    }
    let signature = headers
        .get("stripe-signature")
        .and_then(|v| v.to_str().ok());
    if !verify_webhook_signature(
        &body,
        signature,
        &state.config.stripe_webhook_secret,
        None,
        300,
    ) {
        return Err(ApiError::bad_request("Invalid webhook signature"));
    }
    let event: Value = serde_json::from_slice(&body)
        .map_err(|_| ApiError::bad_request("Invalid webhook payload"))?;
    if !event.is_object() {
        return Err(ApiError::bad_request("Invalid webhook payload"));
    }
    let Some(event_type) = event
        .get("type")
        .and_then(Value::as_str)
        .filter(|t| !t.is_empty())
    else {
        return Err(ApiError::bad_request("Invalid webhook payload"));
    };
    let event_type = event_type.to_string();
    let Some(event_id) = event
        .get("id")
        .and_then(Value::as_str)
        .filter(|id| !id.is_empty())
    else {
        // Stripe always sends an id; without one there is nothing
        // safe to dedupe on — acknowledge without changing state.
        return Ok(Json(json!({"received": "true"})));
    };
    let event_id = event_id.to_string();
    let obj = event
        .get("data")
        .and_then(Value::as_object)
        .and_then(|data| data.get("object"));
    let pool = state.require_pool()?;
    let config = state.config.clone();

    // Resolve the org (for the ledger) before recording, without
    // applying any effect; handlers re-resolve for their own writes.
    let mut ledger_org_id: Option<i32> = None;
    if let Some(obj) = obj {
        if event_type == "checkout.session.completed" {
            ledger_org_id = resolve_checkout_org_id(pool, obj).await?;
        } else if SUBSCRIPTION_EVENT_TYPES.contains(&event_type.as_str()) {
            ledger_org_id = resolve_org_id_from_subscription(pool, &parse_subscription(obj))
                .await
                .map_err(|_| ApiError::Internal)?;
        } else if event_type == "invoice.payment_failed" {
            ledger_org_id = resolve_org_id_from_invoice(pool, obj).await?;
        } else if event_type == "customer.subscription.trial_will_end" {
            ledger_org_id = resolve_org_id_from_subscription(pool, &parse_subscription(obj))
                .await
                .map_err(|_| ApiError::Internal)?;
        }
    }

    let mut tx = pool.begin().await.map_err(|_| ApiError::Internal)?;
    let inserted = sqlx::query(
        "INSERT INTO stripe_webhook_events (stripe_event_id, event_type, org_id) \
         VALUES ($1, $2, $3) ON CONFLICT (stripe_event_id) DO NOTHING",
    )
    .bind(&event_id)
    .bind(&event_type)
    .bind(ledger_org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if inserted.rows_affected() == 0 {
        // Re-delivery of an already-processed event: acknowledge,
        // never re-apply.
        tx.rollback().await.map_err(|_| ApiError::Internal)?;
        return Ok(Json(json!({"received": "true"})));
    }

    if let Some(obj) = obj {
        if event_type == "checkout.session.completed" {
            handle_checkout_completed(&mut tx, pool, obj).await?;
        } else if SUBSCRIPTION_EVENT_TYPES.contains(&event_type.as_str()) {
            handle_subscription_event(&mut tx, pool, config.as_ref(), &event_type, obj, &event)
                .await?;
        } else if event_type == "invoice.payment_failed" {
            handle_invoice_payment_failed(&mut tx, pool, config.as_ref(), obj, &event).await?;
        } else if event_type == "customer.subscription.trial_will_end" {
            handle_trial_will_end(&mut tx, pool, obj).await?;
        }
        // Unknown event types: recorded in the ledger, otherwise a no-op.
    }
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(json!({"received": "true"})))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn metadata_org_id_accepts_int_and_digit_string_only() {
        let base = |raw: Value| json!({"metadata": {"org_id": raw}});
        assert_eq!(metadata_org_id(&base(json!(7))), Some(7));
        assert_eq!(metadata_org_id(&base(json!("42"))), Some(42));
        assert_eq!(metadata_org_id(&base(json!(true))), None);
        assert_eq!(metadata_org_id(&base(json!("7x"))), None);
        assert_eq!(metadata_org_id(&json!({})), None);
    }
}
