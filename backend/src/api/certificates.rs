//! Tracked-certificate inventory, ported from
//! `backend/app/api/v1/certificates.py` (V9.2). The observed
//! snapshot and derived `status` are written only by the worker
//! certificate sweep; manual writes were deprecated (R1, 410) in
//! favor of the AI copilot's `create_certificate` /
//! `update_certificate` / `delete_certificate` intents, which go
//! through the shared `*_in_tx` helpers below. Reads and the
//! certificate digest stay open.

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
use sqlx::{FromRow, PgPool, Postgres, QueryBuilder};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::error::ApiError;
use crate::state::AppState;

const NOT_FOUND: &str = "Certificate not found";
const COLUMNS: &str = "id, org_id, hostname, port, issuer, subject, expires_at, \
     warn_days_before, status, last_checked_at, created_at";

#[derive(Debug, Clone, FromRow)]
struct CertificateRow {
    id: i32,
    org_id: i32,
    hostname: String,
    port: i32,
    issuer: Option<String>,
    subject: Option<String>,
    expires_at: Option<DateTime<Utc>>,
    warn_days_before: i32,
    status: String,
    last_checked_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct CertificateRead {
    id: i32,
    org_id: i32,
    hostname: String,
    port: i32,
    issuer: Option<String>,
    subject: Option<String>,
    expires_at: Option<DateTime<Utc>>,
    warn_days_before: i32,
    status: String,
    last_checked_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
}

impl CertificateRead {
    pub(crate) fn id(&self) -> i32 {
        self.id
    }
}

fn certificate_read(row: &CertificateRow) -> CertificateRead {
    CertificateRead {
        id: row.id,
        org_id: row.org_id,
        hostname: row.hostname.clone(),
        port: row.port,
        issuer: row.issuer.clone(),
        subject: row.subject.clone(),
        expires_at: row.expires_at,
        warn_days_before: row.warn_days_before,
        status: row.status.clone(),
        last_checked_at: row.last_checked_at,
        created_at: row.created_at,
    }
}

async fn get_org_certificate(
    pool: &PgPool,
    org_id: i32,
    certificate_id: i32,
) -> Result<CertificateRow, ApiError> {
    sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM tracked_certificates WHERE id = $1 AND org_id = $2"
    )))
    .bind(certificate_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(NOT_FOUND))
}

async fn fetch_certificate_in_tx(
    tx: &mut sqlx::Transaction<'_, Postgres>,
    org_id: i32,
    certificate_id: i32,
) -> Result<CertificateRow, ApiError> {
    sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM tracked_certificates WHERE id = $1 AND org_id = $2"
    )))
    .bind(certificate_id)
    .bind(org_id)
    .fetch_optional(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(NOT_FOUND))
}

/// Shared write path for certificate creation, used by the copilot
/// `create_certificate` intent. Dedupes on `(org_id, hostname,
/// port)`: an existing row is returned as-is (no write, no audit),
/// so re-asking the copilot to track the same host is idempotent.
pub(crate) async fn insert_certificate_in_tx(
    tx: &mut sqlx::Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    hostname: &str,
    port: i32,
    warn_days_before: i32,
    ip: Option<&str>,
) -> Result<CertificateRead, ApiError> {
    if let Some(existing) = sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM tracked_certificates \
         WHERE org_id = $1 AND hostname = $2 AND port = $3"
    )))
    .bind(org_id)
    .bind(hostname)
    .bind(port)
    .fetch_optional(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?
    {
        return Ok(certificate_read(&existing));
    }
    let row: CertificateRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "INSERT INTO tracked_certificates (org_id, hostname, port, warn_days_before) \
         VALUES ($1, $2, $3, $4) RETURNING {COLUMNS}"
    )))
    .bind(org_id)
    .bind(hostname)
    .bind(port)
    .bind(warn_days_before)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut **tx,
        org_id,
        "certificate.create",
        "certificate",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({
            "hostname": row.hostname,
            "port": row.port,
            "warn_days_before": row.warn_days_before,
        })),
        ip,
    )
    .await?;
    Ok(certificate_read(&row))
}

