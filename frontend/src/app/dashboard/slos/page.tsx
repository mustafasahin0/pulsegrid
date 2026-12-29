"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  Sparkles,
  Target,
  Trash2,
} from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import Link from "next/link";

import { api, errorMessage } from "@/lib/api";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import type { AiExplanationRead, Monitor, SloStatus, SloTarget } from "@/lib/types";

// --- Status presentation ---------------------------------------------------------
const STATUS_META: Record<
  SloStatus,
  { label: string; pill: string; bar: string; dot: string }
> = {
  healthy: {
    label: "Healthy",
    pill: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
    bar: "bg-emerald-500",
    dot: "bg-emerald-400",
  },
  warning: {
    label: "Warning",
    pill: "border-amber-500/30 bg-amber-500/10 text-amber-400",
    bar: "bg-amber-500",
    dot: "bg-amber-400",
  },
  exhausted: {
    label: "Exhausted",
    pill: "border-rose-500/30 bg-rose-500/10 text-rose-400",
    bar: "bg-rose-500",
    dot: "bg-rose-400",
  },
};

type Filter = "all" | SloStatus;
const FILTERS: Filter[] = ["all", "healthy", "warning", "exhausted"];

/** Compact burn-rate label: 2 → "2×", 1.35 → "1.35×". */
function fmtBurn(burn: number): string {
  return `${Number(burn.toFixed(2))}×`;
}

function fmtMinutes(minutes: number): string {
  return `${Number(minutes.toFixed(1))} min`;
}

// --- Form model -------------------------------------------------------------------
// Numeric fields live as strings while editing, so partial typing ("99.",
// "") never throws; parsed at submit time and re-validated by the API.

interface SloForm {
  name: string;
  monitorId: string;
  targetPct: string;
  windowDays: string;
  burnThreshold: string;
}

const emptyForm = (): SloForm => ({
  name: "",
  monitorId: "",
  targetPct: "99.9",
  windowDays: "30",
  burnThreshold: "2",
});

const sloToForm = (slo: SloTarget): SloForm => ({
  name: slo.name,
  monitorId: String(slo.monitor_id),
  targetPct: String(slo.target_pct),
  windowDays: String(slo.window_days),
  burnThreshold: String(slo.burn_rate_threshold),
});

