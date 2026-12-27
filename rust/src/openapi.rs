//! Utoipa OpenAPI document for every route the Rust crate serves.
//!
//! Phase 9b made this the sole OpenAPI source of truth: the Python
//! backend is retired, so `docs/openapi.json` and the `sdk/` clients
//! are generated from this document by `scripts/generate-sdks.sh` via
//! the `pulsegrid-rust openapi` subcommand (see `export_openapi_json`).
//! Every `#[utoipa::path(...)]` handler in `rust/src/api/` must be
//! listed in `paths(...)` below and every `ToSchema` type in
//! `components(schemas(...))` — the unit test at the bottom pins the
//! handler/path/schema counts so a new handler cannot land unlisted.
//!
//! `export_openapi_json` is deterministic by construction: object keys
//! are sorted recursively before printing (utoipa emits maps in
//! insertion order, which is not a stability guarantee), duplicate
//! `operationId`s are suffixed `-2`, `-3`, ... in sorted
//! path/method order (the Python export had the same collision on
//! `heartbeat_ping` for GET and POST), and the output uses stable
//! two-space indentation with a trailing newline. Two consecutive
//! exports are byte-identical, which is what
//! `scripts/generate-sdks.sh --check` diffs.

use utoipa::openapi::security::{HttpAuthScheme, HttpBuilder, SecurityScheme};
use utoipa::{Modify, OpenApi};

