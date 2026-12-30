//! Port of `backend/app/api/v1/oncall.py` (V5.4 on-call schedules &
//! rotation overrides, V15.4 public .ics calendar feed).
//!
//! A schedule holds an ordered participant list and rotates the active
//! responder at fixed UTC handoff boundaries — every day (`daily`) or
//! every 7 days on the schedule's creation weekday (`weekly`), at
//! `handoff_hour_utc`. `GET /{id}/current` resolves who is on call
//! right now: an active override (`starts_at <= now < ends_at`, latest
//! wins) takes precedence over the computed rotation slot.
//!
//! Rotation math is stateless and anchored to `created_at`: handoff #k
//! happens `k` steps after the first boundary and participant
//! `k % len(participants)` covers slot `k`.
//!
//! The public `text/calendar` feed carries one all-day VEVENT per day
//! for the next 90 days naming the responder at that day's handoff
//! instant (an override covering that instant wins), with stable UIDs
//! `<schedule-id>-<date>@pulsegrid`.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::extract::{ConnectInfo, Path, State};
use axum::http::{HeaderMap, StatusCode};
use axum::response::{IntoResponse, Response};
use chrono::{DateTime, Datelike, Duration, NaiveDate, TimeZone, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::CurrentMembership;
use crate::api::monitors::require_writer;
use crate::api::validation::{
    as_object, opt_enum, opt_int_range, opt_string_len, parse_json_body, range_violation,
    reject_explicit_nulls, req_datetime, req_string_len, validation_error,
};
use crate::core::maintenance::{to_ics, IcsEvent};
use crate::core::security::new_token_urlsafe32;
use crate::error::ApiError;
use crate::state::AppState;

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

const SCHEDULE_COLUMNS: &str =
    "id, org_id, name, timezone, rotation_type, handoff_hour_utc, participants_json, calendar_token, created_at";

const OVERRIDE_COLUMNS: &str =
    "id, schedule_id, responder_name, responder_email, starts_at, ends_at, reason, created_at";

#[derive(Debug, Clone, Serialize, Deserialize, ToSchema)]
pub struct OnCallParticipant {
    pub name: String,
    pub email: String,
}

#[derive(Debug, Clone, FromRow)]
pub(crate) struct ScheduleRow {
    id: i32,
    org_id: i32,
    name: String,
    timezone: String,
    rotation_type: String,
    handoff_hour_utc: i32,
    participants_json: Option<String>,
    calendar_token: Option<String>,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct ScheduleRead {
    pub id: i32,
    pub org_id: i32,
    pub name: String,
    pub timezone: String,
    pub rotation_type: String,
    pub handoff_hour_utc: i32,
    pub participants: Vec<OnCallParticipant>,
    pub has_calendar_token: bool,
    pub created_at: DateTime<Utc>,
}

impl ScheduleRow {
    fn to_read(&self) -> ScheduleRead {
        ScheduleRead {
            id: self.id,
            org_id: self.org_id,
            name: self.name.clone(),
            timezone: self.timezone.clone(),
            rotation_type: self.rotation_type.clone(),
            handoff_hour_utc: self.handoff_hour_utc,
            participants: parse_participants(&self.participants_json),
            has_calendar_token: self.calendar_token.as_ref().is_some_and(|t| !t.is_empty()),
            created_at: self.created_at,
        }
    }

    fn participant_dicts(&self) -> Vec<serde_json::Map<String, Value>> {
        parse_participants(&self.participants_json)
            .into_iter()
            .map(|p| {
                let mut map = serde_json::Map::new();
                map.insert("name".to_string(), Value::String(p.name));
                map.insert("email".to_string(), Value::String(p.email));
                map
            })
            .collect()
    }
}

fn parse_participants(json_text: &Option<String>) -> Vec<OnCallParticipant> {
    let Some(text) = json_text else {
        return Vec::new();
    };
    match serde_json::from_str::<Vec<Value>>(text) {
        Ok(items) => items
            .into_iter()
            .filter_map(|item| {
                let obj = item.as_object()?;
                Some(OnCallParticipant {
                    name: obj.get("name")?.as_str()?.to_string(),
                    email: obj.get("email")?.as_str()?.to_string(),
                })
            })
            .collect(),
        Err(_) => Vec::new(),
    }
}

fn serialize_participants(participants: &[OnCallParticipant]) -> String {
    serde_json::to_string(participants).unwrap_or_else(|_| "[]".to_string())
}

#[derive(Debug, Clone, Serialize, FromRow)]
pub struct OverrideRead {
    id: i32,
    schedule_id: i32,
    responder_name: String,
    responder_email: String,
    starts_at: DateTime<Utc>,
    ends_at: DateTime<Utc>,
    reason: Option<String>,
    created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize)]
pub struct CalendarTokenRead {
    schedule_id: i32,
    token: String,
    feed_path: String,
}

#[derive(Debug, Serialize)]
struct Responder {
    name: String,
    email: String,
}

#[derive(Debug, Serialize)]
pub struct CurrentRead {
    schedule_id: i32,
    responder: Option<Responder>,
    source: String,
    active_override: Option<OverrideRead>,
    next_handoff_at: Option<DateTime<Utc>>,
}

/// Feed horizon: one all-day event per day for the next 90 days.
const CALENDAR_HORIZON_DAYS: i64 = 90;

/// First handoff boundary strictly after `created` (all UTC).
fn first_handoff(created: DateTime<Utc>, hour: i32, weekly: bool) -> DateTime<Utc> {
    let mut day = Utc
        .with_ymd_and_hms(
            created.date_naive().year(),
            created.date_naive().month(),
            created.date_naive().day(),
            hour as u32,
            0,
            0,
        )
        .single()
        .unwrap_or(created);
    if day <= created {
        day += Duration::days(1);
    }
    if weekly {
        // Shift forward to the next occurrence of the creation weekday.
        let shift = (created.weekday().num_days_from_monday() as i64
            - day.weekday().num_days_from_monday() as i64)
            .rem_euclid(7);
        day += Duration::days(shift);
    }
    day
}

/// (participant index, next handoff) for the slot active at `now`.
/// Callers only invoke it with `participant_count >= 1`.
fn current_slot(
    created: DateTime<Utc>,
    rotation_type: &str,
    handoff_hour_utc: i32,
    participant_count: usize,
    now: DateTime<Utc>,
) -> (usize, DateTime<Utc>) {
    let weekly = rotation_type == "weekly";
    let first = first_handoff(created, handoff_hour_utc, weekly);
    if now < first {
        return (0, first);
    }
    let step_days = if weekly { 7 } else { 1 };
    let k = (now - first).num_seconds() / (step_days * 86_400);
    (
        (k as usize) % participant_count,
        first + Duration::days(step_days) * (k as i32 + 1),
    )
}

/// Latest override covering `instant` (rows newest-first), or None.
fn pick_override(rows: &[OverrideRead], instant: DateTime<Utc>) -> Option<&OverrideRead> {
    rows.iter()
        .find(|o| o.starts_at <= instant && instant < o.ends_at)
}

pub(crate) async fn get_org_schedule<'q, E>(
    executor: E,
    org_id: i32,
    schedule_id: i32,
) -> Result<ScheduleRow, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, ScheduleRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {SCHEDULE_COLUMNS} FROM oncall_schedules WHERE id = $1 AND org_id = $2"
    )))
    .bind(schedule_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("On-call schedule not found"))
}

