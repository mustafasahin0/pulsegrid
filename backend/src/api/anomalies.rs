//! Port of `backend/app/api/v1/anomalies.py` (V8.1 anomaly detection &
//! latency baseline alerts).
//!
//! CRUD for per-monitor anomaly rules plus an on-demand evaluation
//! endpoint: `POST /anomalies/evaluate/{monitor_id}` computes the
//! baseline mean and population standard deviation from the monitor's
//! check-result latencies inside the rule's `baseline_window_hours`
//! window, derives a z-score for the observed value and raises an
//! `anomaly_events` row whenever `abs(z_score) >= z_score_threshold`.
//!
//! The observed value defaults to the monitor's latest recorded latency
//! (`last_latency_ms`, falling back to the most recent check result)
//! and can be overridden per request. A window with fewer than two
//! samples has no meaningful spread, and a zero-variance baseline
//! cannot prove an anomaly — both yield `z_score = None` / `0.0`
//! respectively and never raise events. Mutations are writer-gated
//! and audited.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::extract::{ConnectInfo, Path, Query, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use chrono::{DateTime, Duration, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::{FromRow, Row};

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    field_present, opt_bool, opt_enum, opt_float_range, opt_int_range, parse_json_body,
    reject_explicit_nulls, req_int_range, validation_error,
};
use crate::core::agent_triage::{auto_execute_one, load_ai_settings};
use crate::core::anomaly_explanation::{
    evidence_hash, explain_anomaly, AnomalyEvidence, DeploymentFact, SUPPRESSION_EVENT_THRESHOLD,
    SUPPRESSION_MINUTES, SUPPRESSION_WINDOW_MINUTES,
};
use crate::core::llm::estimate_cost_usd;
use crate::error::ApiError;
use crate::state::AppState;

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

const RULE_COLUMNS: &str =
    "id, org_id, monitor_id, metric, z_score_threshold, baseline_window_hours, is_active, created_at";

const EVENT_COLUMNS: &str = "id, org_id, rule_id, monitor_id, observed_value, baseline_mean, \
     baseline_stddev, z_score, status, detected_at, explanation, explanation_model, \
     explanation_confidence, explanation_source, explanation_evidence_hash, \
     explanation_fallback_reason, explained_at";

const PROPOSAL_COLUMNS: &str = "id, investigation_id, org_id, monitor_id, rule_id, action_type, \
     title, rationale, payload_json, status, decided_by_user_id, decided_at, \
     execution_result, executed_resource_id, created_at";

#[derive(Debug, Clone, Serialize, FromRow)]
pub struct AnomalyRuleRow {
    pub id: i32,
    pub org_id: i32,
    pub monitor_id: i32,
    pub metric: String,
    pub z_score_threshold: f64,
    pub baseline_window_hours: i32,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, FromRow)]
pub struct AnomalyEventRead {
    pub id: i32,
    pub org_id: i32,
    pub rule_id: i32,
    pub monitor_id: i32,
    pub observed_value: f64,
    pub baseline_mean: f64,
    pub baseline_stddev: f64,
    pub z_score: f64,
    pub status: String,
    pub detected_at: DateTime<Utc>,
    pub explanation: Option<String>,
    pub explanation_model: Option<String>,
    pub explanation_confidence: Option<i32>,
    pub explanation_source: Option<String>,
    pub explanation_evidence_hash: Option<String>,
    pub explanation_fallback_reason: Option<String>,
    pub explained_at: Option<DateTime<Utc>>,
}

/// One pending (or decided) suppression proposal, mirrored from an
/// `agent_proposed_actions` row of type `propose_anomaly_suppression`.
/// Approval/rejection reuses the `/agent-proposed-actions/{id}`
/// endpoints (writer = owner/admin gated).
#[derive(Debug, Clone, Serialize)]
pub struct AnomalySuppressionProposal {
    pub id: i32,
    pub org_id: i32,
    pub investigation_id: i32,
    pub monitor_id: Option<i32>,
    pub rule_id: Option<i32>,
    pub action_type: String,
    pub title: String,
    pub rationale: String,
    pub payload: Value,
    pub status: String,
    pub decided_by_user_id: Option<i32>,
    pub decided_at: Option<DateTime<Utc>>,
    pub execution_result: Option<String>,
    pub executed_resource_id: Option<i32>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize)]
pub struct AnomalySuppressionProposalListResponse {
    items: Vec<AnomalySuppressionProposal>,
    total: i64,
    limit: i64,
    offset: i64,
}

#[derive(Debug, Serialize)]
pub struct AnomalyEvaluationResult {
    rule_id: i32,
    monitor_id: i32,
    metric: String,
    observed_value: Option<f64>,
    baseline_mean: Option<f64>,
    baseline_stddev: Option<f64>,
    z_score: Option<f64>,
    z_score_threshold: f64,
    sample_count: i64,
    is_anomaly: bool,
    event: Option<AnomalyEventRead>,
}