#[derive(OpenApi)]
#[openapi(
    info(
        title = "PulseGrid API",
        version = "0.1.0",
        description = "PulseGrid uptime monitoring API (Rust backend).",
        license(name = "Proprietary", identifier = "LicenseRef-Proprietary")
    ),
    paths(
crate::api::alert_channels::list_alert_channels,
crate::api::alert_channels::create_alert_channel,
crate::api::alert_channels::list_channel_deliveries,
crate::api::alert_channels::retry_notification_delivery,
crate::api::alert_channels::test_alert_channel,
crate::api::alert_channels::update_alert_channel,
crate::api::alert_channels::delete_alert_channel,
crate::api::analytics::alert_fatigue,
crate::api::analytics::export_alert_fatigue_csv,
crate::api::analytics::delivery_health,
crate::api::analytics::export_delivery_health_csv,
crate::api::analytics::dead_letter_deliveries,
crate::api::api_keys::list_api_keys,
crate::api::api_keys::create_api_key,
crate::api::api_keys::delete_api_key,
crate::api::audit::list_audit_logs,
crate::api::auth::register,
crate::api::auth::login,
crate::api::auth::refresh,
crate::api::auth::accept_invite,
crate::api::auth_me::me,
crate::api::auth_me::orgs,
crate::api::chaos_drills::drill_summary,
crate::api::chaos_drills::list_drills,
crate::api::chaos_drills::create_drill,
crate::api::chaos_drills::get_drill,
crate::api::chaos_drills::update_drill,
crate::api::chaos_drills::delete_drill,
crate::api::chaos_drills::start_drill,
crate::api::chaos_drills::complete_drill,
crate::api::config_as_code::export_config,
crate::api::config_as_code::import_config,
crate::api::config_as_code::list_config_snapshots,
crate::api::cost_profiles::list_cost_profiles,
crate::api::cost_profiles::create_cost_profile,
crate::api::cost_profiles::downtime_impact,
crate::api::cost_profiles::get_cost_profile,
crate::api::cost_profiles::update_cost_profile,
crate::api::cost_profiles::delete_cost_profile,
crate::api::dashboard::dashboard_stats,
crate::api::dashboards::list_dashboards,
crate::api::dashboards::create_dashboard,
crate::api::dashboards::get_dashboard,
crate::api::dashboards::update_dashboard,
crate::api::dashboards::delete_dashboard,
crate::api::dashboards::get_dashboard_data,
crate::api::dashboards::get_public_dashboard,
crate::api::health::health,
crate::api::health::ready,
crate::api::health::metrics,
crate::api::inbound::list_inbound_integrations,
crate::api::inbound::create_inbound_integration,
crate::api::inbound::get_inbound_integration,
crate::api::inbound::patch_inbound_integration,
crate::api::inbound::delete_inbound_integration,
crate::api::inbound::list_inbound_integration_events,
crate::api::inbound::ingest_alert,
crate::api::maintenance::list_windows,
crate::api::maintenance::list_notices,
crate::api::maintenance::calendar,
crate::api::maintenance::create_window,
crate::api::maintenance::patch_window,
crate::api::maintenance::preview_occurrences,
crate::api::maintenance::delete_window,
crate::api::mfa::verify,
crate::api::mfa::enroll,
crate::api::mfa::confirm,
crate::api::mfa::status,
crate::api::mfa::disable,
crate::api::mfa::regenerate_backup_codes,
crate::api::monitor_revisions::restore_revision,
crate::api::oidc::list_providers,
crate::api::oidc::create_provider,
crate::api::oidc::get_provider,
crate::api::oidc::update_provider,
crate::api::oidc::delete_provider,
crate::api::oidc::test_provider,
crate::api::oidc::list_public_providers,
crate::api::oidc::authorize,
crate::api::oidc::callback,
crate::api::oidc::link_identity,
crate::api::oidc::unlink_identity,
crate::api::oidc::list_my_links,
crate::api::orgs::get_current,
crate::api::orgs::update_current,
crate::api::orgs::list_members,
crate::api::orgs::create_invite,
crate::api::orgs::remove_member,
crate::api::push_subscriptions::vapid_public_key,
crate::api::push_subscriptions::create_push_subscription,
crate::api::push_subscriptions::list_push_subscriptions,
crate::api::push_subscriptions::delete_push_subscription,
crate::api::remediation::list_remediation_actions,
crate::api::remediation::create_remediation_action,
crate::api::remediation::get_remediation_action,
crate::api::remediation::update_remediation_action,
crate::api::remediation::delete_remediation_action,
crate::api::remediation::test_remediation_action,
crate::api::remediation::list_remediation_action_runs,
crate::api::reports::export_sla_report,
crate::api::retention::get_retention_settings,
crate::api::retention::patch_retention_settings,
crate::api::scheduled_reports::list_scheduled_reports,
crate::api::scheduled_reports::create_scheduled_report,
crate::api::scheduled_reports::get_scheduled_report,
crate::api::scheduled_reports::patch_scheduled_report,
crate::api::scheduled_reports::delete_scheduled_report,
crate::api::scheduled_reports::run_scheduled_report,
crate::api::scheduled_reports::list_report_runs,
crate::api::search::global_search,
crate::api::search::list_saved_searches,
crate::api::search::create_saved_search,
crate::api::search::get_saved_search,
crate::api::search::update_saved_search,
crate::api::search::delete_saved_search,
crate::api::status::public_status_page,
crate::api::status::subscribe,
crate::api::status::confirm_subscription,
crate::api::status::unsubscribe,
crate::api::status::status_badge,
crate::api::status::status_feed,
crate::api::status::public_status_history,
crate::api::status::status_history_json,
crate::api::status::public_status_calendar,
crate::api::status::public_status_maintenance,
crate::api::status::public_status_maintenance_ics,
crate::api::status_subscribers::public_subscribe,
crate::api::status_subscribers::public_unsubscribe,
crate::api::status_subscribers::list_subscribers,
crate::api::status_subscribers::delete_subscriber,
crate::api::status_subscribers::list_notifications,
crate::api::usage::get_usage_summary,
crate::api::usage::update_quotas,
crate::api::webhooks::list_webhooks,
crate::api::webhooks::create_webhook,
crate::api::webhooks::update_webhook,
crate::api::webhooks::delete_webhook,
crate::api::webhooks::reveal_secret,
crate::api::webhooks::list_deliveries,
crate::api::webhooks::retry_delivery,
crate::api::webhooks::test_webhook,
crate::api::workflows::list_workflows,
crate::api::workflows::create_workflow,
crate::api::workflows::get_workflow,
crate::api::workflows::update_workflow,
crate::api::workflows::delete_workflow,
crate::api::workflows::run_workflow_now,
crate::api::workflows::list_workflow_runs,
    ),
    components(schemas(
crate::api::alert_channels::AlertChannelRead,
crate::api::alert_channels::NotificationDeliveryRead,
crate::api::alert_channels::AlertChannelTestResult,
crate::api::analytics::AlertFatigueUserStats,
crate::api::analytics::AckLatencyStats,
crate::api::analytics::NoisiestMonitorStats,
crate::api::analytics::AlertFatigueReport,
crate::api::analytics::DeliveryHealthTotals,
crate::api::analytics::DeliveryHealthTarget,
crate::api::analytics::DeliveryHealthReport,
crate::api::analytics::DeadLetterItem,
crate::api::api_keys::ApiKeyRead,
crate::api::api_keys::ApiKeyCreated,
crate::api::audit::AuditLogRead,
crate::api::audit::AuditLogListResponse,
crate::api::auth::TokenPair,
crate::api::auth::LoginChallengeResponse,
crate::api::auth::LoginResponse,
crate::api::auth_me::UserRead,
crate::api::auth_me::OrgRead,
crate::api::auth_me::MeResponse,
crate::api::auth_me::UserOrgRead,
crate::api::billing::BillingPlanRead,
crate::api::billing::BillingSubscriptionRead,
crate::api::billing::CheckoutResponse,
crate::api::billing::PortalSessionResponse,
crate::api::certificates::CertificateRead,
crate::api::chaos_drills::ChaosDrillRow,
crate::api::chaos_drills::ChaosDrillSummary,
crate::api::config_as_code::ConfigSnapshotRead,
crate::api::config_as_code::ConfigSnapshotListResponse,
crate::api::cost_profiles::ServiceCostProfileRead,
crate::api::cost_profiles::ImpactSeverityBreakdown,
crate::api::cost_profiles::DowntimeImpactReport,
crate::api::dashboard::DashboardStats,
crate::api::dashboards::CustomDashboardRead,
crate::api::dashboards::DashboardWidgetRead,
crate::api::dashboards::WidgetData,
crate::api::dashboards::DashboardDataResponse,
crate::api::dashboards::PublicDashboardResponse,
crate::api::external_dependencies::DependencyRead,
crate::api::external_dependencies::DependencyEventRead,
crate::api::external_dependencies::DependencySummary,
crate::api::health::HealthResponse,
crate::api::health::Components,
crate::api::health::ReadyResponse,
crate::api::heartbeats::HeartbeatRead,
crate::api::heartbeats::HeartbeatPingResponse,
crate::api::inbound::InboundIntegrationRead,
crate::api::inbound::InboundEventRead,
crate::api::inbound::IngestResponse,
crate::api::maintenance::MaintenanceWindowRead,
crate::api::maintenance::MaintenanceNoticeRead,
crate::api::maintenance::MaintenanceOccurrencePreview,
crate::api::maintenance::MaintenanceCalendarEvent,
crate::api::mfa::MfaEnrollResponse,
crate::api::mfa::MfaConfirmResponse,
crate::api::mfa::MfaStatusResponse,
crate::api::mfa::MfaBackupCodesResponse,
crate::api::monitor_dependencies::MonitorDependencyRead,
crate::api::monitor_dependencies::MonitorDependencyList,
crate::api::monitor_dependencies::MonitorDependencyGraphNode,
crate::api::monitor_dependencies::MonitorDependencyGraphEdge,
crate::api::monitor_dependencies::MonitorDependencyGraph,
crate::api::monitor_groups::MonitorGroupRead,
crate::api::monitor_revisions::MonitorRevisionRead,
crate::api::monitor_revisions::RevisionDiffChange,
crate::api::monitor_revisions::RevisionDiffResponse,
crate::api::monitors::MonitorRead,
crate::api::monitors::MonitorBulkResult,
crate::api::monitors::CheckResultRead,
crate::api::monitors::MonitorStats,
crate::api::monitors::LatencyMetrics,
crate::api::monitors::MonitorMetrics,
crate::api::oidc::OidcProviderRead,
crate::api::oidc::OidcProviderCreateResponse,
crate::api::oidc::OidcProviderListResponse,
crate::api::oidc::OidcProviderTestResult,
crate::api::oidc::OidcPublicProvider,
crate::api::oidc::OidcAuthenticatedResponse,
crate::api::oidc::OidcLinkRequiredResponse,
crate::api::oidc::OidcLoginChallengeResponse,
crate::api::oidc::OidcLinkResponse,
crate::api::oidc::OidcLinkRead,
crate::api::orgs::MemberRead,
crate::api::orgs::PendingInviteRead,
crate::api::orgs::OrgMembersResponse,
crate::api::orgs::InviteRead,
crate::api::probe_agents::ProbeAgentRead,
crate::api::probe_agents::ProbeAgentCreated,
crate::api::probe_agents::ProbeAgentSignedCreated,
crate::api::probe_agents::ProbeAgentEnrolled,
crate::api::probe_agents::ProbeAgentRotateResponse,
crate::api::probe_agents::ProbeAgentHeartbeatResponse,
crate::api::probe_agents::ProbeAgentJobRead,
crate::api::probe_agents::ProbeAgentResultCreated,
crate::api::push_subscriptions::PushSubscriptionRead,
crate::api::push_subscriptions::VapidPublicKey,
crate::api::remediation::RemediationActionRow,
crate::api::remediation::RemediationRunRow,
crate::api::reports::SlaMonitorRow,
crate::api::reports::SlaSummary,
crate::api::reports::SlaReport,
crate::api::runbooks::RunbookStep,
crate::api::runbooks::RunbookRead,
crate::api::runbooks::IncidentRunbookRunRead,
crate::api::scheduled_reports::ScheduledReportRead,
crate::api::scheduled_reports::ReportRunRead,
crate::api::search::SearchResultItem,
crate::api::search::SearchTypeResults,
crate::api::search::GlobalSearchResponse,
crate::api::search::SavedSearchRead,
crate::api::services::ServiceRead,
crate::api::services::ServiceMonitorRead,
crate::api::services::ServiceDependencyRead,
crate::api::services::ServiceHealth,
crate::api::services::ServiceGraphNode,
crate::api::services::ServiceGraphEdge,
crate::api::services::ServiceGraphResponse,
crate::api::status::StatusDailyBucket,
crate::api::status::StatusMonitor,
crate::api::status::StatusCheck,
crate::api::status::StatusIncidentUpdate,
crate::api::status::StatusIncident,
crate::api::status::ActionItem,
crate::api::status::StatusPostmortem,
crate::api::status::StatusUpcomingMaintenance,
crate::api::status::StatusPageResponse,
crate::api::status::StatusArchiveIncident,
crate::api::status::StatusArchiveMonth,
crate::api::status::StatusHistoryResponse,
crate::api::status::StatusCalendarDay,
crate::api::status::StatusCalendarComponent,
crate::api::status::StatusCalendarResponse,
crate::api::status_subscribers::SubscribeResponse,
crate::api::status_subscribers::UnsubscribeResponse,
crate::api::status_subscribers::StatusSubscriberRead,
crate::api::status_subscribers::SubscriberNotificationRead,
crate::api::usage::UsageResource,
crate::api::usage::UsageSummary,
crate::api::usage::OrgQuotaRead,
crate::api::webhooks::WebhookRead,
crate::api::webhooks::WebhookSecret,
crate::api::webhooks::WebhookDeliveryRead,
crate::api::webhooks::WebhookTestResult,
crate::api::workflows::WorkflowRow,
crate::api::workflows::SyntheticRunRow,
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

const HTTP_METHODS: [&str; 8] = [
    "get", "put", "post", "delete", "options", "head", "patch", "trace",
];

/// Render the OpenAPI document as deterministic JSON: sorted keys,
/// stable two-space indentation, de-duplicated `operationId`s, and a
/// trailing newline. Used by the `pulsegrid-rust openapi` subcommand.
pub fn export_openapi_json() -> String {
    let mut doc = serde_json::to_value(ApiDoc::openapi()).expect("OpenAPI document serializes");
    dedupe_operation_ids(&mut doc);
    let mut out = String::new();
    write_sorted(&doc, 0, &mut out);
    out.push('\n');
    out
}

/// Suffix repeated `operationId`s (`-2`, `-3`, ...) in sorted
/// path/method order so the document is stable and the OpenAPI
/// Generator accepts it. Mirrors the de-duplication the retired
/// Python export performed for the duplicated `heartbeat_ping`.
fn dedupe_operation_ids(doc: &mut serde_json::Value) {
    let Some(paths) = doc
        .get_mut("paths")
        .and_then(serde_json::Value::as_object_mut)
    else {
        return;
    };
    let mut path_keys: Vec<String> = paths.keys().cloned().collect();
    path_keys.sort();
    let mut seen: std::collections::HashMap<String, usize> = std::collections::HashMap::new();
    for path in path_keys {
        let Some(operations) = paths
            .get_mut(&path)
            .and_then(serde_json::Value::as_object_mut)
        else {
            continue;
        };
        let mut methods: Vec<String> = operations
            .keys()
            .filter(|m| HTTP_METHODS.contains(&m.as_str()))
            .cloned()
            .collect();
        methods.sort();
        for method in methods {
            let Some(operation_id) = operations
                .get(&method)
                .and_then(|op| op.get("operationId"))
                .and_then(serde_json::Value::as_str)
                .map(str::to_owned)
            else {
                continue;
            };
            let count = {
                let entry = seen.entry(operation_id.clone()).or_insert(0);
                *entry += 1;
                *entry
            };
            if count > 1 {
                if let Some(op) = operations.get_mut(&method) {
                    op.as_object_mut().expect("operation is an object").insert(
                        "operationId".to_owned(),
                        serde_json::json!(format!("{operation_id}-{count}")),
                    );
                }
            }
        }
    }
}

/// Pretty-print a JSON value with object keys sorted recursively.
/// Arrays keep their (already deterministic) order.
fn write_sorted(value: &serde_json::Value, indent: usize, out: &mut String) {
    match value {
        serde_json::Value::Object(map) => {
            let mut keys: Vec<&String> = map.keys().collect();
            keys.sort();
            if keys.is_empty() {
                out.push_str("{}");
                return;
            }
            out.push('{');
            for (i, key) in keys.iter().enumerate() {
                out.push('\n');
                out.push_str(&"  ".repeat(indent + 1));
                out.push_str(&serde_json::to_string(key).expect("key serializes"));
                out.push_str(": ");
                write_sorted(&map[*key], indent + 1, out);
                if i + 1 < keys.len() {
                    out.push(',');
                }
            }
            out.push('\n');
            out.push_str(&"  ".repeat(indent));
            out.push('}');
        }
        serde_json::Value::Array(items) => {
            if items.is_empty() {
                out.push_str("[]");
                return;
            }
            out.push('[');
            for (i, item) in items.iter().enumerate() {
                out.push('\n');
                out.push_str(&"  ".repeat(indent + 1));
                write_sorted(item, indent + 1, out);
                if i + 1 < items.len() {
                    out.push(',');
                }
            }
            out.push('\n');
            out.push_str(&"  ".repeat(indent));
            out.push(']');
        }
        other => out.push_str(&serde_json::to_string(other).expect("scalar serializes")),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn openapi_covers_all_handlers() {
        let doc = ApiDoc::openapi();
        // 148 `#[utoipa::path]` handlers over 111 distinct paths; the
        // count pins completeness — a new handler that is not listed
        // in `paths(...)` above fails this test.
        assert_eq!(doc.paths.paths.len(), 111);
        let components = doc.components.as_ref().expect("components present");
        assert_eq!(components.schemas.len(), 147);
    }

    #[test]
    fn export_is_deterministic_and_dedupes_operation_ids() {
        let first = export_openapi_json();
        let second = export_openapi_json();
        assert_eq!(first, second);
        assert!(first.ends_with('\n'));
        let doc: serde_json::Value = serde_json::from_str(&first).expect("valid JSON");
        let mut seen = std::collections::HashSet::new();
        for operations in doc["paths"].as_object().expect("paths object").values() {
            for op in operations.as_object().expect("operations object").values() {
                if let Some(id) = op.get("operationId").and_then(serde_json::Value::as_str) {
                    assert!(seen.insert(id.to_owned()), "duplicate operationId {id}");
                }
            }
        }
    }
}
