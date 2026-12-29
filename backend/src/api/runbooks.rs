//! Runbooks & checklist execution, ported from
//! `backend/app/api/v1/runbooks.py` (V7.1). Org-scoped runbook CRUD with
//! per-org unique slugs (409 on collision), and incident-side runs:
//! attach (409 when already attached), step check-offs with
//! auto-completion, and `completed_at` stamped exactly while a run is
//! completed. `auto_attach_runbooks` starts runs for auto-attach
//! runbooks triggered by an incident's monitor — the same DB-only helper
//! `incidents.py` calls after a manual open; alert/webhook dispatch is
//! not part of it. Slug races translate through the unique constraints
//! (`uq_runbooks_org_slug`, `uq_incident_runbook_runs_pair`).
//!
//! R0/R1 deprecation (manual-surface retirement, A4): manual runbook
//! library writes (create, PATCH, DELETE on `/api/v1/runbooks`) return
//! `410 Gone` pointing at the copilot `create_runbook` intent; the
//! list/get reads, incident attach, and run check-off updates keep
//! working — attach is an incident action, not a write to the library.
//! No machine caller uses the runbook write endpoints (no Terraform
//! resource, no config-as-code import), so the 410 is plain
//! `require_writer`-gated rather than session-only. The `runbooks` and
//! `incident_runbook_runs` tables are untouched — auto-attach on
//! incident open and triage `match_runbooks` still read them — and no
//! migration ships with this change. Copilot creation goes through
//! `insert_runbook_in_tx` directly.

use std::collections::BTreeSet;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Path, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sqlx::{Acquire, FromRow, Postgres, Transaction};
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_integer, as_object, field_present, parse_json_body, validation_error,
};
use crate::error::ApiError;
use crate::state::AppState;

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

const RUNBOOK_NOT_FOUND: &str = "Runbook not found";
const INCIDENT_NOT_FOUND: &str = "Incident not found";
const MONITOR_NOT_FOUND: &str = "Monitor not found";
const RUN_NOT_FOUND: &str = "Runbook run not found";

const RUNBOOK_COLUMNS: &str = "id, org_id, name, slug, description, steps_json, \
     trigger_monitor_id, auto_attach, created_by_id, created_at, updated_at";
const RUN_COLUMNS: &str = "id, incident_id, runbook_id, completed_steps_json, status, \
     started_at, completed_at";

#[derive(Debug, Clone, FromRow)]
pub(crate) struct RunbookRow {
    pub(crate) id: i32,
    org_id: i32,
    name: String,
    slug: String,
    description: Option<String>,
    steps_json: String,
    trigger_monitor_id: Option<i32>,
    auto_attach: bool,
    created_by_id: Option<i32>,
    created_at: DateTime<Utc>,
    updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub(crate) struct RunbookStep {
    pub(crate) title: String,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub(crate) description: Option<String>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct RunbookRead {
    id: i32,
    org_id: i32,
    name: String,
    slug: String,
    description: Option<String>,
    steps: Vec<RunbookStep>,
    trigger_monitor_id: Option<i32>,
    auto_attach: bool,
    created_by_id: Option<i32>,
    created_at: DateTime<Utc>,
    updated_at: DateTime<Utc>,
}

#[derive(Debug, Clone, FromRow)]
struct RunRow {
    id: i32,
    incident_id: i32,
    runbook_id: i32,
    completed_steps_json: String,
    status: String,
    started_at: DateTime<Utc>,
    completed_at: Option<DateTime<Utc>>,
}

#[derive(Serialize, ToSchema)]
pub(crate) struct IncidentRunbookRunRead {
    id: i32,
    incident_id: i32,
    runbook_id: i32,
    runbook_name: String,
    steps: Vec<RunbookStep>,
    completed_steps: Vec<i32>,
    status: String,
    started_at: DateTime<Utc>,
    completed_at: Option<DateTime<Utc>>,
}

pub(crate) fn runbook_read(row: &RunbookRow) -> RunbookRead {
    RunbookRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        slug: row.slug.clone(),
        description: row.description.clone(),
        steps: parse_stored_steps(&row.steps_json),
        trigger_monitor_id: row.trigger_monitor_id,
        auto_attach: row.auto_attach,
        created_by_id: row.created_by_id,
        created_at: row.created_at,
        updated_at: row.updated_at,
    }
}

/// Defensive parse of stored `steps_json` (mirrors `Runbook.steps` plus
/// the router's per-spec validation): malformed JSON, non-list payloads,
/// and individually invalid specs read as empty/skipped so a run read
/// never 500s.
fn parse_stored_steps(raw: &str) -> Vec<RunbookStep> {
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
            if title.is_empty() || title.chars().count() > 200 {
                return None;
            }
            let description = match obj.get("description") {
                None | Some(Value::Null) => None,
                Some(value) => {
                    let text = value.as_str()?;
                    if text.chars().count() > 1000 {
                        return None;
                    }
                    Some(text.to_string())
                }
            };
            Some(RunbookStep {
                title: title.to_string(),
                description,
            })
        })
        .collect()
}

