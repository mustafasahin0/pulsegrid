"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { Download, Loader2, Stethoscope } from "lucide-react";

import { api, errorMessage } from "@/lib/api";
import type { AlertFatigueReport, NoisiestMonitorStats } from "@/lib/types";

const WINDOWS = [7, 30, 90] as const;

// Two-series categorical pair, validated for dark surfaces (all checks
// pass): emerald-500 / sky-500. Off-hours pages are a subset of pages
// received, so the bars are grouped — never stacked.
const PAGES_COLOR = "#10b981";
const OFF_HOURS_COLOR = "#0ea5e9";

function fmtMinutes(v: number | null): string {
  if (v === null) return "—";
  if (v >= 60) return `${(v / 60).toFixed(1)} h`;
  return `${v.toFixed(v >= 10 ? 0 : 1)} min`;
}

function StatTile({ label, value, sub }: { label: string; value: string; sub?: string }) {
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
      <p className="text-[11px] font-medium uppercase tracking-wide text-zinc-500">
        {label}
      </p>
      <p className="mt-1.5 text-2xl font-semibold text-zinc-100">{value}</p>
      {sub ? <p className="mt-0.5 text-xs text-zinc-500">{sub}</p> : null}
    </div>
  );
}

export default function TeamHealthPage() {
  const [days, setDays] = useState<number>(30);
  const [report, setReport] = useState<AlertFatigueReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setReport(await api.getAlertFatigue(days));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    void load();
  }, [load]);

  const exportCsv = useCallback(async () => {
    setExporting(true);
    setError(null);
    try {
      await api.downloadAlertFatigueCsv(days);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setExporting(false);
    }
  }, [days]);

  // Only paged teammates make the chart; the busiest 8 fit readable bars.
  const paged = (report?.users ?? []).filter((u) => u.pages_received > 0);
  const chartUsers = paged.slice(0, 8).map((u) => ({
    name: u.full_name || u.email,
    pages: u.pages_received,
    offHours: u.off_hours_pages,
  }));
  const hiddenCount = paged.length - chartUsers.length;
  const monitors: NoisiestMonitorStats[] = report?.noisiest_monitors ?? [];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Team health</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Alert fatigue for your team: who gets paged, how often it happens
            off-hours, and which monitors need tuning.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg border border-zinc-800 p-1">
            {WINDOWS.map((w) => (
              <button
                key={w}
                onClick={() => setDays(w)}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  days === w
                    ? "bg-zinc-800 text-zinc-100"
                    : "text-zinc-500 hover:text-zinc-300"
                }`}
              >
                {w} days
              </button>
            ))}
          </div>
          <button
            onClick={() => void exportCsv()}
            disabled={exporting}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-3 py-1.5 text-xs font-medium text-zinc-300 transition hover:bg-zinc-900 disabled:opacity-50"
          >
            {exporting ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Download className="h-3.5 w-3.5" />
            )}
            Export CSV
          </button>
        </div>
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading && !report ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading team health…
        </div>
      ) : !report ? null : report.total_incidents === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <Stethoscope className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">Quiet window.</p>
          <p className="mt-1 text-xs text-zinc-500">
            No incidents in the last {days} days — nobody was paged, so there
            is no fatigue to report.
          </p>
        </div>
      ) : (
        <>
          {/* --- Stat tiles ---------------------------------------------------- */}
          <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
            <StatTile
              label="Incidents"
              value={String(report.total_incidents)}
              sub={`last ${report.days} days`}
            />
            <StatTile
              label="Off-hours incidents"
              value={String(report.off_hours_incidents)}
              sub={`22:00–07:00 ${report.timezone}`}
            />
            <StatTile
              label="Ack latency (p50)"
              value={fmtMinutes(report.ack_latency.p50_minutes)}
              sub={
                report.ack_latency.acknowledged_count > 0
                  ? `p90 ${fmtMinutes(report.ack_latency.p90_minutes)} · ${report.ack_latency.acknowledged_count} acked`
                  : "no acknowledgements"
              }
            />
            <StatTile
              label="Auto-resolved < 5 min"
              value={
                report.auto_resolved_fast_ratio === null
                  ? "—"
                  : `${Math.round(report.auto_resolved_fast_ratio * 100)}%`
              }
              sub={`${report.auto_resolved_fast_count} of ${report.resolved_count} resolved`}
            />
          </div>

          {/* --- Pages per teammate --------------------------------------------- */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h2 className="text-sm font-semibold text-zinc-200">
                  Pages per teammate
                </h2>
                <p className="mt-0.5 text-xs text-zinc-500">
                  On-call pages by responder
                  {hiddenCount > 0
                    ? ` — top 8 of ${paged.length} paged teammates`
                    : ""}
                  .
                </p>
              </div>
              <div className="flex items-center gap-4 text-xs text-zinc-400">
                <span className="flex items-center gap-1.5">
                  <span
                    className="h-2.5 w-2.5 rounded-sm"
                    style={{ backgroundColor: PAGES_COLOR }}
                  />
                  Pages received
                </span>
                <span className="flex items-center gap-1.5">
                  <span
                    className="h-2.5 w-2.5 rounded-sm"
                    style={{ backgroundColor: OFF_HOURS_COLOR }}
                  />
                  Off-hours
                </span>
              </div>
            </div>
            <div className="mt-4 h-72">
              {chartUsers.length === 0 ? (
                <p className="flex h-full items-center justify-center text-sm text-zinc-500">
                  No pages in this window.
                </p>
              ) : (
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart
                    data={chartUsers}
                    margin={{ top: 16, right: 8, left: 0, bottom: 0 }}
                    barCategoryGap="28%"
                    barGap={2}
                  >
                    <CartesianGrid stroke="#27272a" vertical={false} />
                    <XAxis
                      dataKey="name"
                      tick={{ fill: "#71717a", fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      interval={0}
                      tickFormatter={(v: string) =>
                        v.length > 12 ? `${v.slice(0, 11)}…` : v
                      }
                    />
                    <YAxis
                      allowDecimals={false}
                      tick={{ fill: "#71717a", fontSize: 11 }}
                      axisLine={false}
                      tickLine={false}
                      width={28}
                    />
                    <Tooltip
                      cursor={{ fill: "rgba(39, 39, 42, 0.5)" }}
                      contentStyle={{
                        backgroundColor: "#18181b",
                        border: "1px solid #3f3f46",
                        borderRadius: 8,
                        fontSize: 12,
                      }}
                      labelStyle={{ color: "#a1a1aa" }}
                    />
                    <Bar
                      dataKey="pages"
                      name="Pages received"
                      fill={PAGES_COLOR}
                      radius={[4, 4, 0, 0]}
                      maxBarSize={28}
                    >
                      <LabelList
                        dataKey="pages"
                        position="top"
                        fill="#a1a1aa"
                        fontSize={10}
                      />
                    </Bar>
                    <Bar
                      dataKey="offHours"
                      name="Off-hours"
                      fill={OFF_HOURS_COLOR}
                      radius={[4, 4, 0, 0]}
                      maxBarSize={28}
                    />
                  </BarChart>
                </ResponsiveContainer>
              )}
            </div>
          </div>

          {/* --- Noisiest monitors ------------------------------------------------ */}
          <div className="overflow-hidden rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="border-b border-zinc-800 px-5 py-4">
              <h2 className="text-sm font-semibold text-zinc-200">
                Noisiest monitors
              </h2>
              <p className="mt-0.5 text-xs text-zinc-500">
                Top {monitors.length} by incident count, with tuning
                suggestions.
              </p>
            </div>
            {monitors.length === 0 ? (
              <p className="px-5 py-8 text-center text-sm text-zinc-500">
                No monitor incidents in this window.
              </p>
            ) : (
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wide text-zinc-500">
                    <th className="px-5 py-2.5 font-medium">Monitor</th>
                    <th className="px-3 py-2.5 font-medium">Incidents</th>
                    <th className="px-3 py-2.5 font-medium">Flaps</th>
                    <th className="px-3 py-2.5 font-medium">Auto &lt; 5m</th>
                    <th className="px-5 py-2.5 font-medium">Suggestions</th>
                  </tr>
                </thead>
                <tbody>
                  {monitors.map((m) => (
                    <tr
                      key={m.monitor_id}
                      className="border-b border-zinc-800/60 align-top last:border-0"
                    >
                      <td className="px-5 py-3 font-medium text-zinc-100">
                        {m.name}
                      </td>
                      <td className="px-3 py-3 tabular-nums text-zinc-300">
                        {m.incident_count}
                      </td>
                      <td className="px-3 py-3 tabular-nums text-zinc-300">
                        {m.flap_count}
                      </td>
                      <td className="px-3 py-3 tabular-nums text-zinc-300">
                        {m.fast_auto_resolved_count}
                      </td>
                      <td className="px-5 py-3">
                        {m.suggestions.length === 0 ? (
                          <span className="text-xs text-zinc-600">—</span>
                        ) : (
                          <ul className="space-y-1">
                            {m.suggestions.map((s) => (
                              <li key={s} className="text-xs text-zinc-400">
                                {s}
                              </li>
                            ))}
                          </ul>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </>
      )}
    </div>
  );
}