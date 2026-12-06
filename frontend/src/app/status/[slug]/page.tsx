"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { Activity, AlertTriangle, Loader2 } from "lucide-react";

import { api, errorMessage } from "@/lib/api";
import type { StatusPage as StatusPageData } from "@/lib/types";

function fmtDateTime(iso: string): string {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function uptimeColor(percent: number | null): string {
  if (percent === null) return "bg-zinc-700";
  if (percent >= 99) return "bg-emerald-500";
  if (percent >= 95) return "bg-amber-500";
  return "bg-rose-500";
}

export default function StatusPage() {
  const params = useParams<{ slug: string }>();
  const slug = params.slug;
  const [data, setData] = useState<StatusPageData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!slug) return;
    let cancelled = false;
    setLoading(true);
    setError(null);
    api
      .statusPage(slug)
      .then((d) => {
        if (!cancelled) setData(d);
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

  return (
    <div className="min-h-screen">
      {/* Header */}
      <header className="border-b border-zinc-800">
        <div className="mx-auto flex h-14 max-w-3xl items-center justify-between px-4">
          <Link href="/" className="flex items-center gap-2 text-sm font-semibold">
            <span className="flex h-7 w-7 items-center justify-center rounded-md bg-emerald-500/15 text-emerald-400">
              <Activity className="h-3.5 w-3.5" />
            </span>
            PulseGrid
          </Link>
          <span className="text-xs text-zinc-500">Public status page</span>
        </div>
      </header>

      <main className="mx-auto max-w-3xl space-y-8 px-4 py-10">
        {loading ? (
          <div className="flex items-center justify-center gap-2 py-24 text-sm text-zinc-500">
            <Loader2 className="h-4 w-4 animate-spin text-emerald-400" />
            Loading status…
          </div>
        ) : error ? (
          <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
            <AlertTriangle className="mx-auto h-6 w-6 text-rose-400" />
            <p className="mt-3 text-sm text-zinc-300">Status page unavailable</p>
            <p className="mt-1 text-xs text-zinc-500">{error}</p>
          </div>
        ) : data ? (
          <>
            <div>
              <h1 className="text-xl font-semibold tracking-tight">
                {data.org_name}
              </h1>
              <p className="mt-1 text-xs text-zinc-500">
                Last updated {fmtDateTime(data.generated_at)}
              </p>
            </div>

            {/* Operational banner */}
            {data.open_incidents.length > 0 ? (
              <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-5">
                <div className="flex items-center gap-3">
                  <span className="relative flex h-3 w-3">
                    <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-rose-400 opacity-60" />
                    <span className="relative inline-flex h-3 w-3 rounded-full bg-rose-500" />
                  </span>
                  <p className="text-sm font-semibold text-rose-300">
                    {data.open_incidents.length === 1
                      ? "1 active incident"
                      : `${data.open_incidents.length} active incidents`}
                  </p>
                </div>
                <ul className="mt-4 space-y-2">
                  {data.open_incidents.map((inc) => (
                    <li
                      key={inc.id}
                      className="rounded-lg border border-rose-500/20 bg-zinc-950/40 px-4 py-3"
                    >
                      <p className="text-sm font-medium text-zinc-100">
                        {inc.title}
                      </p>
                      <p className="mt-0.5 text-xs text-zinc-500">
                        {inc.monitor_name} · started {fmtDateTime(inc.started_at)} ·{" "}
                        <span className="capitalize">{inc.status}</span>
                      </p>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <div className="rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-5">
                <div className="flex items-center gap-3">
                  <span className="relative flex h-3 w-3">
                    <span className="absolute inline-flex h-full w-full animate-ping rounded-full bg-emerald-400 opacity-60" />
                    <span className="relative inline-flex h-3 w-3 rounded-full bg-emerald-500" />
                  </span>
                  <p className="text-sm font-semibold text-emerald-300">
                    All systems operational
                  </p>
                </div>
              </div>
            )}

            {/* Monitors with uptime bars */}
            <section>
              <h2 className="mb-3 text-sm font-semibold">Monitors</h2>
              <div className="space-y-3">
                {data.monitors.length === 0 ? (
                  <p className="rounded-xl border border-zinc-800 bg-zinc-900 py-10 text-center text-sm text-zinc-500">
                    No monitors configured.
                  </p>
                ) : (
                  data.monitors.map((m) => (
                    <div
                      key={m.id}
                      className="rounded-xl border border-zinc-800 bg-zinc-900 p-4"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <div className="min-w-0">
                          <p className="truncate text-sm font-medium text-zinc-100">
                            {m.name}
                          </p>
                          <p className="text-xs text-zinc-500">
                            {m.last_status === "up"
                              ? "Operational"
                              : m.last_status === "down"
                                ? "Down"
                                : "Pending"}
                            {m.last_checked_at
                              ? ` · checked ${fmtDateTime(m.last_checked_at)}`
                              : ""}
                          </p>
                        </div>
                        <span
                          className={`shrink-0 text-sm font-semibold ${
                            m.uptime_percent_24h === null
                              ? "text-zinc-500"
                              : m.uptime_percent_24h >= 99
                                ? "text-emerald-400"
                                : m.uptime_percent_24h >= 95
                                  ? "text-amber-400"
                                  : "text-rose-400"
                          }`}
                        >
                          {m.uptime_percent_24h !== null
                            ? `${m.uptime_percent_24h}%`
                            : "—"}
                        </span>
                      </div>
                      {/* 24h uptime bar: derive per-hour buckets from recent checks */}
                      <div className="mt-3 flex gap-1">
                        {buildUptimeBars(
                          data.recent_checks.filter(
                            (c) => c.monitor_id === m.id
                          ).map((c) => c.status)
                        ).map((status, i) => (
                          <span
                            key={i}
                            className={`h-6 flex-1 rounded-sm ${
                              status === "up"
                                ? "bg-emerald-500/80"
                                : status === "down"
                                  ? "bg-rose-500/80"
                                  : "bg-zinc-800"
                            }`}
                          />
                        ))}
                      </div>
                    </div>
                  ))
                )}
              </div>
            </section>

            {/* Incident timeline */}
            <section>
              <h2 className="mb-3 text-sm font-semibold">Recent incidents</h2>
              <div className="space-y-2">
                {data.open_incidents.length === 0 ? (
                  <p className="rounded-xl border border-zinc-800 bg-zinc-900 py-8 text-center text-sm text-zinc-500">
                    No active incidents.
                  </p>
                ) : (
                  data.open_incidents.map((inc) => (
                    <div
                      key={inc.id}
                      className="rounded-xl border border-zinc-800 bg-zinc-900 p-4"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <p className="text-sm font-medium text-zinc-100">
                          {inc.title}
                        </p>
                        <span className="rounded bg-rose-500/10 px-2 py-0.5 text-[11px] font-medium uppercase text-rose-400">
                          {inc.severity}
                        </span>
                      </div>
                      <ol className="mt-3 space-y-2 border-l border-zinc-800 pl-4">
                        <li className="relative text-xs text-zinc-400">
                          <span className="absolute -left-[21px] top-1 h-2 w-2 rounded-full bg-rose-500" />
                          Incident started — {inc.monitor_name} —{" "}
                          {fmtDateTime(inc.started_at)}
                        </li>
                        {(inc.updates ?? []).map((u) => (
                          <li
                            key={u.id}
                            className="relative text-xs text-zinc-400"
                          >
                            <span className="absolute -left-[21px] top-1 h-2 w-2 rounded-full bg-zinc-600" />
                            {u.message} — {fmtDateTime(u.created_at)}
                          </li>
                        ))}
                      </ol>
                    </div>
                  ))
                )}
              </div>
            </section>

            {/* Recently resolved incidents */}
            {(data.recently_resolved_incidents ?? []).length > 0 ? (
              <section>
                <h2 className="mb-3 text-sm font-semibold">
                  Recent resolved incidents
                </h2>
                <div className="space-y-2">
                  {(data.recently_resolved_incidents ?? []).map((inc) => (
                    <div
                      key={inc.id}
                      className="rounded-xl border border-zinc-800 bg-zinc-900 p-4"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <p className="text-sm font-medium text-zinc-100">
                          {inc.title}
                        </p>
                        <span className="rounded bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium uppercase text-emerald-400">
                          resolved
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-zinc-500">
                        {inc.monitor_name}
                        {inc.resolved_at
                          ? ` · resolved ${fmtDateTime(inc.resolved_at)}`
                          : ""}
                      </p>
                      <ol className="mt-3 space-y-2 border-l border-zinc-800 pl-4">
                        <li className="relative text-xs text-zinc-400">
                          <span className="absolute -left-[21px] top-1 h-2 w-2 rounded-full bg-emerald-500" />
                          Incident started — {fmtDateTime(inc.started_at)}
                        </li>
                        {(inc.updates ?? []).map((u) => (
                          <li
                            key={u.id}
                            className="relative text-xs text-zinc-400"
                          >
                            <span className="absolute -left-[21px] top-1 h-2 w-2 rounded-full bg-zinc-600" />
                            {u.message} — {fmtDateTime(u.created_at)}
                          </li>
                        ))}
                      </ol>
                    </div>
                  ))}
                </div>
              </section>
            ) : null}
          </>
        ) : null}
      </main>

      <footer className="border-t border-zinc-800 py-6 text-center text-xs text-zinc-600">
        Powered by PulseGrid
      </footer>
    </div>
  );
}

/**
 * Builds a row of status bars from the most recent check statuses
 * (newest-first from the API), rendered oldest → newest.
 */
function buildUptimeBars(statuses: string[]): string[] {
  const ordered = [...statuses].reverse(); // oldest first
  const slots = 24;
  if (ordered.length === 0) return Array(slots).fill("none");
  if (ordered.length >= slots) return ordered.slice(-slots);
  const pad = Array(slots - ordered.length).fill("none");
  return [...pad, ...ordered];
}