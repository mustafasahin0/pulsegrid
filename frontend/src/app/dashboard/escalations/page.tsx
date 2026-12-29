"use client";

import { useCallback, useEffect, useState } from "react";
import { ArrowRight, Loader2, Pencil, Plus, Siren, Trash2, X } from "lucide-react";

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
import type { AlertChannel, EscalationPolicy } from "@/lib/types";

/** One editable step row in the create/edit modal (string inputs). */
interface StepForm {
  alert_channel_id: string;
  delay_minutes: string;
}

interface PolicyForm {
  id: number | null;
  name: string;
  description: string;
  steps: StepForm[];
}

const EMPTY_POLICY: PolicyForm = {
  id: null,
  name: "",
  description: "",
  steps: [{ alert_channel_id: "", delay_minutes: "0" }],
};

/** "0m" → "immediately"; otherwise a compact human duration. */
function fmtDelay(minutes: number): string {
  if (minutes <= 0) return "immediately";
  if (minutes < 60) return `${minutes}m later`;
  if (minutes < 1440) {
    const h = Math.floor(minutes / 60);
    const m = minutes % 60;
    return m ? `${h}h ${m}m later` : `${h}h later`;
  }
  const d = Math.floor(minutes / 1440);
  const h = Math.floor((minutes % 1440) / 60);
  return h ? `${d}d ${h}h later` : `${d}d later`;
}

