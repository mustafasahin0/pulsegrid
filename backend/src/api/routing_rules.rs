//! Port of `backend/app/api/v1/routing_rules.py` (V9.3).
//!
//! Org-scoped CRUD for the routing table plus the `/simulate` route.
//! Reads are open to every org member but mask `target_config`
//! credential keys (`webhook_url`, `bot_token`) for everyone but a
//! human writer role (issue #87).
//!
//! R0/R1 deprecation (manual-surface retirement, A6): manual routing
//! rule writes (POST create, PATCH, DELETE on `/api/v1/routing-rules`)
//! return `410 Gone` pointing at the copilot `create_routing_rule` /
//! `update_routing_rule` intents (PR #495); the list/get reads and the
//! `/simulate` diagnostic keep working, and the worker delivery engine
//! that fires existing rules is untouched. No machine caller uses the
//! write endpoints (no Terraform `routing_rule` resource and no
//! config-as-code consumer), so the 410 is plain `require_writer`-
//! gated rather than session-only. The `routing_rules` table is
//! untouched — no migration ships with this change — and copilot
//! writes go through `insert_routing_rule_in_tx` /
//! `update_routing_rule_in_tx` directly.

use std::net::SocketAddr;

use axum::extract::{ConnectInfo, Path, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::IntoResponse;
use chrono::{DateTime, Utc};
use serde::Serialize;
use serde_json::{json, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{as_object, opt_string_len, parse_json_body, validation_error};
use crate::core::redact::{can_reveal_credentials, REDACTED_VALUE};
use crate::core::routing::{rules_firing, RuleMatchInput};
use crate::error::ApiError;
use crate::state::AppState;

const SECRET_CONFIG_KEYS: [&str; 2] = ["webhook_url", "bot_token"];

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

#[derive(Debug, Clone, FromRow)]
pub(crate) struct RoutingRuleRow {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub priority: i32,
    pub match_severity: Option<String>,
    pub match_tag: Option<String>,
    pub target_channel: String,
    pub target_config_json: String,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct RoutingRuleRead {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub priority: i32,
    pub match_severity: Option<String>,
    pub match_tag: Option<String>,
    pub target_channel: String,
    pub target_config: Value,
    pub is_active: bool,
    pub created_at: DateTime<Utc>,
}

const RULE_COLUMNS: &str =
    "id, org_id, name, priority, match_severity, match_tag, target_channel, \
     target_config_json, is_active, created_at";

/// Defensive parse of stored `target_config_json`, mirroring the
/// `RoutingRule.target_config` property: NULL/empty/invalid/non-object
/// degrades to `{}`.
fn parse_stored_config(raw: &str) -> Value {
    match serde_json::from_str::<Value>(raw) {
        Ok(Value::Object(_)) => serde_json::from_str::<Value>(raw).unwrap_or(Value::Null),
        _ => Value::Object(serde_json::Map::new()),
    }
}

pub(crate) fn to_read(row: &RoutingRuleRow, reveal_secrets: bool) -> RoutingRuleRead {
    let mut config = parse_stored_config(&row.target_config_json);
    if !reveal_secrets {
        if let Value::Object(map) = &mut config {
            for key in SECRET_CONFIG_KEYS {
                if map.contains_key(key) {
                    map.insert(key.to_string(), Value::String(REDACTED_VALUE.to_string()));
                }
            }
        }
    }
    RoutingRuleRead {
        id: row.id,
        org_id: row.org_id,
        name: row.name.clone(),
        priority: row.priority,
        match_severity: row.match_severity.clone(),
        match_tag: row.match_tag.clone(),
        target_channel: row.target_channel.clone(),
        target_config: config,
        is_active: row.is_active,
        created_at: row.created_at,
    }
}

pub(crate) fn reveal_for(membership: &CurrentMembership) -> bool {
    can_reveal_credentials(
        Some(&membership.membership.role),
        membership.principal.is_api_key(),
    )
}

pub(crate) async fn fetch_org_rule<'q, E>(
    executor: E,
    org_id: i32,
    rule_id: i32,
) -> Result<RoutingRuleRow, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "SELECT {RULE_COLUMNS} FROM routing_rules WHERE id = $1 AND org_id = $2"
    )))
    .bind(rule_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Routing rule not found"))
}

async fn fetch_org_rules(
    pool: &sqlx::PgPool,
    org_id: i32,
) -> Result<Vec<RoutingRuleRow>, ApiError> {
    sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "SELECT {RULE_COLUMNS} FROM routing_rules WHERE org_id = $1 ORDER BY priority, id"
    )))
    .bind(org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)
}

