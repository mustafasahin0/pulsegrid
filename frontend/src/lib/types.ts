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
  created_at: string;
}

export interface MeResponse {
  user: User;
  organization: Organization;
  role: "owner" | "admin" | "member";
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
}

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
  is_active: boolean;
  last_status: string | null;
  last_latency_ms: number | null;
  last_checked_at: string | null;
  created_at: string;
}

export interface CheckResult {
  id: number;
  monitor_id: number;
  status: string;
  latency_ms: number | null;
  status_code: number | null;
  error_message: string | null;
  checked_at: string;
}

export interface MonitorStats {
  monitor_id: number;
  window_hours: number;
  total_checks: number;
  up_checks: number;
  down_checks: number;
  uptime_percent: number;
  avg_latency_ms: number | null;
  last_status: string | null;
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
  monitor_id: number;
  title: string;
  severity: IncidentSeverity;
  status: IncidentStatus;
  started_at: string;
  resolved_at: string | null;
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

export interface WebhookEndpoint {
  id: number;
  org_id: number;
  url: string;
  secret_hint: string;
  is_active: boolean;
  created_at: string;
}

export interface WebhookTestResult {
  delivered: boolean;
  status_code: number | null;
  error: string | null;
}

export interface StatusMonitor {
  id: number;
  name: string;
  is_active: boolean;
  last_status: string | null;
  last_checked_at: string | null;
  uptime_percent_24h: number | null;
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
  monitor_id: number;
  monitor_name: string;
  title: string;
  severity: string;
  status: string;
  started_at: string;
  resolved_at: string | null;
  updates: StatusIncidentUpdate[];
}

export interface StatusPage {
  org_name: string;
  org_slug: string;
  generated_at: string;
  monitors: StatusMonitor[];
  recent_checks: StatusCheck[];
  open_incidents: StatusIncident[];
  recently_resolved_incidents: StatusIncident[];
}