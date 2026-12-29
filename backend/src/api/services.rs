//! Service catalog & dependency graph, ported from
//! `backend/app/api/v1/services.py` (V7.2). Org-scoped CRUD with
//! per-org unique slugs (409 on collision), monitor links, dependency
//! edges with self/cycle rejection (422) and duplicate rejection (409),
//! and a graph view computing worst-active-monitor health plus
//! transitive downstream impact. Unique-constraint violations translate
//! to the same 409s as the check-then-act probes (#153 pattern).

use std::collections::{BTreeMap, HashMap, HashSet};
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
use serde_json::{json, Value};
use sqlx::{FromRow, PgConnection, Postgres, QueryBuilder};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_integer, as_object, field_present, opt_string, parse_json_body, req_string_len,
    require_http_url, validation_error,
};
use crate::error::ApiError;
use crate::state::AppState;

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

const SERVICE_NOT_FOUND: &str = "Service not found";
const MONITOR_NOT_FOUND: &str = "Monitor not found";
/// Closed tier set, shared by the form handlers and the copilot
/// draft validators.
pub(crate) const SERVICE_TIERS: [&str; 3] = ["tier1", "tier2", "tier3"];
const SERVICE_COLUMNS: &str = "id, org_id, name, slug, tier, owner_email, repo_url, \
     description, created_at";
const MONITOR_COLUMNS: &str = "id, name, url, is_active, last_status, last_checked_at";

#[derive(Debug, Clone, FromRow)]
struct ServiceRow {
    id: i32,
    org_id: i32,
    name: String,
    slug: String,
    tier: String,
    owner_email: Option<String>,
    repo_url: Option<String>,
    description: Option<String>,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct ServiceRead {
    pub(crate) id: i32,
    org_id: i32,
    name: String,
    slug: String,
    tier: String,
    owner_email: Option<String>,
    repo_url: Option<String>,
    description: Option<String>,
    created_at: DateTime<Utc>,
}

fn service_read(row: &ServiceRow) -> ServiceRead {
    ServiceRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        slug: row.slug.clone(),
        tier: row.tier.clone(),
        owner_email: row.owner_email.clone(),
        repo_url: row.repo_url.clone(),
        description: row.description.clone(),
        created_at: row.created_at,
    }
}

#[derive(Debug, Clone, FromRow)]
struct MonitorRow {
    id: i32,
    name: String,
    url: String,
    is_active: bool,
    last_status: Option<String>,
    last_checked_at: Option<DateTime<Utc>>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct ServiceMonitorRead {
    id: i32,
    name: String,
    url: String,
    is_active: bool,
    last_status: Option<String>,
    last_checked_at: Option<DateTime<Utc>>,
}

fn monitor_read(row: &MonitorRow) -> ServiceMonitorRead {
    ServiceMonitorRead {
        id: row.id,
        name: row.name.clone(),
        url: row.url.clone(),
        is_active: row.is_active,
        last_status: row.last_status.clone(),
        last_checked_at: row.last_checked_at,
    }
}

#[derive(Debug, Clone, FromRow)]
struct EdgeRow {
    id: i32,
    service_id: i32,
    depends_on_service_id: i32,
    relationship_type: String,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct ServiceDependencyRead {
    id: i32,
    service_id: i32,
    service_name: String,
    depends_on_service_id: i32,
    depends_on_name: String,
    relationship_type: String,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct ServiceHealth {
    status: String,
    monitors: Vec<ServiceMonitorRead>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct ServiceGraphNode {
    id: i32,
    name: String,
    slug: String,
    tier: String,
    health: ServiceHealth,
    dependencies: Vec<i32>,
    dependents: Vec<i32>,
    impacted_services: Vec<i32>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct ServiceGraphEdge {
    id: i32,
    service_id: i32,
    depends_on_service_id: i32,
    relationship_type: String,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct ServiceGraphResponse {
    nodes: Vec<ServiceGraphNode>,
    edges: Vec<ServiceGraphEdge>,
}

async fn get_org_service<'q, E>(
    executor: E,
    org_id: i32,
    service_id: i32,
) -> Result<ServiceRow, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, ServiceRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {SERVICE_COLUMNS} FROM services WHERE id = $1 AND org_id = $2"
    )))
    .bind(service_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(SERVICE_NOT_FOUND))
}

async fn get_org_monitor<'q, E>(
    executor: E,
    org_id: i32,
    monitor_id: i32,
) -> Result<MonitorRow, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, MonitorRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {MONITOR_COLUMNS} FROM monitors WHERE id = $1 AND org_id = $2"
    )))
    .bind(monitor_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(MONITOR_NOT_FOUND))
}

