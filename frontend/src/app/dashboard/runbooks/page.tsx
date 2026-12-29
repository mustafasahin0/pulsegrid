"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ChevronDown,
  ChevronUp,
  ListChecks,
  Loader2,
  Pencil,
  Plus,
  Trash2,
  X,
  Zap,
} from "lucide-react";

import Link from "next/link";

import { Modal, inputCls, labelCls, primaryBtnCls, secondaryBtnCls } from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import type { Monitor, Runbook, RunbookStep } from "@/lib/types";

// Mirrors the backend cap (MAX_RUNBOOK_STEPS).
const MAX_STEPS = 50;

const iconBtnCls =
  "rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-zinc-600 hover:text-zinc-200";
const iconBtnDangerCls =
  "rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400";

/** Editable step row — title + optional description, moved with arrows. */
interface StepDraft {
  title: string;
  description: string;
}

export default function RunbooksPage() {
  const [runbooks, setRunbooks] = useState<Runbook[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // R0: manual create/edit/delete hide behind the effective ai_first_ui
  // flag (mirrors silences); a failed settings fetch fails open and
  // keeps the legacy controls.
  const [deprecated, setDeprecated] = useState(false);

  // Create / edit modal state.
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<Runbook | null>(null);
  const [formName, setFormName] = useState("");
  const [formDescription, setFormDescription] = useState("");
  const [formSteps, setFormSteps] = useState<StepDraft[]>([{ title: "", description: "" }]);
  const [formTriggerId, setFormTriggerId] = useState<number | "">("");
  const [formAutoAttach, setFormAutoAttach] = useState(false);
  const [saving, setSaving] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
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
      const [runbookList, monitorList] = await Promise.all([
        api.listRunbooks(),
        api.listMonitors(),
      ]);
      setRunbooks(runbookList);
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
    setEditing(null);
    setFormName("");
    setFormDescription("");
    setFormSteps([{ title: "", description: "" }]);
    setFormTriggerId("");
    setFormAutoAttach(false);
    setShowForm(true);
  }

  function openEdit(runbook: Runbook) {
    setEditing(runbook);
    setFormName(runbook.name);
    setFormDescription(runbook.description ?? "");
    setFormSteps(
      runbook.steps.length > 0
        ? runbook.steps.map((s) => ({
            title: s.title,
            description: s.description ?? "",
          }))
        : [{ title: "", description: "" }]
    );
    setFormTriggerId(runbook.trigger_monitor_id ?? "");
    setFormAutoAttach(runbook.auto_attach);
    setShowForm(true);
  }

  function updateStep(index: number, field: keyof StepDraft, value: string) {
    setFormSteps((current) =>
      current.map((step, i) => (i === index ? { ...step, [field]: value } : step))
    );
  }

  function moveStep(index: number, delta: number) {
    setFormSteps((current) => {
      const target = index + delta;
      if (target < 0 || target >= current.length) return current;
      const next = [...current];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  function removeStep(index: number) {
    setFormSteps((current) => current.filter((_, i) => i !== index));
  }

  async function submitForm() {
    const name = formName.trim();
    if (!name) return;
    // Blank rows are dropped; a runbook may legitimately have no steps.
    const steps: RunbookStep[] = formSteps
      .map((s) => ({
        title: s.title.trim(),
        description: s.description.trim() || null,
      }))
      .filter((s) => s.title);
    if (steps.length > MAX_STEPS) {
      setError(`A runbook can have at most ${MAX_STEPS} steps.`);
      return;
    }
    setSaving(true);
    setError(null);
    try {
      const payload = {
        name,
        description: formDescription.trim() || null,
        steps,
        trigger_monitor_id: formTriggerId === "" ? null : formTriggerId,
        auto_attach: formAutoAttach,
      };
      if (editing) {
        await api.patchRunbook(editing.id, payload);
      } else {
        await api.createRunbook(payload);
      }
      setShowForm(false);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function removeRunbook(runbook: Runbook) {
    if (!window.confirm(`Delete runbook "${runbook.name}"? Runs on incidents will be removed too.`)) {
      return;
    }
    setError(null);
    try {
      await api.deleteRunbook(runbook.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  function monitorName(monitorId: number | null | undefined): string | null {
    if (monitorId == null) return null;
    return monitors.find((m) => m.id === monitorId)?.name ?? null;
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Runbooks</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Reusable incident response checklists. Attach them to incidents and
            check steps off as you go — or let them start automatically when an
            incident opens for their trigger monitor.
          </p>
        </div>
        {!deprecated ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" /> New runbook
          </button>
        ) : null}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Manual runbook writes are deprecated.</p>
          <p className="mt-2 text-amber-100/80">
            Runbooks are now created through the AI copilot — ask it in
            natural language instead of using the form. The runbook list
            and detail views, incident attach, and run check-offs remain
            available until the API is removed — no runbooks are deleted
            by this change.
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

      {error ? (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      ) : null}

      {loading && runbooks.length === 0 ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
        </div>
      ) : runbooks.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-16 text-center">
          <ListChecks className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm text-zinc-400">No runbooks yet.</p>
          <p className="mt-1 text-xs text-zinc-600">
            Write down the steps your team follows during an incident — failover
            procedures, escalation paths, communication templates.
          </p>
          {!deprecated ? (
            <button onClick={openCreate} className={`${primaryBtnCls} mt-4`}>
              <Plus className="h-4 w-4" /> New runbook
            </button>
          ) : null}
        </div>
      ) : (
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {runbooks.map((runbook) => {
            const trigger = monitorName(runbook.trigger_monitor_id);
            return (
              <div
                key={runbook.id}
                className="flex flex-col rounded-xl border border-zinc-800 bg-zinc-900/60 p-4 transition hover:border-zinc-700"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {runbook.name}
                    </p>
                    <p className="truncate text-[11px] text-zinc-600">/{runbook.slug}</p>
                  </div>
                  {!deprecated ? (
                    <div className="flex shrink-0 items-center gap-1.5">
                      <button
                        onClick={() => openEdit(runbook)}
                        className={iconBtnCls}
                        title="Edit runbook"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => void removeRunbook(runbook)}
                        className={iconBtnDangerCls}
                        title="Delete runbook"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  ) : null}
                </div>
                {runbook.description ? (
                  <p className="mt-2 line-clamp-2 text-xs text-zinc-500">
                    {runbook.description}
                  </p>
                ) : null}
                <div className="mt-3 flex flex-wrap items-center gap-1.5 border-t border-zinc-800 pt-3 text-[10px] uppercase tracking-wider text-zinc-600">
                  <span>
                    {runbook.steps.length} step{runbook.steps.length === 1 ? "" : "s"}
                  </span>
                  {trigger ? (
                    <span className="rounded-full border border-zinc-800 px-2 py-0.5 normal-case tracking-normal text-zinc-500">
                      trigger: {trigger}
                    </span>
                  ) : null}
                  {runbook.auto_attach && trigger ? (
                    <span className="flex items-center gap-1 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 normal-case tracking-normal text-emerald-400">
                      <Zap className="h-3 w-3" /> auto-attach
                    </span>
                  ) : null}
                </div>
                {runbook.steps.length > 0 ? (
                  <ol className="mt-3 space-y-1">
                    {runbook.steps.slice(0, 3).map((step, index) => (
                      <li
                        key={index}
                        className="flex items-start gap-2 text-xs text-zinc-500"
                      >
                        <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full border border-zinc-700 text-[9px] text-zinc-600">
                          {index + 1}
                        </span>
                        <span className="truncate">{step.title}</span>
                      </li>
                    ))}
                    {runbook.steps.length > 3 ? (
                      <li className="pl-6 text-[10px] text-zinc-600">
                        +{runbook.steps.length - 3} more
                      </li>
                    ) : null}
                  </ol>
                ) : null}
              </div>
            );
          })}
        </div>
      )}

      {showForm && !deprecated ? (
        <Modal
          title={editing ? "Edit runbook" : "New runbook"}
          onClose={() => setShowForm(false)}
          wide
        >
          <div className="space-y-4">
            <div>
              <label className={labelCls}>Name</label>
              <input
                className={inputCls}
                value={formName}
                onChange={(e) => setFormName(e.target.value)}
                maxLength={120}
                placeholder="Database outage"
              />
            </div>
            <div>
              <label className={labelCls}>Description (optional)</label>
              <input
                className={inputCls}
                value={formDescription}
                onChange={(e) => setFormDescription(e.target.value)}
                maxLength={500}
                placeholder="When the primary database is unreachable…"
              />
            </div>
            <div>
              <div className="flex items-center justify-between">
                <label className={labelCls}>Checklist steps</label>
                <span className="text-[10px] text-zinc-600">
                  {formSteps.length}/{MAX_STEPS}
                </span>
              </div>
              <div className="space-y-2">
                {formSteps.map((step, index) => (
                  <div
                    key={index}
                    className="flex items-start gap-2 rounded-lg border border-zinc-800 bg-zinc-950/60 p-2"
                  >
                    <span className="mt-2 flex h-5 w-5 shrink-0 items-center justify-center rounded-full border border-zinc-700 text-[10px] text-zinc-500">
                      {index + 1}
                    </span>
                    <div className="min-w-0 flex-1 space-y-1.5">
                      <input
                        className={`${inputCls} py-1.5 text-sm`}
                        value={step.title}
                        onChange={(e) => updateStep(index, "title", e.target.value)}
                        maxLength={200}
                        placeholder="Step title"
                      />
                      <input
                        className={`${inputCls} py-1.5 text-xs`}
                        value={step.description}
                        onChange={(e) =>
                          updateStep(index, "description", e.target.value)
                        }
                        maxLength={1000}
                        placeholder="Details (optional)"
                      />
                    </div>
                    <div className="flex shrink-0 flex-col gap-1">
                      <button
                        onClick={() => moveStep(index, -1)}
                        disabled={index === 0}
                        className="rounded p-0.5 text-zinc-500 transition hover:text-zinc-200 disabled:opacity-30"
                        title="Move up"
                      >
                        <ChevronUp className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => moveStep(index, 1)}
                        disabled={index === formSteps.length - 1}
                        className="rounded p-0.5 text-zinc-500 transition hover:text-zinc-200 disabled:opacity-30"
                        title="Move down"
                      >
                        <ChevronDown className="h-3.5 w-3.5" />
                      </button>
                      <button
                        onClick={() => removeStep(index)}
                        className="rounded p-0.5 text-zinc-600 transition hover:text-rose-400"
                        title="Remove step"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
              <button
                onClick={() => setFormSteps((c) => [...c, { title: "", description: "" }])}
                disabled={formSteps.length >= MAX_STEPS}
                className={`${secondaryBtnCls} mt-2`}
              >
                <Plus className="h-3.5 w-3.5" /> Add step
              </button>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls}>Trigger monitor (optional)</label>
                <select
                  className={inputCls}
                  value={formTriggerId}
                  onChange={(e) =>
                    setFormTriggerId(e.target.value === "" ? "" : Number(e.target.value))
                  }
                >
                  <option value="">None</option>
                  {monitors.map((monitor) => (
                    <option key={monitor.id} value={monitor.id}>
                      {monitor.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="flex items-end pb-2">
                <label className="flex cursor-pointer items-center gap-2 text-sm text-zinc-300">
                  <input
                    type="checkbox"
                    checked={formAutoAttach}
                    onChange={(e) => setFormAutoAttach(e.target.checked)}
                    className="h-4 w-4 accent-emerald-500"
                  />
                  Auto-attach on new incidents
                </label>
              </div>
            </div>
            {formAutoAttach && formTriggerId === "" ? (
              <p className="text-xs text-amber-400/80">
                Auto-attach only fires when a trigger monitor is selected.
              </p>
            ) : null}
            <div className="flex justify-end gap-2 pt-1">
              <button onClick={() => setShowForm(false)} className={secondaryBtnCls}>
                Cancel
              </button>
              <button
                onClick={() => void submitForm()}
                disabled={saving || !formName.trim()}
                className={primaryBtnCls}
              >
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {editing ? "Save changes" : "Create runbook"}
              </button>
            </div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}