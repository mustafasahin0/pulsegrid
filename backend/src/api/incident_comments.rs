//! Internal, authored incident comments with ``@[Name]:<user_id>``
//! mentions, ported from `backend/app/api/v1/incident_comments.py`.
//!
//! Comments are internal-only and separate from the public incident
//! timeline. Writes require WriterRole plus a human JWT (API keys
//! cannot post author-less comments); reads are open to any org
//! member. PATCH is last-writer-wins; DELETE is a soft delete that
//! clears mention rows and redacts the read body. Mention email is
//! best-effort worker-side mail — skipped here, as in the other Phase
//! 4a ports.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    extract::{ConnectInfo, Path, Query, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::DateTime;
use serde::Serialize;
use serde_json::json;
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, request_client_ip};
use crate::api::deps::{require_human, CurrentMembership};
use crate::api::incidents::get_org_incident;
use crate::api::monitors::{query_int, require_writer};
use crate::api::validation::{as_object, parse_json_body, req_string_len, validation_error};
use crate::core::mentions::{check_mention_cap, parse_mention_ids, resolve_mentions};
use crate::error::ApiError;
use crate::state::AppState;

const COMMENT_COLUMNS: &str = "id, org_id, incident_id, author_id, body, \
     created_at, updated_at, edited_at, deleted_at";

#[derive(Debug, Clone, FromRow)]
pub(crate) struct CommentRow {
    pub(crate) id: i32,
    org_id: i32,
    incident_id: i32,
    author_id: Option<i32>,
    body: String,
    created_at: DateTime<chrono::Utc>,
    #[allow(dead_code)]
    updated_at: DateTime<chrono::Utc>,
    edited_at: Option<DateTime<chrono::Utc>>,
    deleted_at: Option<DateTime<chrono::Utc>>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct IncidentCommentRead {
    id: i32,
    org_id: i32,
    incident_id: i32,
    author_id: Option<i32>,
    author_name: String,
    author_email: Option<String>,
    body: String,
    mentioned_user_ids: Vec<i32>,
    edited_at: Option<DateTime<chrono::Utc>>,
    is_deleted: bool,
    created_at: DateTime<chrono::Utc>,
}

#[derive(Serialize)]
pub(crate) struct IncidentCommentListResponse {
    items: Vec<IncidentCommentRead>,
    total: i64,
    limit: i32,
    offset: i32,
}

fn loc(field: &str) -> Vec<serde_json::Value> {
    vec![json!("body"), json!(field)]
}

fn audit_ip(headers: &HeaderMap, peer: SocketAddr, state: &Arc<AppState>) -> Option<String> {
    request_client_ip(headers, Some(peer), &state.config.trusted_proxy_hosts)
}

async fn get_org_comment<'q, E>(
    executor: E,
    org_id: i32,
    incident_id: i32,
    comment_id: i32,
) -> Result<CommentRow, ApiError>
where
    E: sqlx::PgExecutor<'q>,
{
    sqlx::query_as::<_, CommentRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COMMENT_COLUMNS} FROM incident_comments \
         WHERE id = $1 AND incident_id = $2 AND org_id = $3 AND deleted_at IS NULL"
    )))
    .bind(comment_id)
    .bind(incident_id)
    .bind(org_id)
    .fetch_optional(executor)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Comment not found"))
}

