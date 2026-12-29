//! Heartbeat CRUD + public ping ingestion, ported from
//! `backend/app/api/v1/heartbeats.py` (V4.1).
//!
//! Manual heartbeat writes are deprecated (R0/R1): session-authenticated
//! POST/PATCH/DELETE on `/api/v1/heartbeats` return 410
//! (`heartbeats_deprecated`). The gate is principal-aware: API-key
//! (machine, write-scoped) callers stay live — Terraform drives the same
//! endpoints with an API key — and the copilot uses the shared
//! `*_in_tx` cores directly, bypassing the HTTP gate. The public
//! unauthenticated ping surface (`/api/v1/ping/{token}`), list reads,
//! and ping history are unchanged. R2/R3 (handler removal, table drop)
//! stay deferred.
//!
//! The ping surface is unauthenticated (the token is the credential) and
//! rate-limited in `app.rs` middleware, mirroring Python's
//! `RateLimitMiddleware` ping key family. A check-in flips the heartbeat
//! `up` and auto-resolves its open incidents in one transaction (row
//! locked `FOR UPDATE`, so concurrent pings serialize instead of
//! losing each other's incident resolutions — issue #284).
//!
//! Ported scope note: Python additionally dispatches alert channels,
//! signed webhooks, and live org events on check-ins
//! (`dispatch_alerts` / `fire_webhook` / `publish_org_event` from
//! `app.worker` / `app.core.events`). Those live in the Python worker
//! and event bus; this port deliberately does not duplicate them —
//! DB state (heartbeat + incident + incident-update rows) is exactly
//! what the worker derives notifications from, and the cutover keeps
//! the worker on Python until its own phase.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Path, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::Value;
use sqlx::{FromRow, PgPool, Postgres, QueryBuilder, Transaction};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_integer, as_object, field_present, parse_json_body, req_string_len, validation_error,
};
use crate::core::redact::{can_reveal_credentials, REDACTED_VALUE};
use crate::core::security::new_token_urlsafe32;
use crate::error::ApiError;
use crate::state::AppState;

fn loc(field: &str) -> Vec<Value> {
    vec![serde_json::json!("body"), serde_json::json!(field)]
}

const NOT_FOUND: &str = "Heartbeat not found";
/// Issue #83: hard cap on the public ping request body (16 KiB).
const PING_MAX_BODY_BYTES: usize = 1 << 14;
/// POST ping bodies are stored truncated to this many chars.
const PING_BODY_SNIPPET_LIMIT: usize = 2000;

