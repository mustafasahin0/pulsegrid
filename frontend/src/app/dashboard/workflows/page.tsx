"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  History,
  Loader2,
  Pause,
  Pencil,
  Play,
  Plus,
  Trash2,
  Workflow,
  X,
} from "lucide-react";

import { StatusBadge } from "@/components/badges";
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
  SyntheticRun,
  SyntheticWorkflow,
  WorkflowMethod,
  WorkflowStep,
} from "@/lib/types";

const METHODS: WorkflowMethod[] = [
  "GET",
  "POST",
  "PUT",
  "PATCH",
  "DELETE",
  "HEAD",
];

const MAX_STEPS = 20;

function fmtDateTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function fmtInterval(seconds: number): string {
  if (seconds % 86_400 === 0) return `${seconds / 86_400}d`;
  if (seconds % 3600 === 0) return `${seconds / 3600}h`;
  if (seconds % 60 === 0) return `${seconds / 60}m`;
  return `${seconds}s`;
}

// --- Step builder form model ---------------------------------------------------
// Steps are edited as strings (numbers/JSON live in text inputs) and converted
// to/from the API shape at the boundaries, so partial typing never throws.

interface StepForm {
  name: string;
  method: WorkflowMethod;
  url: string;
  headersText: string;
  bodyText: string;
  expectedStatus: string;
  extractVar: string;
  extractPath: string;
  assertContains: string;
}

const emptyStep = (): StepForm => ({
  name: "",
  method: "GET",
  url: "",
  headersText: "",
  bodyText: "",
  expectedStatus: "200",
  extractVar: "",
  extractPath: "",
  assertContains: "",
});

const stepToForm = (step: WorkflowStep): StepForm => ({
  name: step.name,
  method: step.method,
  url: step.url,
  headersText:
    step.headers && Object.keys(step.headers).length > 0
      ? JSON.stringify(step.headers, null, 2)
      : "",
  bodyText: step.body ?? "",
  expectedStatus: String(step.expected_status),
  extractVar: step.extract_var ?? "",
  extractPath: step.extract_path ?? "",
  assertContains: step.assert_contains ?? "",
});

/** Convert one edited step to the API shape, validating the fiddly bits
 *  (headers JSON, expected status, extract pair) client-side first. */
function formToStep(form: StepForm, index: number): WorkflowStep {
  const label = form.name.trim() || `Step ${index + 1}`;
  if (!form.url.trim()) throw new Error(`${label}: URL is required.`);
  const expected = Number(form.expectedStatus);
  if (!Number.isInteger(expected) || expected < 100 || expected > 599)
    throw new Error(`${label}: expected status must be an integer 100-599.`);

  let headers: Record<string, string> | null = null;
  if (form.headersText.trim()) {
    let parsed: unknown;
    try {
      parsed = JSON.parse(form.headersText);
    } catch {
      throw new Error(`${label}: headers must be valid JSON.`);
    }
    if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed))
      throw new Error(`${label}: headers must be a JSON object.`);
    headers = {};
    for (const [key, value] of Object.entries(parsed as Record<string, unknown>)) {
      if (typeof value !== "string")
        throw new Error(`${label}: header "${key}" must have a string value.`);
      headers[key] = value;
    }
  }

  const extractVar = form.extractVar.trim();
  const extractPath = form.extractPath.trim();
  if (!!extractVar !== !!extractPath)
    throw new Error(`${label}: variable name and JSON path must be set together.`);

  return {
    name: label,
    method: form.method,
    url: form.url.trim(),
    headers,
    body: form.bodyText ? form.bodyText : null,
    expected_status: expected,
    extract_var: extractVar || null,
    extract_path: extractPath || null,
    assert_contains: form.assertContains.trim() || null,
  };
}

// --- One step inside the builder modal -------------------------------------------

