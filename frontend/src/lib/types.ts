/** Shared API types — mirrors backend/app/schemas.py */

export interface User {
  id: number;
  email: string;
  full_name: string;
}

export interface Organization {
  id: number;
  name: string;
  slug: string;
  plan: "free" | "pro" | "enterprise";
  max_monitors: number;
  // V3.3: public status page branding.
  brand_color: string | null;
  logo_url: string | null;
  announcement_banner: string | null;
  created_at: string;
}

export interface MeResponse {
  user: User;
  organization: Organization;
  role: "owner" | "admin" | "member";
  mfa_enabled: boolean;
}

export interface LoginChallengeResponse {
  mfa_required: true;
  challenge_token: string;
  expires_in: number;
}

export type LoginResponse = TokenPair | LoginChallengeResponse;

export function isMfaChallenge(r: LoginResponse): r is LoginChallengeResponse {
  return "mfa_required" in r && r.mfa_required === true;
}

export interface MfaStatus {
  mfa_enabled: boolean;
  confirmed_at: string | null;
  backup_codes_remaining: number;
}

export interface MfaEnrollment {
  secret: string;
  otpauth_uri: string;
}

export interface MfaConfirmResponse {
  mfa_enabled: true;
  backup_codes: string[];
}

export interface MfaBackupCodesResponse {
  backup_codes: string[];
}

/** OIDC SSO: admin-managed, per-org identity provider. Reads never carry
 *  the client secret — only ``has_client_secret``. */
export interface OidcProvider {
  id: number;
  org_id: number;
  slug: string;
  display_name: string;
  issuer_url: string;
  client_id: string;
  enabled: boolean;
  scopes: string;
  has_client_secret: boolean;
  discovery_verified_at: string | null;
  created_at: string;
  updated_at: string;
}

/** Create response only: the client secret is returned exactly once. */
export interface OidcProviderCreated extends OidcProvider {
  client_secret: string;
}

export interface OidcProviderListResponse {
  items: OidcProvider[];
  total: number;
  limit: number;
  offset: number;
}

export interface OidcProviderCreatePayload {
  slug: string;
  display_name: string;
  issuer_url: string;
  client_id: string;
  client_secret: string;
  scopes?: string;
}

export interface OidcProviderUpdatePayload {
  display_name?: string;
  issuer_url?: string;
  client_id?: string;
  scopes?: string;
  enabled?: boolean;
  /** Omit to keep the stored secret; a new value rotates it. */
  client_secret?: string;
}

export interface OidcProviderTestResult {
  ok: boolean;
  issuer?: string | null;
  authorization_endpoint_present: boolean;
  token_endpoint_present: boolean;
  jwks_uri_present: boolean;
  discovery_verified_at?: string | null;
  error?: string | null;
}

/** Unauthenticated login-page listing: enabled providers only. */
export interface OidcPublicProvider {
  org_slug: string;
  provider_slug: string;
  display_name: string;
}

