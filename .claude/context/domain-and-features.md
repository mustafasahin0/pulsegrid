# PulseGrid Domain & Feature Surface

PulseGrid is a multi-tenant uptime, synthetic monitoring, and incident management SaaS. Every feature belongs to an organization (`org_id`) unless explicitly marked as a public surface (e.g., public status pages, public shared dashboards, inbound ping/ingest endpoints).

The backend is Rust (Axum + SQLx/Postgres + Redis). Handlers live in `backend/src/api/*.rs` (61 modules), shared utilities in `backend/src/core/*.rs`, the check worker in `backend/src/worker/`, routes in `backend/src/app.rs`, OpenAPI in `backend/src/openapi.rs`, and schema migrations in `backend/migrations/`. The TypeScript contract mirror is `frontend/src/lib/types.ts` + `frontend/src/lib/api.ts`.

## Core Domains (`backend/src/api/`)

1. **Auth, Orgs & Governance**
   - `auth.rs`, `auth_me.rs`, `mfa.rs`, `oidc.rs` — Registration, login, JWT access + rotating refresh tokens, `/me`, TOTP MFA, OIDC SSO.
   - `orgs.rs` — Organization management, member roles (`owner` / `admin` / `member`), invites.
   - `api_keys.rs` — Org-scoped API keys (hashed at rest, shown once on creation).
   - `audit.rs` — Append-only org audit log (must redact secrets/URLs in metadata).
   - `usage.rs` — Org usage & quotas, plus AI metering (`/usage/ai`, `/usage/ai/runs`) from the `ai_runs` log.
   - `search.rs` — Cross-entity org-scoped search.

2. **Monitoring, Synthetics & Probes**
   - `monitors.rs` — HTTP/TCP/DNS/synthetic monitors, check-now, headers/credentials masking.
   - `monitor_groups.rs`, `monitor_dependencies.rs`, `monitor_revisions.rs` — Grouping, dependency graphs (with escalation hold), and revision history/restore.
   - `heartbeats.rs` — Cron/heartbeat monitors + public ping router.
   - `certificates.rs` — TLS/SSL certificate expiry monitoring.
   - `probe_agents.rs` — Distributed regional probe agents.
   - `external_dependencies.rs` — Third-party dependency tracking.
   - `services.rs` — Service catalog & dependency links.

3. **Incidents, On-Call & Escalations**
   - `incidents.rs`, `incident_comments.rs` — Incident lifecycle (open, ack, resolve), comments, postmortems.
   - `incident_recurrence.rs`, `incident_roles.rs`, `incident_templates.rs` — Similar-incident detection, responder roles, templates.
   - `action_items.rs`, `runbooks.rs` — Follow-up action items and attached runbooks.
   - `oncall.rs` — On-call schedules, overrides, and iCal.
   - `escalation_policies.rs`, `routing_rules.rs`, `silences.rs` — Alert routing, escalation chains, and silences.
   - `alert_channels.rs`, `webhooks.rs`, `inbound.rs` — Outbound alert channels/webhooks and inbound alert ingestion.
   - `agent_triage.rs` — Agentic incident triage; LLM synthesis via `core::llm` (SSRF-pinned, closed-schema, deterministic fallback) with human-approved proposed actions.

4. **Status Pages, Dashboards & Reporting**
   - `status.rs`, `status_subscribers.rs` — Authenticated management + public status pages and double-opt-in subscribers.
   - `dashboard.rs`, `dashboards.rs` — Main overview metrics + custom/public shared dashboards.
   - `analytics.rs`, `anomalies.rs`, `scorecards.rs`, `cost_profiles.rs` — Delivery health, alert fatigue, anomaly detection, reliability scorecards, downtime cost.
   - `sla_policies.rs`, `slos.rs` — SLA policies and SLO error-budget tracking.
   - `reports.rs`, `scheduled_reports.rs` — On-demand and scheduled report delivery.

5. **Operations, Automation & Config-as-Code**
   - `maintenance.rs` — One-off and recurring maintenance windows.
   - `deployments.rs` — Deployment markers correlated with incidents.
   - `workflows.rs`, `remediation.rs` — Automated workflows and remediation actions (with pending reservations & URL redaction).
   - `chaos_drills.rs` — Controlled resilience/chaos drills.
   - `config_as_code.rs` — Export/import/patch org configuration snapshots (must preserve masked credentials on round-trip).

6. **AI Platform (M1)**
   - `ai_settings.rs` — Per-org AI settings (`enabled`, `ai_first_ui`, `model`, `base_url`, `autonomy`) and BYOK key set/clear (hash-only, owner/admin, human-only). Platform key via `AGENT_LLM_*` env is the default; `AI_FIRST_UI_ENABLED` is the operator kill switch.
   - `usage.rs` (AI metering) — `GET /usage/ai` rollup and `GET /usage/ai/runs` from `ai_runs`.
   - `core::llm` — Extracted OpenAI-compatible LLM client (SSRF/pinned fetch, 64 KiB body cap, closed-schema parsing, cost estimation). `ai_settings` + `ai_runs` tables ship in `backend/migrations/20260102000000_ai_settings_usage.sql`.

## Public / Unauthenticated Surfaces

When modifying any of these routers, apply extra scrutiny to token validation, rate limiting, SSRF, and response redaction:
- `auth.rs` (login/register/refresh)
- `heartbeats.rs` (ping router)
- `inbound.rs` (ingest router)
- `status.rs` and `status_subscribers.rs` (public routers)
- `dashboards.rs` (public router)
- `oncall.rs` (calendar router)
