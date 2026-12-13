"use client";

import { FormEvent, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import {
  Activity,
  AlertTriangle,
  Bell,
  CalendarClock,
  CalendarPlus,
  Check,
  History,
  Loader2,
  Megaphone,
  Rss,
} from "lucide-react";

import { API_BASE, api, errorMessage } from "@/lib/api";
import { safeHttpUrl } from "@/lib/safe-url";
import type {
  StatusDailyBucket,
  StatusIncident,
  StatusPage as StatusPageData,
} from "@/lib/types";

const DEFAULT_BRAND = "#10b981";

function fmtDateTime(iso: string): string {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function bucketTooltip(bucket: StatusDailyBucket): string {
  if (bucket.checks === 0) return `${bucket.date}: no checks`;
  const pct = Math.round(((bucket.checks - bucket.downs) / bucket.checks) * 1000) / 10;
  return `${bucket.date}: ${pct}% uptime (${bucket.checks} checks, ${bucket.downs} down)`;
}

function bucketColor(status: string, brand: string): string {
  if (status === "up") return brand;
  if (status === "degraded") return "#f59e0b"; // amber-500
  if (status === "down") return "#f43f5e"; // rose-500
  return "#27272a"; // zinc-800
}

/**
 * Source label for a public incident (issue #174): the monitor name, or —
 * for heartbeat incidents, which carry no monitor — the resolved heartbeat
 * name, falling back to a generic label when neither is set (matches the
 * history page's "Heartbeat" fallback).
 */
function incidentSourceName(inc: StatusIncident): string {
  return inc.monitor_name ?? inc.heartbeat_name ?? "Heartbeat";
}

export default function StatusPage() {
  const params = useParams<{ slug: string }>();
  const slug = params.slug;
  const [data, setData] = useState<StatusPageData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Subscribe form state
  const [subEmail, setSubEmail] = useState("");
  const [subState, setSubState] = useState<"idle" | "saving" | "done" | "error">("idle");
  const [subMessage, setSubMessage] = useState<string | null>(null);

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

  async function handleSubscribe(e: FormEvent) {
    e.preventDefault();
    if (!slug || !subEmail.trim()) return;
    setSubState("saving");
    setSubMessage(null);
    try {
      const res = await api.subscribeStatus(slug, subEmail.trim());
      setSubState("done");
      setSubMessage(res.message);
      setSubEmail("");
    } catch (err) {
      setSubState("error");
      setSubMessage(errorMessage(err));
    }
  }

  // Brand accent (validated 6-digit hex on the backend, so `${brand}1a`
  // style alpha suffixes are safe).
  const brand = data?.brand_color || DEFAULT_BRAND;
  // Defensive: render the logo only for an absolute http(s) URL (#132). The
  // API validates logo_url on write, but this is the public, unauthenticated
  // status page and rows stored before that validation may still carry
  // data:/file:/scheme-relative values, which would be loaded in every
  // visitor's browser. Anything else falls through to the monogram below.
  const logoHref = safeHttpUrl(data?.logo_url);

  return (
    <div className="min-h-screen">
      {/* Header */}
      <header className="border-b border-zinc-800">
        <div className="mx-auto flex h-14 max-w-3xl items-center justify-between px-4">
          <Link href="/" className="flex items-center gap-2 text-sm font-semibold">
            {logoHref ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={logoHref}
                alt=""
                className="h-7 w-7 rounded-md object-contain"
              />
            ) : (
              <span
                className="flex h-7 w-7 items-center justify-center rounded-md"
                style={{ backgroundColor: `${brand}26`, color: brand }}
              >
                <Activity className="h-3.5 w-3.5" />
              </span>
            )}
            {data?.org_name ?? "PulseGrid"}
          </Link>
          <div className="flex items-center gap-3">
            <span className="text-xs text-zinc-500">Public status page</span>
            {/* V11.4: incident history & uptime calendar archive. */}
            <Link
              href={`/status/${slug}/history`}
              className="flex items-center gap-1 text-xs text-zinc-500 transition hover:text-zinc-300"
              title="Incident history & uptime calendar"
            >
              <History className="h-3.5 w-3.5" />
              History
            </Link>
            {/* V4.4: RSS 2.0 feed of incidents & published postmortems. */}
            <a
              href={`${API_BASE}/status/${slug}/feed.xml`}
              className="flex items-center gap-1 text-xs text-zinc-500 transition hover:text-zinc-300"
              title="RSS feed — subscribe with your feed reader"
            >
              <Rss className="h-3.5 w-3.5" />
              RSS
            </a>
          </div>
        </div>
      </header>

      {/* Announcement banner (org-settable, V3.3) */}
      {data?.announcement_banner ? (
        <div
          className="border-b px-4 py-2.5"
          style={{
            borderColor: `${brand}4d`,
            backgroundColor: `${brand}1a`,
          }}
        >
          <div className="mx-auto flex max-w-3xl items-start gap-2">
            <Megaphone className="mt-0.5 h-3.5 w-3.5 shrink-0" style={{ color: brand }} />
            <p className="text-xs" style={{ color: brand }}>
              {data.announcement_banner}
            </p>
          </div>
        </div>
      ) : null}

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
                        {incidentSourceName(inc)} · started{" "}
                        {fmtDateTime(inc.started_at)} ·{" "}
                        <span className="capitalize">{inc.status}</span>
                      </p>
                    </li>
                  ))}
                </ul>
              </div>
            ) : (
              <div
                className="rounded-xl border p-5"
                style={{
                  borderColor: `${brand}4d`,
                  backgroundColor: `${brand}1a`,
                }}
              >
                <div className="flex items-center gap-3">
                  <span className="relative flex h-3 w-3">
                    <span
                      className="absolute inline-flex h-full w-full animate-ping rounded-full opacity-60"
                      style={{ backgroundColor: brand }}
                    />
                    <span
                      className="relative inline-flex h-3 w-3 rounded-full"
                      style={{ backgroundColor: brand }}
                    />
                  </span>
                  <p
                    className="text-sm font-semibold"
                    style={{ color: brand }}
                  >
                    All systems operational
                  </p>
                </div>
              </div>
            )}

            {/* Scheduled maintenance (V13.2) — hidden when empty */}
            {(data.upcoming_maintenance ?? []).length > 0 ? (
              <section>
                <h2 className="mb-3 flex items-center gap-2 text-sm font-semibold">
                  <CalendarClock className="h-4 w-4" style={{ color: brand }} />
                  Scheduled maintenance
                  {/* V13.3: public RFC 5545 calendar feed (nginx pretty URL). */}
                  <a
                    href={`/status/${slug}/maintenance.ics`}
                    className="ml-auto flex items-center gap-1 text-xs font-normal text-zinc-500 transition hover:text-zinc-300"
                    title="Subscribe with your calendar app — RFC 5545 .ics feed"
                  >
                    <CalendarPlus className="h-3.5 w-3.5" />
                    Add to calendar (.ics)
                  </a>
                </h2>
                <div className="space-y-2">
                  {data.upcoming_maintenance.map((mw) => {
                    const active = new Date(mw.starts_at).getTime() <= Date.now();
                    return (
                      <div
                        key={mw.id}
                        className="rounded-xl border border-amber-500/30 bg-amber-500/5 p-4"
                      >
                        <div className="flex items-center justify-between gap-3">
                          <p className="text-sm font-medium text-zinc-100">
                            {mw.title}
                          </p>
                          <span className="shrink-0 rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-400">
                            {active ? "In progress" : "Scheduled"}
                          </span>
                        </div>
                        <p className="mt-0.5 text-xs text-zinc-500">
                          {fmtDateTime(mw.starts_at)} → {fmtDateTime(mw.ends_at)} ·{" "}
                          {mw.monitor_name ?? "All monitors"}
                          {mw.is_recurring ? " · recurring" : ""}
                        </p>
                      </div>
                    );
                  })}
                </div>
              </section>
            ) : null}

            {/* Monitors with 90-day uptime strips */}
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
                                : m.last_status === "degraded"
                                  ? "Degraded"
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
                      {/* 90-day daily uptime strip (hover for details) */}
                      <div className="mt-3 flex gap-px" title="Last 90 days">
                        {(m.daily_buckets ?? []).map((b) => (
                          <span
                            key={b.date}
                            title={bucketTooltip(b)}
                            className="h-6 flex-1 rounded-[1px]"
                            style={{ backgroundColor: bucketColor(b.status, brand) }}
                          />
                        ))}
                      </div>
                      <p className="mt-1.5 text-[10px] text-zinc-600">
                        90 days ago — today
                      </p>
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
                          Incident started — {incidentSourceName(inc)} —{" "}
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
                        {incidentSourceName(inc)}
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

            {/* Published postmortems (V4.4) */}
            {(data.postmortems ?? []).length > 0 ? (
              <section>
                <h2 className="mb-3 text-sm font-semibold">Postmortems</h2>
                <div className="space-y-2">
                  {(data.postmortems ?? []).map((pm) => (
                    <div
                      key={pm.id}
                      className="rounded-xl border border-zinc-800 bg-zinc-900 p-4"
                    >
                      <div className="flex items-center justify-between gap-3">
                        <p className="text-sm font-medium text-zinc-100">
                          {pm.incident_title}
                        </p>
                        <span className="shrink-0 rounded bg-zinc-800 px-2 py-0.5 text-[11px] font-medium uppercase text-zinc-400">
                          {pm.severity}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-zinc-500">
                        Published
                        {pm.published_at ? ` ${fmtDateTime(pm.published_at)}` : ""}
                      </p>
                      {pm.summary ? (
                        <p className="mt-3 whitespace-pre-line text-xs leading-relaxed text-zinc-400">
                          {pm.summary}
                        </p>
                      ) : null}
                      {pm.root_cause ? (
                        <p className="mt-2 text-xs leading-relaxed text-zinc-500">
                          <span className="font-medium text-zinc-400">
                            Root cause:
                          </span>{" "}
                          {pm.root_cause}
                        </p>
                      ) : null}
                      {pm.action_items.length > 0 ? (
                        <ul className="mt-3 space-y-1">
                          {pm.action_items.map((item, idx) => (
                            <li
                              key={idx}
                              className="flex items-start gap-2 text-xs text-zinc-400"
                            >
                              <span className="shrink-0">
                                {item.done ? "☑" : "☐"}
                              </span>
                              <span>
                                {item.title}
                                {item.owner ? ` — ${item.owner}` : ""}
                              </span>
                            </li>
                          ))}
                        </ul>
                      ) : null}
                    </div>
                  ))}
                </div>
              </section>
            ) : null}

            {/* Subscribe to updates (V3.3) */}
            <section className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
              <div className="flex items-center gap-2">
                <Bell className="h-4 w-4" style={{ color: brand }} />
                <h2 className="text-sm font-semibold">Subscribe to updates</h2>
              </div>
              <p className="mt-1 text-xs text-zinc-500">
                Get emailed when incidents open or resolve. No account needed.
              </p>
              <form onSubmit={handleSubscribe} className="mt-3 flex gap-2">
                <input
                  type="email"
                  required
                  value={subEmail}
                  onChange={(e) => {
                    setSubEmail(e.target.value);
                    if (subState !== "idle") setSubState("idle");
                  }}
                  placeholder="you@example.com"
                  className="min-w-0 flex-1 rounded-lg border border-zinc-700 bg-zinc-950 px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-600 focus:outline-none"
                />
                <button
                  type="submit"
                  disabled={subState === "saving"}
                  className="flex shrink-0 items-center gap-1.5 rounded-lg px-4 py-2 text-sm font-semibold text-zinc-950 disabled:opacity-60"
                  style={{ backgroundColor: brand }}
                >
                  {subState === "saving" ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Bell className="h-3.5 w-3.5" />
                  )}
                  Subscribe
                </button>
              </form>
              {subMessage ? (
                <p
                  className={`mt-2 flex items-center gap-1.5 text-xs ${
                    subState === "error" ? "text-rose-400" : "text-emerald-400"
                  }`}
                >
                  {subState !== "error" && <Check className="h-3.5 w-3.5" />}
                  {subMessage}
                </p>
              ) : null}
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