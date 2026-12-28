//! Router construction and middleware stack.
//!
//! Middleware order mirrors `backend/app/main.py`: request-id innermost,
//! rate limiting in the middle (auth prefix only), CORS outermost — so
//! 429s still carry CORS headers. Kept in the library crate (not
//! `main.rs`) so integration tests can drive the full stack.

use std::net::SocketAddr;
use std::sync::Arc;
use std::time::Instant;

use axum::{
    extract::{Request, State},
    http::{HeaderName, HeaderValue},
    middleware::{from_fn, from_fn_with_state, Next},
    response::Response,
    routing::{delete, get, patch, post},
    Router,
};
use tower_http::cors::{AllowOrigin, CorsLayer};

use crate::api::{
    action_items, agent_triage, ai_config, ai_settings, alert_channels, analytics, anomalies,
    api_keys, audit, auth, auth_me, billing, briefings, certificates, chaos_drills, config_as_code,
    copilot, cost_profiles, dashboard, dashboards, deployments, escalation_policies,
    external_dependencies, health, heartbeats, inbound, incident_comments, incident_recurrence,
    incident_roles, incident_templates, incidents, maintenance, mfa, monitor_dependencies,
    monitor_groups, monitor_revisions, monitors, oidc, oncall, orgs, probe_agents,
    push_subscriptions, remediation, reports, retention, routing_rules, runbooks,
    scheduled_reports, scorecards, search, services, silences, sla_policies, slos, status,
    status_subscribers, usage, webhooks, workflows, ws,
};
use crate::core::logging::is_credential_path;
use crate::core::ratelimit::{resolve_client_ip, LimitDecision};
use crate::error::ApiError;
use crate::state::AppState;

/// Request-id header (neither `http` nor axum 0.8 defines a constant).
const X_REQUEST_ID: HeaderName = HeaderName::from_static("x-request-id");

/// Rate limiting covers the auth surface, mirroring Python's
/// `AUTH_PATH_PREFIX` (all methods, including the read-only GETs), and
/// the issue-#189 public ping surface (`/api/v1/ping/{token}`), which
/// consumes a per-token bucket first, then a per-IP bucket.
const AUTH_PATH_PREFIX: &str = "/api/v1/auth";
const PING_PATH_PREFIX: &str = "/api/v1/ping";
const INGEST_PATH_PREFIX: &str = "/api/v1/ingest";

