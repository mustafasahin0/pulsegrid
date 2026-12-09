"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Bell,
  BellRing,
  CalendarClock,
  ChevronDown,
  ChevronRight,
  Globe,
  Loader2,
  Plus,
  Trash2,
} from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type {
  MaintenanceNotice,
  MaintenanceOccurrence,
  MaintenanceRecurrence,
  MaintenanceWindow,
  Monitor,
} from "@/lib/types";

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

const WEEKDAY_OPTIONS: Array<{ value: string; label: string }> = [
  { value: "mon", label: "Mon" },
  { value: "tue", label: "Tue" },
  { value: "wed", label: "Wed" },
  { value: "thu", label: "Thu" },
  { value: "fri", label: "Fri" },
  { value: "sat", label: "Sat" },
  { value: "sun", label: "Sun" },
];

const WEEKDAY_LABEL: Record<string, string> = Object.fromEntries(
  WEEKDAY_OPTIONS.map((d) => [d.value, d.label])
);

/** "Repeats daily" / "Repeats every 2 weeks on Mon, Wed" / null for one-offs. */
function repeatsLabel(w: MaintenanceWindow): string | null {
  if (w.recurrence === "none") return null;
  const every =
    w.recurrence_interval > 1 ? `every ${w.recurrence_interval} ` : "";
  if (w.recurrence === "daily") {
    return `Repeats ${every}day${w.recurrence_interval > 1 ? "s" : ""}`;
  }
  if (w.recurrence === "weekly") {
    const days = (w.recurrence_days ?? "")
      .split(",")
      .filter(Boolean)
      .map((d) => WEEKDAY_LABEL[d] ?? d)
      .join(", ");
    return `Repeats ${every}week${w.recurrence_interval > 1 ? "s" : ""}${
      days ? ` on ${days}` : ""
    }`;
  }
  return `Repeats ${every}month${w.recurrence_interval > 1 ? "s" : ""}`;
}

interface CreateFormState {
  title: string;
  monitor_id: string;
  starts_at: string;
  ends_at: string;
  recurrence: MaintenanceRecurrence;
  recurrence_interval: string;
  recurrence_days: string[];
  recurrence_until: string;
  /** V13.2: show the window on the org's public status page (default on). */
  is_public: boolean;
  /** V13.2: email notices to status subscribers (default off). */
  notify_subscribers: boolean;
}

const EMPTY_FORM: CreateFormState = {
  title: "",
  monitor_id: "",
  starts_at: "",
  ends_at: "",
  recurrence: "none",
  recurrence_interval: "1",
  recurrence_days: [],
  recurrence_until: "",
  is_public: true,
  notify_subscribers: false,
};

/** V13.2: human labels for the three planned notice kinds. */
const NOTICE_KIND_LABEL: Record<MaintenanceNotice["kind"], string> = {
  reminder_24h: "24 h reminder",
  starting_1h: "1 h heads-up",
  started: "Start notice",
};

const NOTICE_STATUS_PILL: Record<MaintenanceNotice["status"], string> = {
  pending: "border-sky-500/40 bg-sky-500/10 text-sky-400",
  sent: "border-emerald-500/40 bg-emerald-500/10 text-emerald-400",
  failed: "border-rose-500/40 bg-rose-500/10 text-rose-400",
  skipped: "border-zinc-700 bg-zinc-800/60 text-zinc-500",
};

