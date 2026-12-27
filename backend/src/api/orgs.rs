//! Organization endpoints, ported from `backend/app/api/v1/orgs.py`:
//! current-org read, writer-only org settings patch (billing-owned
//! `plan`/`max_monitors` rejected as extra fields), member roster with
//! token-free pending invites, invite creation, and member removal.
//! Seat-quantity sync after removal is a Stripe side effect Python
//! runs best-effort post-commit; Rust has no Stripe client, so it is
//! omitted exactly as in `auth.rs`.
//!
//! Invite tokens are stored as SHA-256 digests and returned exactly
//! once, in the creation response. Re-inviting an expired mailbox
//! supersedes the expired row instead of deleting it, matching the
//! partial unique index `uq_org_invite_pending`.

use std::net::SocketAddr;
use std::sync::Arc;

use axum::{
    body::Bytes,
    extract::{ConnectInfo, Extension, Path, State},
    http::{HeaderMap, StatusCode},
    Json,
};
use chrono::{DateTime, Duration, Utc};
use serde::{Deserialize, Serialize};
use serde_json::{json, Value};
use sqlx::FromRow;
use utoipa::ToSchema;

use crate::api::audit::record_audit;
use crate::api::auth_common::{actor_id, begin, is_unique_violation, request_client_ip};
use crate::api::auth_me::OrgRead;
use crate::api::deps::{fetch_org, require_human, require_role, CurrentMembership, OrgRow};
use crate::api::validation::{
    as_object, field_present, opt_string, parse_json_body, req_email, validation_error,
};
use crate::core::security::{generate_invite_token, hash_token};
use crate::error::ApiError;
use crate::state::AppState;

const INVITE_TTL_DAYS: i64 = 7;

pub fn org_read(org: &OrgRow) -> OrgRead {
    OrgRead {
        id: org.id,
        name: org.name.clone(),
        slug: org.slug.clone(),
        plan: org.plan.clone(),
        max_monitors: org.max_monitors,
        brand_color: org.brand_color.clone(),
        logo_url: org.logo_url.clone(),
        announcement_banner: org.announcement_banner.clone(),
        created_at: org.created_at,
    }
}

#[utoipa::path(
    get,
    path = "/api/v1/orgs/current",
    operation_id = "get_current_organization",
    responses(
        (status = 200, description = "Current organization", body = OrgRead),
        (status = 401, description = "Unauthorized"),
        (status = 404, description = "Organization not found"),
    ),
)]
pub async fn get_current(
    State(state): State<Arc<AppState>>,
    CurrentMembership { membership, .. }: CurrentMembership,
) -> Result<Json<OrgRead>, ApiError> {
    Ok(Json(org_read(&fetch_org(&state, membership.org_id).await?)))
}

fn loc(field: &str) -> Vec<Value> {
    vec![json!("body"), json!(field)]
}

fn reject_unknown_fields(body: &Value) -> Result<(), ApiError> {
    let allowed = ["name", "brand_color", "logo_url", "announcement_banner"];
    for key in as_object(body)?.keys() {
        if !allowed.contains(&key.as_str()) {
            return Err(validation_error(
                loc(key),
                "Extra inputs are not allowed",
                "extra_forbidden",
            ));
        }
    }
    Ok(())
}

fn validate_brand_color(value: &str) -> Result<(), ApiError> {
    let digits = value.strip_prefix('#').unwrap_or(value);
    let ok = value.chars().count() <= 7
        && digits.len() == 6
        && digits.chars().all(|c| c.is_ascii_hexdigit());
    if ok {
        Ok(())
    } else {
        Err(validation_error(
            loc("brand_color"),
            "String should match pattern '^#?[0-9a-fA-F]{6}$'",
            "string_pattern_mismatch",
        ))
    }
}

