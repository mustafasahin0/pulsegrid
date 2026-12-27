//! Port of `backend/app/api/v1/dashboards.py` — org-scoped custom
//! dashboard CRUD, live widget computation, and the unauthenticated
//! public share view.
//!
//! `share_token` is the sole credential for the public view, so the
//! member-facing reads mask it for everyone but a *human* writer role
//! (`can_reveal_credentials`); create echoes the freshly minted token
//! (capture moment), patch re-echoes only to human writers (issue #92).

use std::collections::HashMap;
use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    extract::{ConnectInfo, Path, State},
    http::HeaderMap,
    response::IntoResponse,
    Json,
};
use chrono::{DateTime, Duration, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Map, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::slos::compute_slo_metrics;
use crate::api::validation::{
    as_object, field_present, opt_bool, opt_string_len, parse_json_body, req_string_len,
    validation_error,
};
use crate::core::redact::{can_reveal_credentials, REDACTED_VALUE};
use crate::core::round_py;
use crate::core::security::new_token_urlsafe32;
use crate::error::ApiError;
use crate::state::AppState;

const MAX_DASHBOARD_WIDGETS: usize = 24;
const MAX_INCIDENT_ROWS: i64 = 20;

const WIDGET_TYPES: [&str; 4] = [
    "uptime_summary",
    "open_incidents",
    "slo_summary",
    "monitor_group_status",
];

const DEFAULT_TITLES: [(&str, &str); 4] = [
    ("uptime_summary", "Uptime summary"),
    ("open_incidents", "Open incidents"),
    ("slo_summary", "SLO summary"),
    ("monitor_group_status", "Monitor groups"),
];

#[derive(Debug, Clone, Deserialize)]
struct DashboardWidget {
    #[serde(rename = "type")]
    widget_type: String,
    #[serde(default)]
    title: Option<String>,
    #[serde(default)]
    monitor_id: Option<i32>,
    #[serde(default)]
    group_id: Option<i32>,
}

impl DashboardWidget {
    /// `model_dump(exclude_none=True)` shape: only set fields, in
    /// schema field order.
    fn to_value(&self) -> Value {
        let mut obj = Map::new();
        obj.insert("type".to_string(), json!(self.widget_type));
        if let Some(title) = &self.title {
            obj.insert("title".to_string(), json!(title));
        }
        if let Some(monitor_id) = self.monitor_id {
            obj.insert("monitor_id".to_string(), json!(monitor_id));
        }
        if let Some(group_id) = self.group_id {
            obj.insert("group_id".to_string(), json!(group_id));
        }
        Value::Object(obj)
    }
}

#[derive(Debug, FromRow)]
struct DashboardRow {
    id: i32,
    org_id: i32,
    name: String,
    description: Option<String>,
    widgets_json: String,
    is_public: bool,
    share_token: String,
    created_by_id: Option<i32>,
    created_at: DateTime<Utc>,
    updated_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct CustomDashboardRead {
    id: i32,
    org_id: i32,
    name: String,
    #[schema(nullable)]
    description: Option<String>,
    widgets: Vec<DashboardWidgetRead>,
    is_public: bool,
    share_token: String,
    #[schema(nullable)]
    created_by_id: Option<i32>,
    created_at: DateTime<Utc>,
    updated_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct DashboardWidgetRead {
    #[serde(rename = "type")]
    widget_type: String,
    #[schema(nullable)]
    title: Option<String>,
    #[schema(nullable)]
    monitor_id: Option<i32>,
    #[schema(nullable)]
    group_id: Option<i32>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct WidgetData {
    #[serde(rename = "type")]
    widget_type: String,
    title: String,
    data: Value,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct DashboardDataResponse {
    dashboard_id: i32,
    generated_at: DateTime<Utc>,
    widgets: Vec<WidgetData>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct PublicDashboardResponse {
    id: i32,
    name: String,
    #[schema(nullable)]
    description: Option<String>,
    org_name: String,
    generated_at: DateTime<Utc>,
    widgets: Vec<WidgetData>,
}

fn parse_stored_widgets(raw: &str) -> Vec<DashboardWidget> {
    let Ok(Value::Array(items)) = serde_json::from_str::<Value>(raw) else {
        return Vec::new();
    };
    items
        .iter()
        .filter_map(|item| serde_json::from_value::<DashboardWidget>(item.clone()).ok())
        .collect()
}

fn to_read(row: &DashboardRow, reveal_secrets: bool) -> CustomDashboardRead {
    CustomDashboardRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        description: row.description.clone(),
        widgets: parse_stored_widgets(&row.widgets_json)
            .iter()
            .map(|w| DashboardWidgetRead {
                widget_type: w.widget_type.clone(),
                title: w.title.clone(),
                monitor_id: w.monitor_id,
                group_id: w.group_id,
            })
            .collect(),
        is_public: row.is_public,
        share_token: if reveal_secrets {
            row.share_token.clone()
        } else {
            REDACTED_VALUE.to_string()
        },
        created_by_id: row.created_by_id,
        created_at: row.created_at,
        updated_at: row.updated_at,
    }
}

fn widget_loc(index: usize, field: &str) -> Vec<Value> {
    vec![json!("body"), json!("widgets"), json!(index), json!(field)]
}

fn parse_opt_int_field(
    obj: &Map<String, Value>,
    field: &str,
    index: usize,
) -> Result<Option<i32>, ApiError> {
    let Some(value) = obj.get(field) else {
        return Ok(None);
    };
    if value.is_null() {
        return Ok(None);
    }
    let parsed = crate::api::validation::as_integer(value, field).map_err(|_| {
        validation_error(
            widget_loc(index, field),
            "Input should be a valid integer",
            "int_parsing",
        )
    })?;
    i32::try_from(parsed).map(Some).map_err(|_| {
        validation_error(
            widget_loc(index, field),
            "Input should be a valid integer",
            "int_parsing",
        )
    })
}

fn parse_widget(value: &Value, index: usize) -> Result<DashboardWidget, ApiError> {
    let Some(obj) = value.as_object() else {
        return Err(validation_error(
            vec![json!("body"), json!("widgets"), json!(index)],
            "Input should be a valid dictionary",
            "dict_type",
        ));
    };
    let Some(raw_type) = obj.get("type") else {
        return Err(validation_error(
            widget_loc(index, "type"),
            "Field required",
            "missing",
        ));
    };
    let Some(widget_type) = raw_type.as_str() else {
        return Err(validation_error(
            widget_loc(index, "type"),
            "Input should be a valid string",
            "string_type",
        ));
    };
    if !WIDGET_TYPES.contains(&widget_type) {
        return Err(validation_error(
            widget_loc(index, "type"),
            &format!("Input should be one of: {}", WIDGET_TYPES.join(", ")),
            "enum",
        ));
    }
    let title = match obj.get("title") {
        None | Some(Value::Null) => None,
        Some(Value::String(text)) => {
            if text.chars().count() > 120 {
                return Err(validation_error(
                    widget_loc(index, "title"),
                    "String should have at most 120 characters",
                    "string_too_long",
                ));
            }
            Some(text.clone())
        }
        Some(_) => {
            return Err(validation_error(
                widget_loc(index, "title"),
                "Input should be a valid string",
                "string_type",
            ))
        }
    };
    Ok(DashboardWidget {
        widget_type: widget_type.to_string(),
        title,
        monitor_id: parse_opt_int_field(obj, "monitor_id", index)?,
        group_id: parse_opt_int_field(obj, "group_id", index)?,
    })
}

fn parse_widgets_body(body: &Value) -> Result<Vec<DashboardWidget>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get("widgets") else {
        return Ok(Vec::new());
    };
    if value.is_null() {
        return Err(validation_error(
            vec![json!("body"), json!("widgets")],
            "Input should be a valid list",
            "list_type",
        ));
    }
    let Some(items) = value.as_array() else {
        return Err(validation_error(
            vec![json!("body"), json!("widgets")],
            "Input should be a valid list",
            "list_type",
        ));
    };
    if items.len() > MAX_DASHBOARD_WIDGETS {
        return Err(validation_error(
            vec![json!("body"), json!("widgets")],
            &format!("List should have at most {MAX_DASHBOARD_WIDGETS} items"),
            "too_long",
        ));
    }
    items
        .iter()
        .enumerate()
        .map(|(index, item)| parse_widget(item, index))
        .collect()
}

fn widgets_to_json(widgets: &[DashboardWidget]) -> String {
    serde_json::to_string(
        &widgets
            .iter()
            .map(DashboardWidget::to_value)
            .collect::<Vec<_>>(),
    )
    .unwrap_or_else(|_| "[]".to_string())
}

async fn get_org_dashboard(
    pool: &sqlx::PgPool,
    org_id: i32,
    dashboard_id: i32,
) -> Result<DashboardRow, ApiError> {
    sqlx::query_as::<_, DashboardRow>(
        "SELECT id, org_id, name, description, widgets_json, is_public, share_token, \
         created_by_id, created_at, updated_at FROM custom_dashboards \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(dashboard_id)
    .bind(org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Dashboard not found"))
}

async fn get_org_dashboard_tx(
    tx: &mut sqlx::PgConnection,
    org_id: i32,
    dashboard_id: i32,
) -> Result<DashboardRow, ApiError> {
    sqlx::query_as::<_, DashboardRow>(
        "SELECT id, org_id, name, description, widgets_json, is_public, share_token, \
         created_by_id, created_at, updated_at FROM custom_dashboards \
         WHERE id = $1 AND org_id = $2",
    )
    .bind(dashboard_id)
    .bind(org_id)
    .fetch_optional(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Dashboard not found"))
}

async fn validate_widget_scopes(
    pool: &sqlx::PgPool,
    org_id: i32,
    widgets: &[DashboardWidget],
) -> Result<(), ApiError> {
    for widget in widgets {
        if let Some(monitor_id) = widget.monitor_id {
            let found: Option<i32> =
                sqlx::query_scalar("SELECT id FROM monitors WHERE id = $1 AND org_id = $2")
                    .bind(monitor_id)
                    .bind(org_id)
                    .fetch_optional(pool)
                    .await
                    .map_err(|_| ApiError::Internal)?;
            if found.is_none() {
                return Err(ApiError::not_found("Monitor not found"));
            }
        }
        if let Some(group_id) = widget.group_id {
            let found: Option<i32> =
                sqlx::query_scalar("SELECT id FROM monitor_groups WHERE id = $1 AND org_id = $2")
                    .bind(group_id)
                    .bind(org_id)
                    .fetch_optional(pool)
                    .await
                    .map_err(|_| ApiError::Internal)?;
            if found.is_none() {
                return Err(ApiError::not_found("Group not found"));
            }
        }
    }
    Ok(())
}

async fn validate_widget_scopes_tx(
    tx: &mut sqlx::PgConnection,
    org_id: i32,
    widgets: &[DashboardWidget],
) -> Result<(), ApiError> {
    for widget in widgets {
        if let Some(monitor_id) = widget.monitor_id {
            let found: Option<i32> =
                sqlx::query_scalar("SELECT id FROM monitors WHERE id = $1 AND org_id = $2")
                    .bind(monitor_id)
                    .bind(org_id)
                    .fetch_optional(&mut *tx)
                    .await
                    .map_err(|_| ApiError::Internal)?;
            if found.is_none() {
                return Err(ApiError::not_found("Monitor not found"));
            }
        }
        if let Some(group_id) = widget.group_id {
            let found: Option<i32> =
                sqlx::query_scalar("SELECT id FROM monitor_groups WHERE id = $1 AND org_id = $2")
                    .bind(group_id)
                    .bind(org_id)
                    .fetch_optional(&mut *tx)
                    .await
                    .map_err(|_| ApiError::Internal)?;
            if found.is_none() {
                return Err(ApiError::not_found("Group not found"));
            }
        }
    }
    Ok(())
}

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

fn reveal_for(
    membership: &crate::api::deps::MembershipInfo,
    principal: &crate::api::deps::Principal,
) -> bool {
    can_reveal_credentials(Some(&membership.role), principal.is_api_key())
}

#[utoipa::path(
    get,
    path = "/api/v1/dashboards",
    operation_id = "list_dashboards",
    responses(
        (status = 200, description = "Org dashboards", body = Vec<CustomDashboardRead>),
    ),
)]
pub async fn list_dashboards(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<Vec<CustomDashboardRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, DashboardRow>(
        "SELECT id, org_id, name, description, widgets_json, is_public, share_token, \
         created_by_id, created_at, updated_at FROM custom_dashboards \
         WHERE org_id = $1 ORDER BY created_at DESC, id DESC",
    )
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let reveal = reveal_for(&membership, &principal);
    Ok(Json(rows.iter().map(|r| to_read(r, reveal)).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/dashboards",
    operation_id = "create_dashboard",
    request_body(content = serde_json::Value, description = "CustomDashboardCreateRequest"),
    responses(
        (status = 201, description = "Created dashboard", body = CustomDashboardRead),
    ),
)]
pub async fn create_dashboard(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<(axum::http::StatusCode, Json<CustomDashboardRead>), ApiError> {
    require_writer(&CurrentMembership {
        principal: principal.clone(),
        membership: membership.clone(),
    })
    .await?;
    let body = parse_json_body(&body)?;
    let name = req_string_len(&body, "name", 1, 120)?;
    let description = opt_string_len(&body, "description", None, Some(500))?;
    let widgets = parse_widgets_body(&body)?;
    let pool = state.require_pool()?;
    validate_widget_scopes(pool, membership.org_id, &widgets).await?;
    let share_token = new_token_urlsafe32();
    let widgets_json = widgets_to_json(&widgets);
    let mut tx = begin(pool).await?;
    let row = sqlx::query_as::<_, DashboardRow>(
        "INSERT INTO custom_dashboards \
         (org_id, name, description, widgets_json, is_public, share_token, created_by_id) \
         VALUES ($1, $2, $3, $4, FALSE, $5, $6) RETURNING \
         id, org_id, name, description, widgets_json, is_public, share_token, \
         created_by_id, created_at, updated_at",
    )
    .bind(membership.org_id)
    .bind(&name)
    .bind(&description)
    .bind(&widgets_json)
    .bind(&share_token)
    .bind(actor_id(&principal))
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "dashboard.create",
        "dashboard",
        Some(&row.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "name": row.name, "widgets": widgets.len() })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((axum::http::StatusCode::CREATED, Json(to_read(&row, true))))
}

#[utoipa::path(
    get,
    path = "/api/v1/dashboards/{dashboard_id}",
    operation_id = "get_dashboard",
    params(("dashboard_id" = i32, Path, description = "Dashboard id")),
    responses(
        (status = 200, description = "Dashboard", body = CustomDashboardRead),
    ),
)]
pub async fn get_dashboard(
    State(state): State<Arc<AppState>>,
    Path(dashboard_id): Path<i32>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<CustomDashboardRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_dashboard(pool, membership.org_id, dashboard_id).await?;
    Ok(Json(to_read(&row, reveal_for(&membership, &principal))))
}

#[utoipa::path(
    patch,
    path = "/api/v1/dashboards/{dashboard_id}",
    operation_id = "update_dashboard",
    params(("dashboard_id" = i32, Path, description = "Dashboard id")),
    request_body(content = serde_json::Value, description = "CustomDashboardPatchRequest"),
    responses(
        (status = 200, description = "Updated dashboard", body = CustomDashboardRead),
    ),
)]
pub async fn update_dashboard(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(dashboard_id): Path<i32>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<Json<CustomDashboardRead>, ApiError> {
    require_writer(&CurrentMembership {
        principal: principal.clone(),
        membership: membership.clone(),
    })
    .await?;
    let body = parse_json_body(&body)?;
    let obj = as_object(&body)?;
    if field_present(&body, "name") && obj.get("name").is_some_and(Value::is_null) {
        return Err(ApiError::unprocessable("name cannot be null"));
    }
    if field_present(&body, "is_public") && obj.get("is_public").is_some_and(Value::is_null) {
        return Err(ApiError::unprocessable("is_public cannot be null"));
    }
    let new_name = if field_present(&body, "name") {
        Some(req_string_len(&body, "name", 1, 120)?)
    } else {
        None
    };
    let new_description = if field_present(&body, "description") {
        opt_string_len(&body, "description", None, Some(500))?
    } else {
        None
    };
    let has_description = field_present(&body, "description");
    let new_is_public = if field_present(&body, "is_public") {
        opt_bool(&body, "is_public")?
    } else {
        None
    };
    // widgets: explicit null is a no-op (dashboard keeps its widget list).
    let new_widgets = match obj.get("widgets") {
        None | Some(Value::Null) => None,
        Some(_) => Some(parse_widgets_body(&body)?),
    };
    let mut changed: Vec<&str> = Vec::new();
    if field_present(&body, "name") {
        changed.push("name");
    }
    if field_present(&body, "description") {
        changed.push("description");
    }
    if field_present(&body, "is_public") {
        changed.push("is_public");
    }
    if new_widgets.is_some() {
        changed.push("widgets");
    }
    changed.sort_unstable();
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let mut row = get_org_dashboard_tx(&mut tx, membership.org_id, dashboard_id).await?;
    if let Some(widgets) = &new_widgets {
        validate_widget_scopes_tx(&mut tx, membership.org_id, widgets).await?;
        row.widgets_json = widgets_to_json(widgets);
    }
    if let Some(name) = &new_name {
        row.name = name.clone();
    }
    if has_description {
        row.description = new_description;
    }
    if let Some(is_public) = new_is_public {
        row.is_public = is_public;
    }
    sqlx::query(
        "UPDATE custom_dashboards SET name = $1, description = $2, \
         widgets_json = $3, is_public = $4 WHERE id = $5 AND org_id = $6",
    )
    .bind(&row.name)
    .bind(&row.description)
    .bind(&row.widgets_json)
    .bind(row.is_public)
    .bind(row.id)
    .bind(membership.org_id)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "dashboard.update",
        "dashboard",
        Some(&row.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "name": row.name, "changed": changed })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    let row = get_org_dashboard(pool, membership.org_id, dashboard_id).await?;
    Ok(Json(to_read(&row, reveal_for(&membership, &principal))))
}

#[utoipa::path(
    delete,
    path = "/api/v1/dashboards/{dashboard_id}",
    operation_id = "delete_dashboard",
    params(("dashboard_id" = i32, Path, description = "Dashboard id")),
    responses((status = 204, description = "Deleted")),
)]
pub async fn delete_dashboard(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(dashboard_id): Path<i32>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&CurrentMembership {
        principal: principal.clone(),
        membership: membership.clone(),
    })
    .await?;
    let pool = state.require_pool()?;
    let mut tx = begin(pool).await?;
    let row = get_org_dashboard_tx(&mut tx, membership.org_id, dashboard_id).await?;
    sqlx::query("DELETE FROM custom_dashboards WHERE id = $1 AND org_id = $2")
        .bind(row.id)
        .bind(membership.org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "dashboard.delete",
        "dashboard",
        Some(&row.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "name": row.name })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::http::StatusCode::NO_CONTENT)
}

