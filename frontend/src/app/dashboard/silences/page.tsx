"use client";

import { useCallback, useEffect, useState } from "react";
import { BellOff, Ban, Loader2, Plus, Trash2 } from "lucide-react";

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
import type { AlertSilence, IncidentSeverity, Monitor } from "@/lib/types";

function fmtDateTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

type SilenceStatus = "active" | "upcoming" | "expired" | "disabled";

function silenceStatus(s: AlertSilence, nowMs: number): SilenceStatus {
  if (!s.is_active) return "disabled";
  const start = parseIso(s.starts_at).getTime();
  const end = parseIso(s.ends_at).getTime();
  if (nowMs < start) return "upcoming";
  if (nowMs > end) return "expired";
  return "active";
}

const STATUS_PILL: Record<SilenceStatus, string> = {
  active: "border-emerald-500/40 bg-emerald-500/10 text-emerald-400",
  upcoming: "border-sky-500/40 bg-sky-500/10 text-sky-400",
  expired: "border-zinc-700 bg-zinc-800/60 text-zinc-500",
  disabled: "border-zinc-700 bg-zinc-800/60 text-zinc-500",
};

const SEVERITIES: IncidentSeverity[] = ["critical", "major", "minor"];

export default function SilencesPage() {
  const [silences, setSilences] = useState<AlertSilence[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [deprecated, setDeprecated] = useState(false);

  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    name: "",
    monitor_id: "",
    match_severity: "",
    reason: "",
    starts_at: "",
    ends_at: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    // M7 R1: resolve the deprecation flag before loading rows so the
    // write controls never flash before the notice appears.
    try {
      setDeprecated(isAiFirstUiEnabled(await api.getAiSettings()));
    } catch {
      // Settings fetch failure fails open: keep the legacy controls.
      setDeprecated(false);
    }
    try {
      const [silenceList, monitorList] = await Promise.all([
        api.listSilences(),
        api.listMonitors(),
      ]);
      setSilences(silenceList);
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

  function scopeLabel(monitorId: number | null): string {
    if (monitorId === null) return "All monitors (org-wide)";
    return monitors.find((m) => m.id === monitorId)?.name ?? `#${monitorId}`;
  }

  async function createSilence(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.createSilence({
        name: form.name,
        monitor_id: form.monitor_id === "" ? null : Number(form.monitor_id),
        match_severity:
          form.match_severity === ""
            ? null
            : (form.match_severity as IncidentSeverity),
        reason: form.reason.trim() === "" ? null : form.reason.trim(),
        starts_at: new Date(form.starts_at).toISOString(),
        ends_at: new Date(form.ends_at).toISOString(),
      });
      setShowCreate(false);
      setForm({
        name: "",
        monitor_id: "",
        match_severity: "",
        reason: "",
        starts_at: "",
        ends_at: "",
      });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function expireSilence(s: AlertSilence) {
    try {
      await api.expireSilence(s.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function deleteSilence(s: AlertSilence) {
    if (!window.confirm(`Delete silence "${s.name}"?`)) return;
    try {
      await api.deleteSilence(s.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const nowMs = Date.now();

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Silences</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Silence incident alerts for a time window — matching alerts are
            dropped (and counted) instead of notified.
          </p>
        </div>
        {!deprecated ? (
          <button onClick={() => setShowCreate(true)} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New silence
          </button>
        ) : null}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">
            Silences are deprecated for manual writes.
          </p>
          <p className="mt-2 text-amber-100/80">
            Silences are now proposed by AI with guardrails. Use the AI
            agent triage surface, or ask the copilot on the dashboard,
            instead of creating or deleting silences manually. Existing
            silences remain readable and can still be expired until the
            API is removed — no data is deleted by this change.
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

      {loading && silences.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading silences…
        </div>
      ) : silences.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <BellOff className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No silences.</p>
          <p className="mt-1 text-xs text-zinc-500">
            Create one before known-noisy work (migrations, load tests) to
            suppress its alerts.
          </p>
        </div>
      ) : (
        <ul className="space-y-2">
          {silences.map((s) => {
            const status = silenceStatus(s, nowMs);
            return (
              <li
                key={s.id}
                className="flex items-center gap-4 rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {s.name}
                    </p>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${STATUS_PILL[status]}`}
                    >
                      {status}
                    </span>
                    <span
                      className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 text-[10px] font-semibold text-zinc-400"
                      title="Alerts suppressed by this silence"
                    >
                      {s.suppressed_count} suppressed
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-zinc-500">
                    {scopeLabel(s.monitor_id)} ·{" "}
                    {s.match_severity === null
                      ? "Any severity"
                      : `${s.match_severity} only`}{" "}
                    · {fmtDateTime(s.starts_at)} → {fmtDateTime(s.ends_at)}
                  </p>
                  {s.reason ? (
                    <p className="mt-1 truncate text-xs text-zinc-600">
                      {s.reason}
                    </p>
                  ) : null}
                </div>
                {s.is_active ? (
                  <button
                    onClick={() => void expireSilence(s)}
                    className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-amber-500/40 hover:text-amber-400"
                    title="Expire silence"
                  >
                    <Ban className="h-3.5 w-3.5" />
                  </button>
                ) : null}
                {!deprecated ? (
                  <button
                    onClick={() => void deleteSilence(s)}
                    className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                    title="Delete silence"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}

      {/* Create modal */}
      {showCreate && !deprecated ? (
        <Modal title="New Alert Silence" onClose={() => setShowCreate(false)}>
          <form onSubmit={createSilence} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="sl-name">
                Name
              </label>
              <input
                id="sl-name"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Database migration window"
                className={inputCls}
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="sl-monitor">
                  Scope
                </label>
                <select
                  id="sl-monitor"
                  value={form.monitor_id}
                  onChange={(e) =>
                    setForm({ ...form, monitor_id: e.target.value })
                  }
                  className={inputCls}
                >
                  <option value="">All monitors (org-wide)</option>
                  {monitors.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelCls} htmlFor="sl-severity">
                  Severity
                </label>
                <select
                  id="sl-severity"
                  value={form.match_severity}
                  onChange={(e) =>
                    setForm({ ...form, match_severity: e.target.value })
                  }
                  className={inputCls}
                >
                  <option value="">Any severity</option>
                  {SEVERITIES.map((sev) => (
                    <option key={sev} value={sev}>
                      {sev} only
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="sl-starts">
                  Starts
                </label>
                <input
                  id="sl-starts"
                  required
                  type="datetime-local"
                  value={form.starts_at}
                  onChange={(e) =>
                    setForm({ ...form, starts_at: e.target.value })
                  }
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="sl-ends">
                  Ends
                </label>
                <input
                  id="sl-ends"
                  required
                  type="datetime-local"
                  value={form.ends_at}
                  onChange={(e) =>
                    setForm({ ...form, ends_at: e.target.value })
                  }
                  className={inputCls}
                />
              </div>
            </div>
            <div>
              <label className={labelCls} htmlFor="sl-reason">
                Reason <span className="text-zinc-600">(optional)</span>
              </label>
              <input
                id="sl-reason"
                value={form.reason}
                onChange={(e) => setForm({ ...form, reason: e.target.value })}
                placeholder="Schema migration v42 → v43"
                className={inputCls}
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowCreate(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Create silence
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}