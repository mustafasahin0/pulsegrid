"use client";

import { useCallback, useEffect, useState } from "react";
import { CalendarClock, Loader2, Plus, Trash2 } from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type { MaintenanceWindow, Monitor } from "@/lib/types";

function fmtDateTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

type WindowStatus = "active" | "upcoming" | "past";

function windowStatus(w: MaintenanceWindow, nowMs: number): WindowStatus {
  const start = parseIso(w.starts_at).getTime();
  const end = parseIso(w.ends_at).getTime();
  if (nowMs < start) return "upcoming";
  if (nowMs > end) return "past";
  return "active";
}

const STATUS_PILL: Record<WindowStatus, string> = {
  active: "border-amber-500/40 bg-amber-500/10 text-amber-400",
  upcoming: "border-sky-500/40 bg-sky-500/10 text-sky-400",
  past: "border-zinc-700 bg-zinc-800/60 text-zinc-500",
};

export default function MaintenancePage() {
  const [windows, setWindows] = useState<MaintenanceWindow[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    title: "",
    monitor_id: "",
    starts_at: "",
    ends_at: "",
  });

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [windowList, monitorList] = await Promise.all([
        api.listMaintenanceWindows(),
        api.listMonitors(),
      ]);
      setWindows(windowList);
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

  function monitorName(monitorId: number | null): string {
    if (monitorId === null) return "All monitors (org-wide)";
    return monitors.find((m) => m.id === monitorId)?.name ?? `#${monitorId}`;
  }

  async function createWindow(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.createMaintenanceWindow({
        title: form.title,
        monitor_id: form.monitor_id === "" ? null : Number(form.monitor_id),
        starts_at: new Date(form.starts_at).toISOString(),
        ends_at: new Date(form.ends_at).toISOString(),
      });
      setShowCreate(false);
      setForm({ title: "", monitor_id: "", starts_at: "", ends_at: "" });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function cancelWindow(w: MaintenanceWindow) {
    if (!window.confirm(`Cancel maintenance window "${w.title}"?`)) return;
    try {
      await api.deleteMaintenanceWindow(w.id);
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
          <h1 className="text-xl font-semibold tracking-tight">Maintenance</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Schedule planned-maintenance windows — incidents and alerts are
            suppressed while a window is active.
          </p>
        </div>
        <button onClick={() => setShowCreate(true)} className={primaryBtnCls}>
          <Plus className="h-4 w-4" />
          Schedule window
        </button>
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading && windows.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading windows…
        </div>
      ) : windows.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <CalendarClock className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No maintenance windows.</p>
          <p className="mt-1 text-xs text-zinc-500">
            Schedule one before planned work to silence incidents and alerts.
          </p>
        </div>
      ) : (
        <ul className="space-y-2">
          {windows.map((w) => {
            const status = windowStatus(w, nowMs);
            return (
              <li
                key={w.id}
                className="flex items-center gap-4 rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
              >
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {w.title}
                    </p>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${STATUS_PILL[status]}`}
                    >
                      {status}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-zinc-500">
                    {monitorName(w.monitor_id)} · {fmtDateTime(w.starts_at)} →{" "}
                    {fmtDateTime(w.ends_at)}
                  </p>
                </div>
                {status !== "past" ? (
                  <button
                    onClick={() => void cancelWindow(w)}
                    className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                    title="Cancel window"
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
      {showCreate ? (
        <Modal title="Schedule Maintenance Window" onClose={() => setShowCreate(false)}>
          <form onSubmit={createWindow} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="mw-title">
                Title
              </label>
              <input
                id="mw-title"
                required
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                placeholder="Datacenter migration"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="mw-monitor">
                Scope
              </label>
              <select
                id="mw-monitor"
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
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="mw-starts">
                  Starts
                </label>
                <input
                  id="mw-starts"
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
                <label className={labelCls} htmlFor="mw-ends">
                  Ends
                </label>
                <input
                  id="mw-ends"
                  required
                  type="datetime-local"
                  value={form.ends_at}
                  onChange={(e) => setForm({ ...form, ends_at: e.target.value })}
                  className={inputCls}
                />
              </div>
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
                Schedule
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}