// --- widget computation -------------------------------------------------------

#[derive(Debug, FromRow)]
struct MonitorStatusRow {
    #[allow(dead_code)]
    id: i32,
    last_status: String,
}

#[derive(Debug, FromRow)]
struct StatusCountRow {
    status: String,
    n: i64,
    distinct_stamps: i64,
}

#[derive(Debug, FromRow)]
struct IncidentRowLite {
    id: i32,
    title: String,
    severity: String,
    status: String,
    started_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct SloRowLite {
    id: i32,
    name: String,
    monitor_id: i32,
    target_pct: f64,
    window_days: i32,
    burn_rate_threshold: f64,
}

#[derive(Debug, FromRow)]
struct MonitorInfoRow {
    id: i32,
    name: String,
    interval_seconds: i32,
}

#[derive(Debug, FromRow)]
struct GroupRow {
    id: i32,
    name: String,
    color: Option<String>,
}

#[derive(Debug, FromRow)]
struct GroupTallyRow {
    group_id: Option<i32>,
    last_status: String,
    n: i64,
}

async fn uptime_summary(
    pool: &sqlx::PgPool,
    org_id: i32,
    widget: &DashboardWidget,
) -> Result<Value, ApiError> {
    let extra: Vec<i32> = if let Some(monitor_id) = widget.monitor_id {
        vec![monitor_id]
    } else if let Some(group_id) = widget.group_id {
        vec![group_id]
    } else {
        Vec::new()
    };
    let rows = if let Some(monitor_id) = widget.monitor_id {
        sqlx::query_as::<_, MonitorStatusRow>(
            "SELECT id, last_status FROM monitors WHERE id = $1 AND org_id = $2",
        )
        .bind(monitor_id)
        .bind(org_id)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
    } else if let Some(group_id) = widget.group_id {
        sqlx::query_as::<_, MonitorStatusRow>(
            "SELECT id, last_status FROM monitors WHERE org_id = $1 AND group_id = $2",
        )
        .bind(org_id)
        .bind(group_id)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
    } else {
        sqlx::query_as::<_, MonitorStatusRow>(
            "SELECT id, last_status FROM monitors WHERE org_id = $1",
        )
        .bind(org_id)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
    };
    let mut up = 0;
    let mut down = 0;
    let mut degraded = 0;
    for row in &rows {
        match row.last_status.as_str() {
            "up" => up += 1,
            "down" => down += 1,
            "degraded" => degraded += 1,
            _ => {}
        }
    }
    let cutoff = Utc::now() - Duration::hours(24);
    // Check counts via the monitor scope: resolve scoped monitor ids first
    // when narrowed, else join against all org monitors.
    let counts: HashMap<String, i64> = if extra.is_empty() {
        sqlx::query_as::<_, (String, i64)>(
            "SELECT cr.status, COUNT(*) FROM check_results cr \
             JOIN monitors m ON m.id = cr.monitor_id \
             WHERE m.org_id = $1 AND cr.checked_at >= $2 GROUP BY cr.status",
        )
        .bind(org_id)
        .bind(cutoff)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .into_iter()
        .collect()
    } else if widget.monitor_id.is_some() {
        sqlx::query_as::<_, (String, i64)>(
            "SELECT status, COUNT(*) FROM check_results \
             WHERE monitor_id = $1 AND checked_at >= $2 GROUP BY status",
        )
        .bind(extra[0])
        .bind(cutoff)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .into_iter()
        .collect()
    } else {
        sqlx::query_as::<_, (String, i64)>(
            "SELECT cr.status, COUNT(*) FROM check_results cr \
             JOIN monitors m ON m.id = cr.monitor_id \
             WHERE m.org_id = $1 AND m.group_id = $2 AND cr.checked_at >= $3 GROUP BY cr.status",
        )
        .bind(org_id)
        .bind(extra[0])
        .bind(cutoff)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .into_iter()
        .collect()
    };
    let checks_24h: i64 = counts.values().sum();
    let good =
        counts.get("up").copied().unwrap_or(0) + counts.get("degraded").copied().unwrap_or(0);
    let scope = if widget.monitor_id.is_some() {
        "monitor"
    } else if widget.group_id.is_some() {
        "group"
    } else {
        "org"
    };
    Ok(json!({
        "scope": scope,
        "total_monitors": rows.len(),
        "up_monitors": up,
        "down_monitors": down,
        "degraded_monitors": degraded,
        "checks_24h": checks_24h,
        "uptime_pct_24h": if checks_24h > 0 {
            Some(round_py(100.0 * good as f64 / checks_24h as f64, 2))
        } else {
            None::<f64>
        },
    }))
}

async fn open_incidents(
    pool: &sqlx::PgPool,
    org_id: i32,
    widget: &DashboardWidget,
) -> Result<Value, ApiError> {
    let (filter_sql, binds): (&str, Vec<i32>) = if let Some(monitor_id) = widget.monitor_id {
        (" AND monitor_id = $2", vec![monitor_id])
    } else if let Some(group_id) = widget.group_id {
        (
            " AND monitor_id IN (SELECT id FROM monitors WHERE org_id = $1 AND group_id = $2)",
            vec![group_id],
        )
    } else {
        ("", Vec::new())
    };
    let mut count_query = sqlx::query_scalar::<_, i64>(sqlx::AssertSqlSafe(format!(
        "SELECT COUNT(*) FROM incidents WHERE org_id = $1 AND status <> 'resolved'{filter_sql}"
    )))
    .bind(org_id);
    for value in &binds {
        count_query = count_query.bind(value);
    }
    let open_count: i64 = count_query
        .fetch_one(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    let mut severity_query = sqlx::query_as::<_, (String, i64)>(sqlx::AssertSqlSafe(format!(
        "SELECT severity, COUNT(*) FROM incidents \
         WHERE org_id = $1 AND status <> 'resolved'{filter_sql} GROUP BY severity"
    )))
    .bind(org_id);
    for value in &binds {
        severity_query = severity_query.bind(value);
    }
    let severity_rows = severity_query
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    let mut by_severity = Map::new();
    for key in ["critical", "major", "minor"] {
        by_severity.insert(key.to_string(), json!(0));
    }
    for (severity, count) in severity_rows {
        by_severity.insert(severity, json!(count));
    }
    let mut rows_query = sqlx::query_as::<_, IncidentRowLite>(sqlx::AssertSqlSafe(format!(
        "SELECT id, title, severity, status, started_at FROM incidents \
         WHERE org_id = $1 AND status <> 'resolved'{filter_sql} \
         ORDER BY started_at DESC LIMIT {MAX_INCIDENT_ROWS}"
    )))
    .bind(org_id);
    for value in &binds {
        rows_query = rows_query.bind(value);
    }
    let incident_rows = rows_query
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(json!({
        "open_count": open_count,
        "by_severity": by_severity,
        "incidents": incident_rows.iter().map(|r| json!({
            "id": r.id,
            "title": r.title,
            "severity": r.severity,
            "status": r.status,
            "started_at": r.started_at,
        })).collect::<Vec<_>>(),
    }))
}

async fn slo_summary(
    pool: &sqlx::PgPool,
    org_id: i32,
    widget: &DashboardWidget,
) -> Result<Value, ApiError> {
    let (filter_sql, binds): (&str, Vec<i32>) = if let Some(monitor_id) = widget.monitor_id {
        (" AND monitor_id = $2", vec![monitor_id])
    } else if let Some(group_id) = widget.group_id {
        (
            " AND monitor_id IN (SELECT id FROM monitors WHERE org_id = $1 AND group_id = $2)",
            vec![group_id],
        )
    } else {
        ("", Vec::new())
    };
    let mut slo_query = sqlx::query_as::<_, SloRowLite>(sqlx::AssertSqlSafe(format!(
        "SELECT id, name, monitor_id, target_pct, window_days, burn_rate_threshold \
         FROM slo_targets WHERE org_id = $1{filter_sql} ORDER BY id"
    )))
    .bind(org_id);
    for value in &binds {
        slo_query = slo_query.bind(value);
    }
    let slos = slo_query
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    let mut monitor_rows: HashMap<i32, (String, i32)> = HashMap::new();
    if !slos.is_empty() {
        let monitor_ids: Vec<i32> = slos.iter().map(|s| s.monitor_id).collect();
        let infos = sqlx::query_as::<_, MonitorInfoRow>(
            "SELECT id, name, interval_seconds FROM monitors WHERE id = ANY($1)",
        )
        .bind(&monitor_ids)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        for info in infos {
            monitor_rows.insert(info.id, (info.name, info.interval_seconds));
        }
    }
    let mut tallies: HashMap<&str, i64> = HashMap::new();
    for key in ["healthy", "warning", "exhausted"] {
        tallies.insert(key, 0);
    }
    let mut slo_entries: Vec<Value> = Vec::new();
    for slo in &slos {
        let (monitor_name, interval_seconds) = monitor_rows
            .get(&slo.monitor_id)
            .map(|(name, interval)| (Some(name.clone()), *interval))
            .unwrap_or((None, 60));
        let cutoff = Utc::now() - Duration::days(slo.window_days as i64);
        let rows = sqlx::query_as::<_, StatusCountRow>(
            "SELECT status, COUNT(*) AS n, COUNT(DISTINCT checked_at) AS distinct_stamps \
             FROM check_results WHERE monitor_id = $1 AND checked_at >= $2 GROUP BY status",
        )
        .bind(slo.monitor_id)
        .bind(cutoff)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        let mut down_cycles: i64 = 0;
        let counts: Vec<(String, i64)> = rows
            .iter()
            .map(|row| {
                if row.status == "down" {
                    down_cycles = row.distinct_stamps;
                }
                (row.status.clone(), row.n)
            })
            .collect();
        let (
            current_uptime_pct,
            _total_minutes,
            _remaining_minutes,
            error_budget_remaining_pct,
            burn_rate,
            status,
        ) = compute_slo_metrics(
            slo.target_pct,
            slo.window_days,
            slo.burn_rate_threshold,
            interval_seconds,
            &counts,
            down_cycles,
        );
        *tallies.entry(status).or_insert(0) += 1;
        slo_entries.push(json!({
            "id": slo.id,
            "name": slo.name,
            "monitor_name": monitor_name,
            "target_pct": slo.target_pct,
            "current_uptime_pct": current_uptime_pct,
            "error_budget_remaining_pct": error_budget_remaining_pct,
            "burn_rate": burn_rate,
            "status": status,
        }));
    }
    Ok(json!({
        "slo_count": slos.len(),
        "healthy": tallies.get("healthy").copied().unwrap_or(0),
        "warning": tallies.get("warning").copied().unwrap_or(0),
        "exhausted": tallies.get("exhausted").copied().unwrap_or(0),
        "slos": slo_entries,
    }))
}

async fn monitor_group_status(
    pool: &sqlx::PgPool,
    org_id: i32,
    widget: &DashboardWidget,
) -> Result<Value, ApiError> {
    let mut groups = sqlx::query_as::<_, GroupRow>(
        "SELECT id, name, color FROM monitor_groups WHERE org_id = $1 ORDER BY id",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if let Some(group_id) = widget.group_id {
        groups.retain(|g| g.id == group_id);
    } else if let Some(monitor_id) = widget.monitor_id {
        let monitor_group: Option<Option<i32>> =
            sqlx::query_scalar("SELECT group_id FROM monitors WHERE id = $1 AND org_id = $2")
                .bind(monitor_id)
                .bind(org_id)
                .fetch_optional(pool)
                .await
                .map_err(|_| ApiError::Internal)?;
        match monitor_group {
            Some(Some(monitor_group_id)) => {
                groups.retain(|g| g.id == monitor_group_id);
            }
            _ => groups.clear(),
        }
    }
    let tally_rows = sqlx::query_as::<_, GroupTallyRow>(
        "SELECT group_id, last_status, COUNT(*) AS n FROM monitors WHERE org_id = $1 \
         GROUP BY group_id, last_status",
    )
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let mut tallies: HashMap<Option<i32>, (i64, i64, i64, i64)> = HashMap::new();
    for row in &tally_rows {
        let entry = tallies.entry(row.group_id).or_insert((0, 0, 0, 0));
        entry.3 += row.n;
        match row.last_status.as_str() {
            "up" => entry.0 += row.n,
            "down" => entry.1 += row.n,
            "degraded" => entry.2 += row.n,
            _ => {}
        }
    }
    let mut group_entries: Vec<Value> = Vec::new();
    for group in &groups {
        let (up, down, degraded, total) = tallies
            .get(&Some(group.id))
            .copied()
            .unwrap_or((0, 0, 0, 0));
        group_entries.push(json!({
            "id": group.id,
            "name": group.name,
            "color": group.color,
            "up": up,
            "down": down,
            "degraded": degraded,
            "total": total,
        }));
    }
    let mut result = json!({ "groups": group_entries });
    if widget.group_id.is_none() && widget.monitor_id.is_none() {
        let ungrouped = tallies.get(&None).map(|t| t.3).unwrap_or(0);
        if let Some(obj) = result.as_object_mut() {
            obj.insert("ungrouped_monitors".to_string(), json!(ungrouped));
        }
    }
    Ok(result)
}

async fn compute_widget(pool: &sqlx::PgPool, org_id: i32, spec: &Value) -> Option<WidgetData> {
    // Strict parse so malformed specs are skipped exactly like
    // Python's model_validate at compute time.
    let widget = parse_widget(spec, 0).ok()?;
    let data = match widget.widget_type.as_str() {
        "uptime_summary" => uptime_summary(pool, org_id, &widget).await.ok()?,
        "open_incidents" => open_incidents(pool, org_id, &widget).await.ok()?,
        "slo_summary" => slo_summary(pool, org_id, &widget).await.ok()?,
        _ => monitor_group_status(pool, org_id, &widget).await.ok()?,
    };
    let title = widget
        .title
        .clone()
        .or_else(|| {
            DEFAULT_TITLES
                .iter()
                .find(|(t, _)| *t == widget.widget_type)
                .map(|(_, d)| d.to_string())
        })
        .unwrap_or_default();
    Some(WidgetData {
        widget_type: widget.widget_type,
        title,
        data,
    })
}

async fn compute_widgets(pool: &sqlx::PgPool, org_id: i32, widgets_json: &str) -> Vec<WidgetData> {
    let Ok(Value::Array(specs)) = serde_json::from_str::<Value>(widgets_json) else {
        return Vec::new();
    };
    let mut out = Vec::new();
    for spec in &specs {
        if let Some(data) = compute_widget(pool, org_id, spec).await {
            out.push(data);
        }
    }
    out
}

#[utoipa::path(
    get,
    path = "/api/v1/dashboards/{dashboard_id}/data",
    operation_id = "get_dashboard_data",
    params(("dashboard_id" = i32, Path, description = "Dashboard id")),
    responses(
        (status = 200, description = "Computed widget data", body = DashboardDataResponse),
    ),
)]
pub async fn get_dashboard_data(
    State(state): State<Arc<AppState>>,
    Path(dashboard_id): Path<i32>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<DashboardDataResponse>, ApiError> {
    let pool = state.require_pool()?;
    let row = get_org_dashboard(pool, membership.org_id, dashboard_id).await?;
    let widgets = compute_widgets(pool, membership.org_id, &row.widgets_json).await;
    Ok(Json(DashboardDataResponse {
        dashboard_id: row.id,
        generated_at: Utc::now(),
        widgets,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/public/dashboards/{share_token}",
    operation_id = "get_public_dashboard",
    params(("share_token" = String, Path, description = "Public share token")),
    responses(
        (status = 200, description = "Public dashboard view", body = PublicDashboardResponse),
    ),
)]
pub async fn get_public_dashboard(
    State(state): State<Arc<AppState>>,
    Path(share_token): Path<String>,
) -> Result<Json<PublicDashboardResponse>, ApiError> {
    let pool = state.require_pool()?;
    let row = sqlx::query_as::<_, DashboardRow>(
        "SELECT id, org_id, name, description, widgets_json, is_public, share_token, \
         created_by_id, created_at, updated_at FROM custom_dashboards \
         WHERE share_token = $1 AND is_public",
    )
    .bind(&share_token)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Dashboard not found"))?;
    let org_name: String = sqlx::query_scalar("SELECT name FROM organizations WHERE id = $1")
        .bind(row.org_id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .unwrap_or_default();
    let widgets = compute_widgets(pool, row.org_id, &row.widgets_json).await;
    Ok(Json(PublicDashboardResponse {
        id: row.id,
        name: row.name,
        description: row.description,
        org_name,
        generated_at: Utc::now(),
        widgets,
    }))
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn parse_widget_rejects_unknown_type_and_bad_title() {
        assert!(parse_widget(&json!({"type": "nope"}), 0).is_err());
        assert!(parse_widget(
            &json!({"type": "uptime_summary", "title": "x".repeat(121)}),
            0
        )
        .is_err());
        let ok = parse_widget(&json!({"type": "uptime_summary", "monitor_id": 3}), 0).unwrap();
        assert_eq!(ok.monitor_id, Some(3));
        assert_eq!(ok.group_id, None);
    }

    #[test]
    fn widget_to_value_omits_unset_fields() {
        let widget = DashboardWidget {
            widget_type: "slo_summary".to_string(),
            title: None,
            monitor_id: None,
            group_id: Some(7),
        };
        assert_eq!(
            widget.to_value(),
            json!({"type": "slo_summary", "group_id": 7})
        );
    }
}