#[derive(Debug, Serialize)]
pub struct AnomalyEvaluateResponse {
    monitor_id: i32,
    results: Vec<AnomalyEvaluationResult>,
    events: Vec<AnomalyEventRead>,
}

#[derive(Debug, Serialize)]
pub struct AnomalyEventListResponse {
    items: Vec<AnomalyEventRead>,
    total: i64,
    limit: i64,
    offset: i64,
}

#[derive(Debug, Clone, FromRow)]
struct MonitorLatencyRow {
    id: i32,
    last_latency_ms: Option<i32>,
}

/// Minimum baseline samples for a meaningful spread (Python
/// `_MIN_BASELINE_SAMPLES`).
const MIN_BASELINE_SAMPLES: usize = 2;

/// Population standard deviation below this is treated as zero variance.
const ZERO_VARIANCE_EPSILON: f64 = 1e-12;

async fn get_org_rule<E>(executor: E, org_id: i32, rule_id: i32) -> Result<AnomalyRuleRow, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, AnomalyRuleRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {RULE_COLUMNS} FROM anomaly_rules WHERE id = $1 AND org_id = $2"
    )))
    .bind(rule_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Anomaly rule not found"))
}

async fn get_org_monitor<E>(
    executor: E,
    org_id: i32,
    monitor_id: i32,
) -> Result<MonitorLatencyRow, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, MonitorLatencyRow>(
        "SELECT id, last_latency_ms FROM monitors \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(monitor_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Monitor not found"))
}

async fn get_rule_by_id<E>(executor: E, rule_id: i32) -> Result<Option<AnomalyRuleRow>, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, AnomalyRuleRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {RULE_COLUMNS} FROM anomaly_rules WHERE id = $1"
    )))
    .bind(rule_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)
}

/// Mean and population standard deviation of `values`, or `None` when
/// there are fewer than `MIN_BASELINE_SAMPLES` samples (Python
/// `statistics.fmean` / `statistics.pstdev`).
fn baseline_stats(values: &[f64]) -> Option<(f64, f64)> {
    if values.len() < MIN_BASELINE_SAMPLES {
        return None;
    }
    let mean = values.iter().sum::<f64>() / values.len() as f64;
    let variance = values.iter().map(|v| (v - mean).powi(2)).sum::<f64>() / values.len() as f64;
    Some((mean, variance.sqrt()))
}

fn z_score_for(observed: f64, mean: f64, stddev: f64) -> f64 {
    if stddev <= ZERO_VARIANCE_EPSILON {
        0.0
    } else {
        (observed - mean) / stddev
    }
}

fn query_param_error(field: &str, msg: &str, typ: &str) -> ApiError {
    validation_error(vec![json!("query"), json!(field)], msg, typ)
}

fn parse_query_int(
    params: &HashMap<String, String>,
    field: &str,
    default: i64,
) -> Result<i64, ApiError> {
    let Some(raw) = params.get(field) else {
        return Ok(default);
    };
    raw.parse::<i64>()
        .map_err(|_| query_param_error(field, "Input should be a valid integer", "int_parsing"))
}

// --- Rules CRUD ---------------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/anomalies/rules",
    operation_id = "list_anomaly_rules",
    responses(
        (status = 200, description = "List anomaly rules", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_anomaly_rules(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<axum::Json<Vec<AnomalyRuleRow>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, AnomalyRuleRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {RULE_COLUMNS} FROM anomaly_rules WHERE org_id = $1 ORDER BY id"
    )))
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(rows))
}

#[utoipa::path(
    post,
    path = "/api/v1/anomalies/rules",
    operation_id = "create_anomaly_rule",
    request_body(content = serde_json::Value, description = "Create anomaly rule request"),
    responses(
        (status = 200, description = "Create anomaly rule"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_anomaly_rule(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    let monitor_id = req_int_range(&parsed, "monitor_id", None, None)? as i32;
    let metric =
        opt_enum(&parsed, "metric", &["latency_ms"])?.unwrap_or_else(|| "latency_ms".to_string());
    let z_score_threshold =
        opt_float_range(&parsed, "z_score_threshold", None, Some(0.0), Some(100.0))?.unwrap_or(3.0);
    let baseline_window_hours =
        opt_int_range(&parsed, "baseline_window_hours", Some(1), Some(720))?.unwrap_or(24) as i32;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    get_org_monitor(pool, org_id, monitor_id).await?;
    let mut tx = begin(pool).await?;
    let row: AnomalyRuleRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "INSERT INTO anomaly_rules \
         (org_id, monitor_id, metric, z_score_threshold, baseline_window_hours) \
         VALUES ($1, $2, $3, $4, $5) RETURNING {RULE_COLUMNS}"
    )))
    .bind(org_id)
    .bind(monitor_id)
    .bind(&metric)
    .bind(z_score_threshold)
    .bind(baseline_window_hours)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "anomaly_rule.create",
        "anomaly_rule",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "monitor_id": row.monitor_id,
            "metric": row.metric,
            "z_score_threshold": row.z_score_threshold,
            "baseline_window_hours": row.baseline_window_hours,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, axum::Json(row)))
}

