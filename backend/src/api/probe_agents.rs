//! Probe agent registry, enrollment, key rotation, and the agent
//! data plane (`/me/*`), ported from
//! `backend/app/api/v1/probe_agents.py` and
//! `backend/app/api/deps.py` (`get_current_probe_agent`).
//!
//! Legacy agents authenticate with `X-Agent-Token` (SHA-256 hash at
//! rest, raw token shown exactly once); signed agents authenticate
//! with HMAC signatures over the raw request (see
//! `crate::core::agent_signing`). Result ingestion feeds the shared
//! worker single-result apply path (`worker::incidents::apply_probe_agent_result`)
//! — incidents, thresholds, maintenance/cascade suppression, alerts,
//! webhooks, and remediation behave exactly as for cloud checks —
//! with the #183 monotonicity guard (409 for stale, 200 idempotent
//! no-op for an exact retry). Agent-assigned monitors go stale when
//! the agent is offline; there is no fallback.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{Extension, Path, Query, State},
    http::{HeaderMap, Method, StatusCode, Uri},
    Json,
};
use chrono::{DateTime, Duration, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin};
use crate::api::deps::{
    authenticate_probe_agent, require_human, require_role, CurrentMembership, MembershipInfo,
    ProbeAgentRow, PROBE_AGENT_COLUMNS,
};
use crate::api::validation::{
    field_present, opt_bool, opt_int_range, opt_string_len, parse_json_body, reject_explicit_nulls,
    req_enum, req_int_range, req_string_len, validation_error,
};
use crate::core::agent_signing::{
    encrypt_signing_secret, generate_enrollment_token, generate_key_id, generate_signing_secret,
    hash_enrollment_token, secret_prefix,
};
use crate::core::security::{hash_token, new_token_urlsafe32};
use crate::error::ApiError;
use crate::state::AppState;
use crate::worker::delivery::{deliver_webhooks, dispatch_alerts, publish_live_events};
use crate::worker::incidents::{apply_probe_agent_result_inner, ProbeAgentResultOutcome};
use crate::worker::CheckOutcome;

const WRITER_ROLES: &[&str] = &["owner", "admin"];

fn peer_ip(peer: &Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>) -> Option<String> {
    peer.as_ref().map(|Extension(info)| info.0.ip().to_string())
}

fn is_writer(membership: &MembershipInfo) -> Result<(), ApiError> {
    require_role(membership, WRITER_ROLES)
}

async fn fetch_agent_row(pool: &sqlx::PgPool, agent_id: i32) -> Result<ProbeAgentRow, ApiError> {
    sqlx::query_as::<_, ProbeAgentRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {PROBE_AGENT_COLUMNS} FROM probe_agents WHERE id = $1"
    )))
    .bind(agent_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Probe agent not found"))
}

async fn get_org_agent(
    state: &AppState,
    org_id: i32,
    agent_id: i32,
) -> Result<ProbeAgentRow, ApiError> {
    let pool = state.require_pool()?;
    let agent = fetch_agent_row(pool, agent_id).await?;
    if agent.org_id != org_id {
        // Same response for missing and cross-tenant: no oracle.
        return Err(ApiError::not_found("Probe agent not found"));
    }
    Ok(agent)
}

async fn assigned_count(pool: &sqlx::PgPool, agent_id: i32) -> Result<i64, ApiError> {
    sqlx::query_scalar::<_, i64>("SELECT COUNT(*) FROM monitors WHERE probe_agent_id = $1")
        .bind(agent_id)
        .fetch_one(pool)
        .await
        .map_err(|_| ApiError::Internal)
}

