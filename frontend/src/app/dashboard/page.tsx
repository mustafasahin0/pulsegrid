"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import {
  Activity,
  AlertTriangle,
  CheckCheck,
  ChevronDown,
  Download,
  Gauge,
  Loader2,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Tag,
  Timer,
  TimerReset,
  Trash2,
  X,
} from "lucide-react";

import { StatusBadge } from "@/components/badges";
import { BrowserStepsEditor } from "@/components/browser-steps-editor";
import { KpiCard } from "@/components/kpi-card";
import { MonitorDetail } from "@/components/monitor-detail";
import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { useOrgEvents, type OrgEvent } from "@/hooks/useOrgEvents";
import { api, errorMessage } from "@/lib/api";
import { CopilotCommandBar } from "@/components/copilot-command-bar";
import { AgentHome } from "@/components/agent-home";
import { validateBrowserSteps } from "@/lib/browser-steps";
import { parseIso } from "@/lib/time";
import type {
  BrowserStep,
  DashboardStats,
  DnsRecordType,
  EscalationPolicy,
  MaintenanceWindow,
  MeResponse,
  Monitor,
  MonitorGroup,
  MonitorStats,
  ProbeAgent,
} from "@/lib/types";
import { DNS_RECORD_TYPES, REGIONS } from "@/lib/types";