async fn list_overrides_for<E>(executor: E, schedule_id: i32) -> Result<Vec<OverrideRead>, ApiError>
where
    E: sqlx::PgExecutor<'static>,
{
    sqlx::query_as::<_, OverrideRead>(sqlx::AssertSqlSafe(format!(
        "SELECT {OVERRIDE_COLUMNS} FROM oncall_overrides \
         WHERE schedule_id = $1 ORDER BY starts_at DESC, id DESC"
    )))
    .bind(schedule_id)
    .fetch_all(executor)
    .await
    .map_err(|_| ApiError::Internal)
}

fn parse_participants_field(
    body: &Value,
    required: bool,
) -> Result<Option<Vec<OnCallParticipant>>, ApiError> {
    let obj = as_object(body)?;
    let Some(value) = obj.get("participants") else {
        if required {
            return Err(validation_error(
                vec![json!("body"), json!("participants")],
                "Field required",
                "missing",
            ));
        }
        return Ok(None);
    };
    if value.is_null() {
        if required {
            return Err(validation_error(
                vec![json!("body"), json!("participants")],
                "Input should be a valid list",
                "list_type",
            ));
        }
        return Ok(None);
    }
    let items = value.as_array().ok_or_else(|| {
        validation_error(
            vec![json!("body"), json!("participants")],
            "Input should be a valid list",
            "list_type",
        )
    })?;
    if items.is_empty() {
        return Err(validation_error(
            vec![json!("body"), json!("participants")],
            "List should have at least 1 item",
            "too_short",
        ));
    }
    if items.len() > 20 {
        return Err(validation_error(
            vec![json!("body"), json!("participants")],
            "List should have at most 20 items",
            "too_long",
        ));
    }
    let mut parsed = Vec::with_capacity(items.len());
    for (index, item) in items.iter().enumerate() {
        let item_obj = item.as_object().ok_or_else(|| {
            validation_error(
                vec![json!("body"), json!("participants"), json!(index)],
                "Input should be a valid dictionary",
                "dict_type",
            )
        })?;
        let name = item_obj
            .get("name")
            .and_then(Value::as_str)
            .ok_or_else(|| {
                validation_error(
                    vec![
                        json!("body"),
                        json!("participants"),
                        json!(index),
                        json!("name"),
                    ],
                    "Field required",
                    "missing",
                )
            })?;
        if name.is_empty() {
            return Err(validation_error(
                vec![
                    json!("body"),
                    json!("participants"),
                    json!(index),
                    json!("name"),
                ],
                "String should have at least 1 character",
                "string_too_short",
            ));
        }
        if name.chars().count() > 120 {
            return Err(validation_error(
                vec![
                    json!("body"),
                    json!("participants"),
                    json!(index),
                    json!("name"),
                ],
                "String should have at most 120 characters",
                "string_too_long",
            ));
        }
        let email = item_obj
            .get("email")
            .and_then(Value::as_str)
            .ok_or_else(|| {
                validation_error(
                    vec![
                        json!("body"),
                        json!("participants"),
                        json!(index),
                        json!("email"),
                    ],
                    "Field required",
                    "missing",
                )
            })?;
        if !(3..=255).contains(&email.chars().count()) {
            return Err(validation_error(
                vec![
                    json!("body"),
                    json!("participants"),
                    json!(index),
                    json!("email"),
                ],
                "String should have at least 3 characters",
                "string_too_short",
            ));
        }
        parsed.push(OnCallParticipant {
            name: name.to_string(),
            email: email.to_string(),
        });
    }
    Ok(Some(parsed))
}

