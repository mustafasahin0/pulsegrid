//! Incident lifecycle, timeline updates and postmortems, ported from
//! `backend/app/api/v1/incidents.py`. Org-scoped throughout; creates,
//! patches, timeline updates and postmortem upserts require WriterRole,
//! acknowledge accepts any org member (including write-scoped API keys,
//! mirroring Python's `get_current_user` synthetic key user).
//!
//! Race safety mirrors Python: the resolve transition is claimed with a
//! single conditional `UPDATE ... WHERE status != 'resolved'` (#199) —
//! the rowcount-0 loser re-reads and falls through as an idempotent 200
//! — and acknowledge with `WHERE acknowledged_at IS NULL` (#172) — the
//! loser gets 409. Postmortem upsert is race-safe via
//! `ON CONFLICT (incident_id) DO NOTHING` + update fallback (#155).
//! Recurrence fingerprinting/clustering and auto-attach runbooks run in
//! the same transaction as the create, as in Python.
//!
//! Worker-side side effects are intentionally not ported: alert/webhook
//! dispatch, remediation, live-event publishing, and subscriber fan-out
//! live in `app/worker.py`. Only the API-layer writes (incident row,
//! fingerprint/cluster, timeline note, auto-attach runs) land here.

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::{Body, Bytes},
    extract::{ConnectInfo, Path, Query, State},
    http::{HeaderMap, StatusCode},
    response::Response,
    Json,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sqlx::{FromRow, Postgres, QueryBuilder};

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::{query_int, query_opt_int, require_writer};
use crate::api::runbooks::auto_attach_runbooks;
use crate::api::validation::{
    as_integer, as_object, field_present, opt_string, parse_json_body, req_string_len,
    validation_error,
};
use crate::core::recurrence::{incident_fingerprint, record_incident_recurrence};
use crate::error::ApiError;
use crate::state::AppState;

const RESOLVED: &str = "resolved";
const SEVERITIES: [&str; 3] = ["critical", "major", "minor"];
const STATUSES: [&str; 4] = ["investigating", "identified", "monitoring", "resolved"];
const DEFAULT_ACK_TARGET_MINUTES: i32 = 15;
const DEFAULT_RESOLVE_TARGET_MINUTES: i32 = 120;

pub(crate) const INCIDENT_COLUMNS: &str = "id, org_id, monitor_id, heartbeat_id, title, severity, \
     status, fingerprint, suppressed_by_dependency, started_at, resolved_at, \
     acknowledged_at, acknowledged_by, created_at";
const UPDATE_COLUMNS: &str = "id, incident_id, message, is_public, status, created_at";
const POSTMORTEM_COLUMNS: &str = "id, org_id, incident_id, summary, root_cause, impact, \
     action_items_json, is_public, published_at, created_at, updated_at";

#[derive(Debug, Clone, FromRow)]
pub(crate) struct IncidentRow {
    pub id: i32,
    pub org_id: i32,
    pub monitor_id: Option<i32>,
    pub heartbeat_id: Option<i32>,
    pub title: String,
    pub severity: String,
    pub status: String,
    pub fingerprint: Option<String>,
    pub suppressed_by_dependency: Option<bool>,
    pub started_at: DateTime<Utc>,
    pub resolved_at: Option<DateTime<Utc>>,
    pub acknowledged_at: Option<DateTime<Utc>>,
    pub acknowledged_by: Option<i32>,
    pub created_at: DateTime<Utc>,
}

#[derive(Serialize, Deserialize)]
pub(crate) struct IncidentRead {
    id: i32,
    org_id: i32,
    monitor_id: Option<i32>,
    heartbeat_id: Option<i32>,
    title: String,
    severity: String,
    status: String,
    started_at: DateTime<Utc>,
    resolved_at: Option<DateTime<Utc>>,
    acknowledged_at: Option<DateTime<Utc>>,
    acknowledged_by: Option<i32>,
    fingerprint: Option<String>,
    suppressed_by_dependency: Option<bool>,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, FromRow)]
struct UpdateRow {
    id: i32,
    incident_id: i32,
    message: String,
    is_public: bool,
    status: String,
    created_at: DateTime<Utc>,
}

#[derive(Serialize)]
pub(crate) struct IncidentUpdateRead {
    id: i32,
    incident_id: i32,
    message: String,
    is_public: bool,
    status: String,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Clone, FromRow)]
struct PostmortemRow {
    id: i32,
    org_id: i32,
    incident_id: i32,
    summary: Option<String>,
    root_cause: Option<String>,
    impact: Option<String>,
    action_items_json: String,
    is_public: bool,
    published_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
    updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize)]
struct ActionItem {
    title: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    owner: Option<String>,
    #[serde(default)]
    done: bool,
}

#[derive(Serialize)]
pub(crate) struct PostmortemRead {
    id: i32,
    org_id: i32,
    incident_id: i32,
    summary: Option<String>,
    root_cause: Option<String>,
    impact: Option<String>,
    action_items: Vec<ActionItem>,
    is_public: bool,
    published_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
    updated_at: DateTime<Utc>,
}

#[derive(Serialize)]
pub(crate) struct SeveritySlaMetrics {
    severity: &'static str,
    total_incidents: i64,
    ack_target_minutes: i32,
    resolve_target_minutes: i32,
    ack_compliant: i64,
    ack_violations: i64,
    ack_compliance_rate: Option<f64>,
    resolve_compliant: i64,
    resolve_violations: i64,
    resolve_compliance_rate: Option<f64>,
}

