//! Utoipa OpenAPI document for the routes this crate serves.
//!
//! This is report-only until Phase 9 (plan §5.3): the golden
//! `docs/openapi.json` stays byte-stable and is owned by the Python
//! app. The document exists so Phase 2+ ports can diff their routes
//! against the Python contract before cutover. Nothing serves it yet —
//! `GET /openapi.json` is not routed.

use utoipa::openapi::security::{HttpAuthScheme, HttpBuilder, SecurityScheme};
use utoipa::{Modify, OpenApi};

use crate::api::auth_me::{MeResponse, OrgRead, UserOrgRead, UserRead};
use crate::api::health::{Components, HealthResponse, ReadyResponse};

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
        crate::api::auth_me::orgs
    ),
    components(schemas(
        HealthResponse, Components, ReadyResponse,
        UserRead, OrgRead, MeResponse, UserOrgRead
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
        ] {
            assert!(
                paths.iter().any(|p| **p == expected),
                "missing path {expected}"
            );
        }
        assert_eq!(paths.len(), 5);
    }
}
