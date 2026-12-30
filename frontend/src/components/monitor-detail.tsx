"use client";

import { useEffect, useState, type ReactNode } from "react";
import { Loader2, Plus, RotateCcw, Trash2 } from "lucide-react";

import { BrowserRunsPanel } from "@/components/browser-runs-panel";
import { LatencyChart, type LatencyPoint } from "@/components/latency-chart";
import { StatusBadge } from "@/components/badges";
import { api, errorMessage } from "@/lib/api";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import {
  monitorExpectedLabel,
  monitorTargetLabel,
} from "@/lib/monitor-labels";
import type {
  CheckResult,
  Monitor,
  MonitorDependencyEdge,
  MonitorDependencyList,
  MonitorDependencySuggestion,
  MonitorMetrics,
  MonitorRevision,
  ProbeAgent,
  RevisionDiff,
} from "@/lib/types";

function fmtMs(value: number | null): string {
  return value !== null ? `${value} ms` : "—";
}

function fmtTime(iso: string): string {
  return new Date(iso).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });
}

function fmtDateTime(iso: string): string {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Snapshot/diff values are arbitrary JSON — render them readably. */
function fmtValue(value: unknown): string {
  if (value === null || value === undefined) return "—";
  if (typeof value === "boolean") return value ? "yes" : "no";
  if (Array.isArray(value)) {
    return value.length > 0 ? value.map((v) => String(v)).join(", ") : "—";
  }
  return String(value);
}

function TabButton({
  active,
  onClick,
  children,
}: {
  active: boolean;
  onClick: () => void;
  children: ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`-mb-px border-b-2 px-3 py-2 text-xs font-medium transition ${
        active
          ? "border-sky-500 text-zinc-100"
          : "border-transparent text-zinc-500 hover:text-zinc-300"
      }`}
    >
      {children}
    </button>
  );
}