#[utoipa::path(
    get,
    path = "/api/v1/anomalies/rules/{rule_id}",
    operation_id = "get_anomaly_rule",
    params(
        ("rule_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get anomaly rule", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_anomaly_rule(
    State(state): State<Arc<AppState>>,
    Path(rule_id): Path<i32>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<axum::Json<AnomalyRuleRow>, ApiError> {
    let pool = state.require_pool()?;
    Ok(axum::Json(
        get_org_rule(pool, membership.org_id, rule_id).await?,
    ))
}

#[utoipa::path(
    patch,
    path = "/api/v1/anomalies/rules/{rule_id}",
    operation_id = "patch_anomaly_rule",
    params(
        ("rule_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Patch anomaly rule request"),
    responses(
        (status = 200, description = "Patch anomaly rule"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn patch_anomaly_rule(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(rule_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    reject_explicit_nulls(
        &parsed,
        &[
            "metric",
            "z_score_threshold",
            "baseline_window_hours",
            "is_active",
        ],
    )?;
    let new_metric = opt_enum(&parsed, "metric", &["latency_ms"])?;
    let new_z = opt_float_range(&parsed, "z_score_threshold", None, Some(0.0), Some(100.0))?;
    let new_window = opt_int_range(&parsed, "baseline_window_hours", Some(1), Some(720))?;
    let new_active = opt_bool(&parsed, "is_active")?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_rule(pool, org_id, rule_id).await?;
    let mut changed: Vec<&str> = Vec::new();
    for field in [
        "metric",
        "z_score_threshold",
        "baseline_window_hours",
        "is_active",
    ] {
        if field_present(&parsed, field) {
            changed.push(field);
        }
    }
    changed.sort_unstable();
    let mut tx = begin(pool).await?;
    let row: AnomalyRuleRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "UPDATE anomaly_rules SET metric = $2, z_score_threshold = $3, \
         baseline_window_hours = $4, is_active = $5 \
         WHERE id = $1 AND org_id = $6 RETURNING {RULE_COLUMNS}"
    )))
    .bind(current.id)
    .bind(new_metric.as_deref().unwrap_or(&current.metric))
    .bind(new_z.unwrap_or(current.z_score_threshold))
    .bind(
        new_window
            .map(|v| v as i32)
            .unwrap_or(current.baseline_window_hours),
    )
    .bind(new_active.unwrap_or(current.is_active))
    .bind(org_id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "anomaly_rule.update",
        "anomaly_rule",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "changed": changed })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(row))
}

#[utoipa::path(
    delete,
    path = "/api/v1/anomalies/rules/{rule_id}",
    operation_id = "delete_anomaly_rule",
    params(
        ("rule_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete anomaly rule"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_anomaly_rule(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(rule_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_rule(pool, org_id, rule_id).await?;
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        org_id,
        "anomaly_rule.delete",
        "anomaly_rule",
        Some(&current.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "monitor_id": current.monitor_id })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM anomaly_rules WHERE id = $1 AND org_id = $2")
        .bind(current.id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

// --- Evaluation ---------------------------------------------------------------

async fn resolve_observed_value(
    pool: &sqlx::PgPool,
    monitor: &MonitorLatencyRow,
    explicit: Option<f64>,
) -> Result<f64, ApiError> {
    if let Some(value) = explicit {
        return Ok(value);
    }
    if let Some(latency) = monitor.last_latency_ms {
        return Ok(latency as f64);
    }
    let latest: Option<i32> = sqlx::query_scalar(
        "SELECT latency_ms FROM check_results \
         WHERE monitor_id = $1 AND latency_ms IS NOT NULL \
         ORDER BY checked_at DESC, id DESC LIMIT 1",
    )
    .bind(monitor.id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    latest
        .map(|v| v as f64)
        .ok_or_else(|| ApiError::bad_request("No observed value available — pass observed_value"))
}

async fn baseline_values(pool: &sqlx::PgPool, rule: &AnomalyRuleRow) -> Result<Vec<f64>, ApiError> {
    let cutoff = Utc::now() - Duration::hours(i64::from(rule.baseline_window_hours));
    let rows: Vec<Option<i32>> = sqlx::query_scalar(
        "SELECT latency_ms FROM check_results \
         WHERE monitor_id = $1 AND latency_ms IS NOT NULL AND checked_at >= $2",
    )
    .bind(rule.monitor_id)
    .bind(cutoff)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(rows.into_iter().flatten().map(|v| v as f64).collect())
}

/// Most recent deployment in this org inside the rule's baseline
/// window, for explanation evidence only. Monitors carry no
/// `service_id`, so correlation is org + recency, never a claim that
/// the deployment touched this monitor.
async fn correlated_deployment(
    pool: &sqlx::PgPool,
    org_id: i32,
    rule: &AnomalyRuleRow,
) -> Result<Option<DeploymentFact>, ApiError> {
    let cutoff = Utc::now() - Duration::hours(i64::from(rule.baseline_window_hours));
    let row: Option<(String, DateTime<Utc>)> = sqlx::query_as(
        "SELECT version, deployed_at FROM deployments \
         WHERE org_id = $1 AND deployed_at >= $2 AND deployed_at <= now() \
         ORDER BY deployed_at DESC LIMIT 1",
    )
    .bind(org_id)
    .bind(cutoff)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(row.map(|(version, deployed_at)| DeploymentFact {
        version,
        deployed_hours_ago: (((Utc::now() - deployed_at).num_seconds() as f64 / 360.0)
            .round()
            .max(0.0)
            / 10.0),
    }))
}

/// Best-effort `ai_runs` metering for one explanation attempt
/// (kind `anomaly_explanation`); a metering failure never fails
/// evaluation, mirroring `copilot::record_ai_run`.
async fn record_anomaly_ai_run(
    pool: &sqlx::PgPool,
    org_id: i32,
    outcome: &crate::core::anomaly_explanation::ExplanationOutcome,
) {
    let cost = outcome.model.as_deref().and_then(|model| {
        estimate_cost_usd(model, outcome.prompt_tokens, outcome.completion_tokens)
    });
    let _ = sqlx::query(
        "INSERT INTO ai_runs (org_id, kind, model, prompt_tokens, completion_tokens, \
         total_tokens, cost_estimate, fallback_reason) \
         VALUES ($1, 'anomaly_explanation', $2, $3, $4, $5, $6, $7)",
    )
    .bind(org_id)
    .bind(&outcome.model)
    .bind(outcome.prompt_tokens.unwrap_or(0))
    .bind(outcome.completion_tokens.unwrap_or(0))
    .bind(outcome.total_tokens.unwrap_or(0))
    .bind(cost)
    .bind(&outcome.fallback_reason)
    .execute(pool)
    .await;
}

/// Suppress repeated noise when the threshold is crossed:
/// [`SUPPRESSION_EVENT_THRESHOLD`] events for this org/monitor/rule
/// within [`SUPPRESSION_WINDOW_MINUTES`]. When the org's AI is
/// enabled, the proposal is inserted and immediately claimed +
/// executed through `auto_execute_one` in the same transaction, so
/// no pending pile-up accrues on this hot path. When AI is disabled
/// the proposal is skipped entirely. Best-effort: suppression
/// failures never fail evaluation.
async fn maybe_propose_suppression(
    pool: &sqlx::PgPool,
    org_id: i32,
    monitor_id: i32,
    rule_id: i32,
) {
    let cutoff = Utc::now() - Duration::minutes(SUPPRESSION_WINDOW_MINUTES);
    let count: i64 = match sqlx::query_scalar(
        "SELECT COUNT(*) FROM anomaly_events \
         WHERE org_id = $1 AND monitor_id = $2 AND rule_id = $3 AND detected_at >= $4",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(rule_id)
    .bind(cutoff)
    .fetch_one(pool)
    .await
    {
        Ok(count) => count,
        Err(_) => return,
    };
    if count < SUPPRESSION_EVENT_THRESHOLD {
        return;
    }
    // Dedup on (org, monitor, rule, action_type, window): a pending
    // row blocks any age (the partial unique index also guards the
    // insert), and an already-executed row blocks re-proposal while
    // the noise episode is still inside the window. The unique index
    // alone cannot do this — auto-execution claims the row out of
    // `pending` immediately, so without the approved-row check every
    // subsequent evaluate past threshold would stack another silence.
    // Failed rows do not block: a later evaluate may retry.
    let pending: Option<i32> = match sqlx::query_scalar(
        "SELECT id FROM agent_proposed_actions \
         WHERE org_id = $1 AND monitor_id = $2 AND rule_id = $3 \
           AND action_type = 'propose_anomaly_suppression' \
           AND (status = 'pending' OR (status = 'approved' AND created_at >= $4)) LIMIT 1",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(rule_id)
    .bind(cutoff)
    .fetch_optional(pool)
    .await
    {
        Ok(pending) => pending,
        Err(_) => return,
    };
    if pending.is_some() {
        return;
    }
    let mut tx = match begin(pool).await {
        Ok(tx) => tx,
        Err(_) => return,
    };
    // Kill switch: no pending pile-up when AI is disabled — unlike
    // incident runs, this path has no incident to re-trigger from.
    let Some(settings) = load_ai_settings(&mut tx, org_id).await else {
        let _ = tx.rollback().await;
        return;
    };
    if !settings.enabled {
        let _ = tx.rollback().await;
        return;
    }
    let investigation_id: i32 = match sqlx::query_scalar(
        "INSERT INTO agent_investigations \
         (org_id, incident_id, source_type, source_id, status, provider, model_name, summary) \
         VALUES ($1, NULL, 'anomaly', $2, 'completed', 'anomaly_suppression', 'deterministic', $3) \
         RETURNING id",
    )
    .bind(org_id)
    .bind(monitor_id)
    .bind(format!(
        "Anomaly suppression proposal for monitor #{monitor_id} rule #{rule_id}"
    ))
    .fetch_one(&mut *tx)
    .await
    {
        Ok(id) => id,
        Err(_) => return,
    };
    let rationale = format!(
        "{count} anomaly events for monitor #{monitor_id} under rule #{rule_id} in the last \
         {SUPPRESSION_WINDOW_MINUTES} minutes. Silencing this monitor for {SUPPRESSION_MINUTES} \
         minutes reduces alert noise; applied autonomously because AI is enabled."
    );
    let payload = json!({
        "monitor_id": monitor_id,
        "rule_id": rule_id,
        "minutes": SUPPRESSION_MINUTES,
        "reason": rationale,
        "event_count": count,
        "window_minutes": SUPPRESSION_WINDOW_MINUTES,
    });
    // The partial unique index on pending suppressions (migration
    // 20260105000000) makes this atomic: a concurrent evaluate that
    // passed the pre-check above inserts no row, and dropping `tx`
    // rolls back the companion investigation so no orphan remains.
    let inserted: Option<i32> = match sqlx::query_scalar(
        "INSERT INTO agent_proposed_actions \
         (investigation_id, org_id, action_type, title, rationale, payload_json, status, \
          monitor_id, rule_id) \
         VALUES ($1, $2, 'propose_anomaly_suppression', $3, $4, $5, 'pending', $6, $7) \
         ON CONFLICT (org_id, monitor_id, rule_id) \
         WHERE (action_type = 'propose_anomaly_suppression' AND status = 'pending') \
         DO NOTHING RETURNING id",
    )
    .bind(investigation_id)
    .bind(org_id)
    .bind(format!(
        "Suppress repeated anomaly noise: monitor #{monitor_id} rule #{rule_id}"
    ))
    .bind(&rationale)
    .bind(serde_json::to_string(&payload).unwrap_or_else(|_| "{}".to_string()))
    .bind(monitor_id)
    .bind(rule_id)
    .fetch_optional(&mut *tx)
    .await
    {
        Ok(inserted) => inserted,
        Err(_) => return,
    };
    if let Some(action_id) = inserted {
        // Claim + execute in the same transaction: the proposal leaves
        // `pending` immediately, so the partial unique index still
        // dedups concurrent evaluates and no approval layer is needed.
        // Confidence 0 marks the deterministic heuristic (no LLM).
        auto_execute_one(
            &mut tx,
            org_id,
            action_id,
            "propose_anomaly_suppression",
            "deterministic",
            &None,
            0,
            None,
            false,
            None,
        )
        .await;
    }
    let _ = tx.commit().await;
}

#[utoipa::path(
    post,
    path = "/api/v1/anomalies/evaluate/{monitor_id}",
    operation_id = "evaluate_monitor",
    params(
        ("monitor_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Evaluate monitor request"),
    responses(
        (status = 200, description = "Evaluate monitor"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn evaluate_monitor(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(monitor_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    // The Python body is optional (`AnomalyEvaluateRequest | None`); an
    // empty body means "all defaults".
    let parsed = if body.is_empty() {
        Value::Object(Default::default())
    } else {
        parse_json_body(&body)?
    };
    let observed_explicit = opt_float_range(&parsed, "observed_value", Some(0.0), None, None)?;
    let rule_id = opt_int_range(&parsed, "rule_id", None, None)?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let monitor = get_org_monitor(pool, org_id, monitor_id).await?;
    let rules: Vec<AnomalyRuleRow> = if let Some(rule_id) = rule_id {
        match get_rule_by_id(pool, rule_id as i32).await? {
            Some(rule) if rule.org_id == org_id && rule.monitor_id == monitor.id => vec![rule],
            _ => return Err(ApiError::not_found("Anomaly rule not found")),
        }
    } else {
        sqlx::query_as::<_, AnomalyRuleRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {RULE_COLUMNS} FROM anomaly_rules \
             WHERE org_id = $1 AND monitor_id = $2 AND is_active = true ORDER BY id"
        )))
        .bind(org_id)
        .bind(monitor.id)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
    };

    let mut results: Vec<AnomalyEvaluationResult> = Vec::new();
    let mut events: Vec<AnomalyEventRead> = Vec::new();
    let observed: Option<f64>;
    if !rules.is_empty() {
        observed = Some(resolve_observed_value(pool, &monitor, observed_explicit).await?);
        // Plan every rule first, generating explanations (and metering
        // them) before opening the write transaction, so no LLM
        // network call is ever held open inside a transaction.
        struct PlannedRule {
            rule: AnomalyRuleRow,
            baseline_mean: Option<f64>,
            baseline_stddev: Option<f64>,
            z_score: Option<f64>,
            sample_count: i64,
            is_anomaly: bool,
            explanation: Option<crate::core::anomaly_explanation::ExplanationOutcome>,
            evidence_hash: Option<String>,
        }
        let mut planned: Vec<PlannedRule> = Vec::new();
        for rule in &rules {
            let values = baseline_values(pool, rule).await?;
            let sample_count = values.len() as i64;
            let (baseline_mean, baseline_stddev, z_score, is_anomaly) =
                match baseline_stats(&values) {
                    None => (None, None, None, false),
                    Some((mean, stddev)) => {
                        let z = z_score_for(observed.unwrap(), mean, stddev);
                        (
                            Some(mean),
                            Some(stddev),
                            Some(z),
                            z.abs() >= rule.z_score_threshold,
                        )
                    }
                };
            let (explanation, evidence_hash) = if is_anomaly {
                let evidence = AnomalyEvidence {
                    monitor_id: rule.monitor_id,
                    rule_id: rule.id,
                    metric: rule.metric.clone(),
                    observed_value: observed.unwrap(),
                    baseline_mean: baseline_mean.unwrap(),
                    baseline_stddev: baseline_stddev.unwrap(),
                    z_score: z_score.unwrap(),
                    z_score_threshold: rule.z_score_threshold,
                    baseline_window_hours: rule.baseline_window_hours,
                    sample_count,
                    correlated_deployment: correlated_deployment(pool, org_id, rule)
                        .await
                        .unwrap_or_default(),
                };
                let hash = evidence_hash(&evidence);
                let outcome = explain_anomaly(&state.config, &evidence).await;
                record_anomaly_ai_run(pool, org_id, &outcome).await;
                (Some(outcome), Some(hash))
            } else {
                (None, None)
            };
            planned.push(PlannedRule {
                rule: rule.clone(),
                baseline_mean,
                baseline_stddev,
                z_score,
                sample_count,
                is_anomaly,
                explanation,
                evidence_hash,
            });
        }
        let mut tx = begin(pool).await?;
        for plan in &planned {
            let mut event = None;
            if plan.is_anomaly {
                let outcome = plan.explanation.as_ref().expect("anomaly has explanation");
                let created: AnomalyEventRead = sqlx::query_as(sqlx::AssertSqlSafe(format!(
                    "INSERT INTO anomaly_events \
                     (org_id, rule_id, monitor_id, observed_value, baseline_mean, \
                      baseline_stddev, z_score, status, explanation, explanation_model, \
                      explanation_confidence, explanation_source, explanation_evidence_hash, \
                      explanation_fallback_reason, explained_at) \
                     VALUES ($1, $2, $3, $4, $5, $6, $7, 'open', $8, $9, $10, $11, $12, $13, now()) \
                     RETURNING {EVENT_COLUMNS}"
                )))
                .bind(org_id)
                .bind(plan.rule.id)
                .bind(plan.rule.monitor_id)
                .bind(observed.unwrap())
                .bind(plan.baseline_mean)
                .bind(plan.baseline_stddev)
                .bind(plan.z_score)
                .bind(&outcome.text)
                .bind(&outcome.model)
                .bind(outcome.confidence)
                .bind(outcome.source)
                .bind(&plan.evidence_hash)
                .bind(&outcome.fallback_reason)
                .fetch_one(&mut *tx)
                .await
                .map_err(|_| ApiError::Internal)?;
                event = Some(created.clone());
                events.push(created);
            }
            results.push(AnomalyEvaluationResult {
                rule_id: plan.rule.id,
                monitor_id: plan.rule.monitor_id,
                metric: plan.rule.metric.clone(),
                observed_value: observed,
                baseline_mean: plan.baseline_mean,
                baseline_stddev: plan.baseline_stddev,
                z_score: plan.z_score,
                z_score_threshold: plan.rule.z_score_threshold,
                sample_count: plan.sample_count,
                is_anomaly: plan.is_anomaly,
                event,
            });
        }
        record_audit(
            &mut *tx,
            org_id,
            "anomaly.evaluate",
            "anomaly_rule",
            Some(&monitor.id.to_string()),
            actor_id(&membership.principal),
            Some(&json!({
                "monitor_id": monitor.id,
                "observed_value": observed,
                "rules_evaluated": results.len(),
                "events_created": events.len(),
            })),
            audit_ip(&headers, peer, &state).as_deref(),
        )
        .await?;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
        // Suppression proposals are evaluated against the committed
        // event set; they are pending-only and never auto-executed.
        for plan in &planned {
            if plan.is_anomaly {
                maybe_propose_suppression(pool, org_id, plan.rule.monitor_id, plan.rule.id).await;
            }
        }
    } else {
        let mut tx = begin(pool).await?;
        record_audit(
            &mut *tx,
            org_id,
            "anomaly.evaluate",
            "anomaly_rule",
            Some(&monitor.id.to_string()),
            actor_id(&membership.principal),
            Some(&json!({
                "monitor_id": monitor.id,
                "observed_value": None::<f64>,
                "rules_evaluated": 0,
                "events_created": 0,
            })),
            audit_ip(&headers, peer, &state).as_deref(),
        )
        .await?;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
    }
    Ok(axum::Json(AnomalyEvaluateResponse {
        monitor_id: monitor.id,
        results,
        events,
    }))
}

// --- Events -------------------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/anomalies/events",
    operation_id = "list_anomaly_events",
    responses(
        (status = 200, description = "List anomaly events", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_anomaly_events(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<axum::Json<AnomalyEventListResponse>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.org_id;
    let status_filter: Option<String> = match params.get("status") {
        None => None,
        Some(value) if value == "open" || value == "acknowledged" => Some(value.clone()),
        Some(_) => {
            return Err(query_param_error(
                "status",
                "Input should be one of: open, acknowledged",
                "enum",
            ))
        }
    };
    let monitor_filter: Option<i64> = match params.get("monitor_id") {
        None => None,
        Some(raw) => Some(raw.parse::<i64>().map_err(|_| {
            query_param_error(
                "monitor_id",
                "Input should be a valid integer",
                "int_parsing",
            )
        })?),
    };
    let limit = parse_query_int(&params, "limit", 50)?;
    if limit < 1 {
        return Err(query_param_error(
            "limit",
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    if limit > 200 {
        return Err(query_param_error(
            "limit",
            "Input should be less than or equal to 200",
            "less_than_equal",
        ));
    }
    let offset = parse_query_int(&params, "offset", 0)?;
    if offset < 0 {
        return Err(query_param_error(
            "offset",
            "Input should be greater than or equal to 0",
            "greater_than_equal",
        ));
    }
    let total: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM anomaly_events WHERE org_id = $1 \
         AND ($2::text IS NULL OR status = $2) \
         AND ($3::bigint IS NULL OR monitor_id = $3)",
    )
    .bind(org_id)
    .bind(&status_filter)
    .bind(monitor_filter)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let rows = sqlx::query_as::<_, AnomalyEventRead>(sqlx::AssertSqlSafe(format!(
        "SELECT {EVENT_COLUMNS} FROM anomaly_events WHERE org_id = $1 \
         AND ($2::text IS NULL OR status = $2) \
         AND ($3::bigint IS NULL OR monitor_id = $3) \
         ORDER BY detected_at DESC, id DESC LIMIT $4 OFFSET $5"
    )))
    .bind(org_id)
    .bind(&status_filter)
    .bind(monitor_filter)
    .bind(limit)
    .bind(offset)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(AnomalyEventListResponse {
        items: rows,
        total,
        limit,
        offset,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/anomalies/suppression-proposals",
    operation_id = "list_anomaly_suppression_proposals",
    responses(
        (status = 200, description = "List anomaly suppression proposals", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_suppression_proposals(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<axum::Json<AnomalySuppressionProposalListResponse>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.org_id;
    let status_filter: Option<String> = match params.get("status") {
        None => None,
        Some(value)
            if matches!(
                value.as_str(),
                "pending" | "approved" | "rejected" | "failed"
            ) =>
        {
            Some(value.clone())
        }
        Some(_) => {
            return Err(query_param_error(
                "status",
                "Input should be one of: pending, approved, rejected, failed",
                "enum",
            ))
        }
    };
    let limit = parse_query_int(&params, "limit", 50)?;
    if !(1..=200).contains(&limit) {
        return Err(query_param_error(
            "limit",
            "Input should be between 1 and 200",
            "greater_than_equal",
        ));
    }
    let offset = parse_query_int(&params, "offset", 0)?;
    if offset < 0 {
        return Err(query_param_error(
            "offset",
            "Input should be greater than or equal to 0",
            "greater_than_equal",
        ));
    }
    let total: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM agent_proposed_actions WHERE org_id = $1 \
         AND action_type = 'propose_anomaly_suppression' \
         AND ($2::text IS NULL OR status = $2)",
    )
    .bind(org_id)
    .bind(&status_filter)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let rows = sqlx::query(sqlx::AssertSqlSafe(format!(
        "SELECT {PROPOSAL_COLUMNS} FROM agent_proposed_actions \
         WHERE org_id = $1 AND action_type = 'propose_anomaly_suppression' \
         AND ($2::text IS NULL OR status = $2) \
         ORDER BY created_at DESC, id DESC LIMIT $3 OFFSET $4"
    )))
    .bind(org_id)
    .bind(&status_filter)
    .bind(limit)
    .bind(offset)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let items = rows
        .into_iter()
        .map(|row| {
            let payload_json: String = row.get("payload_json");
            AnomalySuppressionProposal {
                id: row.get("id"),
                org_id: row.get("org_id"),
                investigation_id: row.get("investigation_id"),
                monitor_id: row.get("monitor_id"),
                rule_id: row.get("rule_id"),
                action_type: row.get("action_type"),
                title: row.get("title"),
                rationale: row.get("rationale"),
                payload: serde_json::from_str(&payload_json)
                    .unwrap_or_else(|_| Value::Object(Default::default())),
                status: row.get("status"),
                decided_by_user_id: row.get("decided_by_user_id"),
                decided_at: row.get("decided_at"),
                execution_result: row.get("execution_result"),
                executed_resource_id: row.get("executed_resource_id"),
                created_at: row.get("created_at"),
            }
        })
        .collect();
    Ok(axum::Json(AnomalySuppressionProposalListResponse {
        items,
        total,
        limit,
        offset,
    }))
}

#[utoipa::path(
    post,
    path = "/api/v1/anomalies/events/{event_id}/ack",
    operation_id = "acknowledge_anomaly_event",
    params(
        ("event_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Acknowledge anomaly event"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn acknowledge_anomaly_event(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(event_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current: AnomalyEventRead = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "SELECT {EVENT_COLUMNS} FROM anomaly_events WHERE id = $1 AND org_id = $2"
    )))
    .bind(event_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Anomaly event not found"))?;
    if current.status == "acknowledged" {
        return Ok(axum::Json(current));
    }
    let mut tx = begin(pool).await?;
    let updated: AnomalyEventRead = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "UPDATE anomaly_events SET status = 'acknowledged' \
         WHERE id = $1 AND org_id = $2 RETURNING {EVENT_COLUMNS}"
    )))
    .bind(current.id)
    .bind(org_id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "anomaly_event.ack",
        "anomaly_event",
        Some(&updated.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "rule_id": updated.rule_id,
            "monitor_id": updated.monitor_id,
            "z_score": updated.z_score,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(updated))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn baseline_stats_uses_population_stddev() {
        let (mean, stddev) = baseline_stats(&[2.0, 4.0, 4.0, 4.0, 5.0, 5.0, 7.0, 9.0]).unwrap();
        assert!((mean - 5.0).abs() < 1e-12);
        assert!((stddev - 2.0).abs() < 1e-12);
    }

    #[test]
    fn baseline_stats_needs_two_samples() {
        assert!(baseline_stats(&[]).is_none());
        assert!(baseline_stats(&[42.0]).is_none());
        assert!(baseline_stats(&[1.0, 2.0]).is_some());
    }

    #[test]
    fn zero_variance_baseline_yields_zero_z_score() {
        assert_eq!(z_score_for(999.0, 10.0, 0.0), 0.0);
        assert_eq!(z_score_for(999.0, 10.0, 1e-13), 0.0);
    }

    #[test]
    fn z_score_is_signed_distance_in_stddevs() {
        assert!((z_score_for(12.0, 10.0, 2.0) - 1.0).abs() < 1e-12);
        assert!((z_score_for(6.0, 10.0, 2.0) + 2.0).abs() < 1e-12);
    }

    #[test]
    fn anomaly_threshold_is_inclusive() {
        let (mean, stddev) = baseline_stats(&[8.0, 12.0]).unwrap();
        let z = z_score_for(14.0, mean, stddev);
        assert!(z.abs() >= 2.0, "z={z} should cross threshold 2.0");
    }
}
