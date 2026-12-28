//! Agentic incident triage — read-back and the human decision loop.
//!
//! Port of `backend/app/api/v1/agent_triage.py`. The engine in
//! `crate::core::agent_triage` does the work; this module only gates,
//! audits, and renders. Every query filters on `org_id`, and a row from
//! another org is indistinguishable from a missing one (404, never 403).
//! Writes require `WriterRole` (owner/admin); reads are open to any org
//! member because evidence is redacted before persistence. The LLM API
//! key is a server-side setting and never appears in a response, a
//! trace, or an audit row.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Path, Query, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Map, Value};
use sqlx::{FromRow, PgPool};

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{as_object, opt_string_len, parse_json_body, validation_error};
use crate::core::agent_triage::{
    approve_proposed_action, reject_proposed_action, run_incident_investigation, AgentTriageError,
    IncidentInfo, InvestigationSnapshot, ProposedAction,
};
use crate::error::ApiError;
use crate::state::AppState;

/// Status filter values accepted on the org-wide history endpoint
/// (Python `Literal["running", "completed", "failed"]` → 422 otherwise).
const INVESTIGATION_STATUSES: [&str; 3] = ["running", "completed", "failed"];

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

fn parse_json_text(text: &str) -> Value {
    serde_json::from_str(text).unwrap_or_else(|_| Value::Object(Map::new()))
}

fn query_param_error(field: &str, msg: &str, typ: &str) -> ApiError {
    validation_error(vec![json!("query"), json!(field)], msg, typ)
}

fn parse_query_i64(params: &HashMap<String, String>, field: &str) -> Result<Option<i64>, ApiError> {
    params
        .get(field)
        .map(|raw| {
            raw.parse::<i64>().map_err(|_| {
                query_param_error(field, "Input should be a valid integer", "int_parsing")
            })
        })
        .transpose()
}

fn parse_limit_offset(params: &HashMap<String, String>) -> Result<(i64, i64), ApiError> {
    let limit = parse_query_i64(params, "limit")?.unwrap_or(20);
    if limit < 1 {
        return Err(query_param_error(
            "limit",
            "Input should be greater than or equal to 1",
            "greater_than_equal",
        ));
    }
    if limit > 100 {
        return Err(query_param_error(
            "limit",
            "Input should be less than or equal to 100",
            "less_than_equal",
        ));
    }
    let offset = parse_query_i64(params, "offset")?.unwrap_or(0);
    if offset < 0 {
        return Err(query_param_error(
            "offset",
            "Input should be greater than or equal to 0",
            "greater_than_equal",
        ));
    }
    Ok((limit, offset))
}

fn parse_status_filter(params: &HashMap<String, String>) -> Result<Option<String>, ApiError> {
    let Some(status) = params.get("status") else {
        return Ok(None);
    };
    if !INVESTIGATION_STATUSES.contains(&status.as_str()) {
        return Err(query_param_error(
            "status",
            "Input should be 'running', 'completed' or 'failed'",
            "enum",
        ));
    }
    Ok(Some(status.clone()))
}

fn parse_optional_incident_id(params: &HashMap<String, String>) -> Result<Option<i32>, ApiError> {
    let Some(raw) = parse_query_i64(params, "incident_id")? else {
        return Ok(None);
    };
    i32::try_from(raw).map(Some).map_err(|_| {
        query_param_error(
            "incident_id",
            "Input should be a valid integer",
            "int_parsing",
        )
    })
}

// --- Response shapes (mirror backend/app/schemas.py) ---------------------------

#[derive(Debug, Serialize)]
pub struct InvestigationRead {
    pub id: i32,
    pub org_id: i32,
    /// NULL for investigations created by non-incident sources (anomaly
    /// suppression proposals); the title lookup is skipped in that case.
    pub incident_id: Option<i32>,
    pub incident_title: Option<String>,
    pub triggered_by_user_id: Option<i32>,
    pub status: String,
    pub provider: String,
    pub model_name: Option<String>,
    pub fallback_reason: Option<String>,
    pub summary: String,
    pub root_cause_hypothesis: String,
    pub confidence_score: i32,
    pub step_count: i64,
    pub pending_action_count: i64,
    pub started_at: DateTime<Utc>,
    pub completed_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize)]
pub struct StepRead {
    pub id: i32,
    pub investigation_id: i32,
    pub org_id: i32,
    pub step_order: i32,
    pub tool_name: String,
    pub status: String,
    pub summary: String,
    pub evidence: Value,
    pub duration_ms: i32,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize)]
