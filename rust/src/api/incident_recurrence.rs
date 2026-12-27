//! Recurring incidents (V11.2): similar-incident lookup & clusters,
//! ported from `backend/app/api/v1/incident_recurrence.py`.
//!
//! Read-only for every org member; every query is scoped to the
//! caller's org, so another org's rows 404 rather than leak. Ranking
//! mirrors Python exactly: exact fingerprint matches (group 0) first,
//! then title-token Jaccard similarity (group 1), zero-similarity
//! rows dropped (#378), stable sort by `(group, -similarity)` over
//! newest-first fetches so recency breaks ties, top 5. Both candidate
//! sources are bounded: fingerprint matches under
//! `SIMILAR_FP_GROUP_CAP`, the Jaccard pool under `SIMILAR_CANDIDATE_CAP`
//! (#197, #338).

use std::collections::HashMap;
use std::sync::Arc;

use axum::{
    extract::{Path, Query, State},
    Json,
};
use chrono::{DateTime, Duration, Utc};
use serde::Serialize;
use sqlx::FromRow;

use crate::api::deps::CurrentMembership;
use crate::api::incidents::{get_org_incident, incident_read, IncidentRow, INCIDENT_COLUMNS};
use crate::api::monitors::query_int;
use crate::core::recurrence::title_similarity;
use crate::error::ApiError;
use crate::state::AppState;

const SIMILAR_LIMIT: usize = 5;
const SIMILAR_CANDIDATE_CAP: i32 = 500;
const SIMILAR_FP_GROUP_CAP: i32 = 500;
const DEFAULT_CLUSTER_DAYS: i32 = 90;

const CLUSTER_COLUMNS: &str = "id, org_id, fingerprint, title, occurrence_count, \
     first_seen, last_seen";

#[derive(Debug, Clone, FromRow)]
struct ClusterRow {
    id: i32,
    org_id: i32,
    fingerprint: String,
    title: String,
    occurrence_count: i32,
    first_seen: DateTime<Utc>,
    last_seen: DateTime<Utc>,
}

#[derive(Serialize)]
pub(crate) struct IncidentClusterRead {
    id: i32,
    org_id: i32,
    fingerprint: String,
    title: String,
    occurrence_count: i32,
    first_seen: DateTime<Utc>,
    last_seen: DateTime<Utc>,
}

#[derive(Serialize)]
pub(crate) struct SimilarIncidentRead {
    incident: crate::api::incidents::IncidentRead,
    similarity: f64,
    same_fingerprint: bool,
}