fn audit_metadata(rule: &RoutingRuleRow) -> Value {
    json!({
        "name": rule.name,
        "priority": rule.priority,
        "target_channel": rule.target_channel,
        "is_active": rule.is_active,
    })
}

/// Shared write path for routing-rule creation, used by the copilot
/// `create_routing_rule` intent (manual creation is 410). Inserts the
/// row, audits `routing_rule.create`, and re-fetches the stored row
/// inside the same transaction. Unlike the copilot draft layer, this
/// helper imposes no closed severity/channel sets and no
/// at-least-one-filter rule.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_routing_rule_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    _pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    name: &str,
    priority: i32,
    match_severity: Option<&str>,
    match_tag: Option<&str>,
    target_channel: &str,
    target_config: &Value,
    is_active: bool,
    ip: Option<&str>,
) -> Result<RoutingRuleRow, ApiError> {
    let config_json = serde_json::to_string(target_config).unwrap_or_else(|_| "{}".to_string());
    let rule_id: i32 = sqlx::query_scalar(
        "INSERT INTO routing_rules \
         (org_id, name, priority, match_severity, match_tag, target_channel, \
          target_config_json, is_active, created_at) \
         VALUES ($1, $2, $3, $4, $5, $6, $7, $8, now()) RETURNING id",
    )
    .bind(org_id)
    .bind(name)
    .bind(priority)
    .bind(match_severity)
    .bind(match_tag)
    .bind(target_channel)
    .bind(&config_json)
    .bind(is_active)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let row = fetch_org_rule(&mut **tx, org_id, rule_id).await?;
    record_audit(
        &mut **tx,
        org_id,
        "routing_rule.create",
        "routing_rule",
        Some(&rule_id.to_string()),
        actor,
        Some(&audit_metadata(&row)),
        ip,
    )
    .await?;
    Ok(row)
}