pub fn build_router(state: Arc<AppState>) -> Router {
    let router = Router::new()
        .route("/api/ws", axum::routing::any(ws::org_events_ws))
        .route("/api/health", get(health::health))
        .route("/api/ready", get(health::ready))
        .route("/api/metrics", get(health::metrics))
        .route("/api/v1/auth/me", get(auth_me::me))
        .route("/api/v1/auth/orgs", get(auth_me::orgs))
        .route("/api/v1/auth/register", post(auth::register))
        .route("/api/v1/auth/login", post(auth::login))
        .route("/api/v1/auth/refresh", post(auth::refresh))
        .route("/api/v1/auth/accept-invite", post(auth::accept_invite))
        .route(
            "/api/v1/orgs/current",
            get(orgs::get_current).patch(orgs::update_current),
        )
        .route("/api/v1/orgs/members", get(orgs::list_members))
        .route(
            "/api/v1/orgs/members/{user_id}",
            delete(orgs::remove_member),
        )
        .route("/api/v1/orgs/invites", post(orgs::create_invite))
        .route(
            "/api/v1/api-keys",
            get(api_keys::list_api_keys).post(api_keys::create_api_key),
        )
        .route(
            "/api/v1/api-keys/",
            get(api_keys::list_api_keys).post(api_keys::create_api_key),
        )
        .route(
            "/api/v1/api-keys/{key_id}",
            delete(api_keys::delete_api_key),
        )
        .route("/api/v1/auth/mfa/verify", post(mfa::verify))
        .route("/api/v1/auth/mfa/enroll", post(mfa::enroll))
        .route("/api/v1/auth/mfa/confirm", post(mfa::confirm))
        .route("/api/v1/auth/mfa/status", get(mfa::status))
        .route("/api/v1/auth/mfa/disable", post(mfa::disable))
        .route(
            "/api/v1/auth/mfa/backup-codes/regenerate",
            post(mfa::regenerate_backup_codes),
        )
        .route("/api/v1/audit-logs", get(audit::list_audit_logs))
        .route(
            "/api/v1/monitors",
            get(monitors::list_monitors).post(monitors::create_monitor),
        )
        .route(
            "/api/v1/monitors/",
            get(monitors::list_monitors).post(monitors::create_monitor),
        )
        .route("/api/v1/monitors/bulk", post(monitors::bulk_monitors))
        .route("/api/v1/monitors/bulk/", post(monitors::bulk_monitors))
        .route(
            "/api/v1/monitors/{monitor_id}",
            get(monitors::get_monitor)
                .patch(monitors::update_monitor)
                .delete(monitors::delete_monitor),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/check-now",
            post(monitors::check_now),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/history",
            get(monitors::monitor_history),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/stats",
            get(monitors::monitor_stats),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/metrics",
            get(monitors::monitor_metrics),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/revisions",
            get(monitor_revisions::list_revisions),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/revisions/",
            get(monitor_revisions::list_revisions),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/revisions/diff",
            get(monitor_revisions::diff_revisions),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/revisions/diff/",
            get(monitor_revisions::diff_revisions),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/revisions/{revision_id}",
            get(monitor_revisions::get_revision),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/revisions/{revision_id}/",
            get(monitor_revisions::get_revision),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore",
            post(monitor_revisions::restore_revision),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/revisions/{revision_id}/restore/",
            post(monitor_revisions::restore_revision),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/dependencies",
            get(monitor_dependencies::list_monitor_dependencies)
                .post(monitor_dependencies::create_monitor_dependency)
                .delete(monitor_dependencies::delete_monitor_dependency),
        )
        .route(
            "/api/v1/monitors/{monitor_id}/dependencies/",
            get(monitor_dependencies::list_monitor_dependencies)
                .post(monitor_dependencies::create_monitor_dependency)
                .delete(monitor_dependencies::delete_monitor_dependency),
        )
        .route(
            "/api/v1/monitor-dependencies/graph",
            get(monitor_dependencies::monitor_dependency_graph),
        )
        .route(
            "/api/v1/monitor-dependencies/graph/",
            get(monitor_dependencies::monitor_dependency_graph),
        )
        .route(
            "/api/v1/monitor-groups",
            get(monitor_groups::list_groups).post(monitor_groups::create_group),
        )
        .route(
            "/api/v1/monitor-groups/",
            get(monitor_groups::list_groups).post(monitor_groups::create_group),
        )
        .route(
            "/api/v1/monitor-groups/{group_id}",
            get(monitor_groups::get_group)
                .patch(monitor_groups::update_group)
                .delete(monitor_groups::delete_group),
        )
        .route(
            "/api/v1/monitor-groups/{group_id}/",
            get(monitor_groups::get_group)
                .patch(monitor_groups::update_group)
                .delete(monitor_groups::delete_group),
        )
        .route(
            "/api/v1/heartbeats",
            get(heartbeats::list_heartbeats).post(heartbeats::create_heartbeat),
        )
        .route(
            "/api/v1/heartbeats/",
            get(heartbeats::list_heartbeats).post(heartbeats::create_heartbeat),
        )
        .route(
            "/api/v1/heartbeats/{heartbeat_id}",
            patch(heartbeats::update_heartbeat).delete(heartbeats::delete_heartbeat),
        )
        .route(
            "/api/v1/heartbeats/{heartbeat_id}/",
            patch(heartbeats::update_heartbeat).delete(heartbeats::delete_heartbeat),
        )
        .route(
            "/api/v1/ping/{token}",
            get(heartbeats::heartbeat_ping_get).post(heartbeats::heartbeat_ping_post),
        )
        .route(
            "/api/v1/webhooks",
            get(webhooks::list_webhooks).post(webhooks::create_webhook),
        )
        .route(
            "/api/v1/webhooks/",
            get(webhooks::list_webhooks).post(webhooks::create_webhook),
        )
        .route(
            "/api/v1/webhooks/{webhook_id}",
            patch(webhooks::update_webhook).delete(webhooks::delete_webhook),
        )
        .route(
            "/api/v1/webhooks/{webhook_id}/",
            patch(webhooks::update_webhook).delete(webhooks::delete_webhook),
        )
        .route(
            "/api/v1/webhooks/{webhook_id}/secret",
            get(webhooks::reveal_secret),
        )
        .route(
            "/api/v1/webhooks/{webhook_id}/deliveries",
            get(webhooks::list_deliveries),
        )
        .route(
            "/api/v1/webhooks/{webhook_id}/deliveries/{delivery_id}/replay",
            post(webhooks::retry_delivery),
        )
        .route(
            "/api/v1/webhooks/{webhook_id}/deliveries/{delivery_id}/retry",
            post(webhooks::retry_delivery),
        )
        .route(
            "/api/v1/webhooks/{webhook_id}/test",
            post(webhooks::test_webhook),
        )
        .route(
            "/api/v1/alert-channels",
            get(alert_channels::list_alert_channels).post(alert_channels::create_alert_channel),
        )
        .route(
            "/api/v1/alert-channels/",
            get(alert_channels::list_alert_channels).post(alert_channels::create_alert_channel),
        )
        .route(
            "/api/v1/alert-channels/{channel_id}",
            patch(alert_channels::update_alert_channel)
                .delete(alert_channels::delete_alert_channel),
        )
        .route(
            "/api/v1/alert-channels/{channel_id}/",
            patch(alert_channels::update_alert_channel)
                .delete(alert_channels::delete_alert_channel),
        )
        .route(
            "/api/v1/alert-channels/{channel_id}/deliveries",
            get(alert_channels::list_channel_deliveries),
        )
        .route(
            "/api/v1/alert-channels/deliveries/{delivery_id}/retry",
            post(alert_channels::retry_notification_delivery),
        )
        .route(
            "/api/v1/alert-channels/{channel_id}/test",
            post(alert_channels::test_alert_channel),
        )
        .route(
            "/api/v1/push-subscriptions/vapid-public-key",
            get(push_subscriptions::vapid_public_key),
        )
        .route(
            "/api/v1/push-subscriptions",
            get(push_subscriptions::list_push_subscriptions)
                .post(push_subscriptions::create_push_subscription),
        )
        .route(
            "/api/v1/push-subscriptions/",
            get(push_subscriptions::list_push_subscriptions)
                .post(push_subscriptions::create_push_subscription),
        )
        .route(
            "/api/v1/push-subscriptions/{subscription_id}",
            delete(push_subscriptions::delete_push_subscription),
        )
        .route("/api/v1/billing/plans", get(billing::list_plans))
        .route("/api/v1/billing/plans/", get(billing::list_plans))
        .route(
            "/api/v1/billing/subscription",
            get(billing::get_subscription),
        )
        .route(
            "/api/v1/billing/subscription/",
            get(billing::get_subscription),
        )
        .route("/api/v1/billing/checkout", post(billing::create_checkout))
        .route("/api/v1/billing/checkout/", post(billing::create_checkout))
        .route(
            "/api/v1/billing/portal",
            post(billing::create_portal_session),
        )
        .route(
            "/api/v1/billing/portal/",
            post(billing::create_portal_session),
        )
        .route("/api/v1/billing/webhook", post(billing::stripe_webhook))
        .route("/api/v1/billing/webhook/", post(billing::stripe_webhook))
        .route(
            "/api/v1/probe-agents/me/heartbeat",
            post(probe_agents::probe_agent_heartbeat),
        )
        .route(
            "/api/v1/probe-agents/me/heartbeat/",
            post(probe_agents::probe_agent_heartbeat),
        )
        .route(
            "/api/v1/probe-agents/me/jobs",
            get(probe_agents::list_probe_agent_jobs),
        )
        .route(
            "/api/v1/probe-agents/me/jobs/",
            get(probe_agents::list_probe_agent_jobs),
        )
        .route(
            "/api/v1/probe-agents/me/results",
            post(probe_agents::post_probe_agent_result),
        )
        .route(
            "/api/v1/probe-agents/me/results/",
            post(probe_agents::post_probe_agent_result),
        )
        .route(
            "/api/v1/probe-agents",
            get(probe_agents::list_probe_agents).post(probe_agents::create_probe_agent),
        )
        .route(
            "/api/v1/probe-agents/",
            get(probe_agents::list_probe_agents).post(probe_agents::create_probe_agent),
        )
        .route(
            "/api/v1/probe-agents/enroll",
            post(probe_agents::enroll_probe_agent),
        )
        .route(
            "/api/v1/probe-agents/enroll/",
            post(probe_agents::enroll_probe_agent),
        )
        .route(
            "/api/v1/probe-agents/{agent_id}",
            patch(probe_agents::update_probe_agent).delete(probe_agents::delete_probe_agent),
        )
        .route(
            "/api/v1/probe-agents/{agent_id}/",
            patch(probe_agents::update_probe_agent).delete(probe_agents::delete_probe_agent),
        )
        .route(
            "/api/v1/probe-agents/{agent_id}/rotate-signing-key",
            post(probe_agents::rotate_probe_agent_signing_key),
        )
        .route(
            "/api/v1/probe-agents/{agent_id}/rotate-signing-key/",
            post(probe_agents::rotate_probe_agent_signing_key),
        )
        .route(
            "/api/v1/inbound-integrations",
            get(inbound::list_inbound_integrations).post(inbound::create_inbound_integration),
        )
        .route(
            "/api/v1/inbound-integrations/",
            get(inbound::list_inbound_integrations).post(inbound::create_inbound_integration),
        )
        .route(
            "/api/v1/inbound-integrations/{integration_id}",
            get(inbound::get_inbound_integration)
                .patch(inbound::patch_inbound_integration)
                .delete(inbound::delete_inbound_integration),
        )
        .route(
            "/api/v1/inbound-integrations/{integration_id}/",
            get(inbound::get_inbound_integration)
                .patch(inbound::patch_inbound_integration)
                .delete(inbound::delete_inbound_integration),
        )
        .route(
            "/api/v1/inbound-integrations/{integration_id}/events",
            get(inbound::list_inbound_integration_events),
        )
        .route("/api/v1/ingest/{ingest_token}", post(inbound::ingest_alert))
        .route(
            "/api/v1/retention/settings",
            get(retention::get_retention_settings).patch(retention::patch_retention_settings),
        )
        .route(
            "/api/v1/retention/settings/",
            get(retention::get_retention_settings).patch(retention::patch_retention_settings),
        )
        .route(
            "/api/v1/chaos-drills/summary",
            get(chaos_drills::drill_summary),
        )
        .route(
            "/api/v1/chaos-drills",
            get(chaos_drills::list_drills).post(chaos_drills::create_drill),
        )
        .route(
            "/api/v1/chaos-drills/",
            get(chaos_drills::list_drills).post(chaos_drills::create_drill),
        )
        .route(
            "/api/v1/chaos-drills/{drill_id}",
            get(chaos_drills::get_drill)
                .patch(chaos_drills::update_drill)
                .delete(chaos_drills::delete_drill),
        )
        .route(
            "/api/v1/chaos-drills/{drill_id}/start",
            post(chaos_drills::start_drill),
        )
        .route(
            "/api/v1/chaos-drills/{drill_id}/complete",
            post(chaos_drills::complete_drill),
        )
        .route(
            "/api/v1/workflows",
            get(workflows::list_workflows).post(workflows::create_workflow),
        )
        .route(
            "/api/v1/workflows/",
            get(workflows::list_workflows).post(workflows::create_workflow),
        )
        .route(
            "/api/v1/workflows/{workflow_id}",
            get(workflows::get_workflow)
                .patch(workflows::update_workflow)
                .delete(workflows::delete_workflow),
        )
        .route(
            "/api/v1/workflows/{workflow_id}/run-now",
            post(workflows::run_workflow_now),
        )
        .route(
            "/api/v1/workflows/{workflow_id}/runs",
            get(workflows::list_workflow_runs),
        )
        .route(
            "/api/v1/remediation-actions",
            get(remediation::list_remediation_actions).post(remediation::create_remediation_action),
        )
        .route(
            "/api/v1/remediation-actions/",
            get(remediation::list_remediation_actions).post(remediation::create_remediation_action),
        )
        .route(
            "/api/v1/remediation-actions/{action_id}",
            get(remediation::get_remediation_action)
                .patch(remediation::update_remediation_action)
                .delete(remediation::delete_remediation_action),
        )
        .route(
            "/api/v1/remediation-actions/{action_id}/test",
            post(remediation::test_remediation_action),
        )
        .route(
            "/api/v1/remediation-actions/{action_id}/runs",
            get(remediation::list_remediation_action_runs),
        )
        .route(
            "/api/v1/maintenance-windows",
            get(maintenance::list_windows).post(maintenance::create_window),
        )
        .route(
            "/api/v1/maintenance-windows/",
            get(maintenance::list_windows).post(maintenance::create_window),
        )
        .route(
            "/api/v1/maintenance-windows/notices",
            get(maintenance::list_notices),
        )
        .route(
            "/api/v1/maintenance-windows/calendar",
            get(maintenance::calendar),
        )
        .route(
            "/api/v1/maintenance-windows/{window_id}",
            patch(maintenance::patch_window).delete(maintenance::delete_window),
        )
        .route(
            "/api/v1/maintenance-windows/{window_id}/occurrences",
            get(maintenance::preview_occurrences),
        )
        .route("/api/v1/config/export", get(config_as_code::export_config))
        .route("/api/v1/config/import", post(config_as_code::import_config))
        .route(
            "/api/v1/config/snapshots",
            get(config_as_code::list_config_snapshots),
        )
        .route(
            "/api/v1/certificates",
            get(certificates::list_certificates).post(certificates::create_certificate),
        )
        .route(
            "/api/v1/certificates/",
            get(certificates::list_certificates).post(certificates::create_certificate),
        )
        .route(
            "/api/v1/certificates/expiring",
            get(certificates::list_expiring_certificates),
        )
        .route(
            "/api/v1/certificates/expiring/",
            get(certificates::list_expiring_certificates),
        )
        .route(
            "/api/v1/certificates/{certificate_id}",
            get(certificates::get_certificate)
                .patch(certificates::update_certificate)
                .delete(certificates::delete_certificate),
        )
        .route(
            "/api/v1/certificates/{certificate_id}/",
            get(certificates::get_certificate)
                .patch(certificates::update_certificate)
                .delete(certificates::delete_certificate),
        )
        .route(
            "/api/v1/certificates/{certificate_id}/record-check",
            post(certificates::record_certificate_check),
        )
        .route(
            "/api/v1/certificates/{certificate_id}/record-check/",
            post(certificates::record_certificate_check),
        )
        .route(
            "/api/v1/external-dependencies",
            get(external_dependencies::list_dependencies)
                .post(external_dependencies::create_dependency),
        )
        .route(
            "/api/v1/external-dependencies/",
            get(external_dependencies::list_dependencies)
                .post(external_dependencies::create_dependency),
        )
        .route(
            "/api/v1/external-dependencies/summary",
            get(external_dependencies::dependency_summary),
        )
        .route(
            "/api/v1/external-dependencies/summary/",
            get(external_dependencies::dependency_summary),
        )
        .route(
            "/api/v1/external-dependencies/{dependency_id}",
            get(external_dependencies::get_dependency)
                .patch(external_dependencies::update_dependency)
                .delete(external_dependencies::delete_dependency),
        )
        .route(
            "/api/v1/external-dependencies/{dependency_id}/",
            get(external_dependencies::get_dependency)
                .patch(external_dependencies::update_dependency)
                .delete(external_dependencies::delete_dependency),
        )
        .route(
            "/api/v1/external-dependencies/{dependency_id}/status",
            post(external_dependencies::update_dependency_status),
        )
        .route(
            "/api/v1/external-dependencies/{dependency_id}/status/",
            post(external_dependencies::update_dependency_status),
        )
        .route(
            "/api/v1/external-dependencies/{dependency_id}/events",
            get(external_dependencies::list_dependency_events),
        )
        .route(
            "/api/v1/external-dependencies/{dependency_id}/events/",
            get(external_dependencies::list_dependency_events),
        )
        .route(
            "/api/v1/services",
            get(services::list_services).post(services::create_service),
        )
        .route(
            "/api/v1/services/",
            get(services::list_services).post(services::create_service),
        )
        .route("/api/v1/services/graph", get(services::get_service_graph))
        .route("/api/v1/services/graph/", get(services::get_service_graph))
        .route(
            "/api/v1/services/{service_id}",
            get(services::get_service)
                .patch(services::update_service)
                .delete(services::delete_service),
        )
        .route(
            "/api/v1/services/{service_id}/",
            get(services::get_service)
                .patch(services::update_service)
                .delete(services::delete_service),
        )
        .route(
            "/api/v1/services/{service_id}/monitors/{monitor_id}",
            post(services::link_monitor).delete(services::unlink_monitor),
        )
        .route(
            "/api/v1/services/{service_id}/monitors/{monitor_id}/",
            post(services::link_monitor).delete(services::unlink_monitor),
        )
        .route(
            "/api/v1/services/{service_id}/dependencies",
            post(services::create_dependency),
        )
        .route(
            "/api/v1/services/{service_id}/dependencies/",
            post(services::create_dependency),
        )
        .route(
            "/api/v1/services/{service_id}/dependencies/{dep_id}",
            delete(services::delete_dependency),
        )
        .route(
            "/api/v1/services/{service_id}/dependencies/{dep_id}/",
            delete(services::delete_dependency),
        )
        .route(
            "/api/v1/oidc-providers",
            get(oidc::list_providers).post(oidc::create_provider),
        )
        .route(
            "/api/v1/oidc-providers/{provider_id}",
            get(oidc::get_provider)
                .patch(oidc::update_provider)
                .delete(oidc::delete_provider),
        )
        .route(
            "/api/v1/oidc-providers/{provider_id}/test",
            post(oidc::test_provider),
        )
        .route(
            "/api/v1/auth/oidc/providers",
            get(oidc::list_public_providers),
        )
        .route(
            "/api/v1/auth/oidc/{org_slug}/{provider_slug}/authorize",
            get(oidc::authorize),
        )
        .route("/api/v1/auth/oidc/callback", post(oidc::callback))
        .route("/api/v1/auth/oidc/link", post(oidc::link_identity))
        .route("/api/v1/auth/oidc/links", get(oidc::list_my_links))
        .route(
            "/api/v1/auth/oidc/link/{provider_id}",
            delete(oidc::unlink_identity),
        )
        .route(
            "/api/v1/runbooks",
            get(runbooks::list_runbooks).post(runbooks::create_runbook),
        )
        .route(
            "/api/v1/runbooks/",
            get(runbooks::list_runbooks).post(runbooks::create_runbook),
        )
        .route(
            "/api/v1/runbooks/{runbook_id}",
            get(runbooks::get_runbook)
                .patch(runbooks::update_runbook)
                .delete(runbooks::delete_runbook),
        )
        .route(
            "/api/v1/runbooks/{runbook_id}/",
            get(runbooks::get_runbook)
                .patch(runbooks::update_runbook)
                .delete(runbooks::delete_runbook),
        )
        .route(
            "/api/v1/incidents/{incident_id}/runbooks",
            get(runbooks::list_incident_runbooks),
        )
        .route(
            "/api/v1/incidents/{incident_id}/runbooks/",
            get(runbooks::list_incident_runbooks),
        )
        .route(
            "/api/v1/incidents/{incident_id}/runbooks/{runbook_id}/attach",
            post(runbooks::attach_incident_runbook),
        )
        .route(
            "/api/v1/incidents/{incident_id}/runbooks/{runbook_id}/attach/",
            post(runbooks::attach_incident_runbook),
        )
        .route(
            "/api/v1/incidents/{incident_id}/runbooks/{run_id}",
            patch(runbooks::update_incident_runbook_run),
        )
        .route(
            "/api/v1/incidents/{incident_id}/runbooks/{run_id}/",
            patch(runbooks::update_incident_runbook_run),
        )
        .route(
            "/api/v1/incidents/{incident_id}/investigations",
            post(agent_triage::trigger_incident_investigation)
                .get(agent_triage::list_incident_investigations),
        )
        .route(
            "/api/v1/incidents/{incident_id}/investigations/",
            post(agent_triage::trigger_incident_investigation)
                .get(agent_triage::list_incident_investigations),
        )
        .route(
            "/api/v1/agent-investigations",
            get(agent_triage::list_investigations),
        )
        .route(
            "/api/v1/agent-investigations/",
            get(agent_triage::list_investigations),
        )
        .route(
            "/api/v1/agent-investigations/{investigation_id}",
            get(agent_triage::get_investigation),
        )
        .route(
            "/api/v1/agent-investigations/{investigation_id}/",
            get(agent_triage::get_investigation),
        )
        .route(
            "/api/v1/agent-proposed-actions/{action_id}/approve",
            post(agent_triage::approve_agent_action),
        )
        .route(
            "/api/v1/agent-proposed-actions/{action_id}/approve/",
            post(agent_triage::approve_agent_action),
        )
        .route(
            "/api/v1/agent-proposed-actions/{action_id}/reject",
            post(agent_triage::reject_agent_action),
        )
        .route(
            "/api/v1/agent-proposed-actions/{action_id}/reject/",
            post(agent_triage::reject_agent_action),
        )
        .route(
            "/api/v1/incidents",
            get(incidents::list_incidents).post(incidents::create_incident),
        )
        .route(
            "/api/v1/incidents/",
            get(incidents::list_incidents).post(incidents::create_incident),
        )
        .route(
            "/api/v1/incidents/metrics",
            get(incidents::get_incident_metrics),
        )
        .route(
            "/api/v1/incidents/metrics/",
            get(incidents::get_incident_metrics),
        )
        .route(
            "/api/v1/incidents/{incident_id}",
            get(incidents::get_incident).patch(incidents::patch_incident),
        )
        .route(
            "/api/v1/incidents/{incident_id}/",
            get(incidents::get_incident).patch(incidents::patch_incident),
        )
        .route(
            "/api/v1/incidents/{incident_id}/acknowledge",
            post(incidents::acknowledge_incident),
        )
        .route(
            "/api/v1/incidents/{incident_id}/acknowledge/",
            post(incidents::acknowledge_incident),
        )
        .route(
            "/api/v1/incidents/{incident_id}/updates",
            get(incidents::list_incident_updates).post(incidents::add_incident_update),
        )
        .route(
            "/api/v1/incidents/{incident_id}/updates/",
            get(incidents::list_incident_updates).post(incidents::add_incident_update),
        )
        .route(
            "/api/v1/incidents/{incident_id}/postmortem",
            get(incidents::get_postmortem).put(incidents::put_postmortem),
        )
        .route(
            "/api/v1/incidents/{incident_id}/postmortem/",
            get(incidents::get_postmortem).put(incidents::put_postmortem),
        )
        .route(
            "/api/v1/incidents/{incident_id}/status-update-drafts",
            get(briefings::list_status_update_drafts).post(briefings::create_status_update_draft),
        )
        .route(
            "/api/v1/incidents/{incident_id}/status-update-drafts/",
            get(briefings::list_status_update_drafts).post(briefings::create_status_update_draft),
        )
        .route(
            "/api/v1/incidents/{incident_id}/status-update-drafts/{draft_id}/approve",
            post(briefings::approve_status_update_draft),
        )
        .route(
            "/api/v1/incidents/{incident_id}/status-update-drafts/{draft_id}/approve/",
            post(briefings::approve_status_update_draft),
        )
        .route(
            "/api/v1/incidents/{incident_id}/status-update-drafts/{draft_id}/reject",
            post(briefings::reject_status_update_draft),
        )
        .route(
            "/api/v1/incidents/{incident_id}/status-update-drafts/{draft_id}/reject/",
            post(briefings::reject_status_update_draft),
        )
        .route(
            "/api/v1/incidents/{incident_id}/postmortem/draft",
            post(briefings::draft_postmortem_handler),
        )
        .route(
            "/api/v1/incidents/{incident_id}/postmortem/draft/",
            post(briefings::draft_postmortem_handler),
        )
        .route(
            "/api/v1/incidents/{incident_id}/postmortem/publish",
            post(briefings::publish_postmortem),
        )
        .route(
            "/api/v1/incidents/{incident_id}/postmortem/publish/",
            post(briefings::publish_postmortem),
        )
        .route(
            "/api/v1/incidents/{incident_id}/postmortem.md",
            get(incidents::get_postmortem_markdown),
        )
        .route(
            "/api/v1/incidents/{incident_id}/postmortem.md/",
            get(incidents::get_postmortem_markdown),
        )
        .route(
            "/api/v1/incidents/{incident_id}/comments",
            get(incident_comments::list_incident_comments)
                .post(incident_comments::create_incident_comment),
        )
        .route(
            "/api/v1/incidents/{incident_id}/comments/",
            get(incident_comments::list_incident_comments)
                .post(incident_comments::create_incident_comment),
        )
        .route(
            "/api/v1/incidents/{incident_id}/comments/{comment_id}",
            patch(incident_comments::patch_incident_comment)
                .delete(incident_comments::delete_incident_comment),
        )
        .route(
            "/api/v1/incidents/{incident_id}/comments/{comment_id}/",
            patch(incident_comments::patch_incident_comment)
                .delete(incident_comments::delete_incident_comment),
        )
        .route(
            "/api/v1/incidents/{incident_id}/roles",
            get(incident_roles::list_incident_roles).post(incident_roles::assign_incident_role),
        )
        .route(
            "/api/v1/incidents/{incident_id}/roles/",
            get(incident_roles::list_incident_roles).post(incident_roles::assign_incident_role),
        )
        .route(
            "/api/v1/incidents/{incident_id}/roles/{role_id}",
            delete(incident_roles::remove_incident_role),
        )
        .route(
            "/api/v1/incidents/{incident_id}/roles/{role_id}/",
            delete(incident_roles::remove_incident_role),
        )
        .route(
            "/api/v1/incident-templates",
            get(incident_templates::list_incident_templates)
                .post(incident_templates::create_incident_template),
        )
        .route(
            "/api/v1/incident-templates/",
            get(incident_templates::list_incident_templates)
                .post(incident_templates::create_incident_template),
        )
        .route(
            "/api/v1/incident-templates/{template_id}",
            get(incident_templates::get_incident_template)
                .patch(incident_templates::update_incident_template)
                .delete(incident_templates::delete_incident_template),
        )
        .route(
            "/api/v1/incident-templates/{template_id}/",
            get(incident_templates::get_incident_template)
                .patch(incident_templates::update_incident_template)
                .delete(incident_templates::delete_incident_template),
        )
        .route(
            "/api/v1/incident-templates/{template_id}/declare",
            post(incident_templates::declare_incident_from_template),
        )
        .route(
            "/api/v1/incident-templates/{template_id}/declare/",
            post(incident_templates::declare_incident_from_template),
        )
        .route(
            "/api/v1/action-items",
            get(action_items::list_action_items).post(action_items::create_action_item),
        )
        .route(
            "/api/v1/action-items/",
            get(action_items::list_action_items).post(action_items::create_action_item),
        )
        .route(
            "/api/v1/action-items/summary",
            get(action_items::action_item_summary),
        )
        .route(
            "/api/v1/action-items/summary/",
            get(action_items::action_item_summary),
        )
        .route(
            "/api/v1/action-items/{item_id}",
            get(action_items::get_action_item)
                .patch(action_items::patch_action_item)
                .delete(action_items::delete_action_item),
        )
        .route(
            "/api/v1/action-items/{item_id}/",
            get(action_items::get_action_item)
                .patch(action_items::patch_action_item)
                .delete(action_items::delete_action_item),
        )
        .route(
            "/api/v1/incidents/{incident_id}/action-items",
            get(action_items::list_incident_action_items),
        )
        .route(
            "/api/v1/incidents/{incident_id}/action-items/",
            get(action_items::list_incident_action_items),
        )
        .route(
            "/api/v1/incidents/{incident_id}/similar",
            get(incident_recurrence::list_similar_incidents),
        )
        .route(
            "/api/v1/incidents/{incident_id}/similar/",
            get(incident_recurrence::list_similar_incidents),
        )
        .route(
            "/api/v1/incident-clusters",
            get(incident_recurrence::list_incident_clusters),
        )
        .route(
            "/api/v1/incident-clusters/",
            get(incident_recurrence::list_incident_clusters),
        )
        .route(
            "/api/v1/incident-clusters/{cluster_id}",
            get(incident_recurrence::get_incident_cluster),
        )
        .route(
            "/api/v1/incident-clusters/{cluster_id}/",
            get(incident_recurrence::get_incident_cluster),
        )
        .route(
            "/api/v1/silences",
            get(silences::list_silences).post(silences::create_silence),
        )
        .route(
            "/api/v1/silences/",
            get(silences::list_silences).post(silences::create_silence),
        )
        .route(
            "/api/v1/silences/active",
            get(silences::list_active_silences),
        )
        .route(
            "/api/v1/silences/active/",
            get(silences::list_active_silences),
        )
        .route(
            "/api/v1/silences/{silence_id}",
            patch(silences::update_silence).delete(silences::delete_silence),
        )
        .route(
            "/api/v1/silences/{silence_id}/",
            patch(silences::update_silence).delete(silences::delete_silence),
        )
        .route(
            "/api/v1/silences/{silence_id}/expire",
            post(silences::expire_silence),
        )
        .route(
            "/api/v1/silences/{silence_id}/expire/",
            post(silences::expire_silence),
        )
        .route(
            "/api/v1/sla-policies",
            get(sla_policies::list_sla_policies).post(sla_policies::create_sla_policy),
        )
        .route(
            "/api/v1/sla-policies/",
            get(sla_policies::list_sla_policies).post(sla_policies::create_sla_policy),
        )
        .route(
            "/api/v1/sla-policies/{policy_id}",
            get(sla_policies::get_sla_policy)
                .patch(sla_policies::patch_sla_policy)
                .delete(sla_policies::delete_sla_policy),
        )
        .route(
            "/api/v1/sla-policies/{policy_id}/",
            get(sla_policies::get_sla_policy)
                .patch(sla_policies::patch_sla_policy)
                .delete(sla_policies::delete_sla_policy),
        )
        .route("/api/v1/scorecards", get(scorecards::get_scorecards))
        .route("/api/v1/scorecards/", get(scorecards::get_scorecards))
        .route(
            "/api/v1/scorecards/export.csv",
            get(scorecards::export_scorecards_csv),
        )
        .route(
            "/api/v1/scorecards/export.csv/",
            get(scorecards::export_scorecards_csv),
        )
        .route(
            "/api/v1/anomalies/rules",
            get(anomalies::list_anomaly_rules).post(anomalies::create_anomaly_rule),
        )
        .route(
            "/api/v1/anomalies/rules/",
            get(anomalies::list_anomaly_rules).post(anomalies::create_anomaly_rule),
        )
        .route(
            "/api/v1/anomalies/rules/{rule_id}",
            get(anomalies::get_anomaly_rule)
                .patch(anomalies::patch_anomaly_rule)
                .delete(anomalies::delete_anomaly_rule),
        )
        .route(
            "/api/v1/anomalies/rules/{rule_id}/",
            get(anomalies::get_anomaly_rule)
                .patch(anomalies::patch_anomaly_rule)
                .delete(anomalies::delete_anomaly_rule),
        )
        .route(
            "/api/v1/anomalies/evaluate/{monitor_id}",
            post(anomalies::evaluate_monitor),
        )
        .route(
            "/api/v1/anomalies/evaluate/{monitor_id}/",
            post(anomalies::evaluate_monitor),
        )
        .route(
            "/api/v1/anomalies/events",
            get(anomalies::list_anomaly_events),
        )
        .route(
            "/api/v1/anomalies/events/",
            get(anomalies::list_anomaly_events),
        )
        .route(
            "/api/v1/anomalies/suppression-proposals",
            get(anomalies::list_suppression_proposals),
        )
        .route(
            "/api/v1/anomalies/suppression-proposals/",
            get(anomalies::list_suppression_proposals),
        )
        .route(
            "/api/v1/anomalies/events/{event_id}/ack",
            post(anomalies::acknowledge_anomaly_event),
        )
        .route(
            "/api/v1/anomalies/events/{event_id}/ack/",
            post(anomalies::acknowledge_anomaly_event),
        )
        .route(
            "/api/v1/oncall-schedules",
            get(oncall::list_schedules).post(oncall::create_schedule),
        )
        .route(
            "/api/v1/oncall-schedules/",
            get(oncall::list_schedules).post(oncall::create_schedule),
        )
        .route(
            "/api/v1/oncall-schedules/{schedule_id}",
            patch(oncall::update_schedule).delete(oncall::delete_schedule),
        )
        .route(
            "/api/v1/oncall-schedules/{schedule_id}/",
            patch(oncall::update_schedule).delete(oncall::delete_schedule),
        )
        .route(
            "/api/v1/oncall-schedules/{schedule_id}/overrides",
            get(oncall::list_overrides).post(oncall::create_override),
        )
        .route(
            "/api/v1/oncall-schedules/{schedule_id}/overrides/",
            get(oncall::list_overrides).post(oncall::create_override),
        )
        .route(
            "/api/v1/oncall-schedules/{schedule_id}/overrides/{override_id}",
            delete(oncall::delete_override),
        )
        .route(
            "/api/v1/oncall-schedules/{schedule_id}/overrides/{override_id}/",
            delete(oncall::delete_override),
        )
        .route(
            "/api/v1/oncall-schedules/{schedule_id}/current",
            get(oncall::get_current),
        )
        .route(
            "/api/v1/oncall-schedules/{schedule_id}/current/",
            get(oncall::get_current),
        )
        .route(
            "/api/v1/oncall/schedules/{schedule_id}/calendar-token",
            post(oncall::mint_calendar_token).delete(oncall::revoke_calendar_token),
        )
        .route(
            "/api/v1/oncall/schedules/{schedule_id}/calendar-token/",
            post(oncall::mint_calendar_token).delete(oncall::revoke_calendar_token),
        )
        .route(
            "/api/v1/oncall/calendar/{token}",
            get(oncall::public_oncall_calendar),
        )
        .route("/api/v1/slos", get(slos::list_slos).post(slos::create_slo))
        .route("/api/v1/slos/", get(slos::list_slos).post(slos::create_slo))
        .route(
            "/api/v1/slos/{slo_id}",
            patch(slos::update_slo).delete(slos::delete_slo),
        )
        .route(
            "/api/v1/slos/{slo_id}/",
            patch(slos::update_slo).delete(slos::delete_slo),
        )
        .route(
            "/api/v1/escalation-policies",
            get(escalation_policies::list_escalation_policies)
                .post(escalation_policies::create_escalation_policy),
        )
        .route(
            "/api/v1/escalation-policies/",
            get(escalation_policies::list_escalation_policies)
                .post(escalation_policies::create_escalation_policy),
        )
        .route(
            "/api/v1/escalation-policies/{policy_id}",
            get(escalation_policies::get_escalation_policy)
                .patch(escalation_policies::update_escalation_policy)
                .delete(escalation_policies::delete_escalation_policy),
        )
        .route(
            "/api/v1/escalation-policies/{policy_id}/",
            get(escalation_policies::get_escalation_policy)
                .patch(escalation_policies::update_escalation_policy)
                .delete(escalation_policies::delete_escalation_policy),
        )
        .route(
            "/api/v1/routing-rules",
            get(routing_rules::list_routing_rules).post(routing_rules::create_routing_rule),
        )
        .route(
            "/api/v1/routing-rules/",
            get(routing_rules::list_routing_rules).post(routing_rules::create_routing_rule),
        )
        .route(
            "/api/v1/deployments",
            get(deployments::list_deployments).post(deployments::create_deployment),
        )
        .route(
            "/api/v1/deployments/",
            get(deployments::list_deployments).post(deployments::create_deployment),
        )
        .route(
            "/api/v1/deployments/correlate/{incident_id}",
            get(deployments::correlate_deployments),
        )
        .route(
            "/api/v1/deployments/correlate/{incident_id}/",
            get(deployments::correlate_deployments),
        )
        .route(
            "/api/v1/deployments/{deployment_id}",
            get(deployments::get_deployment)
                .patch(deployments::update_deployment)
                .delete(deployments::delete_deployment),
        )
        .route(
            "/api/v1/deployments/{deployment_id}/",
            get(deployments::get_deployment)
                .patch(deployments::update_deployment)
                .delete(deployments::delete_deployment),
        )
        .route(
            "/api/v1/routing-rules/simulate",
            post(routing_rules::simulate_routing),
        )
        .route(
            "/api/v1/routing-rules/simulate/",
            post(routing_rules::simulate_routing),
        )
        .route(
            "/api/v1/routing-rules/{rule_id}",
            get(routing_rules::get_routing_rule)
                .patch(routing_rules::update_routing_rule)
                .delete(routing_rules::delete_routing_rule),
        )
        .route(
            "/api/v1/routing-rules/{rule_id}/",
            get(routing_rules::get_routing_rule)
                .patch(routing_rules::update_routing_rule)
                .delete(routing_rules::delete_routing_rule),
        )
        .route("/api/v1/dashboard/stats", get(dashboard::dashboard_stats))
        .route("/api/v1/dashboard/stats/", get(dashboard::dashboard_stats))
        .route("/api/v1/usage/summary", get(usage::get_usage_summary))
        .route("/api/v1/usage/summary/", get(usage::get_usage_summary))
        .route("/api/v1/usage/quotas", patch(usage::update_quotas))
        .route("/api/v1/usage/quotas/", patch(usage::update_quotas))
        .route("/api/v1/usage/ai", get(usage::get_ai_usage_summary))
        .route("/api/v1/usage/ai/", get(usage::get_ai_usage_summary))
        .route("/api/v1/usage/ai/runs", get(usage::list_ai_runs))
        .route("/api/v1/usage/ai/runs/", get(usage::list_ai_runs))
        .route(
            "/api/v1/ai-settings",
            get(ai_settings::get_ai_settings).patch(ai_settings::update_ai_settings),
        )
        .route(
            "/api/v1/ai-settings/",
            get(ai_settings::get_ai_settings).patch(ai_settings::update_ai_settings),
        )
        .route(
            "/api/v1/ai-settings/byok",
            post(ai_settings::set_ai_byok_key).delete(ai_settings::clear_ai_byok_key),
        )
        .route(
            "/api/v1/ai-settings/byok/",
            post(ai_settings::set_ai_byok_key).delete(ai_settings::clear_ai_byok_key),
        )
        .route(
            "/api/v1/copilot/commands",
            post(copilot::create_copilot_command),
        )
        .route(
            "/api/v1/copilot/commands/",
            post(copilot::create_copilot_command),
        )
        .route(
            "/api/v1/copilot/commands/{id}/confirm",
            post(copilot::confirm_copilot_command),
        )
        .route(
            "/api/v1/copilot/commands/{id}/confirm/",
            post(copilot::confirm_copilot_command),
        )
        .route(
            "/api/v1/copilot/commands/{id}/discard",
            post(copilot::discard_copilot_command),
        )
        .route(
            "/api/v1/copilot/commands/{id}/discard/",
            post(copilot::discard_copilot_command),
        )
        .route(
            "/api/v1/ai-config/diffs",
            post(ai_config::create_ai_config_diff),
        )
        .route(
            "/api/v1/ai-config/diffs/",
            post(ai_config::create_ai_config_diff),
        )
        .route(
            "/api/v1/ai-config/diffs/{id}",
            get(ai_config::get_ai_config_diff),
        )
        .route(
            "/api/v1/ai-config/diffs/{id}/",
            get(ai_config::get_ai_config_diff),
        )
        .route(
            "/api/v1/ai-config/diffs/{id}/apply",
            post(ai_config::apply_ai_config_diff),
        )
        .route(
            "/api/v1/ai-config/diffs/{id}/apply/",
            post(ai_config::apply_ai_config_diff),
        )
        .route(
            "/api/v1/ai-config/diffs/{id}/discard",
            post(ai_config::discard_ai_config_diff),
        )
        .route(
            "/api/v1/ai-config/diffs/{id}/discard/",
            post(ai_config::discard_ai_config_diff),
        )
        .route(
            "/api/v1/ai-config/clusters/propose",
            post(ai_config::propose_ai_clusters),
        )
        .route(
            "/api/v1/ai-config/clusters/propose/",
            post(ai_config::propose_ai_clusters),
        )
        .route(
            "/api/v1/ai-config/clusters/{id}/approve",
            post(ai_config::approve_ai_cluster),
        )
        .route(
            "/api/v1/ai-config/clusters/{id}/approve/",
            post(ai_config::approve_ai_cluster),
        )
        .route(
            "/api/v1/ai-config/clusters/{id}/discard",
            post(ai_config::discard_ai_cluster),
        )
        .route(
            "/api/v1/ai-config/clusters/{id}/discard/",
            post(ai_config::discard_ai_cluster),
        )
        .route(
            "/api/v1/ai-config/explanations/slo/{slo_id}",
            get(ai_config::slo_explanation),
        )
        .route(
            "/api/v1/ai-config/explanations/slo/{slo_id}/",
            get(ai_config::slo_explanation),
        )
        .route(
            "/api/v1/ai-config/explanations/cost",
            get(ai_config::cost_explanation),
        )
        .route(
            "/api/v1/ai-config/explanations/cost/",
            get(ai_config::cost_explanation),
        )
        .route("/api/v1/reports/sla", get(reports::export_sla_report))
        .route("/api/v1/reports/sla/", get(reports::export_sla_report))
        .route(
            "/api/v1/cost-profiles",
            get(cost_profiles::list_cost_profiles).post(cost_profiles::create_cost_profile),
        )
        .route(
            "/api/v1/cost-profiles/",
            get(cost_profiles::list_cost_profiles).post(cost_profiles::create_cost_profile),
        )
        .route(
            "/api/v1/cost-profiles/impact",
            get(cost_profiles::downtime_impact),
        )
        .route(
            "/api/v1/cost-profiles/{profile_id}",
            get(cost_profiles::get_cost_profile)
                .patch(cost_profiles::update_cost_profile)
                .delete(cost_profiles::delete_cost_profile),
        )
        .route(
            "/api/v1/dashboards",
            get(dashboards::list_dashboards).post(dashboards::create_dashboard),
        )
        .route(
            "/api/v1/dashboards/",
            get(dashboards::list_dashboards).post(dashboards::create_dashboard),
        )
        .route(
            "/api/v1/dashboards/{dashboard_id}",
            get(dashboards::get_dashboard)
                .patch(dashboards::update_dashboard)
                .delete(dashboards::delete_dashboard),
        )
        .route(
            "/api/v1/dashboards/{dashboard_id}/data",
            get(dashboards::get_dashboard_data),
        )
        .route("/api/v1/status/{slug}", get(status::public_status_page))
        .route("/api/v1/status/{slug}/subscribe", post(status::subscribe))
        .route(
            "/api/v1/status/{slug}/subscribe/confirm",
            get(status::confirm_subscription),
        )
        .route(
            "/api/v1/status/{slug}/unsubscribe",
            get(status::unsubscribe),
        )
        .route("/api/v1/status/{slug}/badge.svg", get(status::status_badge))
        .route("/api/v1/status/{slug}/feed.xml", get(status::status_feed))
        .route(
            "/api/v1/status/{slug}/history.json",
            get(status::status_history_json),
        )
        .route(
            "/api/v1/public/status/{slug}/history",
            get(status::public_status_history),
        )
        .route(
            "/api/v1/public/status/{slug}/calendar",
            get(status::public_status_calendar),
        )
        .route(
            "/api/v1/public/status/{slug}/maintenance",
            get(status::public_status_maintenance),
        )
        .route(
            "/api/v1/public/status/{slug}/maintenance.ics",
            get(status::public_status_maintenance_ics),
        )
        .route(
            "/api/v1/public/status/{org_slug}/subscribe",
            post(status_subscribers::public_subscribe),
        )
        .route(
            "/api/v1/public/status/{org_slug}/unsubscribe/{token}",
            post(status_subscribers::public_unsubscribe),
        )
        .route(
            "/api/v1/status-subscribers",
            get(status_subscribers::list_subscribers),
        )
        .route(
            "/api/v1/status-subscribers/",
            get(status_subscribers::list_subscribers),
        )
        .route(
            "/api/v1/status-subscribers/notifications",
            get(status_subscribers::list_notifications),
        )
        .route(
            "/api/v1/status-subscribers/{subscriber_id}",
            delete(status_subscribers::delete_subscriber),
        )
        .route(
            "/api/v1/public/dashboards/{share_token}",
            get(dashboards::get_public_dashboard),
        )
        .route("/api/v1/search", get(search::global_search))
        .route("/api/v1/search/", get(search::global_search))
        .route(
            "/api/v1/search/saved",
            get(search::list_saved_searches).post(search::create_saved_search),
        )
        .route(
            "/api/v1/search/saved/",
            get(search::list_saved_searches).post(search::create_saved_search),
        )
        .route(
            "/api/v1/search/saved/{saved_id}",
            get(search::get_saved_search)
                .patch(search::update_saved_search)
                .delete(search::delete_saved_search),
        )
        .route(
            "/api/v1/analytics/alert-fatigue",
            get(analytics::alert_fatigue),
        )
        .route(
            "/api/v1/analytics/alert-fatigue/export.csv",
            get(analytics::export_alert_fatigue_csv),
        )
        .route(
            "/api/v1/analytics/delivery-health",
            get(analytics::delivery_health),
        )
        .route(
            "/api/v1/analytics/delivery-health/export.csv",
            get(analytics::export_delivery_health_csv),
        )
        .route(
            "/api/v1/analytics/deliveries/dead-letter",
            get(analytics::dead_letter_deliveries),
        )
        .route(
            "/api/v1/scheduled-reports",
            get(scheduled_reports::list_scheduled_reports)
                .post(scheduled_reports::create_scheduled_report),
        )
        .route(
            "/api/v1/scheduled-reports/",
            get(scheduled_reports::list_scheduled_reports)
                .post(scheduled_reports::create_scheduled_report),
        )
        .route(
            "/api/v1/scheduled-reports/{report_id}",
            get(scheduled_reports::get_scheduled_report)
                .patch(scheduled_reports::patch_scheduled_report)
                .delete(scheduled_reports::delete_scheduled_report),
        )
        .route(
            "/api/v1/scheduled-reports/{report_id}/run",
            post(scheduled_reports::run_scheduled_report),
        )
        .route(
            "/api/v1/scheduled-reports/{report_id}/runs",
            get(scheduled_reports::list_report_runs),
        )
        .route(
            "/api/v1/briefings",
            get(briefings::list_briefings).post(briefings::create_briefing),
        )
        .route(
            "/api/v1/briefings/",
            get(briefings::list_briefings).post(briefings::create_briefing),
        )
        .route(
            "/api/v1/briefings/{briefing_id}",
            get(briefings::get_briefing)
                .patch(briefings::patch_briefing)
                .delete(briefings::delete_briefing),
        )
        .route(
            "/api/v1/briefings/{briefing_id}/",
            get(briefings::get_briefing)
                .patch(briefings::patch_briefing)
                .delete(briefings::delete_briefing),
        )
        .route(
            "/api/v1/briefings/{briefing_id}/generate",
            post(briefings::generate_briefing),
        )
        .route(
            "/api/v1/briefings/{briefing_id}/generate/",
            post(briefings::generate_briefing),
        )
        .route(
            "/api/v1/briefings/{briefing_id}/runs",
            get(briefings::list_briefing_runs),
        )
        .route(
            "/api/v1/briefings/{briefing_id}/runs/",
            get(briefings::list_briefing_runs),
        )
        .with_state(state.clone());
    // Innermost first: request-id/logging, then rate limiting, then
    // CORS outermost (last .layer() call wins the outside).
    let router = router.layer(from_fn(request_log));
    let router = router.layer(from_fn_with_state(state.clone(), rate_limit_middleware));
    match cors_layer(&state) {
        Some(layer) => router.layer(layer),
        None => router,
    }
}

