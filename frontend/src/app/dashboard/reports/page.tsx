"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  CalendarClock,
  Loader2,
  Mail,
  Newspaper,
  Pencil,
  Play,
  Plus,
  Trash2,
} from "lucide-react";

import { SeverityBadge } from "@/components/badges";
import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { api, errorMessage } from "@/lib/api";
import type {
  IncidentDigest,
  MeResponse,
  ReportCadence,
  ReportDigest,
  ReportRun,
  Briefing,
  BriefingRun,
  ReportType,
  ScheduledReport,
  SloComplianceDigest,
  UptimeSummaryDigest,
} from "@/lib/types";

const CADENCES: ReportCadence[] = ["daily", "weekly", "monthly"];

const REPORT_TYPES: { value: ReportType; label: string; hint: string }[] = [
  {
    value: "uptime_summary",
    label: "Uptime summary",
    hint: "Per-monitor uptime, downtime and incident counts",
  },
  {
    value: "slo_compliance",
    label: "SLO compliance",
    hint: "Each SLO target vs. measured uptime",
  },
  {
    value: "incident_digest",
    label: "Incident digest",
    hint: "Incidents opened in the period, by severity",
  },
];

function fmtDateTime(value: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

/** Trailing window each cadence covers (mirrors the backend constants). */
function periodLabel(cadence: ReportCadence): string {
  if (cadence === "daily") return "last 24h";
  if (cadence === "weekly") return "last 7 days";
  return "last 30 days";
}

interface ReportModalState {
  mode: "create" | "edit";
  /** Set when editing. */
  id?: number;
  name: string;
  cadence: ReportCadence;
  reportType: ReportType;
  /** Comma-separated recipient emails. */
  recipients: string;
}

/** Uptime coloring: emerald ≥99%, amber ≥95%, rose below. */
function uptimeCls(pct: number | null): string {
  if (pct === null) return "text-zinc-600";
  if (pct >= 99) return "text-emerald-400";
  if (pct >= 95) return "text-amber-400";
  return "text-rose-400";
}

/** Renders the stored digest payload of one run. */
function DigestView({
  report,
  run,
}: {
  report: ScheduledReport;
  run: ReportRun;
}) {
  const digest = run.summary;

  if (report.report_type === "uptime_summary") {
    const data = digest as UptimeSummaryDigest;
    return (
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
            <p className="text-lg font-semibold text-zinc-100">
              {data.summary.avg_uptime_percent === null
                ? "—"
                : `${data.summary.avg_uptime_percent}%`}
            </p>
            <p className="text-[11px] text-zinc-500">Average uptime</p>
          </div>
          <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
            <p className="text-lg font-semibold text-zinc-100">
              {data.summary.total_downtime_minutes} min
            </p>
            <p className="text-[11px] text-zinc-500">Est. downtime</p>
          </div>
          <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
            <p className="text-lg font-semibold text-zinc-100">
              {data.summary.total_incidents}
            </p>
            <p className="text-[11px] text-zinc-500">Incidents</p>
          </div>
        </div>
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wide text-zinc-600">
              <th className="py-2 pr-3 font-medium">Monitor</th>
              <th className="px-3 py-2 font-medium">Checks</th>
              <th className="px-3 py-2 font-medium">Uptime</th>
              <th className="px-3 py-2 font-medium">Downtime</th>
              <th className="px-3 py-2 font-medium">Incidents</th>
            </tr>
          </thead>
          <tbody>
            {data.monitors.map((row) => (
              <tr key={row.monitor_id} className="border-b border-zinc-800/60 last:border-0">
                <td className="py-2.5 pr-3 text-zinc-200">{row.name}</td>
                <td className="px-3 py-2.5 text-zinc-400">{row.total_checks}</td>
                <td className={`px-3 py-2.5 font-medium ${uptimeCls(row.uptime_percent)}`}>
                  {row.uptime_percent === null ? "—" : `${row.uptime_percent}%`}
                </td>
                <td className="px-3 py-2.5 text-zinc-400">
                  {row.downtime_minutes} min
                </td>
                <td className="px-3 py-2.5 text-zinc-400">{row.incident_count}</td>
              </tr>
            ))}
            {data.monitors.length === 0 ? (
              <tr>
                <td colSpan={5} className="py-4 text-center text-sm text-zinc-600">
                  No monitors to report on.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    );
  }

  if (report.report_type === "slo_compliance") {
    const data = digest as SloComplianceDigest;
    return (
      <div className="space-y-4">
        <div className="grid gap-3 sm:grid-cols-3">
          <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
            <p className="text-lg font-semibold text-zinc-100">
              {data.summary.slo_count}
            </p>
            <p className="text-[11px] text-zinc-500">SLOs</p>
          </div>
          <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
            <p className="text-lg font-semibold text-emerald-400">
              {data.summary.met_count}
            </p>
            <p className="text-[11px] text-zinc-500">Targets met</p>
          </div>
          <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
            <p className="text-lg font-semibold text-zinc-100">
              {data.summary.compliance_rate === null
                ? "—"
                : `${data.summary.compliance_rate}%`}
            </p>
            <p className="text-[11px] text-zinc-500">Compliance rate</p>
          </div>
        </div>
        <table className="w-full text-left text-sm">
          <thead>
            <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wide text-zinc-600">
              <th className="py-2 pr-3 font-medium">SLO</th>
              <th className="px-3 py-2 font-medium">Target</th>
              <th className="px-3 py-2 font-medium">Measured</th>
              <th className="px-3 py-2 font-medium">Status</th>
            </tr>
          </thead>
          <tbody>
            {data.slos.map((row) => (
              <tr key={row.slo_id} className="border-b border-zinc-800/60 last:border-0">
                <td className="py-2.5 pr-3 text-zinc-200">{row.name}</td>
                <td className="px-3 py-2.5 text-zinc-400">{row.target_pct}%</td>
                <td className={`px-3 py-2.5 font-medium ${uptimeCls(row.uptime_percent)}`}>
                  {row.uptime_percent === null ? "—" : `${row.uptime_percent}%`}
                </td>
                <td className="px-3 py-2.5">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                      row.met
                        ? "bg-emerald-500/10 text-emerald-400"
                        : "bg-rose-500/10 text-rose-400"
                    }`}
                  >
                    {row.met ? "Met" : "Missed"}
                  </span>
                </td>
              </tr>
            ))}
            {data.slos.length === 0 ? (
              <tr>
                <td colSpan={4} className="py-4 text-center text-sm text-zinc-600">
                  No SLO targets defined.
                </td>
              </tr>
            ) : null}
          </tbody>
        </table>
      </div>
    );
  }

  const data = digest as IncidentDigest;
  return (
    <div className="space-y-4">
      <div className="grid gap-3 sm:grid-cols-4">
        <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
          <p className="text-lg font-semibold text-zinc-100">
            {data.summary.total_incidents}
          </p>
          <p className="text-[11px] text-zinc-500">Total</p>
        </div>
        <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
          <p className="text-lg font-semibold text-rose-400">
            {data.summary.open}
          </p>
          <p className="text-[11px] text-zinc-500">Open</p>
        </div>
        <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
          <p className="text-lg font-semibold text-emerald-400">
            {data.summary.resolved}
          </p>
          <p className="text-[11px] text-zinc-500">Resolved</p>
        </div>
        <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
          <p className="text-lg font-semibold text-zinc-100">
            {data.summary.by_severity.critical} / {data.summary.by_severity.major}{" "}
            / {data.summary.by_severity.minor}
          </p>
          <p className="text-[11px] text-zinc-500">Critical / major / minor</p>
        </div>
      </div>
      <div className="divide-y divide-zinc-800/60">
        {data.incidents.map((inc) => (
          <div key={inc.id} className="flex items-center justify-between gap-3 py-2.5">
            <div className="flex min-w-0 items-center gap-2.5">
              <SeverityBadge severity={inc.severity} />
              <p className="truncate text-sm text-zinc-200">{inc.title}</p>
            </div>
            <p className="shrink-0 text-[11px] text-zinc-500">
              {inc.status === "resolved" ? "resolved" : "open"} ·{" "}
              {fmtDateTime(inc.started_at)}
            </p>
          </div>
        ))}
        {data.incidents.length === 0 ? (
          <p className="py-4 text-center text-sm text-zinc-600">
            No incidents in this period. 🎉
          </p>
        ) : null}
      </div>
    </div>
  );
}

export default function ReportsPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [reports, setReports] = useState<ScheduledReport[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [reportModal, setReportModal] = useState<ReportModalState | null>(null);
  // Report whose runs panel is expanded, plus the loaded runs.
  const [runsFor, setRunsFor] = useState<number | null>(null);
  const [runs, setRuns] = useState<ReportRun[]>([]);
  const [runsLoading, setRunsLoading] = useState(false);
  // Run whose digest is being inspected.
  const [viewingRun, setViewingRun] = useState<{
    report: ScheduledReport;
    run: ReportRun;
  } | null>(null);
  // Report the "Run now" action is in flight for.
  const [runningId, setRunningId] = useState<number | null>(null);
  // M7 R0: when the AI-first UI is on, create/edit/delete/run
  // controls are hidden behind a deprecation notice (writes are 410
  // on the backend); the read-only schedule + run-history listing
  // stays visible. A settings fetch failure fails open.
  const [deprecated, setDeprecated] = useState(false);

  // M5: NL-described briefings.
  const [briefings, setBriefings] = useState<Briefing[]>([]);
  const [briefingPrompt, setBriefingPrompt] = useState("");
  const [briefingRecipients, setBriefingRecipients] = useState("");
  const [briefingRuns, setBriefingRuns] = useState<Record<number, BriefingRun[]>>({});
  const [generatingId, setGeneratingId] = useState<number | null>(null);

  // Only owners/admins may manage reports (backend 403s members).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const refresh = useCallback(async () => {
    const list = await api.listScheduledReports();
    setReports(list);
  }, []);

  useEffect(() => {
    let cancelled = false;
    api
      .getAiSettings()
      .then((settings) => {
        if (!cancelled) setDeprecated(isAiFirstUiEnabled(settings));
      })
      .catch(() => {
        // Settings fetch failure fails open: keep the legacy controls.
        if (!cancelled) setDeprecated(false);
      });
    api
      .listBriefings()
      .then((list) => {
        if (!cancelled) setBriefings(list);
      })
      .catch(() => {
        if (!cancelled) setBriefings([]);
      });
    Promise.all([api.me(), refresh()])
      .then(([meResp]) => {
        if (!cancelled) setMe(meResp);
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
  }, [refresh]);

  function openCreate() {
    setReportModal({
      mode: "create",
      name: "",
      cadence: "weekly",
      reportType: "uptime_summary",
      recipients: "",
    });
  }

  function openEdit(report: ScheduledReport) {
    setReportModal({
      mode: "edit",
      id: report.id,
      name: report.name,
      cadence: report.cadence,
      reportType: report.report_type,
      recipients: report.recipients.join(", "),
    });
  }

  /** Parse the comma-separated recipients field; null when invalid. */
  function parseRecipients(raw: string): string[] | null {
    const parts = raw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    const emailRe = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
    if (parts.some((p) => !emailRe.test(p))) return null;
    return parts;
  }

  /** Create or patch the report in the modal, then refresh. */
  async function saveReport(e: React.FormEvent) {
    e.preventDefault();
    if (!reportModal) return;
    const name = reportModal.name.trim();
    if (!name) {
      setError("Name is required.");
      return;
    }
    const recipients = parseRecipients(reportModal.recipients);
    if (recipients === null) {
      setError("Recipients must be comma-separated email addresses.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (reportModal.mode === "create") {
        await api.createScheduledReport({
          name,
          cadence: reportModal.cadence,
          report_type: reportModal.reportType,
          recipients,
        });
      } else if (reportModal.id !== undefined) {
        await api.patchScheduledReport(reportModal.id, {
          name,
          cadence: reportModal.cadence,
          report_type: reportModal.reportType,
          recipients,
        });
      }
      await refresh();
      setReportModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function toggleActive(report: ScheduledReport) {
    setBusy(true);
    setError(null);
    try {
      await api.patchScheduledReport(report.id, { is_active: !report.is_active });
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteReport(report: ScheduledReport) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteScheduledReport(report.id);
      if (runsFor === report.id) {
        setRunsFor(null);
        setRuns([]);
      }
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Trigger an on-demand run and open the fresh digest. */
  async function runNow(report: ScheduledReport) {
    setRunningId(report.id);
    setError(null);
    try {
      const run = await api.runScheduledReport(report.id);
      await refresh();
      setViewingRun({ report, run });
      if (runsFor === report.id) await loadRuns(report.id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRunningId(null);
    }
  }

  async function loadRuns(reportId: number) {
    setRunsLoading(true);
    try {
      setRuns(await api.listReportRuns(reportId));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRunsLoading(false);
    }
  }

  async function toggleRuns(report: ScheduledReport) {
    if (runsFor === report.id) {
      setRunsFor(null);
      setRuns([]);
      return;
    }
    setRunsFor(report.id);
    setRuns([]);
    await loadRuns(report.id);
  }

  /** M5: create a briefing from a natural-language prompt. */
  async function createBriefing(e: React.FormEvent) {
    e.preventDefault();
    const prompt = briefingPrompt.trim();
    if (!prompt) return;
    setBusy(true);
    setError(null);
    try {
      const recipients = parseRecipients(briefingRecipients);
      const created = await api.createBriefing({
        prompt,
        ...(recipients ? { recipients } : {}),
      });
      setBriefings((prev) => [created, ...prev]);
      setBriefingPrompt("");
      setBriefingRecipients("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** M5: generate a briefing run into report_runs and refresh its runs. */
  async function generateBriefingRun(briefing: Briefing) {
    setGeneratingId(briefing.id);
    setError(null);
    try {
      await api.generateBriefing(briefing.id);
      const runs = await api.listBriefingRuns(briefing.id);
      setBriefingRuns((prev) => ({ ...prev, [briefing.id]: runs }));
      setBriefings((prev) =>
        prev.map((b) =>
          b.id === briefing.id ? { ...b, last_generated_at: new Date().toISOString() } : b
        )
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setGeneratingId(null);
    }
  }

  /** M5: show generated runs for a briefing (loaded lazily). */
  async function toggleBriefingRuns(briefing: Briefing) {
    if (briefingRuns[briefing.id]) {
      setBriefingRuns((prev) => {
        const next = { ...prev };
        delete next[briefing.id];
        return next;
      });
      return;
    }
    setError(null);
    try {
      const runs = await api.listBriefingRuns(briefing.id);
      setBriefingRuns((prev) => ({ ...prev, [briefing.id]: runs }));
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  /** M5: delete a briefing. */
  async function deleteBriefing(briefing: Briefing) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteBriefing(briefing.id);
      setBriefings((prev) => prev.filter((b) => b.id !== briefing.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Reports</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Scheduled executive digests — uptime, SLO compliance and incident
            summaries for your team.
          </p>
        </div>
        {isWriter && !loading && !deprecated ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New report
          </button>
        ) : null}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Scheduled reports are deprecated and read-only.</p>
          <p className="mt-2 text-amber-100/80">
            Describe the cadence and report type in plain language with AI
            briefings instead of creating, editing, deleting, or running
            scheduled reports manually. Existing schedules remain readable
            and keep firing until the API is removed — no data is deleted
            by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard/reports#ai-briefings"
              className="inline-flex items-center gap-1.5 rounded-lg bg-amber-400 px-3 py-1.5 font-medium text-zinc-950 transition hover:bg-amber-300"
            >
              Create an AI briefing
            </Link>
          </p>
        </div>
      ) : null}

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading reports…
        </div>
      ) : reports.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-6 py-16 text-center">
          <Newspaper className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm font-medium text-zinc-300">
            No scheduled reports yet
          </p>
          <p className="mt-1 text-sm text-zinc-500">
            {deprecated
              ? "New schedules are created as AI briefings instead."
              : "Create one to generate an executive digest on a daily, weekly or monthly cadence."}
          </p>
          {isWriter && !deprecated ? (
            <button onClick={openCreate} className={`${primaryBtnCls} mx-auto mt-4`}>
              <Plus className="h-4 w-4" />
              New report
            </button>
          ) : null}
        </div>
      ) : (
        <div className="space-y-3">
          {reports.map((report) => {
            const typeLabel =
              REPORT_TYPES.find((t) => t.value === report.report_type)?.label ??
              report.report_type;
            return (
              <div
                key={report.id}
                className="rounded-xl border border-zinc-800 bg-zinc-900"
              >
                <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2.5">
                      <p className="truncate text-sm font-medium text-zinc-100">
                        {report.name}
                      </p>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          report.is_active
                            ? "bg-emerald-500/10 text-emerald-400"
                            : "bg-zinc-800 text-zinc-500"
                        }`}
                      >
                        {report.is_active ? "Active" : "Paused"}
                      </span>
                    </div>
                    <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-zinc-500">
                      <span className="inline-flex items-center gap-1">
                        <CalendarClock className="h-3.5 w-3.5" />
                        {report.cadence} · {periodLabel(report.cadence)}
                      </span>
                      <span>{typeLabel}</span>
                      {report.recipients.length > 0 ? (
                        <span className="inline-flex items-center gap-1">
                          <Mail className="h-3.5 w-3.5" />
                          {report.recipients.join(", ")}
                        </span>
                      ) : null}
                      <span>
                        Last sent: {fmtDateTime(report.last_sent_at)}
                      </span>
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <button
                      onClick={() => void toggleRuns(report)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100"
                    >
                      Runs
                    </button>
                    {isWriter && !deprecated ? (
                      <>
                        <button
                          onClick={() => void runNow(report)}
                          disabled={runningId === report.id || busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-400 transition hover:bg-emerald-500/20 disabled:opacity-50"
                          title={`Compute the ${periodLabel(report.cadence)} digest now`}
                        >
                          {runningId === report.id ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Play className="h-3.5 w-3.5" />
                          )}
                          Run now
                        </button>
                        <button
                          onClick={() => openEdit(report)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                          Edit
                        </button>
                        <button
                          onClick={() => void toggleActive(report)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                        >
                          {report.is_active ? "Pause" : "Resume"}
                        </button>
                        <button
                          onClick={() => void deleteReport(report)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-2.5 py-1 text-xs font-medium text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Delete
                        </button>
                      </>
                    ) : null}
                  </div>
                </div>

                {/* Runs panel */}
                {runsFor === report.id ? (
                  <div className="border-t border-zinc-800 px-5 py-4">
                    {runsLoading ? (
                      <div className="flex items-center gap-2 py-4 text-sm text-zinc-500">
                        <Loader2 className="h-4 w-4 animate-spin" /> Loading runs…
                      </div>
                    ) : runs.length === 0 ? (
                      <p className="py-2 text-sm text-zinc-600">
                        {deprecated
                          ? "No runs yet."
                          : "No runs yet — trigger one with “Run now”."}
                      </p>
                    ) : (
                      <div className="divide-y divide-zinc-800/60">
                        {runs.map((run) => (
                          <button
                            key={run.id}
                            onClick={() => setViewingRun({ report, run })}
                            className="flex w-full items-center justify-between gap-3 py-2.5 text-left transition hover:bg-zinc-800/30"
                          >
                            <div>
                              <p className="text-sm text-zinc-200">
                                {fmtDateTime(run.period_start)} →{" "}
                                {fmtDateTime(run.period_end)}
                              </p>
                              <p className="text-[11px] text-zinc-600">
                                Generated {fmtDateTime(run.created_at)}
                              </p>
                            </div>
                            <span className="shrink-0 rounded-full bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-400">
                              {run.status}
                            </span>
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                ) : null}
              </div>
            );
          })}
        </div>
      )}

      {/* M5: AI briefings — describe a cadence + report type in plain
          language; the prompt is parsed into a spec and generation
          writes report_runs rows via the shared reports engine. */}
      <section id="ai-briefings" className="scroll-mt-24 space-y-3">
        <div className="flex items-baseline justify-between gap-4">
          <h2 className="text-base font-semibold tracking-tight">
            AI briefings
          </h2>
          <p className="text-xs text-zinc-500">
            Describe what you want, e.g. “weekly SLO compliance digest”
          </p>
        </div>
        {isWriter ? (
          <form
            onSubmit={createBriefing}
            className="flex flex-wrap items-end gap-3 rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
          >
            <div className="min-w-64 flex-1">
              <label className={labelCls} htmlFor="briefing-prompt">
                Briefing prompt
              </label>
              <input
                id="briefing-prompt"
                value={briefingPrompt}
                onChange={(e) => setBriefingPrompt(e.target.value)}
                placeholder="Weekly SLO compliance digest"
                maxLength={1000}
                className={inputCls}
              />
            </div>
            <div className="w-64">
              <label className={labelCls} htmlFor="briefing-recipients">
                Recipients (optional, comma-separated)
              </label>
              <input
                id="briefing-recipients"
                value={briefingRecipients}
                onChange={(e) => setBriefingRecipients(e.target.value)}
                placeholder="team@example.com"
                className={inputCls}
              />
            </div>
            <button type="submit" disabled={busy || !briefingPrompt.trim()} className={primaryBtnCls}>
              <Plus className="h-4 w-4" />
              Create briefing
            </button>
          </form>
        ) : null}
        {briefings.length === 0 ? (
          <p className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-6 text-sm text-zinc-500">
            No briefings yet. Briefings replace hand-configured scheduled
            reports with a plain-language description.
          </p>
        ) : (
          <div className="space-y-3">
            {briefings.map((briefing) => {
              const typeLabel =
                REPORT_TYPES.find((t) => t.value === briefing.report_type)
                  ?.label ?? briefing.report_type;
              const runs = briefingRuns[briefing.id];
              return (
                <div
                  key={briefing.id}
                  className="rounded-xl border border-zinc-800 bg-zinc-900"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2.5">
                        <p className="truncate text-sm font-medium text-zinc-100">
                          {briefing.name}
                        </p>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            briefing.is_active
                              ? "bg-emerald-500/10 text-emerald-400"
                              : "bg-zinc-800 text-zinc-500"
                          }`}
                        >
                          {briefing.is_active ? "Active" : "Paused"}
                        </span>
                      </div>
                      <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-zinc-500">
                        <span className="inline-flex items-center gap-1">
                          <CalendarClock className="h-3.5 w-3.5" />
                          {briefing.cadence} · {periodLabel(briefing.cadence)}
                        </span>
                        <span>{typeLabel}</span>
                        {briefing.recipients.length > 0 ? (
                          <span className="inline-flex items-center gap-1">
                            <Mail className="h-3.5 w-3.5" />
                            {briefing.recipients.join(", ")}
                          </span>
                        ) : null}
                        <span>Last generated: {fmtDateTime(briefing.last_generated_at)}</span>
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <button
                        onClick={() => void toggleBriefingRuns(briefing)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100"
                      >
                        Runs
                      </button>
                      {isWriter ? (
                        <>
                          <button
                            onClick={() => void generateBriefingRun(briefing)}
                            disabled={generatingId === briefing.id || busy}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-400 transition hover:bg-emerald-500/20 disabled:opacity-50"
                          >
                            {generatingId === briefing.id ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Play className="h-3.5 w-3.5" />
                            )}
                            Generate
                          </button>
                          <button
                            onClick={() => void deleteBriefing(briefing)}
                            disabled={busy}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        </>
                      ) : null}
                    </div>
                  </div>
                  {runs ? (
                    <div className="border-t border-zinc-800 px-5 py-4">
                      {runs.length === 0 ? (
                        <p className="text-xs text-zinc-500">
                          No runs yet for this briefing.
                        </p>
                      ) : (
                        <ul className="space-y-2">
                          {runs.map((run) => (
                            <li
                              key={run.id}
                              className="flex flex-wrap items-center gap-3 text-xs text-zinc-400"
                            >
                              <span>
                                {fmtDateTime(run.period_start)} →{" "}
                                {fmtDateTime(run.period_end)}
                              </span>
                              <span className="shrink-0 rounded-full bg-emerald-500/10 px-2 py-0.5 text-[11px] font-medium text-emerald-400">
                                {run.status}
                              </span>
                              <span>Generated {fmtDateTime(run.created_at)}</span>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
      </section>

      {/* Create / edit report modal */}
      {reportModal && !deprecated ? (
        <Modal
          title={
            reportModal.mode === "create"
              ? "New scheduled report"
              : "Edit scheduled report"
          }
          onClose={() => setReportModal(null)}
        >
          <form onSubmit={saveReport} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="report-name">
                Name
              </label>
              <input
                id="report-name"
                type="text"
                required
                maxLength={120}
                value={reportModal.name}
                onChange={(e) =>
                  setReportModal({ ...reportModal, name: e.target.value })
                }
                placeholder="Weekly executive digest"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="report-cadence">
                Cadence
              </label>
              <select
                id="report-cadence"
                value={reportModal.cadence}
                onChange={(e) =>
                  setReportModal({
                    ...reportModal,
                    cadence: e.target.value as ReportCadence,
                  })
                }
                className={inputCls}
              >
                {CADENCES.map((c) => (
                  <option key={c} value={c}>
                    {c.charAt(0).toUpperCase() + c.slice(1)} ({periodLabel(c)})
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelCls} htmlFor="report-type">
                Report type
              </label>
              <select
                id="report-type"
                value={reportModal.reportType}
                onChange={(e) =>
                  setReportModal({
                    ...reportModal,
                    reportType: e.target.value as ReportType,
                  })
                }
                className={inputCls}
              >
                {REPORT_TYPES.map((t) => (
                  <option key={t.value} value={t.value}>
                    {t.label} — {t.hint}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className={labelCls} htmlFor="report-recipients">
                Recipients (comma-separated emails)
              </label>
              <input
                id="report-recipients"
                type="text"
                value={reportModal.recipients}
                onChange={(e) =>
                  setReportModal({ ...reportModal, recipients: e.target.value })
                }
                placeholder="ops@company.com, cto@company.com"
                className={inputCls}
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setReportModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {reportModal.mode === "create" ? "Create report" : "Save"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* Digest viewer modal */}
      {viewingRun ? (
        <Modal
          title={`${viewingRun.report.name} — digest`}
          onClose={() => setViewingRun(null)}
        >
          <p className="mb-4 text-xs text-zinc-500">
            Period {fmtDateTime(viewingRun.run.period_start)} →{" "}
            {fmtDateTime(viewingRun.run.period_end)} · generated{" "}
            {fmtDateTime(viewingRun.run.created_at)}
          </p>
          <DigestView report={viewingRun.report} run={viewingRun.run} />
        </Modal>
      ) : null}
    </div>
  );
}