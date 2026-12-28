/**
 * PulseGrid API client.
 *
 * Uses the relative /api/v1 base path (proxied by nginx) with a
 * NEXT_PUBLIC_API_URL override. JWTs live in localStorage and are attached
 * automatically as Bearer tokens.
 */
import type {
  ActionItem,
  BrowserRun,
  BrowserStep,
  ActionItemCreatePayload,
  ActionItemSummary,
  ActiveHoursWindow,
  AgentInvestigation,
  AgentInvestigationDetail,
  AgentInvestigationListResponse,
  AgentProposedAction,
  AlertChannel,
  AlertChannelTestResult,
  AlertChannelType,
  AlertFatigueReport,
  AlertSilence,
  AnomalyEvaluateResponse,
  AnomalyEvent,
  AnomalyEventListResponse,
  AnomalySuppressionProposalListResponse,
  AnomalyEventStatus,
  AnomalyMetric,
  AnomalyRule,
  ApiKey,
  AiClusterProposalRead,
  AiConfigDiffRead,
  AiExplanationRead,
  CopilotCommand,
  CopilotConfirmResponse,
  CopilotDraft,
  ApiKeyCreated,
  AuditLogListResponse,
  CertificateStatus,
  ChaosDrill,
  ChaosDrillSummary,
  CheckResult,
  ConfigExport,
  ConfigImportResult,
  ConfigMonitor,
  ConfigSlo,
  ConfigSnapshot,
  ConfigSnapshotListResponse,
  CustomDashboard,
  DashboardDataResponse,
  DashboardStats,
  DashboardWidget,
  DeadLetterItem,
  DeliveryHealthReport,
  DependencyRelationship,
  DependencyStatus,
  DependencySummary,
  Deployment,
  DeploymentCorrelation,
  DeploymentStatus,
  DowntimeImpactReport,
  DrillStatus,
  DrillType,
  EscalationPolicy,
  ExternalDependency,
  ExternalDependencyEvent,
  GlobalSearchResponse,
  Heartbeat,
  ImpactSeverityBreakdown,
  InboundEvent,
  InboundIntegration,
  InboundSeverity,
  Incident,
  IncidentCluster,
  IncidentMetrics,
  IncidentRole,
  IncidentRoleName,
  IncidentRunbookRun,
  IncidentSeverity,
  IncidentTemplate,
  IncidentTemplateDeclareResult,
  IncidentComment,
  IncidentCommentListResponse,
  IncidentUpdate,
  MaintenanceCalendarEvent,
  MaintenanceNotice,
  MaintenanceOccurrence,
  MaintenanceRecurrence,
  MaintenanceWindow,
  MeResponse,
  Monitor,
  MonitorBulkAction,
  MonitorBulkResult,
  MonitorDependencyCreate,
  MonitorDependencyEdge,
  MonitorDependencyGraph,
  MonitorDependencyList,
  MonitorGroup,
  MonitorMetrics,
  MonitorRevision,
  MonitorStats,
  NotificationDelivery,
  OnCallCalendarToken,
  OnCallCurrent,
  OnCallOverride,
  OnCallParticipant,
  OnCallSchedule,
  BillingPlan,
  BillingSubscription,
  CheckoutResponse,
  PortalSessionResponse,
  OrgInviteCreated,
  OrgMembersResponse,
  Organization,
  OrgQuota,
  OrgRetentionSettingsPatch,
  OrgRetentionSettingsRead,
  Postmortem,
  Briefing,
  BriefingRun,
  StatusUpdateDraft,
  ProbeAgent,
  ProbeAgentCreated,
  ProbeAgentRotateResponse,
  ProbeAgentSignedCreated,
  PublicDashboard,
  PushSubscription,
  VapidPublicKey,
  RemediationAction,
  RemediationRun,
  RemediationTestResult,
  ReportCadence,
  ReportRun,
  ReportType,
  RevisionDiff,
  RoutingRule,
  Runbook,
  RunbookRunStatus,
  RunbookStep,
  SavedSearch,
  ScorecardReport,
  SearchEntityType,
  Service,
  ServiceCostProfile,
  ServiceDependency,
  ServiceGraph,
  ServiceMonitorInfo,
  ServiceTier,
  ScheduledReport,
  SimilarIncident,
  SlaPolicy,
  SloTarget,
  StatusCalendarResponse,
  StatusHistoryResponse,
  StatusPage,
  StatusSubscriber,
  SubscriberNotification,
  SubscribeResponse,
  SyntheticRun,
  SyntheticWorkflow,
  LoginResponse,
  MfaBackupCodesResponse,
  MfaConfirmResponse,
  MfaEnrollment,
  MfaStatus,
  OidcCallbackResponse,
  OidcLinkRead,
  OidcProvider,
  OidcProviderCreatePayload,
  OidcProviderCreated,
  OidcProviderListResponse,
  OidcProviderTestResult,
  OidcProviderUpdatePayload,
  OidcPublicProvider,
  TokenPair,
  TrackedCertificate,
  UserOrgRead,
  UsageResource,
  AiByokStatus,
  AiRun,
  AiSettings,
  AiSettingsPatch,
  AiUsageSummary,
  UsageSummary,
  WebhookDelivery,
  WebhookEndpoint,
  WebhookTestResult,
  WorkflowStep,
} from "./types";
import { coordinateTokenRotation } from "./session-sync";
import type { RotationPorts } from "./session-sync";

export const API_BASE = process.env.NEXT_PUBLIC_API_URL || "/api/v1";

const ACCESS_KEY = "pulsegrid_access";
const REFRESH_KEY = "pulsegrid_refresh";
/** Slug of the org the user explicitly switched to (issue #80). Absent =
 *  the backend default (first membership). Sent as X-Org-Slug on every
 *  authenticated request; a stale slug (membership since revoked) 403s and
 *  the dashboard clears it and falls back to the default org. */
const ACTIVE_ORG_KEY = "pulsegrid_org";

/** Paths whose 401 means "these credentials are wrong" rather than "the
 *  session expired" (#71). Refreshing and retrying these can never succeed
 *  and would only mask the real error, so they skip the refresh exchange. */
const NO_REFRESH_PATHS = new Set([
  "/auth/login",
  "/auth/register",
  "/auth/accept-invite",
  "/auth/refresh",
  // A 401 here means the code/challenge is wrong, never a stale access
  // token — refreshing first would only mask it.
  "/auth/mfa/verify",
  // OIDC callback/link carry one-time codes, states, and link tokens;
  // a 401/410 means the IdP response or token is wrong, not a stale
  // session — refreshing would only mask it.
  "/auth/oidc/callback",
  "/auth/oidc/link",
]);

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiError";
    this.status = status;
  }
}

// --- Token storage -------------------------------------------------------------
export function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ACCESS_KEY);
}

function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(REFRESH_KEY);
}

export function setTokens(tokens: TokenPair): void {
  window.localStorage.setItem(ACCESS_KEY, tokens.access_token);
  window.localStorage.setItem(REFRESH_KEY, tokens.refresh_token);
}

export function clearTokens(): void {
  window.localStorage.removeItem(ACCESS_KEY);
  window.localStorage.removeItem(REFRESH_KEY);
}

export function isAuthenticated(): boolean {
  return !!getAccessToken();
}

// --- Active org selection (issue #80) ---------------------------------------------
/** The org the user explicitly switched to, or null for the backend
 *  default (first membership). */
export function getActiveOrgSlug(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem(ACTIVE_ORG_KEY);
}

/** Select an org for subsequent requests; null restores the default. */
export function setActiveOrgSlug(slug: string | null): void {
  if (typeof window === "undefined") return;
  if (slug) window.localStorage.setItem(ACTIVE_ORG_KEY, slug);
  else window.localStorage.removeItem(ACTIVE_ORG_KEY);
}

/** Auth headers shared by the JSON request helper and the blob-download
 *  helpers: the bearer token plus the selected-org header (#80). */
function authHeaders(): Record<string, string> {
  const headers: Record<string, string> = {};
  const token = getAccessToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const orgSlug = getActiveOrgSlug();
  if (orgSlug) headers["X-Org-Slug"] = orgSlug;
  return headers;
}

// --- Silent session refresh (#71, #259) -------------------------------------------
/** The network half of a rotation: exchange ONE stored refresh token for a
 *  fresh pair via POST /auth/refresh. The backend spends the token it is given
 *  and mints a replacement in the same family (#116/#252), so this must run at
 *  most once per expiry across the whole browser — `coordinateTokenRotation`
 *  below is what guarantees that. Resolves null when the backend rejects the
 *  token or the request failed. It deliberately does NOT touch storage, so a
 *  tab that loses a race leaves the winner's pair intact. */