#[derive(Serialize)]
pub(crate) struct IncidentMetricsResponse {
    total_incidents: i64,
    acknowledged_incidents: i64,
    resolved_incidents: i64,
    mtta_minutes: Option<f64>,
    mttr_minutes: Option<f64>,
    by_severity: Vec<SeveritySlaMetrics>,
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

fn enum_error(loc: Vec<Value>, allowed: &[&str]) -> ApiError {
    let joined = allowed
        .iter()
        .map(|v| format!("'{v}'"))
        .collect::<Vec<_>>()
        .join(", ");
    validation_error(loc, &format!("Input should be {joined}"), "enum")
}

fn validate_severity(body: &Value, field: &str) -> Result<String, ApiError> {
    let text = body[field].as_str().ok_or_else(|| {
        validation_error(loc(field), "Input should be a valid string", "string_type")
    })?;
    if !SEVERITIES.contains(&text) {
        return Err(enum_error(loc(field), &SEVERITIES));
    }
    Ok(text.to_string())
}

fn validate_status(body: &Value, field: &str) -> Result<String, ApiError> {
    let text = body[field].as_str().ok_or_else(|| {
        validation_error(loc(field), "Input should be a valid string", "string_type")
    })?;
    if !STATUSES.contains(&text) {
        return Err(enum_error(loc(field), &STATUSES));
    }
    Ok(text.to_string())
}

fn opt_bool(body: &Value, field: &str, default: bool) -> Result<bool, ApiError> {
    match as_object(body)?.get(field) {
        None | Some(Value::Null) => Ok(default),
        Some(value) => value.as_bool().ok_or_else(|| {
            validation_error(loc(field), "Input should be a valid boolean", "bool_type")
        }),
    }
}

pub(crate) fn incident_read(row: &IncidentRow) -> IncidentRead {
    IncidentRead {
        id: row.id,
        org_id: row.org_id,
        monitor_id: row.monitor_id,
        heartbeat_id: row.heartbeat_id,
        title: row.title.clone(),
        severity: row.severity.clone(),
        status: row.status.clone(),
        started_at: row.started_at,
        resolved_at: row.resolved_at,
        acknowledged_at: row.acknowledged_at,
        acknowledged_by: row.acknowledged_by,
        fingerprint: row.fingerprint.clone(),
        suppressed_by_dependency: row.suppressed_by_dependency,
        created_at: row.created_at,
    }
}

pub(crate) async fn get_org_incident<'q, E>(
    executor: E,
    org_id: i32,
    incident_id: i32,
) -> Result<IncidentRow, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, IncidentRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {INCIDENT_COLUMNS} FROM incidents WHERE id = $1 AND org_id = $2"
    )))
    .bind(incident_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Incident not found"))
}

async fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents",
    operation_id = "list_incidents",
    responses(
        (status = 200, description = "List incidents", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_incidents(
    State(state): State<Arc<AppState>>,
    Query(params): Query<HashMap<String, String>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<IncidentRead>>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let status_filter = params
        .get("status")
        .filter(|s| !s.is_empty())
        .map(String::as_str);
    let monitor_id = query_opt_int(&params, "monitor_id")?;
    let limit = query_int(&params, "limit", 50, 1, 200)?;
    let mut qb = QueryBuilder::<Postgres>::new("SELECT ");
    qb.push(INCIDENT_COLUMNS)
        .push(" FROM incidents WHERE org_id = $1");
    let rows = match (status_filter, monitor_id) {
        (Some(status), Some(monitor_id)) => {
            qb.push(" AND status = $2 AND monitor_id = $3")
                .push(" ORDER BY started_at DESC LIMIT $4")
                .build_query_as::<IncidentRow>()
                .bind(org_id)
                .bind(status)
                .bind(monitor_id)
                .bind(limit)
                .fetch_all(pool)
                .await
        }
        (Some(status), None) => {
            qb.push(" AND status = $2")
                .push(" ORDER BY started_at DESC LIMIT $3")
                .build_query_as::<IncidentRow>()
                .bind(org_id)
                .bind(status)
                .bind(limit)
                .fetch_all(pool)
                .await
        }
        (None, Some(monitor_id)) => {
            qb.push(" AND monitor_id = $2")
                .push(" ORDER BY started_at DESC LIMIT $3")
                .build_query_as::<IncidentRow>()
                .bind(org_id)
                .bind(monitor_id)
                .bind(limit)
                .fetch_all(pool)
                .await
        }
        (None, None) => {
            qb.push(" ORDER BY started_at DESC LIMIT $2")
                .build_query_as::<IncidentRow>()
                .bind(org_id)
                .bind(limit)
                .fetch_all(pool)
                .await
        }
    }
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(incident_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents",
    operation_id = "create_incident",
    request_body(content = serde_json::Value, description = "Create incident request"),
    responses(
        (status = 201, description = "Create incident", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_incident(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<(StatusCode, Json<IncidentRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    as_object(&body)?;
    let monitor_id = match as_object(&body)?.get("monitor_id") {
        None => {
            return Err(validation_error(
                loc("monitor_id"),
                "Field required",
                "missing",
            ))
        }
        Some(Value::Null) => {
            return Err(validation_error(
                loc("monitor_id"),
                "Input should be a valid integer",
                "int_type",
            ))
        }
        Some(value) => as_integer(value, "monitor_id")? as i32,
    };
    let title = req_string_len(&body, "title", 1, 255)?;
    let severity = match as_object(&body)?.get("severity") {
        None | Some(Value::Null) => "major".to_string(),
        Some(_) => validate_severity(&body, "severity")?,
    };

    let monitor_in_org: Option<i32> =
        sqlx::query_scalar("SELECT id FROM monitors WHERE id = $1 AND org_id = $2")
            .bind(monitor_id)
            .bind(membership.membership.org_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    if monitor_in_org.is_none() {
        return Err(ApiError::not_found("Monitor not found"));
    }

    let mut tx = begin(pool).await?;
    let row = sqlx::query_as::<_, IncidentRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO incidents (org_id, monitor_id, title, severity, status) \
         VALUES ($1, $2, $3, $4, 'investigating') RETURNING {INCIDENT_COLUMNS}"
    )))
    .bind(membership.membership.org_id)
    .bind(monitor_id)
    .bind(&title)
    .bind(&severity)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    // V11.2: fingerprint + cluster upsert — commits with the incident.
    let fingerprint = incident_fingerprint(Some(monitor_id), None, &title);
    sqlx::query("UPDATE incidents SET fingerprint = $1 WHERE id = $2")
        .bind(&fingerprint)
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_incident_recurrence(&mut tx, membership.membership.org_id, &fingerprint, &title).await;
    sqlx::query(
        "INSERT INTO incident_updates (incident_id, message, is_public, status) \
         VALUES ($1, 'Incident opened manually.', true, 'investigating')",
    )
    .bind(row.id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;

    // V7.1: runbooks triggered by this monitor (auto_attach) start a run.
    // Dispatch to alert channels / webhooks is worker-side and not ported.
    let mut tx = begin(pool).await?;
    let _ = auto_attach_runbooks(
        &mut tx,
        membership.membership.org_id,
        row.id,
        Some(monitor_id),
    )
    .await;
    tx.commit().await.map_err(|_| ApiError::Internal)?;

    // M3: fail-open AI commander auto-trigger — an AI-enabled org gets
    // an investigation without a manual trigger; never blocks creation.
    crate::core::agent_triage::maybe_auto_trigger_incident_investigation(
        pool,
        &state.config,
        membership.membership.org_id,
        row.id,
    )
    .await;

    Ok((
        StatusCode::CREATED,
        Json(IncidentRead {
            fingerprint: Some(fingerprint),
            ..incident_read(&row)
        }),
    ))
}

fn compliance_rate(compliant: i64, violations: i64) -> Option<f64> {
    let total = compliant + violations;
    if total == 0 {
        return None;
    }
    Some((compliant as f64 / total as f64 * 100.0 * 10.0).round() / 10.0)
}

fn to_minutes(seconds: Option<f64>) -> Option<f64> {
    seconds.map(|s| (s / 60.0 * 10.0).round() / 10.0)
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/metrics",
    operation_id = "get_incident_metrics",
    responses(
        (status = 200, description = "Get incident metrics", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_incident_metrics(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<IncidentMetricsResponse>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let (total, acknowledged, resolved, mtta, mttr): (i64, i64, i64, Option<f64>, Option<f64>) =
        sqlx::query_as(
            "SELECT COUNT(*), COUNT(acknowledged_at), COUNT(resolved_at), \
             AVG(EXTRACT(EPOCH FROM (acknowledged_at - started_at))::float8), \
             AVG(EXTRACT(EPOCH FROM (resolved_at - started_at))::float8) \
             FROM incidents WHERE org_id = $1",
        )
        .bind(org_id)
        .fetch_one(pool)
        .await
        .map_err(|_| ApiError::Internal)?;

    #[derive(FromRow)]
    struct PolicyRow {
        severity: String,
        ack_target_minutes: i32,
        resolve_target_minutes: i32,
    }
    let policies: Vec<PolicyRow> = sqlx::query_as(
        "SELECT severity, ack_target_minutes, resolve_target_minutes \
         FROM sla_policies WHERE org_id = $1",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    // One grouped row per severity; COALESCE folds the policy targets
    // (LEFT JOIN is one-to-one: unique per org+severity) into the CASE
    // predicates. Incidents missing a timestamp match no branch.
    let sla_rows: Vec<(String, i64, i64, i64, i64, i64)> = sqlx::query_as(
        "SELECT i.severity, COUNT(*), \
         COALESCE(SUM(CASE WHEN i.acknowledged_at IS NOT NULL \
           AND EXTRACT(EPOCH FROM (i.acknowledged_at - i.started_at)) / 60.0 \
               <= COALESCE(p.ack_target_minutes, 15) THEN 1 ELSE 0 END), 0), \
         COALESCE(SUM(CASE WHEN i.acknowledged_at IS NOT NULL \
           AND EXTRACT(EPOCH FROM (i.acknowledged_at - i.started_at)) / 60.0 \
               > COALESCE(p.ack_target_minutes, 15) THEN 1 ELSE 0 END), 0), \
         COALESCE(SUM(CASE WHEN i.resolved_at IS NOT NULL \
           AND EXTRACT(EPOCH FROM (i.resolved_at - i.started_at)) / 60.0 \
               <= COALESCE(p.resolve_target_minutes, 120) THEN 1 ELSE 0 END), 0), \
         COALESCE(SUM(CASE WHEN i.resolved_at IS NOT NULL \
           AND EXTRACT(EPOCH FROM (i.resolved_at - i.started_at)) / 60.0 \
               > COALESCE(p.resolve_target_minutes, 120) THEN 1 ELSE 0 END), 0) \
         FROM incidents i \
         LEFT JOIN sla_policies p \
           ON p.org_id = i.org_id AND p.severity = i.severity \
         WHERE i.org_id = $1 GROUP BY i.severity",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let mut by_severity = Vec::with_capacity(SEVERITIES.len());
    for severity in SEVERITIES {
        let policy = policies.iter().find(|p| p.severity == severity);
        let row = sla_rows.iter().find(|r| r.0 == severity);
        let (total, ack_ok, ack_bad, res_ok, res_bad) = match row {
            Some((_, total, ack_ok, ack_bad, res_ok, res_bad)) => {
                (*total, *ack_ok, *ack_bad, *res_ok, *res_bad)
            }
            None => (0, 0, 0, 0, 0),
        };
        by_severity.push(SeveritySlaMetrics {
            severity,
            total_incidents: total,
            ack_target_minutes: policy
                .map(|p| p.ack_target_minutes)
                .unwrap_or(DEFAULT_ACK_TARGET_MINUTES),
            resolve_target_minutes: policy
                .map(|p| p.resolve_target_minutes)
                .unwrap_or(DEFAULT_RESOLVE_TARGET_MINUTES),
            ack_compliant: ack_ok,
            ack_violations: ack_bad,
            ack_compliance_rate: compliance_rate(ack_ok, ack_bad),
            resolve_compliant: res_ok,
            resolve_violations: res_bad,
            resolve_compliance_rate: compliance_rate(res_ok, res_bad),
        });
    }
    Ok(Json(IncidentMetricsResponse {
        total_incidents: total,
        acknowledged_incidents: acknowledged,
        resolved_incidents: resolved,
        mtta_minutes: to_minutes(mtta),
        mttr_minutes: to_minutes(mttr),
        by_severity,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}",
    operation_id = "get_incident",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get incident", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_incident(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Json<IncidentRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_incident(pool, membership.membership.org_id, incident_id).await?;
    Ok(Json(incident_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/incidents/{incident_id}",
    operation_id = "patch_incident",
    params(
        ("incident_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Patch incident request"),
    responses(
        (status = 200, description = "Patch incident", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn patch_incident(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
    body: Bytes,
) -> Result<Json<IncidentRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    as_object(&body)?;
    for field in ["title", "severity", "status"] {
        if field_present(&body, field) && body[field].is_null() {
            return Err(validation_error(
                loc(field),
                &format!("{field} cannot be null"),
                "value_error",
            ));
        }
    }
    let new_title = if field_present(&body, "title") {
        Some(req_string_len(&body, "title", 1, 255)?)
    } else {
        None
    };
    let new_severity = if field_present(&body, "severity") {
        Some(validate_severity(&body, "severity")?)
    } else {
        None
    };
    let new_status = if field_present(&body, "status") {
        Some(validate_status(&body, "status")?)
    } else {
        None
    };

    let org_id = membership.membership.org_id;
    let mut row = get_org_incident(pool, org_id, incident_id).await?;
    let mut was_resolved = row.status == RESOLVED;
    let mut previous_status = row.status.clone();
    let mut resolved_at = row.resolved_at;

    // #199: claim the resolve transition atomically. The rowcount-0 loser
    // re-reads and falls through as an idempotent 200 (no dispatch, no
    // note, no resolved_at overwrite) — title/severity edits still apply.
    if !was_resolved && new_status.as_deref() == Some(RESOLVED) {
        let claim_at = Utc::now();
        let claimed = sqlx::query(
            "UPDATE incidents SET status = 'resolved', resolved_at = $1 \
             WHERE id = $2 AND org_id = $3 AND status != 'resolved'",
        )
        .bind(claim_at)
        .bind(incident_id)
        .bind(org_id)
        .execute(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        if claimed.rows_affected() == 0 {
            let fresh = sqlx::query_as::<_, IncidentRow>(sqlx::AssertSqlSafe(format!(
                "SELECT {INCIDENT_COLUMNS} FROM incidents WHERE id = $1 AND org_id = $2"
            )))
            .bind(incident_id)
            .bind(org_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?
            .ok_or_else(|| ApiError::not_found("Incident not found"))?;
            row = fresh;
            was_resolved = row.status == RESOLVED;
            previous_status = row.status.clone();
            resolved_at = row.resolved_at;
        } else {
            row.status = RESOLVED.to_string();
            resolved_at = Some(claim_at);
        }
    }

    let status = new_status.clone().unwrap_or_else(|| row.status.clone());
    let title = new_title.clone().unwrap_or_else(|| row.title.clone());
    let severity = new_severity.clone().unwrap_or_else(|| row.severity.clone());
    if status == RESOLVED && resolved_at.is_none() {
        resolved_at = Some(Utc::now());
    } else if status != RESOLVED {
        resolved_at = None;
    }
    // #141: a reopen starts a fresh lifecycle — clear the acknowledgement.
    let is_reopen = was_resolved && status != RESOLVED;
    // M5: this request won the resolve transition (claim rows>0 or a
    // fresh re-read still shows the transition) — draft a postmortem
    // after commit, best-effort.
    let just_resolved = !was_resolved && status == RESOLVED;
    let (acknowledged_at, acknowledged_by) = if is_reopen {
        (None, None)
    } else {
        (row.acknowledged_at, row.acknowledged_by)
    };

    let mut tx = begin(pool).await?;
    let updated = sqlx::query_as::<_, IncidentRow>(sqlx::AssertSqlSafe(format!(
        "UPDATE incidents SET title = $1, severity = $2, status = $3, \
         resolved_at = $4, acknowledged_at = $5, acknowledged_by = $6 \
         WHERE id = $7 AND org_id = $8 RETURNING {INCIDENT_COLUMNS}"
    )))
    .bind(&title)
    .bind(&severity)
    .bind(&status)
    .bind(resolved_at)
    .bind(acknowledged_at)
    .bind(acknowledged_by)
    .bind(incident_id)
    .bind(org_id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    // #181: the status-changed note records an actual transition only.
    if status != previous_status {
        sqlx::query(
            "INSERT INTO incident_updates (incident_id, message, is_public, status) \
             VALUES ($1, $2, true, $3)",
        )
        .bind(incident_id)
        .bind(format!("Incident status changed to {status}."))
        .bind(&status)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    }
    if is_reopen {
        sqlx::query(
            "INSERT INTO incident_updates (incident_id, message, is_public, status) \
             VALUES ($1, 'Incident reopened; acknowledgement cleared.', true, $2)",
        )
        .bind(incident_id)
        .bind(&status)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    }
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // incident.resolved / incident.opened dispatch is worker-side; skipped.
    if just_resolved {
        // M5: best-effort unpublished postmortem draft; never blocks the
        // response and never overwrites an existing postmortem.
        crate::core::drafting::maybe_draft_postmortem_after_resolution(
            pool,
            &state.config,
            org_id,
            incident_id,
        )
        .await;
    }
    Ok(Json(incident_read(&updated)))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/acknowledge",
    operation_id = "acknowledge_incident",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 201, description = "Acknowledge incident", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn acknowledge_incident(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Json<IncidentRead>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let row = get_org_incident(pool, org_id, incident_id).await?;
    if row.acknowledged_at.is_some() {
        return Err(ApiError::conflict("Incident already acknowledged"));
    }
    // #172: claim with a single conditional UPDATE. The rowcount-0 loser
    // re-reads: 404 only when the row is gone, otherwise 409.
    let ack_at = Utc::now();
    let claimed = sqlx::query(
        "UPDATE incidents SET acknowledged_at = $1, acknowledged_by = $2 \
         WHERE id = $3 AND org_id = $4 AND acknowledged_at IS NULL",
    )
    .bind(ack_at)
    .bind(membership.membership.user_id)
    .bind(incident_id)
    .bind(org_id)
    .execute(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if claimed.rows_affected() == 0 {
        let gone: Option<i32> =
            sqlx::query_scalar("SELECT id FROM incidents WHERE id = $1 AND org_id = $2")
                .bind(incident_id)
                .bind(org_id)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        return Err(if gone.is_none() {
            ApiError::not_found("Incident not found")
        } else {
            ApiError::conflict("Incident already acknowledged")
        });
    }
    let actor_name = match membership.principal.human_user() {
        Some(user) if !user.full_name.is_empty() => user.full_name.clone(),
        Some(user) => user.email.clone(),
        None => "API key".to_string(),
    };
    let mut tx = begin(pool).await?;
    sqlx::query(
        "INSERT INTO incident_updates (incident_id, message, is_public, status) \
         VALUES ($1, $2, true, $3)",
    )
    .bind(incident_id)
    .bind(format!("Incident acknowledged by {actor_name}."))
    .bind(&row.status)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // incident.updated live publish is worker-side; skipped.
    Ok(Json(IncidentRead {
        acknowledged_at: Some(ack_at),
        acknowledged_by: membership.membership.user_id,
        ..incident_read(&row)
    }))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/updates",
    operation_id = "add_incident_update",
    params(
        ("incident_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Add incident update request"),
    responses(
        (status = 201, description = "Add incident update", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn add_incident_update(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
    body: Bytes,
) -> Result<(StatusCode, Json<IncidentUpdateRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    as_object(&body)?;
    let message = req_string_len(&body, "message", 1, usize::MAX)?;
    let is_public = opt_bool(&body, "is_public", true)?;
    let row = get_org_incident(pool, membership.membership.org_id, incident_id).await?;
    let inserted = sqlx::query_as::<_, UpdateRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO incident_updates (incident_id, message, is_public, status) \
         VALUES ($1, $2, $3, $4) RETURNING {UPDATE_COLUMNS}"
    )))
    .bind(row.id)
    .bind(&message)
    .bind(is_public)
    .bind(&row.status)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    // Public-update subscriber fan-out is worker-side; skipped.
    Ok((
        StatusCode::CREATED,
        Json(IncidentUpdateRead {
            id: inserted.id,
            incident_id: inserted.incident_id,
            message: inserted.message,
            is_public: inserted.is_public,
            status: inserted.status,
            created_at: inserted.created_at,
        }),
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}/updates",
    operation_id = "list_incident_updates",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List incident updates", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_incident_updates(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Json<Vec<IncidentUpdateRead>>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_incident(pool, membership.membership.org_id, incident_id).await?;
    let rows = sqlx::query_as::<_, UpdateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {UPDATE_COLUMNS} FROM incident_updates \
         WHERE incident_id = $1 ORDER BY created_at, id"
    )))
    .bind(row.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(
        rows.into_iter()
            .map(|r| IncidentUpdateRead {
                id: r.id,
                incident_id: r.incident_id,
                message: r.message,
                is_public: r.is_public,
                status: r.status,
                created_at: r.created_at,
            })
            .collect(),
    ))
}

// --- Postmortems (V4.4) ---------------------------------------------------------

/// Defensive parse of stored `action_items_json` (mirrors the model
/// property plus `PostmortemRead` validation): malformed JSON, non-list
/// payloads, and individually invalid entries read as empty/skipped.
fn parse_action_items(raw: &str) -> Vec<ActionItem> {
    let Ok(parsed) = serde_json::from_str::<Value>(raw) else {
        return Vec::new();
    };
    let Some(items) = parsed.as_array() else {
        return Vec::new();
    };
    items
        .iter()
        .filter_map(|item| {
            let obj = item.as_object()?;
            let title = obj.get("title")?.as_str()?;
            if title.is_empty() || title.chars().count() > 255 {
                return None;
            }
            let owner = match obj.get("owner") {
                None | Some(Value::Null) => None,
                Some(value) => {
                    let text = value.as_str()?;
                    if text.chars().count() > 255 {
                        return None;
                    }
                    Some(text.to_string())
                }
            };
            let done = match obj.get("done") {
                None => false,
                Some(Value::Bool(done)) => *done,
                Some(_) => return None,
            };
            Some(ActionItem {
                title: title.to_string(),
                owner,
                done,
            })
        })
        .collect()
}

/// Raw stored action items for the Markdown export (keeps unvalidated
/// entries visible, as the Python renderer does via `item.get(...)`).
fn raw_action_items(raw: &str) -> Vec<Value> {
    serde_json::from_str::<Value>(raw)
        .ok()
        .and_then(|parsed| parsed.as_array().cloned())
        .unwrap_or_default()
}

fn postmortem_read(row: &PostmortemRow) -> PostmortemRead {
    PostmortemRead {
        id: row.id,
        org_id: row.org_id,
        incident_id: row.incident_id,
        summary: row.summary.clone(),
        root_cause: row.root_cause.clone(),
        impact: row.impact.clone(),
        action_items: parse_action_items(&row.action_items_json),
        is_public: row.is_public,
        published_at: row.published_at,
        created_at: row.created_at,
        updated_at: row.updated_at,
    }
}

async fn get_org_postmortem<'q, E>(
    executor: E,
    org_id: i32,
    incident_id: i32,
) -> Result<(IncidentRow, PostmortemRow), ApiError>
where
    E: sqlx::PgExecutor<'q> + Copy,
{
    let incident = get_org_incident(executor, org_id, incident_id).await?;
    let postmortem = sqlx::query_as::<_, PostmortemRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {POSTMORTEM_COLUMNS} FROM postmortems WHERE incident_id = $1"
    )))
    .bind(incident.id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Postmortem not found"))?;
    Ok((incident, postmortem))
}

fn parse_action_items_body(body: &Value) -> Result<Vec<ActionItem>, ApiError> {
    let Some(value) = as_object(body)?.get("action_items") else {
        return Ok(Vec::new());
    };
    if value.is_null() {
        return Err(validation_error(
            loc("action_items"),
            "Input should be a valid list",
            "list_type",
        ));
    }
    let Some(items) = value.as_array() else {
        return Err(validation_error(
            loc("action_items"),
            "Input should be a valid list",
            "list_type",
        ));
    };
    let mut out = Vec::with_capacity(items.len());
    for (index, item) in items.iter().enumerate() {
        let Some(obj) = item.as_object() else {
            return Err(validation_error(
                vec![json!("body"), json!("action_items"), json!(index)],
                "Input should be a valid dictionary",
                "dict_type",
            ));
        };
        let Some(title) = obj.get("title") else {
            return Err(validation_error(
                vec![
                    json!("body"),
                    json!("action_items"),
                    json!(index),
                    json!("title"),
                ],
                "Field required",
                "missing",
            ));
        };
        let Some(title) = title.as_str() else {
            return Err(validation_error(
                vec![
                    json!("body"),
                    json!("action_items"),
                    json!(index),
                    json!("title"),
                ],
                "Input should be a valid string",
                "string_type",
            ));
        };
        if title.chars().count() < 1 {
            return Err(validation_error(
                vec![
                    json!("body"),
                    json!("action_items"),
                    json!(index),
                    json!("title"),
                ],
                "String should have at least 1 characters",
                "string_too_short",
            ));
        }
        if title.chars().count() > 255 {
            return Err(validation_error(
                vec![
                    json!("body"),
                    json!("action_items"),
                    json!(index),
                    json!("title"),
                ],
                "String should have at most 255 characters",
                "string_too_long",
            ));
        }
        let owner = match obj.get("owner") {
            None | Some(Value::Null) => None,
            Some(value) => {
                let Some(text) = value.as_str() else {
                    return Err(validation_error(
                        vec![
                            json!("body"),
                            json!("action_items"),
                            json!(index),
                            json!("owner"),
                        ],
                        "Input should be a valid string",
                        "string_type",
                    ));
                };
                if text.chars().count() > 255 {
                    return Err(validation_error(
                        vec![
                            json!("body"),
                            json!("action_items"),
                            json!(index),
                            json!("owner"),
                        ],
                        "String should have at most 255 characters",
                        "string_too_long",
                    ));
                }
                Some(text.to_string())
            }
        };
        let done = match obj.get("done") {
            None => false,
            Some(value) => value.as_bool().ok_or_else(|| {
                validation_error(
                    vec![
                        json!("body"),
                        json!("action_items"),
                        json!(index),
                        json!("done"),
                    ],
                    "Input should be a valid boolean",
                    "bool_type",
                )
            })?,
        };
        out.push(ActionItem {
            title: title.to_string(),
            owner,
            done,
        });
    }
    Ok(out)
}

fn action_items_json(items: &[ActionItem]) -> String {
    let array: Vec<Value> = items
        .iter()
        .map(|item| {
            json!({
                "title": item.title,
                "owner": item.owner,
                "done": item.done,
            })
        })
        .collect();
    serde_json::to_string(&array).unwrap_or_else(|_| "[]".to_string())
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}/postmortem",
    operation_id = "get_postmortem",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get postmortem", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_postmortem(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Json<PostmortemRead>, ApiError> {
    let pool = state.require_pool()?;
    let (_, postmortem) =
        get_org_postmortem(pool, membership.membership.org_id, incident_id).await?;
    Ok(Json(postmortem_read(&postmortem)))
}

#[utoipa::path(
    put,
    path = "/api/v1/incidents/{incident_id}/postmortem",
    operation_id = "put_postmortem",
    params(
        ("incident_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Put postmortem request"),
    responses(
        (status = 200, description = "Put postmortem", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn put_postmortem(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
    body: Bytes,
) -> Result<Json<PostmortemRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    as_object(&body)?;
    let summary = opt_string(&body, "summary", None)?;
    let root_cause = opt_string(&body, "root_cause", None)?;
    let impact = opt_string(&body, "impact", None)?;
    let action_items = parse_action_items_body(&body)?;
    let is_public = opt_bool(&body, "is_public", false)?;

    let org_id = membership.membership.org_id;
    let incident = get_org_incident(pool, org_id, incident_id).await?;
    let items_json = action_items_json(&action_items);
    let published = if is_public { Some(Utc::now()) } else { None };

    let mut tx = begin(pool).await?;
    let existing: Option<i32> =
        sqlx::query_scalar("SELECT id FROM postmortems WHERE incident_id = $1")
            .bind(incident.id)
            .fetch_optional(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    let (row, created) = if existing.is_some() {
        let row = sqlx::query_as::<_, PostmortemRow>(sqlx::AssertSqlSafe(format!(
            "UPDATE postmortems SET summary = $1, root_cause = $2, impact = $3, \
             action_items_json = $4, is_public = $5, \
             published_at = CASE WHEN published_at IS NOT NULL THEN published_at \
                                 WHEN $5 THEN $6 ELSE NULL END \
             WHERE incident_id = $7 RETURNING {POSTMORTEM_COLUMNS}"
        )))
        .bind(&summary)
        .bind(&root_cause)
        .bind(&impact)
        .bind(&items_json)
        .bind(is_public)
        .bind(published)
        .bind(incident.id)
        .fetch_one(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
        (row, false)
    } else {
        let inserted = sqlx::query_as::<_, PostmortemRow>(sqlx::AssertSqlSafe(format!(
            "INSERT INTO postmortems (org_id, incident_id, summary, root_cause, impact, \
             action_items_json, is_public, published_at) \
             VALUES ($1, $2, $3, $4, $5, $6, $7, $8) \
             ON CONFLICT (incident_id) DO NOTHING RETURNING {POSTMORTEM_COLUMNS}"
        )))
        .bind(org_id)
        .bind(incident.id)
        .bind(&summary)
        .bind(&root_cause)
        .bind(&impact)
        .bind(&items_json)
        .bind(is_public)
        .bind(published)
        .fetch_optional(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
        match inserted {
            Some(row) => (row, true),
            // #155: a concurrent first-time PUT won the race; apply this
            // request's fields to the winner's row (last-writer-wins).
            None => {
                let row = sqlx::query_as::<_, PostmortemRow>(sqlx::AssertSqlSafe(format!(
                    "UPDATE postmortems SET summary = $1, root_cause = $2, impact = $3, \
                     action_items_json = $4, is_public = $5, \
                     published_at = CASE WHEN published_at IS NOT NULL THEN published_at \
                                         WHEN $5 THEN $6 ELSE NULL END \
                     WHERE incident_id = $7 RETURNING {POSTMORTEM_COLUMNS}"
                )))
                .bind(&summary)
                .bind(&root_cause)
                .bind(&impact)
                .bind(&items_json)
                .bind(is_public)
                .bind(published)
                .bind(incident.id)
                .fetch_one(&mut *tx)
                .await
                .map_err(|_| ApiError::Internal)?;
                (row, false)
            }
        }
    };
    record_audit(
        &mut *tx,
        org_id,
        if created {
            "postmortem.create"
        } else {
            "postmortem.update"
        },
        "postmortem",
        Some(&incident.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"incident_id": incident.id, "is_public": is_public})),
        audit_ip(&headers, peer, &state).await.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(postmortem_read(&row)))
}

fn markdown_dt(value: Option<DateTime<Utc>>) -> String {
    value
        .map(|dt| dt.format("%Y-%m-%d %H:%M UTC").to_string())
        .unwrap_or_else(|| "—".to_string())
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}/postmortem.md",
    operation_id = "get_postmortem_markdown",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get postmortem markdown"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_postmortem_markdown(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Response, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let (incident, postmortem) = get_org_postmortem(pool, org_id, incident_id).await?;
    let updates = sqlx::query_as::<_, UpdateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {UPDATE_COLUMNS} FROM incident_updates \
         WHERE incident_id = $1 ORDER BY created_at, id"
    )))
    .bind(incident.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let target = if let Some(heartbeat_id) = incident.heartbeat_id {
        let name: Option<String> =
            sqlx::query_scalar("SELECT name FROM heartbeats WHERE id = $1 AND org_id = $2")
                .bind(heartbeat_id)
                .bind(org_id)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        format!(
            "Heartbeat: {}",
            name.unwrap_or_else(|| heartbeat_id.to_string())
        )
    } else if let Some(monitor_id) = incident.monitor_id {
        let name: Option<String> =
            sqlx::query_scalar("SELECT name FROM monitors WHERE id = $1 AND org_id = $2")
                .bind(monitor_id)
                .bind(org_id)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        format!(
            "Monitor: {}",
            name.unwrap_or_else(|| monitor_id.to_string())
        )
    } else {
        "Unknown".to_string()
    };

    let mut lines = vec![
        format!("# Postmortem: {}", incident.title),
        String::new(),
        format!("- **Incident:** #{}", incident.id),
        format!("- **Source:** {target}"),
        format!("- **Severity:** {}", incident.severity),
        format!("- **Status:** {}", incident.status),
        format!("- **Started:** {}", markdown_dt(Some(incident.started_at))),
        format!("- **Resolved:** {}", markdown_dt(incident.resolved_at)),
        format!(
            "- **Visibility:** {}",
            if postmortem.is_public {
                "public"
            } else {
                "internal"
            }
        ),
        format!("- **Published:** {}", markdown_dt(postmortem.published_at)),
        String::new(),
        "## Summary".to_string(),
        String::new(),
        postmortem
            .summary
            .clone()
            .unwrap_or_else(|| "_No summary recorded._".to_string()),
        String::new(),
        "## Root cause".to_string(),
        String::new(),
        postmortem
            .root_cause
            .clone()
            .unwrap_or_else(|| "_No root cause recorded._".to_string()),
        String::new(),
        "## Impact".to_string(),
        String::new(),
        postmortem
            .impact
            .clone()
            .unwrap_or_else(|| "_No impact recorded._".to_string()),
        String::new(),
        "## Timeline".to_string(),
        String::new(),
    ];
    if updates.is_empty() {
        lines.push("_No timeline updates recorded._".to_string());
    } else {
        for update in &updates {
            lines.push(format!(
                "- **{}** ({}) {}",
                markdown_dt(Some(update.created_at)),
                update.status,
                update.message
            ));
        }
    }
    lines.extend(["".to_string(), "## Action items".to_string(), String::new()]);
    let items = raw_action_items(&postmortem.action_items_json);
    if items.is_empty() {
        lines.push("_No action items recorded._".to_string());
    } else {
        for item in items {
            let title = item
                .get("title")
                .and_then(Value::as_str)
                .unwrap_or("")
                .trim();
            let title = if title.is_empty() {
                "(untitled)"
            } else {
                title
            };
            let owner = item
                .get("owner")
                .and_then(Value::as_str)
                .unwrap_or("")
                .trim();
            let suffix = if owner.is_empty() {
                String::new()
            } else {
                format!(" — {owner}")
            };
            let box_ = if item.get("done").and_then(Value::as_bool).unwrap_or(false) {
                "x"
            } else {
                " "
            };
            lines.push(format!("- [{box_}] {title}{suffix}"));
        }
    }
    lines.extend([
        String::new(),
        "---".to_string(),
        format!(
            "_Generated by PulseGrid on {}._",
            Utc::now().format("%Y-%m-%d")
        ),
        String::new(),
    ]);
    let markdown = lines.join("\n");
    Response::builder()
        .status(StatusCode::OK)
        .header("content-type", "text/markdown; charset=utf-8")
        .header(
            "content-disposition",
            format!("attachment; filename=\"postmortem-{}.md\"", incident.id),
        )
        .body(Body::from(markdown))
        .map_err(|_| ApiError::Internal)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn compliance_and_minutes_round_to_one_decimal() {
        assert_eq!(compliance_rate(1, 3), Some(25.0));
        assert_eq!(compliance_rate(2, 3), Some(40.0));
        assert_eq!(compliance_rate(0, 0), None);
        assert_eq!(to_minutes(Some(90.0)), Some(1.5));
        assert_eq!(to_minutes(None), None);
    }

    #[test]
    fn stored_action_items_skip_malformed_entries() {
        let raw = r#"[{"title": "Fix it", "owner": "Ada", "done": true}, {"title": ""}, 42, {"title": "No done flag"}]"#;
        let items = parse_action_items(raw);
        assert_eq!(items.len(), 2);
        assert!(items[0].done);
        assert!(!items[1].done);
        assert!(parse_action_items("not json").is_empty());
    }
}
