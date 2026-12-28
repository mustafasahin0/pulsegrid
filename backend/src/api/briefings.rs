//! M5: AI status updates, postmortem drafting/publishing, and
//! NL-described briefings.
//!
//! Safety posture:
//! * Status-update drafts are generated from scrubbed incident
//!   evidence (LLM when configured, deterministic fallback otherwise)
//!   and stored as `draft` rows only. They post to `incident_updates`
//!   exclusively through an atomic owner/admin approval claim.
//!   Drafts default to `is_public = false`.
//! * Postmortem drafting upserts an *unpublished* row
//!   (`published_at = NULL`, `is_public = false`) and never overwrites
//!   a published postmortem. Publishing is a separate owner/admin
//!   endpoint — the only path that sets `published_at` for a draft.
//!   Subscriber fan-out happens downstream of publish only.
//! * Briefings parse a natural-language prompt into a cadence ×
//!   report-type spec (LLM when configured, keyword fallback
//!   otherwise) and generate into `report_runs` via the existing
//!   `reports` engine. `scheduled_reports` is untouched (M7 retires it).
//! * Every query is org-scoped; writes require a writer role and
//!   approvals/publishes require owner/admin; every decision is
//!   audit-logged with redacted, prompt-free metadata.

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
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::{require_role, CurrentMembership};
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_object, field_present, opt_bool, parse_json_body, req_string_len, validation_error,
};
use crate::core::drafting::{
    draft_postmortem, draft_status_update, parse_briefing_prompt, IncidentFacts,
    BRIEFING_PROMPT_MAX,
};
use crate::core::reports::{compute_report_digest, report_period};
use crate::error::ApiError;
use crate::state::AppState;

const DRAFT_COLUMNS: &str =
    "id, org_id, incident_id, message, is_public, status, source, created_by, created_at, updated_at";
const BRIEFING_COLUMNS: &str = "id, org_id, name, prompt, cadence, report_type, \
     recipients_json, is_active, last_generated_at, created_by, created_at, updated_at";
const BRIEFING_RUN_COLUMNS: &str =
    "id, briefing_id, period_start, period_end, summary_json, status, created_at";

fn require_owner_admin(membership: &CurrentMembership) -> Result<(), ApiError> {
    require_role(&membership.membership, &["owner", "admin"])
}

/// Postmortem row tuple: (id, summary, root_cause, impact,
/// action_items_json, is_public, published_at).
type PostmortemTuple = (
    i32,
    Option<String>,
    Option<String>,
    Option<String>,
    String,
    bool,
    Option<DateTime<Utc>>,
);

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