async function exchangeRefreshToken(
  refreshToken: string
): Promise<TokenPair | null> {
  try {
    const res = await fetch(`${API_BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      body: JSON.stringify({ refresh_token: refreshToken }),
    });
    if (!res.ok) return null;
    const tokens = (await res.json()) as Partial<TokenPair> | null;
    if (
      !tokens ||
      typeof tokens.access_token !== "string" ||
      !tokens.access_token ||
      typeof tokens.refresh_token !== "string" ||
      !tokens.refresh_token
    ) {
      return null;
    }
    return tokens as TokenPair;
  } catch {
    // Network or parse failure: treat as a rejected refresh.
    return null;
  }
}

/** Web Locks for this platform, or undefined where there is none — the API is
 *  unavailable outside a secure context and in older browsers. Resolved per
 *  call so an SSR pass and a test double are both handled correctly. */
function rotationLockManager() {
  if (typeof navigator === "undefined") return undefined;
  return navigator.locks;
}

async function withRotationLock<T>(
  name: string,
  fn: () => Promise<T>
): Promise<T> {
  const locks = rotationLockManager();
  // No Web Locks: run unsynchronized. The coordinator still re-reads storage
  // afterwards and adopts a pair another tab rotated in the meantime, so a
  // losing tab degrades to "this request survives and the family dies at the
  // next expiry" instead of "every tab is logged out now" — never worse than
  // the behaviour it replaces.
  if (!locks) return fn();
  return locks.request(name, fn);
}

/** The environment `coordinateTokenRotation` runs against. All browser I/O
 *  lives here and in `exchangeRefreshToken`; the coordination policy itself is
 *  pure and lives in ./session-sync, so it is testable in Node (#259). */
const rotationPorts: RotationPorts = {
  read: () => ({ access: getAccessToken(), refresh: getRefreshToken() }),
  write: (tokens) => setTokens(tokens),
  withLock: withRotationLock,
  exchange: exchangeRefreshToken,
};

/** Rotate the stored session and resolve with the pair to retry with.
 *
 *  Cross-tab (#259): localStorage is shared per origin and every dashboard tab
 *  fires its own requests on mount, so N restored tabs used to present the same
 *  refresh token N times. The backend reads the second presentation as a replay
 *  and revokes the whole family — including the replacement the first caller had
 *  just been handed — and each loser then cleared the shared storage and
 *  bounced, logging out every tab in the browser. The exchange is now
 *  serialized across tabs and, decisively, storage is RE-READ once the lock is
 *  held, so a tab that queued behind another adopts the fresh pair instead of
 *  presenting the token it snapshotted before it waited. Serializing alone is
 *  not enough: the loser's snapshot would still be the spent one.
 *
 *  Resolves null only when the session is genuinely unusable, so the callers'
 *  logged-out path is unchanged for a real revocation — the backend's replay
 *  detail is never read as "safe to retry with the stored token". */
async function refreshTokens(): Promise<TokenPair | null> {
  return coordinateTokenRotation(rotationPorts);
}

/** Single-flight wrapper (#71): a burst of concurrent 401s shares one
 *  in-flight exchange instead of stampeding POST /auth/refresh.
 *
 *  This guard is PER TAB — `refreshInFlight` is module state, and every tab has
 *  its own module instance. It was never enough on its own, which is what #259
 *  was: the cross-tab half lives in `refreshTokens`/`coordinateTokenRotation`.
 *  Do not "simplify" the two into one another.
 *
 *  Exported for the WebSocket hook (#184): the org stream is now bounded by
 *  the access token's ``exp``, so it renews through the same single-flight
 *  exchange rather than opening a second, unsynchronized rotation path. Callers
 *  only test the returned pair for truthiness; the pair's fields are read from
 *  storage by `authHeaders()` on the next request, so an adopted pair is used
 *  exactly like a freshly rotated one. */
let refreshInFlight: Promise<TokenPair | null> | null = null;

export function singleFlightRefresh(): Promise<TokenPair | null> {
  if (!refreshInFlight) {
    refreshInFlight = refreshTokens().finally(() => {
      refreshInFlight = null;
    });
  }
  return refreshInFlight;
}

// --- Core fetch with the silent-refresh policy (#71, #214) -----------------------
/** One API fetch carrying the #71 session policy, shared by the JSON request
 *  helper below and by the blob-download helpers (#214) so an expired access
 *  token behaves identically everywhere: a single-flighted refresh exchange,
 *  one retry with the fresh token, and only then the logged-out path.
 *
 *  The policy lives here and nowhere else. It used to live inside request()
 *  alone, which is exactly how #214 happened: the blob helpers share
 *  authHeaders() with request() but had no copy of the refresh path, so every
 *  export failed with an auth error on an idle tab. Sharing a header builder
 *  is not sharing the refresh path.
 *
 *  Returns the FINAL response with its body UNCONSUMED — the caller decides
 *  how to read it (JSON for request(), blob() for downloads). A retry
 *  re-issues the fetch rather than re-reading a consumed body, and rebuilds
 *  the headers so the retry carries the freshly rotated access token. */
async function fetchWithRefresh(
  path: string,
  init: RequestInit = {},
  isRetry = false
): Promise<Response> {
  const headers: Record<string, string> = {
    ...(init.headers as Record<string, string> | undefined),
  };
  // Bearer token + selected-org header (#80); the stored token wins over
  // any caller-supplied Authorization, as before.
  Object.assign(headers, authHeaders());

  const res = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });

  const canBounceToLogin =
    typeof window !== "undefined" &&
    !window.location.pathname.startsWith("/login");
  if (res.status === 401 && canBounceToLogin) {
    // Expired access token (#71): exchange the stored refresh token once and
    // retry with the fresh access token before giving up. The exchange is
    // single-flight across concurrent 401s (singleFlightRefresh) because the
    // backend rotates both tokens — a second concurrent exchange would
    // invalidate the first and log the user out — and serialized across tabs
    // with a re-read inside the lock (#259), because the backend spends each
    // refresh token exactly once and reads a second presentation as theft.
    // Only the first attempt refreshes, so a persistently-rejected session
    // cannot loop.
    let refreshed: TokenPair | null = null;
    if (!isRetry && getRefreshToken() && !NO_REFRESH_PATHS.has(path)) {
      refreshed = await singleFlightRefresh();
    }
    if (refreshed) {
      return fetchWithRefresh(path, init, true);
    }
    // Expired/invalid session: bounce to login (except from the login page).
    clearTokens();
    window.location.href = "/login";
  }

  return res;
}

// --- Core request ----------------------------------------------------------------
async function request<T>(
  path: string,
  init: RequestInit = {},
  isRetry = false
): Promise<T> {
  const res = await fetchWithRefresh(path, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      ...(init.headers as Record<string, string> | undefined),
    },
  });

  if (res.status === 204) return undefined as T;

  let data: unknown = null;
  const contentType = res.headers.get("content-type") || "";
  if (contentType.includes("application/json")) {
    data = await res.json();
  }

  if (!res.ok) {
    const detail =
      data && typeof data === "object" && "detail" in data
        ? String((data as { detail: unknown }).detail)
        : res.statusText;
    throw new ApiError(detail, res.status);
  }

  return data as T;
}

// --- Blob downloads (#214) --------------------------------------------------------
/** The shared implementation behind every export helper in this client: fetch
 *  through fetchWithRefresh() above — so an export started from an idle tab
 *  silently refreshes and retries instead of failing with an auth error — then
 *  save the response as a file.
 *
 *  `fallbackName` names the download when the response carries no
 *  content-disposition filename; a parsed disposition name wins when present. */
async function downloadBlob(
  path: string,
  fallbackName: string
): Promise<void> {
  const res = await fetchWithRefresh(path);
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      if (data && typeof data === "object" && "detail" in data) {
        detail = String((data as { detail: unknown }).detail);
      }
    } catch {
      // non-JSON error body — keep the status text
    }
    throw new ApiError(detail, res.status);
  }
  const blob = await res.blob();
  const disposition = res.headers.get("content-disposition") || "";
  const match = disposition.match(/filename="?([^";]+)"?/);
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = match ? match[1] : fallbackName;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Unexpected error";
}

/** Full URL for starting an OIDC login: the backend mints the PKCE/state
 *  server-side and 302s to the IdP. Navigation is a plain link — no
 *  client-side code or verifier is ever generated. */
export function oidcAuthorizeUrl(orgSlug: string, providerSlug: string): string {
  const base = API_BASE.replace(/\/$/, "");
  return (
    `${base}/auth/oidc/${encodeURIComponent(orgSlug)}/` +
    `${encodeURIComponent(providerSlug)}/authorize`
  );
}

// --- Endpoints ----------------------------------------------------------------------
export const api = {
  // Auth
  login: (email: string, password: string) =>
    request<LoginResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    }),

  mfaStatus: () => request<MfaStatus>("/auth/mfa/status"),

  mfaEnroll: () =>
    request<MfaEnrollment>("/auth/mfa/enroll", { method: "POST" }),

  mfaConfirm: (code: string) =>
    request<MfaConfirmResponse>("/auth/mfa/confirm", {
      method: "POST",
      body: JSON.stringify({ code }),
    }),

  mfaVerify: (challengeToken: string, code: string) =>
    request<TokenPair>("/auth/mfa/verify", {
      method: "POST",
      body: JSON.stringify({ challenge_token: challengeToken, code }),
    }),

  mfaDisable: (password: string, code: string) =>
    request<{ mfa_enabled: boolean }>("/auth/mfa/disable", {
      method: "POST",
      body: JSON.stringify({ password, code }),
    }),

  mfaRegenerateBackupCodes: (password: string, code: string) =>
    request<MfaBackupCodesResponse>("/auth/mfa/backup-codes/regenerate", {
      method: "POST",
      body: JSON.stringify({ password, code }),
    }),

  // OIDC SSO: unauthenticated provider discovery + callback/link flows.
  listPublicOidcProviders: (orgSlug: string) =>
    request<OidcPublicProvider[]>(
      `/auth/oidc/providers?org_slug=${encodeURIComponent(orgSlug)}`,
    ),

  oidcCallback: (code: string, state: string) =>
    request<OidcCallbackResponse>("/auth/oidc/callback", {
      method: "POST",
      body: JSON.stringify({ code, state }),
    }),

  /** Completes an explicit link with an authenticated password session.
   *  The link token is held in React state only — never persisted. */
  oidcLink: (linkToken: string) =>
    request<{ status: "linked" }>("/auth/oidc/link", {
      method: "POST",
      body: JSON.stringify({ link_token: linkToken }),
    }),

  listMyOidcLinks: () => request<OidcLinkRead[]>("/auth/oidc/links"),

  oidcUnlink: (providerId: number) =>
    request<void>(`/auth/oidc/link/${providerId}`, { method: "DELETE" }),

  // OIDC provider administration (owner/admin, human JWT).
  listOidcProviders: (params?: { limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<OidcProviderListResponse>(`/oidc-providers${suffix}`);
  },

  createOidcProvider: (payload: OidcProviderCreatePayload) =>
    request<OidcProviderCreated>("/oidc-providers", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getOidcProvider: (providerId: number) =>
    request<OidcProvider>(`/oidc-providers/${providerId}`),

  updateOidcProvider: (providerId: number, payload: OidcProviderUpdatePayload) =>
    request<OidcProvider>(`/oidc-providers/${providerId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  deleteOidcProvider: (providerId: number) =>
    request<void>(`/oidc-providers/${providerId}`, { method: "DELETE" }),

  testOidcProvider: (providerId: number) =>
    request<OidcProviderTestResult>(`/oidc-providers/${providerId}/test`, {
      method: "POST",
    }),
  register: (payload: {
    email: string;
    password: string;
    full_name?: string;
    org_name?: string;
  }) =>
    request<TokenPair>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  me: () => request<MeResponse>("/auth/me"),
  /** Issue #80: every org the caller belongs to, with their role in each —
   *  the org switcher's discovery surface (X-Org-Slug selects among them). */
  listMyOrgs: () => request<UserOrgRead[]>("/auth/orgs"),

  // Orgs
  currentOrg: () => request<Organization>("/orgs/current"),
  updateOrg: (payload: {
    name?: string;
    brand_color?: string | null;
    logo_url?: string | null;
    announcement_banner?: string | null;
  }) =>
    request<Organization>("/orgs/current", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // Monitors
  /** V6.2: optional group / tag filters. Params left undefined are omitted
   *  entirely — never sent as empty strings. */
  listMonitors: (params?: { group_id?: number; tag?: string }) => {
    const qs = new URLSearchParams();
    if (params?.group_id !== undefined) qs.set("group_id", String(params.group_id));
    if (params?.tag) qs.set("tag", params.tag);
    const query = qs.toString();
    return request<Monitor[]>(`/monitors${query ? `?${query}` : ""}`);
  },
  createMonitor: (payload: {
    name: string;
    url: string;
    method?: string;
    interval_seconds?: number;
    timeout_ms?: number;
    expected_status?: number;
    keyword?: string | null;
    monitor_type?: "http" | "tcp" | "dns" | "grpc" | "udp" | "browser";
    dns_record_type?: "A" | "AAAA" | "CNAME" | "MX" | "TXT" | "NS";
    dns_expected_value?: string | null;
    /** V17: gRPC "Service/Method" (required for grpc monitors). */
    grpc_method?: string | null;
    /** V17: TLS channel for gRPC monitors (null = plaintext). */
    grpc_use_tls?: boolean | null;
    /** V17: datagram payload for UDP monitors. */
    udp_payload?: string | null;
    /** V17: expected substring in the first UDP reply. */
    udp_expected_response?: string | null;
    /** V18: ordered browser steps (required for browser monitors). */
    browser_steps?: BrowserStep[] | null;
    ssl_expiry_warn_days?: number | null;
    request_headers_json?: string | null;
    request_body?: string | null;
    json_path_assertion?: string | null;
    degraded_threshold_ms?: number | null;
    escalation_policy_id?: number | null;
    /** V16.2: assign to a probe agent (null/omitted = PulseGrid cloud). */
    probe_agent_id?: number | null;
    regions?: string[];
    failure_threshold?: number;
    group_id?: number | null;
    tags?: string[];
    is_active?: boolean;
  }) =>
    request<Monitor>("/monitors", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  updateMonitor: (
    id: number,
    payload: Partial<{
      name: string;
      url: string;
      method: string;
      interval_seconds: number;
      timeout_ms: number;
      expected_status: number;
      keyword: string | null;
      monitor_type: "http" | "tcp" | "dns" | "grpc" | "udp" | "browser";
      dns_record_type: "A" | "AAAA" | "CNAME" | "MX" | "TXT" | "NS";
      dns_expected_value: string | null;
      /** V17: gRPC "Service/Method"; explicit null clears it. */
      grpc_method: string | null;
      /** V17: TLS channel for gRPC monitors; explicit null clears it. */
      grpc_use_tls: boolean | null;
      /** V17: datagram payload for UDP monitors; explicit null clears it. */
      udp_payload: string | null;
      /** V17: expected substring in the first UDP reply. */
      udp_expected_response: string | null;
      /** V18: ordered browser steps; explicit null clears them. */
      browser_steps: BrowserStep[] | null;
      request_headers_json: string | null;
      request_body: string | null;
      json_path_assertion: string | null;
      degraded_threshold_ms: number | null;
      escalation_policy_id: number | null;
      /** V16.2: probe-agent assignment (explicit null clears it). */
      probe_agent_id: number | null;
      regions: string[];
      failure_threshold: number;
      group_id: number | null;
      tags: string[];
      is_active: boolean;
    }>
  ) =>
    request<Monitor>(`/monitors/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteMonitor: (id: number) =>
    request<void>(`/monitors/${id}`, { method: "DELETE" }),
  /** V6.2: bulk pause / resume / assign_group / add_tag / delete.
   *  All-or-nothing: a single unknown id 404s the whole request. */
  bulkMonitors: (payload: {
    action: MonitorBulkAction;
    monitor_ids: number[];
    group_id?: number | null;
    tags?: string[];
  }) =>
    request<MonitorBulkResult>("/monitors/bulk", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  checkNow: (id: number) =>
    request<CheckResult>(`/monitors/${id}/check-now`, { method: "POST" }),
  monitorHistory: (id: number, limit = 100) =>
    request<CheckResult[]>(`/monitors/${id}/history?limit=${limit}`),
  /** V18: recent browser runs for a monitor (newest first). */
  listBrowserRuns: (id: number, limit = 50) =>
    request<BrowserRun[]>(`/monitors/${id}/browser-runs?limit=${limit}`),
  /** V18: failure screenshot as an authenticated blob URL. The caller
   *  owns the URL and must revoke it (URL.revokeObjectURL) when done. */
  fetchBrowserScreenshot: async (id: number, runId: number): Promise<string> => {
    const res = await fetchWithRefresh(`/monitors/${id}/browser-runs/${runId}/screenshot`);
    if (!res.ok) {
      throw new ApiError(res.statusText, res.status);
    }
    return URL.createObjectURL(await res.blob());
  },
  monitorStats: (id: number) => request<MonitorStats>(`/monitors/${id}/stats`),
  /** V4.3: p50/p95/p99 latency & uptime over the last N days. */
  monitorMetrics: (id: number, days = 7) =>
    request<MonitorMetrics>(`/monitors/${id}/metrics?days=${days}`),
  /** V11.1: configuration revision history for a monitor (newest first). */
  listMonitorRevisions: (id: number) =>
    request<MonitorRevision[]>(`/monitors/${id}/revisions`),
  /** V11.1: field-level diff between two revision versions. */
  diffMonitorRevisions: (id: number, from: number, to: number) =>
    request<RevisionDiff>(
      `/monitors/${id}/revisions/diff?from=${from}&to=${to}`
    ),
  /** V11.1: re-apply a revision's snapshot (admin+); returns the updated monitor. */
  restoreMonitorRevision: (id: number, revisionId: number) =>
    request<Monitor>(`/monitors/${id}/revisions/${revisionId}/restore`, {
      method: "POST",
    }),

  // Monitor dependencies (V12.2)
  /** V12.2: upstream (depends_on) + downstream (used_by) edges for a monitor. */
  listMonitorDependencies: (id: number) =>
    request<MonitorDependencyList>(`/monitors/${id}/dependencies`),
  /** V12.2: record that ``id`` depends on ``dependsOnMonitorId``.
   *  422 on self-dependency or cycle, 409 on duplicate, 404 on foreign monitor. */
  createMonitorDependency: (id: number, payload: MonitorDependencyCreate) =>
    request<MonitorDependencyEdge>(`/monitors/${id}/dependencies`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  /** V12.2: remove one edge (204; 404 when the edge doesn't exist). */
  deleteMonitorDependency: (id: number, dependsOnMonitorId: number) =>
    request<void>(
      `/monitors/${id}/dependencies?depends_on_monitor_id=${dependsOnMonitorId}`,
      { method: "DELETE" }
    ),
  /** V12.2: org-wide dependency graph — monitors involved in ≥1 edge + edges. */
  getMonitorDependencyGraph: () =>
    request<MonitorDependencyGraph>("/monitor-dependencies/graph"),

  // Reliability scorecards (V12.3)
  /** V12.3: per-monitor-group weekly scores (weeks bounded 1-26, default 8). */
  getScorecards: (weeks = 8) =>
    request<ScorecardReport>(`/scorecards?weeks=${weeks}`),

  // Monitor groups (V6.2)
  listMonitorGroups: () => request<MonitorGroup[]>("/monitor-groups"),
  createMonitorGroup: (payload: {
    name: string;
    slug?: string | null;
    description?: string | null;
    color?: string;
  }) =>
    request<MonitorGroup>("/monitor-groups", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchMonitorGroup: (
    id: number,
    payload: Partial<{
      name: string;
      slug: string;
      description: string | null;
      color: string;
    }>
  ) =>
    request<MonitorGroup>(`/monitor-groups/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  /** Deleting a group ungroups its monitors — it never deletes them. */
  deleteMonitorGroup: (id: number) =>
    request<void>(`/monitor-groups/${id}`, { method: "DELETE" }),

  // Heartbeats / cron jobs (V4.1)
  listHeartbeats: () => request<Heartbeat[]>("/heartbeats"),
  createHeartbeat: (payload: {
    name: string;
    expected_interval_seconds?: number;
    grace_seconds?: number;
  }) =>
    request<Heartbeat>("/heartbeats", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchHeartbeat: (
    id: number,
    payload: Partial<{
      name: string;
      expected_interval_seconds: number;
      grace_seconds: number;
      is_active: boolean;
    }>
  ) =>
    request<Heartbeat>(`/heartbeats/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteHeartbeat: (id: number) =>
    request<void>(`/heartbeats/${id}`, { method: "DELETE" }),

  // Synthetic multi-step workflows (V5.1)
  listWorkflows: () => request<SyntheticWorkflow[]>("/workflows"),
  createWorkflow: (payload: {
    name: string;
    interval_seconds?: number;
    steps: WorkflowStep[];
    is_active?: boolean;
  }) =>
    request<SyntheticWorkflow>("/workflows", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchWorkflow: (
    id: number,
    payload: Partial<{
      name: string;
      interval_seconds: number;
      steps: WorkflowStep[];
      is_active: boolean;
    }>
  ) =>
    request<SyntheticWorkflow>(`/workflows/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteWorkflow: (id: number) =>
    request<void>(`/workflows/${id}`, { method: "DELETE" }),
  /** Execute immediately; the response carries per-step results. */
  runWorkflow: (id: number) =>
    request<SyntheticRun>(`/workflows/${id}/run-now`, { method: "POST" }),
  listWorkflowRuns: (id: number, limit = 20) =>
    request<SyntheticRun[]>(`/workflows/${id}/runs?limit=${limit}`),

  // SLOs & error budgets (V5.2)
  listSlos: () => request<SloTarget[]>("/slos"),
  createSlo: (payload: {
    name: string;
    monitor_id: number;
    target_pct: number;
    window_days?: number;
    burn_rate_threshold?: number;
  }) =>
    request<SloTarget>("/slos", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchSlo: (
    id: number,
    payload: Partial<{
      name: string;
      monitor_id: number;
      target_pct: number;
      window_days: number;
      burn_rate_threshold: number;
    }>
  ) =>
    request<SloTarget>(`/slos/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteSlo: (id: number) => request<void>(`/slos/${id}`, { method: "DELETE" }),

  // On-call schedules & rotation overrides (V5.4)
  listOncallSchedules: () => request<OnCallSchedule[]>("/oncall-schedules"),
  createOncallSchedule: (payload: {
    name: string;
    timezone?: string;
    rotation_type?: "daily" | "weekly";
    handoff_hour_utc?: number;
    participants: OnCallParticipant[];
  }) =>
    request<OnCallSchedule>("/oncall-schedules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchOncallSchedule: (
    id: number,
    payload: Partial<{
      name: string;
      timezone: string;
      rotation_type: "daily" | "weekly";
      handoff_hour_utc: number;
      participants: OnCallParticipant[];
    }>
  ) =>
    request<OnCallSchedule>(`/oncall-schedules/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteOncallSchedule: (id: number) =>
    request<void>(`/oncall-schedules/${id}`, { method: "DELETE" }),
  /** Who is on call right now — an active override beats the rotation slot. */
  getOncallCurrent: (id: number) =>
    request<OnCallCurrent>(`/oncall-schedules/${id}/current`),
  listOncallOverrides: (id: number) =>
    request<OnCallOverride[]>(`/oncall-schedules/${id}/overrides`),
  createOncallOverride: (
    id: number,
    payload: {
      responder_name: string;
      responder_email: string;
      starts_at: string;
      ends_at: string;
      reason?: string | null;
    }
  ) =>
    request<OnCallOverride>(`/oncall-schedules/${id}/overrides`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteOncallOverride: (scheduleId: number, overrideId: number) =>
    request<void>(
      `/oncall-schedules/${scheduleId}/overrides/${overrideId}`,
      { method: "DELETE" }
    ),
  /** V15.4: mint-or-return the public .ics feed token (owner/admin). */
  mintOncallCalendarToken: (id: number) =>
    request<OnCallCalendarToken>(`/oncall/schedules/${id}/calendar-token`, {
      method: "POST",
    }),
  /** V15.4: revoke the feed token (owner/admin). */
  revokeOncallCalendarToken: (id: number) =>
    request<void>(`/oncall/schedules/${id}/calendar-token`, {
      method: "DELETE",
    }),

  // Incidents
  listIncidents: (params?: { status?: string; monitor_id?: number }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    if (params?.monitor_id !== undefined)
      qs.set("monitor_id", String(params.monitor_id));
    const query = qs.toString();
    return request<Incident[]>(`/incidents${query ? `?${query}` : ""}`);
  },
  createIncident: (payload: {
    monitor_id: number;
    title: string;
    severity: "critical" | "major" | "minor";
  }) =>
    request<Incident>("/incidents", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchIncident: (
    id: number,
    payload: { status?: string; severity?: string; title?: string }
  ) =>
    request<Incident>(`/incidents/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  addIncidentUpdate: (id: number, message: string, isPublic = true) =>
    request<IncidentUpdate>(`/incidents/${id}/updates`, {
      method: "POST",
      body: JSON.stringify({ message, is_public: isPublic }),
    }),
  listIncidentUpdates: (id: number) =>
    request<IncidentUpdate[]>(`/incidents/${id}/updates`),
  listIncidentComments: (id: number, limit = 50, offset = 0) =>
    request<IncidentCommentListResponse>(
      `/incidents/${id}/comments?limit=${limit}&offset=${offset}`
    ),
  createIncidentComment: (id: number, body: string) =>
    request<IncidentComment>(`/incidents/${id}/comments`, {
      method: "POST",
      body: JSON.stringify({ body }),
    }),
  patchIncidentComment: (id: number, commentId: number, body: string) =>
    request<IncidentComment>(`/incidents/${id}/comments/${commentId}`, {
      method: "PATCH",
      body: JSON.stringify({ body }),
    }),
  deleteIncidentComment: (id: number, commentId: number) =>
    request<void>(`/incidents/${id}/comments/${commentId}`, {
      method: "DELETE",
    }),
  acknowledgeIncident: (id: number) =>
    request<Incident>(`/incidents/${id}/acknowledge`, { method: "POST" }),

  // Recurring incidents (V11.2)
  similarIncidents: (id: number) =>
    request<SimilarIncident[]>(`/incidents/${id}/similar`),
  listIncidentClusters: (days = 90) =>
    request<IncidentCluster[]>(`/incident-clusters?days=${days}`),
  getIncidentCluster: (id: number) =>
    request<IncidentCluster>(`/incident-clusters/${id}`),

  // Postmortems (V4.4)
  getPostmortem: (incidentId: number) =>
    request<Postmortem>(`/incidents/${incidentId}/postmortem`),
  putPostmortem: (
    incidentId: number,
    payload: {
      summary?: string | null;
      root_cause?: string | null;
      impact?: string | null;
      action_items?: { title: string; owner?: string | null; done?: boolean }[];
      is_public?: boolean;
    }
  ) =>
    request<Postmortem>(`/incidents/${incidentId}/postmortem`, {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  /** V4.4: downloads the incident's postmortem as a Markdown file. */
  downloadPostmortem: (incidentId: number) =>
    downloadBlob(
      `/incidents/${incidentId}/postmortem.md`,
      `postmortem-${incidentId}.md`
    ),

  // M5: AI status-update drafts (never auto-posted; owner/admin approval
  // claims the draft and posts it to incident_updates).
  createStatusUpdateDraft: (incidentId: number) =>
    request<StatusUpdateDraft>(
      `/incidents/${incidentId}/status-update-drafts`,
      { method: "POST" }
    ),
  listStatusUpdateDrafts: (incidentId: number) =>
    request<StatusUpdateDraft[]>(
      `/incidents/${incidentId}/status-update-drafts`
    ),
  approveStatusUpdateDraft: (incidentId: number, draftId: number) =>
    request<StatusUpdateDraft>(
      `/incidents/${incidentId}/status-update-drafts/${draftId}/approve`,
      { method: "POST" }
    ),
  rejectStatusUpdateDraft: (incidentId: number, draftId: number) =>
    request<StatusUpdateDraft>(
      `/incidents/${incidentId}/status-update-drafts/${draftId}/reject`,
      { method: "POST" }
    ),

  // M5: AI postmortem drafting (unpublished draft) and explicit publish.
  draftPostmortem: (incidentId: number) =>
    request<Postmortem>(`/incidents/${incidentId}/postmortem/draft`, {
      method: "POST",
    }),
  publishPostmortem: (incidentId: number) =>
    request<Postmortem>(`/incidents/${incidentId}/postmortem/publish`, {
      method: "POST",
    }),

  // Action items (V12.4)
  listActionItems: (params?: {
    status?: string;
    owner?: number;
    overdue?: boolean;
  }) => {
    const query = new URLSearchParams();
    if (params?.status) query.set("status", params.status);
    if (params?.owner !== undefined) query.set("owner", String(params.owner));
    if (params?.overdue !== undefined) {
      query.set("overdue", String(params.overdue));
    }
    const qs = query.toString();
    return request<ActionItem[]>(`/action-items${qs ? `?${qs}` : ""}`);
  },
  getActionItemSummary: () =>
    request<ActionItemSummary>("/action-items/summary"),
  createActionItem: (payload: ActionItemCreatePayload) =>
    request<ActionItem>("/action-items", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchActionItem: (
    id: number,
    payload: Partial<ActionItemCreatePayload>
  ) =>
    request<ActionItem>(`/action-items/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteActionItem: (id: number) =>
    request<void>(`/action-items/${id}`, { method: "DELETE" }),
  listIncidentActionItems: (incidentId: number) =>
    request<ActionItem[]>(`/incidents/${incidentId}/action-items`),

  // Maintenance windows (V3.2, recurring V13.1)
  listMaintenanceWindows: (includeOccurrences = false) =>
    request<MaintenanceWindow[]>(
      `/maintenance-windows${includeOccurrences ? "?include_occurrences=true" : ""}`
    ),
  createMaintenanceWindow: (payload: {
    title: string;
    monitor_id?: number | null;
    starts_at: string;
    ends_at: string;
    recurrence?: MaintenanceRecurrence;
    recurrence_interval?: number;
    recurrence_days?: string | null;
    recurrence_until?: string | null;
    // V13.2: public exposure + opt-in subscriber notices (backend defaults
    // are true / false, but send them explicitly from the form).
    is_public?: boolean;
    notify_subscribers?: boolean;
  }) =>
    request<MaintenanceWindow>("/maintenance-windows", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  /** Planned subscriber notices for the org, newest first (V13.2). */
  listMaintenanceNotices: (params?: {
    window_id?: number;
    status?: string;
    limit?: number;
  }) => {
    const query = new URLSearchParams();
    if (params?.window_id !== undefined) {
      query.set("window_id", String(params.window_id));
    }
    if (params?.status) query.set("status", params.status);
    if (params?.limit !== undefined) query.set("limit", String(params.limit));
    const qs = query.toString();
    return request<MaintenanceNotice[]>(
      `/maintenance-windows/notices${qs ? `?${qs}` : ""}`
    );
  },
  /** Computed future occurrences of a recurring template (no DB writes). */
  listMaintenanceOccurrences: (id: number, limit = 10, until?: string) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (until) params.set("until", until);
    return request<MaintenanceOccurrence[]>(
      `/maintenance-windows/${id}/occurrences?${params.toString()}`
    );
  },
  /** Maintenance occurrences overlapping a date range (V13.3) — one-offs and
   *  recurring expansions alike, deduped and sorted by occurrence start. */
  getMaintenanceCalendar: (start: string, end: string) => {
    const params = new URLSearchParams({ start, end });
    return request<MaintenanceCalendarEvent[]>(
      `/maintenance-windows/calendar?${params.toString()}`
    );
  },
  deleteMaintenanceWindow: (id: number) =>
    request<void>(`/maintenance-windows/${id}`, { method: "DELETE" }),

  // Alert silences (V6.1)
  listSilences: () => request<AlertSilence[]>("/silences"),
  listActiveSilences: () => request<AlertSilence[]>("/silences/active"),
  createSilence: (payload: {
    name: string;
    monitor_id?: number | null;
    match_severity?: IncidentSeverity | null;
    reason?: string | null;
    starts_at: string;
    ends_at: string;
  }) =>
    request<AlertSilence>("/silences", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchSilence: (
    id: number,
    payload: {
      name?: string;
      monitor_id?: number | null;
      match_severity?: IncidentSeverity | null;
      reason?: string | null;
      starts_at?: string;
      ends_at?: string;
      is_active?: boolean;
    }
  ) =>
    request<AlertSilence>(`/silences/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  expireSilence: (id: number) =>
    request<AlertSilence>(`/silences/${id}/expire`, { method: "POST" }),
  deleteSilence: (id: number) =>
    request<void>(`/silences/${id}`, { method: "DELETE" }),

  // Dashboard stats (V3.2)
  dashboardStats: () => request<DashboardStats>("/dashboard/stats"),

  // Webhooks
  listWebhooks: () => request<WebhookEndpoint[]>("/webhooks"),
  createWebhook: (payload: {
    url: string;
    name?: string | null;
    events?: string[] | null;
    is_active?: boolean;
    max_attempts?: number;
  }) =>
    request<WebhookEndpoint>("/webhooks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchWebhook: (
    id: number,
    payload: {
      is_active?: boolean;
      url?: string;
      name?: string | null;
      events?: string[] | null;
      max_attempts?: number;
    }
  ) =>
    request<WebhookEndpoint>(`/webhooks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteWebhook: (id: number) =>
    request<void>(`/webhooks/${id}`, { method: "DELETE" }),
  testWebhook: (id: number) =>
    request<WebhookTestResult>(`/webhooks/${id}/test`, { method: "POST" }),
  /** Full signing secret, fetched on demand (CRUD responses only carry a hint). */
  getWebhookSecret: (id: number) =>
    request<{ secret: string }>(`/webhooks/${id}/secret`),
  listWebhookDeliveries: (id: number, limit = 50, status?: string) => {
    const params = new URLSearchParams({ limit: String(limit) });
    if (status) params.set("status", status);
    return request<WebhookDelivery[]>(
      `/webhooks/${id}/deliveries?${params.toString()}`
    );
  },
  /** Manual replay of a terminal failed/dead delivery (V14.1). */
  replayWebhookDelivery: (id: number, deliveryId: number) =>
    request<WebhookDelivery>(`/webhooks/${id}/deliveries/${deliveryId}/replay`, {
      method: "POST",
    }),

  // Auto-remediation (V12.1)
  listRemediationActions: () =>
    request<RemediationAction[]>("/remediation-actions"),
  createRemediationAction: (payload: {
    name: string;
    url: string;
    monitor_id?: number | null;
    method?: string;
    headers?: Record<string, string> | null;
    body_template?: string | null;
    cooldown_seconds?: number;
    enabled?: boolean;
  }) =>
    request<RemediationAction>("/remediation-actions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchRemediationAction: (
    id: number,
    payload: {
      name?: string;
      monitor_id?: number | null;
      url?: string;
      method?: string;
      headers?: Record<string, string> | null;
      body_template?: string | null;
      cooldown_seconds?: number;
      enabled?: boolean;
    }
  ) =>
    request<RemediationAction>(`/remediation-actions/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteRemediationAction: (id: number) =>
    request<void>(`/remediation-actions/${id}`, { method: "DELETE" }),
  testRemediationAction: (id: number) =>
    request<RemediationTestResult>(`/remediation-actions/${id}/test`, {
      method: "POST",
    }),
  listRemediationRuns: (id: number, limit = 50) =>
    request<RemediationRun[]>(`/remediation-actions/${id}/runs?limit=${limit}`),

  // Team: invites & members (V2.3)
  listMembers: () => request<OrgMembersResponse>("/orgs/members"),
  createInvite: (email: string, role: "admin" | "member" = "member") =>
    request<OrgInviteCreated>("/orgs/invites", {
      method: "POST",
      body: JSON.stringify({ email, role }),
    }),
  acceptInvite: (payload: {
    token: string;
    password?: string;
    name?: string;
  }) =>
    request<TokenPair>("/auth/accept-invite", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // API keys (V2.3)
  listApiKeys: () => request<ApiKey[]>("/api-keys"),
  createApiKey: (name: string) =>
    request<ApiKeyCreated>("/api-keys", {
      method: "POST",
      body: JSON.stringify({ name }),
    }),
  deleteApiKey: (id: number) =>
    request<void>(`/api-keys/${id}`, { method: "DELETE" }),

  // Probe agents (V16.1)
  listProbeAgents: () => request<ProbeAgent[]>("/probe-agents"),
  createProbeAgent: (
    name: string,
    authMode: "legacy" | "signed" = "legacy"
  ): Promise<ProbeAgentCreated | ProbeAgentSignedCreated> =>
    request<ProbeAgentCreated | ProbeAgentSignedCreated>("/probe-agents", {
      method: "POST",
      body: JSON.stringify({ name, auth_mode: authMode }),
    }),
  rotateProbeAgentSigningKey: (id: number) =>
    request<ProbeAgentRotateResponse>(`/probe-agents/${id}/rotate-signing-key`, {
      method: "POST",
    }),
  patchProbeAgent: (
    id: number,
    payload: { name?: string; is_active?: boolean }
  ) =>
    request<ProbeAgent>(`/probe-agents/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteProbeAgent: (id: number) =>
    request<void>(`/probe-agents/${id}`, { method: "DELETE" }),

  // Alert channels (V2.3)
  listAlertChannels: () => request<AlertChannel[]>("/alert-channels"),
  createAlertChannel: (
    type: AlertChannelType,
    config: Record<string, unknown>,
    activeHours?: ActiveHoursWindow[] | null
  ) =>
    request<AlertChannel>("/alert-channels", {
      method: "POST",
      body: JSON.stringify({
        type,
        config,
        ...(activeHours ? { active_hours: activeHours } : {}),
      }),
    }),
  patchAlertChannel: (
    id: number,
    payload: {
      is_active?: boolean;
      config?: Record<string, unknown>;
      active_hours?: ActiveHoursWindow[] | null;
    }
  ) =>
    request<AlertChannel>(`/alert-channels/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteAlertChannel: (id: number) =>
    request<void>(`/alert-channels/${id}`, { method: "DELETE" }),
  listAlertChannelDeliveries: (channelId: number, limit = 50) =>
    request<NotificationDelivery[]>(
      `/alert-channels/${channelId}/deliveries?limit=${limit}`
    ),
  /** Manual replay of a terminal failed/dead notification (V14.2). */
  retryNotificationDelivery: (deliveryId: number) =>
    request<NotificationDelivery>(
      `/alert-channels/deliveries/${deliveryId}/retry`,
      { method: "POST" }
    ),
  /** Fire one real test trigger at a PagerDuty/Opsgenie/SMS/Web Push channel. */
  testAlertChannel: (id: number) =>
    request<AlertChannelTestResult>(`/alert-channels/${id}/test`, {
      method: "POST",
    }),

  // Browser push subscriptions (Web Push / VAPID)
  getVapidPublicKey: () =>
    request<VapidPublicKey>("/push-subscriptions/vapid-public-key"),
  listPushSubscriptions: () =>
    request<PushSubscription[]>("/push-subscriptions"),
  createPushSubscription: (payload: {
    endpoint: string;
    p256dh: string;
    auth: string;
  }) =>
    request<PushSubscription>("/push-subscriptions", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deletePushSubscription: (id: number) =>
    request<void>(`/push-subscriptions/${id}`, { method: "DELETE" }),

  // Escalation policies (V4.2)
  listEscalationPolicies: () =>
    request<EscalationPolicy[]>("/escalation-policies"),
  createEscalationPolicy: (payload: {
    name: string;
    description?: string | null;
    steps: { alert_channel_id: number; delay_minutes?: number }[];
  }) =>
    request<EscalationPolicy>("/escalation-policies", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchEscalationPolicy: (
    id: number,
    payload: {
      name?: string;
      description?: string | null;
      steps?: { alert_channel_id: number; delay_minutes?: number }[];
    }
  ) =>
    request<EscalationPolicy>(`/escalation-policies/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteEscalationPolicy: (id: number) =>
    request<void>(`/escalation-policies/${id}`, { method: "DELETE" }),

  // Public status page (no auth)
  statusPage: (slug: string) => request<StatusPage>(`/status/${slug}`),
  subscribeStatus: (slug: string, email: string) =>
    request<SubscribeResponse>(`/status/${slug}/subscribe`, {
      method: "POST",
      body: JSON.stringify({ email }),
    }),
  // Public status history & uptime calendar (V11.4, no auth)
  statusHistory: (slug: string, months = 3) =>
    request<StatusHistoryResponse>(`/public/status/${slug}/history?months=${months}`),
  statusCalendar: (slug: string, days = 90) =>
    request<StatusCalendarResponse>(`/public/status/${slug}/calendar?days=${days}`),

  // Status page subscribers & incident broadcasts (V6.3)
  listStatusSubscribers: () =>
    request<StatusSubscriber[]>("/status-subscribers"),
  deleteStatusSubscriber: (id: number) =>
    request<void>(`/status-subscribers/${id}`, { method: "DELETE" }),
  listSubscriberNotifications: (limit = 50) =>
    request<SubscriberNotification[]>(
      `/status-subscribers/notifications?limit=${limit}`
    ),

  // Custom dashboards & shareable views (V6.4)
  listDashboards: () => request<CustomDashboard[]>("/dashboards"),
  createDashboard: (payload: {
    name: string;
    description?: string | null;
    widgets?: DashboardWidget[];
  }) =>
    request<CustomDashboard>("/dashboards", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchDashboard: (
    id: number,
    payload: {
      name?: string;
      description?: string | null;
      widgets?: DashboardWidget[] | null;
      is_public?: boolean;
    }
  ) =>
    request<CustomDashboard>(`/dashboards/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteDashboard: (id: number) =>
    request<void>(`/dashboards/${id}`, { method: "DELETE" }),
  getDashboardData: (id: number) =>
    request<DashboardDataResponse>(`/dashboards/${id}/data`),
  getPublicDashboard: (shareToken: string) =>
    request<PublicDashboard>(`/public/dashboards/${shareToken}`),

  // Incident runbooks & checklist execution (V7.1)
  listRunbooks: () => request<Runbook[]>("/runbooks"),
  createRunbook: (payload: {
    name: string;
    slug?: string | null;
    description?: string | null;
    steps?: RunbookStep[];
    trigger_monitor_id?: number | null;
    auto_attach?: boolean;
  }) =>
    request<Runbook>("/runbooks", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchRunbook: (
    id: number,
    payload: {
      name?: string;
      slug?: string;
      description?: string | null;
      steps?: RunbookStep[];
      trigger_monitor_id?: number | null;
      auto_attach?: boolean;
    }
  ) =>
    request<Runbook>(`/runbooks/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteRunbook: (id: number) =>
    request<void>(`/runbooks/${id}`, { method: "DELETE" }),
  listIncidentRunbooks: (incidentId: number) =>
    request<IncidentRunbookRun[]>(`/incidents/${incidentId}/runbooks`),
  attachIncidentRunbook: (incidentId: number, runbookId: number) =>
    request<IncidentRunbookRun>(
      `/incidents/${incidentId}/runbooks/${runbookId}/attach`,
      { method: "POST" }
    ),
  patchIncidentRunbookRun: (
    incidentId: number,
    runId: number,
    payload: { completed_steps?: number[]; status?: RunbookRunStatus }
  ) =>
    request<IncidentRunbookRun>(`/incidents/${incidentId}/runbooks/${runId}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // Service catalog & dependency graph (V7.2)
  listServices: () => request<Service[]>("/services"),
  createService: (payload: {
    name: string;
    slug?: string | null;
    tier?: ServiceTier;
    owner_email?: string | null;
    repo_url?: string | null;
    description?: string | null;
  }) =>
    request<Service>("/services", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchService: (
    id: number,
    payload: {
      name?: string;
      slug?: string;
      tier?: ServiceTier;
      owner_email?: string | null;
      repo_url?: string | null;
      description?: string | null;
    }
  ) =>
    request<Service>(`/services/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteService: (id: number) => request<void>(`/services/${id}`, { method: "DELETE" }),
  getServiceGraph: () => request<ServiceGraph>("/services/graph"),
  linkServiceMonitor: (serviceId: number, monitorId: number) =>
    request<ServiceMonitorInfo>(
      `/services/${serviceId}/monitors/${monitorId}`,
      { method: "POST" }
    ),
  unlinkServiceMonitor: (serviceId: number, monitorId: number) =>
    request<void>(`/services/${serviceId}/monitors/${monitorId}`, {
      method: "DELETE",
    }),
  createServiceDependency: (
    serviceId: number,
    payload: {
      depends_on_service_id: number;
      relationship_type?: DependencyRelationship;
    }
  ) =>
    request<ServiceDependency>(`/services/${serviceId}/dependencies`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteServiceDependency: (serviceId: number, depId: number) =>
    request<void>(`/services/${serviceId}/dependencies/${depId}`, {
      method: "DELETE",
    }),

  // Incident roles & SLA metrics (V7.3)
  listIncidentRoles: (incidentId: number) =>
    request<IncidentRole[]>(`/incidents/${incidentId}/roles`),
  assignIncidentRole: (
    incidentId: number,
    userId: number,
    role: IncidentRoleName
  ) =>
    request<IncidentRole>(`/incidents/${incidentId}/roles`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId, role }),
    }),
  removeIncidentRole: (incidentId: number, roleId: number) =>
    request<void>(`/incidents/${incidentId}/roles/${roleId}`, {
      method: "DELETE",
    }),
  listSlaPolicies: () => request<SlaPolicy[]>("/sla-policies"),
  createSlaPolicy: (payload: {
    severity: IncidentSeverity;
    ack_target_minutes?: number;
    resolve_target_minutes?: number;
  }) =>
    request<SlaPolicy>("/sla-policies", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchSlaPolicy: (
    id: number,
    payload: {
      ack_target_minutes?: number;
      resolve_target_minutes?: number;
    }
  ) =>
    request<SlaPolicy>(`/sla-policies/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteSlaPolicy: (id: number) =>
    request<void>(`/sla-policies/${id}`, { method: "DELETE" }),
  getIncidentMetrics: () => request<IncidentMetrics>("/incidents/metrics"),

  // Scheduled reports & executive digests (V7.4)
  listScheduledReports: () =>
    request<ScheduledReport[]>("/scheduled-reports"),
  createScheduledReport: (payload: {
    name: string;
    cadence: ReportCadence;
    report_type: ReportType;
    recipients: string[];
  }) =>
    request<ScheduledReport>("/scheduled-reports", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchScheduledReport: (
    id: number,
    payload: {
      name?: string;
      cadence?: ReportCadence;
      report_type?: ReportType;
      recipients?: string[];
      is_active?: boolean;
    }
  ) =>
    request<ScheduledReport>(`/scheduled-reports/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteScheduledReport: (id: number) =>
    request<void>(`/scheduled-reports/${id}`, { method: "DELETE" }),
  runScheduledReport: (id: number) =>
    request<ReportRun>(`/scheduled-reports/${id}/run`, { method: "POST" }),
  listReportRuns: (id: number) =>
    request<ReportRun[]>(`/scheduled-reports/${id}/runs`),

  // M5: NL-described briefings.
  createBriefing: (payload: { prompt: string; recipients?: string[] }) =>
    request<Briefing>("/briefings", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listBriefings: () => request<Briefing[]>("/briefings"),
  getBriefing: (id: number) => request<Briefing>(`/briefings/${id}`),
  patchBriefing: (
    id: number,
    payload: {
      name?: string;
      prompt?: string;
      recipients?: string[];
      is_active?: boolean;
    }
  ) =>
    request<Briefing>(`/briefings/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteBriefing: (id: number) =>
    request<void>(`/briefings/${id}`, { method: "DELETE" }),
  generateBriefing: (id: number) =>
    request<BriefingRun>(`/briefings/${id}/generate`, { method: "POST" }),
  listBriefingRuns: (id: number, limit?: number, offset?: number) => {
    const query = new URLSearchParams();
    if (limit !== undefined) query.set("limit", String(limit));
    if (offset !== undefined) query.set("offset", String(offset));
    const qs = query.toString();
    return request<BriefingRun[]>(`/briefings/${id}/runs${qs ? `?${qs}` : ""}`);
  },

  // Anomaly detection & latency baseline alerts (V8.1)
  listAnomalyRules: () => request<AnomalyRule[]>("/anomalies/rules"),
  createAnomalyRule: (payload: {
    monitor_id: number;
    metric?: AnomalyMetric;
    z_score_threshold?: number;
    baseline_window_hours?: number;
  }) =>
    request<AnomalyRule>("/anomalies/rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchAnomalyRule: (
    id: number,
    payload: {
      z_score_threshold?: number;
      baseline_window_hours?: number;
      is_active?: boolean;
    }
  ) =>
    request<AnomalyRule>(`/anomalies/rules/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteAnomalyRule: (id: number) =>
    request<void>(`/anomalies/rules/${id}`, { method: "DELETE" }),
  evaluateAnomaly: (
    monitorId: number,
    payload: { observed_value?: number; rule_id?: number } = {}
  ) =>
    request<AnomalyEvaluateResponse>(`/anomalies/evaluate/${monitorId}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listAnomalyEvents: (params: {
    status?: AnomalyEventStatus;
    monitor_id?: number;
    limit?: number;
    offset?: number;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.monitor_id !== undefined)
      qs.set("monitor_id", String(params.monitor_id));
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const query = qs.toString();
    return request<AnomalyEventListResponse>(
      `/anomalies/events${query ? `?${query}` : ""}`
    );
  },
  acknowledgeAnomalyEvent: (id: number) =>
    request<AnomalyEvent>(`/anomalies/events/${id}/ack`, { method: "POST" }),
  listAnomalySuppressionProposals: (params: {
    status?: string;
    limit?: number;
    offset?: number;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.status) qs.set("status", params.status);
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const query = qs.toString();
    return request<AnomalySuppressionProposalListResponse>(
      `/anomalies/suppression-proposals${query ? `?${query}` : ""}`
    );
  },

  // External dependencies & third-party status tracking (V8.2)
  listExternalDependencies: () =>
    request<ExternalDependency[]>("/external-dependencies"),
  createExternalDependency: (payload: {
    name: string;
    provider?: string;
    status_url?: string | null;
  }) =>
    request<ExternalDependency>("/external-dependencies", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchExternalDependency: (
    id: number,
    payload: {
      name?: string;
      provider?: string;
      status_url?: string | null;
      last_note?: string | null;
    }
  ) =>
    request<ExternalDependency>(`/external-dependencies/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteExternalDependency: (id: number) =>
    request<void>(`/external-dependencies/${id}`, { method: "DELETE" }),
  updateDependencyStatus: (
    id: number,
    payload: { status: DependencyStatus; note?: string | null }
  ) =>
    request<ExternalDependency>(`/external-dependencies/${id}/status`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listDependencyEvents: (id: number) =>
    request<ExternalDependencyEvent[]>(
      `/external-dependencies/${id}/events`
    ),
  getDependencySummary: () =>
    request<DependencySummary>("/external-dependencies/summary"),

  // Inbound alert integrations & webhook ingestion (V8.3)
  listInboundIntegrations: () =>
    request<InboundIntegration[]>("/inbound-integrations"),
  createInboundIntegration: (payload: {
    name: string;
    source_type?: string;
    default_severity?: InboundSeverity;
    auto_create_incident?: boolean;
  }) =>
    request<InboundIntegration>("/inbound-integrations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchInboundIntegration: (
    id: number,
    payload: {
      name?: string;
      source_type?: string;
      default_severity?: InboundSeverity;
      auto_create_incident?: boolean;
      is_active?: boolean;
    }
  ) =>
    request<InboundIntegration>(`/inbound-integrations/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteInboundIntegration: (id: number) =>
    request<void>(`/inbound-integrations/${id}`, { method: "DELETE" }),
  listInboundEvents: (id: number) =>
    request<InboundEvent[]>(`/inbound-integrations/${id}/events`),

  // Incident templates & quick-declare workflows (V8.4)
  listIncidentTemplates: () =>
    request<IncidentTemplate[]>("/incident-templates"),
  createIncidentTemplate: (payload: {
    name: string;
    slug?: string;
    default_title: string;
    default_severity?: IncidentSeverity;
    default_message?: string | null;
    is_public?: boolean;
    default_runbook_id?: number | null;
  }) =>
    request<IncidentTemplate>("/incident-templates", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchIncidentTemplate: (
    id: number,
    payload: {
      name?: string;
      slug?: string;
      default_title?: string;
      default_severity?: IncidentSeverity;
      default_message?: string | null;
      is_public?: boolean;
      default_runbook_id?: number | null;
    }
  ) =>
    request<IncidentTemplate>(`/incident-templates/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteIncidentTemplate: (id: number) =>
    request<void>(`/incident-templates/${id}`, { method: "DELETE" }),
  declareIncidentFromTemplate: (
    id: number,
    payload: {
      title?: string;
      message?: string | null;
      severity?: IncidentSeverity;
      is_public?: boolean;
      monitor_id?: number | null;
    } = {}
  ) =>
    request<IncidentTemplateDeclareResult>(
      `/incident-templates/${id}/declare`,
      { method: "POST", body: JSON.stringify(payload) }
    ),

  // Deployment & release tracking (V9.1)
  listDeployments: (params?: { environment?: string; service_id?: number }) => {
    const qs = new URLSearchParams();
    if (params?.environment) qs.set("environment", params.environment);
    if (params?.service_id !== undefined)
      qs.set("service_id", String(params.service_id));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<Deployment[]>(`/deployments${suffix}`);
  },
  createDeployment: (payload: {
    version: string;
    environment?: string;
    service_id?: number | null;
    commit_sha?: string | null;
    summary?: string | null;
    deployed_by?: string | null;
    status?: DeploymentStatus;
    deployed_at?: string | null;
  }) =>
    request<Deployment>("/deployments", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getDeployment: (id: number) => request<Deployment>(`/deployments/${id}`),
  patchDeployment: (
    id: number,
    payload: {
      version?: string;
      environment?: string;
      service_id?: number | null;
      commit_sha?: string | null;
      summary?: string | null;
      deployed_by?: string | null;
      status?: DeploymentStatus;
      deployed_at?: string;
    }
  ) =>
    request<Deployment>(`/deployments/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteDeployment: (id: number) =>
    request<void>(`/deployments/${id}`, { method: "DELETE" }),
  /** Deployments that landed within `windowMinutes` before an incident started. */
  correlateDeployments: (incidentId: number, windowMinutes = 60) =>
    request<DeploymentCorrelation>(
      `/deployments/correlate/${incidentId}?window_minutes=${windowMinutes}`
    ),

  // SSL/TLS certificate expiry inventory (V9.2)
  listCertificates: (params?: { status?: CertificateStatus }) => {
    const qs = new URLSearchParams();
    if (params?.status) qs.set("status", params.status);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<TrackedCertificate[]>(`/certificates${suffix}`);
  },
  createCertificate: (payload: {
    hostname: string;
    port?: number;
    warn_days_before?: number;
  }) =>
    request<TrackedCertificate>("/certificates", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getCertificate: (id: number) =>
    request<TrackedCertificate>(`/certificates/${id}`),
  patchCertificate: (
    id: number,
    payload: {
      hostname?: string;
      port?: number;
      warn_days_before?: number;
    }
  ) =>
    request<TrackedCertificate>(`/certificates/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteCertificate: (id: number) =>
    request<void>(`/certificates/${id}`, { method: "DELETE" }),
  /** Record an observed snapshot — the backend recomputes the status. */
  recordCertificateCheck: (
    id: number,
    payload?: {
      issuer?: string | null;
      subject?: string | null;
      expires_at?: string | null;
    }
  ) =>
    request<TrackedCertificate>(`/certificates/${id}/record-check`, {
      method: "POST",
      body: JSON.stringify(payload ?? {}),
    }),
  /** Expired or expiring-soon certificates, soonest expiry first. */
  listExpiringCertificates: () =>
    request<TrackedCertificate[]>("/certificates/expiring"),

  // Notification routing rules & route simulator (V9.3)
  listRoutingRules: () => request<RoutingRule[]>("/routing-rules"),
  createRoutingRule: (payload: {
    name: string;
    priority?: number;
    match_severity?: string | null;
    match_tag?: string | null;
    target_channel?: string;
    target_config?: Record<string, unknown>;
    is_active?: boolean;
  }) =>
    request<RoutingRule>("/routing-rules", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  patchRoutingRule: (
    id: number,
    payload: {
      name?: string;
      priority?: number;
      match_severity?: string | null;
      match_tag?: string | null;
      target_channel?: string;
      target_config?: Record<string, unknown> | null;
      is_active?: boolean;
    }
  ) =>
    request<RoutingRule>(`/routing-rules/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteRoutingRule: (id: number) =>
    request<void>(`/routing-rules/${id}`, { method: "DELETE" }),
  /**
   * Route simulator — the rules that would fire for a candidate alert
   * payload, in dispatch order (priority ascending).
   */
  simulateRouting: (payload: {
    severity?: string | null;
    tags?: string[];
  }) =>
    request<RoutingRule[]>("/routing-rules/simulate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Organization quotas & usage metering (V9.4)
  /** Plan tier + live counts vs. limits (auto-provisions the org's row). */
  getUsageSummary: () => request<UsageSummary>("/usage/summary"),
  /** Per-org AI settings (any membership; writes are owner/admin only). */
  getAiSettings: () => request<AiSettings>("/ai-settings"),
  patchAiSettings: (payload: AiSettingsPatch) =>
    request<AiSettings>("/ai-settings", { method: "PATCH", body: JSON.stringify(payload) }),
  /** Set/replace the BYOK LLM key. Stored hash-only; the key is never
   *  returned by any endpoint and must not be persisted client-side. */
  setAiByokKey: (apiKey: string) =>
    request<AiByokStatus>("/ai-settings/byok", {
      method: "POST",
      body: JSON.stringify({ api_key: apiKey }),
    }),
  clearAiByokKey: () => request<AiByokStatus>("/ai-settings/byok", { method: "DELETE" }),
  /** Per-org AI metering (runs, tokens, cost estimate). */
  getAiUsageSummary: () => request<AiUsageSummary>("/usage/ai"),
  listAiRuns: (params?: { limit?: number; offset?: number }) => {
    const qs = new URLSearchParams();
    if (params?.limit !== undefined) qs.set("limit", String(params.limit));
    if (params?.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<AiRun[]>(`/usage/ai/runs${suffix}`);
  },
  /** Create a copilot draft from a natural-language prompt. Draft
   *  only — nothing is executed until confirmed. Falls back
   *  deterministically (fallback: true) when the LLM is unconfigured. */
  createCopilotCommand: (prompt: string) =>
    request<CopilotCommand>("/copilot/commands", {
      method: "POST",
      body: JSON.stringify({ prompt }),
    }),
  /** Confirm a copilot draft, optionally with edited fields. Monitor
   *  drafts execute through normal monitor validation (SSRF/quota). */
  confirmCopilotCommand: (id: string, draft?: CopilotDraft) =>
    request<CopilotConfirmResponse>(`/copilot/commands/${encodeURIComponent(id)}/confirm`, {
      method: "POST",
      body: JSON.stringify(draft ? { draft } : {}),
    }),
  /** Discard a pending copilot draft. */
  discardCopilotCommand: (id: string) =>
    request<CopilotCommand>(`/copilot/commands/${encodeURIComponent(id)}/discard`, {
      method: "POST",
      body: JSON.stringify({}),
    }),

  // M6: AI config diffs, clustering & explanations
  /** Propose a natural-language config change. Returns a diff preview
   *  only — nothing changes until confirmed. Owner/admin only. */
  createAiConfigDiff: (prompt: string) =>
    request<AiConfigDiffRead>("/ai-config/diffs", {
      method: "POST",
      body: JSON.stringify({ prompt }),
    }),
  /** Fetch one diff proposal (any member, own org only). */
  getAiConfigDiff: (id: number) =>
    request<AiConfigDiffRead>(`/ai-config/diffs/${id}`),
  /** Apply a confirmed diff proposal. Owner/admin only. */
  applyAiConfigDiff: (id: number) =>
    request<AiConfigDiffRead>(`/ai-config/diffs/${id}/apply`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  /** Discard a pending diff proposal. Owner/admin only. */
  discardAiConfigDiff: (id: number) =>
    request<AiConfigDiffRead>(`/ai-config/diffs/${id}/discard`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  /** Propose monitor clusters from host/tag/dependency evidence.
   *  Advisory only — nothing is created until approved. Owner/admin only. */
  proposeAiClusters: () =>
    request<AiClusterProposalRead>("/ai-config/clusters/propose", {
      method: "POST",
      body: JSON.stringify({}),
    }),
  /** Approve a cluster proposal, creating services + links. Owner/admin only. */
  approveAiCluster: (id: number) =>
    request<AiClusterProposalRead>(`/ai-config/clusters/${id}/approve`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  /** Discard a pending cluster proposal. Owner/admin only. */
  discardAiCluster: (id: number) =>
    request<AiClusterProposalRead>(`/ai-config/clusters/${id}/discard`, {
      method: "POST",
      body: JSON.stringify({}),
    }),
  /** Evidence-scoped explanation of an SLO's breach risk. */
  getSloExplanation: (sloId: number) =>
    request<AiExplanationRead>(`/ai-config/explanations/slo/${sloId}`),
  /** Evidence-scoped explanation of downtime cost impact. */
  getCostExplanation: (days = 30) =>
    request<AiExplanationRead>(`/ai-config/explanations/cost?days=${days}`),

  /** Adjust the informational metering limits — owner/admin only,
   *  audit-logged. The plan tier and monitors limit are billing-owned
   *  (#93) and rejected by the API if sent. */
  patchUsageQuotas: (payload: {
    max_members?: number;
    max_webhooks?: number;
    max_status_subscribers?: number;
  }) =>
    request<OrgQuota>("/usage/quotas", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // Billing (Stripe Checkout, Phase 1)
  /** Config-defined plan catalog; no Stripe call. Paid plans report
   *  ``available: false`` when Stripe is unconfigured. */
  getBillingPlans: () => request<BillingPlan[]>("/billing/plans"),
  /** The org's current billing state (``status: "none"`` pre-checkout). */
  getBillingSubscription: () =>
    request<BillingSubscription>("/billing/subscription"),
  /** Start a hosted Checkout session for a paid plan (owner/admin,
   *  human JWT only); the returned URL is the only Stripe surface
   *  exposed to the browser. */
  createCheckout: (planId: string) =>
    request<CheckoutResponse>("/billing/checkout", {
      method: "POST",
      body: JSON.stringify({ plan_id: planId }),
    }),
  /** Open the Stripe Billing Portal (owner/admin, human JWT only);
   *  the returned URL is the only Stripe surface exposed. */
  createPortalSession: () =>
    request<PortalSessionResponse>("/billing/portal", { method: "POST" }),

  // Data retention
  /** Stored windows plus effective (global-default-resolved) values;
   *  auto-provisions an all-null settings row on first read. */
  getRetentionSettings: () =>
    request<OrgRetentionSettingsRead>("/retention/settings"),
  /** Partial update — owner/admin only, audit-logged. An explicit null
   *  resets a window to inherit the global default. */
  updateRetentionSettings: (payload: OrgRetentionSettingsPatch) =>
    request<OrgRetentionSettingsRead>("/retention/settings", {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  // Chaos / GameDay drills & fault injection exercises (V10.1)
  /** The drill board, newest first; optionally filtered by status. */
  listChaosDrills: (status?: DrillStatus) =>
    request<ChaosDrill[]>(
      status
        ? `/chaos-drills?status=${encodeURIComponent(status)}`
        : "/chaos-drills"
    ),
  /** Plan a drill — owner/admin only, audit-logged. */
  createChaosDrill: (payload: {
    name: string;
    drill_type?: DrillType;
    service_id?: number | null;
    hypothesis?: string | null;
  }) =>
    request<ChaosDrill>("/chaos-drills", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getChaosDrill: (id: number) => request<ChaosDrill>(`/chaos-drills/${id}`),
  /** Patch planning fields only — lifecycle fields are start/complete-only. */
  patchChaosDrill: (
    id: number,
    payload: {
      name?: string;
      drill_type?: DrillType;
      service_id?: number | null;
      hypothesis?: string | null;
    }
  ) =>
    request<ChaosDrill>(`/chaos-drills/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteChaosDrill: (id: number) =>
    request<void>(`/chaos-drills/${id}`, { method: "DELETE" }),
  /** Begin the exercise: planned → running, stamps started_at (409 otherwise). */
  startChaosDrill: (id: number) =>
    request<ChaosDrill>(`/chaos-drills/${id}/start`, { method: "POST" }),
  /** Record the verdict: running → completed, stamps ended_at + passed. */
  completeChaosDrill: (
    id: number,
    payload: { passed: boolean; outcome_notes?: string | null }
  ) =>
    request<ChaosDrill>(`/chaos-drills/${id}/complete`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  /** Totals, counts by status, and the pass rate over completed drills. */
  getChaosDrillSummary: () =>
    request<ChaosDrillSummary>("/chaos-drills/summary"),

  // Config-as-Code: JSON export, import & snapshots (V10.2)
  /** The org's monitors + SLOs as a portable JSON document. */
  exportConfig: () => request<ConfigExport>("/config/export"),
  /** Upsert a config document — idempotent; dry_run (the default) previews
   *  without writing, an apply records a snapshot. Owner/admin only. */
  importConfig: (payload: {
    name: string;
    dry_run?: boolean;
    monitors?: Partial<ConfigMonitor>[];
    slos?: Partial<ConfigSlo>[];
  }) =>
    request<ConfigImportResult>("/config/import", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  /** Applied-import history, newest first (payload included). */
  listConfigSnapshots: (params: {
    limit?: number;
    offset?: number;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<ConfigSnapshotListResponse>(`/config/snapshots${suffix}`);
  },

  // Downtime cost & business impact (V10.3)
  /** The org's cost profiles, alphabetical by name. */
  listCostProfiles: () => request<ServiceCostProfile[]>("/cost-profiles"),
  /** Register a cost profile — ``service_id`` null/omitted = org-wide
   *  fallback. Owner/admin only. */
  createCostProfile: (payload: {
    name: string;
    service_id?: number | null;
    cost_per_minute_usd?: number;
    sla_penalty_per_hour_usd?: number;
    affected_users_estimate?: number;
  }) =>
    request<ServiceCostProfile>("/cost-profiles", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  /** Partial update — an explicit ``service_id: null`` detaches the
   *  profile (org-wide). Owner/admin only. */
  updateCostProfile: (
    id: number,
    payload: {
      name?: string;
      service_id?: number | null;
      cost_per_minute_usd?: number;
      sla_penalty_per_hour_usd?: number;
      affected_users_estimate?: number;
    }
  ) =>
    request<ServiceCostProfile>(`/cost-profiles/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),
  deleteCostProfile: (id: number) =>
    request<void>(`/cost-profiles/${id}`, { method: "DELETE" }),
  /** Estimated downtime minutes + USD impact (cost & SLA penalty) for
   *  incidents started in the window, broken down by severity. */
  getDowntimeImpact: (days = 30) =>
    request<DowntimeImpactReport>(`/cost-profiles/impact?days=${days}`),

  // Global search & saved queries (V10.4)
  globalSearch: (q: string, types?: SearchEntityType[]) => {
    const params = new URLSearchParams({ q });
    if (types && types.length) params.set("types", types.join(","));
    return request<GlobalSearchResponse>(`/search?${params.toString()}`);
  },
  listSavedSearches: () => request<SavedSearch[]>("/search/saved"),
  createSavedSearch: (payload: {
    name: string;
    query: string;
    entity_types?: SearchEntityType[];
  }) =>
    request<SavedSearch>("/search/saved", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteSavedSearch: (id: number) =>
    request<void>(`/search/saved/${id}`, { method: "DELETE" }),

  // Audit logs (V3.4 — owner/admin only)
  listAuditLogs: (params: {
    limit?: number;
    offset?: number;
    action?: string;
    resource_type?: string;
  } = {}) => {
    const qs = new URLSearchParams();
    if (params.limit !== undefined) qs.set("limit", String(params.limit));
    if (params.offset !== undefined) qs.set("offset", String(params.offset));
    if (params.action) qs.set("action", params.action);
    if (params.resource_type) qs.set("resource_type", params.resource_type);
    const suffix = qs.toString() ? `?${qs.toString()}` : "";
    return request<AuditLogListResponse>(`/audit-logs${suffix}`);
  },

  // SLA report export (V3.4) — downloads the file via a blob URL because the
  // JSON request helper above can't handle binary/attachment responses.
  downloadSlaReport: (days: number, format: "csv" | "json") =>
    downloadBlob(
      `/reports/sla?days=${days}&format=${format}`,
      `sla-report-${days}d.${format}`
    ),

  // Alert fatigue analytics (V11.3)
  getAlertFatigue: (days = 30) =>
    request<AlertFatigueReport>(`/analytics/alert-fatigue?days=${days}`),

  // Delivery health & dead-letter console (V14.4)
  getDeliveryHealth: (days = 30) =>
    request<DeliveryHealthReport>(`/analytics/delivery-health?days=${days}`),
  listDeadLetterDeliveries: (limit = 50) =>
    request<DeadLetterItem[]>(`/analytics/deliveries/dead-letter?limit=${limit}`),
  // Delivery-health CSV export (V14.4) — blob download, same pattern as
  // the alert-fatigue export below.
  downloadDeliveryHealthCsv: (days: number) =>
    downloadBlob(
      `/analytics/delivery-health/export.csv?days=${days}`,
      `delivery-health-${days}d.csv`
    ),

  // Alert fatigue CSV export (V11.3) — blob download, same as the SLA report.
  downloadAlertFatigueCsv: (days: number) =>
    downloadBlob(
      `/analytics/alert-fatigue/export.csv?days=${days}`,
      `alert-fatigue-${days}d.csv`
    ),

  // Reliability scorecards CSV export (V12.3) — blob download, same pattern.
  downloadScorecardsCsv: (weeks: number) =>
    downloadBlob(
      `/scorecards/export.csv?weeks=${weeks}`,
      `scorecards-${weeks}w.csv`
    ),

  // Agentic incident triage. Reads are open to any org member; the trigger
  // and the two decision endpoints are writer-only and return 403 otherwise.
  listAgentInvestigations: (params?: {
    incident_id?: number;
    status?: "running" | "completed" | "failed";
    limit?: number;
    offset?: number;
  }) => {
    const qs = new URLSearchParams();
    if (params?.incident_id !== undefined)
      qs.set("incident_id", String(params.incident_id));
    if (params?.status) qs.set("status", params.status);
    qs.set("limit", String(params?.limit ?? 20));
    qs.set("offset", String(params?.offset ?? 0));
    return request<AgentInvestigationListResponse>(
      `/agent-investigations?${qs.toString()}`
    );
  },
  listIncidentInvestigations: (incidentId: number, limit = 20) =>
    request<AgentInvestigationListResponse>(
      `/incidents/${incidentId}/investigations?limit=${limit}`
    ),
  getAgentInvestigation: (id: number) =>
    request<AgentInvestigationDetail>(`/agent-investigations/${id}`),
  triggerIncidentInvestigation: (incidentId: number) =>
    request<AgentInvestigationDetail>(
      `/incidents/${incidentId}/investigations`,
      { method: "POST" }
    ),
  approveAgentAction: (id: number) =>
    request<AgentProposedAction>(
      `/agent-proposed-actions/${id}/approve`,
      { method: "POST" }
    ),
  rejectAgentAction: (id: number, reason?: string) =>
    request<AgentProposedAction>(
      `/agent-proposed-actions/${id}/reject`,
      {
        method: "POST",
        // ``reason`` is optional server-side; sending an explicit null keeps
        // the request shape identical whether or not the on-call typed one.
        body: JSON.stringify({ reason: reason?.trim() || null }),
      }
    ),
};