/// Serialize steps as `model_dump(exclude_none=True)` JSON for storage.
fn steps_to_json(steps: &[RunbookStep]) -> String {
    let array: Vec<Value> = steps
        .iter()
        .map(|step| {
            let mut obj = serde_json::Map::new();
            obj.insert("title".to_string(), json!(step.title));
            if let Some(description) = &step.description {
                obj.insert("description".to_string(), json!(description));
            }
            Value::Object(obj)
        })
        .collect();
    serde_json::to_string(&array).unwrap_or_else(|_| "[]".to_string())
}

/// Deduped, sorted completed-step indices from storage (malformed JSON
/// or non-int entries read as empty, mirroring the model property).
fn parse_completed_steps(raw: &str) -> Vec<i32> {
    let Ok(parsed) = serde_json::from_str::<Value>(raw) else {
        return Vec::new();
    };
    let Some(items) = parsed.as_array() else {
        return Vec::new();
    };
    let mut set: BTreeSet<i32> = BTreeSet::new();
    for item in items {
        if let Some(n) = item.as_i64().and_then(|n| i32::try_from(n).ok()) {
            set.insert(n);
        }
    }
    set.into_iter().collect()
}

fn completed_steps_json(steps: &[i32]) -> String {
    // BTreeSet iterates in sorted order — the dedupe+sort storage rule.
    let set: BTreeSet<i32> = steps.iter().copied().collect();
    serde_json::to_string(&set).unwrap_or_else(|_| "[]".to_string())
}

/// Port of runbooks' `_slugify` (no empty fallback — the router 422s on
/// an underivable slug).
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

async fn get_org_runbook<'q, E>(
    executor: E,
    org_id: i32,
    runbook_id: i32,
) -> Result<RunbookRow, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, RunbookRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {RUNBOOK_COLUMNS} FROM runbooks WHERE id = $1 AND org_id = $2"
    )))
    .bind(runbook_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(RUNBOOK_NOT_FOUND))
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
            "SELECT id FROM runbooks WHERE org_id = $1 AND slug = $2 AND id != $3",
        )
        .bind(org_id)
        .bind(slug)
        .bind(id)
        .fetch_optional(executor)
        .await
        .map_err(|_| ApiError::Internal)?,
        None => sqlx::query_scalar("SELECT id FROM runbooks WHERE org_id = $1 AND slug = $2")
            .bind(org_id)
            .bind(slug)
            .fetch_optional(executor)
            .await
            .map_err(|_| ApiError::Internal)?,
    };
    Ok(row.is_some())
}

async fn ensure_org_incident<'q, E>(
    executor: E,
    org_id: i32,
    incident_id: i32,
) -> Result<i32, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    let found: Option<i32> =
        sqlx::query_scalar("SELECT id FROM incidents WHERE id = $1 AND org_id = $2")
            .bind(incident_id)
            .bind(org_id)
            .fetch_optional(executor)
            .await
            .map_err(|_| ApiError::Internal)?;
    found.ok_or_else(|| ApiError::not_found(INCIDENT_NOT_FOUND))
}