/// CORS from `CORS_ORIGINS`, mirroring `CORSMiddleware` in Python:
/// methods/headers `*`, credentials allowed only for an explicit
/// origin list (never a wildcard).
fn cors_layer(state: &AppState) -> Option<CorsLayer> {
    let origins = &state.config.cors_origins;
    if origins.is_empty() {
        return None;
    }
    // `AllowOrigin::list` panics on `*`; a wildcard origin uses
    // `AllowOrigin::any()` and never allows credentials (Python's
    // CORSMiddleware rejects `allow_origins=["*"]` with credentials).
    let wildcard = origins.iter().any(|o| o == "*");
    // tower-http rejects wildcard methods/headers combined with
    // credentials (it panics on first use). Python's CORSMiddleware
    // with `allow_methods=["*"]` + credentials instead echoes the
    // requested method/headers back, so mirror the request for
    // explicit origins; only the credential-free wildcard path uses
    // `Any`.
    let layer = if wildcard {
        CorsLayer::new()
            .allow_methods(tower_http::cors::Any)
            .allow_headers(tower_http::cors::Any)
    } else {
        CorsLayer::new()
            .allow_methods(tower_http::cors::AllowMethods::mirror_request())
            .allow_headers(tower_http::cors::AllowHeaders::mirror_request())
    }
    .allow_credentials(!wildcard);
    if wildcard {
        return Some(layer.allow_origin(AllowOrigin::any()));
    }
    let parsed: Vec<HeaderValue> = origins
        .iter()
        .filter_map(|origin| HeaderValue::from_str(origin).ok())
        .collect();
    if parsed.is_empty() {
        None
    } else {
        Some(layer.allow_origin(AllowOrigin::list(parsed)))
    }
}

