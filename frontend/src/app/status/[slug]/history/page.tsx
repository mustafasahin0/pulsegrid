"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Activity, AlertTriangle, ArrowLeft, Loader2 } from "lucide-react";

import { api, errorMessage } from "@/lib/api";
import type {
  StatusCalendarDay,
  StatusCalendarResponse,
  StatusHistoryResponse,
} from "@/lib/types";

const DEFAULT_BRAND = "#10b981";
const CALENDAR_DAYS = 90;
const HISTORY_MONTHS = 3;

function fmtDateTime(iso: string): string {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** "2026-12" -> "Dec" (short) or "December 2026" (long), UTC-safe. */
function monthLabel(ym: string, style: "short" | "long"): string {
  return new Date(`${ym}-01T00:00:00Z`).toLocaleDateString([], {
    month: style,
    year: "numeric",
    timeZone: "UTC",
  });
}

function dayTooltip(day: StatusCalendarDay): string {
  if (day.checks === 0) return `${day.date}: no checks`;
  return `${day.date}: ${day.uptime_percent}% uptime (${day.checks} checks, ${day.downs} down)`;
}

function cellColor(status: string, brand: string): string {
  if (status === "up") return brand;
  if (status === "degraded") return "#f59e0b"; // amber-500
  if (status === "down") return "#f43f5e"; // rose-500
  return "#27272a"; // zinc-800
}

function uptimeClass(pct: number | null): string {
  if (pct === null) return "text-zinc-500";
  if (pct >= 99) return "text-emerald-400";
  if (pct >= 95) return "text-amber-400";
  return "text-rose-400";
}

function severityClass(severity: string): string {
  if (severity === "critical") {
    return "shrink-0 rounded bg-rose-500/10 px-2 py-0.5 text-[11px] font-medium uppercase text-rose-400";
  }
  if (severity === "major") {
    return "shrink-0 rounded bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium uppercase text-amber-400";
  }
  return "shrink-0 rounded bg-zinc-800 px-2 py-0.5 text-[11px] font-medium uppercase text-zinc-400";
}

/** Consecutive same-month runs, for the proportional labels under a calendar strip. */
function monthRuns(days: StatusCalendarDay[]): { month: string; count: number }[] {
  const runs: { month: string; count: number }[] = [];
  for (const d of days) {
    const ym = d.date.slice(0, 7);
    const last = runs[runs.length - 1];
    if (last && last.month === ym) {
      last.count += 1;
    } else {
      runs.push({ month: ym, count: 1 });
    }
  }
  return runs;
}

export default function StatusHistoryPage() {
  const params = useParams<{ slug: string }>();
  const slug = params.slug;
  const [history, setHistory] = useState<StatusHistoryResponse | null>(null);
  const [calendar, setCalendar] = useState<StatusCalendarResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!slug) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    Promise.all([
      api.statusHistory(slug, HISTORY_MONTHS),
      api.statusCalendar(slug, CALENDAR_DAYS),
    ])
      .then(([h, c]) => {
        if (!cancelled) {
          setHistory(h);
          setCalendar(c);
        }
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [slug]);

  // Brand accent (validated 6-digit hex on the backend, so `${brand}1a`
  // style alpha suffixes are safe).
  const brand = history?.brand_color || calendar?.brand_color || DEFAULT_BRAND;
  const totalIncidents = history
    ? history.months.reduce((n, m) => n + m.incidents.length, 0)
    : 0;

  return (
    <div className="min-h-screen">
      {/* Header */}
      <header className="border-b border-zinc-800">
        <div className="mx-auto flex h-14 max-w-3xl items-center justify-between px-4">
          <Link
            href={`/status/${slug}`}
            className="flex items-center gap-2 text-sm font-semibold"
          >
            <ArrowLeft className="h-4 w-4 text-zinc-500" />
            <span
              className="flex h-7 w-7 items-center justify-center rounded-md"
              style={{ backgroundColor: `${brand}26`, color: brand }}
            >
              <Activity className="h-3.5 w-3.5" />
            </span>
            {history?.org_name ?? "PulseGrid"}
          </Link>
          <span className="text-xs text-zinc-500">Status history</span>
        </div>
      </header>

      <main className="mx-auto max-w-3xl space-y-8 px-4 py-10">
        {loading ? (
          <div className="flex items-center justify-center gap-2 py-24 text-sm text-zinc-500">
            <Loader2 className="h-4 w-4 animate-spin text-emerald-400" />
            Loading history…
          </div>
        ) : error ? (
          <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
            <AlertTriangle className="mx-auto h-6 w-6 text-rose-400" />
            <p className="mt-3 text-sm text-zinc-300">Status history unavailable</p>
            <p className="mt-1 text-xs text-zinc-500">{error}</p>
          </div>
        ) : history && calendar ? (
          <>
            <div>
              <h1 className="text-xl font-semibold tracking-tight">
                Status history
              </h1>
              <p className="mt-1 text-xs text-zinc-500">
                {history.org_name} · incident archive &amp; uptime calendar · last{" "}
                {HISTORY_MONTHS} months
              </p>
            </div>

            {/* Uptime calendar (V11.4) */}
            <section>
              <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-sm font-semibold">Uptime calendar</h2>
                {/* Legend — status colors are reserved for state, with labels. */}
                <div className="flex items-center gap-3 text-[10px] text-zinc-500">
                  <span className="flex items-center gap-1">
                    <span
                      className="h-2 w-2 rounded-[1px]"
                      style={{ backgroundColor: brand }}
                    />
                    Operational
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2 w-2 rounded-[1px] bg-amber-500" />
                    Degraded
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2 w-2 rounded-[1px] bg-rose-500" />
                    Down
                  </span>
                  <span className="flex items-center gap-1">
                    <span className="h-2 w-2 rounded-[1px] bg-zinc-800" />
                    No data
                  </span>
                </div>
              </div>
              <div className="space-y-3">
                {calendar.components.length === 0 ? (
                  <p className="rounded-xl border border-zinc-800 bg-zinc-900 py-10 text-center text-sm text-zinc-500">
                    No monitors configured.
                  </p>
                ) : (
                  calendar.components.map((c) => (
                    <div
                      key={c.monitor_id}
                      className="rounded-xl border border-zinc-800 bg-zinc-900 p-4"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-zinc-100">
                            {c.name}
                          </p>
                          {!c.is_active ? (
                            <p className="text-xs text-zinc-500">Inactive</p>
                          ) : null}
                        </div>
                        <span
                          className={`shrink-0 text-sm font-semibold ${uptimeClass(
                            c.uptime_percent
                          )}`}
                          title="Uptime across the whole window"
                        >
                          {c.uptime_percent !== null ? `${c.uptime_percent}%` : "—"}
                        </span>
                      </div>
                      {/* Per-day cells, oldest first, ending today (hover for details). */}
                      <div
                        className="mt-3 flex gap-px"
                        title={`Last ${calendar.days} days`}
                      >
                        {c.days.map((d) => (
                          <span
                            key={d.date}
                            title={dayTooltip(d)}
                            className="h-7 flex-1 rounded-[1px]"
                            style={{ backgroundColor: cellColor(d.status, brand) }}
                          />
                        ))}
                      </div>
                      {/* Month labels aligned to proportional runs of the strip. */}
                      <div className="mt-1 flex" aria-hidden="true">
                        {monthRuns(c.days).map((r) => (
                          <span
                            key={r.month}
                            className="overflow-hidden whitespace-nowrap text-[10px] text-zinc-600"
                            style={{ flexGrow: r.count, flexBasis: 0 }}
                          >
                            {r.count >= 4 ? monthLabel(r.month, "short") : ""}
                          </span>
                        ))}
                      </div>
                      <p className="mt-1 text-[10px] text-zinc-600">
                        {calendar.window_start} — {calendar.window_end}
                      </p>
                    </div>
                  ))
                )}
              </div>
            </section>

            {/* Incident archive grouped by month (V11.4) */}
            <section>
              <div className="mb-3 flex items-baseline justify-between gap-3">
                <h2 className="text-sm font-semibold">Incident archive</h2>
                <span className="text-xs text-zinc-500">
                  {totalIncidents} incident{totalIncidents === 1 ? "" : "s"} in the
                  last {history.months_returned} months
                </span>
              </div>
              {history.months.length === 0 ? (
                <p className="rounded-xl border border-zinc-800 bg-zinc-900 py-8 text-center text-sm text-zinc-500">
                  No incidents in the last {history.months_returned} months.
                </p>
              ) : (
                <div className="space-y-6">
                  {history.months.map((m) => (
                    <div key={m.month}>
                      <div className="mb-2 flex items-baseline justify-between gap-3">
                        <h3 className="text-xs font-semibold uppercase tracking-wide text-zinc-400">
                          {monthLabel(m.month, "long")}
                        </h3>
                        <span className="text-[11px] text-zinc-600">
                          {m.incidents.length} incident
                          {m.incidents.length === 1 ? "" : "s"}
                        </span>
                      </div>
                      <div className="space-y-2">
                        {m.incidents.map((inc) => (
                          <div
                            key={inc.id}
                            className="rounded-xl border border-zinc-800 bg-zinc-900 p-4"
                          >
                            <div className="flex items-center justify-between gap-3">
                              <p className="text-sm font-medium text-zinc-100">
                                {inc.title}
                              </p>
                              <span className={severityClass(inc.severity)}>
                                {inc.severity}
                              </span>
                            </div>
                            <p className="mt-0.5 text-xs text-zinc-500">
                              {inc.monitor_name ?? "Heartbeat"} · started{" "}
                              {fmtDateTime(inc.started_at)}
                              {inc.resolved_at
                                ? ` · resolved ${fmtDateTime(inc.resolved_at)}`
                                : ""}
                            </p>
                            {(inc.updates ?? []).length > 0 ? (
                              <ol className="mt-3 space-y-2 border-l border-zinc-800 pl-4">
                                <li className="relative text-xs text-zinc-400">
                                  <span
                                    className={`absolute -left-[21px] top-1 h-2 w-2 rounded-full ${
                                      inc.resolved_at ? "bg-emerald-500" : "bg-rose-500"
                                    }`}
                                  />
                                  Incident started — {fmtDateTime(inc.started_at)}
                                </li>
                                {inc.updates.map((u) => (
                                  <li
                                    key={u.id}
                                    className="relative text-xs text-zinc-400"
                                  >
                                    <span className="absolute -left-[21px] top-1 h-2 w-2 rounded-full bg-zinc-600" />
                                    {u.message} — {fmtDateTime(u.created_at)}
                                  </li>
                                ))}
                              </ol>
                            ) : null}
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </section>
          </>
        ) : null}
      </main>

      <footer className="border-t border-zinc-800 py-6 text-center text-xs text-zinc-600">
        Powered by PulseGrid
      </footer>
    </div>
  );
}