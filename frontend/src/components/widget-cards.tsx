"use client";

import type { ReactNode } from "react";
import { AlertTriangle, Layers, Target } from "lucide-react";

import type { WidgetData } from "@/lib/types";

/**
 * Widget cards for custom dashboards (V6.4).
 *
 * The `/dashboard/views` page and the public `/d/[token]` page both render
 * the same `WidgetData` payloads from `GET /dashboards/{id}/data` and
 * `GET /public/dashboards/{token}`, so the rendering lives here once.
 * Everything is read through the small defensive accessors below: the JSON
 * blobs come from the wire, so a missing or wrong-typed field must never
 * take down the whole page.
 */

function num(value: unknown): number | null {
  return typeof value === "number" && Number.isFinite(value) ? value : null;
}

function str(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function records(value: unknown): Record<string, unknown>[] {
  if (!Array.isArray(value)) return [];
  return value.filter((item): item is Record<string, unknown> =>
    typeof item === "object" && item !== null
  );
}

function fmtNum(value: unknown): string {
  const n = num(value);
  return n === null ? "—" : String(n);
}

/** Uptime percentages arrive rounded to 2 decimals (or null with no data). */
function fmtPct(value: unknown): string {
  const n = num(value);
  return n === null ? "—" : `${n}%`;
}

function fmtDateTime(value: unknown): string {
  const iso = str(value);
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function uptimeColor(pct: number | null): string {
  if (pct === null) return "text-zinc-500";
  if (pct >= 99) return "text-emerald-400";
  if (pct >= 95) return "text-amber-400";
  return "text-rose-400";
}

const SEVERITY_CLS: Record<string, string> = {
  critical: "border-rose-500/40 bg-rose-500/10 text-rose-400",
  major: "border-amber-500/40 bg-amber-500/10 text-amber-400",
  minor: "border-sky-500/40 bg-sky-500/10 text-sky-400",
};

const SLO_STATUS_CLS: Record<string, string> = {
  healthy: "border-emerald-500/40 bg-emerald-500/10 text-emerald-400",
  warning: "border-amber-500/40 bg-amber-500/10 text-amber-400",
  exhausted: "border-rose-500/40 bg-rose-500/10 text-rose-400",
};

const FALLBACK_GROUP_COLOR = "#3b82f6";

function Card({
  title,
  icon,
  children,
}: {
  title: string;
  icon?: ReactNode;
  children: ReactNode;
}) {
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
      <h3 className="flex items-center gap-2 text-xs font-semibold uppercase tracking-wider text-zinc-500">
        {icon}
        {title}
      </h3>
      <div className="mt-3">{children}</div>
    </div>
  );
}

function Stat({ label, value, cls }: { label: string; value: unknown; cls: string }) {
  return (
    <div className="rounded-lg bg-zinc-950/60 px-2 py-2 text-center">
      <p className={`text-lg font-semibold ${cls}`}>{fmtNum(value)}</p>
      <p className="text-[10px] uppercase tracking-wider text-zinc-600">{label}</p>
    </div>
  );
}

function UptimeBody({ data }: { data: Record<string, unknown> }) {
  const pct = num(data.uptime_pct_24h);
  return (
    <div>
      <p className={`text-3xl font-semibold tracking-tight ${uptimeColor(pct)}`}>
        {pct === null ? "—" : `${pct}%`}
      </p>
      <p className="mt-0.5 text-xs text-zinc-500">
        24h uptime · {fmtNum(data.checks_24h)} checks · {fmtNum(data.total_monitors)}{" "}
        monitors
      </p>
      <div className="mt-4 grid grid-cols-3 gap-2">
        <Stat label="up" value={data.up_monitors} cls="text-emerald-400" />
        <Stat label="degraded" value={data.degraded_monitors} cls="text-amber-400" />
        <Stat label="down" value={data.down_monitors} cls="text-rose-400" />
      </div>
    </div>
  );
}

function IncidentsBody({ data }: { data: Record<string, unknown> }) {
  const bySeverity =
    typeof data.by_severity === "object" && data.by_severity !== null
      ? (data.by_severity as Record<string, unknown>)
      : {};
  const incidents = records(data.incidents).slice(0, 5);
  return (
    <div>
      <p className="text-3xl font-semibold tracking-tight text-zinc-100">
        {fmtNum(data.open_count)}
      </p>
      <p className="mt-0.5 text-xs text-zinc-500">open incidents</p>
      <div className="mt-3 flex flex-wrap gap-1.5">
        {(["critical", "major", "minor"] as const).map((severity) => (
          <span
            key={severity}
            className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${SEVERITY_CLS[severity]}`}
          >
            {severity} {fmtNum(bySeverity[severity])}
          </span>
        ))}
      </div>
      {incidents.length > 0 ? (
        <ul className="mt-3 space-y-1.5">
          {incidents.map((incident, index) => (
            <li
              key={num(incident.id) ?? index}
              className="flex items-center gap-2 rounded-lg bg-zinc-950/60 px-3 py-2"
            >
              <span className="min-w-0 flex-1 truncate text-sm text-zinc-200">
                {str(incident.title) || "Untitled incident"}
              </span>
              <span className="shrink-0 text-[10px] uppercase tracking-wider text-zinc-500">
                {fmtDateTime(incident.started_at)}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mt-3 text-xs text-zinc-600">No open incidents.</p>
      )}
    </div>
  );
}

function SloBody({ data }: { data: Record<string, unknown> }) {
  const slos = records(data.slos);
  return (
    <div>
      <div className="flex flex-wrap gap-4 text-xs">
        <span className="text-emerald-400">{fmtNum(data.healthy)} healthy</span>
        <span className="text-amber-400">{fmtNum(data.warning)} warning</span>
        <span className="text-rose-400">{fmtNum(data.exhausted)} exhausted</span>
      </div>
      {slos.length === 0 ? (
        <p className="mt-3 text-xs text-zinc-600">No SLOs configured.</p>
      ) : (
        <ul className="mt-3 space-y-2">
          {slos.map((slo, index) => {
            const status = str(slo.status);
            const monitorName = str(slo.monitor_name);
            return (
              <li
                key={num(slo.id) ?? index}
                className="flex items-center gap-3 rounded-lg bg-zinc-950/60 px-3 py-2"
              >
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm text-zinc-100">
                    {str(slo.name) || `SLO #${num(slo.id) ?? index + 1}`}
                  </p>
                  <p className="truncate text-xs text-zinc-500">
                    {monitorName ? `${monitorName} · ` : ""}
                    target {fmtNum(slo.target_pct)}% · uptime{" "}
                    {fmtPct(slo.current_uptime_pct)} · budget{" "}
                    {fmtNum(slo.error_budget_remaining_pct)}% left
                  </p>
                </div>
                <span
                  className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${
                    SLO_STATUS_CLS[status] ?? "border-zinc-700 text-zinc-400"
                  }`}
                >
                  {status || "unknown"}
                </span>
              </li>
            );
          })}
        </ul>
      )}
    </div>
  );
}

function GroupsBody({ data }: { data: Record<string, unknown> }) {
  const groups = records(data.groups);
  const ungrouped = num(data.ungrouped_monitors);
  return (
    <div>
      {groups.length === 0 ? (
        <p className="text-xs text-zinc-600">No groups configured.</p>
      ) : (
        <ul className="space-y-2">
          {groups.map((group, index) => (
            <li
              key={num(group.id) ?? index}
              className="flex items-center gap-3 rounded-lg bg-zinc-950/60 px-3 py-2"
            >
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-full"
                style={{ backgroundColor: str(group.color) || FALLBACK_GROUP_COLOR }}
              />
              <p className="min-w-0 flex-1 truncate text-sm text-zinc-100">
                {str(group.name) || "Untitled group"}
              </p>
              <p className="shrink-0 text-xs text-zinc-500">
                {fmtNum(group.total)} monitors ·{" "}
                <span className="text-emerald-400">{fmtNum(group.up)} up</span> ·{" "}
                <span className="text-amber-400">{fmtNum(group.degraded)} degraded</span>{" "}
                · <span className="text-rose-400">{fmtNum(group.down)} down</span>
              </p>
            </li>
          ))}
        </ul>
      )}
      {ungrouped !== null && ungrouped > 0 ? (
        <p className="mt-3 text-xs text-zinc-600">
          {ungrouped} ungrouped monitor{ungrouped === 1 ? "" : "s"}
        </p>
      ) : null}
    </div>
  );
}

/** One widget card. Unknown types render a placeholder instead of throwing. */
export function WidgetCard({ widget }: { widget: WidgetData }) {
  const data =
    typeof widget.data === "object" && widget.data !== null ? widget.data : {};
  let body: ReactNode;
  let icon: ReactNode;
  switch (widget.type) {
    case "uptime_summary":
      body = <UptimeBody data={data} />;
      break;
    case "open_incidents":
      body = <IncidentsBody data={data} />;
      icon = <AlertTriangle className="h-3.5 w-3.5" />;
      break;
    case "slo_summary":
      body = <SloBody data={data} />;
      icon = <Target className="h-3.5 w-3.5" />;
      break;
    case "monitor_group_status":
      body = <GroupsBody data={data} />;
      icon = <Layers className="h-3.5 w-3.5" />;
      break;
    default:
      body = <p className="text-xs text-zinc-600">Unknown widget type.</p>;
      break;
  }
  return (
    <Card title={widget.title || widget.type} icon={icon}>
      {body}
    </Card>
  );
}

/** Responsive grid of widget cards, shared by the private and public views. */
export function WidgetGrid({
  widgets,
  emptyText = "No widgets on this dashboard.",
}: {
  widgets: WidgetData[];
  emptyText?: string;
}) {
  if (widgets.length === 0) {
    return (
      <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-16 text-center">
        <p className="text-sm text-zinc-400">{emptyText}</p>
      </div>
    );
  }
  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {widgets.map((widget, index) => (
        <WidgetCard key={`${widget.type}-${index}`} widget={widget} />
      ))}
    </div>
  );
}