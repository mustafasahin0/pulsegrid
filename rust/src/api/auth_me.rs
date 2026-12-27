//! First migrated read slice: `GET /api/v1/auth/me` and
//! `GET /api/v1/auth/orgs`, ported from `backend/app/api/v1/auth.py`.
//!
//! Dependency order mirrors Python: principal → membership →
//! human-principal gate. API keys therefore get the same 403 on both
//! routes. `/me` reports `mfa_enabled` only when a confirmed TOTP
//! secret row exists; `/orgs` lists every org the caller belongs to,
//! ordered by membership id.

use std::sync::Arc;

use axum::{extract::State, Json};
use chrono::{DateTime, Utc};
use serde::Serialize;
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::deps::{fetch_org, require_human, CurrentMembership, CurrentUser};
use crate::error::ApiError;
use crate::state::AppState;

#[derive(Debug, Serialize, ToSchema)]
pub struct UserRead {
    pub id: i32,
    pub email: String,
    pub full_name: String,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct OrgRead {
    pub id: i32,
    pub name: String,
    pub slug: String,
    pub plan: String,
    pub max_monitors: i32,
    pub brand_color: Option<String>,
    pub logo_url: Option<String>,
    pub announcement_banner: Option<String>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct MeResponse {
    pub user: UserRead,
    pub organization: OrgRead,
    pub role: String,
    pub mfa_enabled: bool,
}

#[derive(Debug, Serialize, ToSchema)]
pub struct UserOrgRead {
    pub organization: OrgRead,
    pub role: String,
}

#[derive(Debug, FromRow)]
struct OrgWithRole {
    pub id: i32,
    pub name: String,
    pub slug: String,
    pub plan: String,
    pub max_monitors: i32,
    pub brand_color: Option<String>,
    pub logo_url: Option<String>,
    pub announcement_banner: Option<String>,
    pub created_at: DateTime<Utc>,
    pub role: String,
}

#[utoipa::path(
    get,
    path = "/api/v1/auth/me",
    tag = "auth",
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
    responses(
        (status = 200, description = "Current user, org, and role", body = MeResponse),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "API-key principal or wrong org"),
        (status = 400, description = "User has no organization membership")
    )
)]
pub async fn me(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<MeResponse>, ApiError> {
    require_human(&principal)?;
    let user = principal
        .human_user()
        .expect("require_human guarantees a human principal");
    let org = fetch_org(&state, membership.org_id).await?;
    let mfa_enabled = {
        let pool = state.require_pool()?;
        sqlx::query_scalar::<_, Option<i32>>(
            "SELECT 1 FROM user_totp_secrets \
             WHERE user_id = $1 AND confirmed_at IS NOT NULL LIMIT 1",
        )
        .bind(user.id)
        .fetch_optional(pool)
        .await
        .map_err(|_| ApiError::Internal)?
        .is_some()
    };
    Ok(Json(MeResponse {
        user: UserRead {
            id: user.id,
            email: user.email.clone(),
            full_name: user.full_name.clone(),
        },
        organization: OrgRead {
            id: org.id,
            name: org.name,
            slug: org.slug,
            plan: org.plan,
            max_monitors: org.max_monitors,
            brand_color: org.brand_color,
            logo_url: org.logo_url,
            announcement_banner: org.announcement_banner,
            created_at: org.created_at,
        },
        role: membership.role,
        mfa_enabled,
    }))
}

#[utoipa::path(
    get,
    path = "/api/v1/auth/orgs",
    tag = "auth",
    security(("bearer_auth" = []), ("ApiKeyHeader" = [])),
    responses(
        (status = 200, description = "Organizations the caller belongs to", body = Vec<UserOrgRead>),
        (status = 401, description = "Unauthenticated"),
        (status = 403, description = "API-key principal")
    )
)]
pub async fn orgs(
    State(state): State<Arc<AppState>>,
    CurrentUser(principal): CurrentUser,
) -> Result<Json<Vec<UserOrgRead>>, ApiError> {
    require_human(&principal)?;
    let user = principal
        .human_user()
        .expect("require_human guarantees a human principal");
    let pool = state.require_pool()?;
    let rows = sqlx::query_as::<_, OrgWithRole>(
        "SELECT o.id, o.name, o.slug, o.plan, o.max_monitors, o.brand_color, \
         o.logo_url, o.announcement_banner, o.created_at, m.role \
         FROM organizations o \
         JOIN memberships m ON m.org_id = o.id \
         WHERE m.user_id = $1 ORDER BY m.id",
    )
    .bind(user.id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(
        rows.into_iter()
            .map(|row| UserOrgRead {
                organization: OrgRead {
                    id: row.id,
                    name: row.name,
                    slug: row.slug,
                    plan: row.plan,
                    max_monitors: row.max_monitors,
                    brand_color: row.brand_color,
                    logo_url: row.logo_url,
                    announcement_banner: row.announcement_banner,
                    created_at: row.created_at,
                },
                role: row.role,
            })
            .collect(),
    ))
}
