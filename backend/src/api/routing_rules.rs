//! Port of `backend/app/api/v1/routing_rules.py` (V9.3).
//!
//! Org-scoped CRUD for the routing table plus the `/simulate` route.
//! Reads are open to every org member but mask `target_config`
//! credential keys (`webhook_url`, `bot_token`) for everyone but a
//! human writer role (issue #87); writes refuse a redacted value
//! round-tripped from a masked read (issue #371), and the PATCH
//! response is masked too (issue #382).

use std::collections::BTreeMap;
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
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_object, field_present, opt_bool, opt_int_range, opt_string_len, parse_json_body,
    reject_explicit_nulls, req_string_len, validation_error,
};
use crate::core::redact::{can_reveal_credentials, redacted_value_keys, REDACTED_VALUE};
use crate::core::routing::{rules_firing, RuleMatchInput};
use crate::error::ApiError;
use crate::state::AppState;

const SECRET_CONFIG_KEYS: [&str; 2] = ["webhook_url", "bot_token"];

fn audit_ip(
    headers: &HeaderMap,
    peer: SocketAddr,
    state: &std::sync::Arc<AppState>,
) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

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

/// Parse a `target_config` value that must be a JSON object.
fn parse_target_config(value: &Value) -> Result<Value, ApiError> {
    match value {
        Value::Object(_) => Ok(value.clone()),
        _ => Err(validation_error(
            loc("target_config"),
            "Input should be a valid dictionary",
            "dict_type",
        )),
    }
}

/// Refuse a `target_config` carrying the read-side mask on a credential
/// key (issue #371). Non-string values never equal the sentinel.
fn reject_masked_target_config(value: Option<&Value>) -> Result<(), ApiError> {
    let Some(Value::Object(map)) = value else {
        return Ok(());
    };
    let string_values: BTreeMap<String, String> = map
        .iter()
        .filter_map(|(k, v)| v.as_str().map(|s| (k.clone(), s.to_string())))
        .collect();
    let masked = redacted_value_keys(&string_values, Some(&SECRET_CONFIG_KEYS));
    if masked.is_empty() {
        return Ok(());
    }
    let detail = masked
        .iter()
        .map(|key| format!("target_config.{key}"))
        .collect::<Vec<_>>()
        .join(", ")
        + " cannot be set to a redacted value";
    Err(ApiError::unprocessable(&detail))
}

fn audit_metadata(rule: &RoutingRuleRow) -> Value {
    json!({
        "name": rule.name,
        "priority": rule.priority,
        "target_channel": rule.target_channel,
        "is_active": rule.is_active,
    })
}

/// Shared write path for routing-rule creation, used by the form
/// handler and the copilot `create_routing_rule` intent. Inserts the
/// row, audits `routing_rule.create`, and re-fetches the stored row
/// inside the same transaction. Unlike the copilot draft layer, this
/// helper imposes no closed severity/channel sets and no
/// at-least-one-filter rule — the form path still allows free-form
/// channels and catch-all rules.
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