export interface OidcAuthenticatedResponse {
  status: "authenticated";
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export interface OidcLinkRequiredResponse {
  status: "link_required";
  link_token: string;
  expires_in: number;
}

export interface OidcLoginChallengeResponse {
  status: "login_challenge";
  challenge_token: string;
  expires_in: number;
}

export interface OidcNoAccountResponse {
  status: "no_account";
}

export interface OidcUnverifiedEmailResponse {
  status: "unverified_email";
}

export type OidcCallbackResponse =
  | OidcAuthenticatedResponse
  | OidcLinkRequiredResponse
  | OidcLoginChallengeResponse
  | OidcNoAccountResponse
  | OidcUnverifiedEmailResponse;

export function isOidcAuthenticated(
  r: OidcCallbackResponse,
): r is OidcAuthenticatedResponse {
  return r.status === "authenticated";
}

export function isOidcLinkRequired(
  r: OidcCallbackResponse,
): r is OidcLinkRequiredResponse {
  return r.status === "link_required";
}

export function isOidcLoginChallenge(
  r: OidcCallbackResponse,
): r is OidcLoginChallengeResponse {
  return r.status === "login_challenge";
}

/** One of the caller's linked OIDC identities (GET /auth/oidc/links). */
export interface OidcLinkRead {
  provider_id: number;
  provider_slug: string;
  display_name: string;
  issuer: string;
  linked_at: string;
}

export interface MfaStepUpRequest {
  password: string;
  code: string;
}

/** One of the caller's org memberships (issue #80 org switcher);
 *  ``organization.slug`` is what X-Org-Slug / WS ?org= select on. */
export interface UserOrgRead {
  organization: Organization;
  role: "owner" | "admin" | "member";
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

export type MonitorType = "http" | "tcp" | "dns" | "grpc" | "udp" | "browser";

/** V18: multi-step browser-check actions (Synthetics Phase 2a). */
export type BrowserStepAction =
  | "goto"
  | "click"
  | "fill"
  | "assert_text"
  | "assert_visible"
  | "wait";

export interface GotoStep {
  action: "goto";
  name: string;
  timeout_ms: number;
  url: string;
}

export interface ClickStep {
  action: "click";
  name: string;
  timeout_ms: number;
  selector: string;
}

export interface FillStep {
  action: "fill";
  name: string;
  timeout_ms: number;
  selector: string;
  /** "***" when masked on non-writer reads. */
  value: string;
}

export interface AssertTextStep {
  action: "assert_text";
  name: string;
  timeout_ms: number;
  selector: string | null;
  text: string;
}

export interface AssertVisibleStep {
  action: "assert_visible";
  name: string;
  timeout_ms: number;
  selector: string;
}

export interface WaitStep {
  action: "wait";
  name: string;
  timeout_ms: number;
  /** Exactly one of selector / ms is set. */
  selector: string | null;
  ms: number | null;
}

export type BrowserStep =
  | GotoStep
  | ClickStep
  | FillStep
  | AssertTextStep
  | AssertVisibleStep
  | WaitStep;

export interface BrowserStepResult {
  name: string;
  action: string;
  status: "pass" | "fail";
  duration_ms: number;
  error: string | null;
}

/** V18: one recorded browser run for a monitor. */
export interface BrowserRun {
  id: number;
  monitor_id: number;
  status: "up" | "down" | "degraded";
  total_duration_ms: number;
  step_results: BrowserStepResult[];
  error_message: string | null;
  screenshot_available: boolean;
  ran_at: string;
}

/** V15.1: DNS record types a "dns" monitor may query. */
export type DnsRecordType = "A" | "AAAA" | "CNAME" | "MX" | "TXT" | "NS";

export const DNS_RECORD_TYPES: DnsRecordType[] = [
  "A",
  "AAAA",
  "CNAME",
  "MX",
  "TXT",
  "NS",
];

export interface Monitor {
  id: number;
  org_id: number;
  name: string;
  url: string;
  method: string;
  interval_seconds: number;
  timeout_ms: number;
  expected_status: number;
  keyword: string | null;
  monitor_type: MonitorType;
  /** V15.1: DNS record type ("A" on non-DNS monitors). */
  dns_record_type: DnsRecordType;
  /** V15.1: expected substring in a DNS answer; null = any answer. */
  dns_expected_value: string | null;
  /** V17: "Service/Method" for gRPC monitors; null otherwise. */
  grpc_method: string | null;
  /** V17: TLS channel for gRPC monitors; null = plaintext. */
  grpc_use_tls: boolean | null;
  /** V17: datagram payload for UDP monitors; "***" when masked. */
  udp_payload: string | null;
  /** V17: expected substring in the first UDP reply; null = any reply. */
  udp_expected_response: string | null;
  /** V18: ordered browser steps; null on non-browser monitors. */
  browser_steps: BrowserStep[] | null;
  ssl_expiry_warn_days: number | null;
  /** Custom request headers as a JSON object string (V3.1). */
  request_headers_json: string | null;
  request_body: string | null;
  /** Dot-notation JSON assertion, e.g. "status=ok" or "data.healthy=true". */
  json_path_assertion: string | null;
  /** Latency above this (ms) marks an otherwise-passing check "degraded". */
  degraded_threshold_ms: number | null;
  /** V4.2: on-call escalation policy applied to this monitor's incidents. */
  escalation_policy_id: number | null;
  /** V16.2: assigned probe agent; null = PulseGrid cloud executes it. */
  probe_agent_id: number | null;
  /** V16.2: assigned agent's name; null on cloud monitors. */
  probe_agent_name: string | null;
  /** V4.3: probe regions, e.g. ["us-east", "eu-west"]. */
  regions: string[];
  /** V4.3: consecutive failed checks required before an incident opens. */
  failure_threshold: number;
  /** V6.2: organizing group; null = ungrouped. */
  group_id: number | null;
  /** V6.2: free-form tags, e.g. ["prod", "eu"]. */
  tags: string[];
  is_active: boolean;
  last_status: string | null;
  last_latency_ms: number | null;
  last_checked_at: string | null;
  created_at: string;
  /** Days until the TLS certificate expires, from the latest check. */
  ssl_expiry_days: number | null;
}

export interface CheckResult {
  id: number;
  monitor_id: number;
  status: string;
  /** V4.3: which probe region produced this check. */
  region: string;
  latency_ms: number | null;
  status_code: number | null;
  error_message: string | null;
  /** Why a JSON-path assertion failed (mismatch or invalid JSON), if any. */
  assertion_error: string | null;
  ssl_expiry_days: number | null;
  checked_at: string;
}

export interface MonitorStats {
  monitor_id: number;
  window_hours: number;
  total_checks: number;
  up_checks: number;
  down_checks: number;
  degraded_checks: number;
  uptime_percent: number;
  avg_latency_ms: number | null;
  last_status: string | null;
}

// --- V4.3: multi-region probes & latency percentiles ----------------------------
/** Valid probe regions (mirrors backend VALID_REGIONS). */
export const REGIONS = ["us-east", "eu-west", "ap-south"] as const;

export interface LatencyMetrics {
  p50_ms: number | null;
  p95_ms: number | null;
  p99_ms: number | null;
  avg_ms: number | null;
  uptime_pct: number | null;
  total_checks: number;
}

export interface MonitorMetrics {
  monitor_id: number;
  days: number;
  generated_at: string;
  overall: LatencyMetrics;
  regions: Record<string, LatencyMetrics>;
}

export type IncidentSeverity = "critical" | "major" | "minor";
export type IncidentStatus =
  | "investigating"
  | "identified"
  | "monitoring"
  | "resolved";

export interface Incident {
  id: number;
  org_id: number;
  /** Null for V4.1 heartbeat incidents — those carry heartbeat_id. */
  monitor_id: number | null;
  heartbeat_id: number | null;
  title: string;
  severity: IncidentSeverity;
  status: IncidentStatus;
  started_at: string;
  resolved_at: string | null;
  /** V3.2: acknowledgement (MTTA input) — set via POST /incidents/{id}/acknowledge. */
  acknowledged_at: string | null;
  acknowledged_by: number | null;
  /** V11.2: recurrence fingerprint — null on incidents created before then. */
  fingerprint?: string | null;
  /** V12.2: true when the monitor went down while an upstream dependency
   *  was already down — alerts, webhooks and remediation were skipped.
   *  Null on incidents created before V12.2. */
  suppressed_by_dependency?: boolean | null;
  created_at: string;
}

/** V11.2: a recurring-incident pattern (a fingerprint group). */
export interface IncidentCluster {
  id: number;
  org_id: number;
  fingerprint: string;
  /** Title of the first occurrence — the cluster's display label. */
  title: string;
  occurrence_count: number;
  first_seen: string;
  last_seen: string;
}

/** V11.2: one ranked "similar incident" hit with its match metadata. */
export interface SimilarIncident {
  incident: Incident;
  /** Jaccard similarity (0–1) of the two titles' normalized tokens. */
  similarity: number;
  /** True when the fingerprints match exactly (same target + same tokens). */
  same_fingerprint: boolean;
}

// --- Alert fatigue analytics (V11.3) -------------------------------------------

/** V11.3: one team member's page load inside the analysis window. */
export interface AlertFatigueUser {
  user_id: number;
  full_name: string;
  email: string;
  /** Incidents whose on-call responder was this user when they started. */
  pages_received: number;
  /** Of those, the ones that started between 22:00 and 07:00 org-local. */
  off_hours_pages: number;
}

/** V11.3: nearest-rank percentiles of acknowledgement latency (minutes). */
export interface AckLatencyStats {
  acknowledged_count: number;
  p50_minutes: number | null;
  p90_minutes: number | null;
}

/** V11.3: one monitor's incident-noise profile plus tuning suggestions. */
export interface NoisiestMonitorStats {
  monitor_id: number;
  name: string;
  incident_count: number;
  /** Check-result down/up flips inside the window (0 when no checks). */
  flap_count: number;
  /** Incidents this monitor auto-resolved within five minutes. */
  fast_auto_resolved_count: number;
  suggestions: string[];
}

/** V11.3: org-wide alert-fatigue report for the trailing window. */
export interface AlertFatigueReport {
  days: number;
  window_start: string;
  /** IANA timezone for the off-hours window (org on-call tz, else UTC). */
  timezone: string;
  total_incidents: number;
  off_hours_incidents: number;
  resolved_count: number;
  auto_resolved_fast_count: number;
  /** fast-auto / resolved; null when nothing resolved in the window. */
  auto_resolved_fast_ratio: number | null;
  ack_latency: AckLatencyStats;
  users: AlertFatigueUser[];
  noisiest_monitors: NoisiestMonitorStats[];
}

/** V14.4: org-wide logical-delivery totals for the window (all sources). */
export interface DeliveryHealthTotals {
  attempts: number;
  delivered: number;
  failed: number;
  success_rate: number | null;
  last_error: string | null;
  last_delivered_at: string | null;
}

/** V14.4: per-target delivery health row for the window. */
export interface DeliveryHealthTarget {
  source: "webhook" | "notification" | "subscriber_webhook" | string;
  target_id: number | null;
  target_label: string;
  attempts: number;
  delivered: number;
  failed: number;
  success_rate: number | null;
  last_error: string | null;
  last_delivered_at: string | null;
}

/** V14.4: delivery-health report (logical deliveries, see backend). */
export interface DeliveryHealthReport {
  days: number;
  window_start: string;
  totals: DeliveryHealthTotals;
  targets: DeliveryHealthTarget[];
}

/** V14.4: one dead-lettered logical delivery across all sources. */
export interface DeadLetterItem {
  source: "webhook" | "notification" | "subscriber_webhook" | string;
  delivery_id: number;
  endpoint_id: number | null;
  channel_id: number | null;
  subscriber_id: number | null;
  target_label: string | null;
  event_type: string;
  status: string;
  attempt: number;
  error_message: string | null;
  occurred_at: string;
}

// --- Heartbeats / cron-job monitoring (V4.1) -----------------------------------
export interface Heartbeat {
  id: number;
  org_id: number;
  name: string;
  /** Ping URL secret — the job curls GET|POST /api/v1/ping/{token}. */
  token: string;
  expected_interval_seconds: number;
  grace_seconds: number;
  status: "pending" | "up" | "down";
  last_ping_at: string | null;
  last_ping_ip: string | null;
  /** Truncated body of the last POST ping, for debugging. */
  last_payload: string | null;
  is_active: boolean;
  created_at: string;
}

export interface IncidentUpdate {
  id: number;
  incident_id: number;
  message: string;
  is_public: boolean;
  status: string;
  created_at: string;
}

export interface IncidentComment {
  id: number;
  org_id: number;
  incident_id: number;
  author_id: number | null;
  author_name: string;
  author_email: string | null;
  body: string;
  mentioned_user_ids: number[];
  edited_at: string | null;
  is_deleted: boolean;
  created_at: string;
}

export interface IncidentCommentListResponse {
  items: IncidentComment[];
  total: number;
  limit: number;
  offset: number;
}

// --- Postmortems (V4.4) -------------------------------------------------------------
/** Legacy free-form action item stored as JSON inside a postmortem.
 *  The structured, queryable action items live in the V12.4 section
 *  below under the name ``ActionItem``. */
export interface PostmortemActionItem {
  title: string;
  owner: string | null;
  done: boolean;
}

export interface Postmortem {
  id: number;
  org_id: number;
  incident_id: number;
  summary: string | null;
  root_cause: string | null;
  impact: string | null;
  action_items: PostmortemActionItem[];
  is_public: boolean;
  /** Stamped the first time is_public flips to true; null while internal. */
  published_at: string | null;
  created_at: string;
  updated_at: string;
}

/** M5: AI-drafted incident status update. Drafts never post until an
 * owner/admin approves them; `status` moves draft -> approved -> posted
 * (or rejected). */
export interface StatusUpdateDraft {
  id: number;
  org_id: number;
  incident_id: number;
  message: string;
  is_public: boolean;
  status: "draft" | "approved" | "rejected" | "posted";
  source: "llm" | "fallback";
  created_by: number | null;
  created_at: string;
  updated_at: string;
}

// --- Maintenance windows (V3.2, recurring V13.1) --------------------------------
export type MaintenanceRecurrence = "none" | "daily" | "weekly" | "monthly";

/** One computed occurrence from the recurrence-preview endpoint. */
export interface MaintenanceOccurrence {
  starts_at: string;
  ends_at: string;
}

export interface MaintenanceWindow {
  id: number;
  org_id: number;
  /** null = org-wide window covering every monitor. */
  monitor_id: number | null;
  title: string;
  starts_at: string;
  ends_at: string;
  created_by: number | null;
  created_at: string;
  /** V13.1 recurrence rule; the template row is occurrence #1. */
  recurrence: MaintenanceRecurrence;
  /** Rule stride: days (daily), weeks (weekly) or months (monthly), 1-12. */
  recurrence_interval: number;
  /** CSV of weekday tokens (mon..sun) for weekly rules; null otherwise. */
  recurrence_days: string | null;
  /** Inclusive last occurrence start; null = open-ended. */
  recurrence_until: string | null;
  /** null = template or one-off; set = materialized occurrence of a template. */
  parent_id: number | null;
  /** Next time the series actually runs at/after now; null for one-offs. */
  next_occurrence_at: string | null;
  /** V13.2: shown on the org's public status page (default on). */
  is_public: boolean;
  /** V13.2: opt in to email notices for status subscribers (default off). */
  notify_subscribers: boolean;
}

/** V13.2: a planned subscriber notice for a maintenance window. */
export interface MaintenanceNotice {
  id: number;
  org_id: number;
  window_id: number;
  /** 24 h reminder, 1 h heads-up or start-time notice. */
  kind: "reminder_24h" | "starting_1h" | "started";
  scheduled_for: string;
  /** Delivery lifecycle state. */
  status: "pending" | "sent" | "failed" | "skipped";
  sent_at: string | null;
  error_message: string | null;
  created_at: string;
}

/** V13.3: one maintenance occurrence on the dashboard calendar. */
export interface MaintenanceCalendarEvent {
  /** Underlying window row id; virtual occurrences of a recurring template
   *  (computed on the fly) all carry the template's id. */
  id: number;
  /** Dedupe/sort key for the event (ISO 8601, UTC). */
  occurrence_start: string;
  title: string;
  starts_at: string;
  ends_at: string;
  /** null = org-wide window covering every monitor. */
  monitor_id: number | null;
  monitor_name: string | null;
  is_recurring: boolean;
  /** Lifecycle relative to now. */
  status: "upcoming" | "active" | "ended";
}

// --- Alert silences (V6.1) ---------------------------------------------------------
export interface AlertSilence {
  id: number;
  org_id: number;
  name: string;
  /** null = org-wide scope (every monitor). */
  monitor_id: number | null;
  /** null = any severity; otherwise the only severity this silence covers. */
  match_severity: IncidentSeverity | null;
  reason: string | null;
  starts_at: string;
  ends_at: string;
  is_active: boolean;
  /** Alerts dropped by this silence since creation. */
  suppressed_count: number;
  created_by_id: number | null;
  created_at: string;
}

// --- Monitor groups, tags & bulk ops (V6.2) ---------------------------------------
export interface MonitorGroup {
  id: number;
  org_id: number;
  name: string;
  /** Unique within the org; derived from the name when omitted. */
  slug: string;
  description: string | null;
  /** Accent color used for the group dot / chip (#rrggbb). */
  color: string;
  created_at: string;
}

/** Actions the bulk endpoint accepts. */
export type MonitorBulkAction =
  | "pause"
  | "resume"
  | "assign_group"
  | "add_tag"
  | "delete";

export interface MonitorBulkResult {
  action: MonitorBulkAction;
  affected: number;
}

// --- Status page subscribers & incident broadcasts (V6.3) -----------------------
/** Delivery channel for a status-page subscriber. */
export type SubscriberChannel = "email" | "webhook";

export interface StatusSubscriber {
  id: number;
  org_id: number;
  channel: SubscriberChannel;
  /** Email address (channel=email) or http(s) URL (channel=webhook). */
  endpoint: string;
  is_active: boolean;
  created_at: string;
}

/** One queued incident broadcast per (subscriber, incident). */
export interface SubscriberNotification {
  id: number;
  subscriber_id: number;
  incident_id: number;
  /** queued | sent | failed | retry_scheduled (V14.3 webhook delivery). */
  status: "queued" | "sent" | "failed" | "retry_scheduled";
  created_at: string;
  subscriber_endpoint: string;
  channel: SubscriberChannel;
  incident_title: string;
  /** Fan-out event that queued this row (V14.3). */
  event_type: string;
  /** Webhook POST attempts made (0 for email rows / not yet attempted). */
  attempts: number;
  /** When the sweep will retry; null unless retry_scheduled. */
  next_attempt_at: string | null;
  last_error: string | null;
  delivered_at: string | null;
}

// --- Custom dashboards & shareable views (V6.4) -----------------------------------
/** Widget types a custom dashboard can contain. */
export type DashboardWidgetType =
  | "uptime_summary"
  | "open_incidents"
  | "slo_summary"
  | "monitor_group_status";

/** One widget spec inside a custom dashboard. */
export interface DashboardWidget {
  type: DashboardWidgetType;
  /** Overrides the type's default heading; null/absent = use the default. */
  title?: string | null;
  /** Narrow the widget to one monitor (null/absent = org-wide). */
  monitor_id?: number | null;
  /** Narrow the widget to one group (null/absent = org-wide). */
  group_id?: number | null;
}

export interface CustomDashboard {
  id: number;
  org_id: number;
  name: string;
  description?: string | null;
  widgets: DashboardWidget[];
  is_public: boolean;
  /** Unguessable handle for the read-only public view. */
  share_token: string;
  created_by_id?: number | null;
  created_at: string;
  updated_at: string;
}

/** Live computed data for one widget. */
export interface WidgetData {
  type: string;
  title: string;
  data: Record<string, unknown>;
}

export interface DashboardDataResponse {
  dashboard_id: number;
  generated_at: string;
  widgets: WidgetData[];
}

/** Read-only public view — never carries the share token or org id. */
export interface PublicDashboard {
  id: number;
  name: string;
  description?: string | null;
  org_name: string;
  generated_at: string;
  widgets: WidgetData[];
}

// --- Dashboard stats (V3.2) -------------------------------------------------------
export interface DashboardStats {
  total_monitors: number;
  active_monitors: number;
  up_monitors: number;
  down_monitors: number;
  degraded_monitors: number;
  open_incidents: number;
  /** Mean time to acknowledge / resolve, in seconds; null when no data yet. */
  mtta_seconds: number | null;
  mttr_seconds: number | null;
}

// --- Team: invites & members (V2.3) ---------------------------------------------
/** Pending invite as returned by the members listing — never carries the
 * invite token (issue #75): the listing is readable by every org member,
 * including read-only ones. */
export interface OrgInvite {
  id: number;
  org_id: number;
  email: string;
  role: "admin" | "member";
  expires_at: string;
  accepted_at: string | null;
  created_at: string;
}

/** Creation response — carries the invite token exactly once. */
export interface OrgInviteCreated extends OrgInvite {
  token: string;
}

export interface OrgMember {
  id: number;
  email: string;
  full_name: string;
  role: string;
  joined_at: string | null;
}

export interface OrgMembersResponse {
  members: OrgMember[];
  pending_invites: OrgInvite[];
}

// --- API keys (V2.3) ----------------------------------------------------------------
export interface ApiKey {
  id: number;
  org_id: number;
  name: string;
  key_prefix: string;
  /** Granted scopes (issue #64): ["read"] by default, ["read", "write"] if granted. */
  scopes: string[];
  last_used_at: string | null;
  created_at: string;
}

/** Creation response — carries the raw key exactly once. */
export interface ApiKeyCreated extends ApiKey {
  key: string;
}

// --- Probe agents (V16.1) ----------------------------------------------------------
/** A self-hosted probe agent (trusted org runner). Never carries token material. */
export interface ProbeAgent {
  id: number;
  org_id: number;
  name: string;
  token_prefix: string;
  is_active: boolean;
  last_seen_at: string | null;
  /** Active and seen within the last 120 seconds (computed by the API). */
  is_online: boolean;
  /** V16.2: monitors currently assigned to this agent. */
  assigned_monitors: number;
  /** Auth mode: "legacy" (X-Agent-Token) or "signed" (HMAC-SHA256). */
  auth_mode: string;
  /** Current signing key id for signed agents; null for legacy/pending. */
  key_id: string | null;
  /** Display hint only (first chars of the signing secret); never the secret. */
  signing_secret_prefix: string | null;
  /** When a pending signed agent's enrollment token expires; null once enrolled. */
  enrollment_expires_at: string | null;
  created_by_user_id: number | null;
  created_at: string;
}

/** Creation response — carries the raw token exactly once. */
export interface ProbeAgentCreated extends ProbeAgent {
  token: string;
}

/** Signed creation response — carries the one-time enrollment token exactly once. */
export interface ProbeAgentSignedCreated extends ProbeAgent {
  enrollment_token: string;
  enrollment_expires_at: string;
}

/** Enrollment exchange response — carries the signing secret exactly once. */
export interface ProbeAgentEnrolled {
  agent_id: number;
  key_id: string;
  signing_secret: string;
  signing_secret_prefix: string;
}

/** Key-rotation response — carries the new signing secret exactly once. */
export interface ProbeAgentRotateResponse {
  agent_id: number;
  key_id: string;
  signing_secret: string;
  signing_secret_prefix: string;
  previous_key_expires_at: string;
}

// --- Alert channels (V2.3) -------------------------------------------------------------
export type AlertChannelType =
  | "slack"
  | "email"
  | "telegram"
  | "discord"
  | "teams"
  | "pagerduty"
  | "opsgenie"
  | "sms"
  | "webpush";

/** V15.3: one receiving window — days 0 (Mon)..6 (Sun), HH:MM bounds
 *  in an IANA timezone; end <= start crosses midnight. */
export interface ActiveHoursWindow {
  days: number[];
  start: string;
  end: string;
  timezone: string;
}

export interface AlertChannel {
  id: number;
  org_id: number;
  type: AlertChannelType;
  /** Slack/Discord/Teams: { webhook_url }; Telegram: { bot_token,
   *  chat_id }; Email: { emails: string[] }; PagerDuty: { source?,
   *  service_id? }; Opsgenie: { region?, priority?, team_id? }; SMS
   *  (Twilio-compatible): { from_number, recipients: string[],
   *  consent_confirmed, body_template? }; Web Push: {} (dispatch
   *  fans out to the organization's browser subscriptions).
   *  PagerDuty/Opsgenie/SMS credentials (routing_key / api_key /
   *  account_sid / auth_token) are stored encrypted server-side and
   *  are never present in config. */
  config: Record<string, unknown>;
  /** V15.3: receiving schedule; null = always active. */
  active_hours: ActiveHoursWindow[] | null;
  is_active: boolean;
  created_at: string;
}

/** The server's VAPID public key, used to subscribe this browser. */
export interface VapidPublicKey {
  public_key: string;
}

/** One browser push subscription owned by the current user.
 *  Only the endpoint host is ever exposed — never the full URL,
 *  p256dh, or auth secret. */
export interface PushSubscription {
  id: number;
  endpoint_host: string;
  created_at: string;
  last_used_at: string | null;
}

/** One alert-channel notification attempt from the V14.2 ledger. */
export interface NotificationDelivery {
  id: number;
  org_id: number;
  /** Null once the channel has been deleted (ledger survives, SET NULL). */
  channel_id: number | null;
  incident_id: number | null;
  channel_type: string;
  event_type: string;
  /** delivered | retry_scheduled | failed | dead. */
  status: string;
  /** 1-based attempt number within the logical notification. */
  attempt: number;
  group_id: string | null;
  /** When the worker will retry this attempt; null when terminal. */
  next_attempt_at: string | null;
  error_message: string | null;
  /** Slack HTTP status; null for email and transport failures. */
  response_status: number | null;
  /** Sanitized retry payload (never holds a Slack webhook URL/secret). */
  payload_json: string;
  created_at: string;
}

// --- Escalation policies (V4.2) ----------------------------------------------------
export interface EscalationStep {
  id: number;
  policy_id: number;
  /** 1-based position within the policy. */
  step_order: number;
  /** Minutes to wait after the previous step fired (0 = immediately). */
  delay_minutes: number;
  alert_channel_id: number;
}

export interface EscalationPolicy {
  id: number;
  org_id: number;
  name: string;
  description: string | null;
  steps: EscalationStep[];
  created_at: string;
}

/** Event types an endpoint can subscribe to (mirrors backend WEBHOOK_EVENT_TYPES). */
export const WEBHOOK_EVENT_TYPES = [
  "incident.opened",
  "incident.resolved",
  "heartbeat.missed",
  "check.status_changed",
  "webhook.test",
] as const;

export interface WebhookEndpoint {
  id: number;
  org_id: number;
  url: string;
  name: string | null;
  secret_hint: string;
  /** Subscribed events; null means "every event" (pre-V5.3 endpoints). */
  events: string[] | null;
  is_active: boolean;
  /** Total attempts per logical delivery before dead-lettering (V14.1). */
  max_attempts: number;
  created_at: string;
}

/** Webhook delivery status (V14.1). */
export type WebhookDeliveryStatus =
  | "delivered"
  | "retry_scheduled"
  | "failed"
  | "dead";

export interface WebhookDelivery {
  id: number;
  endpoint_id: number;
  event_type: string;
  payload_json: string;
  response_status: number | null;
  success: boolean;
  error_message: string | null;
  delivered_at: string;
  /** Round-trip duration of this attempt in milliseconds (V14.1). */
  duration_ms: number | null;
  /** 1-based attempt number within the logical delivery (V14.1). */
  attempt: number;
  status: WebhookDeliveryStatus | string;
  /** When the worker will retry this attempt; null when terminal. */
  next_attempt_at: string | null;
  /** UUID shared by every attempt of one logical delivery. */
  group_id: string | null;
}

export interface WebhookTestResult {
  delivered: boolean;
  status_code: number | null;
  error: string | null;
}

/** Result of POST /alert-channels/{id}/test (PagerDuty / Opsgenie).
 *  A test fires one real trigger; mirrors WebhookTestResult. */
export interface AlertChannelTestResult {
  delivered: boolean;
  status_code: number | null;
  error: string | null;
}

/** Auto-remediation webhook action fired when incidents open (V12.1). */
export interface RemediationAction {
  id: number;
  org_id: number;
  name: string;
  /** null = org-wide (fires for every incident in the org). */
  monitor_id: number | null;
  /** Denormalized for the UI; null for org-wide actions. */
  monitor_name: string | null;
  trigger: string;
  action_type: string;
  url: string;
  method: string;
  headers: Record<string, string>;
  /** Template with {{monitor.name}} / {{incident.id}} placeholders; null = no body. */
  body_template: string | null;
  /** Throttle window in seconds (0 = no throttle). */
  cooldown_seconds: number;
  enabled: boolean;
  created_at: string;
}

export interface RemediationRun {
  id: number;
  action_id: number;
  incident_id: number | null;
  /**
   * pending | success | failed | skipped — pending = reservation in
   * flight; skipped = blocked by cooldown or an in-flight reservation.
   */
  status: "pending" | "success" | "failed" | "skipped";
  response_code: number | null;
  duration_ms: number | null;
  error: string | null;
  created_at: string;
}

export interface RemediationTestResult {
  success: boolean;
  status_code: number | null;
  error: string | null;
  duration_ms: number;
}

export interface StatusDailyBucket {
  date: string; // YYYY-MM-DD
  status: "up" | "degraded" | "down" | "none";
  checks: number;
  downs: number;
}

export interface StatusMonitor {
  id: number;
  name: string;
  is_active: boolean;
  last_status: string | null;
  last_checked_at: string | null;
  uptime_percent_24h: number | null;
  // V3.3: 90 daily buckets, oldest first, always 90 entries ending today.
  daily_buckets: StatusDailyBucket[];
}

export interface StatusCheck {
  monitor_id: number;
  monitor_name: string;
  status: string;
  latency_ms: number | null;
  status_code: number | null;
  checked_at: string;
}

export interface StatusIncidentUpdate {
  id: number;
  message: string;
  status: string;
  created_at: string;
}

export interface StatusIncident {
  id: number;
  /** Null for heartbeat incidents (cron-job monitors), which have no monitor. */
  monitor_id: number | null;
  /** Null for heartbeat incidents — see heartbeat_name. */
  monitor_name: string | null;
  /** Heartbeat incidents only: resolved heartbeat name (null if its row is gone). */
  heartbeat_name: string | null;
  title: string;
  severity: string;
  status: string;
  started_at: string;
  resolved_at: string | null;
  updates: StatusIncidentUpdate[];
}

/** Published postmortem as shown on the public status page (V4.4). */
export interface StatusPostmortem {
  id: number;
  incident_id: number;
  incident_title: string;
  severity: string;
  summary: string | null;
  root_cause: string | null;
  impact: string | null;
  action_items: PostmortemActionItem[];
  published_at: string | null;
}

/** V13.2: a public maintenance window on the status page. */
export interface StatusUpcomingMaintenance {
  id: number;
  title: string;
  starts_at: string;
  ends_at: string;
  /** Null = org-wide window covering every monitor. */
  monitor_name: string | null;
  /** True for recurring templates and their materialized occurrences. */
  is_recurring: boolean;
}

export interface StatusPage {
  org_name: string;
  org_slug: string;
  generated_at: string;
  monitors: StatusMonitor[];
  recent_checks: StatusCheck[];
  open_incidents: StatusIncident[];
  recently_resolved_incidents: StatusIncident[];
  /** True when the payload was capped (issue #193): newest incidents/updates kept, oldest dropped. */
  truncated: boolean;
  // V4.4: published postmortems, newest first.
  postmortems: StatusPostmortem[];
  // V3.3: org branding for the page chrome.
  brand_color: string | null;
  logo_url: string | null;
  announcement_banner: string | null;
  // V13.2: public maintenance windows starting within 14 days (or active).
  upcoming_maintenance: StatusUpcomingMaintenance[];
}

// --- V11.4: Public status history archive & uptime calendar ------------------------

/** One incident in the public history archive (V11.4). */
export interface StatusArchiveIncident {
  id: number;
  /** Null for heartbeat incidents (cron-job monitors), which have no monitor. */
  monitor_id: number | null;
  /** Null for heartbeat incidents. */
  monitor_name: string | null;
  title: string;
  severity: string;
  status: string;
  started_at: string;
  resolved_at: string | null;
  /** Public timeline updates only — internal notes never leave the API. */
  updates: StatusIncidentUpdate[];
}

/** Incidents that started in one calendar month (V11.4). */
export interface StatusArchiveMonth {
  /** YYYY-MM in UTC. */
  month: string;
  incidents: StatusArchiveIncident[];
}

/** Public incident archive grouped by month, newest month first (V11.4). */
export interface StatusHistoryResponse {
  org_slug: string;
  org_name: string;
  brand_color: string | null;
  months_returned: number;
  /** First day of the oldest month in the window (YYYY-MM-DD). */
  window_start: string;
  generated_at: string;
  /** True when the archive was capped: newest incidents/updates kept, oldest dropped. */
  truncated: boolean;
  months: StatusArchiveMonth[];
}

/** One day of a component's check aggregates (V11.4). */
export interface StatusCalendarDay {
  date: string; // YYYY-MM-DD
  /** Worst check status seen that day; "none" when there were no checks. */
  status: "up" | "degraded" | "down" | "none";
  checks: number;
  downs: number;
  /** 100 * (checks - downs) / checks (degraded counts as good); null with no checks. */
  uptime_percent: number | null;
}

/** One component (monitor) with its full per-day calendar (V11.4). */
export interface StatusCalendarComponent {
  monitor_id: number;
  name: string;
  is_active: boolean;
  /** Window-wide uptime percent; null when the window had no checks. */
  uptime_percent: number | null;
  /** Oldest first, always exactly `days` entries ending today. */
  days: StatusCalendarDay[];
}

/** Per-day uptime calendar for every public component (V11.4). */
export interface StatusCalendarResponse {
  org_slug: string;
  org_name: string;
  brand_color: string | null;
  days: number;
  /** Inclusive window bounds (YYYY-MM-DD). */
  window_start: string;
  window_end: string;
  generated_at: string;
  components: StatusCalendarComponent[];
}

export interface SubscribeResponse {
  // Issue #98: email subscriptions are double opt-in — "confirmation_sent"
  // means the address must confirm via the emailed link before it is active.
  status:
    | "subscribed"
    | "already_subscribed"
    | "confirmation_sent"
    | "confirmed";
  message: string;
}

export interface UnsubscribeResponse {
  status: string;
  message: string;
}

// --- V3.4: audit logs & SLA reports ---
export interface AuditLog {
  id: number;
  org_id: number;
  actor_user_id: number | null;
  action: string;
  resource_type: string;
  resource_id: string | null;
  metadata: Record<string, unknown> | null;
  ip_address: string | null;
  created_at: string;
}

export interface AuditLogListResponse {
  items: AuditLog[];
  total: number;
  limit: number;
  offset: number;
}

export interface SlaMonitorRow {
  monitor_id: number;
  name: string;
  total_checks: number;
  uptime_percent: number | null;
  downtime_minutes: number;
  incident_count: number;
}

export interface SlaSummary {
  monitor_count: number;
  total_checks: number;
  avg_uptime_percent: number | null;
  total_downtime_minutes: number;
  total_incidents: number;
}

export interface SlaReport {
  org_name: string;
  org_slug: string;
  days: number;
  generated_at: string;
  monitors: SlaMonitorRow[];
  summary: SlaSummary;
}

// --- V5.1: synthetic multi-step workflows ---
export type WorkflowMethod =
  | "GET"
  | "POST"
  | "PUT"
  | "PATCH"
  | "DELETE"
  | "HEAD";

/** One HTTP step of a workflow. `{{var}}` placeholders in url/headers/body
 *  are replaced with values extracted by earlier steps. */
export interface WorkflowStep {
  name: string;
  method: WorkflowMethod;
  url: string;
  headers: Record<string, string> | null;
  body: string | null;
  expected_status: number;
  extract_var: string | null;
  extract_path: string | null;
  assert_contains: string | null;
}

/** Per-step outcome inside a SyntheticRun. */
export interface WorkflowStepResult {
  name: string;
  status: "pass" | "fail";
  duration_ms: number;
  status_code: number | null;
  error: string | null;
}

export interface SyntheticWorkflow {
  id: number;
  org_id: number;
  name: string;
  interval_seconds: number;
  steps: WorkflowStep[];
  is_active: boolean;
  last_status: string | null;
  last_duration_ms: number | null;
  last_run_at: string | null;
  created_at: string;
}

/** One execution of a workflow (worker sweep or "Run now"). */
export interface SyntheticRun {
  id: number;
  workflow_id: number;
  status: "up" | "down";
  total_duration_ms: number;
  step_results: WorkflowStepResult[];
  error_message: string | null;
  ran_at: string;
}

// --- V5.2: SLOs & error budgets --------------------------------------------------
export type SloStatus = "healthy" | "warning" | "exhausted";

/** SLO configuration plus live error-budget metrics computed per request.
 *  `current_uptime_pct` is null when the window holds no checks yet. */
export interface SloTarget {
  id: number;
  org_id: number;
  monitor_id: number;
  monitor_name: string;
  name: string;
  /** Availability target in percent (90–99.999). */
  target_pct: number;
  window_days: number;
  /** Burn rate at/above which the SLO is "warning" (1–100). */
  burn_rate_threshold: number;
  created_at: string;
  current_uptime_pct: number | null;
  error_budget_total_minutes: number;
  error_budget_remaining_minutes: number;
  /** Can go negative when downtime exceeds the budget. */
  error_budget_remaining_pct: number;
  /** 1.0 = exactly on target; can exceed the threshold while budget remains. */
  burn_rate: number;
  status: SloStatus;
}

// --- V5.4: on-call schedules & rotation overrides ---------------------------------
export type OnCallRotationType = "daily" | "weekly";

export interface OnCallParticipant {
  name: string;
  email: string;
}

export interface OnCallSchedule {
  id: number;
  org_id: number;
  name: string;
  /** Display timezone only — rotation math is anchored in UTC. */
  timezone: string;
  rotation_type: OnCallRotationType;
  /** UTC hour (0–23) at which the active responder hands off. */
  handoff_hour_utc: number;
  /** Ordered rotation; index 0 covers the first handoff slot. */
  participants: OnCallParticipant[];
  /** V15.4: a public .ics feed token is minted (token itself is only
   *  returned by the owner/admin mint endpoint). */
  has_calendar_token: boolean;
  created_at: string;
}

/** V15.4: POST /oncall/schedules/{id}/calendar-token result. */
export interface OnCallCalendarToken {
  schedule_id: number;
  token: string;
  /** Path of the public unauthenticated feed (text/calendar). */
  feed_path: string;
}

export interface OnCallOverride {
  id: number;
  schedule_id: number;
  responder_name: string;
  responder_email: string;
  starts_at: string;
  ends_at: string;
  reason: string | null;
  created_at: string;
}

/** GET /oncall-schedules/{id}/current — who is on call right now. */
export interface OnCallCurrent {
  schedule_id: number;
  responder: OnCallParticipant | null;
  /** Where the responder came from: an active override beats the rotation. */
  source: "override" | "rotation" | "none";
  active_override: OnCallOverride | null;
  /** Next rotation boundary — the override's end while one is active. */
  next_handoff_at: string | null;
}

// --- Incident runbooks & checklist execution (V7.1) --------------------------------
/** One checklist step inside a runbook. */
export interface RunbookStep {
  title: string;
  description?: string | null;
}

export interface Runbook {
  id: number;
  org_id: number;
  name: string;
  /** Unique within the org; derived from the name when omitted. */
  slug: string;
  description?: string | null;
  /** Ordered checklist — the runbook's response procedure. */
  steps: RunbookStep[];
  /** When set with auto_attach, manual incidents for this monitor start a run. */
  trigger_monitor_id?: number | null;
  auto_attach: boolean;
  created_by_id?: number | null;
  created_at: string;
  updated_at: string;
}

export type RunbookRunStatus = "in_progress" | "completed" | "abandoned";

/** One runbook execution attached to an incident. */
export interface IncidentRunbookRun {
  id: number;
  incident_id: number;
  runbook_id: number;
  runbook_name: string;
  /** The runbook's current steps (may have changed since the run started). */
  steps: RunbookStep[];
  /** Indices into `steps` that are checked off. */
  completed_steps: number[];
  status: RunbookRunStatus;
  started_at: string;
  completed_at: string | null;
}
// --- Service catalog & dependency graph (V7.2) --------------------------------
export type ServiceTier = "tier1" | "tier2" | "tier3";
export type DependencyRelationship = "hard" | "soft";
export type ServiceHealthStatus = "up" | "degraded" | "down" | "unknown";

export interface Service {
  id: number;
  org_id: number;
  name: string;
  /** Unique within the org; derived from the name when omitted. */
  slug: string;
  tier: ServiceTier;
  owner_email?: string | null;
  repo_url?: string | null;
  description?: string | null;
  created_at: string;
}

/** A monitor linked to a service, with its latest check outcome. */
export interface ServiceMonitorInfo {
  id: number;
  name: string;
  url: string;
  is_active: boolean;
  last_status: string | null;
  last_checked_at: string | null;
}

/** Computed from the service's *active* linked monitors. */
export interface ServiceHealth {
  status: ServiceHealthStatus;
  monitors: ServiceMonitorInfo[];
}

/** Directed edge: `service_id` depends on `depends_on_service_id`. */
export interface ServiceDependency {
  id: number;
  service_id: number;
  service_name: string;
  depends_on_service_id: number;
  depends_on_name: string;
  relationship_type: DependencyRelationship;
}

export interface ServiceGraphNode {
  id: number;
  name: string;
  slug: string;
  tier: ServiceTier;
  health: ServiceHealth;
  /** Ids of services this one depends on. */
  dependencies: number[];
  /** Ids of services that directly depend on this one. */
  dependents: number[];
  /** Transitive dependents affected right now (only while unhealthy). */
  impacted_services: number[];
}

export interface ServiceGraphEdge {
  id: number;
  service_id: number;
  depends_on_service_id: number;
  relationship_type: DependencyRelationship;
}

export interface ServiceGraph {
  nodes: ServiceGraphNode[];
  edges: ServiceGraphEdge[];
}

// --- Incident roles & SLA metrics (V7.3) ------------------------------------------
/** The four incident-command roles; one assignee per role per incident. */
export type IncidentRoleName = "commander" | "comms" | "scribe" | "responder";

export interface IncidentRole {
  id: number;
  incident_id: number;
  user_id: number;
  user_name: string;
  user_email: string;
  role: IncidentRoleName;
  assigned_at: string;
}

/** Per-severity ack / resolve response-time targets for one org. */
export interface SlaPolicy {
  id: number;
  org_id: number;
  severity: IncidentSeverity;
  ack_target_minutes: number;
  resolve_target_minutes: number;
  created_at: string;
}

/** SLA compliance for one severity — rates are percentages over incidents
 * that have the relevant timestamp (null when there are no samples). */
export interface SeveritySlaMetrics {
  severity: IncidentSeverity;
  total_incidents: number;
  ack_target_minutes: number;
  resolve_target_minutes: number;
  ack_compliant: number;
  ack_violations: number;
  ack_compliance_rate: number | null;
  resolve_compliant: number;
  resolve_violations: number;
  resolve_compliance_rate: number | null;
}

/** GET /incidents/metrics — MTTA / MTTR averages plus per-severity SLA
 * compliance against the org's policies (or the 15/120 defaults). */
export interface IncidentMetrics {
  total_incidents: number;
  acknowledged_incidents: number;
  resolved_incidents: number;
  /** Mean acknowledgement time in minutes (null without samples). */
  mtta_minutes: number | null;
  /** Mean resolution time in minutes (null without samples). */
  mttr_minutes: number | null;
  by_severity: SeveritySlaMetrics[];
}

// --- Scheduled reports & executive digests (V7.4) ----------------------------------

export type ReportCadence = "daily" | "weekly" | "monthly";

export type ReportType =
  | "uptime_summary"
  | "slo_compliance"
  | "incident_digest";

/** A recurring report definition. */
export interface ScheduledReport {
  id: number;
  org_id: number;
  name: string;
  cadence: ReportCadence;
  report_type: ReportType;
  recipients: string[];
  is_active: boolean;
  last_sent_at: string | null;
  created_at: string;
}

/** Payload of an ``uptime_summary`` digest run. */
export interface UptimeSummaryDigest {
  monitors: {
    monitor_id: number;
    name: string;
    total_checks: number;
    uptime_percent: number | null;
    downtime_minutes: number;
    incident_count: number;
  }[];
  summary: {
    monitor_count: number;
    total_checks: number;
    avg_uptime_percent: number | null;
    total_downtime_minutes: number;
    total_incidents: number;
  };
}

/** Payload of an ``slo_compliance`` digest run. */
export interface SloComplianceDigest {
  slos: {
    slo_id: number;
    name: string;
    monitor_id: number;
    target_pct: number;
    uptime_percent: number | null;
    met: boolean;
  }[];
  summary: {
    slo_count: number;
    met_count: number;
    compliance_rate: number | null;
  };
}

/** Payload of an ``incident_digest`` run. */
export interface IncidentDigest {
  incidents: {
    id: number;
    title: string;
    severity: IncidentSeverity;
    status: string;
    started_at: string | null;
    resolved_at: string | null;
  }[];
  summary: {
    total_incidents: number;
    resolved: number;
    open: number;
    by_severity: { critical: number; major: number; minor: number };
  };
}

/** Any digest payload — inspect via the report's ``report_type``. */
export type ReportDigest =
  | UptimeSummaryDigest
  | SloComplianceDigest
  | IncidentDigest;

/** One generated digest run for a scheduled report. */
export interface ReportRun {
  id: number;
  report_id: number;
  period_start: string;
  period_end: string;
  summary: ReportDigest;
  status: string;
  created_at: string;
}

/** M5: NL-described briefing. The prompt is parsed into a cadence x
 * report-type spec (LLM when configured, keyword fallback otherwise);
 * generation writes `report_runs` rows via the shared reports engine. */
export interface Briefing {
  id: number;
  org_id: number;
  name: string;
  prompt: string;
  cadence: ReportCadence;
  report_type: ReportType;
  recipients: string[];
  is_active: boolean;
  last_generated_at: string | null;
  created_by: number | null;
  created_at: string;
  updated_at: string;
}

/** M5: a briefing generation run (report_runs row keyed by briefing). */
export interface BriefingRun {
  id: number;
  briefing_id: number | null;
  period_start: string;
  period_end: string;
  summary: ReportDigest;
  status: string;
  created_at: string;
}

// --- Anomaly detection & latency baseline alerts (V8.1) --------------------------

export type AnomalyMetric = "latency_ms";

export type AnomalyEventStatus = "open" | "acknowledged";

/** A statistical baseline rule for one monitor. */
export interface AnomalyRule {
  id: number;
  org_id: number;
  monitor_id: number;
  metric: AnomalyMetric;
  /** Anomaly when abs(z_score) >= this. */
  z_score_threshold: number;
  /** Trailing window (hours) used to compute the baseline mean/stddev. */
  baseline_window_hours: number;
  is_active: boolean;
  created_at: string;
}

/** One detected anomaly, with the baseline statistics it was compared
 * against. The explanation fields are null for events predating M4; newer
 * events always carry an explanation — an LLM one when configured, else a
 * deterministic fallback (``explanation_source: "deterministic"`` with a
 * ``explanation_fallback_reason``). */
export interface AnomalyEvent {
  id: number;
  org_id: number;
  rule_id: number;
  monitor_id: number;
  observed_value: number;
  baseline_mean: number;
  baseline_stddev: number;
  z_score: number;
  status: AnomalyEventStatus;
  detected_at: string;
  explanation: string | null;
  explanation_model: string | null;
  explanation_confidence: number | null;
  explanation_source: "deterministic" | "llm" | null;
  explanation_evidence_hash: string | null;
  explanation_fallback_reason: string | null;
  explained_at: string | null;
}

/** AI-proposed silence for a noisy monitor/rule, awaiting owner/admin
 * approval. Approval executes through the existing
 * ``/agent-proposed-actions/{id}/approve`` flow; members get 403. */
export interface AnomalySuppressionProposal {
  id: number;
  org_id: number;
  investigation_id: number;
  monitor_id: number | null;
  rule_id: number | null;
  action_type: string;
  title: string;
  rationale: string;
  payload: Record<string, unknown>;
  status: "pending" | "approved" | "rejected" | "failed" | string;
  decided_by_user_id: number | null;
  decided_at: string | null;
  execution_result: string | null;
  executed_resource_id: number | null;
  created_at: string;
}

export interface AnomalySuppressionProposalListResponse {
  items: AnomalySuppressionProposal[];
  total: number;
  limit: number;
  offset: number;
}

/** Paginated anomaly event history — mirrors ``AuditLogListResponse``. */
export interface AnomalyEventListResponse {
  items: AnomalyEvent[];
  total: number;
  limit: number;
  offset: number;
}

/** Outcome of evaluating one rule. Baseline statistics are null when the
 * window held fewer than two samples (nothing to compare against). */
export interface AnomalyEvaluationResult {
  rule_id: number;
  monitor_id: number;
  metric: AnomalyMetric;
  observed_value: number | null;
  baseline_mean: number | null;
  baseline_stddev: number | null;
  z_score: number | null;
  z_score_threshold: number;
  sample_count: number;
  is_anomaly: boolean;
  event: AnomalyEvent | null;
}

/** POST /anomalies/evaluate/{monitor_id} response. */
export interface AnomalyEvaluateResponse {
  monitor_id: number;
  results: AnomalyEvaluationResult[];
  events: AnomalyEvent[];
}

// --- External dependencies & third-party status tracking (V8.2) -------------------

export type DependencyStatus =
  | "operational"
  | "degraded"
  | "outage"
  | "maintenance";

/** The statuses the summary endpoint reports counts for. */
export const DEPENDENCY_STATUSES: DependencyStatus[] = [
  "operational",
  "degraded",
  "outage",
  "maintenance",
];

/** A tracked third-party provider (AWS, Cloudflare, Stripe, …). */
export interface ExternalDependency {
  id: number;
  org_id: number;
  name: string;
  /** Free-form provider tag; "custom" when unset. */
  provider: string;
  status_url?: string | null;
  current_status: DependencyStatus;
  last_checked_at: string | null;
  last_note?: string | null;
  created_at: string;
}

/** One recorded status transition of a dependency. */
export interface ExternalDependencyEvent {
  id: number;
  dependency_id: number;
  previous_status: string;
  new_status: string;
  note?: string | null;
  recorded_at: string;
}

/** GET /external-dependencies/summary — org-wide counts by status. */
export interface DependencySummary {
  total: number;
  operational: number;
  degraded: number;
  outage: number;
  maintenance: number;
}

// --- Inbound alert integrations & webhook ingestion (V8.3) --------------------------

/** Severity an inbound alert may carry. */
export type InboundSeverity = "info" | "warning" | "critical";

export const INBOUND_SEVERITIES: InboundSeverity[] = [
  "info",
  "warning",
  "critical",
];

/** A public POST /api/v1/ingest/{ingest_token} endpoint the org hands to an alert source. */
export interface InboundIntegration {
  id: number;
  org_id: number;
  name: string;
  source_type: string;
  ingest_token: string;
  default_severity: InboundSeverity;
  auto_create_incident: boolean;
  is_active: boolean;
  events_received: number;
  created_at: string;
}

/** One ingested inbound alert. */
export interface InboundEvent {
  id: number;
  integration_id: number;
  org_id: number;
  external_id?: string | null;
  title: string;
  severity: string;
  payload_json: string;
  incident_id?: number | null;
  received_at: string;
}

// --- Incident templates & quick-declare workflows (V8.4) ---------------------------

/** A reusable incident declaration blueprint (quick-declare). */
export interface IncidentTemplate {
  id: number;
  org_id: number;
  name: string;
  slug: string;
  default_title: string;
  default_severity: IncidentSeverity;
  default_message?: string | null;
  /** Whether the initial incident update is public (declare can override). */
  is_public: boolean;
  /** Runbook attached automatically when an incident is declared. */
  default_runbook_id?: number | null;
  created_by_id?: number | null;
  created_at: string;
}

/** Result of a quick-declare: the incident plus the attached run run. */
export interface IncidentTemplateDeclareResult {
  incident: Incident;
  runbook_run_id?: number | null;
}

// --- Deployment & release tracking (V9.1) -----------------------------------------

/** Outcome of a logged deployment. */
export type DeploymentStatus =
  | "succeeded"
  | "failed"
  | "in_progress"
  | "rolled_back";

export const DEPLOYMENT_STATUSES: DeploymentStatus[] = [
  "succeeded",
  "failed",
  "in_progress",
  "rolled_back",
];

/** Environment presets offered in the log form (free text allowed). */
export const DEPLOYMENT_ENVIRONMENTS = [
  "production",
  "staging",
  "development",
];

/** A logged change event — deployment or release. */
export interface Deployment {
  id: number;
  org_id: number;
  /** Catalog service (V7.2) the deployment belongs to; null = org-wide. */
  service_id?: number | null;
  environment: string;
  version: string;
  commit_sha?: string | null;
  summary?: string | null;
  deployed_by?: string | null;
  status: DeploymentStatus;
  deployed_at: string;
}

/**
 * GET /deployments/correlate/{incidentId} — deployments that landed
 * within the window before an incident started (prime suspects).
 */
export interface DeploymentCorrelation {
  incident_id: number;
  incident_title: string;
  incident_started_at: string;
  window_minutes: number;
  window_start: string;
  deployments: Deployment[];
}

// --- SSL/TLS certificate expiry inventory (V9.2) -----------------------------------

export type CertificateStatus = "valid" | "expiring_soon" | "expired";

export const CERTIFICATE_STATUSES: CertificateStatus[] = [
  "valid",
  "expiring_soon",
  "expired",
];

/** A tracked hostname and its last observed certificate snapshot. */
export interface TrackedCertificate {
  id: number;
  org_id: number;
  hostname: string;
  port: number;
  issuer?: string | null;
  subject?: string | null;
  /** Last observed expiry; null until the first check lands a snapshot. */
  expires_at?: string | null;
  /** Days ahead of expiry that flip the status to expiring_soon. */
  warn_days_before: number;
  /** Computed by record-check — never set from client input. */
  status: CertificateStatus;
  last_checked_at?: string | null;
  created_at: string;
}

/** One expiring entry in the certificate digest. */
export interface CertificateDigestItem {
  id: number;
  hostname: string;
  port: number;
  expires_at?: string | null;
  /** Floor-div days until expiry; null when never observed. */
  days_until_expiry?: number | null;
  status: string;
  warn_days_before: number;
  last_checked_at?: string | null;
}

/** An https monitor host with no tracked certificate yet. */
export interface UntrackedHttpsHost {
  hostname: string;
  port: number;
  monitor_count: number;
}

/** Org-wide certificate summary: counts, expiring list, untracked hosts. */
export interface CertificateDigest {
  total: number;
  valid: number;
  expiring_soon: number;
  expired: number;
  never_checked: number;
  expiring: CertificateDigestItem[];
  untracked_https_hosts: UntrackedHttpsHost[];
}

// --- Notification routing rules & route simulator (V9.3) -------------------------

/**
 * One row of an org's ordered notification-routing table. Active rules
 * fire in `priority` ascending order (ties break on id ascending); a
 * filter that is null matches anything, so a rule with neither set is
 * the catch-all.
 */
export interface RoutingRule {
  id: number;
  org_id: number;
  name: string;
  /** Lower fires first. */
  priority: number;
  /** When set, must equal the alert's severity; null matches any. */
  match_severity?: string | null;
  /** When set, must be one of the alert's tags; null matches any tags. */
  match_tag?: string | null;
  /** email | slack | webhook | ... — the channel the rule routes to. */
  target_channel: string;
  /** Channel-specific config (webhook URL, recipient emails, ...). */
  target_config: Record<string, unknown>;
  is_active: boolean;
  created_at: string;
}

// --- Organization quotas & usage metering (V9.4) ------------------------------------

/** An org's informational metering limits (one row per org).
 *  The plan tier and monitors limit are billing-owned (#93) and live on
 *  the organization itself — see UsageSummary / Organization.max_monitors. */
export interface OrgQuota {
  id: number;
  org_id: number;
  max_members: number;
  max_webhooks: number;
  max_status_subscribers: number;
  updated_at: string;
}

/** One metered resource's live count vs. its limit. */
export interface UsageResource {
  resource: string;
  used: number;
  limit: number;
  /** Percent of the limit consumed (1 decimal); a zero limit with any
   *  usage reports a saturated 100. */
  utilization_pct: number;
}

/** GET /usage/summary — plan tier plus every metered resource. */
export interface UsageSummary {
  plan_tier: string;
  updated_at: string;
  resources: UsageResource[];
}

// --- AI platform core (M1) ---------------------------------------------------

/** GET /ai-settings — per-org AI configuration. The BYOK key itself is
 *  never returned: only `has_byok_key`. `configured` is true when either
 *  the platform key (AGENT_LLM_*) or a stored BYOK key exists. */
export interface AiSettings {
  org_id: number;
  enabled: boolean;
  ai_first_ui: boolean;
  model: string;
  base_url: string | null;
  has_byok_key: boolean;
  configured: boolean;
  platform_configured: boolean;
  ai_first_ui_global: boolean;
  created_at: string | null;
  updated_at: string | null;
}

/** PATCH /ai-settings payload. `api_key`, when supplied as a real value,
 *  is hashed at rest; masked placeholders are ignored by the API. */
export interface AiSettingsPatch {
  enabled?: boolean;
  ai_first_ui?: boolean;
  model?: string;
  base_url?: string;
  api_key?: string;
}

/** POST / DELETE /ai-settings/byok response — never echoes the key. */
export interface AiByokStatus {
  has_byok_key: boolean;
  byok_set: boolean;
}

/** GET /usage/ai — per-org AI metering rollup from the `ai_runs` log. */
export interface AiUsageSummary {
  org_id: number;
  total_runs: number;
  total_prompt_tokens: number;
  total_completion_tokens: number;
  total_tokens: number;
  total_cost_estimate: number | null;
  fallback_runs: number;
  last_run_at: string | null;
}

/** GET /usage/ai/runs — one metered AI run. */
export interface AiRun {
  id: number;
  org_id: number;
  kind: string;
  model: string | null;
  prompt_tokens: number;
  completion_tokens: number;
  total_tokens: number;
  cost_estimate: number | null;
  fallback_reason: string | null;
  created_at: string;
}

// --- AI Copilot command bar (M2) ---------------------------------------------

/** Monitor draft produced by a copilot command. Mirrors the closed
 *  schema validated server-side before persistence. */
export interface CopilotMonitorDraft {
  name: string;
  url: string;
  method?: string;
  interval_seconds?: number;
  timeout_ms?: number;
  expected_status?: number;
  keyword?: string | null;
  monitor_type?: string;
  dns_record_type?: string;
  dns_expected_value?: string | null;
  grpc_method?: string | null;
  grpc_use_tls?: boolean;
  udp_payload?: string | null;
  udp_expected_response?: string | null;
  ssl_expiry_warn_days?: number;
  degraded_threshold_ms?: number;
  regions?: string[];
  failure_threshold?: number;
  tags?: string[];
  is_active?: boolean;
}

export interface CopilotHeartbeatDraft {
  name: string;
  expected_interval_seconds?: number;
  grace_seconds?: number;
}

export interface CopilotMaintenanceDraft {
  title: string;
  monitor_id?: number;
  starts_at: string;
  ends_at: string;
  recurrence?: string;
  recurrence_interval?: number;
  recurrence_days?: string;
  recurrence_until?: string;
  is_public?: boolean;
  notify_subscribers?: boolean;
}

export interface CopilotSilenceDraft {
  name: string;
  monitor_id?: number;
  match_severity?: "critical" | "major" | "minor";
  reason?: string;
  starts_at: string;
  ends_at: string;
}

export interface CopilotSearchDraft {
  query: string;
}

export interface CopilotNavigateDraft {
  route: string;
}

/** Targeting for edit/delete intents: `target_id` is preferred; the
 *  natural key (monitors: name/url, heartbeats: name, maintenance:
 *  title) must match exactly one row server-side. */
export interface CopilotTargetFields {
  target_id?: number;
  target_name?: string;
  target_url?: string;
  target_title?: string;
}

/** Update draft: a target plus at least one updatable field (the
 *  same field set as `PATCH /monitors/{id}`). */
export interface CopilotUpdateMonitorDraft extends CopilotTargetFields {
  name?: string;
  url?: string;
  method?: string;
  interval_seconds?: number;
  timeout_ms?: number;
  expected_status?: number;
  keyword?: string | null;
  monitor_type?: string;
  dns_record_type?: string;
  dns_expected_value?: string | null;
  grpc_method?: string | null;
  grpc_use_tls?: boolean;
  udp_payload?: string | null;
  udp_expected_response?: string | null;
  browser_steps?: unknown[];
  ssl_expiry_warn_days?: number;
  request_headers_json?: string | null;
  request_body?: string | null;
  json_path_assertion?: string | null;
  degraded_threshold_ms?: number;
  escalation_policy_id?: number | null;
  probe_agent_id?: number | null;
  failure_threshold?: number;
  group_id?: number | null;
  is_active?: boolean;
  regions?: string[];
  tags?: string[];
}

export interface CopilotUpdateHeartbeatDraft extends CopilotTargetFields {
  name?: string;
  expected_interval_seconds?: number;
  grace_seconds?: number;
  is_active?: boolean;
}

/** Patch draft: a target (series only) plus present-fields-only
 *  updates. `recurrence_days` is stored canonicalized as a CSV of
 *  weekday abbreviations (`"mon,wed"`), even though the LLM may emit
 *  an array of 1-7 weekday numbers. */
export interface CopilotPatchMaintenanceDraft extends CopilotTargetFields {
  title?: string;
  monitor_id?: number | null;
  starts_at?: string;
  ends_at?: string;
  recurrence?: string;
  recurrence_interval?: number;
  recurrence_days?: string;
  recurrence_until?: string;
  is_public?: boolean;
  notify_subscribers?: boolean;
}

/** Delete drafts are target-only. */
export type CopilotDeleteDraft = CopilotTargetFields;

/** Authoring drafts: the agent writes new rows through the same
 *  validated form-handler paths as manual creates. `steps` requires
 *  at least one entry; the slug is derived server-side. */
export interface CopilotCreateRunbookDraft {
  name: string;
  description?: string | null;
  steps: RunbookStep[];
  trigger_monitor_id?: number | null;
  auto_attach?: boolean;
}

/** SLO draft: an existing monitor target (id preferred) plus a
 *  strict target percentage. */
export interface CopilotCreateSloDraft extends CopilotTargetFields {
  name: string;
  target_pct: number;
  window_days?: number;
  burn_rate_threshold?: number;
}

/** SLA policy draft: one severity with ack/resolve targets in
 *  minutes. */
export interface CopilotCreateSlaPolicyDraft {
  severity: IncidentSeverity;
  ack_target_minutes?: number;
  resolve_target_minutes?: number;
}

/** Comment draft: an existing incident target plus plain-text body
 *  (mention syntax is not allowed in agent-authored comments). */
export interface CopilotPostIncidentCommentDraft {
  target_id?: number;
  target_title?: string;
  body: string;
}

/** One escalation step draft: exactly one channel locator —
 *  `alert_channel_id` (numeric id) xor `channel_type`
 *  (slack/email/telegram/discord/teams) — plus a delay in
 *  0..=10080 minutes (default 0). */
export interface CopilotEscalationStepDraft {
  alert_channel_id?: number;
  channel_type?: string;
  delay_minutes?: number;
}

/** Escalation policy draft: a name plus a non-empty step chain. */
export interface CopilotCreateEscalationPolicyDraft {
  name: string;
  description?: string | null;
  steps: CopilotEscalationStepDraft[];
}

/** Escalation policy update draft: target by `id` (preferred) or a
 *  unique `name`; at least one of description/steps, or a new name
 *  with an id. A name with steps/description only is the locator. */
export interface CopilotUpdateEscalationPolicyDraft {
  id?: number;
  name?: string;
  description?: string;
  steps?: CopilotEscalationStepDraft[];
}

/** Routing rule create draft: a name, priority 0..=1000, at least one
 *  of `match_severity` (critical/major/minor) / `match_tag`, a
 *  destination channel (`email` / `webhook`) and a `target_config`
 *  holding only `emails` (for email) or `webhook_url` (for webhook). */
export interface CopilotCreateRoutingRuleDraft {
  name: string;
  priority?: number;
  match_severity?: string;
  match_tag?: string;
  target_channel: "email" | "webhook";
  target_config?: Record<string, unknown>;
  is_active?: boolean;
}

/** Routing rule update draft: target by `id` (preferred) or a unique
 *  `name`; at least one updatable field besides the locator. A null
 *  `match_severity`/`match_tag` clears the filter. `target_config`
 *  replaces the whole config when present. */
export interface CopilotUpdateRoutingRuleDraft {
  id?: number;
  name?: string;
  priority?: number;
  match_severity?: string | null;
  match_tag?: string | null;
  target_channel?: "email" | "webhook";
  target_config?: Record<string, unknown>;
  is_active?: boolean;
}

/** Service create draft: a name, an optional slug (derived from the
 *  name when omitted), a tier (tier1/tier2/tier3, default tier2),
 *  optional owner_email / repo_url / description, and optional
 *  monitor_ids to link in the same transaction. */
export interface CopilotCreateServiceDraft {
  name: string;
  slug?: string;
  tier?: ServiceTier;
  owner_email?: string;
  repo_url?: string;
  description?: string;
  monitor_ids?: number[];
}

/** Service update draft: target by `id` (preferred), a unique `slug`,
 *  or a unique `name`; at least one updatable field besides the target
 *  locator. A name/slug rename counts only when targeting by id (name
 *  also counts when targeting by slug). A null owner_email, repo_url,
 *  or description clears it. */
export interface CopilotUpdateServiceDraft {
  id?: number;
  slug?: string;
  name?: string;
  tier?: ServiceTier;
  owner_email?: string | null;
  repo_url?: string | null;
  description?: string | null;
}

/** Monitor revision restore draft: target by `target_id` (preferred), a
 *  unique `target_name`, or a unique `target_url`; revision by
 *  `revision_id` (preferred) or the 1-based `version` ordinal. */
export interface CopilotRestoreMonitorRevisionDraft {
  target_id?: number;
  target_name?: string;
  target_url?: string;
  revision_id?: number;
  version?: number;
}

export type CopilotDraft =
  | CopilotMonitorDraft
  | CopilotHeartbeatDraft
  | CopilotMaintenanceDraft
  | CopilotSilenceDraft
  | CopilotSearchDraft
  | CopilotNavigateDraft
  | CopilotUpdateMonitorDraft
  | CopilotUpdateHeartbeatDraft
  | CopilotPatchMaintenanceDraft
  | CopilotDeleteDraft
  | CopilotCreateRunbookDraft
  | CopilotCreateSloDraft
  | CopilotCreateSlaPolicyDraft
  | CopilotPostIncidentCommentDraft
  | CopilotCreateEscalationPolicyDraft
  | CopilotUpdateEscalationPolicyDraft
  | CopilotCreateRoutingRuleDraft
  | CopilotUpdateRoutingRuleDraft
  | CopilotCreateServiceDraft
  | CopilotUpdateServiceDraft
  | CopilotRestoreMonitorRevisionDraft;

export interface CopilotExecuteResponse {
  kind:
    | "monitor"
    | "heartbeat"
    | "maintenance"
    | "silence"
    | "search"
    | "navigate"
    | "update_monitor"
    | "delete_monitor"
    | "update_heartbeat"
    | "delete_heartbeat"
    | "patch_maintenance"
    | "delete_maintenance"
    | "create_runbook"
    | "create_slo"
    | "create_sla_policy"
    | "post_incident_comment"
    | "create_escalation_policy"
    | "update_escalation_policy"
    | "create_routing_rule"
    | "update_routing_rule"
    | "create_service"
    | "update_service"
    | "restore_monitor_revision"
    | "create_oncall_schedule"
    | "update_oncall_schedule";
  fallback: boolean;
  fallback_reason?: string | null;
  monitor?: Monitor | null;
  heartbeat?: Heartbeat | null;
  maintenance_window?: MaintenanceWindow | null;
  silence?: AlertSilence | null;
  runbook?: Runbook | null;
  slo?: SloTarget | null;
  sla_policy?: SlaPolicy | null;
  incident_comment?: IncidentComment | null;
  escalation_policy?: EscalationPolicy | null;
  routing_rule?: RoutingRule | null;
  service?: Service | null;
  oncall_schedule?: OnCallSchedule | null;
  query?: string | null;
  route?: string | null;
  /** Set only for `delete_*` kinds: the removed row's id and display name. */
  deleted_id?: number | null;
  deleted_name?: string | null;
}

// --- M6: AI config diffs, cluster proposals & explanations -----------------

/** One proposed change in an AI config diff, with the current value
 *  ("before") and the proposed value ("after"). */
export interface DiffPreviewEntry {
  kind: string;
  name: string;
  field: string;
  before: unknown;
  after: unknown;
}

/** POST /ai-config/diffs — a natural-language change proposal. Nothing
 *  applies until a writer confirms via POST /ai-config/diffs/{id}/apply. */
export interface AiConfigDiffRead {
  id: number;
  org_id: number;
  created_by: number | null;
  prompt: string;
  status: "draft" | "applied" | "discarded";
  fallback: boolean;
  fallback_reason: string | null;
  hint: string | null;
  changes: unknown[];
  preview: DiffPreviewEntry[];
  expires_at: string;
  created_at: string;
  updated_at: string;
}

/** One proposed monitor cluster in an AI cluster proposal. */
export interface AiClusterProposalCluster {
  suggested_name: string;
  monitor_ids: number[];
  monitor_names: string[];
  evidence: string[];
}

/** POST /ai-config/clusters/propose — advisory only; approving creates
 *  real services. `clusters` is a list of AiClusterProposalCluster. */
export interface AiClusterProposalRead {
  id: number;
  org_id: number;
  created_by: number | null;
  status: "draft" | "approved" | "discarded";
  fallback: boolean;
  fallback_reason: string | null;
  clusters: AiClusterProposalCluster[];
  expires_at: string;
  created_at: string;
  updated_at: string;
}

/** GET /ai-config/explanations/... — an evidence-scoped, metered AI
 *  explanation (kind "slo" or "cost"). */
export interface AiExplanationRead {
  kind: string;
  title: string;
  explanation: string;
  risk: "low" | "medium" | "high" | string | null;
  fallback: boolean;
  evidence: Record<string, unknown>;
}

// --- Billing (Stripe Checkout, Phase 1) -------------------------------------

/** GET /billing/plans — config-defined plan catalog entry. ``available``
 *  is false for paid plans when no price is configured (Stripe disabled);
 *  the free plan is always available. */
export interface BillingPlan {
  plan_id: string;
  label: string;
  max_monitors: number;
  seat_limit: number | null;
  available: boolean;
  trial_days: number | null;
}

/** GET /billing/subscription — the org's billing state. ``status`` is
 *  ``"none"`` until the first verified Stripe event arrives. Stripe
 *  customer/subscription IDs are deliberately never exposed. */
export interface BillingSubscription {
  org_id: number;
  plan: string;
  max_monitors: number;
  status: string;
  plan_tier: string | null;
  price_id: string | null;
  current_period_end: string | null;
  trial_end: string | null;
  // Grace deadline while `status` is `past_due`/`incomplete`/`unpaid`;
  // null when not in grace.
  grace_until: string | null;
  cancel_at_period_end: boolean;
  seat_limit: number | null;
  quantity: number | null;
  member_count: number;
}

/** POST /billing/checkout — hosted Checkout page URL only. */
export interface CheckoutResponse {
  url: string;
}

/** POST /billing/portal — hosted Billing Portal page URL only. */
export interface PortalSessionResponse {
  url: string;
}

// --- Data retention ------------------------------------------------------------

/** A retention window in days. Stored ``*_days`` are null when the org
 *  inherits the global default; ``effective_*_days`` is always resolved. */
export interface OrgRetentionSettingsRead {
  id: number;
  org_id: number;
  check_results_days: number | null;
  synthetic_runs_days: number | null;
  webhook_deliveries_days: number | null;
  notification_deliveries_days: number | null;
  subscriber_notifications_days: number | null;
  anomaly_events_days: number | null;
  audit_logs_days: number | null;
  report_runs_days: number | null;
  inbound_events_days: number | null;
  external_dependency_events_days: number | null;
  remediation_runs_days: number | null;
  agent_investigations_days: number | null;
  monitor_revisions_days: number | null;
  last_purged_at: string | null;
  updated_at: string;
  effective_check_results_days: number;
  effective_synthetic_runs_days: number;
  effective_webhook_deliveries_days: number;
  effective_notification_deliveries_days: number;
  effective_subscriber_notifications_days: number;
  effective_anomaly_events_days: number;
  effective_audit_logs_days: number;
  effective_report_runs_days: number;
  effective_inbound_events_days: number;
  effective_external_dependency_events_days: number;
  effective_remediation_runs_days: number;
  effective_agent_investigations_days: number;
  effective_monitor_revisions_days: number;
}

/** Partial retention update. Omitted fields are untouched; an explicit
 *  null resets a window to inherit the global default. */
export interface OrgRetentionSettingsPatch {
  check_results_days?: number | null;
  synthetic_runs_days?: number | null;
  webhook_deliveries_days?: number | null;
  notification_deliveries_days?: number | null;
  subscriber_notifications_days?: number | null;
  anomaly_events_days?: number | null;
  audit_logs_days?: number | null;
  report_runs_days?: number | null;
  inbound_events_days?: number | null;
  external_dependency_events_days?: number | null;
  remediation_runs_days?: number | null;
  agent_investigations_days?: number | null;
  monitor_revisions_days?: number | null;
}

// --- Chaos / GameDay drills & fault injection exercises (V10.1) ------------------

export type DrillType =
  | "failover"
  | "latency"
  | "error_injection"
  | "resource_exhaustion"
  | "network_partition"
  | "dependency_failure";

/** Drill types offered in the plan form, in display order. */
export const DRILL_TYPES: { value: DrillType; label: string }[] = [
  { value: "failover", label: "Failover" },
  { value: "latency", label: "Latency injection" },
  { value: "error_injection", label: "Error injection" },
  { value: "resource_exhaustion", label: "Resource exhaustion" },
  { value: "network_partition", label: "Network partition" },
  { value: "dependency_failure", label: "Dependency failure" },
];

export type DrillStatus = "planned" | "running" | "completed";

export const DRILL_STATUSES: DrillStatus[] = [
  "planned",
  "running",
  "completed",
];

/**
 * A planned chaos / GameDay exercise. The lifecycle is a strict state
 * machine — planned → running → completed — driven by the start/complete
 * endpoints, so planning fields are the only ones editable after create.
 */
export interface ChaosDrill {
  id: number;
  org_id: number;
  name: string;
  /** Catalog service (V7.2) the drill targets; null = org-wide. */
  service_id: number | null;
  drill_type: DrillType;
  /** The hypothesis under test ("if X fails, Y holds up"); null = unset. */
  hypothesis: string | null;
  status: DrillStatus;
  started_at: string | null;
  ended_at: string | null;
  /** Verdict notes recorded at completion; null = none. */
  outcome_notes: string | null;
  /** Pass/fail verdict — null until the drill is completed. */
  passed: boolean | null;
  created_by_id: number | null;
  created_at: string;
}

/** GET /chaos-drills/summary — totals, counts by status, and pass rate. */
export interface ChaosDrillSummary {
  total: number;
  planned: number;
  running: number;
  completed: number;
  passed: number;
  failed: number;
  /** Pass rate over completed drills (percent, 1 decimal); null when
   *  nothing has completed yet. */
  pass_rate: number | null;
}

// --- Config-as-Code: JSON export, import & snapshots (V10.2) --------------------

/** One monitor in an export/import document — portable config only
 *  (no ids, no org-local references, no runtime state). */
export interface ConfigMonitor {
  name: string;
  url: string;
  method: string;
  interval_seconds: number;
  timeout_ms: number;
  expected_status: number;
  keyword: string | null;
  monitor_type: string;
  dns_record_type: string;
  dns_expected_value: string | null;
  ssl_expiry_warn_days: number | null;
  request_headers: Record<string, string> | null;
  request_body: string | null;
  json_path_assertion: string | null;
  degraded_threshold_ms: number | null;
  regions: string[];
  failure_threshold: number;
  tags: string[];
  is_active: boolean;
}

/** One SLO in an export/import document — references its monitor by name. */
export interface ConfigSlo {
  monitor: string;
  name: string;
  target_pct: number;
  window_days: number;
  burn_rate_threshold: number;
}

/** GET /config/export — the org's full monitor + SLO configuration. */
export interface ConfigExport {
  version: number;
  exported_at: string;
  monitors: ConfigMonitor[];
  slos: ConfigSlo[];
}

/** Per-item import outcome — one per payload monitor/SLO, in order. */
export interface ConfigImportItem {
  kind: "monitor" | "slo";
  name: string;
  action: "create" | "update" | "unchanged" | "error";
  /** Why an item was skipped (quota, unknown monitor); null otherwise. */
  detail: string | null;
}

/** POST /config/import response — preview (dry_run) or applied result. */
export interface ConfigImportResult {
  dry_run: boolean;
  /** Set only on a real apply; null for dry runs. */
  snapshot_id: number | null;
  monitors_created: number;
  monitors_updated: number;
  slos_created: number;
  slos_updated: number;
  items: ConfigImportItem[];
}

/** One applied import — every apply is recorded as re-importable history. */
export interface ConfigSnapshot {
  id: number;
  org_id: number;
  name: string;
  format: string;
  /** The full payload document (JSON string), re-importable as-is. */
  payload_json: string;
  monitors_count: number;
  slos_count: number;
  created_by_id: number | null;
  created_at: string;
}

/** Paginated snapshot history — mirrors ``AuditLogListResponse``. */
export interface ConfigSnapshotListResponse {
  items: ConfigSnapshot[];
  total: number;
  limit: number;
  offset: number;
}

// --- Downtime cost & business impact calculator (V10.3) ------------------------

/** What a slice of the estate costs when it's down. */
export interface ServiceCostProfile {
  id: number;
  org_id: number;
  /** Linked service; null = org-wide fallback profile. */
  service_id: number | null;
  name: string;
  /** USD per minute of downtime — the headline rate. */
  cost_per_minute_usd: number;
  /** Extra USD per downtime hour (0 = no penalty unless configured). */
  sla_penalty_per_hour_usd: number;
  affected_users_estimate: number;
  created_at: string;
}

/** One severity row of the impact report (always critical/major/minor). */
export interface ImpactSeverityBreakdown {
  severity: string;
  incident_count: number;
  downtime_minutes: number;
  cost_usd: number;
  sla_penalty_usd: number;
  total_usd: number;
}

/** GET /cost-profiles/impact — estimated downtime cost for a window. */
export interface DowntimeImpactReport {
  days: number;
  window_start: string;
  incident_count: number;
  total_downtime_minutes: number;
  total_cost_usd: number;
  total_sla_penalty_usd: number;
  total_impact_usd: number;
  by_severity: ImpactSeverityBreakdown[];
}

// --- Unified global search & saved queries (V10.4) ------------------------------

/** Entity types the global search queries. */
export type SearchEntityType =
  | "monitors"
  | "incidents"
  | "services"
  | "runbooks"
  | "deployments";

/** One hit in the grouped search response. */
export interface SearchResultItem {
  id: number;
  title: string;
  /** Type-specific display hint (URL, tier, slug, summary, …). */
  subtitle: string | null;
  status: string | null;
  severity: string | null;
  /** Display time (created / started / deployed / updated). */
  timestamp: string | null;
}

/** Matches for one entity type (capped at 50 hits per type). */
export interface SearchTypeResults {
  count: number;
  items: SearchResultItem[];
}

/** GET /search — grouped, org-scoped hits across entity types. */
export interface GlobalSearchResponse {
  query: string;
  /** Sum of the per-type counts (each capped at 50). */
  total: number;
  /** Only the requested types are present. */
  results: Partial<Record<SearchEntityType, SearchTypeResults>>;
}

/** A named query saved for later — personal to the saving user. */
export interface SavedSearch {
  id: number;
  org_id: number;
  user_id: number;
  name: string;
  query: string;
  entity_types: SearchEntityType[];
  created_at: string;
}

// --- Monitor configuration revisions (V11.1) ---------------------------------

/** One recorded revision of a monitor's configuration. */
export interface MonitorRevision {
  id: number;
  monitor_id: number;
  /** 1-based within the monitor; create records version 1. */
  version: number;
  /** Snapshot of the monitor's configurable fields at that point. */
  snapshot: Record<string, unknown>;
  changed_by_id: number | null;
  /** Short human-readable summary ("Initial configuration", "Changed: …", …). */
  change_summary: string;
  created_at: string;
}

/** One field whose value differs between two revisions. */
export interface RevisionDiffChange {
  field: string;
  from_value: unknown;
  to_value: unknown;
}

/** GET /monitors/{id}/revisions/diff — field-level diff (?from=&to=). */
export interface RevisionDiff {
  monitor_id: number;
  from_version: number;
  to_version: number;
  from_revision_id: number;
  to_revision_id: number;
  changes: RevisionDiffChange[];
}

// --- V12.2: monitor dependencies & cascade suppression ---------------------------

/** One directed dependency edge, enriched with both monitors' names and
 *  the depended-on monitor's current status. */
export interface MonitorDependencyEdge {
  id: number;
  monitor_id: number;
  monitor_name: string;
  depends_on_monitor_id: number;
  depends_on_monitor_name: string;
  /** The depended-on monitor's last_status ("up" | "down" | "degraded" | null). */
  depends_on_monitor_status: string | null;
  created_at: string;
}

/** GET /monitors/{id}/dependencies — both directions for one monitor. */
export interface MonitorDependencyList {
  /** Upstream: monitors this one depends on. */
  depends_on: MonitorDependencyEdge[];
  /** Downstream: monitors that depend on this one. */
  used_by: MonitorDependencyEdge[];
}

/** POST /monitors/{id}/dependencies body. */
export interface MonitorDependencyCreate {
  depends_on_monitor_id: number;
}

/** A node in the org dependency graph (only monitors with ≥1 edge). */
export interface MonitorDependencyGraphNode {
  id: number;
  name: string;
  last_status: string | null;
  is_active: boolean;
}

/** A raw directed edge: ``monitor_id`` depends on ``depends_on_monitor_id``. */
export interface MonitorDependencyGraphEdge {
  monitor_id: number;
  depends_on_monitor_id: number;
}

/** GET /monitor-dependencies/graph — nodes + edges for the whole org. */
export interface MonitorDependencyGraph {
  nodes: MonitorDependencyGraphNode[];
  edges: MonitorDependencyGraphEdge[];
}

/** One computed dependency suggestion (read-only, never stored).
 *  Signals are stated facts only: shared host or shared service. */
export interface MonitorDependencySuggestion {
  monitor_id: number;
  monitor_name: string;
  depends_on_monitor_id: number;
  depends_on_monitor_name: string;
  /** "shared_host" | "shared_service" — the only signals ever emitted. */
  signal: string;
  /** The shared host, or the shared service's name. */
  shared_value: string;
}

// --- V12.3: reliability scorecards -------------------------------------------------

/** One 7-day bucket inside a scorecard. A week with no checks and no
 *  incidents is "no data": every computed field is null (counts stay 0). */
export interface ScorecardWeek {
  week_start: string;
  week_end: string;
  score: number | null;
  grade: string | null;
  uptime_pct: number | null;
  checks_total: number;
  checks_down: number;
  incident_count: number;
  mttr_minutes: number | null;
  error_budget_remaining_pct: number | null;
}

/** Weekly scorecard for one monitor group — or the synthetic "Ungrouped"
 *  row (group_id null, color null) for monitors without a group. */
export interface ServiceScorecard {
  group_id: number | null;
  name: string;
  color: string | null;
  monitor_count: number;
  /** Trailing N weeks, oldest -> newest. */
  weeks: ScorecardWeek[];
  current_score: number | null;
  current_grade: string | null;
  /** current - previous week; null when either is missing. */
  trend_delta: number | null;
}

/** GET /scorecards — per-service weekly scores. ``weights`` echoes the
 *  component weighting (uptime 40, error_budget 25, mttr 20,
 *  incident_count 15) so the UI never hardcodes the formula. */
export interface ScorecardReport {
  weeks: number;
  window_start: string;
  generated_at: string;
  weights: Record<string, number>;
  scorecards: ServiceScorecard[];
}

// --- V12.4: structured action items ------------------------------------------------

export interface ActionItem {
  id: number;
  org_id: number;
  incident_id: number | null;
  postmortem_id: number | null;
  owner_user_id: number | null;
  /** Resolved server-side (full name, else email); null when unassigned. */
  owner_name: string | null;
  title: string;
  description: string | null;
  priority: "low" | "medium" | "high";
  status: "open" | "in_progress" | "done";
  /** Calendar date (YYYY-MM-DD); null when unset. */
  due_date: string | null;
  created_at: string;
  /** Stamped when status becomes done; null while open/in_progress. */
  completed_at: string | null;
}

export interface ActionItemSummary {
  open: number;
  in_progress: number;
  done: number;
  overdue: number;
}

export interface ActionItemCreatePayload {
  title: string;
  description?: string | null;
  incident_id?: number | null;
  postmortem_id?: number | null;
  owner_user_id?: number | null;
  priority?: "low" | "medium" | "high";
  status?: "open" | "in_progress" | "done";
  due_date?: string | null;
}

// --- Agentic incident triage ------------------------------------------------------
// The agent writes these rows; the API only reads them back and exposes the
// decision endpoints. ``evidence`` / ``payload`` arrive already parsed and
// already redacted server-side, so the UI never re-scrubs them.

/** One tool step of an investigation trace. */
export interface AgentInvestigationStep {
  id: number;
  investigation_id: number;
  org_id: number;
  /** 1-based position in the run; the trace renders in this order. */
  step_order: number;
  tool_name: string;
  /** ``completed``, ``skipped`` (precondition absent) or ``failed``. */
  status: string;
  summary: string;
  /** Redacted, size-capped tool output. Never contains credentials. */
  evidence: Record<string, unknown>;
  duration_ms: number;
  created_at: string;
}

/** A proposal awaiting — or carrying — a human decision. */
export interface AgentProposedAction {
  id: number;
  investigation_id: number;
  org_id: number;
  action_type: string;
  title: string;
  rationale: string;
  /** Executor parameters; re-validated against live org rows on approval. */
  payload: Record<string, unknown>;
  /** ``pending``, ``approved``, ``rejected`` or ``failed``. */
  status: "pending" | "approved" | "rejected" | "failed";
  execution_source: "human" | "agent";
  decided_by_user_id: number | null;
  decided_at: string | null;
  /** What the approval did, or why it failed / was declined. */
  execution_result: string | null;
  executed_resource_id: number | null;
  created_at: string;
}

/** One triage run. List form — carries counts, not the trace. */
export interface AgentInvestigation {
  id: number;
  org_id: number;
  /** Null for non-incident sources (e.g. anomaly suppression proposals). */
  incident_id: number | null;
  /** Resolved server-side; null when the incident is gone. */
  incident_title: string | null;
  triggered_by_user_id: number | null;
  /** ``running``, ``completed`` or ``failed``. */
  status: string;
  /** ``deterministic`` or ``llm``. */
  provider: string;
  model_name: string | null;
  /** Sanitized reason an ``llm`` run degraded; never a key or raw exception. */
  fallback_reason: string | null;
  summary: string;
  root_cause_hypothesis: string;
  /** 0-100 heuristic confidence in the hypothesis. */
  confidence_score: number;
  step_count: number;
  pending_action_count: number;
  started_at: string;
  completed_at: string | null;
  created_at: string;
}

/** Detail form: the same run plus the full trace and every proposal. */
export interface AgentInvestigationDetail extends AgentInvestigation {
  steps: AgentInvestigationStep[];
  proposed_actions: AgentProposedAction[];
}

/** GET /agent-investigations — paginated, mirrors the audit-log envelope. */
export interface AgentInvestigationListResponse {
  items: AgentInvestigation[];
  total: number;
  limit: number;
  offset: number;
}