/// Build reads with author display fields and stored mention ids,
/// mirroring `_comment_reads` (deleted rows redact body + mentions).
pub(crate) async fn comment_reads(
    pool: &sqlx::PgPool,
    rows: &[CommentRow],
) -> Result<Vec<IncidentCommentRead>, ApiError> {
    if rows.is_empty() {
        return Ok(Vec::new());
    }
    let author_ids: Vec<i32> = rows
        .iter()
        .filter_map(|r| r.author_id)
        .collect::<std::collections::BTreeSet<_>>()
        .into_iter()
        .collect();
    let mut authors = Vec::new();
    if !author_ids.is_empty() {
        let placeholders: Vec<String> = author_ids
            .iter()
            .enumerate()
            .map(|(idx, _)| format!("${}", idx + 1))
            .collect();
        let query = format!(
            "SELECT id, email, full_name FROM users WHERE id IN ({})",
            placeholders.join(", ")
        );
        let mut qb = sqlx::query_as::<_, (i32, String, String)>(sqlx::AssertSqlSafe(query));
        for id in &author_ids {
            qb = qb.bind(id);
        }
        authors = qb.fetch_all(pool).await.map_err(|_| ApiError::Internal)?;
    }
    let comment_ids: Vec<i32> = rows.iter().map(|r| r.id).collect();
    let placeholders: Vec<String> = comment_ids
        .iter()
        .enumerate()
        .map(|(idx, _)| format!("${}", idx + 1))
        .collect();
    let query = format!(
        "SELECT comment_id, mentioned_user_id FROM incident_comment_mentions \
         WHERE comment_id IN ({}) ORDER BY id",
        placeholders.join(", ")
    );
    let mut qb = sqlx::query_as::<_, (i32, i32)>(sqlx::AssertSqlSafe(query));
    for id in &comment_ids {
        qb = qb.bind(id);
    }
    let mention_rows = qb.fetch_all(pool).await.map_err(|_| ApiError::Internal)?;
    let mut mentions: std::collections::HashMap<i32, Vec<i32>> = std::collections::HashMap::new();
    for (comment_id, mentioned_user_id) in mention_rows {
        mentions
            .entry(comment_id)
            .or_default()
            .push(mentioned_user_id);
    }
    Ok(rows
        .iter()
        .map(|row| {
            let deleted = row.deleted_at.is_some();
            let author = row.author_id.and_then(|author_id| {
                authors
                    .iter()
                    .find(|(id, _, _)| *id == author_id)
                    .map(|(_, email, full_name)| (email, full_name))
            });
            IncidentCommentRead {
                id: row.id,
                org_id: row.org_id,
                incident_id: row.incident_id,
                author_id: row.author_id,
                author_name: author
                    .map(|(email, full_name)| {
                        if full_name.is_empty() {
                            email.clone()
                        } else {
                            full_name.clone()
                        }
                    })
                    .unwrap_or_else(|| "?".to_string()),
                author_email: author.map(|(email, _)| email.clone()),
                body: if deleted {
                    String::new()
                } else {
                    row.body.clone()
                },
                mentioned_user_ids: if deleted {
                    Vec::new()
                } else {
                    mentions.get(&row.id).cloned().unwrap_or_default()
                },
                edited_at: row.edited_at,
                is_deleted: deleted,
                created_at: row.created_at,
            }
        })
        .collect())
}

fn parse_comment_body(body: &axum::body::Bytes) -> Result<String, ApiError> {
    let body = parse_json_body(body)?;
    as_object(&body)?;
    let text = req_string_len(&body, "body", 1, 4000)?;
    if text.trim().is_empty() {
        return Err(validation_error(
            loc("body"),
            "body cannot be blank",
            "value_error",
        ));
    }
    Ok(text)
}

fn check_cap(body: &str) -> Result<(), ApiError> {
    check_mention_cap(&parse_mention_ids(body))
}