pub struct ActionRead {
    pub id: i32,
    pub investigation_id: i32,
    pub org_id: i32,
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
pub struct InvestigationDetailRead {
    #[serde(flatten)]
    base: InvestigationRead,
    pub steps: Vec<StepRead>,
    pub proposed_actions: Vec<ActionRead>,
}

#[derive(Debug, Serialize)]
pub struct InvestigationListResponse {
    pub items: Vec<InvestigationRead>,
    pub total: i64,
    pub limit: i64,
    pub offset: i64,
}

// --- Row shapes ---------------------------------------------------------------

#[derive(FromRow)]
struct InvestigationRow {
    id: i32,
    org_id: i32,
    incident_id: Option<i32>,
    triggered_by_user_id: Option<i32>,
    status: String,
    provider: String,
    model_name: Option<String>,
    fallback_reason: Option<String>,
    summary: String,
    root_cause_hypothesis: String,
    confidence_score: i32,
    started_at: DateTime<Utc>,
    completed_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
}

#[derive(FromRow)]
struct IncidentInfoRow {
    id: i32,
    org_id: i32,
    monitor_id: Option<i32>,
    title: String,
    severity: String,
    status: String,
    started_at: Option<DateTime<Utc>>,
    acknowledged_at: Option<DateTime<Utc>>,
    suppressed_by_dependency: Option<bool>,
    fingerprint: Option<String>,
}

#[derive(FromRow)]
struct StepRow {
    id: i32,
    investigation_id: i32,
    org_id: i32,
    step_order: i32,
    tool_name: String,
    status: String,
    summary: String,
    evidence_json: String,
    duration_ms: i32,
    created_at: DateTime<Utc>,
}

#[derive(FromRow)]
struct ActionRow {
    id: i32,
    investigation_id: i32,
    org_id: i32,
    action_type: String,
    title: String,
    rationale: String,
    payload_json: String,
    status: String,
    decided_by_user_id: Option<i32>,
    decided_at: Option<DateTime<Utc>>,
    execution_result: Option<String>,
    executed_resource_id: Option<i32>,
    created_at: DateTime<Utc>,
}

fn investigation_read(
    row: &InvestigationRow,
    incident_title: Option<String>,
    step_count: i64,
    pending_action_count: i64,
) -> InvestigationRead {
    InvestigationRead {
        id: row.id,
        org_id: row.org_id,
        incident_id: row.incident_id,
        incident_title,
        triggered_by_user_id: row.triggered_by_user_id,
        status: row.status.clone(),
        provider: row.provider.clone(),
        model_name: row.model_name.clone(),
        fallback_reason: row.fallback_reason.clone(),
        summary: row.summary.clone(),
        root_cause_hypothesis: row.root_cause_hypothesis.clone(),
        confidence_score: row.confidence_score,
        step_count,
        pending_action_count,
        started_at: row.started_at,
        completed_at: row.completed_at,
        created_at: row.created_at,
    }
}

fn step_read(row: StepRow) -> StepRead {
    StepRead {
        id: row.id,
        investigation_id: row.investigation_id,
        org_id: row.org_id,
        step_order: row.step_order,
        tool_name: row.tool_name,
        status: row.status,
        summary: row.summary,
        evidence: parse_json_text(&row.evidence_json),
        duration_ms: row.duration_ms,
        created_at: row.created_at,
    }
}

fn action_read_from_row(row: ActionRow) -> ActionRead {
    ActionRead {
        id: row.id,
        investigation_id: row.investigation_id,
        org_id: row.org_id,
        action_type: row.action_type,
        title: row.title,
        rationale: row.rationale,
        payload: parse_json_text(&row.payload_json),
        status: row.status,
        decided_by_user_id: row.decided_by_user_id,
        decided_at: row.decided_at,
        execution_result: row.execution_result,
        executed_resource_id: row.executed_resource_id,
        created_at: row.created_at,
    }
}

fn action_read_from_proposed(action: &ProposedAction) -> ActionRead {
    ActionRead {
        id: action.id,
        investigation_id: action.investigation_id,
        org_id: action.org_id,
        action_type: action.action_type.clone(),
        title: action.title.clone(),
        rationale: action.rationale.clone(),
        payload: action.payload.clone(),
        status: action.status.clone(),
        decided_by_user_id: action.decided_by_user_id,
        decided_at: action.decided_at,
        execution_result: action.execution_result.clone(),
        executed_resource_id: action.executed_resource_id,
        created_at: action.created_at,
    }
}

// --- Read helpers ---------------------------------------------------------------

async fn get_org_incident_info(
    pool: &PgPool,
    org_id: i32,
    incident_id: i32,
) -> Result<IncidentInfo, ApiError> {
    let row = sqlx::query_as::<_, IncidentInfoRow>(
        "SELECT id, org_id, monitor_id, title, severity, status, started_at, \
         acknowledged_at, suppressed_by_dependency, fingerprint FROM incidents \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(incident_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Incident not found"))?;
    Ok(IncidentInfo {
        id: row.id,
        org_id: row.org_id,
        monitor_id: row.monitor_id,
        title: row.title,
        severity: row.severity,
        status: row.status,
        started_at: row.started_at,
        acknowledged_at: row.acknowledged_at,
        suppressed_by_dependency: row.suppressed_by_dependency,
        fingerprint: row.fingerprint,
    })
}