function StepEditor({
  form,
  index,
  total,
  onChange,
  onMove,
  onRemove,
}: {
  form: StepForm;
  index: number;
  total: number;
  onChange: (patch: Partial<StepForm>) => void;
  onMove: (dir: -1 | 1) => void;
  onRemove: () => void;
}) {
  // Open the advanced section by default when this step already uses it.
  const [expanded, setExpanded] = useState(
    Boolean(form.extractVar || form.extractPath || form.assertContains)
  );
  const iconBtnCls =
    "rounded-md border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-zinc-600 hover:text-zinc-300 disabled:cursor-not-allowed disabled:opacity-40";

  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
      <div className="flex items-center gap-2">
        <span className="w-14 shrink-0 text-xs font-semibold uppercase tracking-wider text-zinc-500">
          Step {index + 1}
        </span>
        <select
          value={form.method}
          onChange={(e) => onChange({ method: e.target.value as WorkflowMethod })}
          className="rounded-lg border border-zinc-700 bg-zinc-950 px-2 py-2 text-sm text-zinc-100 outline-none transition focus:border-emerald-500/60"
          aria-label={`Method for step ${index + 1}`}
        >
          {METHODS.map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
        <input
          value={form.name}
          onChange={(e) => onChange({ name: e.target.value })}
          placeholder="Step name (optional)"
          className={`${inputCls} flex-1`}
        />
        <div className="flex shrink-0 items-center gap-1">
          <button
            type="button"
            onClick={() => onMove(-1)}
            disabled={index === 0}
            className={iconBtnCls}
            title="Move up"
          >
            <ArrowUp className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={() => onMove(1)}
            disabled={index === total - 1}
            className={iconBtnCls}
            title="Move down"
          >
            <ArrowDown className="h-3.5 w-3.5" />
          </button>
          <button
            type="button"
            onClick={onRemove}
            disabled={total === 1}
            className={`${iconBtnCls} hover:border-rose-500/40 hover:text-rose-400`}
            title="Remove step"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      <div className="mt-3 grid gap-3 sm:grid-cols-[1fr_140px]">
        <div>
          <label className={labelCls}>URL</label>
          <input
            required
            value={form.url}
            onChange={(e) => onChange({ url: e.target.value })}
            placeholder="https://api.example.com/login"
            className={inputCls}
          />
        </div>
        <div>
          <label className={labelCls}>Expected status</label>
          <input
            value={form.expectedStatus}
            onChange={(e) => onChange({ expectedStatus: e.target.value })}
            type="number"
            min={100}
            max={599}
            className={inputCls}
          />
        </div>
      </div>
      <p className="mt-2 text-[11px] text-zinc-600">
        Use <code className="font-mono text-zinc-500">{"{{var}}"}</code>{" "}
        placeholders in the URL, headers or body — they are replaced with values
        extracted by earlier steps.
      </p>

      <button
        type="button"
        onClick={() => setExpanded((cur) => !cur)}
        className="mt-2 text-xs font-medium text-emerald-400/80 transition hover:text-emerald-300"
      >
        {expanded
          ? "Hide headers, body & extraction"
          : "Headers, body & extraction"}
      </button>

      {expanded ? (
        <div className="mt-3 space-y-3">
          <div>
            <label className={labelCls}>Headers (JSON object)</label>
            <textarea
              value={form.headersText}
              onChange={(e) => onChange({ headersText: e.target.value })}
              rows={2}
              placeholder={'{"authorization": "Bearer {{token}}"}'}
              className={`${inputCls} font-mono text-xs`}
            />
          </div>
          <div>
            <label className={labelCls}>Body</label>
            <textarea
              value={form.bodyText}
              onChange={(e) => onChange({ bodyText: e.target.value })}
              rows={2}
              placeholder={'{"token": "{{token}}"}'}
              className={`${inputCls} font-mono text-xs`}
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className={labelCls}>Extract variable name</label>
              <input
                value={form.extractVar}
                onChange={(e) => onChange({ extractVar: e.target.value })}
                placeholder="token"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls}>Extract JSON path</label>
              <input
                value={form.extractPath}
                onChange={(e) => onChange({ extractPath: e.target.value })}
                placeholder="data.token"
                className={inputCls}
              />
            </div>
          </div>
          <div>
            <label className={labelCls}>Assert body contains</label>
            <input
              value={form.assertContains}
              onChange={(e) => onChange({ assertContains: e.target.value })}
              placeholder="welcome"
              className={inputCls}
            />
          </div>
        </div>
      ) : null}
    </div>
  );
}

// --- One run inside the history drawer --------------------------------------------