async fn replace_mentions(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    org_id: i32,
    comment_id: i32,
    user_ids: &[i32],
) -> Result<(), ApiError> {
    sqlx::query("DELETE FROM incident_comment_mentions WHERE comment_id = $1")
        .bind(comment_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    for user_id in user_ids {
        sqlx::query(
            "INSERT INTO incident_comment_mentions (comment_id, org_id, mentioned_user_id) \
             VALUES ($1, $2, $3)",
        )
        .bind(comment_id)
        .bind(org_id)
        .bind(user_id)
        .execute(&mut **tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    }
    Ok(())
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}/comments",
    operation_id = "list_incident_comments",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List incident comments", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_incident_comments(
    State(state): State<Arc<AppState>>,
    Query(params): Query<std::collections::HashMap<String, String>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Json<IncidentCommentListResponse>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let incident = get_org_incident(pool, org_id, incident_id).await?;
    let limit = query_int(&params, "limit", 50, 1, 200)?;
    let offset = query_int(&params, "offset", 0, 0, i32::MAX)?;
    let total: i64 = sqlx::query_scalar(
        "SELECT COUNT(*) FROM incident_comments WHERE incident_id = $1 AND org_id = $2",
    )
    .bind(incident.id)
    .bind(org_id)
    .fetch_one(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let rows = sqlx::query_as::<_, CommentRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {COMMENT_COLUMNS} FROM incident_comments \
         WHERE incident_id = $1 AND org_id = $2 ORDER BY created_at, id \
         LIMIT $3 OFFSET $4"
    )))
    .bind(incident.id)
    .bind(org_id)
    .bind(limit)
    .bind(offset)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let items = comment_reads(pool, &rows).await?;
    Ok(Json(IncidentCommentListResponse {
        items,
        total,
        limit,
        offset,
    }))
}

