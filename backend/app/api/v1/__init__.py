"""Aggregated /api/v1 router."""
from fastapi import APIRouter

from app.api.v1 import (
    alert_channels,
    anomalies,
    api_keys,
    audit,
    auth,
    dashboard,
    dashboards,
    escalation_policies,
    external_dependencies,
    heartbeats,
    incident_roles,
    incidents,
    maintenance,
    monitor_groups,
    monitors,
    oncall,
    orgs,
    reports,
    runbooks,
    scheduled_reports,
    services,
    silences,
    sla_policies,
    slos,
    status,
    status_subscribers,
    webhooks,
    workflows,
)

api_router = APIRouter()
api_router.include_router(auth.router)
api_router.include_router(orgs.router)
api_router.include_router(monitors.router)
api_router.include_router(monitor_groups.router)
api_router.include_router(heartbeats.router)
api_router.include_router(heartbeats.ping_router)
api_router.include_router(incidents.router)
api_router.include_router(incident_roles.router)
api_router.include_router(runbooks.router)
api_router.include_router(runbooks.incident_router)
api_router.include_router(services.router)
api_router.include_router(maintenance.router)
api_router.include_router(dashboard.router)
api_router.include_router(dashboards.router)
api_router.include_router(dashboards.public_router)
api_router.include_router(webhooks.router)
api_router.include_router(api_keys.router)
api_router.include_router(alert_channels.router)
api_router.include_router(escalation_policies.router)
api_router.include_router(workflows.router)
api_router.include_router(sla_policies.router)
api_router.include_router(slos.router)
api_router.include_router(oncall.router)
api_router.include_router(silences.router)
api_router.include_router(status.router)
api_router.include_router(status_subscribers.router)
api_router.include_router(status_subscribers.public_router)
api_router.include_router(audit.router)
api_router.include_router(reports.router)
api_router.include_router(scheduled_reports.router)
api_router.include_router(anomalies.router)
api_router.include_router(external_dependencies.router)