export default function SlosPage() {
  const [slos, setSlos] = useState<SloTarget[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<Filter>("all");
  // R0: manual create/edit/delete hide behind the effective ai_first_ui
  // flag (mirrors runbooks); a failed settings fetch fails open and
  // keeps the legacy controls.
  const [deprecated, setDeprecated] = useState(false);

  // null = closed; "create" | SloTarget = modal open for that SLO.
  const [editing, setEditing] = useState<"create" | SloTarget | null>(null);
  const [form, setForm] = useState<SloForm>(emptyForm());
  const [saving, setSaving] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [busyId, setBusyId] = useState<number | null>(null);
  // AI breach-risk explanations, keyed by SLO id; null value = error.
  const [explanations, setExplanations] = useState<Record<number, AiExplanationRead | null>>({});
  const [explainingId, setExplainingId] = useState<number | null>(null);

  async function explain(slo: SloTarget) {
    setExplainingId(slo.id);
    try {
      const result = await api.getSloExplanation(slo.id);
      setExplanations((prev) => ({ ...prev, [slo.id]: result }));
    } catch {
      setExplanations((prev) => ({ ...prev, [slo.id]: null }));
    } finally {
      setExplainingId(null);
    }
  }

  const load = useCallback(async () => {
    setError(null);
    // R0/R1: resolve the deprecation flag before loading rows so the
    // write controls never flash before the notice appears.
    try {
      setDeprecated(isAiFirstUiEnabled(await api.getAiSettings()));
    } catch {
      // Settings fetch failure fails open: keep the legacy controls.
      setDeprecated(false);
    }
    try {
      const [sloList, monitorList] = await Promise.all([
        api.listSlos(),
        api.listMonitors(),
      ]);
      setSlos(sloList);
      setMonitors(monitorList);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function openCreate() {
    setForm(emptyForm());
    setFormError(null);
    setEditing("create");
  }

  function openEdit(slo: SloTarget) {
    setForm(sloToForm(slo));
    setFormError(null);
    setEditing(slo);
  }

  async function submit() {
    if (!editing) return;
    const monitorId = Number(form.monitorId);
    const targetPct = Number(form.targetPct);
    const windowDays = Number(form.windowDays);
    const burnThreshold = Number(form.burnThreshold);
    if (
      !form.name.trim() ||
      !form.monitorId ||
      !Number.isFinite(targetPct) ||
      !Number.isFinite(windowDays) ||
      !Number.isFinite(burnThreshold)
    ) {
      setFormError("Fill in every field with valid numbers.");
      return;
    }
    setSaving(true);
    setFormError(null);
    try {
      if (editing === "create") {
        await api.createSlo({
          name: form.name.trim(),
          monitor_id: monitorId,
          target_pct: targetPct,
          window_days: windowDays,
          burn_rate_threshold: burnThreshold,
        });
      } else {
        await api.patchSlo(editing.id, {
          name: form.name.trim(),
          monitor_id: monitorId,
          target_pct: targetPct,
          window_days: windowDays,
          burn_rate_threshold: burnThreshold,
        });
      }
      setEditing(null);
      await load();
    } catch (err) {
      setFormError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function remove(slo: SloTarget) {
    if (
      !window.confirm(
        `Delete SLO "${slo.name}"? Error-budget history stays with the monitor's checks.`
      )
    )
      return;
    setBusyId(slo.id);
    try {
      await api.deleteSlo(slo.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusyId(null);
    }
  }

  const visible =
    filter === "all" ? slos : slos.filter((slo) => slo.status === filter);
  const countFor = (f: Filter) =>
    f === "all" ? slos.length : slos.filter((slo) => slo.status === f).length;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            SLOs &amp; Error Budgets
          </h1>
          <p className="mt-1 text-sm text-zinc-500">
            Availability targets per monitor, with live error-budget burn.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => void load()}
            className="rounded-lg border border-zinc-800 p-2 text-zinc-400 transition hover:border-zinc-700 hover:text-zinc-200"
            title="Refresh"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
          {!deprecated ? (
            <button onClick={openCreate} className={primaryBtnCls}>
              <Plus className="h-4 w-4" />
              New SLO
            </button>
          ) : null}
        </div>
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Manual SLO writes are deprecated.</p>
          <p className="mt-2 text-amber-100/80">
            SLOs are now created through the AI copilot — ask it in natural
            language instead of using the form. The SLO list and
            error-budget views, including AI breach-risk explanations,
            remain available until the API is removed — no SLOs are
            deleted by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard"
              className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Ask the copilot
            </Link>
          </p>
        </div>
      ) : null}

      {/* Status filter */}
      <div className="flex flex-wrap items-center gap-2">
        {FILTERS.map((f) => (
          <button
            key={f}
            onClick={() => setFilter(f)}
            className={`rounded-full border px-3 py-1 text-xs font-medium capitalize transition ${
              filter === f
                ? "border-zinc-600 bg-zinc-800 text-zinc-100"
                : "border-zinc-800 text-zinc-500 hover:border-zinc-700 hover:text-zinc-300"
            }`}
          >
            {f} ({countFor(f)})
          </button>
        ))}
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
        </div>
      ) : visible.length === 0 ? (
        <div className="rounded-xl border border-dashed border-zinc-800 px-6 py-16 text-center">
          <Target className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm text-zinc-400">
            {slos.length === 0
              ? monitors.length === 0
                ? "Create a monitor first, then define an SLO against it."
                : "No SLOs yet. Define one to track availability and error budget."
              : "No SLOs match this filter."}
          </p>
          {slos.length === 0 && monitors.length > 0 && !deprecated ? (
            <button onClick={openCreate} className={`${secondaryBtnCls} mt-4`}>
              <Plus className="h-4 w-4" />
              New SLO
            </button>
          ) : null}
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {visible.map((slo) => {
            const meta = STATUS_META[slo.status];
            const pct = Math.max(
              0,
              Math.min(100, slo.error_budget_remaining_pct)
            );
            const overheating = slo.burn_rate >= slo.burn_rate_threshold;
            return (
              <div
                key={slo.id}
                className="rounded-xl border border-zinc-800 bg-zinc-900/50 p-5"
              >
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-zinc-100">
                      {slo.name}
                    </p>
                    <p className="mt-0.5 truncate text-xs text-zinc-500">
                      {slo.monitor_name} · {slo.target_pct}% target ·{" "}
                      {slo.window_days}-day window
                    </p>
                  </div>
                  <div className="flex shrink-0 items-center gap-2">
                    <span
                      className={`inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] font-semibold tracking-wide ${meta.pill}`}
                    >
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${meta.dot}`}
                      />
                      {meta.label}
                    </span>
                    {!deprecated ? (
                      <>
                        <button
                          onClick={() => openEdit(slo)}
                          className="rounded-md p-1.5 text-zinc-500 transition hover:bg-zinc-800 hover:text-zinc-200"
                          title="Edit"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                        <button
                          onClick={() => void remove(slo)}
                          disabled={busyId === slo.id}
                          className="rounded-md p-1.5 text-zinc-500 transition hover:bg-zinc-800 hover:text-rose-400 disabled:opacity-50"
                          title="Delete"
                        >
                          {busyId === slo.id ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <Trash2 className="h-3.5 w-3.5" />
                          )}
                        </button>
                      </>
                    ) : null}
                  </div>
                </div>

                <div className="mt-4 flex items-baseline justify-between">
                  <p className="text-2xl font-semibold tracking-tight text-zinc-100">
                    {slo.current_uptime_pct === null
                      ? "—"
                      : `${slo.current_uptime_pct}%`}
                    <span className="ml-2 text-xs font-normal text-zinc-500">
                      uptime in window
                    </span>
                  </p>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[11px] font-semibold ${
                      overheating
                        ? "border-amber-500/30 bg-amber-500/10 text-amber-400"
                        : "border-zinc-700 bg-zinc-800/60 text-zinc-400"
                    }`}
                    title={`Burn rate vs ${slo.burn_rate_threshold}× warning threshold`}
                  >
                    {fmtBurn(slo.burn_rate)} burn
                  </span>
                </div>

                {/* Error budget remaining */}
                <div className="mt-3">
                  <div className="flex items-center justify-between text-xs text-zinc-500">
                    <span>
                      {slo.error_budget_remaining_minutes < 0
                        ? `${fmtMinutes(-slo.error_budget_remaining_minutes)} over budget`
                        : `${fmtMinutes(slo.error_budget_remaining_minutes)} left`}
                    </span>
                    <span>
                      of {fmtMinutes(slo.error_budget_total_minutes)} budget
                    </span>
                  </div>
                  <div className="mt-1.5 h-2 overflow-hidden rounded-full bg-zinc-800">
                    <div
                      className={`h-full rounded-full transition-all ${meta.bar}`}
                      style={{ width: `${pct}%` }}
                    />
                  </div>
                </div>

                {/* AI breach-risk explanation */}
                <div className="mt-4 border-t border-zinc-800 pt-3">
                  <button
                    onClick={() => void explain(slo)}
                    disabled={explainingId === slo.id}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-violet-500/30 bg-violet-500/10 px-2.5 py-1 text-xs font-medium text-violet-300 transition hover:border-violet-500/60 disabled:opacity-50"
                  >
                    {explainingId === slo.id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Sparkles className="h-3.5 w-3.5" />
                    )}
                    Explain breach risk
                  </button>
                  {explanations[slo.id] === null ? (
                    <p className="mt-2 text-xs text-rose-400">
                      Explanation could not be loaded.
                    </p>
                  ) : explanations[slo.id] ? (
                    <div className="mt-2 rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2">
                      <div className="flex flex-wrap items-center gap-2 text-[11px]">
                        {explanations[slo.id]?.risk ? (
                          <span className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 font-semibold capitalize text-zinc-300">
                            {explanations[slo.id]?.risk} risk
                          </span>
                        ) : null}
                        {explanations[slo.id]?.fallback ? (
                          <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 font-semibold text-amber-400">
                            deterministic fallback
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-1.5 text-xs leading-relaxed text-zinc-300">
                        {explanations[slo.id]?.explanation}
                      </p>
                    </div>
                  ) : null}
                </div>
              </div>
            );
          })}
        </div>
      )}

      {/* Create / edit modal */}
      {editing && !deprecated ? (
        <Modal
          title={editing === "create" ? "New SLO" : `Edit "${editing.name}"`}
          onClose={() => setEditing(null)}
        >
          <div className="space-y-4">
            <div>
              <label className={labelCls}>Name</label>
              <input
                className={inputCls}
                value={form.name}
                onChange={(e) =>
                  setForm({ ...form, name: e.target.value })
                }
                placeholder="API availability"
                maxLength={120}
              />
            </div>
            <div>
              <label className={labelCls}>Monitor</label>
              <select
                className={inputCls}
                value={form.monitorId}
                onChange={(e) =>
                  setForm({ ...form, monitorId: e.target.value })
                }
              >
                <option value="">Select a monitor…</option>
                {monitors.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className={labelCls}>Target %</label>
                <input
                  className={inputCls}
                  type="number"
                  step="0.001"
                  min={90}
                  max={99.999}
                  value={form.targetPct}
                  onChange={(e) =>
                    setForm({ ...form, targetPct: e.target.value })
                  }
                />
              </div>
              <div>
                <label className={labelCls}>Window (days)</label>
                <input
                  className={inputCls}
                  type="number"
                  step="1"
                  min={1}
                  max={365}
                  value={form.windowDays}
                  onChange={(e) =>
                    setForm({ ...form, windowDays: e.target.value })
                  }
                />
              </div>
              <div>
                <label className={labelCls}>Warn at burn ×</label>
                <input
                  className={inputCls}
                  type="number"
                  step="0.5"
                  min={1}
                  max={100}
                  value={form.burnThreshold}
                  onChange={(e) =>
                    setForm({ ...form, burnThreshold: e.target.value })
                  }
                />
              </div>
            </div>
            {formError ? (
              <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
                {formError}
              </p>
            ) : null}
            <div className="flex justify-end gap-2 pt-1">
              <button
                onClick={() => setEditing(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button
                onClick={() => void submit()}
                disabled={saving}
                className={primaryBtnCls}
              >
                {saving ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : null}
                {editing === "create" ? "Create SLO" : "Save changes"}
              </button>
            </div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