#[utoipa::path(
    post,
    path = "/api/v1/incidents/{incident_id}/comments",
    operation_id = "create_incident_comment",
    params(
        ("incident_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Create incident comment request"),
    responses(
        (status = 201, description = "Create incident comment", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn create_incident_comment(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
    body: axum::body::Bytes,
) -> Result<(StatusCode, Json<IncidentCommentRead>), ApiError> {
    require_writer(&membership).await?;
    require_human(&membership.principal)?;
    let pool = state.require_pool()?;
    let text = parse_comment_body(&body)?;
    let org_id = membership.membership.org_id;
    get_org_incident(pool, org_id, incident_id).await?;
    let mut tx = begin(pool).await?;
    let row = insert_incident_comment_in_tx(
        &mut tx,
        pool,
        org_id,
        actor_id(&membership.principal),
        incident_id,
        &text,
        audit_ip(&headers, peer, &state).as_deref(),
        false,
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // Mention email is best-effort worker-side mail; skipped here.
    let reads = comment_reads(pool, std::slice::from_ref(&row)).await?;
    Ok((StatusCode::CREATED, Json(reads.into_iter().next().unwrap())))
}

/// Shared write path for incident comment creation, used by the form
/// handler and the copilot `post_incident_comment` intent. `actor`
/// is `Some(user_id)` for JWT callers and `None` for API keys, whose
/// rows are attributed through the audit log / command row instead.
/// `copilot` marks the `incident_comment.create` audit entry with
/// `"copilot": true` so the agent-authored row stays distinguishable
/// from operator posts (form path keeps byte-identical metadata).
/// The incident is looked up org-scoped by the caller before the
/// transaction begins.
#[allow(clippy::too_many_arguments)]
pub(crate) async fn insert_incident_comment_in_tx(
    tx: &mut sqlx::Transaction<'_, sqlx::Postgres>,
    pool: &sqlx::PgPool,
    org_id: i32,
    actor: Option<i32>,
    incident_id: i32,
    text: &str,
    ip: Option<&str>,
    copilot: bool,
) -> Result<CommentRow, ApiError> {
    check_cap(text)?;
    let mentioned = resolve_mentions(pool, org_id, actor, &parse_mention_ids(text)).await?;
    let row = sqlx::query_as::<_, CommentRow>(sqlx::AssertSqlSafe(format!(
        "INSERT INTO incident_comments (org_id, incident_id, author_id, body) \
         VALUES ($1, $2, $3, $4) RETURNING {COMMENT_COLUMNS}"
    )))
    .bind(org_id)
    .bind(incident_id)
    .bind(actor)
    .bind(text)
    .fetch_one(&mut **tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    replace_mentions(&mut *tx, org_id, row.id, &mentioned).await?;
    let mut metadata = json!({
        "incident_id": incident_id,
        "mentioned_user_ids": mentioned,
    });
    if copilot {
        metadata["copilot"] = json!(true);
    }
    record_audit(
        &mut **tx,
        org_id,
        "incident_comment.create",
        "incident_comment",
        Some(&row.id.to_string()),
        actor,
        Some(&metadata),
        ip,
    )
    .await?;
    Ok(row)
}

#[utoipa::path(
    patch,
    path = "/api/v1/incidents/{incident_id}/comments/{comment_id}",
    operation_id = "patch_incident_comment",
    params(
        ("incident_id" = i32, Path),
        ("comment_id" = i32, Path),
    ),
    request_body(content = serde_json::Value, description = "Patch incident comment request"),
    responses(
        (status = 200, description = "Patch incident comment", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn patch_incident_comment(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path((incident_id, comment_id)): Path<(i32, i32)>,
    body: axum::body::Bytes,
) -> Result<Json<IncidentCommentRead>, ApiError> {
    require_writer(&membership).await?;
    require_human(&membership.principal)?;
    let pool = state.require_pool()?;
    let text = parse_comment_body(&body)?;
    let org_id = membership.membership.org_id;
    let incident = get_org_incident(pool, org_id, incident_id).await?;
    let comment = get_org_comment(pool, org_id, incident.id, comment_id).await?;
    if comment.author_id != membership.membership.user_id {
        return Err(ApiError::forbidden("Only the author may edit this comment"));
    }
    check_cap(&text)?;
    let mentioned = resolve_mentions(
        pool,
        org_id,
        membership.membership.user_id,
        &parse_mention_ids(&text),
    )
    .await?;

    let mut tx = begin(pool).await?;
    let row = sqlx::query_as::<_, CommentRow>(sqlx::AssertSqlSafe(format!(
        "UPDATE incident_comments SET body = $1, edited_at = now() \
         WHERE id = $2 RETURNING {COMMENT_COLUMNS}"
    )))
    .bind(&text)
    .bind(comment.id)
    .fetch_one(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    replace_mentions(&mut tx, org_id, row.id, &mentioned).await?;
    record_audit(
        &mut *tx,
        org_id,
        "incident_comment.edit",
        "incident_comment",
        Some(&row.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "incident_id": incident.id,
            "mentioned_user_ids": mentioned,
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    // Mention email is best-effort worker-side mail; skipped here.
    let reads = comment_reads(pool, std::slice::from_ref(&row)).await?;
    Ok(Json(reads.into_iter().next().unwrap()))
}

#[utoipa::path(
    delete,
    path = "/api/v1/incidents/{incident_id}/comments/{comment_id}",
    operation_id = "delete_incident_comment",
    params(
        ("incident_id" = i32, Path),
        ("comment_id" = i32, Path),
    ),
    responses(
        (status = 204, description = "Delete incident comment"),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn delete_incident_comment(
    State(state): State<Arc<AppState>>,
    ConnectInfo(peer): ConnectInfo<SocketAddr>,
    headers: HeaderMap,
    membership: CurrentMembership,
    Path((incident_id, comment_id)): Path<(i32, i32)>,
) -> Result<StatusCode, ApiError> {
    require_writer(&membership).await?;
    require_human(&membership.principal)?;
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let incident = get_org_incident(pool, org_id, incident_id).await?;
    let comment = get_org_comment(pool, org_id, incident.id, comment_id).await?;
    if comment.author_id != membership.membership.user_id && membership.membership.role != "owner" {
        return Err(ApiError::forbidden(
            "Only the author or an owner may delete this comment",
        ));
    }
    let mut tx = begin(pool).await?;
    sqlx::query("UPDATE incident_comments SET deleted_at = now() WHERE id = $1")
        .bind(comment.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    sqlx::query("DELETE FROM incident_comment_mentions WHERE comment_id = $1")
        .bind(comment.id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org_id,
        "incident_comment.delete",
        "incident_comment",
        Some(&comment.id.to_string()),
        actor_id(&membership.principal),
        Some(&json!({
            "incident_id": incident.id,
            "mentioned_user_ids": Vec::<i32>::new(),
        })),
        audit_ip(&headers, peer, &state).as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}