export function MonitorDetail({
  monitor,
  canRestore = false,
  onRestored,
  canManageDependencies = false,
  canManageProbeAgent = false,
  onProbeAgentChanged,
}: {
  monitor: Monitor;
  /** V11.1: owners/admins may restore a revision (the server enforces this too). */
  canRestore?: boolean;
  /** V11.1: called with the updated monitor after a successful restore. */
  onRestored?: (monitor: Monitor) => void;
  /** V12.2: owners/admins may add/remove dependency edges (the server enforces this too). */
  canManageDependencies?: boolean;
  /** V16.2: owners/admins may (re)assign the monitor to a probe agent. */
  canManageProbeAgent?: boolean;
  /** V16.2: called after an assignment change so the parent can reload. */
  onProbeAgentChanged?: (monitor: Monitor) => void;
}) {
  const [history, setHistory] = useState<CheckResult[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  // V4.3: p50/p95/p99 latency metrics (best-effort — never blanks the view).
  const [metrics, setMetrics] = useState<MonitorMetrics | null>(null);
  // V11.1: "checks" = the original detail view, "history" = config revisions.
  // V12.2: "dependencies" = upstream/downstream dependency edges.
  const [tab, setTab] = useState<
    "checks" | "history" | "dependencies" | "browser-runs"
  >("checks");

  useEffect(() => {
    let cancelled = false;
    api
      .monitorHistory(monitor.id, 100)
      .then((rows) => {
        if (!cancelled) setHistory(rows);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [monitor.id]);

  useEffect(() => {
    let cancelled = false;
    api
      .monitorMetrics(monitor.id)
      .then((m) => {
        if (!cancelled) setMetrics(m);
      })
      .catch(() => {
        // Metrics are supplementary — ignore failures.
      });
    return () => {
      cancelled = true;
    };
  }, [monitor.id]);

  if (error) {
    return <p className="px-5 py-4 text-sm text-rose-400">{error}</p>;
  }
  if (!history) {
    return (
      <div className="flex items-center gap-2 px-5 py-6 text-sm text-zinc-500">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading check history…
      </div>
    );
  }

  const chronological = [...history].reverse();
  const points: LatencyPoint[] = chronological.map((r) => ({
    time: fmtTime(r.checked_at),
    latency: r.latency_ms,
  }));

  return (
    <div className="space-y-5 border-t border-zinc-800 bg-zinc-950/60 px-5 py-5">
      <div className="flex items-center gap-1 border-b border-zinc-800">
        <TabButton active={tab === "checks"} onClick={() => setTab("checks")}>
          Checks
        </TabButton>
        <TabButton
          active={tab === "history"}
          onClick={() => setTab("history")}
        >
          History
        </TabButton>
        <TabButton
          active={tab === "dependencies"}
          onClick={() => setTab("dependencies")}
        >
          Dependencies
        </TabButton>
        {monitor.monitor_type === "browser" ? (
          <TabButton
            active={tab === "browser-runs"}
            onClick={() => setTab("browser-runs")}
          >
            Browser runs
          </TabButton>
        ) : null}
      </div>

      {tab === "checks" ? (
        <>
          <div className="grid gap-3 text-xs text-zinc-400 sm:grid-cols-4">
            <div>
              <span className="block text-zinc-600">Target</span>
              <span className="text-zinc-300">
                {monitorTargetLabel(monitor)}
              </span>
            </div>
            <div>
              <span className="block text-zinc-600">Interval / Timeout</span>
              <span className="text-zinc-300">
                {monitor.interval_seconds}s / {monitor.timeout_ms}ms
              </span>
            </div>
            <div>
              <span className="block text-zinc-600">Expected</span>
              <span className="text-zinc-300">
                {monitorExpectedLabel(monitor)}
              </span>
            </div>
            <div>
              <span className="block text-zinc-600">Last checked</span>
              <span className="text-zinc-300">
                {monitor.last_checked_at
                  ? fmtDateTime(monitor.last_checked_at)
                  : "never"}
              </span>
            </div>
            <div>
              <span className="block text-zinc-600">Probe agent</span>
              <span className="text-zinc-300">
                {monitor.probe_agent_id !== null
                  ? `via agent ${monitor.probe_agent_name ?? "…"}`
                  : "PulseGrid cloud"}
              </span>
            </div>
          </div>

          {canManageProbeAgent &&
          monitor.monitor_type !== "dns" &&
          monitor.monitor_type !== "grpc" &&
          monitor.monitor_type !== "udp" &&
          monitor.monitor_type !== "browser" ? (
            <ProbeAgentAssignment
              monitor={monitor}
              onChanged={onProbeAgentChanged}
            />
          ) : null}

          {metrics ? (
            <div className="space-y-3">
              <h4 className="text-xs font-medium uppercase tracking-wider text-zinc-500">
                Latency percentiles (last {metrics.days} days ·{" "}
                {metrics.overall.total_checks} checks)
              </h4>
              <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-5">
                {(
                  [
                    ["p50", metrics.overall.p50_ms],
                    ["p95", metrics.overall.p95_ms],
                    ["p99", metrics.overall.p99_ms],
                    ["Average", metrics.overall.avg_ms],
                  ] as [string, number | null][]
                ).map(([label, value]) => (
                  <div
                    key={label}
                    className="rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-3"
                  >
                    <span className="block text-[11px] uppercase tracking-wider text-zinc-500">
                      {label} latency
                    </span>
                    <span className="text-lg font-semibold tabular-nums text-zinc-100">
                      {fmtMs(value)}
                    </span>
                  </div>
                ))}
                <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-4 py-3">
                  <span className="block text-[11px] uppercase tracking-wider text-zinc-500">
                    Uptime
                  </span>
                  <span className="text-lg font-semibold tabular-nums text-zinc-100">
                    {metrics.overall.uptime_pct !== null
                      ? `${metrics.overall.uptime_pct}%`
                      : "—"}
                  </span>
                </div>
              </div>

              <div className="overflow-x-auto rounded-lg border border-zinc-800">
                <table className="w-full text-left text-xs">
                  <thead className="bg-zinc-900 text-zinc-500">
                    <tr>
                      <th className="px-3 py-2 font-medium">Region</th>
                      <th className="px-3 py-2 font-medium">Checks</th>
                      <th className="px-3 py-2 font-medium">Uptime</th>
                      <th className="px-3 py-2 font-medium">Avg</th>
                      <th className="px-3 py-2 font-medium">p50</th>
                      <th className="px-3 py-2 font-medium">p95</th>
                      <th className="px-3 py-2 font-medium">p99</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-zinc-800/70">
                    {Object.entries(metrics.regions).map(([region, m]) => (
                      <tr key={region} className="text-zinc-300">
                        <td className="px-3 py-2 font-medium text-zinc-200">
                          {region}
                        </td>
                        <td className="px-3 py-2 tabular-nums">
                          {m.total_checks}
                        </td>
                        <td className="px-3 py-2 tabular-nums">
                          {m.uptime_pct !== null ? `${m.uptime_pct}%` : "—"}
                        </td>
                        <td className="px-3 py-2 tabular-nums">
                          {fmtMs(m.avg_ms)}
                        </td>
                        <td className="px-3 py-2 tabular-nums">
                          {fmtMs(m.p50_ms)}
                        </td>
                        <td className="px-3 py-2 tabular-nums">
                          {fmtMs(m.p95_ms)}
                        </td>
                        <td className="px-3 py-2 tabular-nums">
                          {fmtMs(m.p99_ms)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          ) : null}

          <div>
            <h4 className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
              Latency (last {history.length} checks)
            </h4>
            <LatencyChart data={points} />
          </div>

          <div>
            <h4 className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
              Recent check results
            </h4>
            <div className="overflow-x-auto rounded-lg border border-zinc-800">
              <table className="w-full text-left text-xs">
                <thead className="bg-zinc-900 text-zinc-500">
                  <tr>
                    <th className="px-3 py-2 font-medium">Status</th>
                    <th className="px-3 py-2 font-medium">Region</th>
                    <th className="px-3 py-2 font-medium">Code</th>
                    <th className="px-3 py-2 font-medium">Latency</th>
                    <th className="px-3 py-2 font-medium">Checked at</th>
                    <th className="px-3 py-2 font-medium">Error</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/70">
                  {history.slice(0, 10).map((r) => (
                    <tr key={r.id} className="text-zinc-300">
                      <td className="px-3 py-2">
                        <StatusBadge status={r.status} />
                      </td>
                      <td className="px-3 py-2 text-zinc-400">
                        {/* V16.3: agent results carry region "agent:<id>". */}
                        {r.region.startsWith("agent:")
                          ? `agent #${r.region.slice("agent:".length)}`
                          : r.region}
                      </td>
                      <td className="px-3 py-2 tabular-nums">
                        {r.status_code ?? "—"}
                      </td>
                      <td className="px-3 py-2 tabular-nums">
                        {r.latency_ms !== null ? `${r.latency_ms} ms` : "—"}
                      </td>
                      <td className="px-3 py-2 text-zinc-400">
                        {fmtDateTime(r.checked_at)}
                      </td>
                      <td className="max-w-[280px] truncate px-3 py-2 text-rose-400/80">
                        {r.error_message ?? ""}
                      </td>
                    </tr>
                  ))}
                  {history.length === 0 ? (
                    <tr>
                      <td
                        colSpan={6}
                        className="px-3 py-4 text-center text-zinc-600"
                      >
                        No checks recorded yet — use “Check now” to run one.
                      </td>
                    </tr>
                  ) : null}
                </tbody>
              </table>
            </div>
          </div>
        </>
      ) : tab === "history" ? (
        <RevisionHistory
          monitorId={monitor.id}
          canRestore={canRestore}
          onRestored={onRestored}
        />
      ) : tab === "browser-runs" ? (
        <BrowserRunsPanel monitorId={monitor.id} />
      ) : (
        <DependenciesPanel monitor={monitor} canManage={canManageDependencies} />
      )}
    </div>
  );
}

/** V11.1: configuration revision history — list, compare & restore.
 *  Mounted only while the History tab is open, so the revision fetch is
 *  lazy (the Checks tab never pays for it). */
function RevisionHistory({
  monitorId,
  canRestore,
  onRestored,
}: {
  monitorId: number;
  canRestore: boolean;
  onRestored?: (monitor: Monitor) => void;
}) {
  const [revisions, setRevisions] = useState<MonitorRevision[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fromVersion, setFromVersion] = useState<number | "">("");
  const [toVersion, setToVersion] = useState<number | "">("");
  const [diff, setDiff] = useState<RevisionDiff | null>(null);
  const [diffLoading, setDiffLoading] = useState(false);
  const [restoringId, setRestoringId] = useState<number | null>(null);
  // R0: manual restores move to the copilot `restore_monitor_revision`
  // intent under the AI-first UI. Hide the buttons only when the
  // effective flag is on; a failed settings fetch fails open.
  const [hideRestore, setHideRestore] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .getAiSettings()
      .then((settings) => {
        if (!cancelled) setHideRestore(isAiFirstUiEnabled(settings));
      })
      .catch(() => {
        // Fail open: keep the Restore buttons visible.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    let cancelled = false;
    api
      .listMonitorRevisions(monitorId)
      .then((rows) => {
        if (cancelled) return;
        setRevisions(rows);
        // Default comparison: newest version vs. the one before it.
        if (rows.length > 1) {
          setToVersion(rows[0].version);
          setFromVersion(rows[1].version);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [monitorId]);

  useEffect(() => {
    if (fromVersion === "" || toVersion === "") {
      setDiff(null);
      return;
    }
    let cancelled = false;
    setDiffLoading(true);
    api
      .diffMonitorRevisions(monitorId, fromVersion, toVersion)
      .then((d) => {
        if (!cancelled) setDiff(d);
      })
      .catch(() => {
        // A failed compare shouldn't blank the list — show nothing instead.
        if (!cancelled) setDiff(null);
      })
      .finally(() => {
        if (!cancelled) setDiffLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [monitorId, fromVersion, toVersion]);

  async function restore(rev: MonitorRevision) {
    if (
      !window.confirm(
        `Restore this monitor to its v${rev.version} configuration? ` +
          "The restore itself is recorded as a new revision."
      )
    ) {
      return;
    }
    setRestoringId(rev.id);
    try {
      const updated = await api.restoreMonitorRevision(monitorId, rev.id);
      // Refresh the list (the restore added a revision) and re-default the
      // comparison to the two newest versions.
      const rows = await api.listMonitorRevisions(monitorId);
      setRevisions(rows);
      setDiff(null);
      setFromVersion(rows.length > 1 ? rows[1].version : "");
      setToVersion(rows.length > 0 ? rows[0].version : "");
      onRestored?.(updated);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRestoringId(null);
    }
  }

  if (error) {
    return <p className="text-sm text-rose-400">{error}</p>;
  }
  if (!revisions) {
    return (
      <div className="flex items-center gap-2 text-sm text-zinc-500">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading revision history…
      </div>
    );
  }

  const showRestore = canRestore && !hideRestore;

  const versionSelect = (
    value: number | "",
    onChange: (v: number | "") => void,
    placeholder: string
  ) => (
    <select
      value={value}
      onChange={(e) =>
        onChange(e.target.value === "" ? "" : Number(e.target.value))
      }
      className="rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-zinc-200"
    >
      <option value="">{placeholder}</option>
      {revisions.map((rev) => (
        <option key={rev.id} value={rev.version}>
          v{rev.version}
        </option>
      ))}
    </select>
  );

  return (
    <div className="space-y-5">
      <div>
        <h4 className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
          Configuration revisions ({revisions.length})
        </h4>
        <div className="overflow-x-auto rounded-lg border border-zinc-800">
          <table className="w-full text-left text-xs">
            <thead className="bg-zinc-900 text-zinc-500">
              <tr>
                <th className="px-3 py-2 font-medium">Version</th>
                <th className="px-3 py-2 font-medium">Change</th>
                <th className="px-3 py-2 font-medium">When</th>
                {showRestore ? <th className="px-3 py-2 font-medium" /> : null}
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800/70">
              {revisions.map((rev) => (
                <tr key={rev.id} className="text-zinc-300">
                  <td className="px-3 py-2 font-medium tabular-nums text-zinc-200">
                    v{rev.version}
                  </td>
                  <td className="px-3 py-2">{rev.change_summary}</td>
                  <td className="px-3 py-2 text-zinc-400">
                    {fmtDateTime(rev.created_at)}
                  </td>
                  {showRestore ? (
                    <td className="px-3 py-2 text-right">
                      <button
                        type="button"
                        onClick={() => void restore(rev)}
                        disabled={restoringId !== null}
                        className="inline-flex items-center gap-1 rounded-lg border border-zinc-800 px-2 py-1 text-zinc-400 transition hover:border-sky-500/40 hover:text-sky-400 disabled:opacity-50"
                        title={`Restore configuration to v${rev.version}`}
                      >
                        {restoringId === rev.id ? (
                          <Loader2 className="h-3 w-3 animate-spin" />
                        ) : (
                          <RotateCcw className="h-3 w-3" />
                        )}
                        Restore
                      </button>
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      <div>
        <h4 className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
          Compare versions
        </h4>
        <div className="mb-3 flex items-center gap-2 text-xs text-zinc-400">
          {versionSelect(fromVersion, setFromVersion, "from…")}
          <span>→</span>
          {versionSelect(toVersion, setToVersion, "to…")}
        </div>
        {diffLoading ? (
          <div className="flex items-center gap-2 text-sm text-zinc-500">
            <Loader2 className="h-4 w-4 animate-spin" /> Comparing…
          </div>
        ) : diff ? (
          diff.changes.length === 0 ? (
            <p className="text-xs text-zinc-500">
              No configuration changes between v{diff.from_version} and v
              {diff.to_version}.
            </p>
          ) : (
            <div className="overflow-x-auto rounded-lg border border-zinc-800">
              <table className="w-full text-left text-xs">
                <thead className="bg-zinc-900 text-zinc-500">
                  <tr>
                    <th className="px-3 py-2 font-medium">Field</th>
                    <th className="px-3 py-2 font-medium">
                      v{diff.from_version}
                    </th>
                    <th className="px-3 py-2 font-medium">v{diff.to_version}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-zinc-800/70">
                  {diff.changes.map((c) => (
                    <tr key={c.field} className="text-zinc-300">
                      <td className="px-3 py-2 font-medium text-zinc-200">
                        {c.field}
                      </td>
                      <td className="max-w-[280px] truncate px-3 py-2 text-zinc-400">
                        {fmtValue(c.from_value)}
                      </td>
                      <td className="max-w-[280px] truncate px-3 py-2 text-zinc-300">
                        {fmtValue(c.to_value)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )
        ) : null}
      </div>
    </div>
  );
}

/** V16.2: probe-agent assignment editor — pick the self-hosted runner
 *  that executes this monitor (or PulseGrid cloud) and save. Owners/
 *  admins only (the server enforces WriterRole; DNS monitors never
 *  render this — they always run on the cloud worker). Assigned
 *  monitors go stale while their agent is offline. */
function ProbeAgentAssignment({
  monitor,
  onChanged,
}: {
  monitor: Monitor;
  onChanged?: (monitor: Monitor) => void;
}) {
  const [agents, setAgents] = useState<ProbeAgent[]>([]);
  const [picked, setPicked] = useState<number | null>(monitor.probe_agent_id);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    api
      .listProbeAgents()
      .then((rows) => {
        if (!cancelled) setAgents(rows);
      })
      .catch(() => {
        // Best-effort: saving surfaces real errors; an empty list just
        // means only the cloud option is offered right now.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Keep the picker in sync after the parent reloads the monitor.
  useEffect(() => {
    setPicked(monitor.probe_agent_id);
  }, [monitor.probe_agent_id]);

  const dirty = picked !== monitor.probe_agent_id;

  async function save() {
    setBusy(true);
    setError(null);
    try {
      const updated = await api.updateMonitor(monitor.id, {
        probe_agent_id: picked,
      });
      onChanged?.(updated);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-wrap items-center gap-2 text-xs text-zinc-400">
      <span className="font-medium uppercase tracking-wider text-zinc-500">
        Probe agent
      </span>
      <select
        aria-label="Probe agent assignment"
        value={picked === null ? "" : picked}
        onChange={(e) =>
          setPicked(e.target.value === "" ? null : Number(e.target.value))
        }
        className="rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-200"
      >
        <option value="">PulseGrid cloud</option>
        {agents.map((a) => (
          <option key={a.id} value={a.id}>
            {a.name}
            {a.is_active ? "" : " (disabled)"}
          </option>
        ))}
      </select>
      <button
        type="button"
        onClick={() => void save()}
        disabled={busy || !dirty}
        className="inline-flex items-center gap-1 rounded-lg border border-sky-500/40 px-2 py-1 text-xs text-sky-400 transition hover:bg-sky-500/10 disabled:opacity-50"
      >
        {busy ? <Loader2 className="h-3 w-3 animate-spin" /> : null}
        Save assignment
      </button>
      {error ? <span className="text-rose-400">{error}</span> : null}
    </div>
  );
}

/** V12.2: monitor dependencies — upstream ("depends on") and downstream
 *  ("used by") edges, plus the cascade-suppression explainer. Mounted
 *  only while the tab is open, so the fetch is lazy. Edge creation and
 *  removal are owner/admin-only (the server enforces this too); the
 *  server rejects self-dependencies, duplicates and cycles. */
function DependenciesPanel({
  monitor,
  canManage,
}: {
  monitor: Monitor;
  canManage: boolean;
}) {
  const [deps, setDeps] = useState<MonitorDependencyList | null>(null);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [pickId, setPickId] = useState<number | "">("");
  const [busy, setBusy] = useState(false);
  const [suggestions, setSuggestions] = useState<MonitorDependencySuggestion[]>(
    []
  );
  // R0: manual dependency edits move to the copilot intents under the
  // AI-first UI. Hide the Add/Remove controls only when the effective
  // flag is on; a failed settings fetch fails open.
  const [hideManualEdits, setHideManualEdits] = useState(false);

  useEffect(() => {
    let cancelled = false;
    api
      .getAiSettings()
      .then((settings) => {
        if (!cancelled) setHideManualEdits(isAiFirstUiEnabled(settings));
      })
      .catch(() => {
        // Fail open: keep the manual edit controls visible.
      });
    return () => {
      cancelled = true;
    };
  }, []);

  // Suggestions are read-only hints (shared host / shared service);
  // best-effort so a failed fetch never breaks the panel.
  useEffect(() => {
    let cancelled = false;
    api
      .getMonitorDependencySuggestions()
      .then((rows) => {
        if (!cancelled) {
          setSuggestions(
            rows.filter((s) => s.monitor_id === monitor.id)
          );
        }
      })
      .catch(() => {
        // Keep the empty list; suggestions are advisory only.
      });
    return () => {
      cancelled = true;
    };
  }, [monitor.id]);

  const canEdit = canManage && !hideManualEdits;

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      api.listMonitorDependencies(monitor.id),
      api.listMonitors(),
    ])
      .then(([d, ms]) => {
        if (cancelled) return;
        setDeps(d);
        setMonitors(ms);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [monitor.id]);

  async function refresh() {
    setDeps(await api.listMonitorDependencies(monitor.id));
  }

  async function add() {
    if (pickId === "") return;
    setBusy(true);
    setError(null);
    try {
      await api.createMonitorDependency(monitor.id, {
        depends_on_monitor_id: pickId,
      });
      setPickId("");
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(edge: MonitorDependencyEdge) {
    if (
      !window.confirm(
        `Remove dependency: ${edge.monitor_name} → ${edge.depends_on_monitor_name}?`
      )
    ) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.deleteMonitorDependency(edge.monitor_id, edge.depends_on_monitor_id);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  if (error && !deps) {
    return <p className="text-sm text-rose-400">{error}</p>;
  }
  if (!deps) {
    return (
      <div className="flex items-center gap-2 text-sm text-zinc-500">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading dependencies…
      </div>
    );
  }

  // Candidates for the add form: not this monitor, not already an upstream.
  // Transitive cycles are filtered by the server (422 with a clear message).
  const candidates = monitors.filter(
    (m) =>
      m.id !== monitor.id &&
      !deps.depends_on.some((e) => e.depends_on_monitor_id === m.id)
  );

  const removeButton = (edge: MonitorDependencyEdge) =>
    canEdit ? (
      <button
        type="button"
        onClick={() => void remove(edge)}
        disabled={busy}
        className="ml-auto inline-flex items-center gap-1 rounded-lg border border-zinc-800 px-2 py-1 text-zinc-400 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
        title="Remove this dependency edge"
      >
        <Trash2 className="h-3 w-3" />
        Remove
      </button>
    ) : null;

  return (
    <div className="space-y-5">
      <p className="text-xs leading-relaxed text-zinc-500">
        When a monitor goes down while one of its{" "}
        <span className="text-zinc-300">upstream dependencies</span> is already
        down, its incident is marked{" "}
        <span className="font-semibold text-violet-400">Suppressed</span>:
        alerts, outbound webhooks and remediation actions are skipped because
        the failure is collateral. The incident still appears on dashboards.
      </p>
      {error ? <p className="text-sm text-rose-400">{error}</p> : null}
      {hideManualEdits ? (
        <p className="rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs text-zinc-400">
          Dependency changes are made through the AI copilot — ask it in
          natural language (for example, “make this monitor depend on
          another”) instead of editing edges here.
        </p>
      ) : null}

      <div>
        <h4 className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
          Depends on ({deps.depends_on.length})
        </h4>
        {deps.depends_on.length === 0 ? (
          <p className="text-xs text-zinc-600">
            None — this monitor stands on its own.
          </p>
        ) : (
          <ul className="space-y-1.5">
            {deps.depends_on.map((edge) => (
              <li
                key={edge.id}
                className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs"
              >
                <StatusBadge status={edge.depends_on_monitor_status} />
                <span className="font-medium text-zinc-200">
                  {edge.depends_on_monitor_name}
                </span>
                <span className="text-zinc-600">
                  down ⇒ this incident suppressed
                </span>
                {removeButton(edge)}
              </li>
            ))}
          </ul>
        )}
        {canEdit ? (
          <div className="mt-2 flex items-center gap-2">
            <select
              value={pickId}
              onChange={(e) =>
                setPickId(e.target.value === "" ? "" : Number(e.target.value))
              }
              className="rounded-lg border border-zinc-800 bg-zinc-900 px-2 py-1 text-xs text-zinc-200"
            >
              <option value="">Add dependency…</option>
              {candidates.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.name}
                </option>
              ))}
            </select>
            <button
              type="button"
              onClick={() => void add()}
              disabled={busy || pickId === ""}
              className="inline-flex items-center gap-1 rounded-lg border border-sky-500/40 px-2 py-1 text-xs text-sky-400 transition hover:bg-sky-500/10 disabled:opacity-50"
            >
              {busy ? (
                <Loader2 className="h-3 w-3 animate-spin" />
              ) : (
                <Plus className="h-3 w-3" />
              )}
              Add
            </button>
          </div>
        ) : null}
      </div>

      <div>
        <h4 className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
          Used by ({deps.used_by.length})
        </h4>
        {deps.used_by.length === 0 ? (
          <p className="text-xs text-zinc-600">
            No monitor depends on this one.
          </p>
        ) : (
          <ul className="space-y-1.5">
            {deps.used_by.map((edge) => (
              <li
                key={edge.id}
                className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs"
              >
                <span className="font-medium text-zinc-200">
                  {edge.monitor_name}
                </span>
                <span className="text-zinc-600">
                  depends on this monitor — its incidents suppress when this
                  one is down
                </span>
                {removeButton(edge)}
              </li>
            ))}
          </ul>
        )}
      </div>

      {suggestions.length > 0 ? (
        <div>
          <h4 className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
            Suggested dependencies
          </h4>
          <p className="mb-2 text-xs text-zinc-600">
            Computed from shared hosts and services only. Suggestions are
            read-only — apply one by asking the AI copilot.
          </p>
          <ul className="space-y-1.5">
            {suggestions.map((s) => (
              <li
                key={`${s.monitor_id}-${s.depends_on_monitor_id}`}
                className="flex items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900 px-3 py-2 text-xs"
              >
                <span className="font-medium text-zinc-200">
                  {s.monitor_name}
                </span>
                <span className="text-zinc-600">
                  could depend on {s.depends_on_monitor_name} — shared{" "}
                  {s.signal === "shared_service" ? "service" : "host"}:{" "}
                  <span className="text-zinc-300">{s.shared_value}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      ) : null}
    </div>
  );
}