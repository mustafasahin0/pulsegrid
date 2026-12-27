//! Inbound alert integrations & webhook ingestion (V8.3), ported from
//! `backend/app/api/v1/inbound.py`.
//!
//! Two surfaces:
//!
//! * Authenticated CRUD under `/inbound-integrations` (org-scoped,
//!   writer-gated mutations, audited) plus per-integration event history.
//! * The public ingest endpoint `POST /ingest/{ingest_token}` — the token
//!   *is* the credential. It stores an `inbound_events` row (extracted
//!   title/severity/external_id + raw payload), bumps `events_received`
//!   and — when the integration has `auto_create_incident` — opens an
//!   incident in the integration's org and links it to the event.
//!
//! Issue #76: `ingest_token` is the sole credential for the public
//! ingest endpoint. Member-facing reads mask it unless the caller is a
//! *human* writer role (`can_reveal_credentials`); the create capture
//! moment reveals the freshly minted token; patch re-echoes only to
//! human writers. The mask is response-only and never written back.
//!
//! Issue #179: a repeat carrying the same `external_id` while the first
//! delivery's incident is still open links to that incident instead of
//! opening a duplicate; the opening transition (and its dispatch) fires
//! only on the first delivery.
//!
//! Issue #125: a freshly opened inbound incident is dispatched on
//! outbound webhooks and alert channels (remediation / live events are
//! Phase 6b) and carries an opening timeline row.
//!
//! Issue #83: the ingest body is stream-read under a hard 64 KiB cap
//! (inclusive); oversized bodies get a 413 before anything is stored.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Body,
    extract::{ConnectInfo, Extension, Path, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use futures_util::StreamExt;
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sqlx::{FromRow, PgPool};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::{require_role, CurrentMembership};
use crate::api::validation::{
    as_object, field_present, opt_bool, opt_enum, opt_string_len, parse_json_body,
    reject_explicit_nulls, req_string_len,
};
use crate::core::delivery::{dispatch_alert_channels, fire_webhooks};
use crate::core::recurrence::{incident_fingerprint, record_incident_recurrence};
use crate::core::redact::{can_reveal_credentials, REDACTED_VALUE};
use crate::core::security::new_token_urlsafe32;
use crate::error::ApiError;
use crate::state::AppState;

const INBOUND_SEVERITIES: [&str; 3] = ["info", "warning", "critical"];
const PATCH_FIELDS: [&str; 5] = [
    "name",
    "source_type",
    "default_severity",
    "auto_create_incident",
    "is_active",
];
const INGEST_BODY_LIMIT: usize = 8000;
const INGEST_MAX_BODY_BYTES: usize = 1 << 16; // 64 KiB
const EVENTS_LIST_LIMIT: i64 = 100;

#[derive(Debug, Clone, FromRow)]
struct IntegrationRow {
    id: i32,
    org_id: i32,
    name: String,
    source_type: String,
    ingest_token: String,
    default_severity: String,
    auto_create_incident: bool,
    is_active: bool,
    events_received: i32,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct InboundIntegrationRead {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub source_type: String,
    pub ingest_token: String,
    pub default_severity: String,
    pub auto_create_incident: bool,
    pub is_active: bool,
    pub events_received: i32,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, FromRow)]
struct EventRow {
    id: i32,
    integration_id: i32,
    org_id: i32,
    external_id: Option<String>,
    title: String,
    severity: String,
    payload_json: String,
    incident_id: Option<i32>,
    received_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct InboundEventRead {
    pub id: i32,
    pub integration_id: i32,
    pub org_id: i32,
    pub external_id: Option<String>,
    pub title: String,
    pub severity: String,
    pub payload_json: String,
    pub incident_id: Option<i32>,
    pub received_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct IngestResponse {
    pub received: bool,
    pub event_id: i32,
    pub incident_id: Option<i32>,
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

fn to_integration_read(row: &IntegrationRow, reveal_secrets: bool) -> InboundIntegrationRead {
    InboundIntegrationRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        source_type: row.source_type.clone(),
        ingest_token: if reveal_secrets {
            row.ingest_token.clone()
        } else {
            REDACTED_VALUE.to_string()
        },
        default_severity: row.default_severity.clone(),
        auto_create_incident: row.auto_create_incident,
        is_active: row.is_active,
        events_received: row.events_received,
        created_at: row.created_at,
    }
}

fn to_event_read(row: &EventRow) -> InboundEventRead {
    InboundEventRead {
        id: row.id,
        integration_id: row.integration_id,
        org_id: row.org_id,
        external_id: row.external_id.clone(),
        title: row.title.clone(),
        severity: row.severity.clone(),
        payload_json: row.payload_json.clone(),
        incident_id: row.incident_id,
        received_at: row.received_at,
    }
}

async fn get_org_integration(
    pool: &PgPool,
    org_id: i32,
    integration_id: i32,
) -> Result<IntegrationRow, ApiError> {
    sqlx::query_as::<_, IntegrationRow>(
        "SELECT * FROM inbound_integrations WHERE id = $1 AND org_id = $2",
    )
    .bind(integration_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Inbound integration not found"))
}

fn reveal_for(
    membership: &crate::api::deps::MembershipInfo,
    principal: &crate::api::deps::Principal,
) -> bool {
    can_reveal_credentials(Some(&membership.role), principal.is_api_key())
}

#[utoipa::path(
    get,
    path = "/api/v1/inbound-integrations",
    operation_id = "list_inbound_integrations",
    responses(
        (status = 200, description = "Inbound integrations for the current org", body = Vec<InboundIntegrationRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub async fn list_inbound_integrations(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<Vec<InboundIntegrationRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, IntegrationRow>(
        "SELECT * FROM inbound_integrations WHERE org_id = $1 ORDER BY id",
    )
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let reveal = reveal_for(&membership, &principal);
    Ok(Json(
        rows.iter()
            .map(|r| to_integration_read(r, reveal))
            .collect(),
    ))
}

#[utoipa::path(
    post,
    path = "/api/v1/inbound-integrations",
    operation_id = "create_inbound_integration",
    request_body(content = serde_json::Value, description = "InboundIntegrationCreateRequest"),
    responses(
        (status = 201, description = "Created inbound integration", body = InboundIntegrationRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn create_inbound_integration(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body_bytes: axum::body::Bytes,
) -> Result<(StatusCode, Json<InboundIntegrationRead>), ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    let body = parse_json_body(&body_bytes)?;
    let _obj = as_object(&body)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let source_type = opt_string_len(&body, "source_type", Some(1), Some(30))?
        .unwrap_or_else(|| "generic".to_string());
    let default_severity = opt_enum(&body, "default_severity", &INBOUND_SEVERITIES)?
        .unwrap_or_else(|| "warning".to_string());
    let auto_create_incident = opt_bool(&body, "auto_create_incident")?.unwrap_or(true);
    let token = new_token_urlsafe32();

    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = sqlx::query_as::<_, IntegrationRow>(
        "INSERT INTO inbound_integrations \
         (org_id, name, source_type, ingest_token, default_severity, auto_create_incident) \
         VALUES ($1, $2, $3, $4, $5, $6) RETURNING *",
    )
    .bind(membership.org_id)
    .bind(&name)
    .bind(&source_type)
    .bind(&token)
    .bind(&default_severity)
    .bind(auto_create_incident)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    record_audit(
        &mut *tx,
        membership.org_id,
        "inbound_integration.create",
        "inbound_integration",
        Some(&row.id.to_string()),
        actor_id(&principal),
        Some(&json!({
            "name": row.name,
            "source_type": row.source_type,
        })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // Capture moment: the freshly minted token.
    Ok((StatusCode::CREATED, Json(to_integration_read(&row, true))))
}

#[utoipa::path(
    get,
    path = "/api/v1/inbound-integrations/{integration_id}",
    operation_id = "get_inbound_integration",
    responses(
        (status = 200, description = "Inbound integration", body = InboundIntegrationRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Inbound integration not found"),
    ),
    params(
        ("integration_id" = i32, Path, description = "Integration id"),
    ),
)]
pub async fn get_inbound_integration(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(integration_id): Path<i32>,
) -> Result<Json<InboundIntegrationRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_integration(pool, membership.org_id, integration_id).await?;
    Ok(Json(to_integration_read(
        &row,
        reveal_for(&membership, &principal),
    )))
}

#[utoipa::path(
    patch,
    path = "/api/v1/inbound-integrations/{integration_id}",
    operation_id = "patch_inbound_integration",
    request_body(content = serde_json::Value, description = "InboundIntegrationPatchRequest"),
    responses(
        (status = 200, description = "Updated inbound integration", body = InboundIntegrationRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Inbound integration not found"),
        (status = 422, description = "Validation error"),
    ),
    params(
        ("integration_id" = i32, Path, description = "Integration id"),
    ),
)]
pub async fn patch_inbound_integration(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(integration_id): Path<i32>,
    body_bytes: axum::body::Bytes,
) -> Result<Json<InboundIntegrationRead>, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    let body = parse_json_body(&body_bytes)?;
    reject_explicit_nulls(&body, &PATCH_FIELDS)?;
    let name_update = if field_present(&body, "name") {
        Some(
            opt_string_len(&body, "name", Some(1), Some(120))?.ok_or_else(|| {
                crate::api::validation::validation_error(loc("name"), "Field required", "missing")
            })?,
        )
    } else {
        None
    };
    let source_type_update = if field_present(&body, "source_type") {
        Some(
            opt_string_len(&body, "source_type", Some(1), Some(30))?.ok_or_else(|| {
                crate::api::validation::validation_error(
                    loc("source_type"),
                    "Field required",
                    "missing",
                )
            })?,
        )
    } else {
        None
    };
    let severity_update = if field_present(&body, "default_severity") {
        Some(
            opt_enum(&body, "default_severity", &INBOUND_SEVERITIES)?.ok_or_else(|| {
                crate::api::validation::validation_error(
                    loc("default_severity"),
                    "Field required",
                    "missing",
                )
            })?,
        )
    } else {
        None
    };
    let auto_update = if field_present(&body, "auto_create_incident") {
        Some(opt_bool(&body, "auto_create_incident")?.ok_or_else(|| {
            crate::api::validation::validation_error(
                loc("auto_create_incident"),
                "Field required",
                "missing",
            )
        })?)
    } else {
        None
    };
    let active_update = if field_present(&body, "is_active") {
        Some(opt_bool(&body, "is_active")?.ok_or_else(|| {
            crate::api::validation::validation_error(loc("is_active"), "Field required", "missing")
        })?)
    } else {
        None
    };
    let mut changed: Vec<&str> = PATCH_FIELDS
        .iter()
        .filter(|f| field_present(&body, f))
        .copied()
        .collect();
    changed.sort_unstable();

    let pool = state.require_pool()?;
    let mut row = get_org_integration(pool, membership.org_id, integration_id).await?;
    if let Some(name) = name_update {
        row.name = name;
    }
    if let Some(source_type) = source_type_update {
        row.source_type = source_type;
    }
    if let Some(severity) = severity_update {
        row.default_severity = severity;
    }
    if let Some(auto) = auto_update {
        row.auto_create_incident = auto;
    }
    if let Some(active) = active_update {
        row.is_active = active;
    }

    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    sqlx::query(
        "UPDATE inbound_integrations \
         SET name = $1, source_type = $2, default_severity = $3, \
         auto_create_incident = $4, is_active = $5 \
         WHERE id = $6 AND org_id = $7",
    )
    .bind(&row.name)
    .bind(&row.source_type)
    .bind(&row.default_severity)
    .bind(row.auto_create_incident)
    .bind(row.is_active)
    .bind(row.id)
    .bind(membership.org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "inbound_integration.update",
        "inbound_integration",
        Some(&row.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "changed": changed })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(to_integration_read(
        &row,
        reveal_for(&membership, &principal),
    )))
}

#[utoipa::path(
    delete,
    path = "/api/v1/inbound-integrations/{integration_id}",
    operation_id = "delete_inbound_integration",
    responses(
        (status = 204, description = "Inbound integration deleted"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin"),
        (status = 404, description = "Inbound integration not found"),
    ),
    params(
        ("integration_id" = i32, Path, description = "Integration id"),
    ),
)]
pub async fn delete_inbound_integration(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(integration_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    let pool = state.require_pool()?;
    let row = get_org_integration(pool, membership.org_id, integration_id).await?;
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "inbound_integration.delete",
        "inbound_integration",
        Some(&row.id.to_string()),
        actor_id(&principal),
        Some(&json!({
            "name": row.name,
            "source_type": row.source_type,
        })),
        ip.as_deref(),
    )
    .await?;
    // Events die with the integration (DB cascade; explicit here so the
    // delete holds even where FK enforcement is off).
    sqlx::query("DELETE FROM inbound_events WHERE integration_id = $1")
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    sqlx::query("DELETE FROM inbound_integrations WHERE id = $1 AND org_id = $2")
        .bind(row.id)
        .bind(membership.org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    get,
    path = "/api/v1/inbound-integrations/{integration_id}/events",
    operation_id = "list_inbound_integration_events",
    responses(
        (status = 200, description = "Recent events for the integration", body = Vec<InboundEventRead>),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Inbound integration not found"),
    ),
    params(
        ("integration_id" = i32, Path, description = "Integration id"),
    ),
)]
pub async fn list_inbound_integration_events(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
    Path(integration_id): Path<i32>,
) -> Result<Json<Vec<InboundEventRead>>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_integration(pool, membership.org_id, integration_id).await?;
    let events = sqlx::query_as::<_, EventRow>(
        "SELECT * FROM inbound_events WHERE integration_id = $1 \
         ORDER BY received_at DESC, id DESC LIMIT $2",
    )
    .bind(row.id)
    .bind(EVENTS_LIST_LIMIT)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(events.iter().map(to_event_read).collect()))
}

fn truncate_chars(value: &str, max: usize) -> String {
    if value.chars().count() <= max {
        return value.to_string();
    }
    value.chars().take(max).collect()
}

fn too_large(max_bytes: usize) -> ApiError {
    ApiError::payload_too_large(format!("request body exceeds the {max_bytes}-byte limit"))
}

/// Port of `read_bounded_request_body`: a declared `Content-Length`
/// over the cap is rejected without reading; otherwise chunks are
/// drained under the cap (inclusive) and the read stops with 413 as
/// soon as the cumulative size passes it.
async fn read_bounded_body(headers: &HeaderMap, body: Body) -> Result<Vec<u8>, ApiError> {
    if let Some(declared) = headers
        .get(axum::http::header::CONTENT_LENGTH)
        .and_then(|v| v.to_str().ok())
        .and_then(|v| v.trim().parse::<usize>().ok())
    {
        if declared > INGEST_MAX_BODY_BYTES {
            return Err(too_large(INGEST_MAX_BODY_BYTES));
        }
    }
    let mut buf: Vec<u8> = Vec::new();
    let mut stream = body.into_data_stream();
    while let Some(chunk) = stream.next().await {
        let chunk = chunk.map_err(|_| ApiError::Internal)?;
        if buf.len() + chunk.len() > INGEST_MAX_BODY_BYTES {
            return Err(too_large(INGEST_MAX_BODY_BYTES));
        }
        buf.extend_from_slice(&chunk);
    }
    Ok(buf)
}

fn incident_severity(inbound_severity: &str) -> &'static str {
    match inbound_severity {
        "info" => "minor",
        "critical" => "critical",
        _ => "major",
    }
}