#[utoipa::path(
    patch,
    path = "/api/v1/orgs/current",
    operation_id = "update_current_organization",
    request_body(content = serde_json::Value, description = "OrgUpdateRequest"),
    responses(
        (status = 200, description = "Updated organization", body = OrgRead),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin, or API-key principal"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn update_current(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body_bytes: Bytes,
) -> Result<Json<OrgRead>, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    require_human(&principal)?;
    let body = parse_json_body(&body_bytes)?;
    reject_unknown_fields(&body)?;

    let mut fields: Vec<&str> = Vec::new();
    let mut name: Option<String> = None;
    let mut brand_color: Option<Option<String>> = None;
    let mut logo_url: Option<Option<String>> = None;
    let mut announcement_banner: Option<Option<String>> = None;

    if field_present(&body, "name") {
        fields.push("name");
        let value = opt_string(&body, "name", Some(120))?;
        match value {
            None => {
                return Err(validation_error(
                    loc("name"),
                    "name cannot be null",
                    "value_error",
                ))
            }
            Some(s) if s.is_empty() => {
                return Err(validation_error(
                    loc("name"),
                    "String should have at least 1 character",
                    "string_too_short",
                ))
            }
            Some(s) => name = Some(s),
        }
    }
    if field_present(&body, "brand_color") {
        fields.push("brand_color");
        let value = opt_string(&body, "brand_color", Some(7))?;
        brand_color = Some(match value.as_deref() {
            None => None,
            Some(raw) => {
                let trimmed = raw.trim();
                if trimmed.is_empty() {
                    None
                } else {
                    validate_brand_color(trimmed)?;
                    Some(if trimmed.starts_with('#') {
                        trimmed.to_string()
                    } else {
                        format!("#{trimmed}")
                    })
                }
            }
        });
    }
    if field_present(&body, "logo_url") {
        fields.push("logo_url");
        let value = opt_string(&body, "logo_url", Some(2048))?;
        logo_url = Some(match value.as_deref() {
            None => None,
            Some(raw) if raw.trim().is_empty() => None,
            Some(raw) => Some(crate::api::validation::require_http_url("logo_url", raw)?),
        });
    }
    if field_present(&body, "announcement_banner") {
        fields.push("announcement_banner");
        let value = opt_string(&body, "announcement_banner", Some(280))?;
        announcement_banner = Some(
            value
                .map(|v| v.trim().to_string())
                .filter(|v| !v.is_empty()),
        );
    }

    let pool = state.require_pool()?;
    let mut org = fetch_org(&state, membership.org_id).await?;
    if let Some(new_name) = name {
        org.name = new_name;
    }
    if let Some(new) = brand_color {
        org.brand_color = new;
    }
    if let Some(new) = logo_url {
        org.logo_url = new;
    }
    if let Some(new) = announcement_banner {
        org.announcement_banner = new;
    }
    fields.sort_unstable();
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    sqlx::query(
        "UPDATE organizations SET name = $2, brand_color = $3, logo_url = $4, \
         announcement_banner = $5 WHERE id = $1",
    )
    .bind(org.id)
    .bind(&org.name)
    .bind(&org.brand_color)
    .bind(&org.logo_url)
    .bind(&org.announcement_banner)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        org.id,
        "org.update",
        "organization",
        Some(&org.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "fields": fields })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(Json(org_read(&org)))
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct MemberRead {
    pub id: i32,
    pub email: String,
    pub full_name: String,
    pub role: String,
    pub joined_at: Option<DateTime<Utc>>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct PendingInviteRead {
    pub id: i32,
    pub org_id: i32,
    pub email: String,
    pub role: String,
    pub expires_at: DateTime<Utc>,
    pub accepted_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct OrgMembersResponse {
    pub members: Vec<MemberRead>,
    pub pending_invites: Vec<PendingInviteRead>,
}

#[derive(Debug, FromRow)]
struct MemberRow {
    id: i32,
    email: String,
    full_name: String,
    role: String,
    joined_at: Option<DateTime<Utc>>,
}

#[derive(Debug, FromRow)]
struct PendingInviteRow {
    id: i32,
    org_id: i32,
    email: String,
    role: String,
    expires_at: DateTime<Utc>,
    accepted_at: Option<DateTime<Utc>>,
    created_at: DateTime<Utc>,
}

#[utoipa::path(
    get,
    path = "/api/v1/orgs/members",
    operation_id = "list_org_members",
    responses(
        (status = 200, description = "Members and pending invites", body = OrgMembersResponse),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "API-key principal"),
    ),
)]
pub async fn list_members(
    State(state): State<Arc<AppState>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
) -> Result<Json<OrgMembersResponse>, ApiError> {
    require_human(&principal)?;
    let pool = state.require_pool()?;
    let members = sqlx::query_as::<_, MemberRow>(
        "SELECT u.id, u.email, u.full_name, m.role, m.created_at AS joined_at \
         FROM memberships m JOIN users u ON u.id = m.user_id \
         WHERE m.org_id = $1 ORDER BY m.id",
    )
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    let invites = sqlx::query_as::<_, PendingInviteRow>(
        "SELECT id, org_id, email, role, expires_at, accepted_at, created_at \
         FROM org_invites WHERE org_id = $1 AND accepted_at IS NULL \
         AND superseded_at IS NULL AND expires_at > now() ORDER BY id",
    )
    .bind(membership.org_id)
    .fetch_all(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    Ok(Json(OrgMembersResponse {
        members: members
            .into_iter()
            .map(|r| MemberRead {
                id: r.id,
                email: r.email,
                full_name: r.full_name,
                role: r.role,
                joined_at: r.joined_at,
            })
            .collect(),
        pending_invites: invites
            .into_iter()
            .map(|r| PendingInviteRead {
                id: r.id,
                org_id: r.org_id,
                email: r.email,
                role: r.role,
                expires_at: r.expires_at,
                accepted_at: r.accepted_at,
                created_at: r.created_at,
            })
            .collect(),
    }))
}

#[derive(Debug, Serialize, Deserialize, ToSchema)]
pub struct InviteRead {
    pub id: i32,
    pub org_id: i32,
    pub email: String,
    pub role: String,
    pub token: String,
    pub expires_at: DateTime<Utc>,
    pub accepted_at: Option<DateTime<Utc>>,
    pub created_at: DateTime<Utc>,
}

#[derive(Debug, FromRow)]
struct NewInviteRow {
    id: i32,
    created_at: DateTime<Utc>,
}

#[utoipa::path(
    post,
    path = "/api/v1/orgs/invites",
    operation_id = "create_invite",
    request_body(content = serde_json::Value, description = "InviteCreateRequest"),
    responses(
        (status = 201, description = "Invite (token shown once)", body = InviteRead),
        (status = 400, description = "Email is already a member"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin, or API-key principal"),
        (status = 409, description = "A pending invite for this email already exists"),
        (status = 422, description = "Validation error"),
    ),
)]
pub async fn create_invite(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    body_bytes: Bytes,
) -> Result<(StatusCode, Json<InviteRead>), ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    require_human(&principal)?;
    let body = parse_json_body(&body_bytes)?;
    let email = req_email(&body, "email")?;
    let role = match opt_string(&body, "role", Some(20))? {
        None => "member".to_string(),
        Some(r) if r == "admin" || r == "member" => r,
        Some(_) => {
            return Err(validation_error(
                loc("role"),
                "Input should be 'admin' or 'member'",
                "enum",
            ))
        }
    };
    let pool = state.require_pool()?;
    let existing_member: Option<i32> = sqlx::query_scalar(
        "SELECT m.id FROM memberships m JOIN users u ON u.id = m.user_id \
         WHERE m.org_id = $1 AND lower(u.email) = $2 LIMIT 1",
    )
    .bind(membership.org_id)
    .bind(&email)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if existing_member.is_some() {
        return Err(ApiError::BadRequest(
            "User is already a member of this organization".to_string(),
        ));
    }
    let pending_live: Option<i32> = sqlx::query_scalar(
        "SELECT id FROM org_invites WHERE org_id = $1 AND lower(email) = $2 \
         AND accepted_at IS NULL AND superseded_at IS NULL AND expires_at > now() LIMIT 1",
    )
    .bind(membership.org_id)
    .bind(&email)
    .fetch_optional(pool)
    .await
    .map_err(|_| ApiError::Internal)?;
    if pending_live.is_some() {
        return Err(ApiError::conflict(
            "A pending invite for this email already exists",
        ));
    }

    let raw_token = generate_invite_token();
    let expires_at = Utc::now() + Duration::days(INVITE_TTL_DAYS);
    let mut tx = begin(pool).await?;
    sqlx::query(
        "UPDATE org_invites SET superseded_at = now() WHERE org_id = $1 \
         AND lower(email) = $2 AND accepted_at IS NULL AND superseded_at IS NULL \
         AND expires_at <= now()",
    )
    .bind(membership.org_id)
    .bind(&email)
    .execute(&mut *tx)
    .await
    .map_err(|_| ApiError::Internal)?;
    let inserted = sqlx::query_as::<_, NewInviteRow>(
        "INSERT INTO org_invites (org_id, email, role, token, expires_at) \
         VALUES ($1, $2, $3, $4, $5) RETURNING id, created_at",
    )
    .bind(membership.org_id)
    .bind(&email)
    .bind(&role)
    .bind(hash_token(&raw_token))
    .bind(expires_at)
    .fetch_one(&mut *tx)
    .await;
    let created = match inserted {
        Ok(row) => row,
        Err(err) if is_unique_violation(&err) => {
            drop(tx);
            let winner: Option<i32> = sqlx::query_scalar(
                "SELECT id FROM org_invites WHERE org_id = $1 AND lower(email) = $2 \
                 AND accepted_at IS NULL AND superseded_at IS NULL \
                 AND expires_at > now() LIMIT 1",
            )
            .bind(membership.org_id)
            .bind(&email)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
            return if winner.is_some() {
                Err(ApiError::conflict(
                    "A pending invite for this email already exists",
                ))
            } else {
                Err(ApiError::Internal)
            };
        }
        Err(_) => return Err(ApiError::Internal),
    };
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    record_audit(
        &mut *tx,
        membership.org_id,
        "invite.create",
        "invite",
        Some(&created.id.to_string()),
        actor_id(&principal),
        Some(&json!({ "email": email, "role": role })),
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok((
        StatusCode::CREATED,
        Json(InviteRead {
            id: created.id,
            org_id: membership.org_id,
            email,
            role,
            token: raw_token,
            expires_at,
            accepted_at: None,
            created_at: created.created_at,
        }),
    ))
}

