"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ListChecks,
  Loader2,
  Pencil,
  Play,
  Plus,
  Target,
  Trash2,
  Zap,
} from "lucide-react";

import { KpiCard } from "@/components/kpi-card";
import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import Link from "next/link";

import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type {
  ChaosDrill,
  ChaosDrillSummary,
  DrillStatus,
  DrillType,
  MeResponse,
  Service,
} from "@/lib/types";
import { DRILL_STATUSES, DRILL_TYPES } from "@/lib/types";

/** Drill type → display label (falls back to the raw value). */
function drillTypeLabel(type: string): string {
  return DRILL_TYPES.find((t) => t.value === type)?.label ?? type;
}

/** Status → badge classes. */
function statusCls(status: string): string {
  switch (status) {
    case "planned":
      return "bg-zinc-800 text-zinc-400";
    case "running":
      return "bg-sky-500/10 text-sky-400";
    case "completed":
      return "bg-emerald-500/10 text-emerald-400";
    default:
      return "bg-zinc-800 text-zinc-400";
  }
}

function statusLabel(status: string): string {
  return status
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function fmtDateTime(value: string | null): string {
  if (!value) return "—";
  try {
    return parseIso(value).toLocaleString();
  } catch {
    return value;
  }
}

interface DrillModalState {
  mode: "create" | "edit";
  /** Set when editing. */
  id?: number;
  name: string;
  drillType: DrillType;
  /** "" = org-wide (no service). */
  serviceId: string;
  hypothesis: string;
}

export default function ChaosDrillsPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [drills, setDrills] = useState<ChaosDrill[]>([]);
  const [summary, setSummary] = useState<ChaosDrillSummary | null>(null);
  const [services, setServices] = useState<Service[]>([]);
  const [loading, setLoading] = useState(true);
  const [deprecated, setDeprecated] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Status filter (sent to the backend as ?status=).
  const [statusFilter, setStatusFilter] = useState("");
  const [drillModal, setDrillModal] = useState<DrillModalState | null>(null);
  // Complete-exercise modal state.
  const [completeTarget, setCompleteTarget] = useState<ChaosDrill | null>(null);
  const [completePassed, setCompletePassed] = useState(true);
  const [completeNotes, setCompleteNotes] = useState("");

  // Only owners/admins may mutate drills (backend 403s members).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const serviceName = useCallback(
    (id: number | null | undefined) =>
      id == null
        ? null
        : services.find((s) => s.id === id)?.name ?? `Service #${id}`,
    [services]
  );

  const refresh = useCallback(async () => {
    // M7 R1: resolve the deprecation flag before loading rows so the
    // write controls never flash before the notice appears.
    try {
      setDeprecated(isAiFirstUiEnabled(await api.getAiSettings()));
    } catch {
      // Settings fetch failure fails open: keep the legacy controls.
      setDeprecated(false);
    }
    const [list, sum] = await Promise.all([
      api.listChaosDrills(
        statusFilter ? (statusFilter as DrillStatus) : undefined
      ),
      api.getChaosDrillSummary(),
    ]);
    setDrills(list);
    setSummary(sum);
  }, [statusFilter]);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.me(), api.listServices()])
      .then(([meResp, svcList]) => {
        if (cancelled) return;
        setMe(meResp);
        setServices(svcList);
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
  }, []);

  // Re-fetch the board whenever the status filter changes.
  useEffect(() => {
    if (loading) return;
    let cancelled = false;
    refresh().catch((err) => {
      if (!cancelled) setError(errorMessage(err));
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter]);

  function openCreate() {
    setDrillModal({
      mode: "create",
      name: "",
      drillType: "failover",
      serviceId: "",
      hypothesis: "",
    });
  }

  function openEdit(drill: ChaosDrill) {
    setDrillModal({
      mode: "edit",
      id: drill.id,
      name: drill.name,
      drillType: drill.drill_type,
      serviceId: drill.service_id != null ? String(drill.service_id) : "",
      hypothesis: drill.hypothesis ?? "",
    });
  }

  /** Create or patch the drill in the modal, then refresh. */
  async function saveDrill(e: React.FormEvent) {
    e.preventDefault();
    if (!drillModal) return;
    const name = drillModal.name.trim();
    if (!name) {
      setError("Name is required.");
      return;
    }
    const payload = {
      name,
      drill_type: drillModal.drillType,
      service_id: drillModal.serviceId ? Number(drillModal.serviceId) : null,
      hypothesis: drillModal.hypothesis.trim() || null,
    };
    setBusy(true);
    setError(null);
    try {
      if (drillModal.mode === "create") {
        await api.createChaosDrill(payload);
      } else if (drillModal.id !== undefined) {
        await api.patchChaosDrill(drillModal.id, payload);
      }
      await refresh();
      setDrillModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteDrill(drill: ChaosDrill) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteChaosDrill(drill.id);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Begin the exercise: planned → running. */
  async function startDrill(drill: ChaosDrill) {
    setBusy(true);
    setError(null);
    try {
      await api.startChaosDrill(drill.id);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function openComplete(drill: ChaosDrill) {
    setCompleteTarget(drill);
    setCompletePassed(true);
    setCompleteNotes("");
  }

  /** Record the verdict: running → completed. */
  async function submitComplete(e: React.FormEvent) {
    e.preventDefault();
    if (!completeTarget) return;
    setBusy(true);
    setError(null);
    try {
      await api.completeChaosDrill(completeTarget.id, {
        passed: completePassed,
        outcome_notes: completeNotes.trim() || null,
      });
      await refresh();
      setCompleteTarget(null);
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
          <h1 className="text-xl font-semibold tracking-tight">
            Chaos Drills
          </h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Plan chaos / GameDay exercises, run them planned → running →
            completed, and track the pass rate of your resilience hypotheses.
          </p>
        </div>
        {isWriter && !loading && !deprecated ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            Plan drill
          </button>
        ) : null}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">
            Chaos drills are deprecated and read-only.
          </p>
          <p className="mt-2 text-amber-100/80">
            Drills are now proposed by AI with blast-radius
            guardrails. Use the AI agent triage surface instead of
            planning, editing, deleting, starting, or completing
            drills manually. Existing drills remain readable and
            exportable through the API until the API is removed —
            no data is deleted by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard/agent-triage"
              className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Open AI agent triage
            </Link>
          </p>
        </div>
      ) : null}

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {/* KPI summary */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Total Drills"
          value={String(summary?.total ?? 0)}
          sub="everything on the board"
          icon={Zap}
          accent="text-emerald-400"
        />
        <KpiCard
          label="Running"
          value={String(summary?.running ?? 0)}
          sub="exercises in flight"
          icon={Play}
          accent="text-sky-400"
        />
        <KpiCard
          label="Completed"
          value={String(summary?.completed ?? 0)}
          sub={
            summary
              ? `${summary.passed} passed · ${summary.failed} failed`
              : undefined
          }
          icon={ListChecks}
          accent="text-emerald-400"
        />
        <KpiCard
          label="Pass Rate"
          value={
            summary?.pass_rate != null ? `${summary.pass_rate}%` : "—"
          }
          sub="of completed drills"
          icon={Target}
          accent={
            summary?.pass_rate != null && summary.pass_rate < 50
              ? "text-rose-400"
              : "text-emerald-400"
          }
        />
      </div>

      {/* Status filter */}
      <div>
        <label className={labelCls} htmlFor="filter-status">
          Status
        </label>
        <select
          id="filter-status"
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className={inputCls}
        >
          <option value="">All statuses</option>
          {DRILL_STATUSES.map((s) => (
            <option key={s} value={s}>
              {statusLabel(s)}
            </option>
          ))}
        </select>
      </div>

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading drills…
        </div>
      ) : drills.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-6 py-16 text-center">
          <Zap className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm font-medium text-zinc-300">
            No drills on the board
          </p>
          <p className="mt-1 text-sm text-zinc-500">
            Write down what you expect to hold up under fire, then run the
            exercise and record the verdict.
          </p>
          {isWriter && !deprecated ? (
            <button
              onClick={openCreate}
              className={`${primaryBtnCls} mx-auto mt-4`}
            >
              <Plus className="h-4 w-4" />
              Plan drill
            </button>
          ) : null}
        </div>
      ) : (
        /* Drill board — newest first */
        <div className="space-y-3">
          {drills.map((drill) => (
            <div
              key={drill.id}
              className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
            >
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2.5">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {drill.name}
                    </p>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${statusCls(
                        drill.status
                      )}`}
                    >
                      {statusLabel(drill.status)}
                    </span>
                    <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-[11px] font-medium uppercase text-zinc-400">
                      {drillTypeLabel(drill.drill_type)}
                    </span>
                    {serviceName(drill.service_id) ? (
                      <span className="rounded-full border border-zinc-700 px-2 py-0.5 text-[11px] font-medium text-zinc-300">
                        {serviceName(drill.service_id)}
                      </span>
                    ) : null}
                    {drill.status === "completed" ? (
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                          drill.passed
                            ? "bg-emerald-500/10 text-emerald-400"
                            : "bg-rose-500/10 text-rose-400"
                        }`}
                      >
                        {drill.passed ? "Passed" : "Failed"}
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-zinc-500">
                    {drill.started_at ? (
                      <span>started {fmtDateTime(drill.started_at)}</span>
                    ) : null}
                    {drill.ended_at ? (
                      <span>ended {fmtDateTime(drill.ended_at)}</span>
                    ) : null}
                    <span>planned {fmtDateTime(drill.created_at)}</span>
                  </p>
                  {drill.hypothesis ? (
                    <p className="mt-1.5 text-sm text-zinc-400">
                      {drill.hypothesis}
                    </p>
                  ) : null}
                  {drill.outcome_notes ? (
                    <p className="mt-1.5 text-sm text-zinc-400">
                      Outcome: {drill.outcome_notes}
                    </p>
                  ) : null}
                </div>
                {isWriter && !deprecated ? (
                  <div className="flex shrink-0 items-center gap-2">
                    {drill.status === "planned" ? (
                      <>
                        <button
                          onClick={() => void startDrill(drill)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 px-2.5 py-1 text-xs font-medium text-sky-400 transition hover:border-sky-500/60 hover:text-sky-300 disabled:opacity-50"
                        >
                          <Play className="h-3.5 w-3.5" />
                          Start
                        </button>
                        <button
                          onClick={() => openEdit(drill)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                          Edit
                        </button>
                      </>
                    ) : null}
                    {drill.status === "running" ? (
                      <button
                        onClick={() => openComplete(drill)}
                        disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 px-2.5 py-1 text-xs font-medium text-emerald-400 transition hover:border-emerald-500/60 hover:text-emerald-300 disabled:opacity-50"
                      >
                        <Target className="h-3.5 w-3.5" />
                        Complete
                      </button>
                    ) : null}
                    {drill.status !== "completed" ? (
                      <button
                        onClick={() => void deleteDrill(drill)}
                        disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-2.5 py-1 text-xs font-medium text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                        Delete
                      </button>
                    ) : null}
                  </div>
                ) : null}
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create / edit drill modal (hidden while deprecated) */}
      {drillModal && !deprecated ? (
        <Modal
          title={
            drillModal.mode === "create" ? "Plan a drill" : "Edit drill"
          }
          onClose={() => setDrillModal(null)}
        >
          <form onSubmit={saveDrill} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="drill-name">
                Name
              </label>
              <input
                id="drill-name"
                type="text"
                required
                maxLength={120}
                value={drillModal.name}
                onChange={(e) =>
                  setDrillModal({ ...drillModal, name: e.target.value })
                }
                placeholder="Region failover"
                className={inputCls}
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="drill-type">
                  Drill type
                </label>
                <select
                  id="drill-type"
                  value={drillModal.drillType}
                  onChange={(e) =>
                    setDrillModal({
                      ...drillModal,
                      drillType: e.target.value as DrillType,
                    })
                  }
                  className={inputCls}
                >
                  {DRILL_TYPES.map((t) => (
                    <option key={t.value} value={t.value}>
                      {t.label}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelCls} htmlFor="drill-service">
                  Service
                </label>
                <select
                  id="drill-service"
                  value={drillModal.serviceId}
                  onChange={(e) =>
                    setDrillModal({ ...drillModal, serviceId: e.target.value })
                  }
                  className={inputCls}
                >
                  <option value="">Org-wide (no service)</option>
                  {services.map((svc) => (
                    <option key={svc.id} value={svc.id}>
                      {svc.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label className={labelCls} htmlFor="drill-hypothesis">
                Hypothesis (optional)
              </label>
              <textarea
                id="drill-hypothesis"
                rows={3}
                maxLength={4000}
                value={drillModal.hypothesis}
                onChange={(e) =>
                  setDrillModal({ ...drillModal, hypothesis: e.target.value })
                }
                placeholder="If the primary region goes dark, the replica promotes within 30s and checkout stays up…"
                className={inputCls}
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setDrillModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {drillModal.mode === "create" ? "Plan drill" : "Save"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* Complete-exercise modal (hidden while deprecated) */}
      {completeTarget && !deprecated ? (
        <Modal
          title={`Complete: ${completeTarget.name}`}
          onClose={() => setCompleteTarget(null)}
        >
          <form onSubmit={submitComplete} className="space-y-4">
            <div>
              <span className={labelCls}>Verdict</span>
              <div className="grid grid-cols-2 gap-2">
                <button
                  type="button"
                  onClick={() => setCompletePassed(true)}
                  className={`rounded-lg border px-4 py-2 text-sm font-semibold transition ${
                    completePassed
                      ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-400"
                      : "border-zinc-700 bg-zinc-900 text-zinc-400 hover:border-zinc-600 hover:text-zinc-200"
                  }`}
                >
                  Passed
                </button>
                <button
                  type="button"
                  onClick={() => setCompletePassed(false)}
                  className={`rounded-lg border px-4 py-2 text-sm font-semibold transition ${
                    !completePassed
                      ? "border-rose-500/50 bg-rose-500/10 text-rose-400"
                      : "border-zinc-700 bg-zinc-900 text-zinc-400 hover:border-zinc-600 hover:text-zinc-200"
                  }`}
                >
                  Failed
                </button>
              </div>
            </div>
            <div>
              <label className={labelCls} htmlFor="complete-notes">
                Outcome notes (optional)
              </label>
              <textarea
                id="complete-notes"
                rows={3}
                maxLength={4000}
                value={completeNotes}
                onChange={(e) => setCompleteNotes(e.target.value)}
                placeholder="What happened, what broke, what to fix before the next drill…"
                className={inputCls}
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setCompleteTarget(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Record verdict
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}