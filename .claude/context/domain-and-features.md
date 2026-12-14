# PulseGrid Domain & Feature Surface

PulseGrid is a multi-tenant uptime, synthetic monitoring, and incident management SaaS. Every feature belongs to an organization (`org_id`) unless explicitly marked as a public surface (e.g., public status pages, public shared dashboards, inbound ping/ingest endpoints).

## Core Domains (`backend/app/api/v1/`)

1. **Auth, Orgs & Governance**
   - `auth.py` — Registration, login, JWT access + rotating refresh tokens, `/me`.
   - `orgs.py` — Organization management, member roles (`owner` / `admin` / `writer` / `member`), case-insensitive invites (`/invite` frontend flow).
   - `api_keys.py` — Org-scoped API keys (hashed at rest, shown once on creation).
   - `audit.py` — Append-only org audit log (must redact secrets/URLs in metadata).
   - `usage.py` — Single-source-of-truth org usage & quota enforcement.
   - `search.py` — Cross-entity org-scoped search.

2. **Monitoring, Synthetics & Probes**
   - `monitors.py` — HTTP/TCP/DNS/synthetic monitors, check-now, headers/credentials masking.
   - `monitor_groups.py`, `monitor_dependencies.py`, `monitor_revisions.py` — Grouping, dependency graphs (with escalation hold), and revision history/restore.
   - `heartbeats.py` — Cron/heartbeat monitors + public `ping_router`.
   - `certificates.py` — TLS/SSL certificate expiry monitoring.
   - `probe_agents.py` — Distributed regional probe agents.
   - `external_dependencies.py` — Third-party dependency tracking.
   - `services.py` — Service catalog & dependency links.

3. **Incidents, On-Call & Escalations**
   - `incidents.py` — Incident lifecycle (open, ack, resolve), timeline, postmortems.
   - `incident_recurrence.py`, `incident_roles.py`, `incident_templates.py` — Similar-incident detection, responder roles, templates.
   - `action_items.py`, `runbooks.py` — Follow-up action items and attached runbooks.
   - `oncall.py` — On-call schedules, overrides, and iCal (`calendar_router`).
   - `escalation_policies.py`, `routing_rules.py`, `silences.py` — Alert routing, escalation chains, and silences.
   - `alert_channels.py`, `webhooks.py`, `inbound.py` — Outbound alert channels/webhooks and inbound alert ingestion (`ingest_router`).

4. **Status Pages, Dashboards & Reporting**
   - `status.py`, `status_subscribers.py` — Authenticated management + public status pages (`public_router`) and double-opt-in subscribers.
   - `dashboard.py`, `dashboards.py` — Main overview metrics + custom/public shared dashboards (`public_router`).
   - `analytics.py`, `anomalies.py`, `scorecards.py`, `cost_profiles.py` — Delivery health, alert fatigue, anomaly detection, reliability scorecards, downtime cost.
   - `sla_policies.py`, `slos.py` — SLA policies and SLO error-budget tracking.
   - `reports.py`, `scheduled_reports.py` — On-demand and scheduled report delivery.

5. **Operations, Automation & Config-as-Code**
   - `maintenance.py` — One-off and recurring maintenance windows.
   - `deployments.py` — Deployment markers correlated with incidents.
   - `workflows.py`, `remediation.py` — Automated workflows and remediation actions (with pending reservations & URL redaction).
   - `chaos_drills.py` — Controlled resilience/chaos drills.
   - `config_as_code.py` — Export/import/patch org configuration snapshots (must preserve masked credentials on round-trip).

## Public / Unauthenticated Surfaces

When modifying any of these routers, apply extra scrutiny to token validation, rate limiting, SSRF, and response redaction:
- `auth.py` (login/register/refresh)
- `heartbeats.ping_router`
- `inbound.ingest_router`
- `status.public_router` and `status_subscribers.public_router`
- `dashboards.public_router`
- `oncall.calendar_router`