async fn validate_trigger_monitor<'q, E>(
    executor: E,
    org_id: i32,
    monitor_id: Option<i32>,
) -> Result<(), ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    let Some(monitor_id) = monitor_id else {
        return Ok(());
    };
    let found: Option<i32> =
        sqlx::query_scalar("SELECT id FROM monitors WHERE id = $1 AND org_id = $2")
            .bind(monitor_id)
            .bind(org_id)
            .fetch_optional(executor)
            .await
            .map_err(|_| ApiError::Internal)?;
    found
        .map(|_| ())
        .ok_or_else(|| ApiError::not_found(MONITOR_NOT_FOUND))
}

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

fn run_read(run: &RunRow, runbook: Option<&RunbookRow>) -> IncidentRunbookRunRead {
    IncidentRunbookRunRead {
        id: run.id,
        incident_id: run.incident_id,
        runbook_id: run.runbook_id,
        runbook_name: runbook
            .map(|rb| rb.name.clone())
            .unwrap_or_else(|| format!("Runbook #{}", run.runbook_id)),
        steps: runbook
            .map(|rb| parse_stored_steps(&rb.steps_json))
            .unwrap_or_default(),
        completed_steps: parse_completed_steps(&run.completed_steps_json),
        status: run.status.clone(),
        started_at: run.started_at,
        completed_at: run.completed_at,
    }
}

/// Port of `auto_attach_runbooks`: start runs for every auto-attach
/// runbook whose `trigger_monitor_id` matches the incident's monitor.
/// Incidents without a monitor (heartbeat incidents) never match.
/// Runs on the caller's transaction; `ON CONFLICT DO NOTHING` mirrors
/// the SAVEPOINT-per-candidate race handling (#170) — a concurrent
/// attach that already won is skipped, never a 500. Returns the number
/// of runs started.
pub(crate) async fn auto_attach_runbooks(
    tx: &mut Transaction<'_, Postgres>,
    org_id: i32,
    incident_id: i32,
    monitor_id: Option<i32>,
) -> Result<i32, ApiError> {
    let Some(monitor_id) = monitor_id else {
        return Ok(0);
    };
    // SAVEPOINT guard (mirroring Python's per-candidate savepoints):
    // callers ignore this result, but a PostgreSQL error on the outer
    // transaction would poison it and sink the caller's commit even
    // though the incident already committed. Work on a nested
    // transaction so a failure rolls back only the savepoint.
    let mut nested = tx.begin().await.map_err(|_| ApiError::Internal)?;
    let attached = async {
        let runbook_ids: Vec<i32> = sqlx::query_scalar(
            "SELECT id FROM runbooks WHERE org_id = $1 AND trigger_monitor_id = $2 \
             AND auto_attach",
        )
        .bind(org_id)
        .bind(monitor_id)
        .fetch_all(&mut *nested)
        .await
        .map_err(|_| ApiError::Internal)?;
        let mut started = 0;
        for runbook_id in runbook_ids {
            let result = sqlx::query(
                "INSERT INTO incident_runbook_runs (incident_id, runbook_id) \
                 VALUES ($1, $2) ON CONFLICT (incident_id, runbook_id) DO NOTHING",
            )
            .bind(incident_id)
            .bind(runbook_id)
            .execute(&mut *nested)
            .await
            .map_err(|_| ApiError::Internal)?;
            if result.rows_affected() > 0 {
                started += 1;
            }
        }
        Ok(started)
    }
    .await;
    match attached {
        Ok(started) => {
            nested.commit().await.map_err(|_| ApiError::Internal)?;
            Ok(started)
        }
        Err(err) => {
            // Roll back only the savepoint so the caller's transaction
            // stays committable; callers ignore the returned error.
            let _ = nested.rollback().await;
            Err(err)
        }
    }
}

/// R0/R1 deprecation (manual-surface retirement, A4): manual runbook
/// library writes are read-only. Creation, editing and deletion return
/// `410 Gone` pointing at the copilot `create_runbook` intent; existing
/// runbooks stay readable, attachable, and runnable until the API is
/// removed. Id-scoped writes resolve the org-owned runbook first, so a
/// cross-tenant write still gets 404 rather than leaking existence via
/// a 410 ordering difference.
pub(crate) fn runbooks_deprecated() -> ApiError {
    ApiError::gone(
        "Runbooks are deprecated for manual writes: create runbooks \
         through the AI copilot instead — ask it in natural language on \
         the dashboard. The runbook list and detail views, incident \
         attach, and run check-offs remain available until the API is \
         removed — no runbooks are deleted by this change.",
    )
}