fn to_read(agent: &ProbeAgentRow, assigned_monitors: i64) -> ProbeAgentRead {
    ProbeAgentRead {
        id: agent.id,
        org_id: agent.org_id,
        name: agent.name.clone(),
        token_prefix: agent.token_prefix.clone(),
        is_active: agent.is_active,
        last_seen_at: agent.last_seen_at,
        is_online: agent.is_online(),
        auth_mode: agent.auth_mode.clone(),
        key_id: agent.key_id.clone(),
        signing_secret_prefix: agent.signing_secret_prefix.clone(),
        enrollment_expires_at: agent.enrollment_expires_at,
        assigned_monitors,
        created_by_user_id: agent.created_by_user_id,
        created_at: agent.created_at,
    }
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct ProbeAgentRead {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub token_prefix: String,
    pub is_active: bool,
    pub last_seen_at: Option<DateTime<Utc>>,
    pub is_online: bool,
    pub auth_mode: String,
    pub key_id: Option<String>,
    pub signing_secret_prefix: Option<String>,
    pub enrollment_expires_at: Option<DateTime<Utc>>,
    pub assigned_monitors: i64,
    pub created_by_user_id: Option<i32>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct ProbeAgentCreated {
    #[serde(flatten)]
    pub read: ProbeAgentRead,
    /// Raw `pg_agent_...` token — shown exactly once, on creation.
    pub token: String,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct ProbeAgentSignedCreated {
    #[serde(flatten)]
    pub read: ProbeAgentRead,
    /// One-time enrollment token — shown exactly once, on creation.
    pub enrollment_token: String,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct ProbeAgentEnrolled {
    pub agent_id: i32,
    pub key_id: String,
    pub signing_secret: String,
    pub signing_secret_prefix: String,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct ProbeAgentRotateResponse {
    pub agent_id: i32,
    pub key_id: String,
    pub signing_secret: String,
    pub signing_secret_prefix: String,
    pub previous_key_expires_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct ProbeAgentHeartbeatResponse {
    pub agent_id: i32,
    pub ok: bool,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct ProbeAgentJobRead {
    pub monitor_id: i32,
    pub name: String,
    pub monitor_type: String,
    pub url: String,
    pub method: String,
    pub interval_seconds: i32,
    pub timeout_ms: i32,
    pub expected_status: i32,
    pub keyword: Option<String>,
    pub request_headers_json: Option<String>,
    pub request_body: Option<String>,
    pub json_path_assertion: Option<String>,
    pub degraded_threshold_ms: Option<i32>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct ProbeAgentResultCreated {
    pub id: i32,
    pub status: String,
    pub checked_at: DateTime<Utc>,
}

fn generate_agent_token() -> String {
    format!("pg_agent_{}", new_token_urlsafe32())
}

// ---------------------------------------------------------------------------
// Data plane (/me/*) — agent-authenticated
// ---------------------------------------------------------------------------

#[utoipa::path(
    post,
    path = "/api/v1/probe-agents/me/heartbeat",
    operation_id = "probe_agent_heartbeat",
    request_body(content = serde_json::Value, description = "Probe agent heartbeat request"),
    responses(
        (status = 201, description = "Probe agent heartbeat", body = ProbeAgentHeartbeatResponse),
    ),
)]
pub async fn probe_agent_heartbeat(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    method: Method,
    uri: Uri,
    body: Bytes,
) -> Result<Json<ProbeAgentHeartbeatResponse>, ApiError> {
    let agent = authenticate_probe_agent(&state, &headers, &method, &uri, &body).await?;
    let pool = state.require_pool()?;
    // The auth layer stamps last_seen_at; restamp (Python parity).
    let _ = sqlx::query("UPDATE probe_agents SET last_seen_at = now() WHERE id = $1")
        .bind(agent.id)
        .execute(pool)
        .await;
    Ok(Json(ProbeAgentHeartbeatResponse {
        agent_id: agent.id,
        ok: true,
    }))
}

#[derive(Debug, sqlx::FromRow)]
struct JobCandidate {
    id: i32,
    name: String,
    monitor_type: String,
    url: String,
    method: String,
    interval_seconds: i32,
    timeout_ms: i32,
    expected_status: i32,
    keyword: Option<String>,
    request_headers_json: Option<String>,
    request_body: Option<String>,
    json_path_assertion: Option<String>,
    degraded_threshold_ms: Option<i32>,
    last_checked_at: Option<DateTime<Utc>>,
}

#[utoipa::path(
    get,
    path = "/api/v1/probe-agents/me/jobs",
    operation_id = "list_probe_agent_jobs",
    request_body(
        content = serde_json::Value,
        description = "List probe agent jobs request"
    ),
    responses(
        (status = 200, description = "List probe agent jobs", body = Vec<ProbeAgentJobRead>),
    ),
)]
pub async fn list_probe_agent_jobs(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    method: Method,
    uri: Uri,
    Query(params): Query<HashMap<String, String>>,
    body: Bytes,
) -> Result<Json<Vec<ProbeAgentJobRead>>, ApiError> {
    let limit = crate::api::monitors::query_opt_int(&params, "limit")?.unwrap_or(20);
    if !(1..=100).contains(&limit) {
        return Err(validation_error(
            vec![json!("query"), json!("limit")],
            "Input should be greater than or equal to 1 and less than or equal to 100",
            "less_than_equal",
        ));
    }
    let agent = authenticate_probe_agent(&state, &headers, &method, &uri, &body).await?;
    let pool = state.require_pool()?;
    let now = Utc::now();
    let candidates = sqlx::query_as::<_, JobCandidate>(
        "SELECT id, name, monitor_type, url, method, interval_seconds, timeout_ms, \
         expected_status, keyword, request_headers_json, request_body, \
         json_path_assertion, degraded_threshold_ms, last_checked_at \
         FROM monitors WHERE org_id = $1 AND probe_agent_id = $2 AND is_active = TRUE \
         ORDER BY (last_checked_at IS NOT NULL), last_checked_at ASC NULLS FIRST, id ASC",
    )
    .bind(agent.org_id)
    .bind(agent.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    // Due = never checked, or last checked at least interval_seconds
    // ago (Python `monitor_is_due`, timing-only).
    let due: Vec<ProbeAgentJobRead> = candidates
        .into_iter()
        .filter(|candidate| {
            candidate.last_checked_at.is_none_or(|seen| {
                seen <= now - Duration::seconds(candidate.interval_seconds as i64)
            })
        })
        .take(limit as usize)
        .map(|candidate| ProbeAgentJobRead {
            monitor_id: candidate.id,
            name: candidate.name,
            monitor_type: candidate.monitor_type,
            url: candidate.url,
            method: candidate.method,
            interval_seconds: candidate.interval_seconds,
            timeout_ms: candidate.timeout_ms,
            expected_status: candidate.expected_status,
            keyword: candidate.keyword,
            request_headers_json: candidate.request_headers_json,
            request_body: candidate.request_body,
            json_path_assertion: candidate.json_path_assertion,
            degraded_threshold_ms: candidate.degraded_threshold_ms,
        })
        .collect();
    Ok(Json(due))
}

#[utoipa::path(
    post,
    path = "/api/v1/probe-agents/me/results",
    operation_id = "post_probe_agent_result",
    request_body(content = serde_json::Value, description = "Post probe agent result request"),
    responses(
        (status = 201, description = "Post probe agent result", body = ProbeAgentResultCreated),
    ),
)]
pub async fn post_probe_agent_result(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    method: Method,
    uri: Uri,
    body: Bytes,
) -> Result<(StatusCode, Json<ProbeAgentResultCreated>), ApiError> {
    let agent = authenticate_probe_agent(&state, &headers, &method, &uri, &body).await?;
    let parsed = parse_json_body(&body)?;
    let _obj = parsed.as_object().ok_or_else(|| {
        validation_error(
            vec![json!("body")],
            "Input should be a valid JSON object",
            "model_type",
        )
    })?;
    let monitor_id = req_int_range(
        &parsed,
        "monitor_id",
        Some(i32::MIN as i64),
        Some(i32::MAX as i64),
    )? as i32;
    let status = req_enum(&parsed, "status", &["up", "down", "degraded"])?;
    let status_static: &'static str = match status.as_str() {
        "up" => "up",
        "down" => "down",
        _ => "degraded",
    };
    let latency_ms = opt_int_range(&parsed, "latency_ms", Some(0), Some(i32::MAX as i64))?
        .map(|value| value as i32);
    let status_code =
        opt_int_range(&parsed, "status_code", Some(100), Some(599))?.map(|value| value as i32);
    let error_message = opt_string_len(&parsed, "error_message", Some(0), Some(2000))?;
    let assertion_error = opt_string_len(&parsed, "assertion_error", Some(0), Some(500))?;
    let checked_at = parse_checked_at(&parsed)?;
    let pool = state.require_pool()?;
    let assigned: Option<Option<i32>> = sqlx::query_scalar::<_, Option<i32>>(
        "SELECT probe_agent_id FROM monitors WHERE id = $1 AND org_id = $2",
    )
    .bind(monitor_id)
    .bind(agent.org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(assigned) = assigned else {
        return Err(ApiError::not_found("Monitor not found"));
    };
    if assigned != Some(agent.id) {
        return Err(ApiError::forbidden(
            "Monitor is not assigned to this probe agent",
        ));
    }
    let outcome = CheckOutcome {
        status: status_static,
        latency_ms,
        status_code,
        error_message,
        assertion_error,
        ssl_expiry_days: None,
    };
    match apply_probe_agent_result_inner(
        pool,
        monitor_id,
        outcome,
        checked_at,
        agent.id,
        Some(&state.config),
    )
    .await
    .map_err(|_| ApiError::Internal)?
    {
        ProbeAgentResultOutcome::Applied { result_id, events } => {
            let config = &state.config;
            deliver_webhooks(pool, config, agent.org_id, &events).await;
            dispatch_alerts(pool, config, agent.org_id, &events).await;
            let remediation_events: Vec<(String, Value)> = events
                .webhook_events
                .iter()
                .map(|event| (event.name.to_string(), event.payload.clone()))
                .collect();
            crate::core::remediation::run_remediation_from_events(
                pool,
                &config.ssrf,
                agent.org_id,
                &remediation_events,
            )
            .await;
            publish_live_events(config, agent.org_id, &events).await;
            Ok((
                StatusCode::CREATED,
                Json(ProbeAgentResultCreated {
                    id: result_id,
                    status: status_static.to_string(),
                    checked_at,
                }),
            ))
        }
        ProbeAgentResultOutcome::Duplicate { result_id, status } => Ok((
            StatusCode::OK,
            Json(ProbeAgentResultCreated {
                id: result_id,
                status,
                checked_at,
            }),
        )),
        ProbeAgentResultOutcome::Stale => Err(ApiError::conflict(
            "checked_at is older than the monitor's last applied result; the monitor state \
             already reflects a newer check, so this stale result was not applied",
        )),
        ProbeAgentResultOutcome::OutOfWindow => Err(ApiError::unprocessable(
            "checked_at must be within the last 24 hours (and no more than 5 minutes in the future)",
        )),
        ProbeAgentResultOutcome::NotFound => Err(ApiError::not_found("Monitor not found")),
    }
}

/// `checked_at` must be RFC 3339 with a timezone offset (Python's
/// `_checked_at_must_be_aware` validator); naive datetimes are 422.
fn parse_checked_at(body: &Value) -> Result<DateTime<Utc>, ApiError> {
    let Some(raw) = body.get("checked_at") else {
        return Err(validation_error(
            vec![json!("body"), json!("checked_at")],
            "Field required",
            "missing",
        ));
    };
    let Some(text) = raw.as_str() else {
        return Err(validation_error(
            vec![json!("body"), json!("checked_at")],
            "Input should be a valid datetime",
            "datetime_type",
        ));
    };
    DateTime::parse_from_rfc3339(text)
        .map(|parsed| parsed.with_timezone(&Utc))
        .map_err(|_| {
            validation_error(
                vec![json!("body"), json!("checked_at")],
                "checked_at must include a timezone offset",
                "value_error",
            )
        })
}

// ---------------------------------------------------------------------------
// User-auth CRUD
// ---------------------------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/probe-agents",
    operation_id = "list_probe_agents",
    responses(
        (status = 200, description = "List probe agents", body = Vec<ProbeAgentRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_probe_agents(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<Vec<ProbeAgentRead>>, ApiError> {
    let pool = state.require_pool()?;
    let agents = sqlx::query_as::<_, ProbeAgentRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {PROBE_AGENT_COLUMNS} FROM probe_agents WHERE org_id = $1 ORDER BY id ASC"
    )))
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let counts: HashMap<i32, i64> = sqlx::query_as::<_, (i32, i64)>(
        "SELECT probe_agent_id, COUNT(*) FROM monitors \
         WHERE org_id = $1 AND probe_agent_id IS NOT NULL GROUP BY probe_agent_id",
    )
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .into_iter()
    .collect();
    Ok(Json(
        agents
            .iter()
            .map(|agent| to_read(agent, counts.get(&agent.id).copied().unwrap_or(0)))
            .collect(),
    ))
}

#[utoipa::path(
    post,
    path = "/api/v1/probe-agents",
    operation_id = "create_probe_agent",
    request_body(content = serde_json::Value, description = "Create probe agent request"),
    responses(
        (status = 201, description = "Create probe agent", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn create_probe_agent(
    State(state): State<Arc<AppState>>,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<Value>), ApiError> {
    is_writer(&membership)?;
    require_human(&principal)?;
    let body = parse_json_body(&body_bytes)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let auth_mode = match body.get("auth_mode") {
        None | Some(Value::Null) => "legacy".to_string(),
        Some(_) => req_enum(&body, "auth_mode", &["legacy", "signed"])?,
    };
    let pool = state.require_pool()?;
    let org_id = membership.org_id;
    let actor = actor_id(&principal);
    if auth_mode == "signed" {
        create_signed_agent(
            &state,
            pool,
            org_id,
            actor,
            peer_ip(&peer).as_deref(),
            &name,
        )
        .await
        .map(|read| (StatusCode::CREATED, Json(json!(read))))
    } else {
        create_legacy_agent(pool, org_id, actor, peer_ip(&peer).as_deref(), &name)
            .await
            .map(|read| (StatusCode::CREATED, Json(json!(read))))
    }
}

async fn create_legacy_agent(
    pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    ip: Option<&str>,
    name: &str,
) -> Result<ProbeAgentCreated, ApiError> {
    let raw_token = generate_agent_token();
    let mut tx = begin(pool).await?;
    let agent_id: i32 = sqlx::query_scalar(
        "INSERT INTO probe_agents (org_id, name, token_prefix, hashed_token, created_by_user_id) \
         VALUES ($1, $2, $3, $4, $5) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(raw_token.chars().take(16).collect::<String>())
    .bind(hash_token(&raw_token))
    .bind(actor)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "probe_agent.create",
        "probe_agent",
        Some(&agent_id.to_string()),
        actor,
        Some(&json!({"name": name})),
        ip,
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let agent = fetch_agent_row(pool, agent_id).await?;
    Ok(ProbeAgentCreated {
        read: to_read(&agent, 0),
        token: raw_token,
    })
}

async fn create_signed_agent(
    state: &AppState,
    pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    ip: Option<&str>,
    name: &str,
) -> Result<ProbeAgentSignedCreated, ApiError> {
    let enrollment_expires_at =
        Utc::now() + Duration::hours(state.config.probe_agent_enrollment_ttl_hours);
    let enrollment_token = generate_enrollment_token();
    let discarded = generate_agent_token();
    let mut tx = begin(pool).await?;
    let agent_id: i32 = sqlx::query_scalar(
        "INSERT INTO probe_agents (org_id, name, token_prefix, hashed_token, auth_mode, \
         is_active, enrollment_token_hash, enrollment_expires_at, created_by_user_id) \
         VALUES ($1, $2, $3, $4, 'signed', FALSE, $5, $6, $7) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(discarded.chars().take(16).collect::<String>())
    .bind(hash_token(&discarded))
    .bind(hash_enrollment_token(&enrollment_token))
    .bind(enrollment_expires_at)
    .bind(actor)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "probe_agent.create",
        "probe_agent",
        Some(&agent_id.to_string()),
        actor,
        Some(&json!({"name": name, "auth_mode": "signed"})),
        ip,
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let agent = fetch_agent_row(pool, agent_id).await?;
    Ok(ProbeAgentSignedCreated {
        read: to_read(&agent, 0),
        enrollment_token,
    })
}

#[utoipa::path(
    post,
    path = "/api/v1/probe-agents/enroll",
    operation_id = "enroll_probe_agent",
    request_body(content = serde_json::Value, description = "Enroll probe agent request"),
    responses(
        (status = 201, description = "Enroll probe agent", body = ProbeAgentEnrolled),
    ),
)]
pub async fn enroll_probe_agent(
    State(state): State<Arc<AppState>>,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<ProbeAgentEnrolled>), ApiError> {
    let body = parse_json_body(&body_bytes)?;
    let agent_id = req_int_range(
        &body,
        "agent_id",
        Some(i32::MIN as i64),
        Some(i32::MAX as i64),
    )? as i32;
    let enrollment_token = req_string_len(&body, "enrollment_token", 1, 1024)?;
    let pool = state.require_pool()?;
    let token_hash = hash_enrollment_token(&enrollment_token);
    let agent = sqlx::query_as::<_, ProbeAgentRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {PROBE_AGENT_COLUMNS} FROM probe_agents WHERE enrollment_token_hash = $1"
    )))
    .bind(&token_hash)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(agent) = agent else {
        return Err(ApiError::unauthorized_detail("Invalid enrollment token"));
    };
    if agent.id != agent_id {
        return Err(ApiError::not_found("Probe agent not found"));
    }
    if agent.enrollment_used_at.is_some() {
        return Err(ApiError::gone("Enrollment token has already been used"));
    }
    let now = Utc::now();
    if let Some(expires_at) = agent.enrollment_expires_at {
        if now >= expires_at {
            return Err(ApiError::gone("Enrollment token has expired"));
        }
    }
    // Atomic single-use consume: only one concurrent request can win.
    let mut tx = begin(pool).await?;
    let consumed = sqlx::query(
        "UPDATE probe_agents SET enrollment_used_at = $3 \
         WHERE id = $1 AND enrollment_token_hash = $2 AND enrollment_used_at IS NULL",
    )
    .bind(agent.id)
    .bind(&token_hash)
    .bind(now)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if consumed.rows_affected() != 1 {
        let _ = tx.rollback().await;
        return Err(ApiError::unauthorized_detail("Invalid enrollment token"));
    }
    let secret = generate_signing_secret();
    let key_id = generate_key_id();
    let encrypted =
        encrypt_signing_secret(&state.config, &secret).map_err(|_| ApiError::Internal)?;
    let prefix = secret_prefix(&secret);
    let update = sqlx::query(
        "UPDATE probe_agents SET key_id = $2, signing_secret_encrypted = $3, \
         signing_secret_prefix = $4, auth_mode = 'signed', is_active = TRUE, \
         enrollment_expires_at = NULL WHERE id = $1",
    )
    .bind(agent.id)
    .bind(&key_id)
    .bind(&encrypted)
    .bind(&prefix)
    .execute(&mut *tx)
    .await;
    if update.is_err() {
        let _ = tx.rollback().await;
        return Err(ApiError::Internal);
    }
    let audit = record_audit(
        &mut *tx,
        agent.org_id,
        "probe_agent.enroll",
        "probe_agent",
        Some(&agent.id.to_string()),
        None,
        Some(&json!({"name": agent.name, "key_id": key_id})),
        peer_ip(&peer).as_deref(),
    )
    .await;
    if audit.is_err() {
        let _ = tx.rollback().await;
        return Err(ApiError::Internal);
    }
    if tx.commit().await.is_err() {
        return Err(ApiError::Internal);
    }
    Ok((
        StatusCode::CREATED,
        Json(ProbeAgentEnrolled {
            agent_id: agent.id,
            key_id,
            signing_secret: secret,
            signing_secret_prefix: prefix,
        }),
    ))
}

#[utoipa::path(
    post,
    path = "/api/v1/probe-agents/{agent_id}/rotate-signing-key",
    operation_id = "rotate_probe_agent_signing_key",
    params(
        ("agent_id" = i32, Path),
    ),
    responses(
        (status = 201, description = "Rotate probe agent signing key", body = ProbeAgentRotateResponse),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn rotate_probe_agent_signing_key(
    State(state): State<Arc<AppState>>,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(agent_id): Path<i32>,
) -> Result<(StatusCode, Json<ProbeAgentRotateResponse>), ApiError> {
    is_writer(&membership)?;
    require_human(&principal)?;
    let pool = state.require_pool()?;
    let agent = get_org_agent(&state, membership.org_id, agent_id).await?;
    if agent.auth_mode != "signed" || agent.key_id.as_deref().unwrap_or("").is_empty() {
        return Err(ApiError::unprocessable(
            "Only enrolled signed agents can rotate a signing key",
        ));
    }
    let previous_key_id = agent.key_id.clone().unwrap_or_default();
    let previous_key_expires_at =
        Utc::now() + Duration::hours(state.config.probe_agent_key_grace_hours);
    let secret = generate_signing_secret();
    let key_id = generate_key_id();
    let encrypted =
        encrypt_signing_secret(&state.config, &secret).map_err(|_| ApiError::Internal)?;
    let prefix = secret_prefix(&secret);
    let mut tx = begin(pool).await?;
    sqlx::query(
        "UPDATE probe_agents SET previous_key_id = $2, \
         previous_signing_secret_encrypted = $3, previous_key_expires_at = $4, \
         key_id = $5, signing_secret_encrypted = $6, signing_secret_prefix = $7 \
         WHERE id = $1",
    )
    .bind(agent.id)
    .bind(&previous_key_id)
    .bind(&agent.signing_secret_encrypted)
    .bind(previous_key_expires_at)
    .bind(&key_id)
    .bind(&encrypted)
    .bind(&prefix)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "probe_agent.rotate_signing_key",
        "probe_agent",
        Some(&agent.id.to_string()),
        actor_id(&principal),
        Some(&json!({
            "name": agent.name,
            "previous_key_id": previous_key_id,
            "key_id": key_id,
        })),
        peer_ip(&peer).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((
        StatusCode::CREATED,
        Json(ProbeAgentRotateResponse {
            agent_id: agent.id,
            key_id,
            signing_secret: secret,
            signing_secret_prefix: prefix,
            previous_key_expires_at,
        }),
    ))
}

#[utoipa::path(
    patch,
    path = "/api/v1/probe-agents/{agent_id}",
    operation_id = "update_probe_agent",
    params(
        ("agent_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update probe agent request"),
    responses(
        (status = 200, description = "Update probe agent", body = ProbeAgentRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn update_probe_agent(
    State(state): State<Arc<AppState>>,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(agent_id): Path<i32>,
    body_bytes: Bytes,
) -> Result<Json<ProbeAgentRead>, ApiError> {
    is_writer(&membership)?;
    require_human(&principal)?;
    let body = parse_json_body(&body_bytes)?;
    reject_explicit_nulls(&body, &["name", "is_active"])?;
    let new_name = if field_present(&body, "name") {
        Some(req_string_len(&body, "name", 1, 120)?)
    } else {
        None
    };
    let new_is_active = if field_present(&body, "is_active") {
        opt_bool(&body, "is_active")?
    } else {
        None
    };
    let pool = state.require_pool()?;
    let agent = get_org_agent(&state, membership.org_id, agent_id).await?;
    let mut tx = begin(pool).await?;
    sqlx::query(
        "UPDATE probe_agents SET name = COALESCE($2, name), is_active = COALESCE($3, is_active) \
         WHERE id = $1",
    )
    .bind(agent.id)
    .bind(new_name.as_deref())
    .bind(new_is_active)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "probe_agent.update",
        "probe_agent",
        Some(&agent.id.to_string()),
        actor_id(&principal),
        Some(&json!({
            "name": new_name.clone().unwrap_or_else(|| agent.name.clone()),
            "is_active": new_is_active.unwrap_or(agent.is_active),
        })),
        peer_ip(&peer).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let updated = fetch_agent_row(pool, agent.id).await?;
    let assigned = assigned_count(pool, agent.id).await?;
    Ok(Json(to_read(&updated, assigned)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/probe-agents/{agent_id}",
    operation_id = "delete_probe_agent",
    params(
        ("agent_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete probe agent"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn delete_probe_agent(
    State(state): State<Arc<AppState>>,
    peer: Option<Extension<axum::extract::ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(agent_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    is_writer(&membership)?;
    require_human(&principal)?;
    let pool = state.require_pool()?;
    let agent = get_org_agent(&state, membership.org_id, agent_id).await?;
    let mut tx = begin(pool).await?;
    sqlx::query("UPDATE monitors SET probe_agent_id = NULL WHERE probe_agent_id = $1")
        .bind(agent.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "probe_agent.delete",
        "probe_agent",
        Some(&agent.id.to_string()),
        actor_id(&principal),
        Some(&json!({"name": agent.name})),
        peer_ip(&peer).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM probe_agents WHERE id = $1")
        .bind(agent.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn naive_checked_at_is_rejected() {
        let body = json!({"checked_at": "2026-12-25T12:00:00"});
        assert!(parse_checked_at(&body).is_err());
    }

    #[test]
    fn aware_checked_at_parses_to_utc() {
        let body = json!({"checked_at": "2026-12-25T14:00:00+02:00"});
        let parsed = parse_checked_at(&body).unwrap();
        assert_eq!(
            parsed.format("%Y-%m-%dT%H:%M:%S").to_string(),
            "2026-12-25T12:00:00"
        );
    }

    #[test]
    fn generated_token_shape() {
        let token = generate_agent_token();
        assert!(token.starts_with("pg_agent_"));
        assert_eq!(token.len(), "pg_agent_".len() + 43);
    }
}