/// Shared write path for schedule creation, used by the copilot
/// `create_oncall_schedule` intent; the form handler delegates here
/// after its own parsing/validation. One `INSERT … RETURNING` plus a
/// single in-tx `oncall.create` audit (metadata carries the participant
/// *count* only — never emails). The caller commits (or rolls back on
/// error) the transaction, so a copilot write and its command row
/// commit together.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_oncall_schedule_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    org_id: i32,
    actor: Option<i32>,
    name: &str,
    timezone: &str,
    rotation_type: &str,
    handoff_hour_utc: i32,
    participants: &[OnCallParticipant],
    ip: Option<&str>,
) -> Result<ScheduleRead, ApiError> {
    let row: ScheduleRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "INSERT INTO oncall_schedules \
         (org_id, name, timezone, rotation_type, handoff_hour_utc, participants_json) \
         VALUES ($1, $2, $3, $4, $5, $6) RETURNING {SCHEDULE_COLUMNS}"
    )))
    .bind(org_id)
    .bind(name)
    .bind(timezone)
    .bind(rotation_type)
    .bind(handoff_hour_utc)
    .bind(serialize_participants(participants))
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut **tx,
        org_id,
        "oncall.create",
        "oncall_schedule",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({
            "name": row.name,
            "rotation_type": row.rotation_type,
            "participants": row.participant_dicts().len(),
        })),
        ip,
    )
    .await?;
    Ok(row.to_read())
}

