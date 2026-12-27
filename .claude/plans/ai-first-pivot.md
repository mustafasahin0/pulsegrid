# PulseGrid AI-First Pivot — Feature Plan

- **Slug**: `ai-first-pivot`
- **Base**: `origin/main` tip `0f1b8415f3b09c67ffdb08c0eab8dc19aafcb498` (PR #462, `rust/` renamed to `backend/`)
- **Status**: **DECISION-READY, NOT APPROVED FOR DELETION.** No retirement in this plan is finalized. Every `RETIRE-candidate` below requires explicit user sign-off (see §6) before any code, route, table, or contract is removed. This plan sequences AI builds first and retirements last.
- **Stack (verified on `origin/main`)**: Rust backend in `backend/` (Axum + sqlx/Postgres + Redis; `backend/src/api/*.rs` = 60 files, `backend/src/app.rs` mounts 340 `.route()` calls, `backend/src/worker/` sweeps, `backend/src/core/` shared utilities), Next.js frontend (`frontend/src/lib/{types,api}.ts` = 2,675 + 2,286 lines, `frontend/src/app/dashboard/*` = 44 pages + public `status/[slug]`, `d/[token]`, `invite`), nginx per-prefix locations, sqlx migrations in `backend/migrations/` (single file `20260101000000_baseline.sql`, 81 tables, frozen at old Alembic head 0081), utoipa-generated `docs/openapi.json` + `sdk/{typescript,python}` via `scripts/generate-sdks.sh`, hand-written Go Terraform provider in `terraform/` (8 resources/data sources). Python backend is retired (rollback anchor: tag `last-python-state` at `d9d9f70`); this plan builds on the Rust backend only.
- **Staleness warning**: `.claude/rules/backend-and-migrations.md` and `.claude/rules/security-and-tenancy.md` still describe the Python/Alembic/ruff/pytest stack, and `.claude/context/domain-and-features.md` still maps `backend/app/api/v1/*.py`. Treat the top of `CLAUDE.md` (Rust gates, sqlx deploy order) and the code as ground truth. Quality gates for every milestone below: `cd backend && cargo fmt --check && cargo clippy --locked --all-targets -- -D warnings && cargo test --locked` (integration tests need `TEST_DATABASE_URL`; they skip without it), `cd frontend && npm test && npm run build`, `bash scripts/generate-sdks.sh --check`, plus `docker compose config --quiet && docker compose build` when compose/Dockerfiles change, `nginx -t` and `bash scripts/e2e-smoke.sh <slug> ...` in the deployability path. Deploy order: `docker compose build` → `docker compose run --rm rust /app/pulsegrid-rust migrate` → `docker compose up -d` → `docker compose restart nginx`.
- **No open issues / PRs** at scan time (`gh issue list` / `gh pr list` on `mustafasahin0/pulsegrid` returned empty) — no duplicate in-flight work.

## 1. AI-first definition & vision

### 1.1 What "AI-first" means here (concretely)

"AI-first" is **AI as the interface and the operator**, not AI widgets inside CRUD screens. Three tests distinguish the two:

| Test | AI-as-a-feature (reject) | AI-first (target) |
| --- | --- | --- |
| Primary entry point | User opens a form/table, then clicks "Ask AI" | User types/speaks intent in a command bar / copilot; CRUD screens are power-user fallbacks, then retired |
| Who does the work | Human configures, AI annotates | AI drafts/proposes (monitor definitions, incident actions, status updates, postmortems), human approves/edits |
| Failure mode | AI box errors, human continues as before | Deterministic fallback: the non-LLM path (today's z-score anomalies, deterministic triage) keeps working when no LLM is configured or it errors |

### 1.2 The vision (target UX)

1. **Command bar / copilot as the dashboard home** (`frontend/src/app/dashboard/page.tsx` becomes a conversation + suggested-actions surface, not a KPI grid). Every other page becomes reachable by natural language and by the copilot's proposed actions.
2. **AI Incident Commander**: on incident open, an investigation runs automatically (extending today's on-demand `POST /api/v1/incidents/{id}/investigations`), produces a diagnosis with evidence, and proposes actions — acknowledge, post status update, create action item, attach runbook (the four executors already in `backend/src/core/agent_triage.rs`) plus, in M3, propose silence / escalate / assign / resolve-for-approval. Humans approve/reject; autonomy is a per-org setting (default: always-approve).
3. **NL monitor creation**: "Watch checkout API latency over 2s, alert oncall on 3 consecutive failures" → validated monitor draft (SSRF-checked, org-scoped, quota-checked) → confirm → created. The manual monitor form remains until M7.
4. **AI-written customer comms**: status-page updates drafted from incident evidence, and postmortems drafted from the incident timeline at resolution, both editable before publish.
5. **Explanation + suppression**: every anomaly event carries a plain-language explanation (why the baseline broke, which deployment/change correlates); the system proposes silences and routing changes for repeat noise instead of paging (alert-fatigue suppression).
6. **AI-generated views & briefings**: dashboards, scorecards, and scheduled reports become generated artifacts ("Show me SLO risk this week"), not hand-built charts/schedules.

### 1.3 What already proves this works (build on it, do not greenfield)

`backend/src/core/agent_triage.rs` (2,366 lines) + `backend/src/api/agent_triage.rs` (856 lines) already implement the safety pattern this whole pivot reuses:

- One `agent_investigations` row = one bounded, synchronous, **read-only** run against one incident; org scoping in the query, never a post-filter (tables without `org_id`, e.g. `check_results`, reached only through an org-scoped incident/monitor).
- Evidence scrubbed (secret-named keys masked via `core/redact.rs`, URLs stripped, length/depth capped: `EVIDENCE_MAX_ITEMS=12`, `EVIDENCE_STRING_MAX=400`, `EVIDENCE_MAX_DEPTH=4`) **before persistence and again before the LLM**.
- LLM key never leaves the process (header only; never in rows, audit, or error strings; `fallback_reason` carries a type name / fixed string, never raw exception text).
- LLM endpoint passes `core/ssrf.rs::validate_http_url` + DNS-pinning (`pin_http_url`), redirects disabled, 64 KiB bounded body read; `agent_llm_configured()` gate in `backend/src/config.rs` (env: `AGENT_LLM_API_URL`, `AGENT_LLM_API_KEY`, `AGENT_LLM_MODEL` default `gpt-4o-mini`, `AGENT_LLM_TIMEOUT_SECONDS` default 15.0; both URL and key non-blank to enable).
- Deterministic fallback: when unconfigured or the LLM fails, the deterministic synthesis still produces a summary/hypothesis and proposals.
- Proposals are **human-approved**: atomic `pending -> approved` claim (one `UPDATE ... WHERE status='pending'`) so two writers execute exactly once; approving requires `owner`/`admin`; executors park the row as `failed` before signalling 404/422.
- Frontend already wired: `frontend/src/app/dashboard/agent-triage/page.tsx` (704 lines) + `listAgentInvestigations` / `triggerIncidentInvestigation` / `approveAgentAction` / `rejectAgentAction` in `frontend/src/lib/api.ts`.
- `backend/src/api/anomalies.rs` already computes deterministic z-score baselines (`POST /anomalies/evaluate/{monitor_id}`) — M4 adds explanation on top, it does not replace the detector.

## 2. Feature audit (every router + frontend page + worker sweep)

Classification legend:

- **KEEP-foundation** — auth, tenancy, billing, security, realtime infra. Non-negotiable; never retired, only hardened.
- **AI-ENHANCE** — domain and data stay; UX/behaviour is rebuilt around AI (copilot entry, AI drafts/proposals, explanations). Manual CRUD survives until its AI replacement is proven, then is handled under §3.
- **RETIRE-candidate** — manual/CRUD surface that AI makes redundant. **NOT approved.** Each row states what AI replaces it, what data it owns, dependents, and sequencing. All require sign-off in §6.

Counts (60 files in `backend/src/api/`, incl. `mod.rs`): **KEEP-foundation 15, AI-ENHANCE 35, RETIRE-candidate 9.** Frontend: 44 `dashboard/*` pages + `status/[slug]`, `d/[token]`, `invite`, `login`, `register`, landing — pages map 1:1 to the router rows below; public pages are covered under `status` / `dashboards` / `oncall`.

### 2.1 KEEP-foundation (15)

| Router | Why keep | AI note |
| --- | --- | --- |
| `auth.rs`, `auth_me.rs`, `auth_common.rs` | Registration/login/JWT + rotating refresh; `/me`, `/orgs` | No AI. Copilot uses same session/refresh machinery. |
| `orgs.rs` | Org management, roles (`owner`/`admin`/`writer`/`member`), invites | AI autonomy level + LLM settings become org settings here (M1/M3). |
| `api_keys.rs` | Hashed-at-rest, show-once keys | Copilot/API access uses the same key model; `write`-scope synthetic `admin` principal in `deps.rs` unchanged. |
| `audit.rs` | Append-only org audit log | AI decisions MUST write here (`agent_investigation.triggered`, `agent_action.approved` already exist; M1 adds `ai.*` events, redacted). |
| `usage.rs` | Single source of truth for usage/quota | M1 adds AI token/cost metering here; quota enforcement stays. |
| `billing.rs` | Stripe plans/checkout/webhook/dunning | AI usage pricing decision (§6 D4) lands here. |
| `mfa.rs` | TOTP MFA | Unchanged. |
| `oidc.rs` | OIDC SSO providers/flows | Unchanged. |
| `probe_agents.rs` | Distributed regional probe infra (enrollment/signing) | Infrastructure, **not** AI — do not conflate with `agent_triage`. Keep. |
| `ws.rs` (`/api/ws`) | Realtime org event stream | Copilot streams progress via this; do not retire. |
| `health.rs` | `/api/health`, `/api/ready`, `/api/metrics` | Unchanged. |
| `deps.rs`, `validation.rs`, `mod.rs` | `CurrentMembership`/`CurrentPrincipal`, `require_role`, body validation | Every AI endpoint reuses these; no new auth path. |

### 2.2 AI-ENHANCE (35)

| Router | AI replacement / enhancement | Data owned (keep) | Dependents / notes |
| --- | --- | --- | --- |
| `monitors.rs` | NL creation + AI-suggested thresholds/headers (M2); copilot edits | `monitors`, `check_results`, `browser_runs`, `synthetic_runs` | Worker check engines (`worker/{http,tcp,dns,udp,grpc,browser}.rs`); Terraform `pulsegrid_monitor`. Core domain — never retire data. |
| `heartbeats.rs` | NL cron/heartbeat definition; AI flags stale/missed patterns | `heartbeats` | Public `ping` surface (unauthenticated — keep token/rate-limit scrutiny); worker `heartbeats` sweep. |
| `certificates.rs` | AI expiry-risk digest, auto-attach to incidents | `tracked_certificates` | Worker cert checks. |
| `external_dependencies.rs` | AI-inferred dependency impact, third-party outage correlation | `external_dependencies`, `external_dependency_events` | Feeds triage evidence. |
| `services.rs` | AI service discovery / ownership inference | `services`, `service_monitors`, `service_dependencies` | Feeds commander blast-radius. |
| `monitor_dependencies.rs` | AI-inferred graph, escalation hold explained | `monitor_dependencies` | Triage evidence; dashboard impact page. |
| `monitor_revisions.rs` | Keep history/audit; retire manual restore UI as M7 sub-candidate (data kept) | `monitor_revisions` | Config rollback safety net. |
| `incidents.rs` | AI Incident Commander (M3): auto-investigate, draft updates, propose actions | `incidents`, `incident_updates`, `postmortems` | Almost everything alerts into here. Lifecycle semantics unchanged. |
| `incident_comments.rs` | AI-drafted comments, @mention extraction | `incident_comments`, `incident_comment_mentions` | `core/mentions.rs`. |
| `action_items.rs` | AI-created from investigations (executor exists); AI follow-up nudges | `action_items` | Triage executor `create_action_item`. |
| `runbooks.rs` | AI generates/selects runbooks; `attach_runbook` executor already exists | `runbooks`, `incident_runbook_runs` | Do **not** retire manual CRUD until M3 commander proven. |
| `oncall.rs` | AI coverage-gap suggestions, NL schedule edits; iCal unchanged | `oncall_schedules`, `oncall_overrides` | Escalation sweep; Terraform `pulsegrid_oncall_schedule`. |
| `escalation_policies.rs` | AI-suggested chains from history; approval-gated | `escalation_policies`, `escalation_steps` | Worker `escalation` sweep (single-flight). |
| `routing_rules.rs` | AI-suggested routing, fatigue-driven suppression (M4) | `routing_rules` | Delivery path. |
| `silences.rs` | AI-proposed silences (M4) with expiry/approval | `alert_silences` | Delivery suppression. |
| `alert_channels.rs` | AI channel recommendation; secrets stay in `core/channel_secrets.rs` | `alert_channels` | Terraform `pulsegrid_alert_channel`. |
| `webhooks.rs` | AI-suggested endpoint config; delivery unchanged | `webhook_endpoints`, `webhook_deliveries` | Worker `retries`/`delivery`; Terraform `pulsegrid_webhook`. |
| `inbound.rs` | Keep unauthenticated ingest (token-scoped); AI normalizes external alerts into incidents | `inbound_events`, `inbound_integrations` | Public surface — SSRF/rate-limit scrutiny unchanged. |
| `push_subscriptions.rs` | Delivery-only; no manual CRUD product surface | `push_subscriptions` | `core/webpush.rs`. |
| `status.rs` | Public status pages **kept** (sign-off §6 D5); AI-drafted updates (M5) | `status` config on orgs | Public router; nginx locations. |
| `status_subscribers.rs` | Double-opt-in unchanged; AI-drafted subscriber notifications | `status_subscribers`, `subscriber_notifications` | Worker `subscriber_webhooks`. |
| `dashboard.rs` | Home becomes copilot (M2); legacy KPI grid demoted then removed in M7 | (aggregates) | `frontend/src/app/dashboard/page.tsx`. |
| `analytics.rs` | AI explanations over delivery health / fatigue | (aggregates) | Feeds commander context. |
| `anomalies.rs` | AI explanation + suppression proposals (M4); deterministic z-score detector stays | `anomaly_rules`, `anomaly_events` | Triage reads `anomaly_events`. |
| `cost_profiles.rs` | AI downtime-cost explanations; data kept | `service_cost_profiles` | Scorecards feed. |
| `sla_policies.rs` | AI breach-risk forecasting | `sla_policies` | SLOs. |
| `slos.rs` | AI error-budget forecasting + plain-language status | `slo_targets` | Commander evidence. |
| `reports.rs` | AI-generated reports (M5) | `report_runs` | Worker `reports` sweep (scheduled) — engine kept. |
| `retention.rs` | AI retention suggestions; purge engine unchanged | `org_retention_settings` | Worker `retention` sweep. |
| `maintenance.rs` | NL windows; AI conflict detection vs incidents/deployments | `maintenance_windows`, `maintenance_notices` | Worker `maintenance` materialize/notice sweeps; Terraform `pulsegrid_maintenance_window`. |
| `deployments.rs` | AI correlation: deployment ↔ incident explanations (already a triage tool input) | `deployments` | Triage `DEPLOYMENT_WINDOW_HOURS=6` tool. |
| `remediation.rs` | AI-proposed remediation actions, approval-gated; manual action CRUD is M7 sub-candidate | `remediation_actions`, `remediation_runs` | Worker event-driven `core/remediation.rs`; SSRF-guarded. |
| `config_as_code.rs` | NL config diffs / AI review (M6); machine export/import API **kept** (Terraform/config consumers) | `config_snapshots` | Masked-credential round-trip rule unchanged. Manual snapshot UI is M7 sub-candidate. |
| `search.rs` | Becomes NL copilot search (M2) | `saved_searches` | `frontend/src/app/dashboard/search/page.tsx`. |
| `agent_triage.rs` | **The anchor.** Generalize in M1/M3; auto-trigger, more proposal types, autonomy levels | `agent_investigations`, `agent_investigation_steps`, `agent_proposed_actions` | Frontend `agent-triage` page; `core/agent_triage.rs` safety invariants (§1.3) are the template for all AI code. |

### 2.3 RETIRE-candidate (9) — ALL REQUIRE USER SIGN-OFF (§6 D1)

| Router / page | What AI replaces it | Data owned | Dependents (why not instant-delete) | Safe now? |
| --- | --- | --- | --- | --- |
| `incident_templates.rs` + `dashboard/templates` | Commander drafts incident updates from evidence instead of templates | `incident_templates` | `incidents` creation flow may reference templates | **No** — after M3 |
| `incident_roles.rs` | AI assigns responders from on-call + history | `incident_roles` | Incident creation / assignment | **No** — after M3 |
| `incident_recurrence.rs` + `dashboard/recurring-incidents` | Triage auto-clusters (recurrence tool already exists) | `incident_clusters` (table **kept**) | `core/agent_triage.rs` recurrence tool | API/page after M3; table never dropped while triage reads it |
| `monitor_groups.rs` + `dashboard/groups` | AI clustering of monitors by service/dependency | `monitor_groups` | Monitor listing/filtering, dashboards | **No** — after M6 auto-clustering |
| `dashboards.rs` + `dashboard/views`, `d/[token]` | AI-generated views ("show SLO risk") | `custom_dashboards` | Public shared-dashboard router; nginx | **No** — after M2/M5; public links need a redirect/export plan |
| `scheduled_reports.rs` + `dashboard/reports` (schedule part) | AI briefings on cadence the user describes in NL | `scheduled_reports` | Worker `reports` sweep; `reports.rs` engine kept | **No** — after M5 |
| `scorecards.rs` + `dashboard/scorecards` | AI-generated reliability scorecards | (aggregates) | `cost_profiles`, analytics | After M5/M6 |
| `workflows.rs` (builder UI only) + `dashboard/workflows` | AI generates workflow definitions from NL | `synthetic_workflows` | Worker `workflows` execution sweep; `config_as_code` | Builder only; engine + data kept |
| `chaos_drills.rs` + `dashboard/chaos` | AI-proposed drills with blast-radius guardrails | `chaos_drills` | (isolated) | Least-coupled; still after M1 safety core |

**Not** classified RETIRE (common traps): `probe_agents` (infra, not AI), `push_subscriptions` (delivery, not a product surface), `monitor_revisions` (audit trail), `runbooks` (AI attaches them — keep until M3), `config_as_code` machine API (config consumers), `status` public pages (customer-facing; decision §6 D5), worker check engines and sweeps (the data pipeline AI reasons over).

## 3. Retirement mechanics

### 3.1 Deprecation stages (per candidate, in order, each a separate PR)

- **R0 — Hide**: remove/flag-off the frontend route + nav entry; API untouched. Reversible.
- **R1 — Read-only**: writes return `410 Gone` with a `Deprecation`/`Sunset` header and a JSON body naming the AI replacement; reads still work. Existing data stays visible.
- **R2 — Remove API**: delete router + `app.rs` mounts + `types.ts`/`api.ts` surface; regenerate `docs/openapi.json` + SDKs (`bash scripts/generate-sdks.sh`); remove nginx location if the prefix was dedicated (most prefixes share `location /api/` or segment-bounded regex — verify per prefix before touching `nginx/nginx.conf`).
- **R3 — Drop schema**: dedicated additive-then-drop sqlx migration in a separate PR after the deprecation window (§3.4), with a data export first (§3.3). **Never** combine R2 and R3 in one PR.

### 3.2 Feature-flag approach (no flag system exists today)

There is no per-org feature-flag service — only operator env kill switches in `backend/src/config.rs` (e.g. `RETENTION_ENABLED`, `RETENTION_DRY_RUN`). Introduce, in M1, a small org-scoped switch: `ai_settings` table (§4) with `ai_first_ui: bool` (default `false`) plus an operator env `AI_FIRST_UI_ENABLED` master switch (default `false`). R0 UI hiding reads `ai_first_ui`; R1 write-blocking is gated by the same flag so rollback is a settings flip, not a redeploy. Do **not** build a general flag platform in this pivot.

### 3.3 Data handling — no silent loss

Before any R3: (1) export the candidate's data via the existing `config_as_code` export (and CSV where a list export exists, sanitized via `core/csv_sanitize.rs`); (2) keep the table through the full deprecation window; (3) announce in the R0 PR description + in-app banner what is exported, where, and until when. Paying orgs keep read access (R1) for the whole window. Deletion of rows is only via the R3 migration, and only for tables no AI feature still reads (e.g. `incident_clusters` is **never** R3-dropped while triage uses it; `incident_templates` rows are archived, not purged, by retention rules).

### 3.4 Migration policy

- Additive sqlx migrations only (`backend/migrations/<timestamp>_<slug>.sql`, single linear chain off the current head — today the chain is just the baseline; the first pivot migration chains after it). New tables/nullable columns/server defaults only; working reversible `downgrade` equivalent (sqlx has no auto-downgrade — ship a paired down-migration file + document manual rollback).
- **Drops only in R3 migrations**, one domain per migration, after §3.1 R0–R2 have shipped and the window elapsed. Exception requiring written justification in the PR: a table that is provably unread (grep `git grep <table> origin/main` in both backend and frontend, plus worker) and whose owning feature never shipped AI replacement data.
- Validate every migration on Postgres via `bash scripts/e2e-smoke.sh` (CI `Deployability` runs `pulsegrid-rust migrate` then health checks); never hand-edit the baseline.

### 3.5 Contract impact per retirement (checklist, repeated per PR)

`backend/src/app.rs` mounts → `backend/src/openapi.rs` (utoipa) → `bash scripts/generate-sdks.sh` (regenerates `docs/openapi.json`, `sdk/typescript`, `sdk/python`; `--check` is a CI gate) → `frontend/src/lib/types.ts` + `frontend/src/lib/api.ts` → `nginx/nginx.conf` (only if a dedicated location exists) → Terraform provider **only** if the removed surface backs a resource (`pulsegrid_monitor`, `pulsegrid_alert_channel`, `pulsegrid_heartbeat`, `pulsegrid_maintenance_window`, `pulsegrid_oncall_schedule`, `pulsegrid_webhook`, `pulsegrid_status_page`, `pulsegrid_org` — none of the 9 RETIRE candidates back a Terraform resource today, which is why they are retirement-eligible at all; re-verify with `git grep` before each R2). Breaking SDK changes need a major-version note in the PR and a migration guide comment in the release notes.

### 3.6 Billing / usage / quotas for existing paying orgs

- No retroactive price changes; retirement never reduces a paid seat/quota. AI usage is metered separately (§4) and, pending §6 D4, is included within existing plan quotas during the transition (no new charge without sign-off).
- `usage.rs` remains the single source of truth; R1/R2 PRs must not change quota accounting for the retired feature's data (reads stay free; writes are blocked, not billed).
- If a plan's value proposition named a retired feature, that is a §6 D1 sign-off blocker, not an implementation detail.

## 4. AI build milestones (one `feature-implementer` run each)

All milestones: org-scoped queries (`org_id` in the query, never post-filter), `require_role`/`require_writer` from `backend/src/api/deps.rs` (AI writes require writer+; approvals require `owner`/`admin` like `agent_triage`), audit every AI decision via `backend/src/api/audit.rs::record_audit` (redacted via `core/redact.rs`), SSRF via `core/ssrf.rs::validate_http_url` + `pin_http_url`, deterministic fallback when unconfigured, integration tests in `backend/tests/` (need `TEST_DATABASE_URL`), cross-tenant 403/404 tests, `cargo` + `npm` + `generate-sdks.sh --check` gates.

### M1 — AI platform core (generalize `agent_triage` LLM plumbing) — *no user-facing change*

- Extract a reusable `backend/src/core/llm.rs` from `backend/src/core/agent_triage.rs`: OpenAI-compatible client, SSRF validation + DNS pinning, bounded 64 KiB body, timeout floor, strict JSON-schema validation of the reply, scrubbed-evidence prompt builder. `agent_triage` becomes a consumer; behavior must be byte-equivalent on its existing tests.
- New additive migration: `ai_settings` (`org_id` PK/FK, `llm_provider`, `llm_model`, `llm_timeout_seconds`, `autonomy_level` enum-ish text `always_approve` default, `ai_first_ui` bool, `byok_api_key_ref` — **key stored hashed/encrypted-at-rest or by reference only; never plaintext in API responses, show-once on set**), `ai_runs` (generic run log: org, kind, model, token/cost accounting, fallback reason type-name only), `ai_proposals` is **not** duplicated — reuse `agent_proposed_actions` pattern per domain or generalize it only if a second domain needs it in M1 (default: keep domain tables).
- New config: `AI_FIRST_UI_ENABLED` (master switch, default `false`), BYOK vs platform-key decision implemented as: platform key = existing `AGENT_LLM_*` env; per-org BYOK key set via admin endpoint, hashed at rest, never echoed. `agent_llm_configured()` gains an org-aware variant.
- `usage.rs`: AI token/cost metering (input/output tokens, model, cost estimate) surfaced on the usage page; quota read-only in M1.
- Safety harness: shared prompt-injection guardrails — evidence is data, never instructions (system prompt states this; user-controlled strings (monitor names, URLs, evidence blobs) are scrubbed and length-capped before prompt assembly, mirroring `SENSITIVE_KEY_PARTS`); LLM output is validated against a closed schema and clamped before persistence.
- **Acceptance**: existing `agent_triage` integration/unit tests pass unchanged; `core/llm.rs` unit tests cover SSRF rejection, oversized body, malformed JSON, injection-laden evidence not echoed into persisted rows; `ai_settings` CRUD is admin-only with cross-tenant 404 tests; `bash scripts/generate-sdks.sh --check` clean. **Blocked on §6 D3/D4.**

### M2 — Copilot command bar + NL monitor creation

- Backend: `POST /api/v1/copilot/commands` (writer+) — parse intent, return a **draft** (monitor definition / search query / navigation) for confirmation; never executes writes directly. Confirm endpoint `POST /api/v1/copilot/commands/{id}/confirm` executes through the normal monitor validation (SSRF, quota, `require_writer`).
- Frontend: command bar on `dashboard/page.tsx` + `dashboard/search/page.tsx` becomes NL-first; draft review modal (reuse `frontend/src/components/modal.tsx`); loading/empty/error states; no secrets persisted in `localStorage`.
- **Acceptance**: NL monitor draft → confirm creates a monitor identical to form-created one; invalid/SSRF URLs rejected with 422 before any write; member role gets 403 on confirm; deterministic fallback message when LLM unconfigured (draft form still available). **Depends on M1.**

### M3 — AI Incident Commander

- Auto-trigger investigation on incident open (worker hook in `worker/incidents.rs` or incident-create path), not only on-demand; expand `agent_triage` proposal executors: `propose_silence`, `propose_escalation`, `propose_assignment`, `propose_resolution` (resolution always requires `owner`/`admin` approval regardless of autonomy level).
- Autonomy levels in `ai_settings`: `always_approve` (default) → `low_risk_auto` (acknowledge + status draft only, everything else still approved) → `full_auto` (disabled unless §6 D2 explicitly enables it). Every auto-executed action is audit-logged with model + confidence + evidence hash.
- Frontend: commander view on `dashboard/incidents` (investigation, diagnosis, pending proposals with approve/reject inline); `agent-triage` page becomes the run history.
- **Acceptance**: incident open → investigation row + proposals without manual trigger; approval claim atomicity test (concurrent approves execute once); member cannot approve; unconfigured LLM still produces deterministic proposals; cross-tenant 404. **Depends on M1; gates M7 retirements of templates/roles/recurrence.**

### M4 — Anomaly explanation + alert-fatigue suppression

- `anomalies.rs`: on evaluation, attach an AI explanation (plain language, evidence-scoped: baseline stats, window, correlated deployment) stored on `anomaly_events`; deterministic event still raised without LLM.
- Suppression proposer: repeated noise → propose silence / routing change as an `agent_proposed_actions`-style approval flow (reuse M1 pattern).
- **Acceptance**: explanation present with LLM, absent-but-event-raised without; hallucination guard — explanation may only cite fields in the scrubbed evidence payload (schema-validated); suppression proposals require approval. **Parallel with M3 after M1.**

### M5 — AI status updates, postmortems & briefings

- Status update drafting from incident evidence (M3 proposals `post_incident_update` extended); postmortem drafting at incident resolution (`postmortems` table already in baseline) — human edits before publish.
- Briefings: NL-described cadence generates reports via the existing `reports`/`report_runs` engine; this is the replacement for `scheduled_reports` CRUD.
- **Acceptance**: drafted update/postmortem are never auto-published; subscriber notifications only after publish; scheduled-briefing replacement covers the `scheduled_reports` happy paths. **Depends on M3 (evidence); gates `scheduled_reports` retirement.**

### M6 — AI configuration: NL config diffs, clustering, SLO/cost explanation

- `config_as_code`: NL change → proposed diff (masked-credential-safe round-trip preserved) → confirm → apply; services/monitor auto-clustering replaces `monitor_groups`; SLO breach-risk + cost explanations on `slos`/`cost_profiles` pages.
- **Acceptance**: diff preview shows exactly what changes; applying a diff never clobbers stored secrets with masked placeholders; clustering is advisory until approved. **Depends on M2; gates `monitor_groups`, `scorecards` retirements.**

### M7 — Deprecation wave 1 (R0/R1 only — no API removal, no drops)

One PR per candidate (or per tightly-coupled pair), in this order: `incident_templates`, `incident_roles`, `incident_recurrence` (page/API read-only; table kept), `monitor_groups`, `scheduled_reports`, `scorecards`, `workflows` builder, `chaos_drills`. Each: hide UI behind `ai_first_ui`, block writes with `410 Gone` + AI-replacement pointer, export note in PR. **Blocked on §6 D1 sign-off per candidate + its replacement milestone (M3/M5/M6) merged.**

### M8 — API removal & schema drop (R2/R3, dedicated migrations)

One PR per domain: remove router/mounts, regenerate SDKs, remove nginx location if dedicated, then a **separate** R3 PR drops the table after the deprecation window (§3.4). Only after M7 and a defined window (suggested: ≥ 2 release cycles / 30 days, §6 D1). **Blocked on §6 D1 + window elapsed.**

## 5. Sequencing & dependencies

```
M0 decisions (§6) ──> M1 ──> M2 ──> M6 ──> M7 (groups/scorecards)
                        │      └────> M3 ──> M4 (parallel with M3)
                        │              ├──> M5 ──> M7 (templates/roles/recurrence/scheduled_reports/workflows/chaos)
                        └──────────────┴────> M7 (R0/R1) ──> window ──> M8 (R2, then R3)
```

- **Hard dependencies**: M1 before everything AI. M3 before retiring `incident_templates`/`incident_roles`/`incident_recurrence`. M5 before retiring `scheduled_reports`. M6 before retiring `monitor_groups`/`scorecards`. M7 before M8, always.
- **Parallelizable**: M3 + M4 after M1 (different routers; both touch `agent_triage` only via M1's `core/llm.rs` — coordinate, do not both edit `core/agent_triage.rs` in the same window). M2 frontend shell may start in parallel with M1 only if it targets a draft-only stub API (prefer sequential — M2 is small).
- **Phase 1 scope** (M0–M3 + M4): copilot + commander. **Explicitly OUT of phase 1**: any R2/R3 retirement, BYOK billing changes, `full_auto` autonomy, public status-page redesign, Terraform provider changes, general feature-flag platform, replacing the check-worker engines.

## 6. Open decisions for the user (sign-off required — blocking milestones)

> **None of the retirements below are finalized. Do not implement M7/M8 for a candidate until its decision is marked APPROVED here (or in a follow-up issue/comment).**

1. **D1 — Retire candidate approval (per candidate, M7/M8 blocked until approved):** Approve, keep, or defer each of: `incident_templates`, `incident_roles`, `incident_recurrence` (API/page only), `monitor_groups`, `dashboards` (custom/public builder), `scheduled_reports`, `scorecards`, `workflows` (builder only), `chaos_drills`. Also: deprecation window length before R3 drops (suggested ≥ 30 days / 2 release cycles) and whether public shared-dashboard links (`d/[token]`) get redirects after retirement.
2. **D2 — Autonomy level (M3 blocked until answered):** Default `always_approve` (AI proposes, human approves everything) vs allowing `low_risk_auto` (acknowledge/status drafts auto-execute) vs `full_auto` (AI may resolve/silence/escalate without approval). Resolution actions require `owner`/`admin` approval in all cases — confirm or override.
3. **D3 — LLM provider & BYOK (M1 blocked until answered):** Platform key only (operator `AGENT_LLM_*` env, OpenAI-compatible, current design) vs per-org BYOK (org key, hashed at rest) vs both. Which provider(s)/models are approved (current default `gpt-4o-mini`)? Is self-hosted/local endpoint (SSRF-pinned) allowed?
4. **D4 — AI billing model (M1/M3 blocked until answered):** AI usage included in existing plan quotas during transition (recommended) vs new AI metered add-on vs per-seat AI pricing. Cost cap / quota-exceeded behaviour (fallback to deterministic, never hard-fail monitoring).
5. **D5 — Public status pages & dashboards (M5/M7 blocked until answered):** Keep public status pages in manual form alongside AI drafting (recommended) vs AI-only authoring? Keep custom dashboards as a manual product vs AI-generated views only?
6. **D6 — Phase-1 ambition & timeline:** Phase 1 = M0–M4 (copilot + commander + anomaly explanation) only, with M5+ gated on usage data? Or commit to M5/M6 in the first phase? Target ship window for M1 (AI core) — it gates everything.

## 7. Risks & mitigations

| Risk | Mitigation (already in codebase / planned) |
| --- | --- |
| LLM cost / latency spikes | `agent_llm_timeout_seconds` (15s default, floored 1s), 64 KiB bounded body, `LLM_EVIDENCE_MAX_CHARS=12_000`; M1 token/cost metering in `usage.rs`; quota-exceeded → deterministic fallback, monitoring never blocked. |
| Hallucination on incident data | Closed JSON schema + clamping (`parse_llm_response`); system prompt forbids inventing telemetry/URLs/hostnames; proposals are human-approved; confidence clamped `CONFIDENCE_MIN=35..MAX=95`; explanation cites only scrubbed evidence fields (M4). |
| Prompt injection via monitor names / URLs / evidence | Evidence treated as data, never instructions; scrubbing (`core/redact.rs`, `SENSITIVE_KEY_PARTS`) + length/depth caps before prompt assembly; no free-form tool execution from LLM text — executors are a fixed allowlist (`execute()` match in `core/agent_triage.rs`). |
| Tenancy leakage in LLM context | Org scoping in the query before any evidence is built; `check_results`/`incident_runbook_runs` reached only via org-scoped incident/monitor; cross-tenant 403/404 tests per milestone. |
| Auditability of AI decisions | Every run/proposal/decision audit-logged (`agent_investigation.triggered`, `agent_action.approved` pattern; M1 `ai.*` events) with model, confidence, scrubbed evidence, actor; no raw LLM key or exception strings persisted. |
| SDK / Terraform breakage | Retirements only after replacement ships; `bash scripts/generate-sdks.sh --check` CI gate; none of the 9 candidates back a Terraform resource today (re-verify per R2); version/migration note in each R2 PR. |
| User trust during deprecation | R0–R1 before R2/R3, data export + read-only window, in-app banner naming the AI replacement, rollback via `ai_first_ui` flip; no silent data loss (§3.3). |
| LLM outage / unconfigured | Deterministic fallback is a first-class path (today's triage + z-score anomalies already work without an LLM); copilot degrades to form/search, never to an error page. |
| Stale Python-era rules mislead implementers | This plan flags it (§header); M1 PR should refresh `.claude/rules/backend-and-migrations.md` / `security-and-tenancy.md` / `domain-and-features.md` to the Rust/sqlx reality as part of the same change. |

## 8. File-by-file starting points (Milestone 1 — so an Assigned-mode run can start immediately)

1. `backend/src/core/llm.rs` (**create**) — extracted OpenAI-compatible client + SSRF/pinned fetch + bounded body + schema validation; port from `backend/src/core/agent_triage.rs` lines ~1240–1490 (`llm_user_prompt`, `parse_llm_response`, `synthesize_*`).
2. `backend/src/core/agent_triage.rs` (**modify**) — consume `core/llm.rs`; keep all safety invariants and existing tests green.
3. `backend/src/core/mod.rs` (**modify**) — `pub mod llm;`.
4. `backend/migrations/<ts>_ai_settings_usage.sql` (**create**) — additive `ai_settings` + `ai_runs` tables; chain after baseline.
5. `backend/src/config.rs` (**modify**) — `AI_FIRST_UI_ENABLED`; org-aware LLM-configured helper; BYOK settings.
6. `.env.example` (**modify**) — document new keys (never real values).
7. `backend/src/api/orgs.rs` or new `backend/src/api/ai_settings.rs` (**create**) — admin-only org AI settings CRUD + BYOK set (show-once, hashed at rest).
8. `backend/src/app.rs` (**modify**) — mount new routes; `backend/src/openapi.rs` (**modify**) — register paths/schemas.
9. `backend/src/api/usage.rs` (**modify**) — AI token/cost metering surface.
10. `frontend/src/lib/types.ts`, `frontend/src/lib/api.ts` (**modify**) — `AiSettings`, `AiRun` types + helpers; `frontend/src/app/dashboard/settings/page.tsx` (**modify**) — AI settings section (admin only).
11. `backend/tests/ai_settings.rs`, `backend/tests/ai_llm.rs` (**create**) — happy paths, SSRF/malformed-JSON rejection, RBAC, cross-tenant isolation, fallback-when-unconfigured.
12. `backend/tests/agent_triage*` existing suite (**must stay green**) — regression guard for the extraction.

Subsequent milestones follow the same pattern: one router/core file + one additive migration + `app.rs`/`openapi.rs` + `types.ts`/`api.ts` + integration tests + `generate-sdks.sh --check` + E2E.
