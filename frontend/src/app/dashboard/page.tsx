"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ChevronDown,
  Gauge,
  Loader2,
  Plus,
  RefreshCw,
  Timer,
  Trash2,
} from "lucide-react";

import { StatusBadge } from "@/components/badges";
import { KpiCard } from "@/components/kpi-card";
import { MonitorDetail } from "@/components/monitor-detail";
import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import type { MeResponse, Monitor, MonitorStats } from "@/lib/types";

function fmtDateTime(iso: string | null): string {
  if (!iso) return "never";
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

const EMPTY_FORM = {
  name: "",
  url: "",
  method: "GET",
  interval_seconds: "60",
  timeout_ms: "10000",
  expected_status: "200",
  keyword: "",
};

export default function DashboardPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [stats, setStats] = useState<Record<number, MonitorStats>>({});
  const [openIncidents, setOpenIncidents] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [checkingId, setCheckingId] = useState<number | null>(null);
  const [showAdd, setShowAdd] = useState(false);
  const [form, setForm] = useState(EMPTY_FORM);
  const [formBusy, setFormBusy] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [meResp, monitorList, incidents] = await Promise.all([
        api.me(),
        api.listMonitors(),
        api.listIncidents(),
      ]);
      setMe(meResp);
      setMonitors(monitorList);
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

  async function submitMonitor(e: React.FormEvent) {
    e.preventDefault();
    setFormBusy(true);
    setFormError(null);
    try {
      await api.createMonitor({
        name: form.name,
        url: form.url,
        method: form.method,
        interval_seconds: Number(form.interval_seconds),
        timeout_ms: Number(form.timeout_ms),
        expected_status: Number(form.expected_status),
        keyword: form.keyword || null,
      });
      setShowAdd(false);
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
  const latencies = monitors
    .map((m) => m.last_latency_ms)
    .filter((v): v is number => v !== null);
  const avgLatency =
    latencies.length > 0
      ? Math.round(latencies.reduce((a, b) => a + b, 0) / latencies.length)
      : null;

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
        </div>
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {/* KPI cards */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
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
      </div>

      {/* Monitors */}
      <div className="overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900">
        <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3.5">
          <h2 className="text-sm font-semibold">Monitors</h2>
          <span className="text-xs text-zinc-500">
            {monitors.length} total
          </span>
        </div>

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
        ) : (
          <ul className="divide-y divide-zinc-800/70">
            {monitors.map((m) => {
              const s = stats[m.id];
              const expanded = expandedId === m.id;
              return (
                <li key={m.id}>
                  <div className="flex items-center gap-4 px-5 py-3.5">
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
                        </p>
                        <p className="truncate text-xs text-zinc-500">{m.url}</p>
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
                    <button
                      onClick={() => void deleteMonitor(m)}
                      className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                      title="Delete monitor"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                  {expanded ? <MonitorDetail monitor={m} /> : null}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      {/* Add monitor modal */}
      {showAdd ? (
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
            </div>
            <div>
              <label className={labelCls} htmlFor="m-url">
                URL
              </label>
              <input
                id="m-url"
                required
                type="url"
                value={form.url}
                onChange={(e) => setForm({ ...form, url: e.target.value })}
                placeholder="https://example.com/health"
                className={inputCls}
              />
            </div>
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
            </div>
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
            {formError ? (
              <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
                {formError}
              </p>
            ) : null}
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowAdd(false)}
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