async fn slug_taken<'q, E>(
    executor: E,
    org_id: i32,
    slug: &str,
    exclude_id: Option<i32>,
) -> Result<bool, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    let row: Option<i32> = match exclude_id {
        Some(id) => sqlx::query_scalar(
            "SELECT id FROM services WHERE org_id = $1 AND slug = $2 AND id != $3",
        )
        .bind(org_id)
        .bind(slug)
        .bind(id)
        .fetch_optional(executor)
        .await
        .map_err(|_| ApiError::Internal)?,
        None => sqlx::query_scalar("SELECT id FROM services WHERE org_id = $1 AND slug = $2")
            .bind(org_id)
            .bind(slug)
            .fetch_optional(executor)
            .await
            .map_err(|_| ApiError::Internal)?,
    };
    Ok(row.is_some())
}

/// Port of `_slugify`: lowercase, non-alphanumeric runs become one `-`.
pub(crate) fn slugify(name: &str) -> String {
    let mut out = String::new();
    let mut pending_dash = false;
    for ch in name.chars() {
        if ch.is_ascii_alphanumeric() {
            if pending_dash && !out.is_empty() {
                out.push('-');
            }
            pending_dash = false;
            out.push(ch.to_ascii_lowercase());
        } else {
            pending_dash = true;
        }
    }
    out
}

/// Port of `_SLUG_RE`: `^[a-z0-9]+(?:-[a-z0-9]+)*$`.
pub(crate) fn valid_slug(slug: &str) -> bool {
    !slug.is_empty()
        && slug.split('-').all(|segment| {
            !segment.is_empty()
                && segment
                    .bytes()
                    .all(|b| b.is_ascii_lowercase() || b.is_ascii_digit())
        })
}

fn aggregate_health(monitors: &[MonitorRow]) -> &'static str {
    let mut has_degraded = false;
    let mut has_up = false;
    for monitor in monitors {
        if !monitor.is_active {
            continue;
        }
        match monitor.last_status.as_deref() {
            Some("down") => return "down",
            Some("degraded") => has_degraded = true,
            Some("up") => has_up = true,
            _ => {}
        }
    }
    if has_degraded {
        return "degraded";
    }
    if has_up {
        return "up";
    }
    "unknown"
}

async fn reaches_via_dependencies(
    executor: &mut PgConnection,
    org_id: i32,
    start_id: i32,
    goal_id: i32,
) -> Result<bool, ApiError> {
    let mut visited: HashSet<i32> = HashSet::new();
    let mut frontier = vec![start_id];
    while let Some(current) = frontier.pop() {
        if current == goal_id {
            return Ok(true);
        }
        if !visited.insert(current) {
            continue;
        }
        let nexts: Vec<i32> = sqlx::query_scalar(
            "SELECT depends_on_service_id FROM service_dependencies \
             WHERE org_id = $1 AND service_id = $2",
        )
        .bind(org_id)
        .bind(current)
        .fetch_all(&mut *executor)
        .await
        .map_err(|_| ApiError::Internal)?;
        frontier.extend(nexts);
    }
    Ok(false)
}

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

fn optional_http_url(body: &Value, field: &str, max: usize) -> Result<Option<String>, ApiError> {
    let Some(value) = as_object(body)?.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let Some(text) = value.as_str() else {
        return Err(validation_error(
            loc(field),
            "Input should be a valid string",
            "string_type",
        ));
    };
    if text.chars().count() > max {
        return Err(validation_error(
            loc(field),
            &format!("String should have at most {max} characters"),
            "string_too_long",
        ));
    }
    Ok(Some(require_http_url(field, text)?))
}