/// Shared write path for schedule updates, used by the copilot
/// `update_oncall_schedule` intent; the form handler delegates here
/// after its own parsing/validation. Org-scoped fetch first (404 on
/// miss/foreign — the copilot arm maps that to `target_not_found`),
/// partial update scoped by `id AND org_id`, and an in-tx
/// `oncall.update` audit with the sorted `changed` list. A
/// `participants` value replaces the roster wholesale; an empty change
/// set still writes and audits, preserving the form handler's no-op
/// behavior. Audit metadata carries the participant *count* only —
/// never emails.
///
/// Rotation-anchor caveat: `created_at` is immutable, so
/// `first_handoff`/`current_slot` re-derive from the original
/// creation instant. Changing `handoff_hour_utc` or `rotation_type`
/// moves the next boundary but does not reset slot 0 to the first
/// participant — existing form/Terraform behavior, inherited as-is.
///
/// `None` leaves a field unchanged; `Some` sets it.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn update_oncall_schedule_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    org_id: i32,
    actor: Option<i32>,
    schedule_id: i32,
    name: Option<&str>,
    timezone: Option<&str>,
    rotation_type: Option<&str>,
    handoff_hour_utc: Option<i32>,
    participants: Option<&[OnCallParticipant]>,
    ip: Option<&str>,
) -> Result<ScheduleRead, ApiError> {
    let current = get_org_schedule(&mut **tx, org_id, schedule_id).await?;
    let mut changed: Vec<&str> = Vec::new();
    for (field, present) in [
        ("name", name.is_some()),
        ("timezone", timezone.is_some()),
        ("rotation_type", rotation_type.is_some()),
        ("handoff_hour_utc", handoff_hour_utc.is_some()),
        ("participants", participants.is_some()),
    ] {
        if present {
            changed.push(field);
        }
    }
    changed.sort_unstable();
    let target_participants: Vec<OnCallParticipant> = match participants {
        Some(list) => list.to_vec(),
        None => parse_participants(&current.participants_json),
    };
    let row: ScheduleRow = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "UPDATE oncall_schedules SET name = $2, timezone = $3, rotation_type = $4, \
         handoff_hour_utc = $5, participants_json = $6 \
         WHERE id = $1 AND org_id = $7 RETURNING {SCHEDULE_COLUMNS}"
    )))
    .bind(current.id)
    .bind(name.unwrap_or(&current.name))
    .bind(timezone.unwrap_or(&current.timezone))
    .bind(rotation_type.unwrap_or(&current.rotation_type))
    .bind(handoff_hour_utc.unwrap_or(current.handoff_hour_utc))
    .bind(serialize_participants(&target_participants))
    .bind(org_id)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut **tx,
        org_id,
        "oncall.update",
        "oncall_schedule",
        Some(&row.id.to_string()),
        actor,
        Some(&json!({
            "name": row.name,
            "participants": row.participant_dicts().len(),
            "changed": changed,
        })),
        ip,
    )
    .await?;
    Ok(row.to_read())
}

// --- Schedules CRUD -----------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/oncall-schedules",
    operation_id = "list_schedules",
    responses(
        (status = 200, description = "List schedules", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_schedules(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<axum::Json<Vec<ScheduleRead>>, ApiError> {
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, ScheduleRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {SCHEDULE_COLUMNS} FROM oncall_schedules WHERE org_id = $1 ORDER BY id"
    )))
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(rows.iter().map(ScheduleRow::to_read).collect()))
}

#[utoipa::path(
    post,
    path = "/api/v1/oncall-schedules",
    operation_id = "create_schedule",
    request_body(content = serde_json::Value, description = "Create schedule request"),
    responses(
        (status = 200, description = "Create schedule"),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_schedule(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    let name = req_string_len(&parsed, "name", 1, 120)?;
    let timezone = opt_string_len(&parsed, "timezone", Some(1), Some(64))?
        .unwrap_or_else(|| "UTC".to_string());
    let rotation_type = opt_enum(&parsed, "rotation_type", &["daily", "weekly"])?
        .unwrap_or_else(|| "weekly".to_string());
    let handoff_hour_utc =
        opt_int_range(&parsed, "handoff_hour_utc", Some(0), Some(23))?.unwrap_or(9) as i32;
    let participants = parse_participants_field(&parsed, true)?.unwrap_or_default();
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let mut tx = begin(pool).await?;
    let read = insert_oncall_schedule_in_tx(
        &mut tx,
        org_id,
        actor_id(&membership.principal),
        &name,
        &timezone,
        &rotation_type,
        handoff_hour_utc,
        &participants,
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, axum::Json(read)))
}

