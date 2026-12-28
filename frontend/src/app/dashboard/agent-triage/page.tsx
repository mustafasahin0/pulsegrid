"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Bot,
  Check,
  ChevronDown,
  ChevronRight,
  Loader2,
  Play,
  X,
} from "lucide-react";
import { IncidentStatusBadge } from "@/components/badges";
import {
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type {
  AgentInvestigation,
  AgentInvestigationDetail,
  AgentProposedAction,
  Incident,
} from "@/lib/types";

/** Org-wide history page size. The backend caps ``limit`` at 100; 50 keeps the
 *  left pane scannable without a pager for the common case. */
const HISTORY_LIMIT = 50;
/** Mirrors ``AgentProposedActionRejectRequest.reason`` max_length server-side. */
const REASON_MAX = 500;

function fmtTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function chipCls(cls: string) {
  return `inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold tracking-wide ${cls}`;
}

function InvestigationStatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    running: "border-sky-500/30 bg-sky-500/10 text-sky-400",
    completed: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
    failed: "border-rose-500/30 bg-rose-500/10 text-rose-400",
  };
  return (
    <span
      className={chipCls(
        map[status] ?? "border-zinc-700 bg-zinc-500/10 text-zinc-400"
      )}
    >
      {status}
    </span>
  );
}

function ProviderBadge({
  provider,
  model,
}: {
  provider: string;
  model: string | null;
}) {
  const llm = provider === "llm";
  return (
    <span
      title={llm ? `Synthesized by ${model ?? "the configured model"}` : "Rule-based synthesis — no external model was called"}
      className={chipCls(
        llm
          ? "border-violet-500/30 bg-violet-500/10 text-violet-400"
          : "border-zinc-700 bg-zinc-500/10 text-zinc-400"
      )}
    >
      {llm ? "LLM" : "Deterministic"}
    </span>
  );
}

function ActionStatusBadge({ status }: { status: AgentProposedAction["status"] }) {
  const map: Record<AgentProposedAction["status"], string> = {
    pending: "border-amber-500/30 bg-amber-500/10 text-amber-400",
    approved: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
    rejected: "border-zinc-700 bg-zinc-500/10 text-zinc-400",
    failed: "border-rose-500/30 bg-rose-500/10 text-rose-400",
  };
  return (
    <span className={chipCls(map[status] ?? map.rejected)}>{status}</span>
  );
}

function StepStatusBadge({ status }: { status: string }) {
  const map: Record<string, string> = {
    completed: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
    skipped: "border-zinc-700 bg-zinc-500/10 text-zinc-400",
    failed: "border-rose-500/30 bg-rose-500/10 text-rose-400",
  };
  return (
    <span
      className={chipCls(map[status] ?? "border-zinc-700 bg-zinc-500/10 text-zinc-400")}
    >
      {status}
    </span>
  );
}

/** Confidence is a 0-100 heuristic, not a probability — colour it so a low
 *  score reads as "hypothesis only" without anyone having to parse the number. */
function confidenceCls(score: number): string {
  if (score >= 70) return "bg-emerald-500";
  if (score >= 40) return "bg-amber-500";
  return "bg-rose-500";
}