/// Shared write path for routing-rule updates, used by the form
/// handler and the copilot `update_routing_rule` intent. Org-scoped
/// fetch first (404 on miss), partial update via CASE with
/// `target_config` replaced wholesale when present, audits
/// `routing_rule.update` with the sorted `changed` field list, and
/// re-fetches the stored row inside the same transaction. Unlike the
/// copilot draft layer, this helper imposes no catch-all guard — the
/// form path still allows clearing the last filter.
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
        (status = 200, description = "Create routing rule"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_routing_rule(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    let name = req_string_len(&parsed, "name", 1, 120)?;
    let priority = if field_present(&parsed, "priority") {
        crate::api::validation::req_int_range(&parsed, "priority", Some(0), Some(1000))? as i32
    } else {
        100
    };
    let match_severity = opt_string_len(&parsed, "match_severity", Some(1), Some(20))?;
    let match_tag = opt_string_len(&parsed, "match_tag", Some(1), Some(120))?;
    let target_channel = if field_present(&parsed, "target_channel") {
        req_string_len(&parsed, "target_channel", 1, 40)?
    } else {
        "email".to_string()
    };
    let target_config = match as_object(&parsed)?.get("target_config") {
        Some(value) => parse_target_config(value)?,
        None => Value::Object(serde_json::Map::new()),
    };
    let is_active = match as_object(&parsed)?.get("is_active") {
        Some(Value::Bool(b)) => *b,
        Some(_) => {
            return Err(validation_error(
                loc("is_active"),
                "Input should be a valid boolean",
                "bool_type",
            ))
        }
        None => true,
    };
    reject_masked_target_config(Some(&target_config))?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let mut tx = begin(pool).await?;
    let row = insert_routing_rule_in_tx(
        &mut tx,
        pool,
        org_id,
        actor_id(&membership.principal),
        &name,
        priority,
        match_severity.as_deref(),
        match_tag.as_deref(),
        &target_channel,
        &target_config,
        is_active,
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // Echo-back: the caller supplied the values it gets back.
    Ok((StatusCode::CREATED, axum::Json(to_read(&row, true))))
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
        (status = 200, description = "Update routing rule"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_routing_rule(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(rule_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    reject_explicit_nulls(
        &parsed,
        &[
            "name",
            "priority",
            "target_channel",
            "target_config",
            "is_active",
        ],
    )?;
    let obj = as_object(&parsed)?;
    let name = if field_present(&parsed, "name") {
        opt_string_len(&parsed, "name", Some(1), Some(120))?
    } else {
        None
    };
    let priority = if field_present(&parsed, "priority") {
        opt_int_range(&parsed, "priority", Some(0), Some(1000))?.map(|v| v as i32)
    } else {
        None
    };
    // Outer Option = field present; inner Option = value. An explicit
    // null clears the filter (Python parity), which a plain
    // `opt_string_len` result cannot distinguish from "absent".
    let match_severity: Option<Option<String>> = if field_present(&parsed, "match_severity") {
        Some(opt_string_len(
            &parsed,
            "match_severity",
            Some(1),
            Some(20),
        )?)
    } else {
        None
    };
    let match_tag: Option<Option<String>> = if field_present(&parsed, "match_tag") {
        Some(opt_string_len(&parsed, "match_tag", Some(1), Some(120))?)
    } else {
        None
    };
    let target_channel = if field_present(&parsed, "target_channel") {
        opt_string_len(&parsed, "target_channel", Some(1), Some(40))?
    } else {
        None
    };
    let target_config = match obj.get("target_config") {
        Some(value) => Some(parse_target_config(value)?),
        None => None,
    };
    let is_active = if field_present(&parsed, "is_active") {
        opt_bool(&parsed, "is_active")?
    } else {
        None
    };
    reject_masked_target_config(target_config.as_ref())?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    // 404-first, before any write (the helper re-checks inside the tx).
    let _current = fetch_org_rule(pool, org_id, rule_id).await?;
    let mut tx = begin(pool).await?;
    let updated = update_routing_rule_in_tx(
        &mut tx,
        pool,
        org_id,
        actor_id(&membership.principal),
        rule_id,
        name.as_deref(),
        priority,
        match_severity.as_ref().map(|value| value.as_deref()),
        match_tag.as_ref().map(|value| value.as_deref()),
        target_channel.as_deref(),
        target_config.as_ref(),
        is_active,
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(to_read(&updated, reveal_for(&membership))))
}

#[utoipa::path(
    delete,
    path = "/api/v1/routing-rules/{rule_id}",
    operation_id = "delete_routing_rule",
    params(
        ("rule_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete routing rule"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_routing_rule(
    State(state): State<std::sync::Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(rule_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = fetch_org_rule(pool, org_id, rule_id).await?;
    let mut tx = begin(pool).await?;
    sqlx::query("DELETE FROM routing_rules WHERE id = $1 AND org_id = $2")
        .bind(rule_id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "routing_rule.delete",
        "routing_rule",
        Some(&rule_id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": current.name })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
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

    #[test]
    fn masked_target_config_rejected() {
        let masked = json!({"webhook_url": "********"});
        assert!(reject_masked_target_config(Some(&masked)).is_err());
        let ok = json!({"webhook_url": "https://hook", "note": "********"});
        assert!(reject_masked_target_config(Some(&ok)).is_ok());
        assert!(reject_masked_target_config(None).is_ok());
    }
}