/// Shared write path for certificate updates, used by the copilot
/// `update_certificate` intent. Org-scoped fetch first (404 on
/// miss/foreign), partial update of `warn_days_before` / `port` only
/// (hostname is the row's identity and never mutates), in-tx
/// `certificate.update` audit with the sorted `changed` list.
pub(crate) async fn update_certificate_in_tx(
    tx: &mut sqlx::Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    certificate_id: i32,
    warn_days_before: Option<i32>,
    port: Option<i32>,
    ip: Option<&str>,
) -> Result<CertificateRead, ApiError> {
    let current = fetch_certificate_in_tx(tx, org_id, certificate_id).await?;
    let mut updated = current.clone();
    let mut changed: Vec<&str> = Vec::new();
    if warn_days_before.is_some() || port.is_some() {
        let mut qb = QueryBuilder::<Postgres>::new("UPDATE tracked_certificates SET ");
        let mut first = true;
        if let Some(value) = warn_days_before {
            if !first {
                qb.push(", ");
            }
            first = false;
            qb.push("warn_days_before = ").push_bind(value);
            changed.push("warn_days_before");
        }
        if let Some(value) = port {
            if !first {
                qb.push(", ");
            }
            qb.push("port = ").push_bind(value);
            changed.push("port");
        }
        qb.push(" WHERE id = ").push_bind(certificate_id);
        qb.push(" AND org_id = ").push_bind(org_id);
        qb.push(format!(" RETURNING {COLUMNS}"));
        updated = qb
            .build_query_as::<CertificateRow>()
            .fetch_optional(&mut **tx)
            .await
            .map_err(|_| ApiError::Internal)?
            .ok_or_else(|| ApiError::not_found(NOT_FOUND))?;
    }
    changed.sort_unstable();
    record_audit(
        &mut **tx,
        org_id,
        "certificate.update",
        "certificate",
        Some(&updated.id.to_string()),
        actor,
        Some(&json!({ "hostname": updated.hostname, "changed": changed })),
        ip,
    )
    .await?;
    Ok(certificate_read(&updated))
}