function RunCard({ run }: { run: SyntheticRun }) {
  return (
    <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
      <div className="flex items-center gap-2">
        <StatusBadge status={run.status} />
        <span className="text-xs text-zinc-500">
          {fmtDateTime(run.ran_at)} · {run.total_duration_ms} ms
        </span>
      </div>
      {run.error_message ? (
        <p className="mt-2 rounded-md border border-rose-500/30 bg-rose-500/10 px-2.5 py-1.5 text-xs text-rose-400">
          {run.error_message}
        </p>
      ) : null}
      <ul className="mt-2 space-y-1">
        {run.step_results.map((step, i) => (
          <li key={i} className="flex items-center gap-2 text-xs">
            <span
              className={step.status === "pass" ? "text-emerald-400" : "text-rose-400"}
            >
              {step.status === "pass" ? "✓" : "✗"}
            </span>
            <span className="font-mono text-zinc-400">{step.name}</span>
            <span className="shrink-0 text-zinc-600">
              {step.status_code !== null ? `${step.status_code} · ` : ""}
              {step.duration_ms} ms
            </span>
            {step.error ? (
              <span
                className="truncate text-rose-400/80"
                title={step.error}
              >
                {step.error}
              </span>
            ) : null}
          </li>
        ))}
      </ul>
    </div>
  );
}

// --- Page --------------------------------------------------------------------------