fn cluster_read(row: &ClusterRow) -> IncidentClusterRead {
    IncidentClusterRead {
        id: row.id,
        org_id: row.org_id,
        fingerprint: row.fingerprint.clone(),
        title: row.title.clone(),
        occurrence_count: row.occurrence_count,
        first_seen: row.first_seen,
        last_seen: row.last_seen,
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/incidents/{incident_id}/similar",
    operation_id = "list_similar_incidents",
    params(
        ("incident_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "List similar incidents", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_similar_incidents(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(incident_id): Path<i32>,
) -> Result<Json<Vec<SimilarIncidentRead>>, ApiError> {
    let pool = state.require_pool()?;
    let org_id = membership.membership.org_id;
    let incident = get_org_incident(pool, org_id, incident_id).await?;

    // Group 0: exact fingerprint matches, newest first under the cost
    // cap. The similarity sort + top-5 slice happen after the fetch.
    let mut ranked: Vec<(i32, f64, f64, IncidentRow)> = Vec::new();
    if let Some(fingerprint) = &incident.fingerprint {
        let fp_matches = sqlx::query_as::<_, IncidentRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {INCIDENT_COLUMNS} FROM incidents \
             WHERE org_id = $1 AND fingerprint = $2 AND id != $3 \
             ORDER BY started_at DESC LIMIT $4"
        )))
        .bind(org_id)
        .bind(fingerprint)
        .bind(incident.id)
        .bind(SIMILAR_FP_GROUP_CAP)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?;
        for candidate in fp_matches {
            let similarity = title_similarity(&incident.title, &candidate.title);
            if similarity <= 0.0 {
                continue;
            }
            ranked.push((0, -similarity, similarity, candidate));
        }
    }

    // Group 1: Jaccard pool of the most recent other incidents,
    // fingerprint matches excluded in SQL (NULL fingerprints kept).
    let candidates = if let Some(fingerprint) = &incident.fingerprint {
        sqlx::query_as::<_, IncidentRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {INCIDENT_COLUMNS} FROM incidents \
             WHERE org_id = $1 AND id != $2 \
             AND (fingerprint IS NULL OR fingerprint != $3) \
             ORDER BY started_at DESC LIMIT $4"
        )))
        .bind(org_id)
        .bind(incident.id)
        .bind(fingerprint)
        .bind(SIMILAR_CANDIDATE_CAP)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
    } else {
        sqlx::query_as::<_, IncidentRow>(sqlx::AssertSqlSafe(format!(
            "SELECT {INCIDENT_COLUMNS} FROM incidents \
             WHERE org_id = $1 AND id != $2 \
             ORDER BY started_at DESC LIMIT $3"
        )))
        .bind(org_id)
        .bind(incident.id)
        .bind(SIMILAR_CANDIDATE_CAP)
        .fetch_all(pool)
        .await
        .map_err(|_| ApiError::Internal)?
    };
    for candidate in candidates {
        let similarity = title_similarity(&incident.title, &candidate.title);
        if similarity <= 0.0 {
            continue;
        }
        ranked.push((1, -similarity, similarity, candidate));
    }

    // Stable sort: group 0 first, higher similarity first; both lists
    // were fetched newest-first, so recency breaks ties.
    ranked.sort_by(|a, b| {
        a.0.cmp(&b.0)
            .then_with(|| a.1.partial_cmp(&b.1).unwrap_or(std::cmp::Ordering::Equal))
    });
    Ok(Json(
        ranked
            .into_iter()
            .take(SIMILAR_LIMIT)
            .map(|(group, _neg, similarity, candidate)| SimilarIncidentRead {
                incident: incident_read(&candidate),
                similarity,
                same_fingerprint: group == 0,
            })
            .collect(),
    ))
}

#[utoipa::path(
    get,
    path = "/api/v1/incident-clusters",
    operation_id = "list_incident_clusters",
    responses(
        (status = 200, description = "List incident clusters", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn list_incident_clusters(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Query(params): Query<HashMap<String, String>>,
) -> Result<Json<Vec<IncidentClusterRead>>, ApiError> {
    let pool = state.require_pool()?;
    let days = query_int(&params, "days", DEFAULT_CLUSTER_DAYS, 1, 3650)?;
    let cutoff = Utc::now() - Duration::days(i64::from(days));
    let rows = sqlx::query_as::<_, ClusterRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {CLUSTER_COLUMNS} FROM incident_clusters \
         WHERE org_id = $1 AND last_seen >= $2 \
         ORDER BY occurrence_count DESC, last_seen DESC"
    )))
    .bind(membership.membership.org_id)
    .bind(cutoff)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(rows.iter().map(cluster_read).collect()))
}

#[utoipa::path(
    get,
    path = "/api/v1/incident-clusters/{cluster_id}",
    operation_id = "get_incident_cluster",
    params(
        ("cluster_id" = i32, Path),
    ),
    responses(
        (status = 200, description = "Get incident cluster", body = serde_json::Value),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Resource not found"),
    ),
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
)]
pub(crate) async fn get_incident_cluster(
    State(state): State<Arc<AppState>>,
    membership: CurrentMembership,
    Path(cluster_id): Path<i32>,
) -> Result<Json<IncidentClusterRead>, ApiError> {
    let pool = state.require_pool()?;
    let row = sqlx::query_as::<_, ClusterRow>(sqlx::AssertSqlSafe(format!(
        "SELECT {CLUSTER_COLUMNS} FROM incident_clusters \
         WHERE id = $1 AND org_id = $2"
    )))
    .bind(cluster_id)
    .bind(membership.membership.org_id)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?
    .ok_or_else(|| ApiError::not_found("Cluster not found"))?;
    Ok(Json(cluster_read(&row)))
}