/// Shared write path for certificate deletion, used by the copilot
/// `delete_certificate` intent. Org-scoped fetch first (404 on
/// miss/foreign), in-tx `certificate.delete` audit, then delete.
pub(crate) async fn delete_certificate_in_tx(
    tx: &mut sqlx::Transaction<'_, Postgres>,
    org_id: i32,
    actor: Option<i32>,
    certificate_id: i32,
    ip: Option<&str>,
) -> Result<(), ApiError> {
    let certificate = fetch_certificate_in_tx(tx, org_id, certificate_id).await?;
    record_audit(
        &mut **tx,
        org_id,
        "certificate.delete",
        "certificate",
        Some(&certificate.id.to_string()),
        actor,
        Some(&json!({ "hostname": certificate.hostname })),
        ip,
    )
    .await?;
    sqlx::query("DELETE FROM tracked_certificates WHERE id = $1 AND org_id = $2")
        .bind(certificate_id)
        .bind(org_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(())
}

/// 410 for the manual certificate write endpoints (R1). Every
/// principal gets it — no Terraform/config_as_code consumer of these
/// routes exists — after `require_writer` (members get 403) and, for
/// id-scoped handlers, the 404-first org fetch (unknown/foreign ids
/// never leak as 410).
pub(crate) fn certificates_deprecated() -> ApiError {
    ApiError::gone(
        "Certificate tracking is deprecated for manual writes: track, update, and \
         remove certificates through the AI copilot instead — ask it in natural \
         language on the dashboard. The worker sweep performs certificate checks \
         automatically.",
    )
}

// --- Digest ------------------------------------------------------------------

/// One expiring/expired certificate in the digest, with a Rust-side
/// `days_until_expiry` (floor division on seconds).
#[derive(Serialize, ToSchema)]
pub(crate) struct CertificateDigestItem {
    id: i32,
    hostname: String,
    port: i32,
    expires_at: Option<DateTime<Utc>>,
    days_until_expiry: Option<i64>,
    status: String,
    warn_days_before: i32,
    last_checked_at: Option<DateTime<Utc>>,
}

impl From<&CertificateRow> for CertificateDigestItem {
    fn from(row: &CertificateRow) -> Self {
        let days_until_expiry = row
            .expires_at
            .map(|expires_at| (expires_at - Utc::now()).num_seconds().div_euclid(86_400));
        CertificateDigestItem {
            id: row.id,
            hostname: row.hostname.clone(),
            port: row.port,
            expires_at: row.expires_at,
            days_until_expiry,
            status: row.status.clone(),
            warn_days_before: row.warn_days_before,
            last_checked_at: row.last_checked_at,
        }
    }
}

/// An https monitor host with no `tracked_certificates` row — a
/// discovery hint for the copilot, never auto-inserted.
#[derive(Serialize, ToSchema)]
pub(crate) struct UntrackedHttpsHost {
    hostname: String,
    port: u16,
    monitor_count: i64,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct CertificateDigestRead {
    total: i64,
    valid: i64,
    expiring_soon: i64,
    expired: i64,
    never_checked: i64,
    expiring: Vec<CertificateDigestItem>,
    untracked_https_hosts: Vec<UntrackedHttpsHost>,
}

#[derive(FromRow)]
struct DigestCounts {
    total: i64,
    valid: i64,
    expiring_soon: i64,
    expired: i64,
    never_checked: i64,
}

#[derive(FromRow)]
struct MonitorUrlCount {
    url: String,
    monitor_count: i64,
}

async fn untracked_https_hosts(pool: &PgPool, org_id: i32) -> Vec<UntrackedHttpsHost> {
    let tracked: Vec<(String, i32)> =
        sqlx::query_as("SELECT hostname, port FROM tracked_certificates WHERE org_id = $1")
            .bind(org_id)
            .fetch_all(pool)
            .await
            .unwrap_or_default();
    let tracked_pairs: std::collections::HashSet<(&str, i32)> =
        tracked.iter().map(|(h, p)| (h.as_str(), *p)).collect();

    let rows: Vec<MonitorUrlCount> = sqlx::query_as(
        "SELECT url, COUNT(*) AS monitor_count FROM monitors \
         WHERE org_id = $1 AND monitor_type = 'http' AND url LIKE 'https://%' \
         GROUP BY url",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .unwrap_or_default();

    // Dedup by (hostname, port) summing counts across URL variants
    // (paths, query strings); unparseable URLs are skipped.
    let mut by_host: std::collections::HashMap<(String, u16), i64> =
        std::collections::HashMap::new();
    for row in rows {
        let Ok(parsed) = url::Url::parse(&row.url) else {
            continue;
        };
        let Some(hostname) = parsed.host_str() else {
            continue;
        };
        let port = parsed.port_or_known_default().unwrap_or(443);
        if tracked_pairs.contains(&(hostname, port as i32)) {
            continue;
        }
        *by_host.entry((hostname.to_string(), port)).or_insert(0) += row.monitor_count;
    }
    let mut hosts: Vec<UntrackedHttpsHost> = by_host
        .into_iter()
        .map(|((hostname, port), monitor_count)| UntrackedHttpsHost {
            hostname,
            port,
            monitor_count,
        })
        .collect();
    hosts.sort_by(|a, b| {
        b.monitor_count
            .cmp(&a.monitor_count)
            .then_with(|| a.hostname.cmp(&b.hostname))
            .then_with(|| a.port.cmp(&b.port))
    });
    hosts.truncate(100);
    hosts
}

// --- Handlers ----------------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/certificates",
    operation_id = "list_certificates",
    responses(
        (status = 200, description = "List certificates", body = Vec<CertificateRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_certificates(
    State(state): State<Arc<AppState>>,
    Query(params): Query<Map<String, Value>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<CertificateRead>>, ApiError> {
    let pool = state.require_pool()?;
    let status_filter = params.get("status").and_then(Value::as_str);
    let rows = match status_filter {
        Some(status) => sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {COLUMNS} FROM tracked_certificates \
             WHERE org_id = $1 AND status = $2 ORDER BY hostname, id"
        )))
        .bind(membership.membership.org_id)
        .bind(status)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?,
        None => sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {COLUMNS} FROM tracked_certificates \
             WHERE org_id = $1 ORDER BY hostname, id"
        )))
        .bind(membership.membership.org_id)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?,
    };
    Ok(Json(rows.iter().map(certificate_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/certificates",
    operation_id = "create_certificate",
    request_body(content = serde_json::Value, description = "Create certificate request"),
    responses(
        (status = 201, description = "Create certificate", body = CertificateRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Forbidden"),
        (status = 410, description = "Manual certificate creation is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_certificate(
    _state: State<Arc<AppState>>,
    _peer: ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    _body_bytes: Bytes,
) -> Result<(StatusCode, Json<CertificateRead>), ApiError> {
    require_writer(&membership).await?;
    Err(certificates_deprecated())
}

#[utoipa::path(
    get,
    path = "/api/v1/certificates/expiring",
    operation_id = "list_expiring_certificates",
    responses(
        (status = 200, description = "List expiring certificates", body = Vec<CertificateRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_expiring_certificates(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<CertificateRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM tracked_certificates \
         WHERE org_id = $1 AND status IN ('expired', 'expiring_soon') \
         ORDER BY (expires_at IS NULL), expires_at, id"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(certificate_read).collect()))
}

#[utoipa::path(
    get,
    path = "/api/v1/certificates/digest",
    operation_id = "list_certificate_digest",
    responses(
        (status = 200, description = "Certificate digest", body = CertificateDigestRead),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_certificate_digest(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<CertificateDigestRead>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let counts: DigestCounts = sqlx::query_as(
        "SELECT COUNT(*) AS total, \
         COUNT(*) FILTER (WHERE status = 'valid') AS valid, \
         COUNT(*) FILTER (WHERE status = 'expiring_soon') AS expiring_soon, \
         COUNT(*) FILTER (WHERE status = 'expired') AS expired, \
         COUNT(*) FILTER (WHERE expires_at IS NULL) AS never_checked \
         FROM tracked_certificates WHERE org_id = $1",
    )
    .bind(org_id)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let rows = sqlx::query_as::<_, CertificateRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COLUMNS} FROM tracked_certificates \
         WHERE org_id = $1 AND status IN ('expired', 'expiring_soon') \
         ORDER BY (expires_at IS NULL), expires_at, id LIMIT 50"
    )))
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let untracked = untracked_https_hosts(pool, org_id).await;
    Ok(Json(CertificateDigestRead {
        total: counts.total,
        valid: counts.valid,
        expiring_soon: counts.expiring_soon,
        expired: counts.expired,
        never_checked: counts.never_checked,
        expiring: rows.iter().map(CertificateDigestItem::from).collect(),
        untracked_https_hosts: untracked,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/certificates/{certificate_id}",
    operation_id = "get_certificate",
    params(
        ("certificate_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get certificate", body = CertificateRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_certificate(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(certificate_id): Path<i32>,
) -> Result<Json<CertificateRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_certificate(pool, membership.membership.org_id, certificate_id).await?;
    Ok(Json(certificate_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/certificates/{certificate_id}",
    operation_id = "update_certificate",
    params(
        ("certificate_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update certificate request"),
    responses(
        (status = 200, description = "Update certificate", body = CertificateRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Forbidden"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual certificate updates are deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_certificate(
    State(state): State<Arc<AppState>>,
    _peer: ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(certificate_id): Path<i32>,
    _body_bytes: Bytes,
) -> Result<Json<CertificateRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let _current = get_org_certificate(pool, membership.membership.org_id, certificate_id).await?;
    Err(certificates_deprecated())
}

#[utoipa::path(
    delete,
    path = "/api/v1/certificates/{certificate_id}",
    operation_id = "delete_certificate",
    params(
        ("certificate_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete certificate"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Forbidden"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual certificate deletion is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_certificate(
    State(state): State<Arc<AppState>>,
    _peer: ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(certificate_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let _current = get_org_certificate(pool, membership.membership.org_id, certificate_id).await?;
    Err(certificates_deprecated())
}

#[utoipa::path(
    post,
    path = "/api/v1/certificates/{certificate_id}/record-check",
    operation_id = "record_certificate_check",
    params(
        ("certificate_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Record certificate check request"),
    responses(
        (status = 201, description = "Record certificate check", body = CertificateRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Forbidden"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual certificate checks are deprecated; the worker sweep performs checks"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn record_certificate_check(
    State(state): State<Arc<AppState>>,
    _peer: ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(certificate_id): Path<i32>,
    _body_bytes: Bytes,
) -> Result<Json<CertificateRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let _current = get_org_certificate(pool, membership.membership.org_id, certificate_id).await?;
    Err(certificates_deprecated())
}