/// Shared write path for routing-rule updates, used by the copilot
/// `update_routing_rule` intent (manual edits are 410). Org-scoped
/// fetch first (404 on miss), partial update via CASE with
/// `target_config` replaced wholesale when present, audits
/// `routing_rule.update` with the sorted `changed` field list, and
/// re-fetches the stored row inside the same transaction. Unlike the
/// copilot draft layer, this helper imposes no catch-all guard —
/// clearing the last filter stays possible.
///
/// `match_severity`/`match_tag` distinguish three states: `None`
/// leaves the filter unchanged, `Some(None)` clears it, and
/// `Some(Some(text))` sets it.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn update_routing_rule_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    _pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    rule_id: i32,
    name: Option<&str>,
    priority: Option<i32>,
    match_severity: Option<Option<&str>>,
    match_tag: Option<Option<&str>>,
    target_channel: Option<&str>,
    target_config: Option<&Value>,
    is_active: Option<bool>,
    ip: Option<&str>,
) -> Result<RoutingRuleRow, ApiError> {
    let current = fetch_org_rule(&mut **tx, org_id, rule_id).await?;
    let new_config_json = target_config
        .map(|cfg| serde_json::to_string(cfg).unwrap_or_else(|_| "{}".to_string()))
        .unwrap_or_else(|| current.target_config_json.clone());
    sqlx::query(
        "UPDATE routing_rules SET \
         name = CASE WHEN $2 THEN $3 ELSE name END, \
         priority = CASE WHEN $4 THEN $5 ELSE priority END, \
         match_severity = CASE WHEN $6 THEN $7 ELSE match_severity END, \
         match_tag = CASE WHEN $8 THEN $9 ELSE match_tag END, \
         target_channel = CASE WHEN $10 THEN $11 ELSE target_channel END, \
         target_config_json = CASE WHEN $12 THEN $13 ELSE target_config_json END, \
         is_active = CASE WHEN $14 THEN $15 ELSE is_active END \
         WHERE id = $1 AND org_id = $16",
    )
    .bind(rule_id)
    .bind(name.is_some())
    .bind(name)
    .bind(priority.is_some())
    .bind(priority)
    .bind(match_severity.is_some())
    .bind(match_severity.flatten())
    .bind(match_tag.is_some())
    .bind(match_tag.flatten())
    .bind(target_channel.is_some())
    .bind(target_channel)
    .bind(target_config.is_some())
    .bind(&new_config_json)
    .bind(is_active.is_some())
    .bind(is_active)
    .bind(org_id)
    .execute(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let updated = fetch_org_rule(&mut **tx, org_id, rule_id).await?;
    let mut changed: Vec<&str> = Vec::new();
    if name.is_some() {
        changed.push("name");
    }
    if priority.is_some() {
        changed.push("priority");
    }
    if match_severity.is_some() {
        changed.push("match_severity");
    }
    if match_tag.is_some() {
        changed.push("match_tag");
    }
    if target_channel.is_some() {
        changed.push("target_channel");
    }
    if target_config.is_some() {
        changed.push("target_config");
    }
    if is_active.is_some() {
        changed.push("is_active");
    }
    changed.sort_unstable();
    let mut metadata = serde_json::Map::new();
    metadata.insert("changed".to_string(), json!(changed));
    if let Value::Object(base) = audit_metadata(&updated) {
        metadata.extend(base);
    }
    record_audit(
        &mut **tx,
        org_id,
        "routing_rule.update",
        "routing_rule",
        Some(&rule_id.to_string()),
        actor,
        Some(&Value::Object(metadata)),
        ip,
    )
    .await?;
    Ok(updated)
}

/// R0/R1 deprecation (manual-surface retirement, A6): manual
/// routing-rule writes are read-only. Creation, editing and deletion
/// return `410 Gone` pointing at the copilot `create_routing_rule` /
/// `update_routing_rule` intents; existing rules stay readable and
/// keep firing through the worker delivery engine until the API is
/// removed. Id-scoped writes resolve the org-owned rule first, so a
/// cross-tenant write still gets 404 rather than leaking existence
/// via a 410 ordering difference.
pub(crate) fn routing_rules_deprecated() -> ApiError {
    ApiError::gone(
        "Routing rules are deprecated for manual writes: create \
         and update rules through the AI copilot instead — ask it \
         in natural language on the dashboard. Manual edits and \
         deletions are blocked too. The rule list and detail views, \
         route simulation, and the worker delivery engine that fires \
         existing rules, remain available until the API is removed \
         — no rules are deleted by this change.",
    )
}

#[utoipa::path(
    get,
    path = "/api/v1/routing-rules",
    operation_id = "list_routing_rules",
    responses(
        (status = 200, description = "List routing rules"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_routing_rules(
    State(state): State<std::sync::Arc<AppState>>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    let rules = fetch_org_rules(pool, membership.membership.org_id).await?;
    let reveal = reveal_for(&membership);
    Ok(axum::Json(
        rules
            .iter()
            .map(|row| to_read(row, reveal))
            .collect::<Vec<_>>(),
    ))
}

#[utoipa::path(
    post,
    path = "/api/v1/routing-rules",
    operation_id = "create_routing_rule",
    request_body(content = serde_json::Value, description = "Create routing rule request"),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 410, description = "Manual routing rule creation is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_routing_rule(
    State(_state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    membership: CurrentMembership,
    _body: axum::body::Bytes,
) -> Result<axum::Json<Value>, ApiError> {
    require_writer(&membership).await?;
    // R0/R1: refuse before any body parsing or side effects. Copilot
    // creation goes through `insert_routing_rule_in_tx` directly.
    Err(routing_rules_deprecated())
}

#[utoipa::path(
    post,
    path = "/api/v1/routing-rules/simulate",
    operation_id = "simulate_routing",
    request_body(content = serde_json::Value, description = "Simulate routing request"),
    responses(
        (status = 200, description = "Simulate routing"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn simulate_routing(
    State(state): State<std::sync::Arc<AppState>>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    let parsed = parse_json_body(&body)?;
    let severity = opt_string_len(&parsed, "severity", None, Some(20))?;
    let tags: Vec<String> = match as_object(&parsed)?.get("tags") {
        None => Vec::new(),
        Some(Value::Null) => {
            return Err(validation_error(
                loc("tags"),
                "Input should be a valid list",
                "list_type",
            ))
        }
        Some(Value::Array(items)) => {
            if items.len() > 50 {
                return Err(validation_error(
                    loc("tags"),
                    "List should have at most 50 items after validation",
                    "too_long",
                ));
            }
            let mut tags = Vec::with_capacity(items.len());
            for item in items {
                match item {
                    Value::String(s) => tags.push(s.clone()),
                    _ => {
                        return Err(validation_error(
                            loc("tags"),
                            "Input should be a valid string",
                            "string_type",
                        ))
                    }
                }
            }
            tags
        }
        Some(_) => {
            return Err(validation_error(
                loc("tags"),
                "Input should be a valid list",
                "list_type",
            ))
        }
    };
    let pool = state.require_pool()?;
    let rows = fetch_org_rules(pool, membership.membership.org_id).await?;
    let inputs: Vec<(&RoutingRuleRow, RuleMatchInput<'_>)> = rows
        .iter()
        .map(|row| {
            (
                row,
                RuleMatchInput {
                    is_active: row.is_active,
                    match_severity: row.match_severity.as_deref(),
                    match_tag: row.match_tag.as_deref(),
                },
            )
        })
        .collect();
    let refs: Vec<&RuleMatchInput> = inputs.iter().map(|(_, input)| input).collect();
    let firing = rules_firing(&refs, severity.as_deref(), &tags);
    let reveal = reveal_for(&membership);
    Ok(axum::Json(
        firing
            .into_iter()
            .map(|input| {
                let (row, _) = inputs
                    .iter()
                    .find(|(_, candidate)| std::ptr::eq(candidate as *const _, input))
                    .expect("firing input originates from inputs");
                to_read(row, reveal)
            })
            .collect::<Vec<_>>(),
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/routing-rules/{rule_id}",
    operation_id = "get_routing_rule",
    params(
        ("rule_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get routing rule"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_routing_rule(
    State(state): State<std::sync::Arc<AppState>>,
    Path(rule_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    let pool = state.require_pool()?;
    let row = fetch_org_rule(pool, membership.membership.org_id, rule_id).await?;
    Ok(axum::Json(to_read(&row, reveal_for(&membership))))
}

#[utoipa::path(
    patch,
    path = "/api/v1/routing-rules/{rule_id}",
    operation_id = "update_routing_rule",
    params(
        ("rule_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update routing rule request"),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual routing rule edits are deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_routing_rule(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(rule_id): Path<i32>,
    membership: CurrentMembership,
    _body: axum::body::Bytes,
) -> Result<axum::Json<Value>, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned rule first so a cross-tenant write is
    // 404, not 410; only then refuse the (deprecated) edit. No body
    // parsing, update, or audit row follows.
    let _current = fetch_org_rule(pool, membership.membership.org_id, rule_id).await?;
    Err(routing_rules_deprecated())
}

#[utoipa::path(
    delete,
    path = "/api/v1/routing-rules/{rule_id}",
    operation_id = "delete_routing_rule",
    params(
        ("rule_id" = i32, Path),
    ),
    responses(
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires a writer role"),
        (status = 404, description = "Resource not found"),
        (status = 410, description = "Manual routing rule deletion is deprecated; use the AI copilot"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_routing_rule(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(_peer): ConnectInfo<SocketAddr>,
    _headers: HeaderMap,
    Path(rule_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    // Resolve the org-owned rule first so a cross-tenant write is
    // 404, not 410; only then refuse the (deprecated) deletion. No
    // delete or audit row follows.
    let _current = fetch_org_rule(pool, membership.membership.org_id, rule_id).await?;
    Err(routing_rules_deprecated())
}

#[cfg(test)]
mod tests {
    use super::*;

    fn row(config: &str) -> RoutingRuleRow {
        RoutingRuleRow {
            id: 1,
            org_id: 2,
            name: "r".to_string(),
            priority: 100,
            match_severity: None,
            match_tag: None,
            target_channel: "hook".to_string(),
            target_config_json: config.to_string(),
            is_active: true,
            created_at: Utc::now(),
        }
    }

    #[test]
    fn read_masks_credentials_only_when_hidden() {
        let r = row(r#"{"webhook_url":"https://hook","bot_token":"tok","emails":["a@b.c"]}"#);
        let hidden = to_read(&r, false);
        assert_eq!(hidden.target_config["webhook_url"], REDACTED_VALUE);
        assert_eq!(hidden.target_config["bot_token"], REDACTED_VALUE);
        assert_eq!(hidden.target_config["emails"][0], "a@b.c");
        let shown = to_read(&r, true);
        assert_eq!(shown.target_config["webhook_url"], "https://hook");
    }

    #[test]
    fn stored_config_degrades_to_empty_object() {
        for raw in ["", "not json", "[1,2]", "null"] {
            assert_eq!(
                parse_stored_config(raw),
                Value::Object(serde_json::Map::new()),
                "{raw}"
            );
        }
    }
}