/// Assigns a request id (reusing a valid incoming `X-Request-ID`,
/// else a fresh uuid hex), echoes it on the response, and logs
/// method/path/status/duration — except for credential-bearing paths,
/// which are never logged.
async fn request_log(request: Request, next: Next) -> Response {
    let request_id = request
        .headers()
        .get(X_REQUEST_ID)
        .and_then(|v| v.to_str().ok())
        .filter(|v| is_valid_request_id(v))
        .map(ToString::to_string)
        .unwrap_or_else(|| uuid::Uuid::new_v4().simple().to_string());
    let method = request.method().clone();
    let path = request.uri().path().to_string();
    let started = Instant::now();
    let mut response = next.run(request).await;
    let duration_ms = started.elapsed().as_millis();
    if !is_credential_path(&path) {
        tracing::info!(
            %method,
            %path,
            status = response.status().as_u16(),
            duration_ms,
            %request_id,
            "request"
        );
    }
    response.headers_mut().insert(
        X_REQUEST_ID,
        HeaderValue::from_str(&request_id).unwrap_or_else(|_| HeaderValue::from_static("")),
    );
    response
}

fn is_valid_request_id(value: &str) -> bool {
    !value.is_empty()
        && value.len() <= 64
        && value
            .chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '-' | '_' | '.'))
}