#[derive(Debug, Clone, FromRow)]
pub(crate) struct HeartbeatRow {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub token: String,
    pub expected_interval_seconds: i32,
    pub grace_seconds: i32,
    pub status: String,
    pub last_ping_at: Option<DateTime<Utc>>,
    pub last_ping_ip: Option<String>,
    pub last_payload: Option<String>,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct HeartbeatRead {
    id: i32,
    org_id: i32,
    name: String,
    token: String,
    expected_interval_seconds: i32,
    grace_seconds: i32,
    status: String,
    last_ping_at: Option<DateTime<Utc>>,
    last_ping_ip: Option<String>,
    last_payload: Option<String>,
    is_active: bool,
    created_at: DateTime<Utc>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct HeartbeatPingResponse {
    status: &'static str,
    name: String,
}

pub(crate) fn heartbeat_read(row: &HeartbeatRow, reveal_secrets: bool) -> HeartbeatRead {
    HeartbeatRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        token: if reveal_secrets {
            row.token.clone()
        } else {
            REDACTED_VALUE.to_string()
        },
        expected_interval_seconds: row.expected_interval_seconds,
        grace_seconds: row.grace_seconds,
        status: row.status.clone(),
        last_ping_at: row.last_ping_at,
        last_ping_ip: row.last_ping_ip.clone(),
        last_payload: row.last_payload.clone(),
        is_active: row.is_active,
        created_at: row.created_at,
    }
}

fn reveal_for(membership: &CurrentMembership) -> bool {
    can_reveal_credentials(
        Some(&membership.membership.role),
        membership.principal.is_api_key(),
    )
}

fn int_field(body: &Value, field: &str) -> Result<Option<i64>, ApiError> {
    match body.get(field) {
        None => Ok(None),
        Some(value) => Ok(Some(as_integer(value, field)?)),
    }
}

fn ranged_int(
    body: &Value,
    field: &str,
    default: i64,
    min: i64,
    max: i64,
) -> Result<i32, ApiError> {
    let Some(value) = int_field(body, field)? else {
        return Ok(default as i32);
    };
    if value < min {
        return Err(validation_error(
            loc(field),
            &format!("Input should be greater than or equal to {min}"),
            "greater_than_or_equal",
        ));
    }
    if value > max {
        return Err(validation_error(
            loc(field),
            &format!("Input should be less than or equal to {max}"),
            "less_than_or_equal",
        ));
    }
    Ok(value as i32)
}

fn ranged_int_present(value: &Value, field: &str, min: i64, max: i64) -> Result<i32, ApiError> {
    let value = as_integer(value, field)?;
    if value < min {
        return Err(validation_error(
            loc(field),
            &format!("Input should be greater than or equal to {min}"),
            "greater_than_or_equal",
        ));
    }
    if value > max {
        return Err(validation_error(
            loc(field),
            &format!("Input should be less than or equal to {max}"),
            "less_than_or_equal",
        ));
    }
    Ok(value as i32)
}

/// 410 for session-authenticated (UI) manual heartbeat writes.
/// Heartbeats are now created, edited and retired through the AI
/// copilot; API-key (machine) callers — Terraform — keep full write
/// access through the same handlers. Id-scoped session writes resolve
/// the org-owned heartbeat first (`get_org_heartbeat`), so a
/// cross-tenant or unknown id still gets 404 rather than leaking
/// existence via a 410 ordering difference. The public ping endpoints
/// are never gated.
pub(crate) fn heartbeats_deprecated() -> ApiError {
    ApiError::gone(
        "Manual heartbeat writes are deprecated: create, edit, and \
         retire heartbeats through the AI copilot instead. The \
         heartbeat list and ping check-ins remain available, and \
         API-key clients (Terraform) keep full write access.",
    )
}

pub(crate) async fn get_org_heartbeat(
    pool: &PgPool,
    org_id: i32,
    heartbeat_id: i32,
) -> Result<HeartbeatRow, ApiError> {
    sqlx::query_as::<_, HeartbeatRow>(
        "SELECT id, org_id, name, token, expected_interval_seconds, grace_seconds, \
         status, last_ping_at, last_ping_ip, last_payload, is_active, created_at \
         FROM heartbeats WHERE id = $1 AND org_id = $2",
    )
    .bind(heartbeat_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(NOT_FOUND))
}

#[utoipa::path(
    get,
    path = "/api/v1/heartbeats",
    operation_id = "list_heartbeats",
    responses(
        (status = 200, description = "List heartbeats", body = Vec<HeartbeatRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_heartbeats(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<HeartbeatRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, HeartbeatRow>(
        "SELECT id, org_id, name, token, expected_interval_seconds, grace_seconds, \
         status, last_ping_at, last_ping_ip, last_payload, is_active, created_at \
         FROM heartbeats WHERE org_id = $1 ORDER BY id",
    )
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let reveal = reveal_for(&membership);
    Ok(Json(
        rows.iter().map(|r| heartbeat_read(r, reveal)).collect(),
    ))
}

#[utoipa::path(
    post,
    path = "/api/v1/heartbeats",
    operation_id = "create_heartbeat",
    request_body(content = serde_json::Value, description = "Create heartbeat request"),
    responses(
        (status = 201, description = "Create heartbeat (API-key callers only)", body = HeartbeatRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Manual heartbeat creation is deprecated for session callers; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
/// Create a heartbeat. Session-authenticated callers get 410 before
/// any body parsing or insert; API-key callers (Terraform) create
/// normally. The copilot bypasses this gate via `insert_heartbeat_in_tx`.
pub(crate) async fn create_heartbeat(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<HeartbeatRead>), ApiError> {
    require_writer(&membership).await?;
    if !membership.principal.is_api_key() {
        return Err(heartbeats_deprecated());
    }
    let body = parse_json_body(&body_bytes)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let expected_interval_seconds =
        ranged_int(&body, "expected_interval_seconds", 3600, 30, 31_536_000)?;
    let grace_seconds = ranged_int(&body, "grace_seconds", 60, 0, 86_400)?;
    let org_id = membership.membership.org_id;
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    let created = insert_heartbeat_in_tx(
        &mut tx,
        org_id,
        actor_id(&membership.principal),
        &name,
        expected_interval_seconds,
        grace_seconds,
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // Capture moment: the create response returns the freshly minted token.
    Ok((StatusCode::CREATED, Json(heartbeat_read(&created, true))))
}

/// Insert one heartbeat row inside the caller's transaction and audit
/// the create, so the HTTP handler and the copilot executor share one
/// write path. The token is minted server-side and only ever leaves
/// through the create response.
pub(crate) async fn insert_heartbeat_in_tx(
    tx: &mut sqlx::Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    name: &str,
    expected_interval_seconds: i32,
    grace_seconds: i32,
    ip: Option<&str>,
) -> Result<HeartbeatRow, ApiError> {
    let created = sqlx::query_as::<_, HeartbeatRow>(
        "INSERT INTO heartbeats (org_id, name, token, expected_interval_seconds, \
         grace_seconds) VALUES ($1, $2, $3, $4, $5) \
         RETURNING id, org_id, name, token, expected_interval_seconds, grace_seconds, \
         status, last_ping_at, last_ping_ip, last_payload, is_active, created_at",
    )
    .bind(org_id)
    .bind(name)
    .bind(new_token_urlsafe32())
    .bind(expected_interval_seconds)
    .bind(grace_seconds)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut **tx,
        org_id,
        "heartbeat.create",
        "heartbeat",
        Some(&created.id.to_string()),
        actor,
        Some(&serde_json::json!({ "name": created.name })),
        ip,
    )
    .await?;
    Ok(created)
}

/// Present-fields-only PATCH parsing; explicit null for any field is a
/// 422, mirroring `HeartbeatUpdateRequest`'s field validators. Shared by
/// the form handler and the copilot `update_heartbeat` intent (which
/// synthesizes a body from its validated draft).
pub(crate) fn parse_heartbeat_update(body: &Value) -> Result<Vec<(&'static str, Value)>, ApiError> {
    let obj = as_object(body)?;
    let mut updates: Vec<(&'static str, Value)> = Vec::new();
    if field_present(body, "name") {
        let value = obj.get("name").expect("field_present checked");
        if value.is_null() {
            return Err(ApiError::unprocessable("name cannot be null"));
        }
        let text = value.as_str().ok_or_else(|| {
            validation_error(loc("name"), "Input should be a valid string", "string_type")
        })?;
        if text.is_empty() {
            return Err(validation_error(
                loc("name"),
                "String should have at least 1 character",
                "string_too_short",
            ));
        }
        if text.len() > 120 {
            return Err(validation_error(
                loc("name"),
                "String should have at most 120 characters",
                "string_too_long",
            ));
        }
        updates.push(("name", Value::String(text.to_string())));
    }
    for (field, min, max) in [
        ("expected_interval_seconds", 30_i64, 31_536_000_i64),
        ("grace_seconds", 0_i64, 86_400_i64),
    ] {
        if field_present(body, field) {
            let value = obj.get(field).expect("field_present checked");
            if value.is_null() {
                return Err(ApiError::unprocessable(format!("{field} cannot be null")));
            }
            let parsed = ranged_int_present(value, field, min, max)?;
            updates.push((field, Value::Number(parsed.into())));
        }
    }
    if field_present(body, "is_active") {
        let value = obj.get("is_active").expect("field_present checked");
        if value.is_null() {
            return Err(ApiError::unprocessable("is_active cannot be null"));
        }
        let flag = value.as_bool().ok_or_else(|| {
            validation_error(
                loc("is_active"),
                "Input should be a valid boolean",
                "bool_type",
            )
        })?;
        updates.push(("is_active", Value::Bool(flag)));
    }
    Ok(updates)
}

/// Shared PATCH core for the form handler and the copilot
/// `update_heartbeat` intent: present-fields UPDATE (skipped when the
/// update set is empty) plus the `heartbeat.update` audit row, which is
/// written even for a no-op update. Runs inside the caller's transaction.
pub(crate) async fn update_heartbeat_in_tx(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    current: HeartbeatRow,
    updates: Vec<(&'static str, Value)>,
    ip: Option<&str>,
) -> Result<HeartbeatRow, ApiError> {
    let mut updated = current.clone();
    if !updates.is_empty() {
        let mut qb = QueryBuilder::<Postgres>::new("UPDATE heartbeats SET ");
        let mut first = true;
        for (field, value) in &updates {
            if !first {
                qb.push(", ");
            }
            first = false;
            qb.push(*field).push(" = ");
            match value {
                Value::String(text) => qb.push_bind(text.clone()),
                Value::Number(n) => qb.push_bind(n.as_i64().unwrap_or_default()),
                Value::Bool(flag) => qb.push_bind(*flag),
                _ => unreachable!("updates only carry strings, integers, or booleans"),
            };
        }
        qb.push(" WHERE id = ").push_bind(current.id);
        qb.push(" AND org_id = ").push_bind(org_id);
        qb.push(
            " RETURNING id, org_id, name, token, expected_interval_seconds, grace_seconds, \
             status, last_ping_at, last_ping_ip, last_payload, is_active, created_at",
        );
        updated = qb
            .build_query_as::<HeartbeatRow>()
            .fetch_optional(&mut **tx)
            .await
            .map_err(|_| ApiError::Internal)?
            .ok_or_else(|| ApiError::not_found(NOT_FOUND))?;
    }
    let mut changed: Vec<&str> = updates.iter().map(|(field, _)| *field).collect();
    changed.sort_unstable();
    record_audit(
        &mut **tx,
        org_id,
        "heartbeat.update",
        "heartbeat",
        Some(&updated.id.to_string()),
        actor,
        Some(&serde_json::json!({ "name": updated.name, "changed": changed })),
        ip,
    )
    .await?;
    Ok(updated)
}

/// Present-fields-only PATCH; explicit null for any field is a 422,
/// mirroring `HeartbeatUpdateRequest`'s field validators.
#[utoipa::path(
    patch,
    path = "/api/v1/heartbeats/{heartbeat_id}",
    operation_id = "update_heartbeat",
    params(
        ("heartbeat_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update heartbeat request"),
    responses(
        (status = 200, description = "Update heartbeat (API-key callers only)", body = HeartbeatRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual heartbeat edits are deprecated for session callers; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
/// Update a heartbeat. The org-owned row resolves first (404), then
/// session-authenticated callers get 410 — no body parsing, update, or
/// audit row follows on the 410 path. API-key callers (Terraform)
/// update normally; the copilot bypasses via `update_heartbeat_in_tx`.
pub(crate) async fn update_heartbeat(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(heartbeat_id): Path<i32>,
    body_bytes: Bytes,
) -> Result<Json<HeartbeatRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_heartbeat(pool, org_id, heartbeat_id).await?;
    if !membership.principal.is_api_key() {
        return Err(heartbeats_deprecated());
    }
    let body = parse_json_body(&body_bytes)?;
    let updates = parse_heartbeat_update(&body)?;
    let mut tx = begin(pool).await?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    let updated = match update_heartbeat_in_tx(
        &mut tx,
        org_id,
        actor_id(&membership.principal),
        current,
        updates,
        ip.as_deref(),
    )
    .await
    {
        Ok(updated) => updated,
        Err(err) => {
            let _ = tx.rollback().await;
            return Err(err);
        }
    };
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(heartbeat_read(&updated, reveal_for(&membership))))
}

#[utoipa::path(
    delete,
    path = "/api/v1/heartbeats/{heartbeat_id}",
    operation_id = "delete_heartbeat",
    params(
        ("heartbeat_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete heartbeat (API-key callers only)"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual heartbeat deletion is deprecated for session callers; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
/// Delete a heartbeat. The org-owned row resolves first (404), then
/// session-authenticated callers get 410 — no transaction, delete, or
/// audit row follows on the 410 path. API-key callers (Terraform)
/// delete normally; the copilot bypasses via `delete_heartbeat_in_tx`.
pub(crate) async fn delete_heartbeat(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(heartbeat_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let heartbeat = get_org_heartbeat(pool, org_id, heartbeat_id).await?;
    if !membership.principal.is_api_key() {
        return Err(heartbeats_deprecated());
    }
    let mut tx = begin(pool).await?;
    let ip = request_client_ip(&headers, Some(peer), &state.config.trusted_proxy_hosts);
    if let Err(err) = delete_heartbeat_in_tx(
        &mut tx,
        org_id,
        actor_id(&membership.principal),
        &heartbeat,
        ip.as_deref(),
    )
    .await
    {
        let _ = tx.rollback().await;
        return Err(err);
    }
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

/// Shared delete core for the form handler and the copilot
/// `delete_heartbeat` intent: audit row, then the org-scoped DELETE.
/// Child rows (incidents) fall through the DB's `ON DELETE CASCADE`.
/// Runs inside the caller's transaction.
pub(crate) async fn delete_heartbeat_in_tx(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    heartbeat: &HeartbeatRow,
    ip: Option<&str>,
) -> Result<(), ApiError> {
    record_audit(
        &mut **tx,
        org_id,
        "heartbeat.delete",
        "heartbeat",
        Some(&heartbeat.id.to_string()),
        actor,
        Some(&serde_json::json!({ "name": heartbeat.name })),
        ip,
    )
    .await?;
    sqlx::query("DELETE FROM heartbeats WHERE id = $1 AND org_id = $2")
        .bind(heartbeat.id)
        .bind(org_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(())
}

/// Public check-in. Unauthenticated: the token is the credential.
/// Rate limiting runs in `app.rs` middleware (token bucket first, then
/// IP bucket), before this handler ever sees the request. The route is
/// registered as two method-specific handlers sharing `record_ping`, so
/// the GET form never stores a payload.
#[utoipa::path(
    get,
    path = "/api/v1/ping/{token}",
    operation_id = "heartbeat_ping_get",
    params(
        ("token" = String, Path),
    ),
    responses(
        (status = 200, description = "Heartbeat ping get", body = HeartbeatPingResponse),
        (status = 404, description = "Resource not found"),
    ),
)]
pub(crate) async fn heartbeat_ping_get(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(token): Path<String>,
) -> Result<Json<HeartbeatPingResponse>, ApiError> {
    record_ping(&state, peer, &headers, &token, None).await
}

#[utoipa::path(
    post,
    path = "/api/v1/ping/{token}",
    operation_id = "heartbeat_ping_post",
    params(
        ("token" = String, Path),
    ),
    request_body(content = serde_json::Value, description = "Heartbeat ping post request"),
    responses(
        (status = 201, description = "Heartbeat ping post", body = HeartbeatPingResponse),
        (status = 404, description = "Resource not found"),
    ),
)]
pub(crate) async fn heartbeat_ping_post(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(token): Path<String>,
    body: Bytes,
) -> Result<Json<HeartbeatPingResponse>, ApiError> {
    if headers
        .get(axum::http::header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.parse::<usize>().ok())
        .is_some_and(|len| len > PING_MAX_BODY_BYTES)
        || body.len() > PING_MAX_BODY_BYTES
    {
        return Err(ApiError::payload_too_large(format!(
            "request body exceeds the {PING_MAX_BODY_BYTES}-byte limit"
        )));
    }
    let snippet: Option<String> = if body.is_empty() {
        None
    } else {
        Some(
            String::from_utf8_lossy(&body)
                .chars()
                .take(PING_BODY_SNIPPET_LIMIT)
                .collect(),
        )
    };
    record_ping(&state, peer, &headers, &token, Some(snippet)).await
}

async fn record_ping(
    state: &AppState,
    peer: SocketAddr,
    headers: &HeaderMap,
    token: &str,
    post_payload: Option<Option<String>>,
) -> Result<Json<HeartbeatPingResponse>, ApiError> {
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    // Row lock serializes concurrent pings for one heartbeat so incident
    // resolution and last-ping writes cannot lose each other (#284).
    let current: Option<(i32, i32, String, String, bool)> = sqlx::query_as(
        "SELECT id, org_id, name, status, is_active FROM heartbeats \
         WHERE token = $1 FOR UPDATE",
    )
    .bind(token)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some((heartbeat_id, _org_id, name, _previous_status, is_active)) = current else {
        tx.rollback().await.map_err(|_| ApiError::Internal)?;
        return Err(ApiError::not_found(NOT_FOUND));
    };
    if !is_active {
        tx.rollback().await.map_err(|_| ApiError::Internal)?;
        return Err(ApiError::not_found(NOT_FOUND));
    }
    let ip = request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts);
    let (is_post, snippet) = match post_payload {
        Some(value) => (true, value),
        None => (false, None),
    };
    sqlx::query(
        "UPDATE heartbeats SET last_ping_at = now(), last_ping_ip = $2, status = 'up', \
         last_payload = CASE WHEN $3 THEN $4 ELSE last_payload END \
         WHERE id = $1",
    )
    .bind(heartbeat_id)
    .bind(&ip)
    .bind(is_post)
    .bind(snippet)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let open_incidents: Vec<(i32, String, String)> = sqlx::query_as(
        "SELECT id, title, severity FROM incidents \
         WHERE heartbeat_id = $1 AND status != 'resolved' FOR UPDATE",
    )
    .bind(heartbeat_id)
    .fetch_all(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    for (incident_id, _title, _severity) in &open_incidents {
        sqlx::query("UPDATE incidents SET status = 'resolved', resolved_at = now() WHERE id = $1")
            .bind(incident_id)
            .execute(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
        sqlx::query(
            "INSERT INTO incident_updates (incident_id, message, status) \
             VALUES ($1, 'Check-in received; incident auto-resolved.', 'resolved')",
        )
        .bind(incident_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    }
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(HeartbeatPingResponse { status: "ok", name }))
}
