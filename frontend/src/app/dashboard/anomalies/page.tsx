"use client";

import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import {
  Check,
  Loader2,
  Pencil,
  Play,
  Plus,
  Radar,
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
import type {
  AnomalyEvaluateResponse,
  AnomalyEvent,
  AnomalyEventStatus,
  AnomalyRule,
  AnomalySuppressionProposal,
  MeResponse,
  Monitor,
} from "@/lib/types";

function fmtDateTime(value: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

function fmtNum(value: number | null, digits = 2): string {
  if (value === null) return "—";
  return value.toFixed(digits);
}

/** Events page size — mirrors the repo's paged-list convention
 * (``AUDIT_PAGE_SIZE`` / ``SNAPSHOT_PAGE_SIZE``). */
const ANOMALY_EVENT_PAGE_SIZE = 25;

interface RuleModalState {
  mode: "create" | "edit";
  /** Set when editing. */
  id?: number;
  monitorId: string;
  zScoreThreshold: string;
  baselineWindowHours: string;
}

export default function AnomaliesPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [rules, setRules] = useState<AnomalyRule[]>([]);
  const [events, setEvents] = useState<AnomalyEvent[]>([]);
  const [eventsTotal, setEventsTotal] = useState(0);
  const [eventsOffset, setEventsOffset] = useState(0);
  // True org-wide open-event count — never derived from the loaded page
  // (issue #363: open events older than the newest page must still count).
  const [openCount, setOpenCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [ruleModal, setRuleModal] = useState<RuleModalState | null>(null);

  // Evaluate panel state.
  const [evalMonitorId, setEvalMonitorId] = useState<string>("");
  const [observedValue, setObservedValue] = useState<string>("");
  const [evaluating, setEvaluating] = useState(false);
  const [evalResult, setEvalResult] = useState<AnomalyEvaluateResponse | null>(
    null
  );

  // Events filter.
  const [statusFilter, setStatusFilter] = useState<AnomalyEventStatus | "">(
    ""
  );
  const [ackingId, setAckingId] = useState<number | null>(null);

  // Pending AI suppression proposals awaiting owner/admin approval.
  const [proposals, setProposals] = useState<AnomalySuppressionProposal[]>([]);
  const [decidingId, setDecidingId] = useState<number | null>(null);

  // Only owners/admins may mutate rules / evaluate / ack (backend 403s members).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const monitorName = useCallback(
    (id: number) => monitors.find((m) => m.id === id)?.name ?? `Monitor #${id}`,
    [monitors]
  );

  const refresh = useCallback(async () => {
    const [ruleList, eventPage, openPage, proposalPage] = await Promise.all([
      api.listAnomalyRules(),
      api.listAnomalyEvents({ limit: ANOMALY_EVENT_PAGE_SIZE, offset: 0 }),
      api.listAnomalyEvents({ status: "open", limit: 1 }),
      api.listAnomalySuppressionProposals({ status: "pending", limit: 50 }),
    ]);
    setRules(ruleList);
    setEvents(eventPage.items);
    setEventsTotal(eventPage.total);
    setEventsOffset(0);
    setOpenCount(openPage.total);
    setProposals(proposalPage.items);
  }, []);

  const refreshProposals = useCallback(async () => {
    const page = await api.listAnomalySuppressionProposals({
      status: "pending",
      limit: 50,
    });
    setProposals(page.items);
  }, []);

  const refreshEvents = useCallback(async (isStale?: () => boolean) => {
    const page = await api.listAnomalyEvents({
      ...(statusFilter ? { status: statusFilter } : {}),
      limit: ANOMALY_EVENT_PAGE_SIZE,
      offset: 0,
    });
    // A filter reload that React has already moved past must not commit — the
    // guard is OPTIONAL so the ack/evaluate handlers (which call this with no
    // argument via Promise.all) keep their current semantics (issue #397).
    if (isStale?.()) return;
    setEvents(page.items);
    setEventsTotal(page.total);
    setEventsOffset(0);
  }, [statusFilter]);

  /** True open-event count for the badge — independent of the status filter
   * and of the loaded page (issue #363). */
  const refreshOpenCount = useCallback(async () => {
    const page = await api.listAnomalyEvents({ status: "open", limit: 1 });
    setOpenCount(page.total);
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.me(), api.listMonitors(), refresh()])
      .then(([meResp, monitorList]) => {
        if (cancelled) return;
        setMe(meResp);
        setMonitors(monitorList);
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
  }, [refresh]);

  // Re-apply the status filter whenever it changes (skip the initial load).
  useEffect(() => {
    let cancelled = false;
    if (!loading) {
      // A successful filter reload supersedes any earlier failure, so clear
      // the stale banner here — the same convention loadEventsPage (issue
      // #391) and the action handlers follow (issue #394). Deliberately not
      // inside refreshEvents: the ack/evaluate handlers Promise.all it with
      // refreshOpenCount, and a late clear there would wipe a real failure.
      refreshEvents(() => cancelled)
        .then(() => {
          if (!cancelled) setError(null);
        })
        .catch((err) => {
          if (!cancelled) setError(errorMessage(err));
        });
    }
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [statusFilter]);

  // Issue #406: request ordering for the events list. `eventsReqRef` is a
  // monotonic request counter — every pager click takes the next id, and a
  // status-filter change invalidates every request still in flight. Unlike a
  // sticky boolean "stale" flag (which can stay set forever and swallow later
  // loads — #397's mutation battery measured that exact shape), each pager
  // request captures its own id, so a fresh request is never born stale.
  const eventsReqRef = useRef(0);

  /** Takes the next pager request id and returns the staleness predicate
   * `loadEventsPage` checks after its await (issue #406). The predicate goes
   * stale as soon as a newer pager click or a status-filter change bumps the
   * counter. */
  function beginPagerRequest() {
    const reqId = ++eventsReqRef.current;
    return () => reqId !== eventsReqRef.current;
  }

  /** Applies a status-filter change and invalidates any pager page fetch still
   * in flight, so its late response cannot overwrite the filter reload's
   * page 0 (issue #406). This is the only `setStatusFilter` call site in the
   * file, so every filter change passes through here — one tick earlier than
   * the `[statusFilter]` effect, whose semantics #397 shipped and this fix
   * deliberately leaves untouched. */
  function changeStatusFilter(value: AnomalyEventStatus | "") {
    eventsReqRef.current += 1;
    setStatusFilter(value);
  }

  /** Load a specific page of the (filtered) event list (pagination). */
  async function loadEventsPage(offset: number, isStale?: () => boolean) {
    try {
      const page = await api.listAnomalyEvents({
        ...(statusFilter ? { status: statusFilter } : {}),
        limit: ANOMALY_EVENT_PAGE_SIZE,
        offset,
      });
      // Issue #406: while this fetch is in flight, a newer pager click or a
      // status-filter change can commit a newer page. Same OPTIONAL
      // staleness predicate #397 gave refreshEvents — checked after the await
      // and BEFORE the commits, so a superseded response cannot overwrite the
      // newer state; optional so callers that pass no predicate keep
      // committing unconditionally.
      if (isStale?.()) return;
      setEvents(page.items);
      setEventsTotal(page.total);
      // Commit the offset only once the page is actually on screen, so a
      // rejected fetch leaves the pager describing the page still shown
      // instead of advancing past rows that were never loaded (issue #388).
      setEventsOffset(offset);
      // The page is on screen and correct, so any error still in state
      // describes a load that has already been superseded. Clear it here —
      // the same "a fresh action drops the stale banner" convention the rule
      // and ack handlers follow — otherwise the banner keeps showing an old
      // failure next to data that loaded fine (issue #391).
      setError(null);
    } catch (err) {
      // A superseded fetch must not raise the banner over state a newer
      // interaction already committed — the same convention the
      // [statusFilter] effect's `if (!cancelled)` guards follow (#391/#394).
      if (isStale?.()) return;
      setError(errorMessage(err));
    }
  }

  function openCreate() {
    setRuleModal({
      mode: "create",
      monitorId: monitors[0]?.id ? String(monitors[0].id) : "",
      zScoreThreshold: "3.0",
      baselineWindowHours: "24",
    });
  }

  function openEdit(rule: AnomalyRule) {
    setRuleModal({
      mode: "edit",
      id: rule.id,
      monitorId: String(rule.monitor_id),
      zScoreThreshold: String(rule.z_score_threshold),
      baselineWindowHours: String(rule.baseline_window_hours),
    });
  }

  /** Create or patch the rule in the modal, then refresh. */
  async function saveRule(e: React.FormEvent) {
    e.preventDefault();
    if (!ruleModal) return;
    const monitorId = Number(ruleModal.monitorId);
    const threshold = Number(ruleModal.zScoreThreshold);
    const windowHours = Number(ruleModal.baselineWindowHours);
    if (!monitorId || Number.isNaN(threshold) || threshold <= 0) {
      setError("Pick a monitor and a positive z-score threshold.");
      return;
    }
    if (Number.isNaN(windowHours) || windowHours < 1) {
      setError("Baseline window must be at least 1 hour.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      if (ruleModal.mode === "create") {
        await api.createAnomalyRule({
          monitor_id: monitorId,
          z_score_threshold: threshold,
          baseline_window_hours: windowHours,
        });
      } else if (ruleModal.id !== undefined) {
        await api.patchAnomalyRule(ruleModal.id, {
          z_score_threshold: threshold,
          baseline_window_hours: windowHours,
        });
      }
      await refresh();
      setRuleModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function toggleActive(rule: AnomalyRule) {
    setBusy(true);
    setError(null);
    try {
      await api.patchAnomalyRule(rule.id, { is_active: !rule.is_active });
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteRule(rule: AnomalyRule) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteAnomalyRule(rule.id);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Run an on-demand evaluation for the selected monitor. */
  async function runEvaluation() {
    const monitorId = Number(evalMonitorId);
    if (!monitorId) {
      setError("Pick a monitor to evaluate.");
      return;
    }
    setEvaluating(true);
    setError(null);
    try {
      const payload: { observed_value?: number } = {};
      const observed = observedValue.trim();
      if (observed !== "") {
        const parsed = Number(observed);
        if (Number.isNaN(parsed) || parsed < 0) {
          setError("Observed value must be a non-negative number.");
          return;
        }
        payload.observed_value = parsed;
      }
      const result = await api.evaluateAnomaly(monitorId, payload);
      setEvalResult(result);
      await Promise.all([refreshEvents(), refreshOpenCount()]);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setEvaluating(false);
    }
  }

  async function ackEvent(event: AnomalyEvent) {
    setAckingId(event.id);
    setError(null);
    try {
      await api.acknowledgeAnomalyEvent(event.id);
      await Promise.all([refreshEvents(), refreshOpenCount()]);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setAckingId(null);
    }
  }

  /** Approve (creates a real silence) or reject an AI suppression proposal.
   * Reuses the agent-proposed-actions decision flow — owner/admin only. */
  async function decideProposal(
    proposal: AnomalySuppressionProposal,
    approve: boolean
  ) {
    setDecidingId(proposal.id);
    setError(null);
    try {
      if (approve) {
        await api.approveAgentAction(proposal.id);
      } else {
        await api.rejectAgentAction(proposal.id);
      }
      await refreshProposals();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDecidingId(null);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Anomalies</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Statistical latency baselines — z-score rules flag anomalies and
            open events you can acknowledge.
          </p>
        </div>
        {isWriter && !loading ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New rule
          </button>
        ) : null}
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading anomalies…
        </div>
      ) : (
        <div className="space-y-6">
          {/* Rules */}
          <section className="rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3">
              <h2 className="text-sm font-medium text-zinc-200">
                Anomaly rules
              </h2>
              {isWriter && monitors.length > 0 ? (
                <button
                  onClick={openCreate}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-400 transition hover:bg-emerald-500/20"
                >
                  <Plus className="h-3.5 w-3.5" />
                  New rule
                </button>
              ) : null}
            </div>
            {rules.length === 0 ? (
              <div className="px-6 py-10 text-center">
                <Radar className="mx-auto h-8 w-8 text-zinc-700" />
                <p className="mt-3 text-sm font-medium text-zinc-300">
                  No anomaly rules yet
                </p>
                <p className="mt-1 text-sm text-zinc-500">
                  Create a rule to watch a monitor&apos;s latency against its
                  own statistical baseline.
                </p>
              </div>
            ) : (
              <div className="divide-y divide-zinc-800/60">
                {rules.map((rule) => (
                  <div
                    key={rule.id}
                    className="flex flex-wrap items-center justify-between gap-3 px-5 py-3.5"
                  >
                    <div className="min-w-0">
                      <div className="flex items-center gap-2.5">
                        <p className="truncate text-sm font-medium text-zinc-100">
                          {monitorName(rule.monitor_id)}
                        </p>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                            rule.is_active
                              ? "bg-emerald-500/10 text-emerald-400"
                              : "bg-zinc-800 text-zinc-500"
                          }`}
                        >
                          {rule.is_active ? "Active" : "Paused"}
                        </span>
                      </div>
                      <p className="mt-0.5 text-xs text-zinc-500">
                        {rule.metric} · z-score ≥ {rule.z_score_threshold} ·
                        baseline window {rule.baseline_window_hours}h
                      </p>
                    </div>
                    {isWriter ? (
                      <div className="flex shrink-0 items-center gap-2">
                        <button
                          onClick={() => openEdit(rule)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                          Edit
                        </button>
                        <button
                          onClick={() => void toggleActive(rule)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                        >
                          {rule.is_active ? "Pause" : "Resume"}
                        </button>
                        <button
                          onClick={() => void deleteRule(rule)}
                          disabled={busy}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-2.5 py-1 text-xs font-medium text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                          Delete
                        </button>
                      </div>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </section>

          {/* Evaluate panel */}
          {isWriter ? (
            <section className="rounded-xl border border-zinc-800 bg-zinc-900">
              <div className="border-b border-zinc-800 px-5 py-3">
                <h2 className="text-sm font-medium text-zinc-200">
                  Evaluate a monitor
                </h2>
              </div>
              <div className="space-y-4 px-5 py-4">
                <div className="grid gap-3 sm:grid-cols-3">
                  <div>
                    <label className={labelCls} htmlFor="eval-monitor">
                      Monitor
                    </label>
                    <select
                      id="eval-monitor"
                      value={evalMonitorId}
                      onChange={(e) => setEvalMonitorId(e.target.value)}
                      className={inputCls}
                    >
                      <option value="">Select a monitor…</option>
                      {monitors.map((m) => (
                        <option key={m.id} value={m.id}>
                          {m.name}
                        </option>
                      ))}
                    </select>
                  </div>
                  <div>
                    <label className={labelCls} htmlFor="eval-observed">
                      Observed value (ms, optional)
                    </label>
                    <input
                      id="eval-observed"
                      type="number"
                      min={0}
                      step="any"
                      value={observedValue}
                      onChange={(e) => setObservedValue(e.target.value)}
                      placeholder="Uses latest latency"
                      className={inputCls}
                    />
                  </div>
                  <div className="flex items-end">
                    <button
                      onClick={() => void runEvaluation()}
                      disabled={evaluating || !evalMonitorId}
                      className={`${primaryBtnCls} w-full justify-center`}
                    >
                      {evaluating ? (
                        <Loader2 className="h-4 w-4 animate-spin" />
                      ) : (
                        <Play className="h-4 w-4" />
                      )}
                      Evaluate
                    </button>
                  </div>
                </div>

                {evalResult ? (
                  <div className="space-y-2">
                    {evalResult.results.length === 0 ? (
                      <p className="text-sm text-zinc-600">
                        No active anomaly rules for this monitor — nothing to
                        evaluate.
                      </p>
                    ) : (
                      <table className="w-full text-left text-sm">
                        <thead>
                          <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wide text-zinc-600">
                            <th className="py-2 pr-3 font-medium">Rule</th>
                            <th className="px-3 py-2 font-medium">Observed</th>
                            <th className="px-3 py-2 font-medium">
                              Baseline (μ ± σ)
                            </th>
                            <th className="px-3 py-2 font-medium">Z-score</th>
                            <th className="px-3 py-2 font-medium">Samples</th>
                            <th className="py-2 pl-3 font-medium">Status</th>
                          </tr>
                        </thead>
                        <tbody>
                          {evalResult.results.map((r) => (
                            <tr
                              key={r.rule_id}
                              className="border-b border-zinc-800/60 last:border-0"
                            >
                              <td className="py-2.5 pr-3 text-zinc-300">
                                #{r.rule_id} · z ≥ {r.z_score_threshold}
                              </td>
                              <td className="px-3 py-2.5 text-zinc-300">
                                {fmtNum(r.observed_value)} ms
                              </td>
                              <td className="px-3 py-2.5 text-zinc-400">
                                {fmtNum(r.baseline_mean)} ±{" "}
                                {fmtNum(r.baseline_stddev)}
                              </td>
                              <td className="px-3 py-2.5 text-zinc-300">
                                {fmtNum(r.z_score)}
                              </td>
                              <td className="px-3 py-2.5 text-zinc-400">
                                {r.sample_count}
                              </td>
                              <td className="py-2.5 pl-3">
                                <span
                                  className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                                    r.is_anomaly
                                      ? "bg-rose-500/10 text-rose-400"
                                      : "bg-emerald-500/10 text-emerald-400"
                                  }`}
                                >
                                  {r.is_anomaly ? "Anomaly" : "Normal"}
                                </span>
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    )}
                    {evalResult.events.length > 0 ? (
                      <p className="text-xs text-rose-400">
                        {evalResult.events.length} anomaly event
                        {evalResult.events.length === 1 ? "" : "s"} created —
                        see below.
                      </p>
                    ) : null}
                  </div>
                ) : null}
              </div>
            </section>
          ) : null}

          {/* Suppression proposals */}
          <section className="rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3">
              <h2 className="text-sm font-medium text-zinc-200">
                Suppression proposals
                {proposals.length > 0 ? (
                  <span className="ml-2 rounded-full bg-amber-500/10 px-2 py-0.5 text-[11px] font-medium text-amber-400">
                    {proposals.length} pending approval
                  </span>
                ) : null}
              </h2>
            </div>
            {proposals.length === 0 ? (
              <p className="px-6 py-8 text-center text-sm text-zinc-600">
                No pending suppression proposals. Repeated anomalies on the
                same rule are proposed for silencing here — nothing is
                silenced without owner/admin approval.
              </p>
            ) : (
              <div className="divide-y divide-zinc-800/60">
                {proposals.map((proposal) => {
                  const minutes =
                    typeof proposal.payload.minutes === "number"
                      ? proposal.payload.minutes
                      : null;
                  const eventCount =
                    typeof proposal.payload.event_count === "number"
                      ? proposal.payload.event_count
                      : null;
                  const windowMinutes =
                    typeof proposal.payload.window_minutes === "number"
                      ? proposal.payload.window_minutes
                      : null;
                  return (
                    <div
                      key={proposal.id}
                      className="flex flex-wrap items-start justify-between gap-3 px-5 py-4"
                    >
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-zinc-100">
                          {proposal.title}
                        </p>
                        <p className="mt-1 max-w-2xl text-sm leading-relaxed text-zinc-400">
                          {proposal.rationale}
                        </p>
                        <p className="mt-1.5 text-xs text-zinc-500">
                          {proposal.monitor_id !== null
                            ? monitorName(proposal.monitor_id)
                            : "Unknown monitor"}
                          {proposal.rule_id !== null
                            ? ` · rule #${proposal.rule_id}`
                            : ""}
                          {minutes !== null ? ` · silence ${minutes} min` : ""}
                          {eventCount !== null && windowMinutes !== null
                            ? ` · ${eventCount} events in ${windowMinutes} min`
                            : ""}
                          {" · "}
                          {fmtDateTime(proposal.created_at)}
                        </p>
                      </div>
                      {isWriter ? (
                        <div className="flex shrink-0 items-center gap-2">
                          <button
                            onClick={() => void decideProposal(proposal, true)}
                            disabled={decidingId === proposal.id}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-400 transition hover:bg-emerald-500/20 disabled:opacity-50"
                          >
                            {decidingId === proposal.id ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Check className="h-3.5 w-3.5" />
                            )}
                            Approve
                          </button>
                          <button
                            onClick={() =>
                              void decideProposal(proposal, false)
                            }
                            disabled={decidingId === proposal.id}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-3 py-1 text-xs font-medium text-zinc-300 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                          >
                            Reject
                          </button>
                        </div>
                      ) : (
                        <p className="shrink-0 text-xs text-zinc-500">
                          Owner or admin approval required
                        </p>
                      )}
                    </div>
                  );
                })}
              </div>
            )}
          </section>

          {/* Events */}
          <section className="rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="flex flex-wrap items-center justify-between gap-3 border-b border-zinc-800 px-5 py-3">
              <h2 className="text-sm font-medium text-zinc-200">
                Anomaly events
                {openCount > 0 ? (
                  <span className="ml-2 rounded-full bg-rose-500/10 px-2 py-0.5 text-[11px] font-medium text-rose-400">
                    {openCount} open
                  </span>
                ) : null}
              </h2>
              <select
                value={statusFilter}
                onChange={(e) =>
                  changeStatusFilter(e.target.value as AnomalyEventStatus | "")
                }
                className="rounded-lg border border-zinc-700 bg-zinc-950 px-2.5 py-1 text-xs text-zinc-300 focus:border-emerald-500/50 focus:outline-none"
              >
                <option value="">All statuses</option>
                <option value="open">Open</option>
                <option value="acknowledged">Acknowledged</option>
              </select>
            </div>
            {events.length === 0 ? (
              <p className="px-6 py-10 text-center text-sm text-zinc-600">
                No anomaly events{statusFilter ? ` with status “${statusFilter}”` : ""} —
                the fleet is behaving. 🎉
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wide text-zinc-600">
                      <th className="px-5 py-2 font-medium">Detected</th>
                      <th className="px-3 py-2 font-medium">Monitor</th>
                      <th className="px-3 py-2 font-medium">Observed</th>
                      <th className="px-3 py-2 font-medium">Baseline (μ ± σ)</th>
                      <th className="px-3 py-2 font-medium">Z-score</th>
                      <th className="px-3 py-2 font-medium">Status</th>
                      {isWriter ? (
                        <th className="py-2 pl-3 pr-5 font-medium" />
                      ) : null}
                    </tr>
                  </thead>
                  <tbody>
                    {events.map((event) => (
                      <Fragment key={event.id}>
                      <tr className="border-b border-zinc-800/60">
                        <td className="whitespace-nowrap px-5 py-2.5 text-zinc-400">
                          {fmtDateTime(event.detected_at)}
                        </td>
                        <td className="px-3 py-2.5 text-zinc-200">
                          {monitorName(event.monitor_id)}
                        </td>
                        <td className="px-3 py-2.5 text-zinc-300">
                          {fmtNum(event.observed_value, 0)} ms
                        </td>
                        <td className="px-3 py-2.5 text-zinc-400">
                          {fmtNum(event.baseline_mean)} ±{" "}
                          {fmtNum(event.baseline_stddev)}
                        </td>
                        <td className="px-3 py-2.5 text-zinc-300">
                          {fmtNum(event.z_score)}
                        </td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                              event.status === "open"
                                ? "bg-rose-500/10 text-rose-400"
                                : "bg-zinc-800 text-zinc-400"
                            }`}
                          >
                            {event.status === "open" ? "Open" : "Acknowledged"}
                          </span>
                        </td>
                        {isWriter ? (
                          <td className="py-2.5 pl-3 pr-5 text-right">
                            {event.status === "open" ? (
                              <button
                                onClick={() => void ackEvent(event)}
                                disabled={ackingId === event.id}
                                className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-400 transition hover:bg-emerald-500/20 disabled:opacity-50"
                              >
                                {ackingId === event.id ? (
                                  <Loader2 className="h-3.5 w-3.5 animate-spin" />
                                ) : (
                                  <Check className="h-3.5 w-3.5" />
                                )}
                                Ack
                              </button>
                            ) : null}
                          </td>
                        ) : null}
                      </tr>
                      {event.explanation ? (
                        <tr className="border-b border-zinc-800/60 bg-zinc-950/40">
                          <td
                            colSpan={isWriter ? 7 : 6}
                            className="px-5 py-3"
                          >
                            <div className="flex flex-wrap items-center gap-2">
                              <span
                                className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                                  event.explanation_source === "llm"
                                    ? "bg-sky-500/10 text-sky-400"
                                    : "bg-amber-500/10 text-amber-400"
                                }`}
                              >
                                {event.explanation_source === "llm"
                                  ? "AI explanation"
                                  : "Deterministic fallback"}
                              </span>
                              {event.explanation_source === "llm" &&
                              event.explanation_model ? (
                                <span className="text-[11px] text-zinc-500">
                                  {event.explanation_model}
                                  {event.explanation_confidence !== null
                                    ? ` · confidence ${event.explanation_confidence}`
                                    : ""}
                                </span>
                              ) : null}
                              {event.explanation_source === "deterministic" &&
                              event.explanation_fallback_reason ? (
                                <span className="text-[11px] text-zinc-500">
                                  LLM unavailable: {event.explanation_fallback_reason}
                                </span>
                              ) : null}
                            </div>
                            <p className="mt-1.5 text-sm leading-relaxed text-zinc-300">
                              {event.explanation}
                            </p>
                          </td>
                        </tr>
                      ) : null}
                      </Fragment>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {eventsTotal > ANOMALY_EVENT_PAGE_SIZE ? (
              <div className="flex items-center justify-between border-t border-zinc-800 px-5 py-3">
                <p className="text-xs text-zinc-600">
                  {eventsOffset + 1}–
                  {Math.min(
                    eventsOffset + ANOMALY_EVENT_PAGE_SIZE,
                    eventsTotal
                  )}{" "}
                  of {eventsTotal} events
                </p>
                <div className="flex gap-2">
                  <button
                    disabled={eventsOffset === 0}
                    onClick={() =>
                      loadEventsPage(
                        Math.max(0, eventsOffset - ANOMALY_EVENT_PAGE_SIZE),
                        beginPagerRequest()
                      )
                    }
                    className={`${secondaryBtnCls} disabled:cursor-not-allowed disabled:opacity-50`}
                  >
                    Prev
                  </button>
                  <button
                    disabled={
                      eventsOffset + ANOMALY_EVENT_PAGE_SIZE >= eventsTotal
                    }
                    onClick={() =>
                      loadEventsPage(
                        eventsOffset + ANOMALY_EVENT_PAGE_SIZE,
                        beginPagerRequest()
                      )
                    }
                    className={`${secondaryBtnCls} disabled:cursor-not-allowed disabled:opacity-50`}
                  >
                    Next
                  </button>
                </div>
              </div>
            ) : null}
          </section>
        </div>
      )}

      {/* Create / edit rule modal */}
      {ruleModal ? (
        <Modal
          title={
            ruleModal.mode === "create"
              ? "New anomaly rule"
              : "Edit anomaly rule"
          }
          onClose={() => setRuleModal(null)}
        >
          <form onSubmit={saveRule} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="rule-monitor">
                Monitor
              </label>
              <select
                id="rule-monitor"
                value={ruleModal.monitorId}
                onChange={(e) =>
                  setRuleModal({ ...ruleModal, monitorId: e.target.value })
                }
                required
                disabled={ruleModal.mode === "edit"}
                className={inputCls}
              >
                <option value="" disabled>
                  Select a monitor…
                </option>
                {monitors.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.name}
                  </option>
                ))}
              </select>
              {ruleModal.mode === "edit" ? (
                <p className="mt-1 text-[11px] text-zinc-600">
                  The monitor can&apos;t be changed after creation.
                </p>
              ) : null}
            </div>
            <div>
              <label className={labelCls} htmlFor="rule-threshold">
                Z-score threshold
              </label>
              <input
                id="rule-threshold"
                type="number"
                min={0.1}
                max={100}
                step="any"
                required
                value={ruleModal.zScoreThreshold}
                onChange={(e) =>
                  setRuleModal({
                    ...ruleModal,
                    zScoreThreshold: e.target.value,
                  })
                }
                className={inputCls}
              />
              <p className="mt-1 text-[11px] text-zinc-600">
                An anomaly is flagged when the observed latency deviates by at
                least this many standard deviations.
              </p>
            </div>
            <div>
              <label className={labelCls} htmlFor="rule-window">
                Baseline window (hours)
              </label>
              <input
                id="rule-window"
                type="number"
                min={1}
                max={720}
                step={1}
                required
                value={ruleModal.baselineWindowHours}
                onChange={(e) =>
                  setRuleModal({
                    ...ruleModal,
                    baselineWindowHours: e.target.value,
                  })
                }
                className={inputCls}
              />
              <p className="mt-1 text-[11px] text-zinc-600">
                Trailing window of check results used to compute the baseline
                mean and standard deviation.
              </p>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setRuleModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {ruleModal.mode === "create" ? "Create rule" : "Save"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}