export default function MaintenancePage() {
  const [windows, setWindows] = useState<MaintenanceWindow[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState<CreateFormState>(EMPTY_FORM);

  // Expandable "Upcoming occurrences" per template row.
  const [expandedId, setExpandedId] = useState<number | null>(null);
  const [occurrences, setOccurrences] = useState<
    Record<number, MaintenanceOccurrence[] | "loading" | "error">
  >({});

  // V13.2: "Notices" modal — planned subscriber notices for one window.
  const [noticesWindow, setNoticesWindow] = useState<MaintenanceWindow | null>(
    null,
  );
  const [notices, setNotices] = useState<
    MaintenanceNotice[] | "loading" | "error"
  >("loading");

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

  async function toggleOccurrences(w: MaintenanceWindow) {
    if (expandedId === w.id) {
      setExpandedId(null);
      return;
    }
    setExpandedId(w.id);
    if (occurrences[w.id] === undefined) {
      setOccurrences((prev) => ({ ...prev, [w.id]: "loading" }));
      try {
        const rows = await api.listMaintenanceOccurrences(w.id, 10);
        setOccurrences((prev) => ({ ...prev, [w.id]: rows }));
      } catch {
        setOccurrences((prev) => ({ ...prev, [w.id]: "error" }));
      }
    }
  }

  async function openNotices(w: MaintenanceWindow) {
    setNoticesWindow(w);
    setNotices("loading");
    try {
      const rows = await api.listMaintenanceNotices({ window_id: w.id });
      setNotices(rows);
    } catch {
      setNotices("error");
    }
  }

  async function createWindow(e: React.FormEvent) {
    e.preventDefault();
    const recurring = form.recurrence !== "none";
    if (recurring && form.recurrence === "weekly" && form.recurrence_days.length === 0) {
      setError("Pick at least one weekday for a weekly recurrence.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.createMaintenanceWindow({
        title: form.title,
        monitor_id: form.monitor_id === "" ? null : Number(form.monitor_id),
        starts_at: new Date(form.starts_at).toISOString(),
        ends_at: new Date(form.ends_at).toISOString(),
        ...(recurring
          ? {
              recurrence: form.recurrence,
              recurrence_interval: Number(form.recurrence_interval) || 1,
              recurrence_days:
                form.recurrence === "weekly"
                  ? form.recurrence_days.join(",")
                  : null,
              recurrence_until: form.recurrence_until
                ? new Date(form.recurrence_until).toISOString()
                : null,
            }
          : {}),
        is_public: form.is_public,
        notify_subscribers: form.notify_subscribers,
      });
      setShowCreate(false);
      setForm(EMPTY_FORM);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function cancelWindow(w: MaintenanceWindow) {
    const series = w.recurrence !== "none";
    const message = series
      ? `Cancel the recurring window "${w.title}"? All of its future occurrences are removed too.`
      : `Cancel maintenance window "${w.title}"?`;
    if (!window.confirm(message)) return;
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
            const repeats = repeatsLabel(w);
            const expanded = expandedId === w.id;
            const rows = occurrences[w.id];
            return (
              <li
                key={w.id}
                className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
              >
                <div className="flex items-center gap-4">
                  <div className="min-w-0 flex-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <p className="truncate text-sm font-medium text-zinc-100">
                        {w.title}
                      </p>
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${STATUS_PILL[status]}`}
                      >
                        {status}
                      </span>
                      {repeats ? (
                        <span className="rounded-full border border-violet-500/40 bg-violet-500/10 px-2 py-0.5 text-[10px] font-semibold text-violet-400">
                          {repeats}
                        </span>
                      ) : null}
                      {/* V13.2 flags: public exposure + subscriber notices. */}
                      {w.is_public ? (
                        <Globe
                          className="h-3.5 w-3.5 text-sky-400"
                          aria-label="Shown on public status page"
                        >
                          <title>Shown on public status page</title>
                        </Globe>
                      ) : null}
                      {w.notify_subscribers ? (
                        <BellRing
                          className="h-3.5 w-3.5 text-emerald-400"
                          aria-label="Email notices for status subscribers"
                        >
                          <title>Email notices for status subscribers</title>
                        </BellRing>
                      ) : null}
                    </div>
                    <p className="mt-1 text-xs text-zinc-500">
                      {monitorName(w.monitor_id)} · {fmtDateTime(w.starts_at)} →{" "}
                      {fmtDateTime(w.ends_at)}
                      {w.next_occurrence_at ? (
                        <>
                          {" · Next: "}
                          <span className="text-zinc-400">
                            {fmtDateTime(w.next_occurrence_at)}
                          </span>
                        </>
                      ) : null}
                    </p>
                    {repeats ? (
                      <button
                        onClick={() => void toggleOccurrences(w)}
                        className="mt-2 flex items-center gap-1 text-xs text-zinc-500 transition hover:text-zinc-300"
                      >
                        {expanded ? (
                          <ChevronDown className="h-3.5 w-3.5" />
                        ) : (
                          <ChevronRight className="h-3.5 w-3.5" />
                        )}
                        Upcoming occurrences
                      </button>
                    ) : null}
                  </div>
                  <button
                    onClick={() => void openNotices(w)}
                    className="rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-emerald-500/40 hover:text-emerald-400"
                    title="Planned notices for this window"
                  >
                    <Bell className="h-3.5 w-3.5" />
                  </button>
                  {status !== "past" ? (
                    <button
                      onClick={() => void cancelWindow(w)}
                      className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                      title={
                        repeats
                          ? "Cancel series (removes future occurrences)"
                          : "Cancel window"
                      }
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  ) : null}
                </div>
                {expanded && repeats ? (
                  <div className="mt-3 border-t border-zinc-800 pt-3">
                    {rows === "loading" ? (
                      <p className="flex items-center gap-2 text-xs text-zinc-500">
                        <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading…
                      </p>
                    ) : rows === "error" ? (
                      <p className="text-xs text-rose-400">
                        Could not load occurrences.
                      </p>
                    ) : rows && rows.length > 0 ? (
                      <ul className="space-y-1">
                        {rows.map((occ) => (
                          <li
                            key={occ.starts_at}
                            className="text-xs text-zinc-400"
                          >
                            {fmtDateTime(occ.starts_at)} →{" "}
                            {fmtDateTime(occ.ends_at)}
                          </li>
                        ))}
                      </ul>
                    ) : (
                      <p className="text-xs text-zinc-500">
                        No upcoming occurrences.
                      </p>
                    )}
                  </div>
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
                  onChange={(e) =>
                    setForm({ ...form, ends_at: e.target.value })
                  }
                  className={inputCls}
                />
              </div>
            </div>

            {/* V13.1 recurrence */}
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="mw-recurrence">
                  Repeats
                </label>
                <select
                  id="mw-recurrence"
                  value={form.recurrence}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      recurrence: e.target.value as MaintenanceRecurrence,
                    })
                  }
                  className={inputCls}
                >
                  <option value="none">Does not repeat</option>
                  <option value="daily">Daily</option>
                  <option value="weekly">Weekly</option>
                  <option value="monthly">Monthly</option>
                </select>
              </div>
              {form.recurrence !== "none" ? (
                <div>
                  <label className={labelCls} htmlFor="mw-interval">
                    {form.recurrence === "daily"
                      ? "Every N days"
                      : form.recurrence === "weekly"
                        ? "Every N weeks"
                        : "Every N months"}
                  </label>
                  <input
                    id="mw-interval"
                    type="number"
                    min={1}
                    max={12}
                    required
                    value={form.recurrence_interval}
                    onChange={(e) =>
                      setForm({ ...form, recurrence_interval: e.target.value })
                    }
                    className={inputCls}
                  />
                </div>
              ) : null}
            </div>
            {form.recurrence === "weekly" ? (
              <div>
                <span className={labelCls}>Weekdays</span>
                <div className="mt-1 flex flex-wrap gap-2">
                  {WEEKDAY_OPTIONS.map((day) => {
                    const checked = form.recurrence_days.includes(day.value);
                    return (
                      <label
                        key={day.value}
                        className={`flex cursor-pointer items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs transition ${
                          checked
                            ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
                            : "border-zinc-800 text-zinc-500 hover:text-zinc-300"
                        }`}
                      >
                        <input
                          type="checkbox"
                          className="sr-only"
                          checked={checked}
                          onChange={(e) =>
                            setForm({
                              ...form,
                              recurrence_days: e.target.checked
                                ? [...form.recurrence_days, day.value]
                                : form.recurrence_days.filter(
                                    (d) => d !== day.value,
                                  ),
                            })
                          }
                        />
                        {day.label}
                      </label>
                    );
                  })}
                </div>
              </div>
            ) : null}
            {form.recurrence !== "none" ? (
              <div>
                <label className={labelCls} htmlFor="mw-recurrence-until">
                  Until (optional)
                </label>
                <input
                  id="mw-recurrence-until"
                  type="datetime-local"
                  value={form.recurrence_until}
                  onChange={(e) =>
                    setForm({ ...form, recurrence_until: e.target.value })
                  }
                  className={inputCls}
                />
                <p className="mt-1 text-xs text-zinc-600">
                  Last occurrence start; leave empty for an open-ended series.
                </p>
              </div>
            ) : null}

            {/* V13.2: public exposure + subscriber notice opt-in */}
            <div className="space-y-2">
              <label className="flex cursor-pointer items-start gap-2.5">
                <input
                  type="checkbox"
                  checked={form.is_public}
                  onChange={(e) =>
                    setForm({ ...form, is_public: e.target.checked })
                  }
                  className="mt-0.5 h-4 w-4 rounded border-zinc-700 bg-zinc-950 text-emerald-500 focus:ring-emerald-500/40"
                />
                <span>
                  <span className="block text-sm text-zinc-200">
                    Show on public status page
                  </span>
                  <span className="block text-xs text-zinc-500">
                    Visitors of the org status page see this window under
                    “Scheduled maintenance”.
                  </span>
                </span>
              </label>
              <label className="flex cursor-pointer items-start gap-2.5">
                <input
                  type="checkbox"
                  checked={form.notify_subscribers}
                  onChange={(e) =>
                    setForm({ ...form, notify_subscribers: e.target.checked })
                  }
                  className="mt-0.5 h-4 w-4 rounded border-zinc-700 bg-zinc-950 text-emerald-500 focus:ring-emerald-500/40"
                />
                <span>
                  <span className="block text-sm text-zinc-200">
                    Email status subscribers
                  </span>
                  <span className="block text-xs text-zinc-500">
                    Subscribers get notices 24 h before, 1 h before, and when
                    the window starts.
                  </span>
                </span>
              </label>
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

      {/* V13.2: planned notices modal */}
      {noticesWindow ? (
        <Modal
          title={`Notices — ${noticesWindow.title}`}
          onClose={() => setNoticesWindow(null)}
        >
          {notices === "loading" ? (
            <p className="flex items-center gap-2 py-6 text-sm text-zinc-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading notices…
            </p>
          ) : notices === "error" ? (
            <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
              Could not load notices.
            </p>
          ) : notices.length === 0 ? (
            <p className="py-6 text-center text-sm text-zinc-500">
              No planned notices for this window. Enable “Email status
              subscribers” on a window to schedule reminders.
            </p>
          ) : (
            <ul className="space-y-2">
              {notices.map((n) => (
                <li
                  key={n.id}
                  className="rounded-lg border border-zinc-800 bg-zinc-950/40 px-4 py-3"
                >
                  <div className="flex items-center justify-between gap-3">
                    <p className="text-sm font-medium text-zinc-100">
                      {NOTICE_KIND_LABEL[n.kind] ?? n.kind}
                    </p>
                    <span
                      className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${NOTICE_STATUS_PILL[n.status] ?? NOTICE_STATUS_PILL.pending}`}
                    >
                      {n.status}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-zinc-500">
                    Scheduled {fmtDateTime(n.scheduled_for)}
                    {n.sent_at ? ` · sent ${fmtDateTime(n.sent_at)}` : ""}
                  </p>
                  {n.error_message ? (
                    <p className="mt-1 text-xs text-rose-400">
                      {n.error_message}
                    </p>
                  ) : null}
                </li>
              ))}
            </ul>
          )}
          <div className="flex justify-end pt-4">
            <button
              type="button"
              onClick={() => setNoticesWindow(null)}
              className={secondaryBtnCls}
            >
              Close
            </button>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}