#[utoipa::path(
    delete,
    path = "/api/v1/orgs/members/{user_id}",
    operation_id = "remove_org_member",
    params(
        ("user_id" = i32, Path, description = "Member user id"),
    ),
    responses(
        (status = 204, description = "Member removed"),
        (status = 400, description = "Cannot remove yourself or an owner"),
        (status = 401, description = "Unauthorized"),
        (status = 403, description = "Requires role: owner, admin, or API-key principal"),
        (status = 404, description = "Member not found"),
    ),
)]
pub async fn remove_member(
    State(state): State<Arc<AppState>>,
    headers: HeaderMap,
    peer: Option<Extension<ConnectInfo<SocketAddr>>>,
    CurrentMembership {
        principal,
        membership,
    }: CurrentMembership,
    Path(user_id): Path<i32>,
) -> Result<StatusCode, ApiError> {
    require_role(&membership, &["owner", "admin"])?;
    require_human(&principal)?;
    let pool = state.require_pool()?;
    let row: Option<(i32, String)> =
        sqlx::query_as("SELECT id, role FROM memberships WHERE user_id = $1 AND org_id = $2")
            .bind(user_id)
            .bind(membership.org_id)
            .fetch_optional(pool)
            .await
            .map_err(|_| ApiError::Internal)?;
    let Some((membership_id, role)) = row else {
        return Err(ApiError::not_found("Member not found"));
    };
    let actor = principal
        .human_user()
        .ok_or_else(|| ApiError::forbidden("API keys cannot access this endpoint"))?;
    if user_id == actor.id {
        return Err(ApiError::bad_request("You cannot remove yourself"));
    }
    if role == "owner" {
        return Err(ApiError::bad_request("An owner cannot be removed"));
    }
    let ip = request_client_ip(
        &headers,
        peer.map(|ext| ext.0 .0),
        &state.config.trusted_proxy_hosts,
    );
    let mut tx = begin(pool).await?;
    sqlx::query("DELETE FROM memberships WHERE id = $1")
        .bind(membership_id)
        .execute(&mut *tx)
        .await
        .map_err(|_| ApiError::Internal)?;
    record_audit(
        &mut *tx,
        membership.org_id,
        "member.remove",
        "membership",
        Some(&membership_id.to_string()),
        Some(actor.id),
        None,
        ip.as_deref(),
    )
    .await?;
    tx.commit().await.map_err(|_| ApiError::Internal)?;
    Ok(StatusCode::NO_CONTENT)
}