#[utoipa::path(
    get,
    path = "/api/v1/runbooks",
    operation_id = "list_runbooks",
    responses(
        (status = 200, description = "List runbooks", body = Vec<RunbookRead>),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_runbooks(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<Json<Vec<RunbookRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, RunbookRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {RUNBOOK_COLUMNS} FROM runbooks WHERE org_id = $1 ORDER BY name, id"
    )))
    .bind(membership.membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(runbook_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/runbooks",
    operation_id = "create_runbook",
    request_body(content = serde_json::Value, description = "Create runbook request"),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Manual runbook creation is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_runbook(
    State(_state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    _body: Bytes,
) -> Result<Json<Value>, ApiError> {
    require_writer(&membership).await?;
    // R0/R1: refuse before any body parsing or side effects. Copilot
    // creation goes through `insert_runbook_in_tx` directly.
    Err(runbooks_deprecated())
}

/// Shared write path for runbook creation, used by the form handler
/// and the copilot `create_runbook` intent. Validates the trigger
/// monitor and slug uniqueness on the transaction, inserts, audits
/// `runbook.create`, and returns the row. Unique-violation races fall
/// back to a pool re-check so a lost slug race still surfaces as 409.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_runbook_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    name: &str,
    slug: &str,
    description: Option<&str>,
    steps: &[RunbookStep],
    trigger_monitor_id: Option<i32>,
    auto_attach: bool,
    ip: Option<&str>,
) -> Result<RunbookRow, ApiError> {
    if slug_taken(&mut **tx, org_id, slug, None).await? {
        return Err(ApiError::conflict("Slug already in use"));
    }
    validate_trigger_monitor(&mut **tx, org_id, trigger_monitor_id).await?;
    let steps_json = steps_to_json(steps);
    let inserted = sqlx::query_as::<_, RunbookRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO runbooks (org_id, name, slug, description, steps_json, \
         trigger_monitor_id, auto_attach, created_by_id) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8) RETURNING {RUNBOOK_COLUMNS}"
    )))
    .bind(org_id)
    .bind(name)
    .bind(slug)
    .bind(description)
    .bind(&steps_json)
    .bind(trigger_monitor_id)
    .bind(auto_attach)
    .bind(actor)
    .fetch_one(&mut **tx)
    .await;
    let row = match inserted {
        Ok(row) => row,
        Err(err) if is_unique_violation(&err) => {
            // Leave the aborted transaction to the caller, which
            // rolls it back; re-check on the pool so a lost slug
            // race still surfaces as 409.
            if slug_taken(pool, org_id, slug, None).await? {
                return Err(ApiError::conflict("Slug already in use"));
            }
            return Err(ApiError::Internal);
        }
        Err(_) => return Err(ApiError::Internal),
    };
    record_audit(
        &mut **tx,
        org_id,
        "runbook.create",
        "runbook",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({
            "name": row.name,
            "slug": row.slug,
            "steps": steps.len(),
            "auto_attach": row.auto_attach,
        })),
        ip,
    )
    .await?;
    Ok(row)
}

