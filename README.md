# PulseGrid

Production-ready, multi-tenant SaaS **Uptime Monitoring, Synthetic Monitoring & Incident Management** platform — monitors, SLOs, on-call, incident response, public status pages and executive reporting in a single Docker Compose stack.

[![CI](https://github.com/mustafasahin0/pulsegrid/actions/workflows/ci.yml/badge.svg)](https://github.com/mustafasahin0/pulsegrid/actions/workflows/ci.yml)
[![Release: V16.4](https://img.shields.io/badge/release-V16.4-emerald)](#release-history)

## Features

**Monitoring**

- HTTP(S) checks with method, expected status and keyword assertions, plus rich
  header/body assertions and degraded-latency thresholds
- TCP port-connect checks and **TLS certificate expiry monitoring** with
  configurable warning thresholds (automatic warning incidents) and an
  org-wide certificate inventory
- **Heartbeat / cron-job monitoring** with secret ping URLs and overdue detection
- **Synthetic multi-step API workflows** with variable passing between steps
- **Multi-region probes** with per-region results and p50/p95/p99 latency
  percentiles
- **Self-hosted probe agents** — token-authenticated trusted runners
  (`pg_agent_…`, shown once) that execute assigned http/tcp monitors from
  your own network and post results into the same incident pipeline
- Latency tracking, uptime statistics and check history, plus on-demand
  `check-now` runs
- Monitor **groups, tags and bulk operations**; per-org **quotas & usage
  metering** (monitors, members, webhooks, status subscribers)
- **Monitor configuration revisions** — every effective update is
  snapshotted; browse the history, **diff** any two versions field by
  field and one-click **restore**

**Incidents & response**

- Automatic incident open/resolve on status changes, plus manual incidents,
  acknowledgement and **MTTA/MTTR** tracking
- Incident **timelines** with public/private updates
- **Incident roles**, **runbooks with checklist execution** and **incident
  templates** for quick-declare workflows
- **Postmortems** with Markdown export
- **Incident recurrence detection** — fingerprint + title-similarity lookup
  of similar past incidents, and automatic **recurrence clusters** that group
  repeat patterns
- **Maintenance windows** — one-off or **recurring** (daily/weekly/monthly
  rules with an optional end date), **planned subscriber notices**, a
  dashboard **month-calendar** view and a public **RFC 5545 .ics feed**;
  plus **alert silences** and notification suppression
- **On-call schedules** with rotation overrides and **escalation policies**
- **Deployment & release tracking** with incident correlation, and **chaos /
  GameDay drills** for planned resilience exercises
- **Auto-remediation actions** — webhook calls fired automatically when an
  incident opens: org-wide or per-monitor, with cooldowns, body templates,
  test fire & a run log
- **Monitor dependencies & cascade suppression** — when an upstream dependency
  is already down, the downstream incident opens suppressed and skips alerts,
  webhooks, subscriber notifications & remediation
- **Action items** — structured incident follow-up tracker with owners,
  priorities, due dates, overdue detection and incident/postmortem links

**SLOs & reporting**

- **SLOs with error budgets** and burn-rate alerts
- SLA policies with **CSV/JSON report export**
- **Weekly reliability scorecards** — 0–100 letter-graded scores per monitor
  group (uptime, error budget, MTTR, incident volume) with trend sparklines
  and CSV export
- **Scheduled reports** / executive digests
- **Downtime cost & business impact calculator** — per-service cost profiles,
  severity breakdown and SLA penalties
- **Anomaly detection** with per-monitor latency baselines (z-score alerts)
- **Team health / alert-fatigue analytics** — pages received per user
  (including off-hours load), noisiest monitors with flap counts and tuning
  suggestions, fast-auto-resolve ratio and ack-latency percentiles, with
  JSON + CSV export
- **Audit logs** for organization mutations

**Alerting & integrations**

- **Alert channels**: Slack incoming webhooks and email (SMTP, with a log-only
  dev fallback) — dispatched on incident open/resolve from the worker
- **Notification routing rules** with a route simulator
- Outbound **webhooks** with HMAC-SHA256 signatures, delivery logs and test
  delivery
- **Inbound alert integrations**: token-based webhook ingestion with optional
  automatic incident creation
- **External dependency tracking** for third-party services

**Status pages & dashboards**

- Public **status page** per organization (`/status/{slug}`) with branding,
  announcement banner, **SVG badge** and **RSS feed**
- **Status history page** (`/status/{slug}/history`) — month-grouped incident
  archive and a per-monitor 90-day **uptime calendar**, plus a
  machine-readable `/status/{slug}/history.json` feed
- **Scheduled maintenance** on the status page with an **Add to calendar
  (.ics)** link — a public RFC 5545 feed at
  `/status/{slug}/maintenance.ics`
- Status page **subscribers** with email notifications and incident broadcasts
- **Custom dashboards** with shareable public views (`/d/{token}`)
- Live dashboard updates over **WebSockets** (`/api/ws`, JWT via the
  `Sec-WebSocket-Protocol` header — never the URL, issue #79 — Redis
  pub/sub fan-out)
- **Service catalog** with dependency graph
- **Unified global search** across monitors, incidents, services, runbooks and
  deployments, with saved queries

**Platform & security**

- **Config-as-code**: JSON export/import of monitors & SLOs with dry-run
  previews and snapshot history
- Organization **invites** (7-day tokens) and owner/admin/member RBAC
- **API keys** (`pg_live_…`, SHA-256 hashed, shown once) accepted via the
  `X-API-Key` header alongside JWT auth
- **Rate limiting** on `/api/v1/auth/*` and public status-subscription
  endpoints — Redis fixed-window counters, 20 req/min per client IP
  (X-Forwarded-For aware), `429` + `Retry-After`, fails open when Redis is down
- Prometheus metrics (`/api/metrics`) behind a `METRICS_TOKEN` scrape secret
  (`401` for anonymous scrapes, `403` while the token is unset); health and
  readiness probes (`/api/health`, `/api/ready`) stay public
- Demo tenant auto-seeded on first start (`SEED_DEMO_DATA`, on by default)
- CI on every push/PR to `main`: Rust fmt/clippy/test, frontend build, and
  `docker compose` validation/build — see [`.github/workflows/ci.yml`](.github/workflows/ci.yml)
- Security model & vulnerability reporting: [SECURITY.md](SECURITY.md)

## New in V11 — API endpoints

| Endpoint | What it does |
|---|---|
| `GET /api/v1/monitors/{id}/revisions` | Monitor configuration revision history (newest first) |
| `GET /api/v1/monitors/{id}/revisions/diff?from=&to=` | Field-level diff between two revisions |
| `GET /api/v1/monitors/{id}/revisions/{revision_id}` | One revision snapshot |
| `POST /api/v1/monitors/{id}/revisions/{revision_id}/restore` | Restore a monitor to a past revision |
| `GET /api/v1/incidents/{id}/similar` | Top-5 similar incidents (fingerprint match first, then title similarity) |
| `GET /api/v1/incident-clusters` | Recurring-incident clusters, sorted by occurrence (optional `?days=` window) |
| `GET /api/v1/incident-clusters/{cluster_id}` | Single cluster detail |
| `GET /api/v1/analytics/alert-fatigue?days=30` | Team health report: pages per user, off-hours load, noisiest monitors, ack latency (1–365 days) |
| `GET /api/v1/analytics/alert-fatigue/export.csv?days=30` | Same report as a CSV download |
| `GET /api/v1/public/status/{slug}/history?months=3` | Public incident archive grouped by month (1–12) |
| `GET /api/v1/public/status/{slug}/calendar?days=90` | Public per-day uptime calendar per monitor (1–365) |
| `GET /status/{slug}/history.json` | Pretty public JSON feed — nginx rewrites it to the Rust API endpoint; supports `?months=` |

Frontend: the status **history page** lives at `/status/{slug}/history`
(linked from the status page header).

## New in V12.1 — Auto-remediation actions

When an incident opens, the worker fires any matching **enabled remediation
actions**: org-wide or scoped to a single monitor, with per-action cooldowns,
JSON headers, and a body template supporting `{{monitor.name}}` and
`{{incident.id}}`. Every fire is recorded as a run (`success` / `failed` /
`skipped` — skipped means the cooldown was still active).

| Endpoint | What it does |
|---|---|
| `GET /api/v1/remediation-actions` | List the org's remediation actions |
| `POST /api/v1/remediation-actions` | Create an action (owner/admin) |
| `GET /api/v1/remediation-actions/{id}` | One action |
| `PATCH /api/v1/remediation-actions/{id}` | Update fields (owner/admin; omit = keep, `null` = clear) |
| `DELETE /api/v1/remediation-actions/{id}` | Delete an action and its run log (owner/admin) |
| `POST /api/v1/remediation-actions/{id}/test` | Fire once now — bypasses cooldown, recorded as a run (owner/admin) |
| `GET /api/v1/remediation-actions/{id}/runs?limit=50` | Run history, newest first |

Frontend: the **Remediation** page lives at `/dashboard/remediation` —
list/create/edit actions, enable/disable, test fire, and a per-action run log.

## New in V12.2 — Monitor dependencies & cascade suppression

Declare which monitors **depend on** which. When a monitor goes down while
one of its upstream dependencies is already down, its incident opens with
`suppressed_by_dependency = true`: the failure is collateral, so **alerts,
outbound webhooks, subscriber notifications and remediation actions are all
skipped** (the incident still appears on dashboards, wearing a Suppressed
badge). Resolution is symmetric — a suppressed incident resolves silently.
Paused monitors never suppress (their cached status goes stale).

Remediation is skipped for suppressed incidents deliberately: a down
downstream monitor usually points at the upstream failure, and automated
actions (restarts, rollbacks) risk acting on the wrong target.

| Endpoint | What it does |
|---|---|
| `GET /api/v1/monitors/{id}/dependencies` | Both directions (`depends_on` + `used_by`), enriched with names & the target's status |
| `POST /api/v1/monitors/{id}/dependencies` | Add an edge (owner/admin; 422 on self/cycle, 409 on duplicate, 404 on foreign monitor) |
| `DELETE /api/v1/monitors/{id}/dependencies?depends_on_monitor_id=` | Remove one edge (owner/admin) |
| `GET /api/v1/monitor-dependencies/graph` | Org graph: monitors involved in ≥1 edge (nodes) + directed edges |

Frontend: a **Dependencies** tab on the monitor detail panel (list, add,
remove edges) and a **Suppressed** badge on the incidents list & detail.

## New in V12.3 — Reliability scorecards

Every monitor group (and an **Ungrouped** catch-all row for loose monitors)
gets a weekly **reliability scorecard**: a 0–100 score per 7-day bucket
with a letter grade and a trend delta vs the previous week. The score is a
weighted mean of four components, and components with no data that week
are dropped — the remaining weights renormalize, so the score always
reflects what the week actually observed:

| Component | Weight | Definition |
|---|---|---|
| Uptime | 40% | % of good checks (`up` + `degraded` count as good — the V3.4 convention) |
| Error budget | 25% | Mean remaining weekly error budget % across the group's SLO-covered monitors (strictest target per monitor) |
| MTTR | 20% | Linear 100 → 0 over the mean resolution time of incidents resolved that week, hitting 0 at 4 h |
| Incidents | 15% | 100 − 25 per incident that started that week (floor 0) |

Grades: **A ≥ 90, B ≥ 80, C ≥ 70, D ≥ 60, else F** (evaluated on the
rounded score). V12.2 suppressed (cascade) incidents never count against a
downstream service. A week with no checks and no incidents scores nothing
(shown as a gap, not a zero).

| Endpoint | What it does |
|---|---|
| `GET /api/v1/scorecards?weeks=8` | Per-group weekly scores, grades & trend (weeks bounded 1–26, default 8; any member can read) |
| `GET /api/v1/scorecards/export.csv?weeks=8` | The same data as a flat CSV (meta rows include the component weights) |

Frontend: the **Scorecards** page lives at `/dashboard/scorecards` —
grade table with per-row trend sparklines, 4/8/12/26-week selector,
current-week uptime/incidents/MTTR columns and a CSV export button.

## New in V12.4 — Action items

Structured follow-up tracker: turn incident & postmortem lessons into
assignable, trackable items. Each item has a **priority** (low/medium/high),
a **status** (open → in_progress → done), an optional **owner** (any org
member) and an optional calendar **due date**; items can link to an incident
and/or a postmortem. The links are `SET NULL` on delete — follow-ups survive
the source going away. `completed_at` is API-managed: stamped when an item
transitions to done, cleared when it is reopened. **Overdue** = due date
strictly before today and status not done (due today is not overdue).

| Endpoint | What it does |
|---|---|
| `GET /api/v1/action-items` | List with filters: `status`, `owner` (user id), `overdue` (true/false) |
| `POST /api/v1/action-items` | Create — validates linked incident/postmortem/owner belong to the org (foreign or missing → 404) |
| `GET /api/v1/action-items/{id}` | Single item |
| `PATCH /api/v1/action-items/{id}` | Partial update; explicit nulls clear the incident/postmortem/owner/due-date fields |
| `DELETE /api/v1/action-items/{id}` | Delete |
| `GET /api/v1/action-items/summary` | open / in_progress / done / overdue counts for the org |
| `GET /api/v1/incidents/{id}/action-items` | Items linked to one incident |

RBAC matches incidents: any member can read, owner/admin can mutate.

Frontend: a new **Action Items** page at `/dashboard/action-items` — summary
tiles, status/owner/overdue filters, a table with inline status cycling and
a create/edit modal — plus an action-items panel on the incident detail view
and inside the postmortem editor.

## New in V13 — Recurring maintenance, notices, calendar & ICS feed

**V13.1 — Recurring maintenance windows.** A window can repeat **daily**,
**weekly** (with weekday selection) or **monthly**, every N periods, with an
optional **until** date. The first occurrence is the template row; the worker
materializes upcoming occurrences as child rows ahead of time, and the API
expands any not-yet-materialized ones on the fly for previews. Cancelling a
series removes all future occurrences. An active window **never pauses
monitoring** — checks keep running; the window only suppresses the incidents
and alerts they would otherwise raise.

**V13.2 — Maintenance notices & public upcoming maintenance.** Opting a
window into **email notices** schedules three planned notices for status
subscribers — 24 h reminder, 1 h heads-up and start notice — each tracked as
`pending` / `sent` / `failed` / `skipped`. Windows flagged public appear
under **"Scheduled maintenance"** on the org's status page.

**V13.3 — Maintenance calendar & ICS feed.** The Maintenance dashboard gains
a **List/Calendar toggle**: a month view (prev/next month, Monday-first
grid) of every maintenance occurrence overlapping the visible range —
one-offs, materialized series occurrences and virtual expansions of
templates alike, deduped and colored by lifecycle (upcoming/active/ended),
with a per-event detail modal. Public windows also get an **RFC 5545
`text/calendar` feed** with stable UIDs (30-day lookback, 180-day lookahead)
at `/status/{slug}/maintenance.ics` — nginx maps the pretty URL, so it can be
subscribed to directly from any calendar app. The status page links it as
**"Add to calendar (.ics)"**.

| Endpoint | What it does |
|---|---|
| `POST /api/v1/maintenance-windows` | Now accepts `recurrence`, `recurrence_interval`, `recurrence_days`, `recurrence_until`, `is_public` and `notify_subscribers` (V13.1/V13.2) |
| `GET /api/v1/maintenance-windows/{id}/occurrences` | Upcoming occurrences of a recurring window (V13.1) |
| `GET /api/v1/maintenance-windows/notices?window_id=` | Planned subscriber notices for a window (V13.2) |
| `GET /api/v1/maintenance-windows/calendar?start=&end=` | Org-scoped occurrences overlapping a date range — defaults to the current month, max 366 days (V13.3) |
| `GET /api/v1/public/status/{slug}/maintenance` | Upcoming public windows for the status page (V13.2) |
| `GET /api/v1/public/status/{slug}/maintenance.ics` | RFC 5545 calendar feed of public windows; pretty URL `/status/{slug}/maintenance.ics` via nginx (V13.3) |

Frontend: the **Maintenance** page (`/dashboard/maintenance`) gains the
List/Calendar toggle with the month-calendar view and event detail modal;
the public status page lists scheduled maintenance with an **Add to calendar
(.ics)** link.

## New in V14 — Delivery reliability: retries, dead-letter & health

Every outbound delivery is now attempted, retried with exponential
backoff on transient failure, logged, and visible in a dead-letter queue
when exhausted. Shared helpers live in `backend/src/core/delivery.rs`
(`compute_backoff_seconds`, `is_retryable`: transport errors, 429 and 5xx
retry; other 4xx are terminal).

**V14.1 — Webhook retries & dead-letter queue.** Outbound webhooks gain
per-endpoint `max_attempts` (default 5, bounded 1–10; 1 = legacy
single-shot). Each attempt is a log row sharing a `group_id`, with status
`delivered` / `retry_scheduled` / `failed` / `dead` (dead = exhausted).
The worker sweep re-POSTs due payloads verbatim; terminal deliveries can
be replayed manually from the deliveries drawer.

**V14.2 — Alert notification ledger & retries.** Slack/email alert sends
(including escalation-step notifications) write `notification_deliveries`
ledger rows — with a sanitized retry payload that never contains the
Slack webhook URL (re-read from channel config at retry time). Transient
failures retry with backoff (max 4 attempts); silences still gate before
any row exists. Per-channel delivery logs support manual replay.

**V14.3 — Status-subscriber webhook delivery.** Webhook subscribers'
broadcast rows are finally delivered: the worker sweep POSTs the public
incident payload (unsigned — subscribers have no secret) with
`X-PulseGrid-Event` / `X-PulseGrid-Source: status-subscription` headers,
retrying with backoff up to 4 attempts before terminal `failed`.

**V14.4 — Delivery health & dead-letter console.** A new **Deliveries**
dashboard page aggregates logical deliveries (by latest attempt per
`group_id`; subscriber rows count directly) per webhook endpoint, alert
channel and webhook subscriber — attempts, delivered, failed/dead,
success rate, last error — with a unified dead-letter queue whose rows
replay through the V14.1/V14.2 endpoints (subscriber rows have no replay).

| Endpoint | What it does |
|---|---|
| `POST /webhooks/{id}/deliveries/{delivery_id}/retry` | Replay a terminal webhook delivery as a fresh attempt (V14.1) |
| `GET /alert-channels/{id}/deliveries` | Alert-channel notification ledger (V14.2) |
| `POST /alert-channels/deliveries/{delivery_id}/retry` | Replay a terminal notification (V14.2) |
| `GET /analytics/delivery-health?days=30` | Per-target logical-delivery health over the trailing window (V14.4) |
| `GET /analytics/delivery-health/export.csv?days=30` | Same delivery-health data as flat CSV (V14.4) |
| `GET /analytics/deliveries/dead-letter?limit=` | Unified dead-letter queue across webhooks, notifications and subscriber webhooks (V14.4) |

## New in V15 — Expanding reach: DNS checks, new alert channels, schedules & calendars

**V15.1 — DNS record monitors.** A third monitor type, `dns`, sits beside
`http` | `tcp`: the worker resolves the configured record type
(`A` | `AAAA` | `CNAME` | `MX` | `TXT` | `NS`) for the target hostname
(dnspython, in a thread; timeout from `timeout_ms`). Any non-empty
answer is up unless an expected value is set — a case-insensitive
substring that any answer must contain. NXDOMAIN, timeouts, empty
answers and mismatches are down with descriptive errors; latency
feeds the usual degraded threshold. Non-DNS monitors clear their DNS
fields back to the defaults.

**V15.2 — Telegram, Discord & Microsoft Teams alert channels.** Three
new channel types (`{"bot_token", "chat_id"}` for Telegram — text-only
Bot API posts; `{"webhook_url"}` for Discord/Teams) dispatch through
the same V14.2 notification ledger as Slack/email, including
escalation steps and retries. The sanitized retry payload stays
secret-free (`{"text"}` only): tokens and webhook URLs are re-read
from channel config at every attempt. Config can also be rotated via
PATCH.

**V15.3 — Alert-channel active-hours schedules.** Each channel may
carry receiving windows (`{"days", "start", "end", "timezone"}`,
0 = Monday; `end <= start` crosses midnight, evaluated per-window in
its own `zoneinfo` zone). Outside its windows a channel receives
nothing — no send and no ledger row, the same gating point silences
use. Already-ledgered retries and manual replays are **not** re-gated
(they complete an accepted notification rather than dispatching a new
one). `null` clears the schedule back to always-active.

**V15.4 — On-call calendar (.ics) feed.** Owners/admins mint a stable
token per on-call schedule (revoke to rotate) and anyone holding it
can subscribe calendar apps to a public RFC 5545 feed: one all-day
event per day for the next 90 days naming the responder at that day's
handoff instant — overrides applied over their ranges — with stable
`<schedule-id>-<date>@pulsegrid` UIDs. nginx also serves the pretty
`/status/oncall/{token}.ics` URL.

| Endpoint | What it does |
|---|---|
| `POST /monitors` (`monitor_type: "dns"`) | DNS record monitor with `dns_record_type` / `dns_expected_value` (V15.1) |
| `POST /alert-channels` (`type: "telegram" \| "discord" \| "teams"`) | Chat-service alert channels via the notification ledger (V15.2) |
| `POST` / `PATCH /alert-channels` (`active_hours`) | Per-channel receiving windows; PATCH `null` clears (V15.3) |
| `POST /oncall/schedules/{id}/calendar-token` | Mint-or-return the public .ics feed token — owner/admin (V15.4) |
| `DELETE /oncall/schedules/{id}/calendar-token` | Revoke the feed token — owner/admin (V15.4) |
| `GET /oncall/calendar/{token}.ics` | Public RFC 5545 on-call feed, next 90 days (V15.4; pretty URL `/status/oncall/{token}.ics`) |

## New in V16 — Private probe agents (self-hosted runners)

An organization can enrol **probe agents**: trusted, self-hosted runners
that execute assigned monitors from inside your network and post results
back into the exact same incident pipeline the cloud worker uses.

**V16.1 — Agent registry & token auth.** Owners/admins create agents under
**Probe Agents** (`/dashboard/agents`); the `pg_agent_…` token is shown
**exactly once** — only its SHA-256 hash and a display prefix are stored.
Agents authenticate with the `X-Agent-Token` header (heartbeat stamps
`last_seen_at`; "online" = active and seen within 120s). Revoke access any
time by disabling or deleting the agent.

**V16.2 — Monitor assignment & job polling.** Any http/tcp monitor can be
assigned to an agent (`probe_agent_id` on monitor create/update; explicit
`null` clears). The cloud worker then **skips** assigned monitors — the
agent polls `GET /probe-agents/me/jobs` for due work (never mutating
`last_checked_at`) and executes each job once (*regions are ignored for
agent-assigned monitors*). DNS monitors cannot be assigned in V16 (422)
and always run on PulseGrid cloud. Agent-assigned monitors may target
private/internal addresses (the trusted runner executes them; the cloud
SSRF guard still applies to unassigned monitors, and cloud check-now is
unavailable for assigned monitors).

**V16.3 — Result ingestion.** Agents post executed checks to
`POST /probe-agents/me/results`; results persist as check rows tagged
`region = agent:<agent_id>` and flow through the worker's apply path —
incidents, failure thresholds, maintenance and cascade suppression,
alerts, webhooks and remediation behave identically to cloud checks.
Ingestion is **at-least-once (no dedupe in V16)**: retries create extra
rows, so agents should post promptly.

**V16.4 — Agent runner script.** [`tools/pulsegrid_agent.py`](tools/pulsegrid_agent.py)
is a stdlib-only runner (urllib/socket/json/argparse) with worker-parity
HTTP/TCP semantics:

```bash
# Prefer the env var or a token file over argv (process listings/shell history):
export PULSEGRID_AGENT_TOKEN=pg_agent_...
python3 tools/pulsegrid_agent.py --server http://localhost   # or --token-file /run/secrets/pg_agent
# --once runs a single cycle (exit 1 on failure); loop mode retries
# indefinitely — including 401s, so re-enabling the agent recovers
# without a restart; Ctrl-C stops. --poll-interval 10 is the loop default.
```

> **Trusted-runner warning.** Probe agents can reach internal targets
> (that is the point) and they receive assigned monitors' custom request
> headers in order to execute authenticated checks. **Enrol only machines
> you trust**, keep tokens in your secret manager, and rotate by
> disabling/deleting the agent. Logs never print tokens or header values.
> Cross-host redirects strip sensitive headers (Authorization, X-API-Key,
> Cookie). Note: agent checks do **not** report TLS expiry
> (`ssl_expiry_days` stays null; certificate inventory/warnings remain
> cloud-only).
>
> **Offline agents:** assigned monitors go stale while their agent is
> offline — the cloud worker does not fall back, and V16 raises **no
> auto-incident for agent-offline**. **Deleting** an agent (or clearing a
> monitor's `probe_agent_id`) returns its monitors to PulseGrid cloud
> (SET NULL). **Disabling** an agent only revokes its token — assignments
> remain in place and go stale until the agent is re-enabled, deleted,
> or the monitors are unassigned.

| Endpoint | What it does |
|---|---|
| `POST /probe-agents` | Create agent (owner/admin) — raw token returned once (V16.1) |
| `GET /probe-agents` | List agents: online state, last seen, assigned count (V16.1/V16.2) |
| `PATCH` / `DELETE /probe-agents/{id}` | Rename/disable; delete unassigns its monitors (V16.1) |
| `probe_agent_id` on monitor create/update | Assign/clear an http/tcp monitor (404 foreign agent, 422 DNS) (V16.2) |
| `POST /probe-agents/me/heartbeat` | Agent heartbeat (`X-Agent-Token`) (V16.1) |
| `GET /probe-agents/me/jobs?limit=` | Due assigned jobs for this agent, limit 1–100 (V16.2) |
| `POST /probe-agents/me/results` | Post one executed check result (201) (V16.3) |

## Architecture

```
                          ┌─────────────────────────────────────────────┐
                          │              Docker Compose                 │
                          │                                             │
 Public :80 ────────────► │  ┌─────────┐   /api/*   ┌────────────────┐  │
                          │  │  nginx  ├──────────► │  rust          │  │
                          │  │ (proxy) │   /*       │  Rust :8100   │  │
                          │  └─────────┘──────────► ├────────────────┤  │
                          │        ▲                │  worker        │  │
                          │        │                │  (Rust binary) │  │
                          │        │                │   pulsegrid-   │  │
                          │        │                │   worker)      │  │
                          │  ┌─────┴───────┐        └───┬────────┬───┘  │
                          │  │  frontend   │            │        │      │
                          │  │  Next.js    │            ▼        ▼      │
                          │  │  :3000      │      ┌─────────┐ ┌───────┐ │
                          │  └─────────────┘      │ db      │ │ redis │ │
                          │                       │ Postgres│ │  7    │ │
                          │                       │ 16      │ │       │ │
                          │                       └─────────┘ └───────┘ │
                          └─────────────────────────────────────────────┘
```

> **Transport security:** the stack serves plaintext HTTP and ships no TLS
> listener, so the compose file publishes nginx on loopback only
> (`NGINX_BIND=127.0.0.1` by default). Public
> deployments must front it with a TLS terminator — see
> [SECURITY.md](SECURITY.md), "Transport encryption".

| Component | Tech | Role |
|---|---|---|
| **db** | PostgreSQL 16 (alpine) | Multi-tenant relational store; healthchecked |
| **redis** | Redis 7 (alpine, AOF) | Queue/cache for check scheduling, pub/sub events & rate limiting |
| **rust** | Rust (axum, sqlx) | REST + WebSocket API on `:8100` |
| **worker** | Rust check worker (`pulsegrid-worker`) | Executes HTTP/TCP/TLS checks, synthetic workflows & heartbeats on schedule; opens/resolves incidents; dispatches alerts & webhooks |
| **browser** | Python (FastAPI, Playwright) | Internal multi-step browser checks on `:9000` (called by the worker; never published) |
| **frontend** | Next.js 15 (App Router, React 19, TypeScript, Tailwind, Recharts) | Dashboard UI on `:3000` |
| **nginx** | nginx 1.27 (alpine) | Single entrypoint on `:80` — `/api/*` → rust, `/*` → frontend; gzip + WebSocket upgrade. Published on loopback by default (`NGINX_BIND`); a TLS terminator is required for public deployments (plaintext HTTP only) |

### Monorepo layout

```
.
├── .github/workflows/
│   └── ci.yml          # CI: Rust fmt/clippy/test, frontend build, compose build
├── backend/               # Rust API + check worker (sqlx migrations in backend/migrations/)
│   ├── Dockerfile
│   └── src/
├── browser-service/    # Python browser-check service (Playwright, internal only)
├── frontend/           # Next.js 15 App Router app
│   ├── Dockerfile
│   └── ...
├── nginx/
│   └── nginx.conf      # Reverse proxy: routing, gzip, WebSocket support
├── tools/              # pulsegrid_agent.py — stdlib-only probe-agent runner (V16.4)
├── docker-compose.yml
├── .env.example        # Copy to .env
├── Makefile
├── SECURITY.md         # Security model & vulnerability reporting
└── README.md
```

## Quickstart

Prerequisites: Docker ≥ 24 with Compose v2, GNU Make.

```bash
# 1. Configure environment
cp .env.example .env
#    Edit .env: set POSTGRES_PASSWORD and SECRET_KEY (openssl rand -hex 32)

# 2. Build images and apply sqlx migrations BEFORE the first start — the
#    Rust server never runs DDL, so migrations must land first.
make build
docker compose run --rm rust /app/pulsegrid-rust migrate

# 3. Start everything
docker compose up -d

# 4. Open the app
open http://localhost           # via nginx (all traffic)
```

Steps 2-3 are what `make up` does in one go: build, apply migrations via
`docker compose run --rm rust /app/pulsegrid-rust migrate`, `up -d`, and
`restart nginx`. `make deploy` is an alias for the same safe order.

The frontend ships a demo sign-in (`demo@pulsegrid.io`). Set
`SEED_DEMO_DATA=false` to disable demo seeding where supported.

> **Updating a running stack:** `make up` (or `make deploy`) rebuilds, runs
> `docker compose run --rm rust /app/pulsegrid-rust migrate`, brings the stack
> back up, and finally restarts nginx — in that order. nginx caches the old
> container IPs and will 502 otherwise.

> **Transport security (issue #201):** the stack serves plaintext HTTP and
> ships no TLS listener, so nginx's published port binds to `127.0.0.1` by
> default — a stock `docker compose up` is reachable from this host alone.
> For any non-local deployment, put a TLS terminator (Caddy, Traefik, a
> host nginx, …) in front of `http://127.0.0.1:80` and see
> [SECURITY.md](SECURITY.md), "Transport encryption", for the settings that
> keep the stack working. Setting `NGINX_BIND=0.0.0.0` publishes plaintext
> HTTP on all interfaces and is only appropriate behind such a terminator
> or on a controlled private network.

## Make targets

| Target | Description |
|---|---|
| `make up` | Build, apply migrations, and start the stack in the safe order (build → migrate → up -d → restart nginx) |
| `make deploy` | Full deploy — alias for `make up` |
| `make down` | Stop and remove containers (volumes preserved) |
| `make build` | Rebuild all service images |
| `make logs` | Tail logs from all services |
| `make test` | Run the Rust test suite (`cargo test --locked`) |
| `make migrate` | Apply pending sqlx migrations (one-off container via `compose run --rm`; safe with the stack up or down) |
| `make ps` | Show service status |
| `make shell-rust` / `shell-db` / `shell-redis` | Open shells in containers |
| `make clean` | Stop the stack **and remove volumes** (destroys data) |

## Routing (nginx)

- `/api/*` → Rust API (incl. WebSocket endpoints under `/api/ws/*` with extended timeouts)
- `/status/{slug}/history.json` → Rust public status-history JSON (regex rewrite, query string preserved)
- `/status/{slug}/maintenance.ics` → Rust public maintenance ICS feed (regex rewrite, V13.3)
- `/_next/webpack-hmr` → frontend dev-mode HMR websocket
- `/*` → Next.js frontend
- `/nginx/healthz` → nginx self-health endpoint used by the container healthcheck

## Security

See [SECURITY.md](SECURITY.md) for the full security model (auth/RBAC, API
keys, rate limiting, webhook signatures, transport encryption / TLS
termination) and vulnerability reporting instructions.

Transport note: the stack serves plaintext HTTP and has no TLS listener.
nginx's published port binds to loopback by default (`NGINX_BIND`), and any
deployment that leaves the host must place a TLS terminator in front — see
[SECURITY.md](SECURITY.md), "Transport encryption".

## CI/CD

Every push and pull request to `main` runs four jobs
([`.github/workflows/ci.yml`](.github/workflows/ci.yml)):

| Job | What it does |
|---|---|
| **Backend (ruff + pytest)** | Rust fmt/clippy/test against Postgres + Redis services, Terraform provider vet/test, and the SDK drift check (`generate-sdks.sh --check`) |
| **frontend** | Node 20 — `npm ci`, `npm test`, `npm run build`, generated SDK tests |
| **docker** | `docker compose config` validation + full `docker compose build` |
| **deployability** | `nginx -t`, isolated E2E smoke (build → migrate → up → health), Postgres backup/restore drill |

## Release history

Current release: **V16.4** — database schema frozen at the sqlx baseline
(`backend/migrations/`, squashed from Alembic head `0081` in Phase 9a); the
Python backend was retired in Phase 9b.

| Series | Highlights |
|---|---|
| **V1–V2** | Core platform: auth & tenants, monitors, check worker, incidents, status page, webhooks, realtime WebSocket dashboard, TLS/TCP checks, invites, API keys, alert channels, rate limiting, CI/CD |
| **V3** | Rich assertions & degraded thresholds, maintenance windows, incident acknowledgement (MTTA/MTTR), status page v2 (subscribers, branding, badges), audit logs, SLA report export |
| **V4** | Heartbeat/cron monitoring, escalation policies, multi-region probes & latency percentiles, postmortems & RSS feed |
| **V5** | Synthetic multi-step workflows, SLOs & error budgets, signed webhooks & delivery logs, on-call schedules |
| **V6** | Alert silences, monitor groups/tags/bulk ops, status page broadcasts, custom dashboards & shareable views |
| **V7** | Incident runbooks, service catalog & dependency graph, incident roles & SLA metrics, scheduled reports |
| **V8** | Anomaly detection, external dependencies, inbound alert integrations, incident templates |
| **V9** | Deployment tracking & incident correlation, certificate inventory, routing rules & simulator, quotas & usage metering |
| **V10** | Chaos/GameDay drills, config-as-code, downtime cost calculator, unified global search & saved queries |
| **V11** | Monitor configuration revisions (history, diff & restore), incident recurrence (fingerprints, clusters & similarity), team health / alert-fatigue analytics, public status history & uptime calendar |
| **V12** | Auto-remediation: webhook actions fired automatically on incident open — org-wide or per-monitor, cooldowns, body templates, test fire & run log. Monitor dependencies & cascade suppression: dependency graph, suppressed incidents skip alerts/webhooks/remediation. Reliability scorecards: weekly 0–100 grades per monitor group from uptime, error budget, MTTR & incident volume, with trend sparklines & CSV export. Action items: structured follow-up tracker with owners, priorities, due dates & overdue detection, linked to incidents/postmortems, with a dedicated page and incident-detail panel |
| **V13** | Maintenance overhaul: recurring windows (daily/weekly/monthly rules, materialized occurrences, series cancel), planned subscriber notices (24 h / 1 h / start reminders), public upcoming maintenance on the status page, a dashboard month-calendar view, and a public RFC 5545 .ics calendar feed subscribable from any calendar app |
| **V14** | Delivery reliability: webhook retries with backoff, dead-letter queue & manual replay (per-endpoint `max_attempts`); alert-notification ledger with sanitized retry payloads and retries (incl. escalations); status-subscriber webhook delivery (unsigned POSTs, finally leaving `queued`); delivery-health analytics (logical-group counting, CSV export) and a unified dead-letter console with replay |
| **V15** | Expanding reach: DNS record monitors (`A`/`AAAA`/`CNAME`/`MX`/`TXT`/`NS` with optional expected-value match); Telegram, Discord & Microsoft Teams alert channels through the same ledgered/retrying dispatch (secrets never in the ledger); per-channel active-hours schedules gating new dispatches only (overnight & timezone-aware); a public on-call `.ics` calendar feed behind a mintable/revocable token, plus the nginx pretty URL `/status/oncall/{token}.ics` |
| **V16** | Private probe agents: token-authenticated self-hosted runners (registry with shown-once `pg_agent_…` tokens, http/tcp monitor assignment, agent job polling, result ingestion through the cloud check pipeline) plus a stdlib-only runner script; assigned monitors execute on the agent (cloud worker skips them; offline agents leave them stale — no agent-offline incident in V16) |