async fn get_org_investigation_row(
    pool: &PgPool,
    org_id: i32,
    investigation_id: i32,
) -> Result<InvestigationRow, ApiError> {
    sqlx::query_as::<_, InvestigationRow>(
        "SELECT id, org_id, incident_id, triggered_by_user_id, status, provider, \
         model_name, fallback_reason, summary, root_cause_hypothesis, \
         confidence_score, started_at, completed_at, created_at \
         FROM agent_investigations WHERE id = $1 AND org_id = $2",
    )
    .bind(investigation_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Investigation not found"))
}

async fn derived_counts(
    pool: &PgPool,
    org_id: i32,
    investigation_ids: &[i32],
) -> Result<HashMap<i32, (i64, i64)>, ApiError> {
    let mut counts: HashMap<i32, (i64, i64)> =
        investigation_ids.iter().map(|id| (*id, (0, 0))).collect();
    if investigation_ids.is_empty() {
        return Ok(counts);
    }
    let step_rows = sqlx::query_as::<_, (i32, i64)>(
        "SELECT investigation_id, count(*) FROM agent_investigation_steps \
         WHERE org_id = $1 AND investigation_id = ANY($2) \
         GROUP BY investigation_id",
    )
    .bind(org_id)
    .bind(investigation_ids)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    for (investigation_id, steps) in step_rows {
        let entry = counts.entry(investigation_id).or_default();
        entry.0 = steps;
    }
    let pending_rows = sqlx::query_as::<_, (i32, i64)>(
        "SELECT investigation_id, count(*) FROM agent_proposed_actions \
         WHERE org_id = $1 AND investigation_id = ANY($2) AND status = 'pending' \
         GROUP BY investigation_id",
    )
    .bind(org_id)
    .bind(investigation_ids)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    for (investigation_id, pending) in pending_rows {
        let entry = counts.entry(investigation_id).or_default();
        entry.1 = pending;
    }
    Ok(counts)
}

async fn incident_titles(
    pool: &PgPool,
    org_id: i32,
    incident_ids: &[i32],
) -> Result<HashMap<i32, String>, ApiError> {
    if incident_ids.is_empty() {
        return Ok(HashMap::new());
    }
    let rows = sqlx::query_as::<_, (i32, String)>(
        "SELECT id, title FROM incidents WHERE org_id = $1 AND id = ANY($2)",
    )
    .bind(org_id)
    .bind(incident_ids)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(rows.into_iter().collect())
}

async fn list_response(
    pool: &PgPool,
    org_id: i32,
    incident_id: Option<i32>,
    status_filter: Option<&str>,
    limit: i64,
    offset: i64,
) -> Result<InvestigationListResponse, ApiError> {
    // `($1::int IS NULL OR ...)` keeps one parameterized statement for
    // every filter combination instead of generating SQL by branch.
    let total: i64 = sqlx::query_scalar(
        "SELECT count(*) FROM agent_investigations \
         WHERE org_id = $1 AND ($2::int IS NULL OR incident_id = $2) \
         AND ($3::text IS NULL OR status = $3)",
    )
    .bind(org_id)
    .bind(incident_id)
    .bind(status_filter)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let rows = sqlx::query_as::<_, InvestigationRow>(
        "SELECT id, org_id, incident_id, triggered_by_user_id, status, provider, \
         model_name, fallback_reason, summary, root_cause_hypothesis, \
         confidence_score, started_at, completed_at, created_at \
         FROM agent_investigations \
         WHERE org_id = $1 AND ($2::int IS NULL OR incident_id = $2) \
         AND ($3::text IS NULL OR status = $3) \
         ORDER BY created_at DESC, id DESC LIMIT $4 OFFSET $5",
    )
    .bind(org_id)
    .bind(incident_id)
    .bind(status_filter)
    .bind(limit)
    .bind(offset)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let investigation_ids: Vec<i32> = rows.iter().map(|r| r.id).collect();
    let counts = derived_counts(pool, org_id, &investigation_ids).await?;
    let mut incident_id_set: Vec<i32> = rows.iter().filter_map(|r| r.incident_id).collect();
    incident_id_set.sort_unstable();
    incident_id_set.dedup();
    let titles = incident_titles(pool, org_id, &incident_id_set).await?;
    let items = rows
        .iter()
        .map(|row| {
            let (step_count, pending) = counts.get(&row.id).copied().unwrap_or((0, 0));
            investigation_read(
                row,
                row.incident_id.and_then(|id| titles.get(&id).cloned()),
                step_count,
                pending,
            )
        })
        .collect();
    Ok(InvestigationListResponse {
        items,
        total,
        limit,
        offset,
    })
}

async fn investigation_detail(
    pool: &PgPool,
    org_id: i32,
    investigation_id: i32,
) -> Result<InvestigationDetailRead, ApiError> {
    let row = get_org_investigation_row(pool, org_id, investigation_id).await?;
    let steps = sqlx::query_as::<_, StepRow>(
        "SELECT id, investigation_id, org_id, step_order, tool_name, status, \
         summary, evidence_json, duration_ms, created_at \
         FROM agent_investigation_steps \
         WHERE investigation_id = $1 AND org_id = $2 \
         ORDER BY step_order ASC, id ASC",
    )
    .bind(investigation_id)
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let actions = sqlx::query_as::<_, ActionRow>(
        "SELECT id, investigation_id, org_id, action_type, title, rationale, \
         payload_json, status, decided_by_user_id, decided_at, \
         execution_result, executed_resource_id, created_at \
         FROM agent_proposed_actions \
         WHERE investigation_id = $1 AND org_id = $2 ORDER BY id ASC",
    )
    .bind(investigation_id)
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    // Non-incident investigations (anomaly suppression) carry NULL
    // incident_id and have no incident title to resolve.
    let incident_title = match row.incident_id {
        Some(incident_id) => sqlx::query_scalar::<_, String>(
            "SELECT title FROM incidents WHERE id = $1 AND org_id = $2",
        )
        .bind(incident_id)
        .bind(org_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?,
        None => None,
    };
    let pending = actions.iter().filter(|a| a.status == "pending").count() as i64;
    Ok(InvestigationDetailRead {
        base: investigation_read(&row, incident_title, steps.len() as i64, pending),
        steps: steps.into_iter().map(step_read).collect(),
        proposed_actions: actions.into_iter().map(action_read_from_row).collect(),
    })
}

// --- Handlers: reads -------------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}/investigations",
    operation_id = "list_incident_investigations",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List incident investigations", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_incident_investigations(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Json<InvestigationListResponse>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let incident = get_org_incident_info(pool, org_id, incident_id).await?;
    let (limit, offset) = parse_limit_offset(&params)?;
    Ok(Json(
        list_response(pool, org_id, Some(incident.id), None, limit, offset).await?,
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/agent-investigations",
    operation_id = "list_investigations",
    responses(
        (status = 200, description = "List investigations", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_investigations(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Json<InvestigationListResponse>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let incident_id = parse_optional_incident_id(&params)?;
    let status_filter = parse_status_filter(&params)?;
    let (limit, offset) = parse_limit_offset(&params)?;
    Ok(Json(
        list_response(
            pool,
            org_id,
            incident_id,
            status_filter.as_deref(),
            limit,
            offset,
        )
        .await?,
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/agent-investigations/{investigation_id}",
    operation_id = "get_investigation",
    params(
        ("investigation_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get investigation", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_investigation(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(investigation_id): Path<i32>,
) -> Result<Json<InvestigationDetailRead>, ApiError> {
    let pool = state.require_pool()?;
    Ok(Json(
        investigation_detail(pool, membership.membership.org_id, investigation_id).await?,
    ))
}

// --- Handlers: trigger ---------------------------------------------------------

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/investigations",
    operation_id = "trigger_incident_investigation",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 201, description = "Trigger incident investigation", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn trigger_incident_investigation(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<(StatusCode, Json<InvestigationDetailRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let incident = get_org_incident_info(pool, org_id, incident_id).await?;
    let actor = actor_id(&membership.principal);
    let mut tx = begin(pool).await?;
    let snapshot: InvestigationSnapshot =
        run_incident_investigation(&mut tx, &state.config, &incident, actor)
            .await
            .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "agent_investigation.triggered",
        "agent_investigation",
        Some(&snapshot.id.to_string()),
        actor,
        Some(&json!({
            "incident_id": incident.id,
            "status": snapshot.status,
            "provider": snapshot.provider,
            "model_name": snapshot.model_name,
            "fallback_reason": snapshot.fallback_reason,
            "confidence_score": snapshot.confidence_score,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let detail = investigation_detail(pool, org_id, snapshot.id).await?;
    Ok((StatusCode::CREATED, Json(detail)))
}

// --- Handlers: approve / reject ------------------------------------------------

#[utoipa::path(
    post,
    path = "/api/v1/agent-proposed-actions/{action_id}/approve",
    operation_id = "approve_agent_action",
    params(
        ("action_id" = i32, Path),
    ),
    responses(
        (status = 201, description = "Approve agent action", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn approve_agent_action(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(action_id): Path<i32>,
) -> Result<Json<ActionRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let actor = actor_id(&membership.principal);
    let mut tx = begin(pool).await?;
    let outcome = match approve_proposed_action(&mut tx, org_id, action_id, actor).await {
        Ok(outcome) => outcome,
        Err(AgentTriageError::Conflict(msg)) => {
            let _ = tx.rollback().await;
            return Err(ApiError::conflict(msg));
        }
        // The core parked the proposal as `failed` before raising; commit
        // that state so it survives, then surface the HTTP status.
        Err(AgentTriageError::TargetMissing(msg)) => {
            tx.commit().await.map_err(|_| ApiError::Internal)?;
            return Err(ApiError::not_found(msg));
        }
        Err(AgentTriageError::Invalid(msg) | AgentTriageError::Unsupported(msg)) => {
            tx.commit().await.map_err(|_| ApiError::Internal)?;
            return Err(ApiError::unprocessable(msg));
        }
        Err(AgentTriageError::Db(_)) => {
            let _ = tx.rollback().await;
            return Err(ApiError::Internal);
        }
    };
    // Anomaly-sourced investigations have a NULL `incident_id`;
    // decode as `Option<Option<i32>>` so that row does not 500.
    let incident_id: Option<Option<i32>> = sqlx::query_scalar(
        "SELECT incident_id FROM agent_investigations WHERE id = $1 AND org_id = $2",
    )
    .bind(outcome.action.investigation_id)
    .bind(org_id)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let incident_id = incident_id.flatten();
    record_audit(
        &mut *tx,
        org_id,
        "agent_action.approved",
        "agent_proposed_action",
        Some(&outcome.action.id.to_string()),
        actor,
        Some(&json!({
            "action_type": outcome.action.action_type,
            "investigation_id": outcome.action.investigation_id,
            "incident_id": incident_id,
            // Audit the clipped value stamped on the row (Python parity).
            "execution_result": outcome.action.execution_result,
            "executed_resource_id": outcome.executed_resource_id,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(action_read_from_proposed(&outcome.action)))
}

#[utoipa::path(
    post,
    path = "/api/v1/agent-proposed-actions/{action_id}/reject",
    operation_id = "reject_agent_action",
    params(
        ("action_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Reject agent action request"),
    responses(
        (status = 201, description = "Reject agent action", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn reject_agent_action(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(action_id): Path<i32>,
    body: Bytes,
) -> Result<Json<ActionRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let actor = actor_id(&membership.principal);
    // The reject body is optional: a bare POST or `{}` rejects with no
    // reason. When present, `reason` is at most 500 chars (Python).
    let reason: Option<String> = if body.is_empty() {
        None
    } else {
        let parsed = parse_json_body(&body)?;
        as_object(&parsed)?;
        opt_string_len(&parsed, "reason", None, Some(500))?
    };
    let mut tx = begin(pool).await?;
    let action =
        match reject_proposed_action(&mut tx, org_id, action_id, actor, reason.as_deref()).await {
            Ok(action) => action,
            Err(AgentTriageError::Conflict(msg)) => {
                let _ = tx.rollback().await;
                return Err(ApiError::conflict(msg));
            }
            Err(AgentTriageError::TargetMissing(msg)) => {
                let _ = tx.rollback().await;
                return Err(ApiError::not_found(msg));
            }
            // Reject never raises these by construction; if it somehow
            // does, treat it as an internal error rather than leak it.
            Err(
                AgentTriageError::Db(_)
                | AgentTriageError::Invalid(_)
                | AgentTriageError::Unsupported(_),
            ) => {
                let _ = tx.rollback().await;
                return Err(ApiError::Internal);
            }
        };
    // The reason lives only on the row (`execution_result`); audit
    // metadata carries just the type and investigation link.
    record_audit(
        &mut *tx,
        org_id,
        "agent_action.rejected",
        "agent_proposed_action",
        Some(&action.id.to_string()),
        actor,
        Some(&json!({
            "action_type": action.action_type,
            "investigation_id": action.investigation_id,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(action_read_from_proposed(&action)))
}