/// Fixed-window per-client-IP rate limiting for `/api/v1/auth*`,
/// failing open on any Redis error (see `core::ratelimit`).
///
/// `ConnectInfo` is optional: `axum::serve(...into_make_service_with_connect_info...)`
/// supplies it in production, but a router driven directly in tests has
/// no socket peer — the limiter then buckets under `"unknown"` instead
/// of failing every auth request.
async fn rate_limit_middleware(
    State(state): State<Arc<AppState>>, // middleware state is the Arc itself
    request: Request,
    next: Next,
) -> Result<Response, ApiError> {
    let path = request.uri().path().to_string();
    let is_auth = path.starts_with(AUTH_PATH_PREFIX);
    // Public ingestion surfaces (`/api/v1/ping/{token}` and
    // `/api/v1/ingest/{token}`) each consume a per-token bucket first,
    // then a per-IP bucket, mirroring Python's `_rate_limit_keys`.
    let (ingest_kind, ingest_token) = if path == PING_PATH_PREFIX
        || path.starts_with(&format!("{PING_PATH_PREFIX}/"))
    {
        (
            "ping",
            path[PING_PATH_PREFIX.len()..]
                .strip_prefix('/')
                .unwrap_or("")
                .split('/')
                .next()
                .unwrap_or("")
                .to_string(),
        )
    } else if path == INGEST_PATH_PREFIX || path.starts_with(&format!("{INGEST_PATH_PREFIX}/")) {
        (
            "ingest",
            path[INGEST_PATH_PREFIX.len()..]
                .strip_prefix('/')
                .unwrap_or("")
                .split('/')
                .next()
                .unwrap_or("")
                .to_string(),
        )
    } else {
        ("", String::new())
    };
    if !is_auth && ingest_token.is_empty() {
        return Ok(next.run(request).await);
    }
    // Read the peer from extensions instead of extracting
    // `ConnectInfo<SocketAddr>`: `axum::serve(...into_make_service_with_connect_info...)`
    // inserts it in production, but a router driven directly in tests
    // has no socket peer — the limiter then buckets under `"unknown"`
    // instead of failing every auth request. (`Option<ConnectInfo>`
    // extraction does not work: ConnectInfo is not
    // `OptionalFromRequestParts`.)
    let peer = request
        .extensions()
        .get::<axum::extract::ConnectInfo<SocketAddr>>()
        .map(|info| info.ip());
    let forwarded_for = request
        .headers()
        .get("X-Forwarded-For")
        .and_then(|v| v.to_str().ok())
        .map(ToString::to_string);
    let client_ip = resolve_client_ip(
        peer,
        forwarded_for.as_deref(),
        &state.config.trusted_proxy_hosts,
    );
    if is_auth {
        let key = format!("auth:{client_ip}");
        if let LimitDecision::Denied { retry_after } = state.rate_limiter.check(&key).await {
            return Err(ApiError::RateLimited { retry_after });
        }
    }
    if !ingest_token.is_empty() {
        // Token bucket first (issue #189): a token denied by its own
        // budget must not consume the shared per-IP budget. The bucket
        // carries only a hash of the token, never the token itself.
        let bucket = token_bucket(&ingest_token);
        let token_key = format!("{ingest_kind}:token:{bucket}");
        if let LimitDecision::Denied { retry_after } = state
            .rate_limiter
            .check_with_limit(&token_key, state.config.rate_limit_ingest_token_per_minute)
            .await
        {
            return Err(ApiError::RateLimited { retry_after });
        }
        let ip_key = format!("{ingest_kind}:ip:{client_ip}");
        if let LimitDecision::Denied { retry_after } = state
            .rate_limiter
            .check_with_limit(&ip_key, state.config.rate_limit_ingest_ip_per_minute)
            .await
        {
            return Err(ApiError::RateLimited { retry_after });
        }
    }
    Ok(next.run(request).await)
}

/// Non-reversible bucket tag for a URL token: the first 32 hex chars of
/// its SHA-256 (port of `_token_bucket` in `backend/app/core/ratelimit.py`).
fn token_bucket(token: &str) -> String {
    let digest = crate::core::security::hash_token(token);
    digest.chars().take(32).collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::config::Config;

    #[test]
    fn request_id_validation() {
        assert!(is_valid_request_id("abc-123_def.9"));
        assert!(!is_valid_request_id(""));
        assert!(!is_valid_request_id(&"a".repeat(65)));
        assert!(!is_valid_request_id("has space"));
        assert!(!is_valid_request_id("token?x=1"));
    }

    #[test]
    fn cors_layer_wildcard_disables_credentials() {
        let state = AppState::new(
            Config {
                cors_origins: vec!["*".into()],
                ..Config::default()
            },
            None,
        );
        assert!(cors_layer(&state).is_some());
        let state = AppState::new(
            Config {
                cors_origins: vec![],
                ..Config::default()
            },
            None,
        );
        assert!(cors_layer(&state).is_none());
    }
}