#[utoipa::path(
    patch,
    path = "/api/v1/oncall-schedules/{schedule_id}",
    operation_id = "update_schedule",
    params(
        ("schedule_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Update schedule request"),
    responses(
        (status = 200, description = "Update schedule"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn update_schedule(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(schedule_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    reject_explicit_nulls(
        &parsed,
        &[
            "name",
            "timezone",
            "rotation_type",
            "handoff_hour_utc",
            "participants",
        ],
    )?;
    let new_name = opt_string_len(&parsed, "name", Some(1), Some(120))?;
    let new_timezone = opt_string_len(&parsed, "timezone", Some(1), Some(64))?;
    let new_rotation = opt_enum(&parsed, "rotation_type", &["daily", "weekly"])?;
    let new_handoff = opt_int_range(&parsed, "handoff_hour_utc", Some(0), Some(23))?;
    let new_participants = parse_participants_field(&parsed, false)?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let mut tx = begin(pool).await?;
    let read = update_oncall_schedule_in_tx(
        &mut tx,
        org_id,
        actor_id(&membership.principal),
        schedule_id,
        new_name.as_deref(),
        new_timezone.as_deref(),
        new_rotation.as_deref(),
        new_handoff.map(|v| v as i32),
        new_participants.as_deref(),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(read))
}

#[utoipa::path(
    delete,
    path = "/api/v1/oncall-schedules/{schedule_id}",
    operation_id = "delete_schedule",
    params(
        ("schedule_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete schedule"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_schedule(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(schedule_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_schedule(pool, org_id, schedule_id).await?;
    let mut tx = begin(pool).await?;
    record_audit(
        &mut *tx,
        org_id,
        "oncall.delete",
        "oncall_schedule",
        Some(&current.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({ "name": current.name })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    sqlx::query("DELETE FROM oncall_schedules WHERE id = $1 AND org_id = $2")
        .bind(current.id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

// --- Overrides ----------------------------------------------------------------

#[utoipa::path(
    get,
    path = "/api/v1/oncall-schedules/{schedule_id}/overrides",
    operation_id = "list_overrides",
    params(
        ("schedule_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List overrides", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_overrides(
    State(state): State<Arc<AppState>>,
    Path(schedule_id): Path<i32>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<axum::Json<Vec<OverrideRead>>, ApiError> {
    let pool = state.require_pool()?;
    get_org_schedule(pool, membership.org_id, schedule_id).await?;
    Ok(axum::Json(list_overrides_for(pool, schedule_id).await?))
}

#[utoipa::path(
    post,
    path = "/api/v1/oncall-schedules/{schedule_id}/overrides",
    operation_id = "create_override",
    params(
        ("schedule_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Create override request"),
    responses(
        (status = 200, description = "Create override"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_override(
    State(state): State<Arc<AppState>>,
    Path(schedule_id): Path<i32>,
    membership: CurrentMembership,
    body: axum::body::Bytes,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let parsed = parse_json_body(&body)?;
    let responder_name = req_string_len(&parsed, "responder_name", 1, 120)?;
    let responder_email = req_string_len(&parsed, "responder_email", 3, 255)?;
    let starts_at = req_datetime(&parsed, "starts_at")?;
    let ends_at = req_datetime(&parsed, "ends_at")?;
    let reason = opt_string_len(&parsed, "reason", None, Some(255))?;
    if ends_at <= starts_at {
        return Err(range_violation("ends_at must be after starts_at"));
    }
    let pool = state.require_pool()?;
    get_org_schedule(pool, membership.membership.org_id, schedule_id).await?;
    let row: OverrideRead = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "INSERT INTO oncall_overrides \
         (schedule_id, responder_name, responder_email, starts_at, ends_at, reason) \
         VALUES ($1, $2, $3, $4, $5, $6) RETURNING {OVERRIDE_COLUMNS}"
    )))
    .bind(schedule_id)
    .bind(&responder_name)
    .bind(&responder_email)
    .bind(starts_at)
    .bind(ends_at)
    .bind(&reason)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok((StatusCode::CREATED, axum::Json(row)))
}

#[utoipa::path(
    delete,
    path = "/api/v1/oncall-schedules/{schedule_id}/overrides/{override_id}",
    operation_id = "delete_override",
    params(
        ("schedule_id" = i32, Path),
        ("override_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete override"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_override(
    State(state): State<Arc<AppState>>,
    Path((schedule_id, override_id)): Path<(i32, i32)>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    get_org_schedule(pool, membership.membership.org_id, schedule_id).await?;
    let existing: Option<i32> =
        sqlx::query_scalar("SELECT id FROM oncall_overrides WHERE id = $1 AND schedule_id = $2")
            .bind(override_id)
            .bind(schedule_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    if existing.is_none() {
        return Err(ApiError::not_found("Override not found"));
    }
    sqlx::query("DELETE FROM oncall_overrides WHERE id = $1 AND schedule_id = $2")
        .bind(override_id)
        .bind(schedule_id)
        .execute(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    get,
    path = "/api/v1/oncall-schedules/{schedule_id}/current",
    operation_id = "get_current",
    params(
        ("schedule_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get current", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_current(
    State(state): State<Arc<AppState>>,
    Path(schedule_id): Path<i32>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<axum::Json<CurrentRead>, ApiError> {
    let pool = state.require_pool()?;
    let schedule = get_org_schedule(pool, membership.org_id, schedule_id).await?;
    let now = Utc::now();
    let overrides = list_overrides_for(pool, schedule.id).await?;
    if let Some(override_row) = pick_override(&overrides, now) {
        return Ok(axum::Json(CurrentRead {
            schedule_id: schedule.id,
            responder: Some(Responder {
                name: override_row.responder_name.clone(),
                email: override_row.responder_email.clone(),
            }),
            source: "override".to_string(),
            active_override: Some(override_row.clone()),
            next_handoff_at: Some(override_row.ends_at),
        }));
    }
    let participants = parse_participants(&schedule.participants_json);
    if participants.is_empty() {
        return Ok(axum::Json(CurrentRead {
            schedule_id: schedule.id,
            responder: None,
            source: "none".to_string(),
            active_override: None,
            next_handoff_at: None,
        }));
    }
    let (index, next_handoff) = current_slot(
        schedule.created_at,
        &schedule.rotation_type,
        schedule.handoff_hour_utc,
        participants.len(),
        now,
    );
    let person = &participants[index];
    Ok(axum::Json(CurrentRead {
        schedule_id: schedule.id,
        responder: Some(Responder {
            name: person.name.clone(),
            email: person.email.clone(),
        }),
        source: "rotation".to_string(),
        active_override: None,
        next_handoff_at: Some(next_handoff),
    }))
}

// --- V15.4: public .ics calendar feed ------------------------------------------

fn calendar_events(
    schedule: &ScheduleRow,
    override_rows: &[OverrideRead],
    now: DateTime<Utc>,
) -> Vec<IcsEvent> {
    let participants = parse_participants(&schedule.participants_json);
    let today = now.date_naive();
    let mut events = Vec::new();
    for offset in 0..CALENDAR_HORIZON_DAYS {
        let day: NaiveDate = today + Duration::days(offset);
        let day_start = Utc
            .with_ymd_and_hms(day.year(), day.month(), day.day(), 0, 0, 0)
            .single()
            .unwrap_or(now);
        let instant = day_start + Duration::hours(i64::from(schedule.handoff_hour_utc));
        let (name, email, source) =
            if let Some(override_row) = pick_override(override_rows, instant) {
                (
                    override_row.responder_name.clone(),
                    override_row.responder_email.clone(),
                    "override",
                )
            } else if !participants.is_empty() {
                let (index, _) = current_slot(
                    schedule.created_at,
                    &schedule.rotation_type,
                    schedule.handoff_hour_utc,
                    participants.len(),
                    instant,
                );
                (
                    participants[index].name.clone(),
                    participants[index].email.clone(),
                    "rotation",
                )
            } else {
                continue;
            };
        events.push(IcsEvent {
            uid: format!("{}-{}@pulsegrid", schedule.id, day.format("%Y%m%d")),
            dtstart: day_start,
            dtend: day_start + Duration::days(1),
            summary: format!("On call: {name}"),
            description: format!(
                "Schedule: {}\nResponder: {name} <{email}>\nSource: {source}",
                schedule.name
            ),
            all_day: true,
        });
    }
    events
}

#[utoipa::path(
    post,
    path = "/api/v1/oncall/schedules/{schedule_id}/calendar-token",
    operation_id = "mint_calendar_token",
    params(
        ("schedule_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Mint calendar token"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn mint_calendar_token(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(schedule_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_schedule(pool, org_id, schedule_id).await?;
    let (token, action) = match current.calendar_token.as_deref() {
        Some(existing) if !existing.is_empty() => {
            (existing.to_string(), "oncall.calendar_token.reveal")
        }
        _ => (new_token_urlsafe32(), "oncall.calendar_token.create"),
    };
    let mut tx = begin(pool).await?;
    sqlx::query("UPDATE oncall_schedules SET calendar_token = $2 WHERE id = $1 AND org_id = $3")
        .bind(current.id)
        .bind(&token)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        action,
        "oncall_schedule",
        Some(&current.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "name": current.name,
            "schedule_id": current.id,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(axum::Json(CalendarTokenRead {
        feed_path: format!("/api/v1/oncall/calendar/{token}.ics"),
        schedule_id: current.id,
        token,
    }))
}

#[utoipa::path(
    delete,
    path = "/api/v1/oncall/schedules/{schedule_id}/calendar-token",
    operation_id = "revoke_calendar_token",
    params(
        ("schedule_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Revoke calendar token"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn revoke_calendar_token(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    Path(schedule_id): Path<i32>,
    membership: CurrentMembership,
) -> Result<impl IntoResponse, ApiError> {
    require_writer(&membership).await?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let current = get_org_schedule(pool, org_id, schedule_id).await?;
    if current
        .calendar_token
        .as_ref()
        .is_some_and(|t| !t.is_empty())
    {
        let mut tx = begin(pool).await?;
        sqlx::query(
            "UPDATE oncall_schedules SET calendar_token = NULL WHERE id = $1 AND org_id = $2",
        )
        .bind(current.id)
        .bind(org_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
        record_audit(
            &mut *tx,
            org_id,
            "oncall.calendar_token.revoke",
            "oncall_schedule",
            Some(&current.id.to_string()),
            actor_id(&membership.principal),
            Some(&json!({
                "name": current.name,
                "schedule_id": current.id,
            })),
            audit_ip(&headers, peer, &state).as_deref(),
        )
        .await?;
        tx.commit().await.map_err(|_| ApiError::Internal)?;
    }
    Ok(StatusCode::NO_CONTENT)
}

#[utoipa::path(
    get,
    path = "/api/v1/oncall/calendar/{token}",
    operation_id = "public_oncall_calendar",
    params(
        ("raw" = String, Path),
    ),
    responses(
        (status = 200, description = "Public oncall calendar"),
        (status = 404, description = "Resource not found"),
    ),
)]
pub(crate) async fn public_oncall_calendar(
    State(state): State<Arc<AppState>>,
    Path(raw): Path<String>,
) -> Result<Response, ApiError> {
    // axum 0.8 has no `{token}.ics` suffix-param syntax, so the route
    // captures the whole segment and the `.ics` suffix is enforced here
    // (Python 404s on non-.ics paths the same way).
    let Some(token) = raw.strip_suffix(".ics") else {
        return Err(ApiError::not_found("Calendar feed not found"));
    };
    let pool = state.require_pool()?;
    let schedule: Option<ScheduleRow> = sqlx::query_as(sqlx::AssertSqlSafe(format!(
        "SELECT {SCHEDULE_COLUMNS} FROM oncall_schedules WHERE calendar_token = $1"
    )))
    .bind(token)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let Some(schedule) = schedule else {
        return Err(ApiError::not_found("Calendar feed not found"));
    };
    let now = Utc::now();
    let overrides = list_overrides_for(pool, schedule.id).await?;
    let events = calendar_events(&schedule, &overrides, now);
    let body = to_ics(
        &events,
        "",
        Some(now),
        Some(&format!("{} on-call", schedule.name)),
    );
    let mut response = Response::new(axum::body::Body::from(body));
    response.headers_mut().insert(
        axum::http::header::CONTENT_TYPE,
        "text/calendar; charset=utf-8".parse().unwrap(),
    );
    response.headers_mut().insert(
        axum::http::header::CONTENT_DISPOSITION,
        format!(
            "attachment; filename=\"pulsegrid-oncall-{}.ics\"",
            schedule.id
        )
        .parse()
        .unwrap(),
    );
    response.headers_mut().insert(
        axum::http::header::CACHE_CONTROL,
        "max-age=60".parse().unwrap(),
    );
    Ok(response)
}

#[cfg(test)]
mod tests {
    use super::*;
    use chrono::TimeZone;

    fn at(y: i32, mo: u32, d: u32, h: u32) -> DateTime<Utc> {
        Utc.with_ymd_and_hms(y, mo, d, h, 0, 0).unwrap()
    }

    #[test]
    fn daily_first_handoff_is_next_hour_boundary() {
        // Created exactly at the handoff hour: strictly after means tomorrow.
        assert_eq!(
            first_handoff(at(2026, 1, 2, 9), 9, false),
            at(2026, 1, 3, 9)
        );
        // Created before the handoff hour: same day.
        assert_eq!(
            first_handoff(at(2026, 1, 2, 8), 9, false),
            at(2026, 1, 2, 9)
        );
    }

    #[test]
    fn weekly_first_handoff_keeps_creation_weekday() {
        // 2026-01-02 is a Friday; handoff at 09:00 created at 10:00.
        let first = first_handoff(at(2026, 1, 2, 10), 9, true);
        assert_eq!(first, at(2026, 1, 9, 9));
        assert_eq!(first.weekday(), at(2026, 1, 2, 10).weekday());
    }

    #[test]
    fn current_slot_before_first_handoff_is_participant_zero() {
        let (index, next) = current_slot(at(2026, 1, 2, 10), "daily", 9, 3, at(2026, 1, 2, 12));
        assert_eq!(index, 0);
        assert_eq!(next, at(2026, 1, 3, 9));
    }

    #[test]
    fn current_slot_rotates_and_wraps() {
        // First handoff 2026-01-03T09:00 daily, 2 participants.
        let (index, next) = current_slot(at(2026, 1, 2, 10), "daily", 9, 2, at(2026, 1, 5, 10));
        assert_eq!(index, 2 % 2);
        assert_eq!(next, at(2026, 1, 6, 9));
        let (index, _) = current_slot(at(2026, 1, 2, 10), "daily", 9, 2, at(2026, 1, 4, 10));
        assert_eq!(index, 1);
    }

    #[test]
    fn weekly_slot_steps_by_seven_days() {
        // First handoff 2026-01-09T09:00 weekly, 2 participants.
        let (index, next) = current_slot(at(2026, 1, 2, 10), "weekly", 9, 2, at(2026, 1, 16, 10));
        assert_eq!(index, 1);
        assert_eq!(next, at(2026, 1, 23, 9));
    }

    #[test]
    fn pick_override_prefers_latest_covering_row() {
        let rows = vec![
            OverrideRead {
                id: 2,
                schedule_id: 1,
                responder_name: "Later".into(),
                responder_email: "later@example.com".into(),
                starts_at: at(2026, 1, 2, 0),
                ends_at: at(2026, 1, 4, 0),
                reason: None,
                created_at: at(2026, 1, 1, 0),
            },
            OverrideRead {
                id: 1,
                schedule_id: 1,
                responder_name: "Earlier".into(),
                responder_email: "earlier@example.com".into(),
                starts_at: at(2026, 1, 1, 0),
                ends_at: at(2026, 1, 5, 0),
                reason: None,
                created_at: at(2026, 1, 1, 0),
            },
        ];
        assert_eq!(
            pick_override(&rows, at(2026, 1, 3, 0)).map(|o| o.responder_name.as_str()),
            Some("Later")
        );
        // End boundary is exclusive.
        assert_eq!(
            pick_override(&rows, at(2026, 1, 4, 0)).map(|o| o.responder_name.as_str()),
            Some("Earlier")
        );
        assert!(pick_override(&rows, at(2026, 1, 5, 0)).is_none());
    }

    #[test]
    fn parse_participants_falls_back_to_empty_on_bad_json() {
        assert!(parse_participants(&None).is_empty());
        assert!(parse_participants(&Some("not json".into())).is_empty());
        let parsed = parse_participants(&Some(
            r#"[{"name":"Ada","email":"ada@example.com"},{"name":"Bo"}]"#.into(),
        ));
        assert_eq!(parsed.len(), 1);
        assert_eq!(parsed[0].name, "Ada");
    }
}
