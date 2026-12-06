"use client";

import { useEffect, useState } from "react";
import { Loader2 } from "lucide-react";

import { LatencyChart, type LatencyPoint } from "@/components/latency-chart";
import { StatusBadge } from "@/components/badges";
import { api, errorMessage } from "@/lib/api";
import type { CheckResult, Monitor } from "@/lib/types";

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
                  <td colSpan={5} className="px-3 py-4 text-center text-zinc-600">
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