export default function AgentTriagePage() {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [incidentsLoading, setIncidentsLoading] = useState(true);
  const [targetId, setTargetId] = useState("");

  const [investigations, setInvestigations] =
    useState<AgentInvestigation[]>([]);
  const [listLoading, setListLoading] = useState(true);
  const [selectedId, setSelectedId] = useState<number | null>(null);

  const [detail, setDetail] = useState<AgentInvestigationDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);

  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [triggering, setTriggering] = useState(false);
  const [decidingId, setDecidingId] = useState<number | null>(null);
  const [reasons, setReasons] = useState<Record<number, string>>({});
  const [expanded, setExpanded] = useState<Record<number, boolean>>({});

  const loadIncidents = useCallback(async () => {
    setIncidentsLoading(true);
    try {
      const rows = await api.listIncidents();
      setIncidents(rows);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setIncidentsLoading(false);
    }
  }, []);

  const loadHistory = useCallback(async () => {
    setListLoading(true);
    setError(null);
    try {
      const page = await api.listAgentInvestigations({ limit: HISTORY_LIMIT });
      setInvestigations(page.items);
      // Keep whatever the user is reading, but never leave the pane pointing
      // at a run that is no longer in the list.
      setSelectedId((prev) =>
        prev !== null && page.items.some((row) => row.id === prev)
          ? prev
          : page.items[0]?.id ?? null
      );
    } catch (err) {
      setError(errorMessage(err));
      setInvestigations([]);
    } finally {
      setListLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadIncidents();
    void loadHistory();
  }, [loadIncidents, loadHistory]);

  useEffect(() => {
    if (selectedId === null) {
      setDetail(null);
      return;
    }
    let cancelled = false;
    // Drop the previous run's trace immediately: showing investigation #7's
    // tool timeline under investigation #8's header is worse than a spinner.
    setDetail(null);
    setDetailLoading(true);
    api
      .getAgentInvestigation(selectedId)
      .then((row) => {
        if (!cancelled) setDetail(row);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setDetailLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  const refreshDetail = useCallback(async () => {
    if (selectedId === null) return;
    try {
      setDetail(await api.getAgentInvestigation(selectedId));
    } catch {
      // A failed refresh must not blank a report the user is mid-read; the
      // history reload that follows still reflects the server's truth.
    }
  }, [selectedId]);

  async function runTriage() {
    const incidentId = Number(targetId);
    if (!incidentId) return;
    setTriggering(true);
    setError(null);
    setNotice(null);
    try {
      const fresh = await api.triggerIncidentInvestigation(incidentId);
      // Select before reloading so the history fetch preserves this run
      // instead of snapping back to the newest row.
      setSelectedId(fresh.id);
      setDetail(fresh);
      setNotice(
        fresh.status === "failed"
          ? `Triage run #${fresh.id} failed — the deterministic baseline is shown.`
          : `Triage run #${fresh.id} finished with ${fresh.pending_action_count} proposed action${fresh.pending_action_count === 1 ? "" : "s"}.`
      );
      await loadHistory();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setTriggering(false);
    }
  }

  async function approve(action: AgentProposedAction) {
    setDecidingId(action.id);
    setError(null);
    setNotice(null);
    try {
      const updated = await api.approveAgentAction(action.id);
      setNotice(
        updated.executed_resource_id !== null
          ? `"${updated.title}" was executed (resource #${updated.executed_resource_id}).`
          : `"${updated.title}" was approved.`
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      // A 409 here means the row moved on server-side, so reload either way.
      setDecidingId(null);
      await refreshDetail();
      await loadHistory();
    }
  }

  async function reject(action: AgentProposedAction) {
    setDecidingId(action.id);
    setError(null);
    setNotice(null);
    try {
      await api.rejectAgentAction(action.id, reasons[action.id]);
      setNotice(`"${action.title}" was declined.`);
      setReasons((prev) => {
        const next = { ...prev };
        delete next[action.id];
        return next;
      });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDecidingId(null);
      await refreshDetail();
      await loadHistory();
    }
  }

  const targetIncident = incidents.find(
    (inc) => String(inc.id) === targetId
  );

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">AI Triage</h1>
        <p className="mt-0.5 text-sm text-zinc-500">
          Run the investigation agent against an incident. It walks a fixed
          telemetry tool trace, writes a root-cause hypothesis, and proposes
          follow-ups — every proposal needs a human decision before anything is
          created or changed.
        </p>
      </div>

      {/* Trigger bar: pick an incident, run the agent against it. */}
      <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <div className="flex-1">
            <label className={labelCls} htmlFor="triage-incident">
              Incident
            </label>
            <select
              id="triage-incident"
              className={inputCls}
              value={targetId}
              disabled={incidentsLoading}
              onChange={(e) => setTargetId(e.target.value)}
            >
              <option value="">
                {incidentsLoading
                  ? "Loading incidents…"
                  : incidents.length === 0
                    ? "No incidents in this organization."
                    : "Select an incident…"}
              </option>
              {incidents.map((inc) => (
                <option key={inc.id} value={String(inc.id)}>
                  #{inc.id} · {inc.title} ({inc.status})
                </option>
              ))}
            </select>
          </div>
          <button
            onClick={runTriage}
            disabled={!targetId || triggering}
            className={primaryBtnCls}
          >
            {triggering ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Play className="h-4 w-4" />
            )}
            {triggering ? "Running triage…" : "Run Triage Agent"}
          </button>
        </div>
        {targetIncident ? (
          <p className="mt-2.5 flex flex-wrap items-center gap-2 text-xs text-zinc-500">
            <IncidentStatusBadge status={targetIncident.status} />
            Opened {fmtTime(targetIncident.started_at)}
          </p>
        ) : null}
        <p className="mt-2 text-[11px] text-zinc-600">
          Running the agent requires the owner or admin role. Reading triage
          history is open to the whole organization.
        </p>
      </div>

      {error ? (
        <p className="flex items-start gap-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </p>
      ) : null}

      {notice ? (
        <p className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-400">
          {notice}
        </p>
      ) : null}

      {listLoading && investigations.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading triage history…
        </div>
      ) : investigations.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <Bot className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No investigations yet.</p>
          <p className="mt-1 text-xs text-zinc-500">
            Pick an incident above and run the triage agent — its tool trace,
            hypothesis and proposed actions will land here.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,380px)_1fr]">
          {/* History */}
          <div className="space-y-2">
            {investigations.map((row) => (
              <button
                key={row.id}
                onClick={() => setSelectedId(row.id)}
                className={`w-full rounded-xl border p-4 text-left transition ${
                  selectedId === row.id
                    ? "border-emerald-500/40 bg-zinc-900"
                    : "border-zinc-800 bg-zinc-900/60 hover:border-zinc-700"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="min-w-0 flex-1 truncate text-sm font-medium text-zinc-100">
                    {row.incident_title ?? (row.incident_id ? `Incident #${row.incident_id}` : "Anomaly")}
                  </p>
                  <InvestigationStatusBadge status={row.status} />
                </div>
                <p className="mt-1 truncate text-xs text-zinc-500">
                  {row.root_cause_hypothesis || row.summary || "No narrative."}
                </p>
                <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
                  <ProviderBadge
                    provider={row.provider}
                    model={row.model_name}
                  />
                  <span
                    className={chipCls(
                      "border-zinc-700 bg-zinc-500/10 text-zinc-300"
                    )}
                  >
                    {row.confidence_score}% confidence
                  </span>
                  {row.pending_action_count > 0 ? (
                    <span
                      className={chipCls(
                        "border-amber-500/30 bg-amber-500/10 text-amber-400"
                      )}
                    >
                      {row.pending_action_count} pending
                    </span>
                  ) : null}
                  <span className="ml-auto text-[11px] text-zinc-600">
                    {fmtTime(row.created_at)}
                  </span>
                </div>
              </button>
            ))}
          </div>

          {/* Detail */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900">
            {detailLoading && !detail ? (
              <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
                <Loader2 className="h-4 w-4 animate-spin" /> Loading
                investigation…
              </div>
            ) : !detail ? (
              <div className="py-20 text-center text-sm text-zinc-500">
                Select an investigation to read its trace.
              </div>
            ) : (
              <div className="space-y-6 p-5">
                <div>
                  <div className="flex flex-wrap items-center gap-2">
                    <h2 className="text-base font-semibold tracking-tight">
                      Investigation #{detail.id}
                    </h2>
                    <InvestigationStatusBadge status={detail.status} />
                    <ProviderBadge
                      provider={detail.provider}
                      model={detail.model_name}
                    />
                    <span className="ml-auto text-xs text-zinc-500">
                      {detail.completed_at
                        ? fmtTime(detail.completed_at)
                        : fmtTime(detail.started_at)}
                    </span>
                  </div>
                  <p className="mt-1 text-xs text-zinc-500">
                    {detail.incident_title ?? (detail.incident_id ? `Incident #${detail.incident_id}` : "Anomaly")}{" "}
                    · {detail.step_count} tool step
                    {detail.step_count === 1 ? "" : "s"}
                  </p>
                </div>

                {detail.fallback_reason ? (
                  <p className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-4 py-3 text-sm text-amber-400">
                    The model narrative was unavailable ({detail.fallback_reason}
                    ), so this report is the deterministic baseline. Provider
                    errors and credentials are never stored in this field.
                  </p>
                ) : null}

                <div className="space-y-4 rounded-xl border border-zinc-800 bg-zinc-950/60 p-4">
                  <div>
                    <p className={labelCls}>Executive summary</p>
                    <p className="text-sm text-zinc-300">
                      {detail.summary || "—"}
                    </p>
                  </div>
                  <div>
                    <p className={labelCls}>Root-cause hypothesis</p>
                    <p className="text-sm text-zinc-100">
                      {detail.root_cause_hypothesis || "—"}
                    </p>
                  </div>
                  <div>
                    <div className="mb-1.5 flex items-center justify-between">
                      <span className="text-xs font-medium uppercase tracking-wider text-zinc-500">
                        Confidence
                      </span>
                      <span className="text-xs font-semibold text-zinc-300">
                        {detail.confidence_score}/100
                      </span>
                    </div>
                    <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-800">
                      <div
                        className={`h-full rounded-full ${confidenceCls(detail.confidence_score)}`}
                        style={{
                          width: `${Math.min(100, Math.max(0, detail.confidence_score))}%`,
                        }}
                      />
                    </div>
                    <p className="mt-1.5 text-[11px] text-zinc-600">
                      A heuristic over the collected evidence — a high score
                      means the signals agree, not that the cause is proven.
                    </p>
                  </div>
                </div>

                <div>
                  <h3 className="text-sm font-semibold text-zinc-200">
                    Proposed actions
                    {detail.proposed_actions.length > 0 ? (
                      <span className="ml-2 text-xs font-normal text-zinc-500">
                        {
                          detail.proposed_actions.filter(
                            (a) => a.status === "pending"
                          ).length
                        }{" "}
                        pending
                      </span>
                    ) : null}
                  </h3>
                  {detail.proposed_actions.length === 0 ? (
                    <p className="mt-2 rounded-xl border border-zinc-800 bg-zinc-950/60 px-4 py-6 text-center text-sm text-zinc-500">
                      The agent found nothing worth changing — no follow-ups were
                      proposed for this incident.
                    </p>
                  ) : (
                    <div className="mt-2 space-y-3">
                      {detail.proposed_actions.map((action) => (
                        <div
                          key={action.id}
                          className="rounded-xl border border-zinc-800 bg-zinc-950/60 p-4"
                        >
                          <div className="flex flex-wrap items-start justify-between gap-2">
                            <div className="min-w-0">
                              <p className="text-sm font-medium text-zinc-100">
                                {action.title}
                              </p>
                              <p className="mt-0.5 font-mono text-[11px] text-zinc-500">
                                {action.action_type}
                              </p>
                            </div>
                            <ActionStatusBadge status={action.status} />
                          </div>
                          {action.rationale ? (
                            <p className="mt-2 text-sm text-zinc-400">
                              {action.rationale}
                            </p>
                          ) : null}
                          {action.execution_result ? (
                            <p
                              className={`mt-2 rounded-lg border px-3 py-2 text-xs ${
                                action.status === "failed"
                                  ? "border-rose-500/30 bg-rose-500/10 text-rose-400"
                                  : "border-zinc-800 bg-zinc-900 text-zinc-400"
                              }`}
                            >
                              {action.execution_result}
                            </p>
                          ) : null}

                          {action.status === "pending" ? (
                            <div className="mt-3 space-y-2">
                              <label
                                className={labelCls}
                                htmlFor={`reject-reason-${action.id}`}
                              >
                                Rejection reason (optional)
                              </label>
                              <input
                                id={`reject-reason-${action.id}`}
                                className={inputCls}
                                maxLength={REASON_MAX}
                                placeholder="Why is this follow-up not needed?"
                                value={reasons[action.id] ?? ""}
                                onChange={(e) =>
                                  setReasons((prev) => ({
                                    ...prev,
                                    [action.id]: e.target.value,
                                  }))
                                }
                              />
                              <div className="flex flex-wrap gap-2">
                                <button
                                  onClick={() => approve(action)}
                                  disabled={decidingId !== null}
                                  className={primaryBtnCls}
                                >
                                  {decidingId === action.id ? (
                                    <Loader2 className="h-4 w-4 animate-spin" />
                                  ) : (
                                    <Check className="h-4 w-4" />
                                  )}
                                  Approve &amp; Execute
                                </button>
                                <button
                                  onClick={() => reject(action)}
                                  disabled={decidingId !== null}
                                  className={secondaryBtnCls}
                                >
                                  {decidingId === action.id ? (
                                    <Loader2 className="h-4 w-4 animate-spin" />
                                  ) : (
                                    <X className="h-4 w-4" />
                                  )}
                                  Reject
                                </button>
                              </div>
                            </div>
                          ) : (
                            <p className="mt-2 text-[11px] text-zinc-600">
                              {action.decided_at
                                ? `Decided ${fmtTime(action.decided_at)}`
                                : "Decided"}
                              {action.executed_resource_id !== null
                                ? ` · resource #${action.executed_resource_id}`
                                : ""}
                            </p>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="text-sm font-semibold text-zinc-200">
                    Agent tool trace
                    <span className="ml-2 text-xs font-normal text-zinc-500">
                      {detail.steps.length} step
                      {detail.steps.length === 1 ? "" : "s"}
                    </span>
                  </h3>
                  {detail.steps.length === 0 ? (
                    <p className="mt-2 rounded-xl border border-zinc-800 bg-zinc-950/60 px-4 py-6 text-center text-sm text-zinc-500">
                      No tool steps were recorded for this run.
                    </p>
                  ) : (
                    <ol className="mt-2 space-y-2">
                      {detail.steps.map((step) => {
                        const open = Boolean(expanded[step.id]);
                        return (
                          <li
                            key={step.id}
                            className="rounded-xl border border-zinc-800 bg-zinc-950/60"
                          >
                            <button
                              onClick={() =>
                                setExpanded((prev) => ({
                                  ...prev,
                                  [step.id]: !open,
                                }))
                              }
                              aria-expanded={open}
                              className="flex w-full items-center gap-2 p-3 text-left"
                            >
                              {open ? (
                                <ChevronDown className="h-4 w-4 shrink-0 text-zinc-500" />
                              ) : (
                                <ChevronRight className="h-4 w-4 shrink-0 text-zinc-500" />
                              )}
                              <span className="font-mono text-[11px] text-zinc-500">
                                {step.step_order}
                              </span>
                              <span className="min-w-0 flex-1 truncate font-mono text-xs text-zinc-200">
                                {step.tool_name}
                              </span>
                              <span className="shrink-0 text-[11px] text-zinc-600">
                                {step.duration_ms} ms
                              </span>
                              <StepStatusBadge status={step.status} />
                            </button>
                            {step.summary ? (
                              <p className="px-3 pb-3 pl-9 text-sm text-zinc-400">
                                {step.summary}
                              </p>
                            ) : null}
                            {open ? (
                              <pre className="max-h-72 overflow-auto border-t border-zinc-800 px-3 py-2 text-[11px] leading-relaxed text-zinc-400">
                                {JSON.stringify(step.evidence, null, 2)}
                              </pre>
                            ) : null}
                          </li>
                        );
                      })}
                    </ol>
                  )}
                  <p className="mt-2 text-[11px] text-zinc-600">
                    Evidence is redacted before it is stored — credentials and
                    outbound URLs never reach this viewer.
                  </p>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