export default function EscalationsPage() {
  const [policies, setPolicies] = useState<EscalationPolicy[]>([]);
  const [channels, setChannels] = useState<AlertChannel[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const [form, setForm] = useState<PolicyForm>(EMPTY_POLICY);
  // R0: manual create/edit/delete hide behind the effective ai_first_ui
  // flag (mirrors silences/runbooks); a failed settings fetch fails
  // open and keeps the legacy controls.
  const [deprecated, setDeprecated] = useState(false);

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
      const [policyList, channelList] = await Promise.all([
        api.listEscalationPolicies(),
        api.listAlertChannels(),
      ]);
      setPolicies(policyList);
      setChannels(channelList);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  function channelTypeLabel(type: string): string {
    switch (type) {
      case "telegram":
        return "Telegram";
      case "discord":
        return "Discord";
      case "teams":
        return "Microsoft Teams";
      case "email":
        return "Email";
      default:
        return "Slack";
    }
  }

  function channelLabel(channelId: number): string {
    const ch = channels.find((c) => c.id === channelId);
    if (!ch) return `channel #${channelId}`;
    return channelTypeLabel(ch.type);
  }

  function openCreate() {
    setForm(EMPTY_POLICY);
    setShowEditor(true);
  }

  function openEdit(policy: EscalationPolicy) {
    setForm({
      id: policy.id,
      name: policy.name,
      description: policy.description ?? "",
      steps: policy.steps.map((s) => ({
        alert_channel_id: String(s.alert_channel_id),
        delay_minutes: String(s.delay_minutes),
      })),
    });
    setShowEditor(true);
  }

  function updateStep(index: number, patch: Partial<StepForm>) {
    setForm((f) => ({
      ...f,
      steps: f.steps.map((s, i) => (i === index ? { ...s, ...patch } : s)),
    }));
  }

  async function submitPolicy(e: React.FormEvent) {
    e.preventDefault();
    const steps = form.steps
      .filter((s) => s.alert_channel_id !== "")
      .map((s) => ({
        alert_channel_id: Number(s.alert_channel_id),
        delay_minutes: Math.max(0, Number(s.delay_minutes) || 0),
      }));
    if (steps.length === 0) {
      setError("Add at least one step with an alert channel.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const payload = {
        name: form.name.trim(),
        description: form.description.trim() || null,
        steps,
      };
      if (form.id === null) {
        await api.createEscalationPolicy(payload);
      } else {
        await api.patchEscalationPolicy(form.id, payload);
      }
      setShowEditor(false);
      setForm(EMPTY_POLICY);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deletePolicy(policy: EscalationPolicy) {
    if (
      !window.confirm(
        `Delete escalation policy "${policy.name}"? Monitors using it fall back to no escalation.`
      )
    )
      return;
    try {
      await api.deleteEscalationPolicy(policy.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const noChannels = channels.length === 0;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Escalations</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            On-call escalation policies notify alert channels step by step while
            an incident stays open and unacknowledged. Bind one to a monitor to
            activate it.
          </p>
        </div>
        {!deprecated ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New policy
          </button>
        ) : null}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Manual escalation policy writes are deprecated.</p>
          <p className="mt-2 text-amber-100/80">
            Escalation policies are now created through the AI copilot — ask it in
            natural language instead of using the form. The policy list and
            detail views, and the worker escalation engine that fires existing
            policies, remain available until the API is removed — no policies
            are deleted by this change.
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

      {error && !showEditor ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {noChannels && !loading ? (
        <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-400">
          You need at least one alert channel (Slack or email) before policies
          can notify anyone — create one under Settings → Alert channels.
        </p>
      ) : null}

      {loading && policies.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading policies…
        </div>
      ) : policies.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <Siren className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No escalation policies yet.</p>
          <p className="mt-1 text-xs text-zinc-500">
            Create one to page your on-call rotation as incidents age.
          </p>
        </div>
      ) : (
        <ul className="space-y-2">
          {policies.map((policy) => (
            <li
              key={policy.id}
              className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
            >
              <div className="flex items-center gap-4">
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-zinc-100">
                    {policy.name}
                  </p>
                  {policy.description ? (
                    <p className="mt-0.5 truncate text-xs text-zinc-500">
                      {policy.description}
                    </p>
                  ) : null}
                </div>
                {!deprecated ? (
                  <>
                    <button
                      onClick={() => openEdit(policy)}
                      className="rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-emerald-500/40 hover:text-emerald-400"
                      title="Edit policy"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => void deletePolicy(policy)}
                      className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                      title="Delete policy"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </>
                ) : null}
              </div>
              <ol className="mt-3 space-y-1.5">
                {policy.steps.map((step) => (
                  <li
                    key={step.id}
                    className="flex items-center gap-2 rounded-lg bg-zinc-950 px-3 py-2 text-xs text-zinc-400"
                  >
                    <span className="flex h-5 w-5 items-center justify-center rounded-full bg-zinc-800 text-[10px] font-semibold text-zinc-300">
                      {step.step_order}
                    </span>
                    <ArrowRight className="h-3 w-3 text-zinc-600" />
                    <span className="font-medium text-zinc-200">
                      {channelLabel(step.alert_channel_id)}
                    </span>
                    <span className="text-zinc-500">{fmtDelay(step.delay_minutes)}</span>
                  </li>
                ))}
              </ol>
            </li>
          ))}
        </ul>
      )}

      {/* Create / edit modal */}
      {showEditor && !deprecated ? (
        <Modal
          title={form.id === null ? "New Escalation Policy" : "Edit Escalation Policy"}
          onClose={() => setShowEditor(false)}
        >
          <form onSubmit={submitPolicy} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="pol-name">
                Name
              </label>
              <input
                id="pol-name"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Primary on-call"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="pol-desc">
                Description <span className="text-zinc-600">(optional)</span>
              </label>
              <input
                id="pol-desc"
                value={form.description}
                onChange={(e) => setForm({ ...form, description: e.target.value })}
                placeholder="Follow the runbook, then page the secondary."
                className={inputCls}
              />
            </div>

            <div>
              <span className={labelCls}>Steps</span>
              <div className="space-y-2">
                {form.steps.map((step, i) => (
                  <div key={i} className="flex items-end gap-2">
                    <div className="flex-1">
                      {i === 0 ? (
                        <p className="mb-1 text-[11px] text-zinc-600">
                          Notify this channel…
                        </p>
                      ) : (
                        <p className="mb-1 text-[11px] text-zinc-600">
                          …then this channel, after the delay on the left
                        </p>
                      )}
                      <select
                        required
                        value={step.alert_channel_id}
                        onChange={(e) =>
                          updateStep(i, { alert_channel_id: e.target.value })
                        }
                        className={inputCls}
                      >
                        <option value="" disabled>
                          {noChannels ? "No alert channels yet" : "Alert channel…"}
                        </option>
                        {channels.map((ch) => (
                          <option key={ch.id} value={ch.id}>
                            {channelTypeLabel(ch.type)} #{ch.id}
                            {ch.is_active ? "" : " (paused)"}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div className="w-32">
                      <p className="mb-1 text-[11px] text-zinc-600">
                        {i === 0 ? "Delay (min)" : "Wait (min)"}
                      </p>
                      <input
                        type="number"
                        min={0}
                        max={10080}
                        value={step.delay_minutes}
                        onChange={(e) =>
                          updateStep(i, { delay_minutes: e.target.value })
                        }
                        className={inputCls}
                      />
                    </div>
                    {form.steps.length > 1 ? (
                      <button
                        type="button"
                        onClick={() =>
                          setForm((f) => ({
                            ...f,
                            steps: f.steps.filter((_, j) => j !== i),
                          }))
                        }
                        className="mb-0.5 rounded-lg border border-zinc-800 p-2 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                        title="Remove step"
                      >
                        <X className="h-3.5 w-3.5" />
                      </button>
                    ) : (
                      <div className="w-[34px]" />
                    )}
                  </div>
                ))}
              </div>
              <button
                type="button"
                onClick={() =>
                  setForm((f) => ({
                    ...f,
                    steps: [
                      ...f.steps,
                      { alert_channel_id: "", delay_minutes: "15" },
                    ],
                  }))
                }
                className="mt-2 inline-flex items-center gap-1.5 text-xs font-medium text-emerald-400 transition hover:text-emerald-300"
              >
                <Plus className="h-3.5 w-3.5" /> Add step
              </button>
              <p className="mt-2 text-[11px] text-zinc-600">
                Step 1 fires as soon as the incident opens (delay 0). Each later
                step waits its delay after the previous one — escalation stops
                the moment anyone acknowledges the incident.
              </p>
            </div>

            {error ? (
              <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
                {error}
              </p>
            ) : null}

            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowEditor(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy || noChannels}
                className={primaryBtnCls}
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {form.id === null ? "Create policy" : "Save changes"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}