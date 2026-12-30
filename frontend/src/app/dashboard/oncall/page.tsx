"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Calendar,
  Copy,
  Loader2,
  Pencil,
  Plus,
  Trash2,
  UserCheck,
  X,
} from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { parseIso } from "@/lib/time";
import type {
  OnCallCalendarToken,
  OnCallCurrent,
  OnCallOverride,
  OnCallRotationType,
  OnCallSchedule,
} from "@/lib/types";

interface ParticipantForm {
  name: string;
  email: string;
}

interface ScheduleForm {
  id: number | null;
  name: string;
  timezone: string;
  rotation_type: OnCallRotationType;
  handoff_hour_utc: string;
  participants: ParticipantForm[];
}

interface OverrideForm {
  responder_name: string;
  responder_email: string;
  starts_at: string;
  ends_at: string;
  reason: string;
}

const EMPTY_FORM: ScheduleForm = {
  id: null,
  name: "",
  timezone: "UTC",
  rotation_type: "weekly",
  handoff_hour_utc: "9",
  participants: [{ name: "", email: "" }],
};

function fmtTime(iso: string | null): string {
  if (!iso) return "—";
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** datetime-local value for a Date, in the browser's local timezone. */
function toLocalInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
}

function SourceBadge({ source }: { source: OnCallCurrent["source"] }) {
  const cls =
    source === "override"
      ? "border-amber-500/30 bg-amber-500/10 text-amber-400"
      : source === "rotation"
        ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-400"
        : "border-zinc-700 bg-zinc-800/50 text-zinc-400";
  const label =
    source === "override"
      ? "override active"
      : source === "rotation"
        ? "rotation"
        : "no participants";
  return (
    <span
      className={`rounded-full border px-2 py-0.5 text-[10px] font-medium uppercase tracking-wider ${cls}`}
    >
      {label}
    </span>
  );
}