/// Link `monitor_ids` to `service_id` inside `tx`. Every monitor is
/// existence-checked org-scoped first, so a foreign or missing id is
/// a 404 the caller can translate to an opaque 422; the service row
/// insert shares the transaction, so a failed link rolls it back.
/// No audit here — callers audit their own action.
async fn link_monitors_in_tx(
    tx: &mut sqlx::Transaction<'_, Postgres>,
    org_id: i32,
    service_id: i32,
    monitor_ids: &[i32],
) -> Result<(), ApiError> {
    for &monitor_id in monitor_ids {
        let monitor = get_org_monitor(&mut **tx, org_id, monitor_id).await?;
        sqlx::query("INSERT INTO service_monitors (service_id, monitor_id) VALUES ($1, $2)")
            .bind(service_id)
            .bind(monitor.id)
            .execute(&mut **tx)
            .await
            .map_err(|err| {
                if is_unique_violation(&err) {
                    ApiError::conflict("Monitor already linked to this service")
                } else {
                    ApiError::Internal
                }
            })?;
    }
    Ok(())
}

/// Shared write path for service creation, used by the POST form
/// handler and the copilot `create_service` intent. Slug-collision
/// pre-check, insert, optional monitor links, and a single in-tx
/// `service.create` audit (metadata includes `monitor_ids`, empty
/// when none). A unique-violation on `uq_services_org_slug` maps to
/// the same 409 as the pre-check.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_service_in_tx(
    tx: &mut sqlx::Transaction<'_, Postgres>,
    _pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    name: &str,
    slug: &str,
    tier: &str,
    owner_email: Option<&str>,
    repo_url: Option<&str>,
    description: Option<&str>,
    monitor_ids: &[i32],
    ip: Option<&str>,
) -> Result<ServiceRead, ApiError> {
    if slug_taken(&mut **tx, org_id, slug, None).await? {
        return Err(ApiError::conflict("Slug already in use"));
    }
    let inserted = sqlx::query_as::<_, ServiceRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO services (org_id, name, slug, tier, owner_email, repo_url, description) \
         VALUES ($1, $2, $3, $4, $5, $6, $7) RETURNING {SERVICE_COLUMNS}"
    )))
    .bind(org_id)
    .bind(name)
    .bind(slug)
    .bind(tier)
    .bind(owner_email)
    .bind(repo_url)
    .bind(description)
    .fetch_one(&mut **tx)
    .await;
    let row = match inserted {
        Ok(row) => row,
        Err(err) if is_unique_violation(&err) => {
            return Err(ApiError::conflict("Slug already in use"));
        }
        Err(_) => return Err(ApiError::Internal),
    };
    link_monitors_in_tx(tx, org_id, row.id, monitor_ids).await?;
    record_audit(
        &mut **tx,
        org_id,
        "service.create",
        "service",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({
            "name": row.name,
            "slug": row.slug,
            "tier": row.tier,
            "monitor_ids": monitor_ids,
        })),
        ip,
    )
    .await?;
    Ok(service_read(&row))
}