fn extract_fields(raw: &str, integration: &IntegrationRow) -> (String, String, Option<String>) {
    let payload: Option<Value> = if raw.is_empty() {
        None
    } else {
        serde_json::from_str(raw).ok()
    };
    let (title, severity, external_id) = match payload.as_ref() {
        Some(Value::Object(map)) => {
            let title = map
                .get("title")
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|t| !t.is_empty())
                .map(ToString::to_string);
            let severity = match map.get("severity").and_then(Value::as_str) {
                Some(s) if INBOUND_SEVERITIES.contains(&s) => s.to_string(),
                _ => integration.default_severity.clone(),
            };
            let external_id = map
                .get("external_id")
                .and_then(Value::as_str)
                .map(str::trim)
                .filter(|e| !e.is_empty())
                .map(|e| truncate_chars(e, 120));
            (title, severity, external_id)
        }
        _ => (None, integration.default_severity.clone(), None),
    };
    let title = truncate_chars(
        title
            .as_deref()
            .unwrap_or(&format!("{} alert", integration.name)),
        255,
    );
    (title, severity, external_id)
}

#[utoipa::path(
    post,
    path = "/api/v1/ingest/{ingest_token}",
    operation_id = "ingest_alert",
    responses(
        (status = 200, description = "Alert received", body = IngestResponse),
        (status = 403, description = "Inbound integration is inactive"),
        (status = 404, description = "Inbound integration not found"),
        (status = 413, description = "Request body too large"),
    ),
    params(
        ("ingest_token" = String, Path, description = "Ingest token"),
    ),
)]
#[axum::debug_handler]
pub async fn ingest_alert(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    Path(ingest_token): Path<String>,
    body: Body,
) -> Result<Json<IngestResponse>, ApiError> {
    let pool = state.require_pool()?;
    let integration = sqlx::query_as::<_, IntegrationRow>(
        "SELECT * FROM inbound_integrations WHERE ingest_token = $1",
    )
    .bind(&ingest_token)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Inbound integration not found"))?;
    if !integration.is_active {
        return Err(ApiError::forbidden("Inbound integration is inactive"));
    }

    let raw_bytes = read_bounded_body(&headers, body).await?;
    let raw = String::from_utf8_lossy(&raw_bytes).into_owned();
    let (title, severity, external_id) = extract_fields(&raw, &integration);
    let stored_payload = truncate_chars(&raw, INGEST_BODY_LIMIT);

    let mut tx = begin(pool).await?;
    let event_row = sqlx::query_as::<_, EventRow>(
        "INSERT INTO inbound_events \
         (integration_id, org_id, external_id, title, severity, payload_json) \
         VALUES ($1, $2, $3, $4, $5, $6) RETURNING *",
    )
    .bind(integration.id)
    .bind(integration.org_id)
    .bind(&external_id)
    .bind(&title)
    .bind(&severity)
    .bind(&stored_payload)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut incident_id: Option<i32> = None;
    let mut new_incident: Option<(i32, String, String)> = None;
    if integration.auto_create_incident {
        let prior = match &external_id {
            Some(external_id) => sqlx::query_scalar::<sqlx::Postgres, i32>(
                "SELECT i.id FROM incidents i \
                     JOIN inbound_events e ON e.incident_id = i.id \
                     WHERE e.integration_id = $1 AND e.external_id = $2 \
                     AND i.org_id = $3 AND i.status != 'resolved' \
                     ORDER BY i.id DESC LIMIT 1",
            )
            .bind(integration.id)
            .bind(external_id)
            .bind(integration.org_id)
            .fetch_optional(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?,
            None => None,
        };
        match prior {
            Some(prior_id) => {
                sqlx::query("UPDATE inbound_events SET incident_id = $1 WHERE id = $2")
                    .bind(prior_id)
                    .bind(event_row.id)
                    .execute(&mut *tx)
                    .await
                    .map_err(|_| ApiError::Internal)?;
                incident_id = Some(prior_id);
            }
            None => {
                let new_severity = incident_severity(&severity);
                let row = sqlx::query_as::<_, (i32, String)>(
                    "INSERT INTO incidents (org_id, title, severity) \
                     VALUES ($1, $2, $3) RETURNING id, status",
                )
                .bind(integration.org_id)
                .bind(&title)
                .bind(new_severity)
                .fetch_one(&mut *tx)
                .await
                .map_err(|_| ApiError::Internal)?;
                let fingerprint = incident_fingerprint(None, None, &title);
                sqlx::query("UPDATE incidents SET fingerprint = $1 WHERE id = $2")
                    .bind(&fingerprint)
                    .bind(row.0)
                    .execute(&mut *tx)
                    .await
                    .map_err(|_| ApiError::Internal)?;
                record_incident_recurrence(&mut tx, integration.org_id, &fingerprint, &title).await;
                // Link this event to the new incident so a repeat
                // `external_id` dedupes onto it via the JOIN below.
                sqlx::query("UPDATE inbound_events SET incident_id = $1 WHERE id = $2")
                    .bind(row.0)
                    .bind(event_row.id)
                    .execute(&mut *tx)
                    .await
                    .map_err(|_| ApiError::Internal)?;
                sqlx::query(
                    "INSERT INTO incident_updates (incident_id, message, is_public, status) \
                     VALUES ($1, $2, true, $3)",
                )
                .bind(row.0)
                .bind(format!(
                    "Incident opened by inbound integration '{}'.",
                    integration.name
                ))
                .bind(&row.1)
                .execute(&mut *tx)
                .await
                .map_err(|_| ApiError::Internal)?;
                incident_id = Some(row.0);
                new_incident = Some((row.0, title.clone(), row.1));
            }
        }
    }
    sqlx::query(
        "UPDATE inbound_integrations SET events_received = events_received + 1 WHERE id = $1",
    )
    .bind(integration.id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;

    // Dispatch only for a freshly opened incident; linked repeats already
    // fired on the first delivery.
    if let Some((id, incident_title, incident_status)) = new_incident {
        let payload = json!({
            "event": "incident.opened",
            "incident": {
                "id": id,
                "title": incident_title,
                "severity": incident_severity(&severity),
                "status": incident_status,
                "monitor": null,
                "heartbeat": null,
            },
            "timestamp": Utc::now().to_rfc3339(),
        });
        // Best-effort per channel group; the event and incident are
        // durable, so a dispatch fault must not turn ingest into a 500.
        fire_webhooks(
            pool,
            &state.config,
            integration.org_id,
            "incident.opened",
            &payload,
        )
        .await;
        dispatch_alert_channels(
            pool,
            &state.config,
            integration.org_id,
            "incident.opened",
            &payload,
            Some(id),
        )
        .await;
    }

    Ok(Json(IngestResponse {
        received: true,
        event_id: event_row.id,
        incident_id,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn severity_mapping_matches_python() {
        assert_eq!(incident_severity("info"), "minor");
        assert_eq!(incident_severity("warning"), "major");
        assert_eq!(incident_severity("critical"), "critical");
        assert_eq!(incident_severity("bogus"), "major");
    }

    #[test]
    fn truncate_chars_is_unicode_aware() {
        assert_eq!(truncate_chars("héllo", 2), "hé");
        assert_eq!(truncate_chars("short", 10), "short");
    }

    #[test]
    fn extract_fields_falls_back_and_truncates() {
        let row = IntegrationRow {
            id: 1,
            org_id: 1,
            name: "Grafana".to_string(),
            source_type: "generic".to_string(),
            ingest_token: "tok".to_string(),
            default_severity: "critical".to_string(),
            auto_create_incident: true,
            is_active: true,
            events_received: 0,
            created_at: Utc::now(),
        };
        let (title, severity, external_id) = extract_fields(
            r#"{"title":"  ","severity":"bogus","external_id":"  ext-1  "}"#,
            &row,
        );
        assert_eq!(title, "Grafana alert");
        assert_eq!(severity, "critical");
        assert_eq!(external_id.as_deref(), Some("ext-1"));

        let (title, severity, external_id) = extract_fields("not json", &row);
        assert_eq!(title, "Grafana alert");
        assert_eq!(severity, "critical");
        assert_eq!(external_id, None);

        let (title, severity, external_id) =
            extract_fields(r#"{"title":"Disk full","severity":"info"}"#, &row);
        assert_eq!(title, "Disk full");
        assert_eq!(severity, "info");
        assert_eq!(external_id, None);
    }
}
