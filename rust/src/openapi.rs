//! Utoipa OpenAPI document for the routes this crate serves.
//!
//! This is report-only until Phase 9 (plan §5.3): the golden
//! `docs/openapi.json` stays byte-stable and is owned by the Python
//! app. The document exists so Phase 2+ ports can diff their routes
//! against the Python contract before cutover. Nothing serves it yet —
//! `GET /openapi.json` is not routed.

use utoipa::openapi::security::{HttpAuthScheme, HttpBuilder, SecurityScheme};
use utoipa::{Modify, OpenApi};

use crate::api::api_keys::{ApiKeyCreated, ApiKeyRead};
use crate::api::audit::{AuditLogListResponse, AuditLogRead};
use crate::api::auth::{LoginChallengeResponse, LoginResponse, TokenPair};
use crate::api::auth_me::{MeResponse, OrgRead, UserOrgRead, UserRead};
use crate::api::health::{Components, HealthResponse, ReadyResponse};
use crate::api::orgs::{InviteRead, MemberRead, OrgMembersResponse, PendingInviteRead};

#[derive(OpenApi)]
#[openapi(
    info(
        title = "PulseGrid API (Rust)",
        version = "0.1.0",
        description = "Rust backend — migrated routes only (report-only until Phase 9)."
    ),
    paths(
        crate::api::health::health,
        crate::api::health::ready,
        crate::api::health::metrics,
        crate::api::auth_me::me,
        crate::api::auth_me::orgs,
        crate::api::auth::register,
        crate::api::auth::login,
        crate::api::auth::refresh,
        crate::api::auth::accept_invite,
        crate::api::orgs::get_current,
        crate::api::orgs::update_current,
        crate::api::orgs::list_members,
        crate::api::orgs::create_invite,
        crate::api::orgs::remove_member,
        crate::api::api_keys::list_api_keys,
        crate::api::api_keys::create_api_key,
        crate::api::api_keys::delete_api_key,
        crate::api::audit::list_audit_logs
    ),
    components(schemas(
        HealthResponse, Components, ReadyResponse,
        UserRead, OrgRead, MeResponse, UserOrgRead,
        TokenPair, LoginResponse, LoginChallengeResponse,
        MemberRead, PendingInviteRead, OrgMembersResponse, InviteRead,
        ApiKeyRead, ApiKeyCreated,
        AuditLogRead, AuditLogListResponse
    )),
    modifiers(&SecurityAddon)
)]
pub struct ApiDoc;

struct SecurityAddon;

impl Modify for SecurityAddon {
    fn modify(&self, openapi: &mut utoipa::openapi::OpenApi) {
        if let Some(components) = openapi.components.as_mut() {
            components.add_security_scheme(
                "bearer_auth",
                SecurityScheme::Http(
                    HttpBuilder::new()
                        .scheme(HttpAuthScheme::Bearer)
                        .bearer_format("JWT")
                        .description(Some("HS256 access token issued by POST /api/v1/auth/login"))
                        .build(),
                ),
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn openapi_covers_all_migrated_routes() {
        let doc = ApiDoc::openapi();
        let paths = doc.paths.paths.keys().collect::<Vec<_>>();
        for expected in [
            "/api/health",
            "/api/ready",
            "/api/metrics",
            "/api/v1/auth/me",
            "/api/v1/auth/orgs",
            "/api/v1/auth/register",
            "/api/v1/auth/login",
            "/api/v1/auth/refresh",
            "/api/v1/auth/accept-invite",
            "/api/v1/orgs/current",
            "/api/v1/orgs/members",
            "/api/v1/orgs/members/{user_id}",
            "/api/v1/orgs/invites",
            "/api/v1/api-keys",
            "/api/v1/api-keys/{key_id}",
            "/api/v1/audit-logs",
        ] {
            assert!(
                paths.iter().any(|p| **p == expected),
                "missing path {expected}"
            );
        }
        assert_eq!(paths.len(), 16);
    }
}