function fmtDateTime(iso: string | null): string {
  if (!iso) return "never";
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** MTTA/MTTR formatting: 45s / 3m 20s / 1.5h / — when no data yet. */
function fmtSeconds(seconds: number | null): string {
  if (seconds === null) return "—";
  if (seconds < 60) return `${Math.round(seconds)}s`;
  if (seconds < 3600) {
    const m = Math.floor(seconds / 60);
    const s = Math.round(seconds % 60);
    return s > 0 ? `${m}m ${s}s` : `${m}m`;
  }
  return `${(seconds / 3600).toFixed(1)}h`;
}

const EMPTY_FORM = {
  name: "",
  url: "",
  method: "GET",
  interval_seconds: "60",
  timeout_ms: "10000",
  expected_status: "200",
  keyword: "",
  monitor_type: "http" as "http" | "tcp" | "dns" | "grpc" | "udp" | "browser",
  // V18: browser steps (first step must be a goto).
  browser_steps: [
    { name: "Load page", action: "goto" as const, url: "", timeout_ms: 10000 },
  ] as BrowserStep[],
  // V15.1: DNS record query (shown only for DNS monitors).
  dns_record_type: "A" as DnsRecordType,
  dns_expected_value: "",
  // V17: gRPC method + TLS, and UDP payload + expected reply substring.
  grpc_method: "",
  grpc_use_tls: false,
  udp_payload: "",
  udp_expected_response: "",
  ssl_warn_days: "14",
  // Advanced request & assertions (V3.1)
  request_headers_json: "",
  request_body: "",
  json_path_assertion: "",
  degraded_threshold_ms: "",
  // V4.2: on-call escalation policy ("" = none).
  escalation_policy: "",
  // V16.2: probe agent assignment ("" = PulseGrid cloud).
  probe_agent: "",
  // V4.3: multi-region probes & failure confirmation.
  regions: ["us-east"] as string[],
  failure_threshold: "1",
  // V6.2: group (" " = none) & comma-separated tags.
  group: "",
  tags: "",
};

/** SSL days-remaining pill colors: emerald >14d, amber <=14d, rose <=3d. */
function sslPillCls(days: number): string {
  if (days <= 3) return "border-rose-500/40 bg-rose-500/10 text-rose-400";
  if (days <= 14) return "border-amber-500/40 bg-amber-500/10 text-amber-400";
  return "border-emerald-500/40 bg-emerald-500/10 text-emerald-400";
}

function LegacyHome() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [stats, setStats] = useState<Record<number, MonitorStats>>({});
  const [openIncidents, setOpenIncidents] = useState(0);
  const [orgStats, setOrgStats] = useState<DashboardStats | null>(null);
  const [windows, setWindows] = useState<MaintenanceWindow[]>([]);
  const [policies, setPolicies] = useState<EscalationPolicy[]>([]);
  const [groups, setGroups] = useState<MonitorGroup[]>([]);
  // V16.2: probe agents offered in the assignment selector.
  const [probeAgents, setProbeAgents] = useState<ProbeAgent[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // M7 R0/R1: manual monitor writes are deprecated behind the
  // effective ai_first_ui flag (fail open on settings fetch failure).
  const [deprecated, setDeprecated] = useState(false);

  // V6.2: group/tag filters, bulk selection & bulk action state.
  const [filterGroup, setFilterGroup] = useState<number | null>(null);
  const [filterTag, setFilterTag] = useState("");
  const [selected, setSelected] = useState<Set<number>>(new Set());
  const [bulkTag, setBulkTag] = useState("");
  const [bulkBusy, setBulkBusy] = useState(false);

  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [checkingId, setCheckingId] = useState<number | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formBusy, setFormBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  // SLA report export dropdown (V3.4)
  const [showExport, setShowExport] = useState(false);
  const [exporting, setExporting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    // M7 R0/R1: resolve the deprecation flag before loading rows so
    // the write controls never flash before the notice appears.
    try {
      setDeprecated(isAiFirstUiEnabled(await api.getAiSettings()));
    } catch {
      // Settings fetch failure fails open: keep the legacy controls.
      setDeprecated(false);
    }
    try {
      const [
        meResp,
        monitorList,
        incidents,
        statsResp,
        windowList,
        policyList,
        groupList,
        probeAgentList,
      ] = await Promise.all([
        api.me(),
        api.listMonitors(),
        api.listIncidents(),
        api.dashboardStats(),
        api.listMaintenanceWindows(),
        api.listEscalationPolicies(),
        api.listMonitorGroups(),
        // Best-effort: the assignment selector is optional in the form.
        api.listProbeAgents().catch(() => [] as ProbeAgent[]),
      ]);
      setMe(meResp);
      setMonitors(monitorList);
      setOrgStats(statsResp);
      setWindows(windowList);
      setPolicies(policyList);
      setGroups(groupList);
      setProbeAgents(probeAgentList);
      setOpenIncidents(
        incidents.filter((i) => i.status !== "resolved").length
      );
      const entries = await Promise.all(
        monitorList.map(
          async (m) =>
            [m.id, await api.monitorStats(m.id)] as const
        )
      );
      setStats(Object.fromEntries(entries) as Record<number, MonitorStats>);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function refreshMonitorStats(monitorId: number) {
    try {
      const s = await api.monitorStats(monitorId);
      setStats((prev) => ({ ...prev, [monitorId]: s }));
      const m = await api.listMonitors();
      setMonitors(m);
    } catch {
      // non-fatal: keep stale stats
    }
  }

  // Realtime updates: patch monitor rows in place as checks complete and
  // track the open-incident counter as incidents open/resolve.
  const handleEvent = useCallback((event: OrgEvent) => {
    if (event.event === "check.completed") {
      const { monitor, status, latency_ms, timestamp } = event;
      setMonitors((prev) =>
        prev.map((m) =>
          m.id === monitor.id
            ? {
                ...m,
                last_status: status,
                last_latency_ms: latency_ms,
                last_checked_at: timestamp,
              }
            : m
        )
      );
      // Keep 24h stats fresh without a full reload.
      void api
        .monitorStats(monitor.id)
        .then((s) => setStats((prev) => ({ ...prev, [monitor.id]: s })))
        .catch(() => {
          // non-fatal: stats refresh on next load
        });
    } else if (event.event === "incident.opened") {
      setOpenIncidents((n) => n + 1);
    } else if (event.event === "incident.resolved") {
      setOpenIncidents((n) => Math.max(0, n - 1));
    }
  }, []);

  useOrgEvents({ onEvent: handleEvent });

  async function checkNow(monitor: Monitor) {
    setCheckingId(monitor.id);
    try {
      await api.checkNow(monitor.id);
      await refreshMonitorStats(monitor.id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCheckingId(null);
    }
  }

  async function deleteMonitor(monitor: Monitor) {
    if (!window.confirm(`Delete monitor "${monitor.name}"?`)) return;
    try {
      await api.deleteMonitor(monitor.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  // V6.2: run one bulk action over the whole selection, then reload.
  async function runBulk(
    action: "pause" | "resume" | "assign_group" | "add_tag" | "delete",
    extra?: { group_id?: number | null; tags?: string[] }
  ) {
    if (selected.size === 0) return;
    if (
      action === "delete" &&
      !window.confirm(
        `Delete ${selected.size} monitor(s)? This cannot be undone.`
      )
    ) {
      return;
    }
    setBulkBusy(true);
    setError(null);
    try {
      await api.bulkMonitors({
        action,
        monitor_ids: [...selected],
        ...(extra ?? {}),
      });
      setSelected(new Set());
      setBulkTag("");
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBulkBusy(false);
    }
  }

  function toggleSelected(id: number) {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
      }
      return next;
    });
  }

  /** Parse a comma-separated tag string; blanks are dropped. */
  function parseTags(raw: string): string[] {
    return raw
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
  }

  async function submitMonitor(e: React.FormEvent) {
    e.preventDefault();
    setFormBusy(true);
    setFormError(null);
    try {
      const isDns = form.monitor_type === "dns";
      const isHttp = form.monitor_type === "http";
      const isGrpc = form.monitor_type === "grpc";
      const isUdp = form.monitor_type === "udp";
      const isBrowser = form.monitor_type === "browser";
      if (isBrowser) {
        if (Number(form.interval_seconds) < 60) {
          throw new Error("Browser monitors require an interval of at least 60 seconds.");
        }
        const problems = validateBrowserSteps(
          form.browser_steps,
          Number(form.timeout_ms) || 10000,
        );
        if (problems.length > 0) {
          throw new Error(problems.join(" "));
        }
      }
      const headersRaw = form.request_headers_json.trim();
      if (headersRaw) {
        try {
          const parsed = JSON.parse(headersRaw);
          if (
            typeof parsed !== "object" ||
            parsed === null ||
            Array.isArray(parsed)
          ) {
            throw new Error();
          }
        } catch {
          throw new Error(
            "Custom headers must be a JSON object, e.g. {\"X-API-Key\": \"secret\"}"
          );
        }
      }
      const threshold = Number(form.failure_threshold);
      if (form.regions.length === 0) {
        throw new Error("Select at least one probe region.");
      }
      if (!Number.isInteger(threshold) || threshold < 1) {
        throw new Error(
          "Failure threshold must be a whole number of 1 or more."
        );
      }
      await api.createMonitor({
        name: form.name,
        url: form.url,
        monitor_type: form.monitor_type,
        interval_seconds: Number(form.interval_seconds),
        timeout_ms: Number(form.timeout_ms),
        // DNS-only knobs — omitted for HTTP/TCP targets (the API
        // clears DNS fields on non-DNS monitors anyway).
        ...(isDns
          ? {
              dns_record_type: form.dns_record_type,
              dns_expected_value: form.dns_expected_value.trim() || null,
            }
          : {}),
        // V17: gRPC method + TLS — omitted for other types.
        ...(isGrpc
          ? {
              grpc_method: form.grpc_method.trim(),
              grpc_use_tls: form.grpc_use_tls,
            }
          : {}),
        // V17: UDP payload + expected reply substring — omitted otherwise.
        ...(isUdp
          ? {
              udp_payload: form.udp_payload || null,
              udp_expected_response:
                form.udp_expected_response.trim() || null,
            }
          : {}),
        // V18: browser steps — omitted for other types.
        ...(isBrowser ? { browser_steps: form.browser_steps } : {}),
        // HTTP-only knobs — omitted for TCP/DNS targets.
        ...(isHttp
          ? {
              method: form.method,
              expected_status: Number(form.expected_status),
              keyword: form.keyword || null,
              ssl_expiry_warn_days:
                form.ssl_warn_days.trim() === ""
                  ? null
                  : Number(form.ssl_warn_days),
              request_headers_json: headersRaw || null,
              request_body: form.request_body || null,
              json_path_assertion: form.json_path_assertion.trim() || null,
              degraded_threshold_ms:
                form.degraded_threshold_ms.trim() === ""
                  ? null
                  : Number(form.degraded_threshold_ms),
            }
          : {}),
        escalation_policy_id:
          form.escalation_policy === "" ? null : Number(form.escalation_policy),
        // V16.2: DNS/gRPC/UDP/browser monitors always run on PulseGrid cloud.
        probe_agent_id:
          isDns || isGrpc || isUdp || isBrowser || form.probe_agent === ""
            ? null
            : Number(form.probe_agent),
        // V18: browser checks run in a single region.
        regions: isBrowser ? ["us-east"] : form.regions,
        failure_threshold: threshold,
        group_id: form.group === "" ? null : Number(form.group),
        tags: parseTags(form.tags),
      });
      setShowAdd(false);
      setShowAdvanced(false);
      setForm(EMPTY_FORM);
      await load();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setFormBusy(false);
    }
  }

  const withStats = monitors.filter((m) => stats[m.id]);
  const overallUptime =
    withStats.length > 0
      ? (
          withStats.reduce((acc, m) => acc + stats[m.id].uptime_percent, 0) /
          withStats.length
        ).toFixed(2)
      : null;
  const activeMonitors = monitors.filter((m) => m.is_active).length;
  const degradedCount = monitors.filter(
    (m) => m.last_status === "degraded"
  ).length;
  const latencies = monitors
    .map((m) => m.last_latency_ms)
    .filter((v): v is number => v !== null);
  const avgLatency =
    latencies.length > 0
      ? Math.round(latencies.reduce((a, b) => a + b, 0) / latencies.length)
      : null;

  // V3.2: maintenance windows active right now (per-monitor or org-wide).
  const nowMs = Date.now();
  const activeWindows = windows.filter(
    (w) =>
      parseIso(w.starts_at).getTime() <= nowMs && nowMs <= parseIso(w.ends_at).getTime()
  );
  const inMaintenance = (m: Monitor) =>
    activeWindows.some((w) => w.monitor_id === null || w.monitor_id === m.id);

  // V6.2: client-side group/tag filters over the loaded monitors, plus the
  // group lookup used for row chips.
  const allTags = [...new Set(monitors.flatMap((m) => m.tags))].sort();
  const visible = monitors.filter(
    (m) =>
      (filterGroup === null || m.group_id === filterGroup) &&
      (filterTag === "" || m.tags.includes(filterTag))
  );
  const groupById = (id: number | null) =>
    id === null ? undefined : groups.find((g) => g.id === id);
  const allVisibleSelected =
    visible.length > 0 && visible.every((m) => selected.has(m.id));

  async function exportSla(days: number, format: "csv" | "json") {
    setShowExport(false);
    setExporting(true);
    setError(null);
    try {
      await api.downloadSlaReport(days, format);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setExporting(false);
    }
  }

  const EXPORT_OPTIONS: { label: string; days: number; format: "csv" | "json" }[] = [
    { label: "CSV — last 7 days", days: 7, format: "csv" },
    { label: "CSV — last 30 days", days: 30, format: "csv" },
    { label: "CSV — last 90 days", days: 90, format: "csv" },
    { label: "JSON — last 30 days", days: 30, format: "json" },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Dashboard</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            {me ? `${me.organization.name} · ${me.organization.plan} plan` : "…"}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => void load()}
            className={secondaryBtnCls}
            title="Refresh"
          >
            <RefreshCw className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
          </button>

          {/* SLA report export (V3.4) */}
          <div className="relative">
            <button
              onClick={() => setShowExport((v) => !v)}
              className={secondaryBtnCls}
              title="Export SLA report"
              disabled={exporting}
            >
              {exporting ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Download className="h-4 w-4" />
              )}
              Export
              <ChevronDown className="h-3.5 w-3.5" />
            </button>
            {showExport ? (
              <>
                {/* Click-outside catcher */}
                <div
                  className="fixed inset-0 z-10"
                  onClick={() => setShowExport(false)}
                />
                <div className="absolute right-0 z-20 mt-1 w-48 rounded-lg border border-zinc-800 bg-zinc-900 py-1 shadow-xl">
                  {EXPORT_OPTIONS.map((opt) => (
                    <button
                      key={`${opt.format}-${opt.days}`}
                      onClick={() => void exportSla(opt.days, opt.format)}
                      className="block w-full px-3 py-1.5 text-left text-sm text-zinc-300 transition hover:bg-zinc-800 hover:text-zinc-100"
                    >
                      {opt.label}
                    </button>
                  ))}
                </div>
              </>
            ) : null}
          </div>

          {!deprecated ? (
            <button
              onClick={() => setShowAdd(true)}
              className={primaryBtnCls}
              disabled={
                me !== null && monitors.length >= me.organization.max_monitors
              }
              title={
                me && monitors.length >= me.organization.max_monitors
                  ? "Monitor limit reached — upgrade your plan in Settings"
                  : undefined
              }
            >
              <Plus className="h-4 w-4" />
              Add Monitor
            </button>
          ) : null}
        </div>
      </div>

      <CopilotCommandBar onExecuted={() => void load()} />

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Manual monitor writes are deprecated.</p>
          <p className="mt-2 text-amber-100/80">
            Create, edit, and retire monitors through the copilot
            command bar above or the AI agent triage surface instead
            of the Add Monitor form, bulk actions, or row delete
            controls. Existing monitors remain listed here, and
            check-now, history, stats, and metrics keep working —
            no monitors are deleted by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard/agent-triage"
              className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Open AI agent triage
            </Link>
          </p>
        </div>
      ) : null}

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {/* KPI cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Overall Uptime (24h)"
          value={overallUptime !== null ? `${overallUptime}%` : "—"}
          sub="average across monitors"
          icon={Gauge}
          accent="text-emerald-400"
        />
        <KpiCard
          label="Active Monitors"
          value={`${activeMonitors}/${monitors.length}`}
          sub={
            me
              ? `quota: ${me.organization.max_monitors} (plan: ${me.organization.plan})`
              : undefined
          }
          icon={Activity}
          accent="text-sky-400"
        />
        <KpiCard
          label="Avg Latency"
          value={avgLatency !== null ? `${avgLatency} ms` : "—"}
          sub="last successful check"
          icon={Timer}
          accent="text-amber-400"
        />
        <KpiCard
          label="Open Incidents"
          value={String(openIncidents)}
          sub={openIncidents > 0 ? "needs attention" : "all clear"}
          icon={AlertTriangle}
          accent={openIncidents > 0 ? "text-rose-400" : "text-emerald-400"}
        />
        <KpiCard
          label="MTTA"
          value={fmtSeconds(orgStats?.mtta_seconds ?? null)}
          sub="mean time to acknowledge"
          icon={CheckCheck}
          accent="text-sky-400"
        />
        <KpiCard
          label="MTTR"
          value={fmtSeconds(orgStats?.mttr_seconds ?? null)}
          sub="mean time to resolve"
          icon={TimerReset}
          accent="text-emerald-400"
        />
        <KpiCard
          label="Degraded"
          value={String(degradedCount)}
          sub={
            degradedCount > 0
              ? "slow responses over threshold"
              : "latency within thresholds"
          }
          icon={AlertTriangle}
          accent={degradedCount > 0 ? "text-amber-400" : "text-emerald-400"}
        />
      </div>

      {/* Monitors */}
      <div className="overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800 px-5 py-3.5">
          <div className="flex items-center gap-2.5">
            {visible.length > 0 ? (
              <input
                type="checkbox"
                checked={allVisibleSelected}
                onChange={() =>
                  setSelected((prev) => {
                    const next = new Set(prev);
                    if (allVisibleSelected) {
                      visible.forEach((m) => next.delete(m.id));
                    } else {
                      visible.forEach((m) => next.add(m.id));
                    }
                    return next;
                  })
                }
                className="h-3.5 w-3.5 accent-emerald-500"
                title="Select all visible monitors"
              />
            ) : null}
            <h2 className="text-sm font-semibold">Monitors</h2>
          </div>
          <div className="flex items-center gap-2">
            {/* V6.2: group & tag filters (client-side over the loaded list) */}
            <select
              value={filterGroup === null ? "" : String(filterGroup)}
              onChange={(e) =>
                setFilterGroup(
                  e.target.value === "" ? null : Number(e.target.value)
                )
              }
              className="rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-300 outline-none focus:border-emerald-500/60"
              title="Filter by group"
            >
              <option value="">All groups</option>
              {groups.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name}
                </option>
              ))}
            </select>
            <select
              value={filterTag}
              onChange={(e) => setFilterTag(e.target.value)}
              className="rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-300 outline-none focus:border-emerald-500/60"
              title="Filter by tag"
            >
              <option value="">All tags</option>
              {allTags.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <span className="text-xs text-zinc-500">
              {filterGroup === null && filterTag === ""
                ? `${monitors.length} total`
                : `${visible.length} of ${monitors.length}`}
            </span>
          </div>
        </div>

        {/* V6.2: bulk action toolbar — visible while monitors are selected.
            Hidden while deprecated: session bulk writes return 410. */}
        {!deprecated && selected.size > 0 ? (
          <div className="flex flex-wrap items-center gap-2 border-b border-zinc-800 bg-zinc-950/60 px-5 py-2.5">
            <span className="text-xs font-medium text-zinc-300">
              {selected.size} selected
            </span>
            <button
              onClick={() => void runBulk("pause")}
              disabled={bulkBusy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
            >
              <Pause className="h-3 w-3" /> Pause
            </button>
            <button
              onClick={() => void runBulk("resume")}
              disabled={bulkBusy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
            >
              <Play className="h-3 w-3" /> Resume
            </button>
            <select
              value=""
              disabled={bulkBusy || groups.length === 0}
              onChange={(e) => {
                if (e.target.value === "") return;
                void runBulk("assign_group", {
                  group_id:
                    e.target.value === "__none__" ? null : Number(e.target.value),
                });
              }}
              className="rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-300 outline-none focus:border-emerald-500/60 disabled:opacity-50"
              title="Assign the selection to a group (or ungroup)"
            >
              <option value="">Assign group…</option>
              {groups.map((g) => (
                <option key={g.id} value={g.id}>
                  {g.name}
                </option>
              ))}
              <option value="__none__">Ungroup</option>
            </select>
            <input
              value={bulkTag}
              onChange={(e) => setBulkTag(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "Enter") {
                  e.preventDefault();
                  const tags = parseTags(bulkTag);
                  if (tags.length > 0) void runBulk("add_tag", { tags });
                }
              }}
              placeholder="Tag name…"
              className="w-28 rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-1 text-xs text-zinc-300 outline-none placeholder-zinc-600 focus:border-emerald-500/60"
            />
            <button
              onClick={() => {
                const tags = parseTags(bulkTag);
                if (tags.length > 0) void runBulk("add_tag", { tags });
              }}
              disabled={bulkBusy || parseTags(bulkTag).length === 0}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
            >
              <Tag className="h-3 w-3" /> Add tag
            </button>
            <button
              onClick={() => void runBulk("delete")}
              disabled={bulkBusy}
              className="inline-flex items-center gap-1.5 rounded-lg border border-rose-500/40 px-2.5 py-1 text-xs text-rose-400 transition hover:bg-rose-500/10 disabled:opacity-50"
            >
              <Trash2 className="h-3 w-3" /> Delete
            </button>
            <button
              onClick={() => setSelected(new Set())}
              className="ml-auto inline-flex items-center gap-1 rounded-lg px-2 py-1 text-xs text-zinc-500 transition hover:text-zinc-200"
              title="Clear selection"
            >
              <X className="h-3 w-3" /> Clear
            </button>
          </div>
        ) : null}

        {loading && monitors.length === 0 ? (
          <div className="flex items-center justify-center gap-2 py-14 text-sm text-zinc-500">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading monitors…
          </div>
        ) : monitors.length === 0 ? (
          <div className="py-14 text-center">
            <p className="text-sm text-zinc-400">No monitors yet.</p>
            <button
              onClick={() => setShowAdd(true)}
              className={`${primaryBtnCls} mt-4`}
            >
              <Plus className="h-4 w-4" /> Add your first monitor
            </button>
          </div>
        ) : visible.length === 0 ? (
          <div className="py-14 text-center">
            <p className="text-sm text-zinc-400">
              No monitors match the current filters.
            </p>
            <button
              onClick={() => {
                setFilterGroup(null);
                setFilterTag("");
              }}
              className={`${secondaryBtnCls} mt-4`}
            >
              Clear filters
            </button>
          </div>
        ) : (
          <ul className="divide-y divide-zinc-800/70">
            {visible.map((m) => {
              const s = stats[m.id];
              const expanded = expandedId === m.id;
              const group = groupById(m.group_id);
              return (
                <li key={m.id}>
                  <div className="flex items-center gap-4 px-5 py-3.5">
                    <input
                      type="checkbox"
                      checked={selected.has(m.id)}
                      onChange={() => toggleSelected(m.id)}
                      className="h-3.5 w-3.5 shrink-0 accent-emerald-500"
                      title="Select monitor"
                    />
                    <button
                      onClick={() => setExpandedId(expanded ? null : m.id)}
                      className="flex min-w-0 flex-1 items-center gap-4 text-left"
                    >
                      <ChevronDown
                        className={`h-4 w-4 shrink-0 text-zinc-600 transition-transform ${
                          expanded ? "rotate-180" : ""
                        }`}
                      />
                      <div className="min-w-0">
                        <p className="truncate text-sm font-medium text-zinc-100">
                          {m.name}
                          {!m.is_active ? (
                            <span className="ml-2 rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] uppercase text-zinc-500">
                              paused
                            </span>
                          ) : null}
                          {inMaintenance(m) ? (
                            <span
                              className="ml-2 rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] uppercase text-amber-400"
                              title="Under an active maintenance window — incidents are suppressed"
                            >
                              maint
                            </span>
                          ) : null}
                          {group ? (
                            <span
                              className="ml-2 inline-flex items-center gap-1 rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-400"
                              title={`Group: ${group.name}`}
                            >
                              <span
                                className="h-1.5 w-1.5 rounded-full"
                                style={{ backgroundColor: group.color }}
                              />
                              {group.name}
                            </span>
                          ) : null}
                        </p>
                        <p className="truncate text-xs text-zinc-500">
                          {m.url}
                          {m.monitor_type === "dns" ? (
                            <span
                              className="ml-1.5 rounded bg-zinc-800/80 px-1.5 py-0.5 text-[10px] text-zinc-400"
                              title={`DNS ${m.dns_record_type} lookup`}
                            >
                              DNS {m.dns_record_type}
                            </span>
                          ) : null}
                          {m.tags.map((t) => (
                            <span
                              key={t}
                              className="ml-1.5 rounded bg-zinc-800/80 px-1.5 py-0.5 text-[10px] text-zinc-400"
                            >
                              #{t}
                            </span>
                          ))}
                        </p>
                      </div>
                    </button>

                    <div className="hidden w-24 text-right text-xs text-zinc-400 sm:block">
                      {s ? `${s.uptime_percent}%` : "—"}
                      <span className="block text-[10px] text-zinc-600">
                        uptime 24h
                      </span>
                    </div>
                    <div className="hidden w-20 text-right text-xs text-zinc-400 sm:block">
                      {m.last_latency_ms !== null
                        ? `${m.last_latency_ms} ms`
                        : "—"}
                      <span className="block text-[10px] text-zinc-600">
                        latency
                      </span>
                    </div>
                    <div className="hidden w-32 text-right text-[11px] text-zinc-500 lg:block">
                      {fmtDateTime(m.last_checked_at)}
                    </div>
                    {m.ssl_expiry_days !== null &&
                    m.url.toLowerCase().startsWith("https://") ? (
                      <span
                        className={`hidden rounded-full border px-2 py-0.5 text-[10px] font-semibold sm:inline-block ${sslPillCls(
                          m.ssl_expiry_days
                        )}`}
                        title={
                          m.ssl_expiry_days < 0
                            ? "SSL certificate expired"
                            : `SSL certificate expires in ${m.ssl_expiry_days} day(s)`
                        }
                      >
                        {m.ssl_expiry_days < 0 ? "expired" : `${m.ssl_expiry_days}d`}
                      </span>
                    ) : null}
                    <StatusBadge status={m.last_status} />

                    <button
                      onClick={() => void checkNow(m)}
                      disabled={checkingId === m.id}
                      className="rounded-lg border border-zinc-700 p-1.5 text-zinc-400 transition hover:border-emerald-500/50 hover:text-emerald-400 disabled:opacity-50"
                      title="Check now"
                    >
                      {checkingId === m.id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <RefreshCw className="h-3.5 w-3.5" />
                      )}
                    </button>
                    {!deprecated ? (
                      <button
                        onClick={() => void deleteMonitor(m)}
                        className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                        title="Delete monitor"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    ) : null}
                  </div>
                  {expanded ? (
                    <MonitorDetail
                      monitor={m}
                      canRestore={me?.role === "owner" || me?.role === "admin"}
                      onRestored={() => void load()}
                      canManageDependencies={
                        me?.role === "owner" || me?.role === "admin"
                      }
                      canManageProbeAgent={
                        me?.role === "owner" || me?.role === "admin"
                      }
                      onProbeAgentChanged={() => void load()}
                    />
                  ) : null}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Add monitor modal (hidden while deprecated) */}
      {showAdd && !deprecated ? (
        <Modal title="Add Monitor" onClose={() => setShowAdd(false)}>
          <form onSubmit={submitMonitor} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="m-name">
                  Name
                </label>
                <input
                  id="m-name"
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="Production website"
                  className={inputCls}
                />
              </div>
              <div>
                <span className={labelCls}>Monitor type</span>
                <div className="flex gap-2">
                  {(["http", "tcp", "dns", "grpc", "udp", "browser"] as const).map((t) => (
                    <button
                      key={t}
                      type="button"
                      onClick={() => setForm({ ...form, monitor_type: t })}
                      className={`rounded-lg border px-3 py-1.5 text-xs font-medium uppercase transition ${
                        form.monitor_type === t
                          ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-400"
                          : "border-zinc-700 text-zinc-400 hover:border-zinc-600 hover:text-zinc-200"
                      }`}
                    >
                      {t}
                    </button>
                  ))}
                </div>
              </div>
            </div>
            <div>
              <label className={labelCls} htmlFor="m-url">
                {form.monitor_type === "tcp" ||
                form.monitor_type === "grpc" ||
                form.monitor_type === "udp"
                  ? "Target (host:port)"
                  : form.monitor_type === "dns"
                    ? "Hostname"
                    : form.monitor_type === "browser"
                      ? "Start URL"
                      : "URL"}
              </label>
              <input
                id="m-url"
                required
                type={form.monitor_type === "http" || form.monitor_type === "browser" ? "url" : "text"}
                value={form.url}
                onChange={(e) => setForm({ ...form, url: e.target.value })}
                placeholder={
                  form.monitor_type === "tcp"
                    ? "db.example.com:5432"
                    : form.monitor_type === "grpc"
                      ? "grpc.example.com:443"
                      : form.monitor_type === "udp"
                        ? "dns.example.com:53"
                        : form.monitor_type === "dns"
                          ? "example.com"
                          : "https://example.com/health"
                }
                className={inputCls}
              />
            </div>
            {form.monitor_type === "dns" ? (
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className={labelCls} htmlFor="m-dns-type">
                    Record type
                  </label>
                  <select
                    id="m-dns-type"
                    value={form.dns_record_type}
                    onChange={(e) =>
                      setForm({
                        ...form,
                        dns_record_type: e.target.value as DnsRecordType,
                      })
                    }
                    className={inputCls}
                  >
                    {DNS_RECORD_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className={labelCls} htmlFor="m-dns-expected">
                    Expected value (optional)
                  </label>
                  <input
                    id="m-dns-expected"
                    value={form.dns_expected_value}
                    onChange={(e) =>
                      setForm({ ...form, dns_expected_value: e.target.value })
                    }
                    placeholder="Substring any answer must contain"
                    title="Case-insensitive substring matched against every answer. Empty means any non-empty answer is up."
                    className={inputCls}
                  />
                </div>
              </div>
            ) : null}
            {form.monitor_type === "grpc" ? (
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className={labelCls} htmlFor="m-grpc-method">
                    gRPC method
                  </label>
                  <input
                    id="m-grpc-method"
                    required
                    value={form.grpc_method}
                    onChange={(e) =>
                      setForm({ ...form, grpc_method: e.target.value })
                    }
                    placeholder="health.v1.Health/Check"
                    title="Service/Method path, called with an empty unary request."
                    className={inputCls}
                  />
                </div>
                <label className="flex items-center gap-2 text-sm text-zinc-300">
                  <input
                    type="checkbox"
                    checked={form.grpc_use_tls}
                    onChange={(e) =>
                      setForm({ ...form, grpc_use_tls: e.target.checked })
                    }
                    className="h-4 w-4"
                  />
                  Use TLS (encrypted channel)
                </label>
              </div>
            ) : null}
            {form.monitor_type === "udp" ? (
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className={labelCls} htmlFor="m-udp-payload">
                    Payload (optional)
                  </label>
                  <input
                    id="m-udp-payload"
                    value={form.udp_payload}
                    onChange={(e) =>
                      setForm({ ...form, udp_payload: e.target.value })
                    }
                    placeholder="ping"
                    title="Datagram bytes sent verbatim (UTF-8). Empty sends an empty datagram."
                    className={inputCls}
                  />
                </div>
                <div>
                  <label className={labelCls} htmlFor="m-udp-expected">
                    Expected reply (optional)
                  </label>
                  <input
                    id="m-udp-expected"
                    value={form.udp_expected_response}
                    onChange={(e) =>
                      setForm({ ...form, udp_expected_response: e.target.value })
                    }
                    placeholder="Substring the reply must contain"
                    title="Empty means any reply datagram counts as up."
                    className={inputCls}
                  />
                </div>
              </div>
            ) : null}
            {form.monitor_type === "udp" ? (
              <p className="text-xs text-zinc-500">
                The check sends one datagram and expects a reply within the
                timeout; no reply = down.
              </p>
            ) : null}
            {form.monitor_type === "browser" ? (
              <BrowserStepsEditor
                steps={form.browser_steps}
                timeoutMs={Number(form.timeout_ms) || 10000}
                onChange={(steps) => setForm({ ...form, browser_steps: steps })}
              />
            ) : null}
            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label className={labelCls} htmlFor="m-interval">
                  Interval (s)
                </label>
                <input
                  id="m-interval"
                  type="number"
                  min={30}
                  max={86400}
                  value={form.interval_seconds}
                  onChange={(e) =>
                    setForm({ ...form, interval_seconds: e.target.value })
                  }
                  title={
                    form.monitor_type === "browser"
                      ? "Browser monitors require an interval of at least 60 seconds."
                      : undefined
                  }
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="m-timeout">
                  Timeout (ms)
                </label>
                <input
                  id="m-timeout"
                  type="number"
                  min={100}
                  max={60000}
                  value={form.timeout_ms}
                  onChange={(e) =>
                    setForm({ ...form, timeout_ms: e.target.value })
                  }
                  className={inputCls}
                />
              </div>
              {form.monitor_type === "http" ? (
                <div>
                  <label className={labelCls} htmlFor="m-status">
                    Expected HTTP
                  </label>
                  <input
                    id="m-status"
                    type="number"
                    min={100}
                    max={599}
                    value={form.expected_status}
                    onChange={(e) =>
                      setForm({ ...form, expected_status: e.target.value })
                    }
                    className={inputCls}
                  />
                </div>
              ) : null}
            </div>
            {form.monitor_type === "http" ? (
              <div className="grid gap-4 sm:grid-cols-2">
                <div>
                  <label className={labelCls} htmlFor="m-method">
                    Method
                  </label>
                  <select
                    id="m-method"
                    value={form.method}
                    onChange={(e) => setForm({ ...form, method: e.target.value })}
                    className={inputCls}
                  >
                    {["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"].map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                </div>
                <div>
                  <label className={labelCls} htmlFor="m-ssl-days">
                    SSL warning threshold (days)
                  </label>
                  <input
                    id="m-ssl-days"
                    type="number"
                    min={0}
                    max={365}
                    value={form.ssl_warn_days}
                    onChange={(e) =>
                      setForm({ ...form, ssl_warn_days: e.target.value })
                    }
                    className={inputCls}
                    title="Open a minor incident when the TLS certificate has fewer days left than this. Empty disables the warning."
                  />
                </div>
              </div>
            ) : null}
            {form.monitor_type === "http" ? (
              <div>
                <label className={labelCls} htmlFor="m-keyword">
                  Keyword in body (optional)
                </label>
                <input
                  id="m-keyword"
                  value={form.keyword}
                  onChange={(e) => setForm({ ...form, keyword: e.target.value })}
                  placeholder="ok"
                  className={inputCls}
                />
              </div>
            ) : null}
            <div>
              <span className={labelCls}>Probe regions</span>
              <div className="mt-1 flex flex-wrap gap-2">
                {REGIONS.map((region) => {
                  const checked = form.regions.includes(region);
                  return (
                    <label
                      key={region}
                      className={`flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-xs transition ${
                        checked
                          ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-300"
                          : "border-zinc-800 bg-zinc-900 text-zinc-400 hover:text-zinc-200"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={form.monitor_type === "browser" ? region === "us-east" : checked}
                        disabled={form.monitor_type === "browser"}
                        onChange={() =>
                          setForm({
                            ...form,
                            regions: checked
                              ? form.regions.filter((r) => r !== region)
                              : [...form.regions, region],
                          })
                        }
                        className="h-3.5 w-3.5 accent-emerald-500 disabled:cursor-not-allowed disabled:opacity-50"
                      />
                      {region}
                    </label>
                  );
                })}
              </div>
              <p className="mt-1.5 text-[11px] text-zinc-600">
                {form.monitor_type === "browser"
                  ? "Browser checks run in a single region (us-east)."
                  : "Each check runs from every selected region; the worst result wins for the cycle."}
              </p>
            </div>
            <div>
              <label className={labelCls} htmlFor="m-failure-threshold">
                Failure threshold (consecutive checks)
              </label>
              <input
                id="m-failure-threshold"
                type="number"
                min={1}
                max={100}
                value={form.failure_threshold}
                onChange={(e) =>
                  setForm({ ...form, failure_threshold: e.target.value })
                }
                className={inputCls}
                title="Number of consecutive failed checks required before an incident opens. 1 = open immediately."
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="m-escalation">
                Escalation policy (optional)
              </label>
              <select
                id="m-escalation"
                value={form.escalation_policy}
                onChange={(e) =>
                  setForm({ ...form, escalation_policy: e.target.value })
                }
                className={inputCls}
                title="While incidents on this monitor stay open and unacknowledged, the worker notifies the policy's alert channels step by step."
              >
                <option value="">None</option>
                {policies.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </div>
            {/* V16.2: probe agent assignment (http/tcp only) */}
            <div>
              <label className={labelCls} htmlFor="m-probe-agent">
                Probe agent (optional)
              </label>
              <select
                id="m-probe-agent"
                value={form.probe_agent}
                disabled={form.monitor_type === "dns"}
                onChange={(e) =>
                  setForm({ ...form, probe_agent: e.target.value })
                }
                className={`${inputCls} disabled:cursor-not-allowed disabled:opacity-50`}
                title="Run this monitor's checks on a self-hosted probe agent instead of PulseGrid cloud. Assigned monitors go stale while their agent is offline."
              >
                <option value="">PulseGrid cloud</option>
                {probeAgents.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name}
                    {a.is_active ? "" : " (disabled)"}
                  </option>
                ))}
              </select>
              {form.monitor_type === "dns" ? (
                <p className="mt-1 text-[11px] text-zinc-600">
                  DNS monitors always run on PulseGrid cloud — only
                  http/tcp monitors can be assigned to a probe agent.
                </p>
              ) : probeAgents.length === 0 ? (
                <p className="mt-1 text-[11px] text-zinc-600">
                  No probe agents yet — create one under Probe Agents to
                  run checks from your own machines.
                </p>
              ) : null}
            </div>
            {/* V6.2: group & tags */}
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="m-group">
                  Group (optional)
                </label>
                <select
                  id="m-group"
                  value={form.group}
                  onChange={(e) => setForm({ ...form, group: e.target.value })}
                  className={inputCls}
                >
                  <option value="">None</option>
                  {groups.map((g) => (
                    <option key={g.id} value={g.id}>
                      {g.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelCls} htmlFor="m-tags">
                  Tags (comma-separated)
                </label>
                <input
                  id="m-tags"
                  value={form.tags}
                  onChange={(e) => setForm({ ...form, tags: e.target.value })}
                  placeholder="prod, eu"
                  className={inputCls}
                />
              </div>
            </div>
            {form.monitor_type === "http" ? (
              <div className="rounded-lg border border-zinc-800">
                <button
                  type="button"
                  onClick={() => setShowAdvanced((v) => !v)}
                  className="flex w-full items-center justify-between px-4 py-2.5 text-left text-xs font-medium text-zinc-400 transition hover:text-zinc-200"
                >
                  Advanced request &amp; assertions
                  <ChevronDown
                    className={`h-4 w-4 transition-transform ${
                      showAdvanced ? "rotate-180" : ""
                    }`}
                  />
                </button>
                {showAdvanced ? (
                  <div className="space-y-4 border-t border-zinc-800 px-4 py-4">
                    <div>
                      <label
                        className={labelCls}
                        htmlFor="m-headers"
                        title="Custom request headers as a JSON object. Authorization and X-API-Key values are never logged."
                      >
                        Custom headers (JSON)
                      </label>
                      <textarea
                        id="m-headers"
                        rows={3}
                        value={form.request_headers_json}
                        onChange={(e) =>
                          setForm({
                            ...form,
                            request_headers_json: e.target.value,
                          })
                        }
                        placeholder={'{"X-API-Key": "secret", "Accept": "application/json"}'}
                        className={`${inputCls} font-mono text-xs`}
                      />
                    </div>
                    <div>
                      <label className={labelCls} htmlFor="m-body">
                        Request body (optional)
                      </label>
                      <textarea
                        id="m-body"
                        rows={3}
                        value={form.request_body}
                        onChange={(e) =>
                          setForm({ ...form, request_body: e.target.value })
                        }
                        placeholder='{"query": "health"}'
                        className={`${inputCls} font-mono text-xs`}
                      />
                    </div>
                    <div className="grid gap-4 sm:grid-cols-2">
                      <div>
                        <label
                          className={labelCls}
                          htmlFor="m-assertion"
                          title="Dot-notation assertion evaluated on JSON responses, e.g. status=ok or data.healthy=true"
                        >
                          JSON assertion (optional)
                        </label>
                        <input
                          id="m-assertion"
                          value={form.json_path_assertion}
                          onChange={(e) =>
                            setForm({
                              ...form,
                              json_path_assertion: e.target.value,
                            })
                          }
                          placeholder="data.healthy=true"
                          className={`${inputCls} font-mono text-xs`}
                        />
                      </div>
                      <div>
                        <label
                          className={labelCls}
                          htmlFor="m-degraded"
                          title="Checks slower than this are marked degraded (amber) instead of up. Empty disables the threshold."
                        >
                          Degraded latency threshold (ms)
                        </label>
                        <input
                          id="m-degraded"
                          type="number"
                          min={1}
                          max={300000}
                          value={form.degraded_threshold_ms}
                          onChange={(e) =>
                            setForm({
                              ...form,
                              degraded_threshold_ms: e.target.value,
                            })
                          }
                          placeholder="1500"
                          className={inputCls}
                        />
                      </div>
                    </div>
                  </div>
                ) : null}
              </div>
            ) : null}
            {formError ? (
              <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
                {formError}
              </p>
            ) : null}
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => {
                  setShowAdd(false);
                  setShowAdvanced(false);
                }}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={formBusy} className={primaryBtnCls}>
                {formBusy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Create monitor
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}
/** Gate: render the autonomous agent home only when both the global
 *  operator flag and the per-org toggle are on. Fail open to the legacy
 *  home while loading or when the settings fetch fails. */
export default function DashboardPage() {
  const [agentHome, setAgentHome] = useState(false);

  useEffect(() => {
    let cancelled = false;
    void api
      .getAiSettings()
      .then((settings) => {
        if (!cancelled) {
          setAgentHome(Boolean(settings.ai_first_ui_global && settings.ai_first_ui));
        }
      })
      .catch(() => {
        if (!cancelled) setAgentHome(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  if (agentHome) return <AgentHome />;
  return <LegacyHome />;
}