export default function OncallPage() {
  const [schedules, setSchedules] = useState<OnCallSchedule[]>([]);
  const [currents, setCurrents] = useState<Record<number, OnCallCurrent | null>>(
    {}
  );
  const [overrides, setOverrides] = useState<Record<number, OnCallOverride[]>>(
    {}
  );
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // R0: manual schedule create/edit/delete hide behind the effective
  // ai_first_ui flag; a failed settings fetch fails open and keeps the
  // legacy controls. Override and calendar-feed panels stay available.
  const [deprecated, setDeprecated] = useState(false);
  const [showEditor, setShowEditor] = useState(false);
  const [form, setForm] = useState<ScheduleForm>(EMPTY_FORM);
  const [expandedId, setExpandedId] = useState<number | null>(null);
  // V15.4: .ics calendar feed panel (minted tokens kept per schedule).
  const [feedFor, setFeedFor] = useState<number | null>(null);
  const [feedTokens, setFeedTokens] = useState<
    Record<number, OnCallCalendarToken>
  >({});
  const [feedBusy, setFeedBusy] = useState(false);
  const [copiedFeedId, setCopiedFeedId] = useState<number | null>(null);
  const [overrideFor, setOverrideFor] = useState<number | null>(null);
  const [overrideForm, setOverrideForm] = useState<OverrideForm | null>(null);

  const load = useCallback(async () => {
    // R0/R1: resolve the deprecation flag before loading rows so the
    // write controls never flash before the notice appears.
    try {
      setDeprecated(isAiFirstUiEnabled(await api.getAiSettings()));
    } catch {
      // Settings fetch failure fails open: keep the legacy controls.
      setDeprecated(false);
    }
    setLoading(true);
    setError(null);
    try {
      const list = await api.listOncallSchedules();
      setSchedules(list);
      const currentRows = await Promise.all(
        list.map((s) => api.getOncallCurrent(s.id).catch(() => null))
      );
      setCurrents(Object.fromEntries(list.map((s, i) => [s.id, currentRows[i]])));
      const overrideRows = await Promise.all(
        list.map((s) => api.listOncallOverrides(s.id).catch(() => []))
      );
      setOverrides(
        Object.fromEntries(list.map((s, i) => [s.id, overrideRows[i]]))
      );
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
    setForm(EMPTY_FORM);
    setShowEditor(true);
  }

  function openEdit(schedule: OnCallSchedule) {
    setForm({
      id: schedule.id,
      name: schedule.name,
      timezone: schedule.timezone,
      rotation_type: schedule.rotation_type,
      handoff_hour_utc: String(schedule.handoff_hour_utc),
      participants:
        schedule.participants.length > 0
          ? schedule.participants.map((p) => ({ name: p.name, email: p.email }))
          : [{ name: "", email: "" }],
    });
    setShowEditor(true);
  }

  function updateParticipant(index: number, patch: Partial<ParticipantForm>) {
    setForm((prev) => ({
      ...prev,
      participants: prev.participants.map((p, i) =>
        i === index ? { ...p, ...patch } : p
      ),
    }));
  }

  async function submitSchedule(e: React.FormEvent) {
    e.preventDefault();
    const participants = form.participants
      .map((p) => ({ name: p.name.trim(), email: p.email.trim() }))
      .filter((p) => p.name && p.email);
    if (!form.name.trim()) {
      setError("Schedule name is required.");
      return;
    }
    if (participants.length === 0) {
      setError("Add at least one participant with a name and email.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const payload = {
        name: form.name.trim(),
        timezone: form.timezone.trim() || "UTC",
        rotation_type: form.rotation_type,
        handoff_hour_utc: Math.min(
          23,
          Math.max(0, Number(form.handoff_hour_utc) || 0)
        ),
        participants,
      };
      if (form.id === null) await api.createOncallSchedule(payload);
      else await api.patchOncallSchedule(form.id, payload);
      setShowEditor(false);
      setForm(EMPTY_FORM);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteSchedule(schedule: OnCallSchedule) {
    if (
      !window.confirm(
        `Delete "${schedule.name}"? Its rotation overrides will be removed too.`
      )
    ) {
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.deleteOncallSchedule(schedule.id);
      if (expandedId === schedule.id) setExpandedId(null);
      if (feedFor === schedule.id) setFeedFor(null);
      if (overrideFor === schedule.id) {
        setOverrideFor(null);
        setOverrideForm(null);
      }
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function openOverrideForm(schedule: OnCallSchedule) {
    const now = new Date();
    const end = new Date(now.getTime() + 8 * 3600 * 1000);
    setOverrideForm({
      responder_name: "",
      responder_email: "",
      starts_at: toLocalInput(now),
      ends_at: toLocalInput(end),
      reason: "",
    });
    setOverrideFor(schedule.id);
    setExpandedId(schedule.id);
  }

  async function submitOverride(e: React.FormEvent) {
    e.preventDefault();
    if (overrideFor === null || !overrideForm) return;
    const starts = new Date(overrideForm.starts_at);
    const ends = new Date(overrideForm.ends_at);
    if (Number.isNaN(starts.getTime()) || Number.isNaN(ends.getTime())) {
      setError("Enter valid start and end times for the override.");
      return;
    }
    if (ends <= starts) {
      setError("The override end must be after its start.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await api.createOncallOverride(overrideFor, {
        responder_name: overrideForm.responder_name.trim(),
        responder_email: overrideForm.responder_email.trim(),
        starts_at: starts.toISOString(),
        ends_at: ends.toISOString(),
        reason: overrideForm.reason.trim() || null,
      });
      setOverrideFor(null);
      setOverrideForm(null);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Open the calendar-feed panel, minting-or-returning the token
   *  (owner/admin; stable until revoked). */
  async function openCalendarFeed(schedule: OnCallSchedule) {
    if (feedFor === schedule.id) {
      setFeedFor(null);
      return;
    }
    setFeedFor(schedule.id);
    if (feedTokens[schedule.id]) return;
    setFeedBusy(true);
    setError(null);
    try {
      const token = await api.mintOncallCalendarToken(schedule.id);
      setFeedTokens((prev) => ({ ...prev, [schedule.id]: token }));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setFeedBusy(false);
    }
  }

  async function revokeCalendarFeed(schedule: OnCallSchedule) {
    if (
      !window.confirm(
        `Revoke the calendar feed for "${schedule.name}"? Existing calendar subscriptions will stop working until a new token is minted.`
      )
    ) {
      return;
    }
    setFeedBusy(true);
    setError(null);
    try {
      await api.revokeOncallCalendarToken(schedule.id);
      setFeedTokens((prev) => {
        const next = { ...prev };
        delete next[schedule.id];
        return next;
      });
      setFeedFor(null);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setFeedBusy(false);
    }
  }

  function copyFeedUrl(scheduleId: number) {
    const token = feedTokens[scheduleId];
    if (!token) return;
    void navigator.clipboard
      ?.writeText(`${window.location.origin}${token.feed_path}`)
      .then(() => setCopiedFeedId(scheduleId))
      .catch(() => setCopiedFeedId(null));
  }

  async function deleteOverride(scheduleId: number, overrideId: number) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteOncallOverride(scheduleId, overrideId);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="mx-auto max-w-5xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">On-call</h1>
          <p className="mt-1 text-sm text-zinc-400">
            Rotation schedules and temporary coverage overrides.
          </p>
        </div>
        {!deprecated ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New schedule
          </button>
        ) : null}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Manual schedule writes are deprecated.</p>
          <p className="mt-2 text-amber-100/80">
            On-call schedules are now created and edited through the AI copilot
            — ask it in natural language instead of using the form. The schedule
            list, currently-on-call view, overrides, and calendar feeds remain
            available until the API is removed — no schedules are deleted by
            this change.
          </p>
        </div>
      ) : null}

      {error && !showEditor && overrideFor === null ? (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      ) : null}

      {loading ? (
        <div className="flex items-center gap-2 py-12 text-sm text-zinc-400">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading schedules…
        </div>
      ) : schedules.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/40 px-6 py-12 text-center">
          <UserCheck className="mx-auto h-8 w-8 text-zinc-600" />
          <p className="mt-3 text-sm font-medium text-zinc-300">
            No on-call schedules yet
          </p>
          <p className="mt-1 text-sm text-zinc-500">
            {deprecated
              ? "Ask the AI copilot to create a rotation to always know who is on call."
              : "Create a rotation to always know who is on call."}
          </p>
        </div>
      ) : (
        <>
          {/* Currently on-call cards */}
          <section>
            <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-500">
              Currently on call
            </h2>
            <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
              {schedules.map((schedule) => {
                const current = currents[schedule.id];
                return (
                  <div
                    key={schedule.id}
                    className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4"
                  >
                    <div className="flex items-start justify-between gap-2">
                      <p className="truncate text-sm font-medium text-zinc-200">
                        {schedule.name}
                      </p>
                      {current ? <SourceBadge source={current.source} /> : null}
                    </div>
                    {current === undefined || current === null ? (
                      <p className="mt-3 text-sm italic text-zinc-500">
                        Status unavailable
                      </p>
                    ) : current.responder ? (
                      <div className="mt-3">
                        <p className="text-base font-semibold text-zinc-100">
                          {current.responder.name}
                        </p>
                        <p className="truncate text-xs text-zinc-400">
                          {current.responder.email}
                        </p>
                      </div>
                    ) : (
                      <p className="mt-3 text-sm italic text-zinc-500">
                        No participants configured
                      </p>
                    )}
                    <p className="mt-3 text-xs text-zinc-500">
                      {current && current.source === "override"
                        ? "Covering until"
                        : "Next handoff"}{" "}
                      · {fmtTime(current?.next_handoff_at ?? null)}
                    </p>
                  </div>
                );
              })}
            </div>
          </section>

          {/* Schedule list */}
          <section className="space-y-3">
            <h2 className="text-sm font-semibold uppercase tracking-wider text-zinc-500">
              Schedules
            </h2>
            {schedules.map((schedule) => {
              const scheduleOverrides = overrides[schedule.id] ?? [];
              const expanded = expandedId === schedule.id;
              const showOverrideForm = overrideFor === schedule.id;
              return (
                <div
                  key={schedule.id}
                  className="rounded-xl border border-zinc-800 bg-zinc-900/40 p-4"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium text-zinc-100">
                        {schedule.name}
                      </p>
                      <p className="mt-0.5 text-xs text-zinc-500">
                        {schedule.rotation_type === "daily"
                          ? "Daily"
                          : "Weekly"}{" "}
                        · handoff{" "}
                        {String(schedule.handoff_hour_utc).padStart(2, "0")}:00
                        UTC
                        {schedule.timezone && schedule.timezone !== "UTC"
                          ? ` · ${schedule.timezone}`
                          : ""}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-1.5">
                      {!deprecated ? (
                        <button
                          onClick={() => openEdit(schedule)}
                          className="rounded-lg p-1.5 text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-200"
                          title="Edit rotation"
                        >
                          <Pencil className="h-4 w-4" />
                        </button>
                      ) : null}
                      <button
                        onClick={() =>
                          showOverrideForm
                            ? setOverrideFor(null)
                            : openOverrideForm(schedule)
                        }
                        className="rounded-lg p-1.5 text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-200"
                        title="Add override"
                      >
                        <Plus className="h-4 w-4" />
                      </button>
                      <button
                        onClick={() => void openCalendarFeed(schedule)}
                        className="inline-flex items-center gap-1.5 rounded-lg px-2 py-1 text-xs text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-200"
                        title="Public .ics calendar feed (next 90 days)"
                      >
                        <Calendar className="h-3.5 w-3.5" />
                        Calendar feed
                      </button>
                      <button
                        onClick={() =>
                          setExpandedId(expanded ? null : schedule.id)
                        }
                        className="rounded-lg px-2 py-1 text-xs text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-200"
                      >
                        {expanded ? "Hide" : "Overrides"}
                        {scheduleOverrides.length > 0
                          ? ` (${scheduleOverrides.length})`
                          : ""}
                      </button>
                      {!deprecated ? (
                        <button
                          onClick={() => void deleteSchedule(schedule)}
                          className="rounded-lg p-1.5 text-zinc-400 transition hover:bg-rose-500/10 hover:text-rose-400"
                          title="Delete schedule"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      ) : null}
                    </div>
                  </div>

                  <ol className="mt-3 flex flex-wrap gap-1.5">
                    {schedule.participants.map((p, i) => (
                      <li
                        key={`${p.email}-${i}`}
                        className="flex items-center gap-1.5 rounded-lg bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-300"
                      >
                        <span className="flex h-4 w-4 items-center justify-center rounded-full bg-zinc-800 text-[9px] font-semibold text-zinc-400">
                          {i + 1}
                        </span>
                        <span className="font-medium text-zinc-200">
                          {p.name}
                        </span>
                        <span className="text-zinc-500">{p.email}</span>
                      </li>
                    ))}
                  </ol>

                  {feedFor === schedule.id ? (
                    <div className="mt-3 space-y-2 rounded-lg border border-zinc-800 bg-zinc-950 px-3 py-2.5 text-xs">
                      {feedTokens[schedule.id] ? (
                        <>
                          <p className="text-zinc-400">
                            Subscribe any calendar app to this URL for the
                            next 90 days of on-call (overrides included).
                            Anyone with the link can read the schedule —
                            revoke to rotate.
                          </p>
                          <div className="flex items-center gap-2">
                            <code className="min-w-0 flex-1 truncate font-mono text-[11px] text-zinc-300">
                              {`${window.location.origin}${feedTokens[schedule.id].feed_path}`}
                            </code>
                            <button
                              onClick={() => copyFeedUrl(schedule.id)}
                              className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-zinc-700 px-2 py-1 text-[11px] text-zinc-300 transition hover:border-zinc-500"
                            >
                              <Copy className="h-3 w-3" />
                              {copiedFeedId === schedule.id ? "Copied" : "Copy"}
                            </button>
                            <button
                              onClick={() => void revokeCalendarFeed(schedule)}
                              disabled={feedBusy}
                              className="shrink-0 rounded-lg border border-rose-500/40 px-2 py-1 text-[11px] text-rose-400 transition hover:bg-rose-500/10 disabled:opacity-50"
                            >
                              Revoke
                            </button>
                          </div>
                        </>
                      ) : feedBusy ? (
                        <p className="inline-flex items-center gap-2 text-zinc-400">
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          Minting feed token…
                        </p>
                      ) : (
                        <p className="text-zinc-400">
                          Feed tokens are managed by owners/admins.
                        </p>
                      )}
                    </div>
                  ) : null}

                  {expanded ? (
                    <div className="mt-3 border-t border-zinc-800 pt-3">
                      {scheduleOverrides.length === 0 ? (
                        <p className="text-xs text-zinc-500">
                          No overrides — the rotation applies as-is.
                        </p>
                      ) : (
                        <ul className="space-y-1.5">
                          {scheduleOverrides.map((o) => (
                            <li
                              key={o.id}
                              className="flex items-center gap-2 rounded-lg bg-zinc-950 px-3 py-2 text-xs"
                            >
                              <span className="font-medium text-zinc-200">
                                {o.responder_name}
                              </span>
                              <span className="truncate text-zinc-500">
                                {o.responder_email}
                              </span>
                              <span className="text-zinc-600">·</span>
                              <span className="whitespace-nowrap text-zinc-400">
                                {fmtTime(o.starts_at)} → {fmtTime(o.ends_at)}
                              </span>
                              {o.reason ? (
                                <span className="truncate text-zinc-500">
                                  ({o.reason})
                                </span>
                              ) : null}
                              <button
                                onClick={() =>
                                  void deleteOverride(schedule.id, o.id)
                                }
                                className="ml-auto shrink-0 rounded p-1 text-zinc-500 transition hover:bg-rose-500/10 hover:text-rose-400"
                                title="Remove override"
                              >
                                <Trash2 className="h-3.5 w-3.5" />
                              </button>
                            </li>
                          ))}
                        </ul>
                      )}
                    </div>
                  ) : null}

                  {showOverrideForm && overrideForm ? (
                    <form
                      onSubmit={submitOverride}
                      className="mt-3 grid gap-3 rounded-lg border border-zinc-800 bg-zinc-950 p-3 sm:grid-cols-2"
                    >
                      {error ? (
                        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300 sm:col-span-2">
                          {error}
                        </p>
                      ) : null}
                      <div>
                        <label className={labelCls}>Responder name</label>
                        <input
                          className={inputCls}
                          value={overrideForm.responder_name}
                          onChange={(e) =>
                            setOverrideForm({
                              ...overrideForm,
                              responder_name: e.target.value,
                            })
                          }
                          placeholder="Dana"
                          required
                        />
                      </div>
                      <div>
                        <label className={labelCls}>Responder email</label>
                        <input
                          type="email"
                          className={inputCls}
                          value={overrideForm.responder_email}
                          onChange={(e) =>
                            setOverrideForm({
                              ...overrideForm,
                              responder_email: e.target.value,
                            })
                          }
                          placeholder="dana@example.com"
                          required
                        />
                      </div>
                      <div>
                        <label className={labelCls}>Covers from</label>
                        <input
                          type="datetime-local"
                          className={inputCls}
                          value={overrideForm.starts_at}
                          onChange={(e) =>
                            setOverrideForm({
                              ...overrideForm,
                              starts_at: e.target.value,
                            })
                          }
                          required
                        />
                      </div>
                      <div>
                        <label className={labelCls}>until</label>
                        <input
                          type="datetime-local"
                          className={inputCls}
                          value={overrideForm.ends_at}
                          onChange={(e) =>
                            setOverrideForm({
                              ...overrideForm,
                              ends_at: e.target.value,
                            })
                          }
                          required
                        />
                      </div>
                      <div className="sm:col-span-2">
                        <label className={labelCls}>
                          Reason (optional)
                        </label>
                        <input
                          className={inputCls}
                          value={overrideForm.reason}
                          onChange={(e) =>
                            setOverrideForm({
                              ...overrideForm,
                              reason: e.target.value,
                            })
                          }
                          placeholder="Vacation, conference, …"
                        />
                      </div>
                      <div className="flex gap-2 sm:col-span-2">
                        <button
                          type="submit"
                          disabled={busy}
                          className={primaryBtnCls}
                        >
                          {busy ? (
                            <Loader2 className="h-4 w-4 animate-spin" />
                          ) : null}
                          Add override
                        </button>
                        <button
                          type="button"
                          onClick={() => {
                            setOverrideFor(null);
                            setOverrideForm(null);
                            setError(null);
                          }}
                          className={secondaryBtnCls}
                        >
                          Cancel
                        </button>
                      </div>
                    </form>
                  ) : null}
                </div>
              );
            })}
          </section>
        </>
      )}

      {/* Rotation builder modal */}
      {showEditor && !deprecated ? (
        <Modal title={form.id === null ? "New rotation" : "Edit rotation"} onClose={() => setShowEditor(false)}>
          <form onSubmit={submitSchedule} className="space-y-4">
            {error ? (
              <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-300">
                {error}
              </p>
            ) : null}
            <div>
              <label className={labelCls}>Name</label>
              <input
                className={inputCls}
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Primary on-call"
                required
              />
            </div>
            <div className="grid grid-cols-3 gap-3">
              <div>
                <label className={labelCls}>Rotation</label>
                <select
                  className={inputCls}
                  value={form.rotation_type}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      rotation_type: e.target.value as OnCallRotationType,
                    })
                  }
                >
                  <option value="weekly">Weekly</option>
                  <option value="daily">Daily</option>
                </select>
              </div>
              <div>
                <label className={labelCls}>Handoff hour (UTC)</label>
                <input
                  type="number"
                  min={0}
                  max={23}
                  className={inputCls}
                  value={form.handoff_hour_utc}
                  onChange={(e) =>
                    setForm({ ...form, handoff_hour_utc: e.target.value })
                  }
                  required
                />
              </div>
              <div>
                <label className={labelCls}>Timezone (display)</label>
                <input
                  className={inputCls}
                  value={form.timezone}
                  onChange={(e) =>
                    setForm({ ...form, timezone: e.target.value })
                  }
                  placeholder="UTC"
                />
              </div>
            </div>
            <div>
              <div className="flex items-center justify-between">
                <label className={labelCls}>Participants (in rotation order)</label>
                <button
                  type="button"
                  onClick={() =>
                    setForm({
                      ...form,
                      participants: [
                        ...form.participants,
                        { name: "", email: "" },
                      ],
                    })
                  }
                  className="flex items-center gap-1 text-xs text-emerald-400 transition hover:text-emerald-300"
                >
                  <Plus className="h-3.5 w-3.5" />
                  Add
                </button>
              </div>
              <div className="mt-1 space-y-2">
                {form.participants.map((p, i) => (
                  <div key={i} className="flex items-center gap-2">
                    <input
                      className={inputCls}
                      value={p.name}
                      onChange={(e) => updateParticipant(i, { name: e.target.value })}
                      placeholder={`Person ${i + 1}`}
                    />
                    <input
                      type="email"
                      className={inputCls}
                      value={p.email}
                      onChange={(e) => updateParticipant(i, { email: e.target.value })}
                      placeholder="name@example.com"
                    />
                    <button
                      type="button"
                      onClick={() =>
                        setForm({
                          ...form,
                          participants: form.participants.filter(
                            (_, index) => index !== i
                          ),
                        })
                      }
                      className="shrink-0 rounded-lg p-1.5 text-zinc-500 transition hover:bg-zinc-800 hover:text-rose-400"
                      title="Remove participant"
                    >
                      <X className="h-4 w-4" />
                    </button>
                  </div>
                ))}
              </div>
              <p className="mt-1.5 text-[11px] text-zinc-500">
                Rows with both a name and an email are kept; blanks are ignored.
              </p>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowEditor(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {form.id === null ? "Create schedule" : "Save changes"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}