#[utoipa::path(
    get,
    path = "/api/v1/runbooks/{runbook_id}",
    operation_id = "get_runbook",
    params(
        ("runbook_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get runbook", body = RunbookRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_runbook(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(runbook_id): Path<i32>,
) -> Result<Json<RunbookRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_runbook(pool, membership.membership.org_id, runbook_id).await?;
    Ok(Json(runbook_read(&row)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/runbooks/{runbook_id}",
    operation_id = "update_runbook",
    params(
        ("runbook_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update runbook request"),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual runbook edits are deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_runbook(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(runbook_id): Path<i32>,
    _body: Bytes,
) -> Result<Json<Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned runbook first so a cross-tenant write is
    // 404, not 410; only then refuse the (deprecated) edit. No body
    // parsing, update, or audit row follows.
    let _current = get_org_runbook(pool, membership.membership.org_id, runbook_id).await?;
    Err(runbooks_deprecated())
}

#[utoipa::path(
    delete,
    path = "/api/v1/runbooks/{runbook_id}",
    operation_id = "delete_runbook",
    params(
        ("runbook_id" = i32, Path),
    ),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual runbook deletion is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_runbook(
    State(state): State<Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    Path(runbook_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned runbook first so a cross-tenant write is
    // 404, not 410; only then refuse the (deprecated) deletion. No
    // delete or audit row follows.
    let _current = get_org_runbook(pool, membership.membership.org_id, runbook_id).await?;
    Err(runbooks_deprecated())
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}/runbooks",
    operation_id = "list_incident_runbooks",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List incident runbooks", body = Vec<IncidentRunbookRunRead>),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_incident_runbooks(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Json<Vec<IncidentRunbookRunRead>>, ApiError> {
    let pool = state.require_pool()?;
    ensure_org_incident(pool, membership.membership.org_id, incident_id).await?;
    let runs = sqlx::query_as::<_, RunRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {RUN_COLUMNS} FROM incident_runbook_runs \
         WHERE incident_id = $1 ORDER BY started_at, id"
    )))
    .bind(incident_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut out = Vec::with_capacity(runs.len());
    for run in &runs {
        let runbook = get_org_runbook(pool, membership.membership.org_id, run.runbook_id)
            .await
            .ok();
        out.push(run_read(run, runbook.as_ref()));
    }
    Ok(Json(out))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/runbooks/{runbook_id}/attach",
    operation_id = "attach_incident_runbook",
    params(
        ("incident_id" = i32, Path),
        ("runbook_id" = i32, Path),
    ),
    responses(
        (status = 201, description = "Attach incident runbook", body = IncidentRunbookRunRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn attach_incident_runbook(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path((incident_id, runbook_id)): Path<(i32, i32)>,
) -> Result<(StatusCode, Json<IncidentRunbookRunRead>), ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    ensure_org_incident(pool, org_id, incident_id).await?;
    let runbook = get_org_runbook(pool, org_id, runbook_id).await?;

    let mut tx = begin(pool).await?;
    let inserted = sqlx::query_as::<_, RunRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO incident_runbook_runs (incident_id, runbook_id) \
         VALUES ($1, $2) ON CONFLICT (incident_id, runbook_id) DO NOTHING \
         RETURNING {RUN_COLUMNS}"
    )))
    .bind(incident_id)
    .bind(runbook_id)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(run) = inserted else {
        // Already attached — sequential guard or the race loser (#170).
        drop(tx);
        return Err(ApiError::conflict(
            "Runbook already attached to this incident",
        ));
    };
    record_audit(
        &mut *tx,
        org_id,
        "runbook.attach",
        "runbook_run",
        Some(&run.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "incident_id": incident_id,
            "runbook_id": runbook_id,
            "runbook": runbook.name,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, Json(run_read(&run, Some(&runbook)))))
}

#[utoipa::path(
    patch,
    path = "/api/v1/incidents/{incident_id}/runbooks/{run_id}",
    operation_id = "update_incident_runbook_run",
    params(
        ("incident_id" = i32, Path),
        ("run_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update incident runbook run request"),
    responses(
        (status = 200, description = "Update incident runbook run", body = IncidentRunbookRunRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_incident_runbook_run(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path((incident_id, run_id)): Path<(i32, i32)>,
    body: Bytes,
) -> Result<Json<IncidentRunbookRunRead>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let body = parse_json_body(&body)?;
    as_object(&body)?;
    let org_id = membership.membership.org_id;
    ensure_org_incident(pool, org_id, incident_id).await?;
    let run = sqlx::query_as::<_, RunRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {RUN_COLUMNS} FROM incident_runbook_runs WHERE id = $1 AND incident_id = $2"
    )))
    .bind(run_id)
    .bind(incident_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found(RUN_NOT_FOUND))?;
    let runbook = get_org_runbook(pool, org_id, run.runbook_id).await.ok();
    let total_steps = runbook
        .as_ref()
        .map(|rb| parse_stored_steps(&rb.steps_json).len())
        .unwrap_or(0);

    for field in ["completed_steps", "status"] {
        if field_present(&body, field) && body[field].is_null() {
            return Err(ApiError::unprocessable(format!("{field} cannot be null")));
        }
    }
    let completed_steps = if field_present(&body, "completed_steps") {
        let Some(items) = as_object(&body)?["completed_steps"].as_array() else {
            return Err(validation_error(
                loc("completed_steps"),
                "Input should be a valid list",
                "list_type",
            ));
        };
        let mut parsed = Vec::with_capacity(items.len());
        for item in items {
            let index = as_integer(item, "completed_steps")? as i32;
            if index < 0 || (index as usize) >= total_steps {
                return Err(ApiError::unprocessable(format!(
                    "completed step index {index} is out of range"
                )));
            }
            parsed.push(index);
        }
        Some(completed_steps_json(&parsed))
    } else {
        None
    };
    let status = if field_present(&body, "status") {
        let text = as_object(&body)?["status"].as_str().ok_or_else(|| {
            validation_error(
                loc("status"),
                "Input should be a valid string",
                "string_type",
            )
        })?;
        if !["in_progress", "completed", "abandoned"].contains(&text) {
            return Err(validation_error(
                loc("status"),
                "Input should be one of: in_progress, completed, abandoned",
                "enum",
            ));
        }
        Some(text.to_string())
    } else {
        None
    };

    let mut changed: Vec<&str> = Vec::new();
    if completed_steps.is_some() {
        changed.push("completed_steps");
    }
    if status.is_some() {
        changed.push("status");
    }
    let mut new_status = status.clone().unwrap_or_else(|| run.status.clone());
    if let Some(completed_json) = &completed_steps {
        let completed = parse_completed_steps(completed_json);
        // Auto-complete: every step checked off on an in-progress run.
        if runbook.is_some() && new_status == "in_progress" && total_steps > 0 {
            let all: BTreeSet<i32> = (0..total_steps).map(|i| i as i32).collect();
            let done: BTreeSet<i32> = completed.iter().copied().collect();
            if done.is_superset(&all) {
                new_status = "completed".to_string();
            }
        }
    }
    let completed_at = if new_status == "completed" {
        Some(run.completed_at.unwrap_or_else(Utc::now))
    } else {
        None
    };

    let mut tx = begin(pool).await?;
    let updated = sqlx::query_as::<_, RunRow>(sqlx::AssertSqlSafe(format!(
        "UPDATE incident_runbook_runs SET \
         completed_steps_json = COALESCE($1, completed_steps_json), \
         status = $2, completed_at = $3 \
         WHERE id = $4 RETURNING {RUN_COLUMNS}"
    )))
    .bind(completed_steps.as_deref())
    .bind(&new_status)
    .bind(completed_at)
    .bind(run.id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "runbook_run.update",
        "runbook_run",
        Some(&run.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "incident_id": incident_id,
            "runbook_id": run.runbook_id,
            "changed": changed,
            "status": new_status,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(run_read(&updated, runbook.as_ref())))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn slugify_and_validation_match_python() {
        assert_eq!(slugify("Database Outage!"), "database-outage");
        assert_eq!(slugify("!!!"), "");
        assert!(valid_slug("db-outage-2"));
        assert!(!valid_slug("-db"));
        assert!(!valid_slug("db--outage"));
        assert!(!valid_slug("DB"));
    }

    #[test]
    fn stored_steps_skip_malformed_specs() {
        let raw = r#"[{"title": "First"}, {"title": ""}, {"title": "Second", "description": null}, "junk", {"title": "Third", "description": 42}]"#;
        let steps = parse_stored_steps(raw);
        assert_eq!(steps.len(), 2);
        assert_eq!(steps[0].title, "First");
        assert_eq!(steps[1].title, "Second");
        assert!(parse_stored_steps("not json").is_empty());
        assert!(parse_stored_steps("{}").is_empty());
    }

    #[test]
    fn completed_steps_deduped_and_sorted() {
        assert_eq!(parse_completed_steps("[3,1,3,2]"), vec![1, 2, 3]);
        assert_eq!(parse_completed_steps("[]"), Vec::<i32>::new());
        assert!(parse_completed_steps("nope").is_empty());
    }
}
