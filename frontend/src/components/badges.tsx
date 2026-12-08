import type { IncidentSeverity, IncidentStatus } from "@/lib/types";

export function StatusBadge({ status }: { status: string | null }) {
  const map: Record<string, { label: string; cls: string; dot: string }> = {
    up: {
      label: "UP",
      cls: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
      dot: "bg-emerald-400",
    },
    down: {
      label: "DOWN",
      cls: "border-rose-500/30 bg-rose-500/10 text-rose-400",
      dot: "bg-rose-400",
    },
    degraded: {
      label: "DEGRADED",
      cls: "border-amber-500/30 bg-amber-500/10 text-amber-400",
      dot: "bg-amber-400",
    },
  };
  const s = map[status ?? ""] ?? {
    label: "PENDING",
    cls: "border-zinc-700 bg-zinc-500/10 text-zinc-400",
    dot: "bg-zinc-500",
  };
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-semibold tracking-wide ${s.cls}`}
    >
      <span className={`h-1.5 w-1.5 rounded-full ${s.dot}`} />
      {s.label}
    </span>
  );
}

export function SeverityBadge({ severity }: { severity: IncidentSeverity }) {
  const map: Record<IncidentSeverity, string> = {
    critical: "border-rose-500/30 bg-rose-500/10 text-rose-400",
    major: "border-amber-500/30 bg-amber-500/10 text-amber-400",
    minor: "border-sky-500/30 bg-sky-500/10 text-sky-400",
  };
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide ${map[severity]}`}
    >
      {severity}
    </span>
  );
}

const INCIDENT_STATUS_CLS: Record<IncidentStatus, string> = {
  investigating: "border-rose-500/30 bg-rose-500/10 text-rose-400",
  identified: "border-amber-500/30 bg-amber-500/10 text-amber-400",
  monitoring: "border-sky-500/30 bg-sky-500/10 text-sky-400",
  resolved: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
};

export function IncidentStatusBadge({ status }: { status: IncidentStatus }) {
  return (
    <span
      className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold capitalize tracking-wide ${INCIDENT_STATUS_CLS[status]}`}
    >
      {status}
    </span>
  );
}

/** V12.2: marks an incident opened while an upstream dependency was down —
 *  alerts, webhooks and remediation were skipped for it (collateral failure). */
export function SuppressedBadge() {
  return (
    <span
      title="Opened while an upstream dependency was down — alerts, webhooks and remediation were skipped (cascade suppression)."
      className="inline-flex items-center rounded-full border border-violet-500/30 bg-violet-500/10 px-2 py-0.5 text-[11px] font-semibold uppercase tracking-wide text-violet-400"
    >
      Suppressed
    </span>
  );
}