#[derive(Debug, FromRow)]
struct StatusDraftRow {
    id: i32,
    org_id: i32,
    incident_id: i32,
    message: String,
    is_public: bool,
    status: String,
    source: String,
    created_by: Option<i32>,
    created_at: DateTime<Utc>,
    updated_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct StatusUpdateDraftRead {
    pub id: i32,
    pub org_id: i32,
    pub incident_id: i32,
    pub message: String,
    pub is_public: bool,
    pub status: String,
    pub source: String,
    pub created_by: Option<i32>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

fn draft_read(row: &StatusDraftRow) -> StatusUpdateDraftRead {
    StatusUpdateDraftRead {
        id: row.id,
        org_id: row.org_id,
        incident_id: row.incident_id,
        message: row.message.clone(),
        is_public: row.is_public,
        status: row.status.clone(),
        source: row.source.clone(),
        created_by: row.created_by,
        created_at: row.created_at,
        updated_at: row.updated_at,
    }
}

async fn load_org_draft(
    pool: &PgPool,
    org_id: i32,
    draft_id: i32,
) -> Result<StatusDraftRow, ApiError> {
    sqlx::query_as::<_, StatusDraftRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {DRAFT_COLUMNS} FROM status_update_drafts WHERE id = $1 AND org_id = $2"
    )))
    .bind(draft_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Status update draft not found"))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/status-update-drafts",
    operation_id = "create_status_update_draft",
    params(("incident_id" = i32, Path)),
    responses(
        (status = 201, description = "Draft created (never posted automatically)", body = StatusUpdateDraftRead),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Incident not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_status_update_draft(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<(StatusCode, Json<StatusUpdateDraftRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let facts = IncidentFacts::load(pool, org_id, incident_id).await?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    let id = draft_status_update(
        pool,
        &state.config,
        &facts,
        actor_id(&membership.principal),
        ip,
    )
    .await?;
    let row = load_org_draft(pool, org_id, id).await?;
    Ok((StatusCode::CREATED, Json(draft_read(&row))))
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}/status-update-drafts",
    operation_id = "list_status_update_drafts",
    params(("incident_id" = i32, Path)),
    responses(
        (status = 200, description = "Status update drafts, newest first", body = [StatusUpdateDraftRead]),
        (status = 404, description = "Incident not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_status_update_drafts(
    State(state): State<Arc<AppState>>,
    Path(incident_id): Path<i32>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<Vec<StatusUpdateDraftRead>>, ApiError> {
    let pool = state.require_pool()?;
    // Org-scope check: the incident must belong to the caller's org.
    let _facts = IncidentFacts::load(pool, membership.org_id, incident_id).await?;
    let rows = sqlx::query_as::<_, StatusDraftRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {DRAFT_COLUMNS} FROM status_update_drafts \
         WHERE incident_id = $1 AND org_id = $2 ORDER BY created_at DESC, id DESC LIMIT 50"
    )))
    .bind(incident_id)
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(draft_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/status-update-drafts/{draft_id}/approve",
    operation_id = "approve_status_update_draft",
    params(
        ("incident_id" = i32, Path),
        ("draft_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Draft approved and posted", body = StatusUpdateDraftRead),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Draft not found"),
        (status = 409, description = "Draft already decided"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn approve_status_update_draft(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path((incident_id, draft_id)): Path<(i32, i32)>,
) -> Result<Json<StatusUpdateDraftRead>, ApiError> {
    require_owner_admin(&membership)?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let draft = load_org_draft(pool, org_id, draft_id).await?;
    if draft.incident_id != incident_id {
        return Err(ApiError::not_found("Status update draft not found"));
    }
    let incident_status = IncidentFacts::load(pool, org_id, incident_id).await?.status;
    let mut tx = begin(pool).await?;
    // Atomic claim: only the winner posts. A lost race is a 409, and
    // the winner's insert is the single incident_updates row.
    let claimed = sqlx::query(
        "UPDATE status_update_drafts SET status = 'approved', updated_at = now() \
         WHERE id = $1 AND org_id = $2 AND status = 'draft'",
    )
    .bind(draft_id)
    .bind(org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if claimed.rows_affected() == 0 {
        let _ = tx.rollback().await;
        return Err(ApiError::conflict("Status update draft is already decided"));
    }
    sqlx::query(
        "INSERT INTO incident_updates (incident_id, message, is_public, status) \
         VALUES ($1, $2, $3, $4)",
    )
    .bind(incident_id)
    .bind(&draft.message)
    .bind(draft.is_public)
    .bind(&incident_status)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    sqlx::query(
        "UPDATE status_update_drafts SET status = 'posted', updated_at = now() \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(draft_id)
    .bind(org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "status_update.draft_approved",
        "status_update_draft",
        Some(&draft_id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"incident_id": incident_id, "is_public": draft.is_public})),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let row = load_org_draft(pool, org_id, draft_id).await?;
    Ok(Json(draft_read(&row)))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/status-update-drafts/{draft_id}/reject",
    operation_id = "reject_status_update_draft",
    params(
        ("incident_id" = i32, Path),
        ("draft_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Draft rejected", body = StatusUpdateDraftRead),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Draft not found"),
        (status = 409, description = "Draft already decided"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn reject_status_update_draft(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path((incident_id, draft_id)): Path<(i32, i32)>,
) -> Result<Json<StatusUpdateDraftRead>, ApiError> {
    require_owner_admin(&membership)?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let draft = load_org_draft(pool, org_id, draft_id).await?;
    if draft.incident_id != incident_id {
        return Err(ApiError::not_found("Status update draft not found"));
    }
    let mut tx = begin(pool).await?;
    let claimed = sqlx::query(
        "UPDATE status_update_drafts SET status = 'rejected', updated_at = now() \
         WHERE id = $1 AND org_id = $2 AND status = 'draft'",
    )
    .bind(draft_id)
    .bind(org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if claimed.rows_affected() == 0 {
        let _ = tx.rollback().await;
        return Err(ApiError::conflict("Status update draft is already decided"));
    }
    record_audit(
        &mut *tx,
        org_id,
        "status_update.draft_rejected",
        "status_update_draft",
        Some(&draft_id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"incident_id": incident_id})),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let row = load_org_draft(pool, org_id, draft_id).await?;
    Ok(Json(draft_read(&row)))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/postmortem/draft",
    operation_id = "draft_postmortem",
    params(("incident_id" = i32, Path)),
    responses(
        (status = 200, description = "Unpublished draft generated", body = serde_json::Value),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Incident not found"),
        (status = 409, description = "Incident is not resolved yet"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn draft_postmortem_handler(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Json<Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let facts = IncidentFacts::load(pool, org_id, incident_id).await?;
    if facts.status != "resolved" {
        return Err(ApiError::conflict(
            "Postmortem drafts are generated for resolved incidents",
        ));
    }
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    draft_postmortem(
        pool,
        &state.config,
        &facts,
        actor_id(&membership.principal),
        ip,
    )
    .await?;
    // Re-read through the existing postmortem shape via the incidents
    // module's read path is not public; return the stored row here.
    let row: PostmortemTuple = sqlx::query_as(
        "SELECT id, summary, root_cause, impact, action_items_json, is_public, published_at \
             FROM postmortems WHERE incident_id = $1 AND org_id = $2",
    )
    .bind(incident_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::Internal)?;
    Ok(Json(json!({
        "id": row.0,
        "org_id": org_id,
        "incident_id": incident_id,
        "summary": row.1,
        "root_cause": row.2,
        "impact": row.3,
        "action_items": serde_json::from_str::<Value>(&row.4).unwrap_or(Value::Array(vec![])),
        "is_public": row.5,
        "published_at": row.6,
        "draft": row.6.is_none(),
    })))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/postmortem/publish",
    operation_id = "publish_postmortem",
    params(("incident_id" = i32, Path)),
    responses(
        (status = 200, description = "Postmortem published", body = serde_json::Value),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Postmortem not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn publish_postmortem(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Json<Value>, ApiError> {
    require_owner_admin(&membership)?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    // Org-scope the incident first so a foreign incident id is 404.
    let _ = IncidentFacts::load(pool, org_id, incident_id).await?;
    let mut tx = begin(pool).await?;
    // Publish is idempotent: only the first call stamps published_at.
    // This is the only draft path that sets published_at.
    let row: Option<PostmortemTuple> = sqlx::query_as(
        "UPDATE postmortems SET is_public = true, \
             published_at = COALESCE(published_at, now()), updated_at = now() \
             WHERE incident_id = $1 AND org_id = $2 \
             RETURNING id, summary, root_cause, impact, action_items_json, is_public, published_at",
    )
    .bind(incident_id)
    .bind(org_id)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(row) = row else {
        let _ = tx.rollback().await;
        return Err(ApiError::not_found("Postmortem not found"));
    };
    record_audit(
        &mut *tx,
        org_id,
        "postmortem.publish",
        "postmortem",
        Some(&incident_id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"incident_id": incident_id})),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(json!({
        "id": row.0,
        "org_id": org_id,
        "incident_id": incident_id,
        "summary": row.1,
        "root_cause": row.2,
        "impact": row.3,
        "action_items": serde_json::from_str::<Value>(&row.4).unwrap_or(Value::Array(vec![])),
        "is_public": row.5,
        "published_at": row.6,
        "draft": false,
    })))
}

// --- Briefings ---------------------------------------------------------------

#[derive(Debug, FromRow)]
struct BriefingRow {
    id: i32,
    org_id: i32,
    name: String,
    prompt: String,
    cadence: String,
    report_type: String,
    recipients_json: String,
    is_active: bool,
    last_generated_at: Option<DateTime<Utc>>,
    created_by: Option<i32>,
    created_at: DateTime<Utc>,
    updated_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct BriefingRead {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub prompt: String,
    pub cadence: String,
    pub report_type: String,
    pub recipients: Vec<String>,
    pub is_active: bool,
    pub last_generated_at: Option<DateTime<Utc>>,
    pub created_by: Option<i32>,
    pub created_at: DateTime<Utc>,
    pub updated_at: DateTime<Utc>,
}

fn briefing_read(row: &BriefingRow) -> BriefingRead {
    BriefingRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        prompt: row.prompt.clone(),
        cadence: row.cadence.clone(),
        report_type: row.report_type.clone(),
        recipients: serde_json::from_str(&row.recipients_json).unwrap_or_default(),
        is_active: row.is_active,
        last_generated_at: row.last_generated_at,
        created_by: row.created_by,
        created_at: row.created_at,
        updated_at: row.updated_at,
    }
}

async fn get_org_briefing(
    pool: &PgPool,
    org_id: i32,
    briefing_id: i32,
) -> Result<BriefingRow, ApiError> {
    sqlx::query_as::<_, BriefingRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {BRIEFING_COLUMNS} FROM briefings WHERE id = $1 AND org_id = $2"
    )))
    .bind(briefing_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Briefing not found"))
}

fn parse_recipients(body: &Value) -> Result<Vec<String>, ApiError> {
    let Some(raw) = body.get("recipients") else {
        return Ok(Vec::new());
    };
    let Some(items) = raw.as_array() else {
        return Err(validation_error(
            loc("recipients"),
            "Input should be a valid list",
            "list_type",
        ));
    };
    let mut out = Vec::with_capacity(items.len());
    for (idx, item) in items.iter().enumerate() {
        let Some(addr) = item.as_str() else {
            return Err(validation_error(
                vec![json!("body"), json!("recipients"), json!(idx)],
                "Input should be a valid string",
                "string_type",
            ));
        };
        let trimmed = addr.trim();
        if trimmed.is_empty() || trimmed.chars().any(|c| c.is_whitespace() || c.is_control()) {
            return Err(validation_error(
                vec![json!("body"), json!("recipients"), json!(idx)],
                "value is not a valid email address",
                "value_error",
            ));
        }
        let mut parts = trimmed.split('@');
        let (Some(local), Some(domain)) = (parts.next(), parts.next()) else {
            return Err(validation_error(
                vec![json!("body"), json!("recipients"), json!(idx)],
                "value is not a valid email address",
                "value_error",
            ));
        };
        let labels: Vec<&str> = domain.split('.').collect();
        if parts.next().is_some()
            || local.is_empty()
            || domain.is_empty()
            || labels.len() < 2
            || labels.iter().any(|l| l.is_empty())
        {
            return Err(validation_error(
                vec![json!("body"), json!("recipients"), json!(idx)],
                "value is not a valid email address",
                "value_error",
            ));
        }
        out.push(trimmed.to_string());
    }
    Ok(out)
}

#[utoipa::path(
    post,
    path = "/api/v1/briefings",
    operation_id = "create_briefing",
    request_body(content = serde_json::Value, description = "BriefingCreateRequest"),
    responses(
        (status = 201, description = "Created", body = BriefingRead),
        (status = 403, description = "Requires a writer role"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_briefing(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<(StatusCode, Json<BriefingRead>), ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    as_object(&parsed)?;
    let prompt_raw = req_string_len(&parsed, "prompt", 1, BRIEFING_PROMPT_MAX)?;
    let prompt = prompt_raw.trim().to_string();
    if prompt.is_empty() {
        return Err(validation_error(
            loc("prompt"),
            "String should have at least 1 character",
            "string_too_short",
        ));
    }
    let recipients = parse_recipients(&parsed)?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let spec = parse_briefing_prompt(pool, &state.config, org_id, &prompt).await;
    let mut tx = begin(pool).await?;
    let row = sqlx::query_as::<_, BriefingRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO briefings (org_id, name, prompt, cadence, report_type, recipients_json, \
         created_by) VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING {BRIEFING_COLUMNS}"
    )))
    .bind(org_id)
    .bind(&spec.name)
    .bind(&prompt)
    .bind(&spec.cadence)
    .bind(&spec.report_type)
    .bind(serde_json::to_string(&recipients).unwrap_or_else(|_| "[]".to_string()))
    .bind(actor_id(&membership.principal))
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "briefing.create",
        "briefing",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": row.name,
            "cadence": row.cadence,
            "report_type": row.report_type,
        })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(briefing_read(&row))))
}

#[utoipa::path(
    get,
    path = "/api/v1/briefings",
    operation_id = "list_briefings",
    responses(
        (status = 200, description = "Briefings", body = [BriefingRead]),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_briefings(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<Vec<BriefingRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, BriefingRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {BRIEFING_COLUMNS} FROM briefings WHERE org_id = $1 ORDER BY created_at DESC, id DESC"
    )))
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(briefing_read).collect()))
}

#[utoipa::path(
    get,
    path = "/api/v1/briefings/{briefing_id}",
    operation_id = "get_briefing",
    params(("briefing_id" = i32, Path)),
    responses(
        (status = 200, description = "Briefing", body = BriefingRead),
        (status = 404, description = "Briefing not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn get_briefing(
    State(state): State<Arc<AppState>>,
    Path(briefing_id): Path<i32>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<BriefingRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_briefing(pool, membership.org_id, briefing_id).await?;
    Ok(Json(briefing_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/briefings/{briefing_id}",
    operation_id = "patch_briefing",
    params(("briefing_id" = i32, Path)),
    request_body(content = serde_json::Value, description = "BriefingPatchRequest"),
    responses(
        (status = 200, description = "Updated", body = BriefingRead),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Briefing not found"),
        (status = 422, description = "Validation error"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn patch_briefing(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(briefing_id): Path<i32>,
    body: Bytes,
) -> Result<Json<BriefingRead>, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    as_object(&parsed)?;
    let new_name = if field_present(&parsed, "name") {
        Some(req_string_len(&parsed, "name", 1, 120)?)
    } else {
        None
    };
    let new_is_active = opt_bool(&parsed, "is_active")?;
    let new_recipients = if field_present(&parsed, "recipients") {
        Some(parse_recipients(&parsed)?)
    } else {
        None
    };
    let new_prompt = if field_present(&parsed, "prompt") {
        let raw = req_string_len(&parsed, "prompt", 1, BRIEFING_PROMPT_MAX)?;
        let trimmed = raw.trim().to_string();
        if trimmed.is_empty() {
            return Err(validation_error(
                loc("prompt"),
                "String should have at least 1 character",
                "string_too_short",
            ));
        }
        Some(trimmed)
    } else {
        None
    };
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let mut row = get_org_briefing(pool, org_id, briefing_id).await?;
    let name_explicit = new_name.is_some();
    if let Some(name) = new_name {
        row.name = name;
    }
    if let Some(active) = new_is_active {
        row.is_active = active;
    }
    if let Some(recipients) = &new_recipients {
        row.recipients_json =
            serde_json::to_string(recipients).unwrap_or_else(|_| "[]".to_string());
    }
    if let Some(prompt) = new_prompt {
        // Re-derive the spec from the new prompt so cadence/report_type
        // cannot go stale against what generation actually runs.
        let spec = parse_briefing_prompt(pool, &state.config, org_id, &prompt).await;
        row.prompt = prompt;
        row.cadence = spec.cadence;
        row.report_type = spec.report_type;
        if !name_explicit {
            row.name = spec.name;
        }
    }
    let mut tx = begin(pool).await?;
    let updated = sqlx::query_as::<_, BriefingRow>(sqlx::AssertSqlSafe(format!(
        "UPDATE briefings SET name = $1, prompt = $2, cadence = $3, report_type = $4, \
         recipients_json = $5, is_active = $6, \
         updated_at = now() WHERE id = $7 AND org_id = $8 RETURNING {BRIEFING_COLUMNS}"
    )))
    .bind(&row.name)
    .bind(&row.prompt)
    .bind(&row.cadence)
    .bind(&row.report_type)
    .bind(&row.recipients_json)
    .bind(row.is_active)
    .bind(briefing_id)
    .bind(org_id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "briefing.update",
        "briefing",
        Some(&briefing_id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": updated.name,
            "cadence": updated.cadence,
            "report_type": updated.report_type,
            "is_active": updated.is_active,
        })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(briefing_read(&updated)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/briefings/{briefing_id}",
    operation_id = "delete_briefing",
    params(("briefing_id" = i32, Path)),
    responses(
        (status = 204, description = "Deleted"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Briefing not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_briefing(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(briefing_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let row = get_org_briefing(pool, org_id, briefing_id).await?;
    let mut tx = begin(pool).await?;
    sqlx::query("DELETE FROM briefings WHERE id = $1 AND org_id = $2")
        .bind(row.id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "briefing.delete",
        "briefing",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"name": row.name})),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[derive(Debug, FromRow)]
struct BriefingRunRow {
    id: i32,
    briefing_id: Option<i32>,
    period_start: DateTime<Utc>,
    period_end: DateTime<Utc>,
    summary_json: String,
    status: String,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct BriefingRunRead {
    pub id: i32,
    pub briefing_id: Option<i32>,
    pub period_start: DateTime<Utc>,
    pub period_end: DateTime<Utc>,
    pub summary: Value,
    pub status: String,
    pub created_at: DateTime<Utc>,
}

fn briefing_run_read(row: &BriefingRunRow) -> BriefingRunRead {
    BriefingRunRead {
        id: row.id,
        briefing_id: row.briefing_id,
        period_start: row.period_start,
        period_end: row.period_end,
        summary: serde_json::from_str(&row.summary_json).unwrap_or(Value::Null),
        status: row.status.clone(),
        created_at: row.created_at,
    }
}

#[utoipa::path(
    post,
    path = "/api/v1/briefings/{briefing_id}/generate",
    operation_id = "generate_briefing",
    params(("briefing_id" = i32, Path)),
    responses(
        (status = 200, description = "Generated run", body = BriefingRunRead),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Briefing not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn generate_briefing(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(briefing_id): Path<i32>,
) -> Result<Json<BriefingRunRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let briefing = get_org_briefing(pool, org_id, briefing_id).await?;
    let now = Utc::now();
    let (period_start, period_end) = report_period(&briefing.cadence, now)?;
    let digest = compute_report_digest(
        pool,
        org_id,
        &briefing.report_type,
        period_start,
        period_end,
    )
    .await?;
    let mut tx = begin(pool).await?;
    let run = sqlx::query_as::<_, BriefingRunRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO report_runs (report_id, briefing_id, period_start, period_end, \
         summary_json, status) VALUES (NULL, $1, $2, $3, $4, 'completed') \
         RETURNING {BRIEFING_RUN_COLUMNS}"
    )))
    .bind(briefing.id)
    .bind(period_start)
    .bind(period_end)
    .bind(digest.to_string())
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    sqlx::query("UPDATE briefings SET last_generated_at = $1, updated_at = now() WHERE id = $2 AND org_id = $3")
        .bind(period_end)
        .bind(briefing.id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "briefing.generate",
        "briefing",
        Some(&briefing.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": briefing.name,
            "cadence": briefing.cadence,
            "report_type": briefing.report_type,
            "run_id": run.id,
        })),
        request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(briefing_run_read(&run)))
}

#[utoipa::path(
    get,
    path = "/api/v1/briefings/{briefing_id}/runs",
    operation_id = "list_briefing_runs",
    params(
        ("briefing_id" = i32, Path),
        ("limit" = Option<i64>, Query, description = "Page size (1-200, default 50)"),
        ("offset" = Option<i64>, Query, description = "Row offset (default 0)"),
    ),
    responses(
        (status = 200, description = "Briefing runs, newest first", body = [BriefingRunRead]),
        (status = 404, description = "Briefing not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_briefing_runs(
    State(state): State<Arc<AppState>>,
    Path(briefing_id): Path<i32>,
    Query(params): Query<HashMap<String, String>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<Vec<BriefingRunRead>>, ApiError> {
    let pool = state.require_pool()?;
    let _briefing = get_org_briefing(pool, membership.org_id, briefing_id).await?;
    let limit: i64 = params
        .get("limit")
        .map(|v| v.parse().unwrap_or(50))
        .unwrap_or(50);
    if !(1..=200).contains(&limit) {
        return Err(validation_error(
            vec![json!("query"), json!("limit")],
            "Input should be between 1 and 200",
            "range",
        ));
    }
    let offset: i64 = params
        .get("offset")
        .map(|v| v.parse().unwrap_or(0))
        .unwrap_or(0);
    if offset < 0 {
        return Err(validation_error(
            vec![json!("query"), json!("offset")],
            "Input should be greater than or equal to 0",
            "greater_than_equal",
        ));
    }
    let rows = sqlx::query_as::<_, BriefingRunRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {BRIEFING_RUN_COLUMNS} FROM report_runs WHERE briefing_id = $1 \
         ORDER BY created_at DESC, id DESC LIMIT $2 OFFSET $3"
    )))
    .bind(briefing_id)
    .bind(limit)
    .bind(offset)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(briefing_run_read).collect()))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn recipient_validation() {
        assert!(parse_recipients(&json!({})).unwrap().is_empty());
        assert_eq!(
            parse_recipients(&json!({"recipients": [" a@b.co "]})).unwrap(),
            vec!["a@b.co"]
        );
        assert!(parse_recipients(&json!({"recipients": ["nope"]})).is_err());
        assert!(parse_recipients(&json!({"recipients": "x"})).is_err());
    }
}
