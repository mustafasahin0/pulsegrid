"use client";

import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";
import {
  Bell,
  BellRing,
  CalendarClock,
  CalendarDays,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  Globe,
  List,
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
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type {
  MaintenanceCalendarEvent,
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

function fmtTime(iso: string): string {
  return parseIso(iso).toLocaleTimeString([], {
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

/** V13.3: calendar chip colors per occurrence lifecycle status. */
const CAL_EVENT_PILL: Record<MaintenanceCalendarEvent["status"], string> = {
  upcoming:
    "border-sky-500/40 bg-sky-500/10 text-sky-300 hover:border-sky-400/70",
  active:
    "border-amber-500/40 bg-amber-500/10 text-amber-300 hover:border-amber-400/70",
  ended:
    "border-zinc-700 bg-zinc-800/60 text-zinc-400 hover:border-zinc-600",
};

/** V13.3: day-key for grouping calendar events (local calendar day). */
function dayKey(d: Date): string {
  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
}

/** V13.3: Monday-first weekday headers for the month grid. */
const CAL_WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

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
  // R0: manual window creation/cancel hides behind the effective
  // ai_first_ui flag (mirrors heartbeats / action-items /
  // saved-searches); a failed settings fetch fails open and keeps the
  // legacy forms.
  const [deprecated, setDeprecated] = useState(false);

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

  // V13.3: List/Calendar toggle + month-calendar view state.
  const [view, setView] = useState<"list" | "calendar">("list");
  const [calCursor, setCalCursor] = useState<{ year: number; month: number }>(
    () => {
      const now = new Date();
      return { year: now.getFullYear(), month: now.getMonth() };
    },
  );
  const [calEvents, setCalEvents] = useState<
    MaintenanceCalendarEvent[] | "loading" | "error"
  >("loading");
  const [selectedEvent, setSelectedEvent] =
    useState<MaintenanceCalendarEvent | null>(null);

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
    let stale = false;
    api
      .getAiSettings()
      .then((settings) => {
        if (!stale) setDeprecated(isAiFirstUiEnabled(settings));
      })
      .catch(() => {
        // Settings fetch failure fails open: keep the legacy forms.
        if (!stale) setDeprecated(false);
      });
    return () => {
      stale = true;
    };
  }, [load]);

  // V13.3: fetch the displayed grid whenever the view or month cursor moves.
  // The range is Monday-of-the-week-containing-the-1st through +42 days so
  // every visible cell (including leading/trailing padding) is covered.
  useEffect(() => {
    if (view !== "calendar") return;
    let cancelled = false;
    const first = new Date(calCursor.year, calCursor.month, 1);
    const gridStart = new Date(first);
    gridStart.setDate(first.getDate() - ((first.getDay() + 6) % 7));
    const gridEnd = new Date(gridStart);
    gridEnd.setDate(gridStart.getDate() + 42);
    setCalEvents("loading");
    void (async () => {
      try {
        const rows = await api.getMaintenanceCalendar(
          gridStart.toISOString(),
          gridEnd.toISOString(),
        );
        if (!cancelled) setCalEvents(rows);
      } catch {
        if (!cancelled) setCalEvents("error");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [view, calCursor]);

  /** The 42 day cells of the grid (6 weeks, Monday-first). */
  const gridDays = useMemo(() => {
    const first = new Date(calCursor.year, calCursor.month, 1);
    const start = new Date(first);
    start.setDate(first.getDate() - ((first.getDay() + 6) % 7));
    return Array.from({ length: 42 }, (_, i) => {
      const d = new Date(start);
      d.setDate(start.getDate() + i);
      return d;
    });
  }, [calCursor]);

  const eventsByDay = useMemo(() => {
    const map = new Map<string, MaintenanceCalendarEvent[]>();
    if (!Array.isArray(calEvents)) return map;
    for (const ev of calEvents) {
      const key = dayKey(parseIso(ev.occurrence_start));
      const list = map.get(key);
      if (list) list.push(ev);
      else map.set(key, [ev]);
    }
    return map;
  }, [calEvents]);

  function shiftMonth(delta: number) {
    setCalCursor((c) => {
      const d = new Date(c.year, c.month + delta, 1);
      return { year: d.getFullYear(), month: d.getMonth() };
    });
  }

  function goToday() {
    const now = new Date();
    setCalCursor({ year: now.getFullYear(), month: now.getMonth() });
  }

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
        <div className="flex items-center gap-2">
          {/* V13.3: List/Calendar view toggle */}
          <div className="flex rounded-lg border border-zinc-800 bg-zinc-900 p-0.5">
            <button
              onClick={() => setView("list")}
              className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                view === "list"
                  ? "bg-zinc-800 text-zinc-100"
                  : "text-zinc-500 hover:text-zinc-300"
              }`}
            >
              <List className="h-3.5 w-3.5" />
              List
            </button>
            <button
              onClick={() => setView("calendar")}
              className={`flex items-center gap-1.5 rounded-md px-3 py-1.5 text-xs font-medium transition ${
                view === "calendar"
                  ? "bg-zinc-800 text-zinc-100"
                  : "text-zinc-500 hover:text-zinc-300"
              }`}
            >
              <CalendarDays className="h-3.5 w-3.5" />
              Calendar
            </button>
          </div>
          {!deprecated ? (
            <button onClick={() => setShowCreate(true)} className={primaryBtnCls}>
              <Plus className="h-4 w-4" />
              Schedule window
            </button>
          ) : null}
        </div>
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Manual maintenance-window writes are deprecated.</p>
          <p className="mt-2 text-amber-100/80">
            Maintenance windows are now created, edited, and retired through
            the copilot — ask it in natural language instead of using the
            form. The window list, occurrence preview, notices, and
            calendar are unchanged, and API-key clients (Terraform) keep
            full write access — no windows are deleted by this change.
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
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {view === "calendar" ? (
        /* V13.3: month-calendar view of all maintenance occurrences. */
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-4">
          <div className="mb-4 flex items-center justify-between">
            <div className="flex items-center gap-1">
              <button
                onClick={() => shiftMonth(-1)}
                className="rounded-lg border border-zinc-800 p-1.5 text-zinc-400 transition hover:border-emerald-500/40 hover:text-emerald-400"
                title="Previous month"
              >
                <ChevronLeft className="h-4 w-4" />
              </button>
              <button
                onClick={() => shiftMonth(1)}
                className="rounded-lg border border-zinc-800 p-1.5 text-zinc-400 transition hover:border-emerald-500/40 hover:text-emerald-400"
                title="Next month"
              >
                <ChevronRight className="h-4 w-4" />
              </button>
            </div>
            <h2 className="text-sm font-semibold text-zinc-100">
              {new Date(calCursor.year, calCursor.month, 1).toLocaleDateString(
                [],
                { month: "long", year: "numeric" },
              )}
            </h2>
            <button
              onClick={goToday}
              className="rounded-lg border border-zinc-800 px-2.5 py-1 text-xs text-zinc-400 transition hover:border-emerald-500/40 hover:text-emerald-400"
            >
              Today
            </button>
          </div>
          <div className="grid grid-cols-7 gap-1 pb-1 text-center text-[10px] font-semibold uppercase tracking-wide text-zinc-600">
            {CAL_WEEKDAYS.map((label) => (
              <div key={label}>{label}</div>
            ))}
          </div>
          {calEvents === "loading" ? (
            <div className="flex items-center justify-center gap-2 py-16 text-sm text-zinc-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading calendar…
            </div>
          ) : calEvents === "error" ? (
            <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
              Could not load the calendar.
            </p>
          ) : (
            <div className="grid grid-cols-7 gap-1">
              {gridDays.map((d) => {
                const key = dayKey(d);
                const inMonth = d.getMonth() === calCursor.month;
                const isToday = key === dayKey(new Date());
                const dayEvents = eventsByDay.get(key) ?? [];
                return (
                  <div
                    key={key}
                    className={`min-h-[96px] rounded-lg border p-1.5 ${
                      inMonth
                        ? "border-zinc-800 bg-zinc-950/40"
                        : "border-zinc-800/40 opacity-50"
                    }`}
                  >
                    <span
                      className={`text-[11px] font-medium ${
                        isToday
                          ? "flex h-5 w-5 items-center justify-center rounded-full bg-emerald-500/15 text-emerald-400"
                          : "text-zinc-500"
                      }`}
                    >
                      {d.getDate()}
                    </span>
                    <div className="mt-1 space-y-1">
                      {dayEvents.map((ev) => (
                        <button
                          key={`${ev.id}-${ev.occurrence_start}`}
                          onClick={() => setSelectedEvent(ev)}
                          title={`${ev.title} — ${fmtDateTime(ev.starts_at)}`}
                          className={`block w-full truncate rounded border px-1.5 py-0.5 text-left text-[10px] font-medium transition ${CAL_EVENT_PILL[ev.status]}`}
                        >
                          {fmtTime(ev.occurrence_start)} {ev.title}
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      ) : loading && windows.length === 0 ? (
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
                  {status !== "past" && !deprecated ? (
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
      {showCreate && !deprecated ? (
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

      {/* V13.3: calendar event detail modal */}
      {selectedEvent ? (
        <Modal
          title={selectedEvent.title}
          onClose={() => setSelectedEvent(null)}
        >
          <div className="space-y-3 text-sm">
            <div className="flex flex-wrap items-center gap-2">
              <span
                className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${CAL_EVENT_PILL[selectedEvent.status]}`}
              >
                {selectedEvent.status}
              </span>
              {selectedEvent.is_recurring ? (
                <span className="rounded-full border border-violet-500/40 bg-violet-500/10 px-2 py-0.5 text-[10px] font-semibold text-violet-400">
                  Recurring
                </span>
              ) : null}
            </div>
            <div>
              <span className="block text-xs text-zinc-500">Starts</span>
              <span className="text-zinc-200">
                {fmtDateTime(selectedEvent.starts_at)}
              </span>
            </div>
            <div>
              <span className="block text-xs text-zinc-500">Ends</span>
              <span className="text-zinc-200">
                {fmtDateTime(selectedEvent.ends_at)}
              </span>
            </div>
            <div>
              <span className="block text-xs text-zinc-500">Scope</span>
              <span className="text-zinc-200">
                {selectedEvent.monitor_name ?? "All monitors (org-wide)"}
              </span>
            </div>
          </div>
          <div className="flex justify-end pt-4">
            <button
              type="button"
              onClick={() => setSelectedEvent(null)}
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