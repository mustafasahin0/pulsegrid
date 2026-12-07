"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";

import { LatencyChart, type LatencyPoint } from "@/components/latency-chart";
import { StatusBadge } from "@/components/badges";
import { api, errorMessage } from "@/lib/api";
import type { CheckResult, Monitor, MonitorMetrics } from "@/lib/types";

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

export function MonitorDetail({ monitor }: { monitor: Monitor }) {
  const [history, setHistory] = useState<CheckResult[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  // V4.3: p50/p95/p99 latency metrics (best-effort — never blanks the view).
  const [metrics, setMetrics] = useState<MonitorMetrics | null>(null);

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
      <div className="grid gap-3 text-xs text-zinc-400 sm:grid-cols-4">
        <div>
          <span className="block text-zinc-600">Target</span>
          <span className="text-zinc-300">
            {monitor.method} {monitor.url}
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
            HTTP {monitor.expected_status}
            {monitor.keyword ? ` + "${monitor.keyword}"` : ""}
            {monitor.json_path_assertion
              ? ` + ${monitor.json_path_assertion}`
              : ""}
            {monitor.degraded_threshold_ms !== null
              ? ` · degraded > ${monitor.degraded_threshold_ms}ms`
              : ""}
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
      </div>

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
                    <td className="px-3 py-2 tabular-nums">{m.total_checks}</td>
                    <td className="px-3 py-2 tabular-nums">
                      {m.uptime_pct !== null ? `${m.uptime_pct}%` : "—"}
                    </td>
                    <td className="px-3 py-2 tabular-nums">{fmtMs(m.avg_ms)}</td>
                    <td className="px-3 py-2 tabular-nums">{fmtMs(m.p50_ms)}</td>
                    <td className="px-3 py-2 tabular-nums">{fmtMs(m.p95_ms)}</td>
                    <td className="px-3 py-2 tabular-nums">{fmtMs(m.p99_ms)}</td>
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
                  <td className="px-3 py-2 text-zinc-400">{r.region}</td>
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
                  <td colSpan={6} className="px-3 py-4 text-center text-zinc-600">
                    No checks recorded yet — use “Check now” to run one.
                  </td>
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}