/// Shared write path for service updates, used by the PATCH form
/// handler and the copilot `update_service` intent. Org-scoped fetch
/// first (404 on miss), slug-collision check, partial `QueryBuilder`
/// update scoped by `id AND org_id`, and an in-tx `service.update`
/// audit with the sorted `changed` list. An empty change set audits
/// without writing, preserving the form handler's no-op behavior.
///
/// `name`/`slug`/`tier`: `None` leaves the field unchanged.
/// `owner_email`/`repo_url`/`description`: outer `None` leaves the
/// field unchanged, `Some(None)` clears it, `Some(Some(text))` sets
/// it.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn update_service_in_tx(
    tx: &mut sqlx::Transaction<'_, Postgres>,
    _pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    service_id: i32,
    name: Option<&str>,
    slug: Option<&str>,
    tier: Option<&str>,
    owner_email: Option<Option<&str>>,
    repo_url: Option<Option<&str>>,
    description: Option<Option<&str>>,
    ip: Option<&str>,
) -> Result<ServiceRead, ApiError> {
    let current = get_org_service(&mut **tx, org_id, service_id).await?;
    if let Some(slug) = slug {
        if slug_taken(&mut **tx, org_id, slug, Some(service_id)).await? {
            return Err(ApiError::conflict("Slug already in use"));
        }
    }
    let mut changed: Vec<&str> = Vec::new();
    for (field, value) in [("name", name), ("slug", slug), ("tier", tier)] {
        if value.is_some() {
            changed.push(field);
        }
    }
    if owner_email.is_some() {
        changed.push("owner_email");
    }
    if repo_url.is_some() {
        changed.push("repo_url");
    }
    if description.is_some() {
        changed.push("description");
    }
    if changed.is_empty() {
        // Empty exclude_unset dump: no-op, audit with no changes.
        record_audit(
            &mut **tx,
            org_id,
            "service.update",
            "service",
            Some(&current.id.to_string()),
            actor,
            Some(&json!({"name": current.name, "changed": changed})),
            ip,
        )
        .await?;
        return Ok(service_read(&current));
    }
    let mut qb = QueryBuilder::<Postgres>::new("UPDATE services SET ");
    let mut first = true;
    for (field, value) in [("name", name), ("slug", slug), ("tier", tier)] {
        if let Some(value) = value {
            if !first {
                qb.push(", ");
            }
            first = false;
            qb.push(format!("{field} = ")).push_bind(value);
        }
    }
    if let Some(value) = owner_email {
        if !first {
            qb.push(", ");
        }
        first = false;
        qb.push("owner_email = ").push_bind(value);
    }
    if let Some(value) = repo_url {
        if !first {
            qb.push(", ");
        }
        first = false;
        qb.push("repo_url = ").push_bind(value);
    }
    if let Some(value) = description {
        if !first {
            qb.push(", ");
        }
        qb.push("description = ").push_bind(value);
    }
    qb.push(" WHERE id = ").push_bind(service_id);
    qb.push(" AND org_id = ").push_bind(org_id);
    qb.push(format!(" RETURNING {SERVICE_COLUMNS}"));
    let updated = qb
        .build_query_as::<ServiceRow>()
        .fetch_optional(&mut **tx)
        .await;
    let row = match updated {
        Ok(Some(row)) => row,
        Ok(None) => return Err(ApiError::not_found(SERVICE_NOT_FOUND)),
        Err(err) if is_unique_violation(&err) => {
            return Err(ApiError::conflict("Slug already in use"));
        }
        Err(_) => return Err(ApiError::Internal),
    };
    changed.sort_unstable();
    record_audit(
        &mut **tx,
        org_id,
        "service.update",
        "service",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({"name": row.name, "changed": changed})),
        ip,
    )
    .await?;
    Ok(service_read(&row))
}