export default function WorkflowsPage() {
  const [workflows, setWorkflows] = useState<SyntheticWorkflow[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [runningId, setRunningId] = useState<number | null>(null);
  const [deprecated, setDeprecated] = useState(false);

  // Workflow builder modal (shared by create & edit).
  const [builderOpen, setBuilderOpen] = useState(false);
  const [editingId, setEditingId] = useState<number | null>(null);
  const [wfName, setWfName] = useState("");
  const [wfInterval, setWfInterval] = useState("300");
  const [wfActive, setWfActive] = useState(true);
  const [steps, setSteps] = useState<StepForm[]>([emptyStep()]);

  // Run history slide-over drawer.
  const [historyFor, setHistoryFor] = useState<SyntheticWorkflow | null>(null);
  const [runs, setRuns] = useState<SyntheticRun[] | null>(null);
  const [runsLoading, setRunsLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      // M7 R1: resolve the deprecation flag before loading rows so the
      // write controls never flash before the notice appears.
      try {
        setDeprecated(isAiFirstUiEnabled(await api.getAiSettings()));
      } catch {
        // Settings fetch failure fails open: keep the legacy controls.
        setDeprecated(false);
      }
      setWorkflows(await api.listWorkflows());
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
    setEditingId(null);
    setWfName("");
    setWfInterval("300");
    setWfActive(true);
    setSteps([emptyStep()]);
    setBuilderOpen(true);
  }

  function openEdit(wf: SyntheticWorkflow) {
    setEditingId(wf.id);
    setWfName(wf.name);
    setWfInterval(String(wf.interval_seconds));
    setWfActive(wf.is_active);
    setSteps(wf.steps.length > 0 ? wf.steps.map(stepToForm) : [emptyStep()]);
    setBuilderOpen(true);
  }

  function updateStep(index: number, patch: Partial<StepForm>) {
    setSteps((prev) =>
      prev.map((s, i) => (i === index ? { ...s, ...patch } : s))
    );
  }

  function moveStep(index: number, dir: -1 | 1) {
    setSteps((prev) => {
      const target = index + dir;
      if (target < 0 || target >= prev.length) return prev;
      const next = [...prev];
      [next[index], next[target]] = [next[target], next[index]];
      return next;
    });
  }

  function removeStep(index: number) {
    setSteps((prev) => prev.filter((_, i) => i !== index));
  }

  async function saveWorkflow(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (!wfName.trim()) {
      setError("Workflow name is required.");
      return;
    }
    const interval = Number(wfInterval);
    if (!Number.isInteger(interval) || interval < 60 || interval > 86_400) {
      setError("Run interval must be a whole number of seconds between 60 and 86400.");
      return;
    }
    let parsedSteps: WorkflowStep[];
    try {
      parsedSteps = steps.map(formToStep);
    } catch (err) {
      setError(errorMessage(err));
      return;
    }
    setBusy(true);
    try {
      if (editingId !== null) {
        await api.patchWorkflow(editingId, {
          name: wfName.trim(),
          interval_seconds: interval,
          steps: parsedSteps,
          is_active: wfActive,
        });
      } else {
        await api.createWorkflow({
          name: wfName.trim(),
          interval_seconds: interval,
          steps: parsedSteps,
          is_active: wfActive,
        });
      }
      setBuilderOpen(false);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function runNow(wf: SyntheticWorkflow) {
    setRunningId(wf.id);
    setError(null);
    try {
      const run = await api.runWorkflow(wf.id);
      // Reflect the fresh result on the row without a full reload.
      setWorkflows((prev) =>
        prev.map((w) =>
          w.id === wf.id
            ? {
                ...w,
                last_status: run.status,
                last_duration_ms: run.total_duration_ms,
                last_run_at: run.ran_at,
              }
            : w
        )
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRunningId(null);
    }
  }

  async function toggleActive(wf: SyntheticWorkflow) {
    try {
      const updated = await api.patchWorkflow(wf.id, {
        is_active: !wf.is_active,
      });
      setWorkflows((prev) => prev.map((w) => (w.id === wf.id ? updated : w)));
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function deleteWorkflow(wf: SyntheticWorkflow) {
    if (
      !window.confirm(
        `Delete workflow "${wf.name}"? Its run history is removed too.`
      )
    )
      return;
    try {
      await api.deleteWorkflow(wf.id);
      if (historyFor?.id === wf.id) setHistoryFor(null);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const openHistory = useCallback(async (wf: SyntheticWorkflow) => {
    setHistoryFor(wf);
    setRuns(null);
    setRunsLoading(true);
    try {
      setRuns(await api.listWorkflowRuns(wf.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRunsLoading(false);
    }
  }, []);

  const iconBtnCls =
    "rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-zinc-600 hover:text-zinc-300";

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Workflows</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Synthetic multi-step API flows — chain requests, extract values from
            one response and substitute them into the next.
          </p>
        </div>
        {!loading && !deprecated ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New workflow
          </button>
        ) : null}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">
            Workflows are deprecated and read-only.
          </p>
          <p className="mt-2 text-amber-100/80">
            Workflow definitions are now generated by AI from a
            plain-language description. Use AI config on the Config
            page instead of creating, editing, deleting, or running
            workflows manually. Existing workflows remain readable
            and exportable through the API and keep running on
            schedule until the API is removed — no data is deleted
            by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard/config"
              className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Open AI config
            </Link>
          </p>
        </div>
      ) : null}

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading && workflows.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading workflows…
        </div>
      ) : workflows.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <Workflow className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No workflows yet.</p>
          <p className="mt-1 text-xs text-zinc-500">
            Model a full user journey — login, create resource, verify it — and
            PulseGrid runs it on a schedule.
          </p>
        </div>
      ) : (
        <ul className="space-y-2">
          {workflows.map((wf) => (
            <li
              key={wf.id}
              className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
            >
              <div className="flex items-center gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {wf.name}
                    </p>
                    <StatusBadge status={wf.is_active ? wf.last_status : null} />
                    {!wf.is_active ? (
                      <span className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-zinc-500">
                        Paused
                      </span>
                    ) : null}
                  </div>
                  <p className="mt-1 text-xs text-zinc-500">
                    Every {fmtInterval(wf.interval_seconds)} ·{" "}
                    {wf.steps.length} step{wf.steps.length === 1 ? "" : "s"}
                    {wf.last_run_at
                      ? ` · Last run ${fmtDateTime(wf.last_run_at)}${
                          wf.last_duration_ms !== null
                            ? ` (${wf.last_duration_ms} ms)`
                            : ""
                        }`
                      : " · Never run"}
                  </p>
                </div>
                {deprecated ? null : (
                <button
                  onClick={() => void runNow(wf)}
                  disabled={runningId === wf.id}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-emerald-500/50 hover:text-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
                  title="Run this workflow now"
                >
                  {runningId === wf.id ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                  ) : (
                    <Play className="h-3.5 w-3.5" />
                  )}
                  Run now
                </button>
                )}
                <button
                  onClick={() => void openHistory(wf)}
                  className={iconBtnCls}
                  title="Run history"
                >
                  <History className="h-3.5 w-3.5" />
                </button>
                {deprecated ? null : (
                <>
                <button
                  onClick={() => openEdit(wf)}
                  className={iconBtnCls}
                  title="Edit workflow"
                >
                  <Pencil className="h-3.5 w-3.5" />
                </button>
                <button
                  onClick={() => void toggleActive(wf)}
                  className={iconBtnCls}
                  title={wf.is_active ? "Pause schedule" : "Resume schedule"}
                >
                  {wf.is_active ? (
                    <Pause className="h-3.5 w-3.5" />
                  ) : (
                    <Play className="h-3.5 w-3.5" />
                  )}
                </button>
                <button
                  onClick={() => void deleteWorkflow(wf)}
                  className={`${iconBtnCls} hover:border-rose-500/40 hover:text-rose-400`}
                  title="Delete workflow"
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
                </>)}
              </div>
              <div className="mt-2.5 flex flex-wrap gap-1.5">
                {wf.steps.map((step, i) => (
                  <span
                    key={i}
                    className="max-w-[260px] truncate rounded-md bg-zinc-950 px-2 py-1 font-mono text-[11px] text-zinc-500"
                    title={`${step.method} ${step.url}`}
                  >
                    {i + 1}. {step.method} {step.name}
                  </span>
                ))}
              </div>
            </li>
          ))}
        </ul>
      )}

      {/* Create/edit builder modal (hidden while deprecated) */}
      {builderOpen && !deprecated ? (
        <Modal
          title={editingId !== null ? "Edit Workflow" : "New Workflow"}
          onClose={() => setBuilderOpen(false)}
          wide
        >
          <form onSubmit={saveWorkflow} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="wf-name">
                  Name
                </label>
                <input
                  id="wf-name"
                  required
                  value={wfName}
                  onChange={(e) => setWfName(e.target.value)}
                  placeholder="Checkout journey"
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="wf-interval">
                  Run every (seconds)
                </label>
                <input
                  id="wf-interval"
                  required
                  type="number"
                  min={60}
                  max={86400}
                  value={wfInterval}
                  onChange={(e) => setWfInterval(e.target.value)}
                  className={inputCls}
                />
                <p className="mt-1 text-[11px] text-zinc-600">
                  300 = every 5 minutes. The worker runs the workflow when its
                  interval has elapsed.
                </p>
              </div>
            </div>

            <div className="space-y-3">
              {steps.map((step, i) => (
                <StepEditor
                  key={i}
                  form={step}
                  index={i}
                  total={steps.length}
                  onChange={(patch) => updateStep(i, patch)}
                  onMove={(dir) => moveStep(i, dir)}
                  onRemove={() => removeStep(i)}
                />
              ))}
              <button
                type="button"
                disabled={steps.length >= MAX_STEPS}
                onClick={() => setSteps((prev) => [...prev, emptyStep()])}
                className="inline-flex items-center gap-1.5 rounded-lg border border-dashed border-zinc-700 px-3 py-2 text-xs font-medium text-zinc-400 transition hover:border-emerald-500/50 hover:text-emerald-400 disabled:cursor-not-allowed disabled:opacity-50"
              >
                <Plus className="h-3.5 w-3.5" /> Add step
              </button>
            </div>

            <label className="flex items-center gap-2 text-sm text-zinc-300">
              <input
                type="checkbox"
                checked={wfActive}
                onChange={(e) => setWfActive(e.target.checked)}
                className="h-4 w-4 rounded border-zinc-700 bg-zinc-950 text-emerald-500 focus:ring-emerald-500/40"
              />
              Active — run automatically on schedule
            </label>

            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setBuilderOpen(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {editingId !== null ? "Save changes" : "Create workflow"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* Run history slide-over drawer */}
      {historyFor ? (
        <div className="fixed inset-0 z-50">
          <div
            className="absolute inset-0 bg-black/70 backdrop-blur-sm"
            onClick={() => setHistoryFor(null)}
          />
          <aside className="absolute inset-y-0 right-0 flex w-full max-w-md flex-col border-l border-zinc-800 bg-zinc-900 shadow-2xl">
            <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-4">
              <div className="min-w-0">
                <h2 className="truncate text-sm font-semibold text-zinc-100">
                  {historyFor.name}
                </h2>
                <p className="text-xs text-zinc-500">Recent runs, newest first</p>
              </div>
              <button
                onClick={() => setHistoryFor(null)}
                className="rounded-md p-1 text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-100"
                aria-label="Close"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="flex-1 space-y-3 overflow-y-auto p-5">
              {runsLoading ? (
                <div className="flex items-center justify-center gap-2 py-10 text-sm text-zinc-500">
                  <Loader2 className="h-4 w-4 animate-spin" /> Loading runs…
                </div>
              ) : !runs || runs.length === 0 ? (
                <p className="py-10 text-center text-sm text-zinc-500">
                  No runs yet — use Run now to execute this workflow.
                </p>
              ) : (
                runs.map((run) => <RunCard key={run.id} run={run} />)
              )}
            </div>
          </aside>
        </div>
      ) : null}
    </div>
  );
}