#[utoipa::path(
    get,
    path = "/api/v1/services",
    operation_id = "list_services",
    responses(
        (status = 200, description = "List services", body = Vec<ServiceRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_services(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<ServiceRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, ServiceRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {SERVICE_COLUMNS} FROM services WHERE org_id = $1 \
         ORDER BY tier, name, id"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(service_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/services",
    operation_id = "create_service",
    request_body(content = serde_json::Value, description = "Create service request"),
    responses(
        (status = 201, description = "Create service", body = ServiceRead),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_service(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: Bytes,
) -> Result<(StatusCode, Json<ServiceRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    as_object(&body)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let slug = match as_object(&body)?.get("slug") {
        None | Some(Value::Null) => slugify(&name),
        Some(value) => {
            let text = value.as_str().ok_or_else(|| {
                validation_error(loc("slug"), "Input should be a valid string", "string_type")
            })?;
            if text.chars().count() > 120 {
                return Err(validation_error(
                    loc("slug"),
                    "String should have at most 120 characters",
                    "string_too_long",
                ));
            }
            if !valid_slug(text) {
                return Err(validation_error(
                    loc("slug"),
                    "String should match pattern ^[a-z0-9]+(?:-[a-z0-9]+)*$",
                    "pattern",
                ));
            }
            text.to_string()
        }
    };
    if slug.is_empty() || !valid_slug(&slug) {
        return Err(ApiError::unprocessable(
            "Could not derive a slug from the name — provide one explicitly",
        ));
    }
    let tier = match as_object(&body)?.get("tier") {
        None | Some(Value::Null) => "tier2".to_string(),
        Some(value) => {
            let text = value.as_str().ok_or_else(|| {
                validation_error(loc("tier"), "Input should be a valid string", "string_type")
            })?;
            if !SERVICE_TIERS.contains(&text) {
                return Err(validation_error(
                    loc("tier"),
                    "Input should be one of: tier1, tier2, tier3",
                    "enum",
                ));
            }
            text.to_string()
        }
    };
    let owner_email = opt_string(&body, "owner_email", Some(255))?;
    let repo_url = optional_http_url(&body, "repo_url", 2048)?;
    let description = opt_string(&body, "description", Some(500))?;

    let mut tx = begin(pool).await?;
    let result = insert_service_in_tx(
        &mut tx,
        pool,
        membership.membership.org_id,
        actor_id(&membership.principal),
        &name,
        &slug,
        &tier,
        owner_email.as_deref(),
        repo_url.as_deref(),
        description.as_deref(),
        &[],
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await;
    let read = match result {
        Ok(read) => read,
        Err(err) => {
            drop(tx);
            return Err(err);
        }
    };
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(read)))
}

#[utoipa::path(
    get,
    path = "/api/v1/services/{service_id}",
    operation_id = "get_service",
    params(
        ("service_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get service", body = ServiceRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_service(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(service_id): Path<i32>,
) -> Result<Json<ServiceRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_service(pool, membership.membership.org_id, service_id).await?;
    Ok(Json(service_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/services/{service_id}",
    operation_id = "update_service",
    params(
        ("service_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update service request"),
    responses(
        (status = 200, description = "Update service", body = ServiceRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_service(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(service_id): Path<i32>,
    body: Bytes,
) -> Result<Json<ServiceRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    as_object(&body)?;
    for field in ["name", "slug", "tier"] {
        if field_present(&body, field) && body[field].is_null() {
            return Err(ApiError::unprocessable(format!("{field} cannot be null")));
        }
    }
    let name = if field_present(&body, "name") {
        Some(req_string_len(&body, "name", 1, 120)?)
    } else {
        None
    };
    let slug = if field_present(&body, "slug") {
        let text = as_object(&body)?["slug"].as_str().ok_or_else(|| {
            validation_error(loc("slug"), "Input should be a valid string", "string_type")
        })?;
        if text.chars().count() > 120 {
            return Err(validation_error(
                loc("slug"),
                "String should have at most 120 characters",
                "string_too_long",
            ));
        }
        if !valid_slug(text) {
            return Err(validation_error(
                loc("slug"),
                "String should match pattern ^[a-z0-9]+(?:-[a-z0-9]+)*$",
                "pattern",
            ));
        }
        Some(text.to_string())
    } else {
        None
    };
    let tier = if field_present(&body, "tier") {
        let text = as_object(&body)?["tier"].as_str().ok_or_else(|| {
            validation_error(loc("tier"), "Input should be a valid string", "string_type")
        })?;
        if !SERVICE_TIERS.contains(&text) {
            return Err(validation_error(
                loc("tier"),
                "Input should be one of: tier1, tier2, tier3",
                "enum",
            ));
        }
        Some(text.to_string())
    } else {
        None
    };
    let owner_email = if field_present(&body, "owner_email") {
        Some(opt_string(&body, "owner_email", Some(255))?)
    } else {
        None
    };
    let repo_url = if field_present(&body, "repo_url") {
        Some(optional_http_url(&body, "repo_url", 2048)?)
    } else {
        None
    };
    let description = if field_present(&body, "description") {
        Some(opt_string(&body, "description", Some(500))?)
    } else {
        None
    };

    let mut tx = begin(pool).await?;
    let result = update_service_in_tx(
        &mut tx,
        pool,
        membership.membership.org_id,
        actor_id(&membership.principal),
        service_id,
        name.as_deref(),
        slug.as_deref(),
        tier.as_deref(),
        owner_email.as_ref().map(|v| v.as_deref()),
        repo_url.as_ref().map(|v| v.as_deref()),
        description.as_ref().map(|v| v.as_deref()),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await;
    let read = match result {
        Ok(read) => read,
        Err(err) => {
            drop(tx);
            return Err(err);
        }
    };
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(read))
}

#[utoipa::path(
    delete,
    path = "/api/v1/services/{service_id}",
    operation_id = "delete_service",
    params(
        ("service_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete service"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_service(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(service_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = get_org_service(&mut *tx, membership.membership.org_id, service_id).await?;
    sqlx::query("DELETE FROM service_monitors WHERE service_id = $1")
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    sqlx::query(
        "DELETE FROM service_dependencies WHERE org_id = $1 \
         AND (service_id = $2 OR depends_on_service_id = $2)",
    )
    .bind(membership.membership.org_id)
    .bind(row.id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    sqlx::query("DELETE FROM services WHERE id = $1")
        .bind(row.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "service.delete",
        "service",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"name": row.name})),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    get,
    path = "/api/v1/services/graph",
    operation_id = "get_service_graph",
    responses(
        (status = 200, description = "Get service graph", body = ServiceGraphResponse),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_service_graph(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<ServiceGraphResponse>, ApiError> {
    let pool = state.require_pool()?;
    let services = sqlx::query_as::<_, ServiceRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {SERVICE_COLUMNS} FROM services WHERE org_id = $1 \
         ORDER BY tier, name, id"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let edges = sqlx::query_as::<_, EdgeRow>(
        "SELECT id, service_id, depends_on_service_id, relationship_type \
         FROM service_dependencies WHERE org_id = $1 ORDER BY id",
    )
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;

    let monitors_by_service = if services.is_empty() {
        BTreeMap::new()
    } else {
        let links: Vec<(i32, i32)> = sqlx::query_as(
            "SELECT service_id, monitor_id FROM service_monitors WHERE service_id = ANY($1)",
        )
        .bind(services.iter().map(|s| s.id).collect::<Vec<_>>())
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        let monitors: HashMap<i32, MonitorRow> = if links.is_empty() {
            HashMap::new()
        } else {
            sqlx::query_as::<_, MonitorRow>(sqlx::AssertSqlSafe(format!(
                "SELECT {MONITOR_COLUMNS} FROM monitors WHERE id = ANY($1)"
            )))
            .bind(links.iter().map(|(_, m)| *m).collect::<Vec<_>>())
            .fetch_all(pool)
            .await
            .map_err(|_| ApiError::Internal)?
            .into_iter()
            .map(|m| (m.id, m))
            .collect()
        };
        let mut by_service: BTreeMap<i32, Vec<MonitorRow>> =
            BTreeMap::from_iter(services.iter().map(|s| (s.id, Vec::new())));
        for (service_id, monitor_id) in links {
            if let Some(monitor) = monitors.get(&monitor_id) {
                by_service
                    .entry(service_id)
                    .or_default()
                    .push(monitor.clone());
            }
        }
        for list in by_service.values_mut() {
            list.sort_by_key(|m| m.id);
        }
        by_service
    };

    let mut dependencies: HashMap<i32, Vec<i32>> = HashMap::new();
    let mut dependents: HashMap<i32, Vec<i32>> = HashMap::new();
    for edge in &edges {
        dependencies
            .entry(edge.service_id)
            .or_default()
            .push(edge.depends_on_service_id);
        dependents
            .entry(edge.depends_on_service_id)
            .or_default()
            .push(edge.service_id);
    }
    let unhealthy: HashSet<i32> = services
        .iter()
        .filter(|s| {
            matches!(
                aggregate_health(
                    monitors_by_service
                        .get(&s.id)
                        .map_or(&[][..], Vec::as_slice)
                ),
                "down" | "degraded"
            )
        })
        .map(|s| s.id)
        .collect();
    let mut impacted: HashMap<i32, Vec<i32>> = HashMap::new();
    for uid in &unhealthy {
        let mut seen: HashSet<i32> = HashSet::new();
        let mut frontier = vec![*uid];
        while let Some(current) = frontier.pop() {
            for dependent in dependents.get(&current).into_iter().flatten() {
                if seen.insert(*dependent) {
                    frontier.push(*dependent);
                }
            }
        }
        let mut list: Vec<i32> = seen.into_iter().collect();
        list.sort_unstable();
        impacted.insert(*uid, list);
    }
    let nodes = services
        .iter()
        .map(|s| ServiceGraphNode {
            id: s.id,
            name: s.name.clone(),
            slug: s.slug.clone(),
            tier: s.tier.clone(),
            health: ServiceHealth {
                status: aggregate_health(
                    monitors_by_service
                        .get(&s.id)
                        .map_or(&[][..], Vec::as_slice),
                )
                .to_string(),
                monitors: monitors_by_service
                    .get(&s.id)
                    .map_or(&[][..], Vec::as_slice)
                    .iter()
                    .map(monitor_read)
                    .collect(),
            },
            dependencies: dependencies.get(&s.id).cloned().unwrap_or_default(),
            dependents: dependents.get(&s.id).cloned().unwrap_or_default(),
            impacted_services: impacted.get(&s.id).cloned().unwrap_or_default(),
        })
        .collect();
    Ok(Json(ServiceGraphResponse {
        nodes,
        edges: edges
            .iter()
            .map(|e| ServiceGraphEdge {
                id: e.id,
                service_id: e.service_id,
                depends_on_service_id: e.depends_on_service_id,
                relationship_type: e.relationship_type.clone(),
            })
            .collect(),
    }))
}

#[utoipa::path(
    post,
    path = "/api/v1/services/{service_id}/monitors/{monitor_id}",
    operation_id = "link_monitor",
    params(
        ("service_id" = i32, Path),
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 201, description = "Link monitor", body = ServiceMonitorRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn link_monitor(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path((service_id, monitor_id)): Path<(i32, i32)>,
) -> Result<(StatusCode, Json<ServiceMonitorRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let service = get_org_service(pool, membership.membership.org_id, service_id).await?;
    let monitor = get_org_monitor(pool, membership.membership.org_id, monitor_id).await?;
    let existing: Option<i32> = sqlx::query_scalar(
        "SELECT id FROM service_monitors WHERE service_id = $1 AND monitor_id = $2",
    )
    .bind(service.id)
    .bind(monitor.id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if existing.is_some() {
        return Err(ApiError::conflict("Monitor already linked to this service"));
    }
    let mut tx = begin(pool).await?;
    let inserted =
        sqlx::query("INSERT INTO service_monitors (service_id, monitor_id) VALUES ($1, $2)")
            .bind(service.id)
            .bind(monitor.id)
            .execute(&mut *tx)
            .await;
    if let Err(err) = inserted {
        drop(tx);
        if is_unique_violation(&err) {
            let winner: Option<i32> = sqlx::query_scalar(
                "SELECT id FROM service_monitors WHERE service_id = $1 AND monitor_id = $2",
            )
            .bind(service.id)
            .bind(monitor.id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
            if winner.is_some() {
                return Err(ApiError::conflict("Monitor already linked to this service"));
            }
        }
        return Err(ApiError::Internal);
    }
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "service.monitor.link",
        "service",
        Some(&service.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"monitor_id": monitor.id, "monitor": monitor.name})),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(monitor_read(&monitor))))
}

#[utoipa::path(
    delete,
    path = "/api/v1/services/{service_id}/monitors/{monitor_id}",
    operation_id = "unlink_monitor",
    params(
        ("service_id" = i32, Path),
        ("monitor_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Unlink monitor"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn unlink_monitor(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path((service_id, monitor_id)): Path<(i32, i32)>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let service = get_org_service(pool, membership.membership.org_id, service_id).await?;
    let mut tx = begin(pool).await?;
    let deleted =
        sqlx::query("DELETE FROM service_monitors WHERE service_id = $1 AND monitor_id = $2")
            .bind(service.id)
            .bind(monitor_id)
            .execute(&mut *tx)
            .await
            .map_err(|_| ApiError::Internal)?;
    if deleted.rows_affected() == 0 {
        drop(tx);
        return Err(ApiError::not_found("Monitor is not linked to this service"));
    }
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "service.monitor.unlink",
        "service",
        Some(&service.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({"monitor_id": monitor_id})),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    post,
    path = "/api/v1/services/{service_id}/dependencies",
    operation_id = "create_dependency",
    params(
        ("service_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Create dependency request"),
    responses(
        (status = 201, description = "Create dependency", body = ServiceDependencyRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_dependency(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(service_id): Path<i32>,
    body: Bytes,
) -> Result<(StatusCode, Json<ServiceDependencyRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    as_object(&body)?;
    let depends_on_service_id = match as_object(&body)?.get("depends_on_service_id") {
        None => {
            return Err(validation_error(
                loc("depends_on_service_id"),
                "Field required",
                "missing",
            ))
        }
        Some(value) => as_integer(value, "depends_on_service_id")? as i32,
    };
    let relationship_type = match as_object(&body)?.get("relationship_type") {
        None | Some(Value::Null) => "hard".to_string(),
        Some(value) => {
            let text = value.as_str().ok_or_else(|| {
                validation_error(
                    loc("relationship_type"),
                    "Input should be a valid string",
                    "string_type",
                )
            })?;
            if !["hard", "soft"].contains(&text) {
                return Err(validation_error(
                    loc("relationship_type"),
                    "Input should be one of: hard, soft",
                    "enum",
                ));
            }
            text.to_string()
        }
    };

    let service = get_org_service(pool, membership.membership.org_id, service_id).await?;
    if depends_on_service_id == service.id {
        return Err(ApiError::unprocessable("A service cannot depend on itself"));
    }
    let target = get_org_service(pool, membership.membership.org_id, depends_on_service_id).await?;

    let mut tx = begin(pool).await?;
    // Serialize concurrent opposite-edge creates by locking both endpoint
    // rows in id order (#153).
    let mut ids = [service.id, target.id];
    ids.sort_unstable();
    sqlx::query("SELECT id FROM services WHERE id = ANY($1) ORDER BY id FOR UPDATE")
        .bind(ids.to_vec())
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    let existing: Option<i32> = sqlx::query_scalar(
        "SELECT id FROM service_dependencies \
         WHERE service_id = $1 AND depends_on_service_id = $2",
    )
    .bind(service.id)
    .bind(target.id)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    if existing.is_some() {
        drop(tx);
        return Err(ApiError::conflict("Dependency already exists"));
    }
    if reaches_via_dependencies(&mut tx, membership.membership.org_id, target.id, service.id)
        .await?
    {
        drop(tx);
        return Err(ApiError::unprocessable(
            "This dependency would create a cycle",
        ));
    }
    let inserted = sqlx::query_scalar::<_, i32>(
        "INSERT INTO service_dependencies \
         (org_id, service_id, depends_on_service_id, relationship_type) \
         VALUES ($1, $2, $3, $4) RETURNING id",
    )
    .bind(membership.membership.org_id)
    .bind(service.id)
    .bind(target.id)
    .bind(&relationship_type)
    .fetch_one(&mut *tx)
    .await;
    let edge_id = match inserted {
        Ok(id) => id,
        Err(err) if is_unique_violation(&err) => {
            drop(tx);
            let winner: Option<i32> = sqlx::query_scalar(
                "SELECT id FROM service_dependencies \
                 WHERE service_id = $1 AND depends_on_service_id = $2",
            )
            .bind(service.id)
            .bind(target.id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
            if winner.is_some() {
                return Err(ApiError::conflict("Dependency already exists"));
            }
            return Err(ApiError::Internal);
        }
        Err(_) => return Err(ApiError::Internal),
    };
    // Post-insert cycle re-check (#153 safety net): catches a competitor's
    // opposite edge that committed after the first walk.
    if reaches_via_dependencies(&mut tx, membership.membership.org_id, target.id, service.id)
        .await?
    {
        drop(tx);
        return Err(ApiError::unprocessable(
            "This dependency would create a cycle",
        ));
    }
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "service.dependency.create",
        "service",
        Some(&service.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "dependency_id": edge_id,
            "service": service.name,
            "depends_on": target.name,
            "relationship_type": relationship_type,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((
        StatusCode::CREATED,
        Json(ServiceDependencyRead {
            id: edge_id,
            service_id: service.id,
            service_name: service.name.clone(),
            depends_on_service_id: target.id,
            depends_on_name: target.name.clone(),
            relationship_type,
        }),
    ))
}

#[utoipa::path(
    delete,
    path = "/api/v1/services/{service_id}/dependencies/{dep_id}",
    operation_id = "delete_dependency",
    params(
        ("service_id" = i32, Path),
        ("dep_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete dependency"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_dependency(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path((service_id, dep_id)): Path<(i32, i32)>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let service = get_org_service(pool, membership.membership.org_id, service_id).await?;
    let mut tx = begin(pool).await?;
    let edge = sqlx::query_as::<_, EdgeRow>(
        "SELECT id, service_id, depends_on_service_id, relationship_type \
         FROM service_dependencies WHERE id = $1",
    )
    .bind(dep_id)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(edge) = edge.filter(|edge| edge.service_id == service.id) else {
        drop(tx);
        return Err(ApiError::not_found("Dependency not found"));
    };
    sqlx::query("DELETE FROM service_dependencies WHERE id = $1")
        .bind(edge.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.membership.org_id,
        "service.dependency.delete",
        "service",
        Some(&service.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "dependency_id": edge.id,
            "service_id": edge.service_id,
            "depends_on_service_id": edge.depends_on_service_id,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}
