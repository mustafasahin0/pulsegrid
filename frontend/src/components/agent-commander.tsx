"use client";

import { useCallback, useEffect, useState } from "react";
import { Bot, Check, Loader2, Play, X } from "lucide-react";
import { inputCls, labelCls, primaryBtnCls, secondaryBtnCls } from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { ACTION_LABELS, describeProposalPayload } from "@/lib/agent-commander";
import { parseIso } from "@/lib/time";
import type {
  AgentInvestigationDetail,
  AgentProposedAction,
} from "@/lib/types";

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

function ActionStatusBadge({ status }: { status: AgentProposedAction["status"] }) {
  const map: Record<AgentProposedAction["status"], string> = {
    pending: "border-amber-500/30 bg-amber-500/10 text-amber-400",
    approved: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
    rejected: "border-zinc-700 bg-zinc-500/10 text-zinc-400",
    failed: "border-rose-500/30 bg-rose-500/10 text-rose-400",
  };
  return <span className={chipCls(map[status] ?? map.rejected)}>{status}</span>;
}

/** Confidence is a 0-100 heuristic, not a probability — colour it so a low
 *  score reads as "hypothesis only" without parsing the number. */
function confidenceCls(score: number): string {
  if (score >= 70) return "bg-emerald-500";
  if (score >= 40) return "bg-amber-500";
  return "bg-rose-500";
}

/** M3 AI commander view: latest investigation for one incident plus its
 *  proposals with inline approve/reject. Members see the same read view;
 *  decision buttons only render for writers (owner/admin), matching the
 *  backend's writer-only decision endpoints. */
export function AgentCommander({
  incidentId,
  canWrite,
}: {
  incidentId: number;
  canWrite: boolean;
}) {
  const [detail, setDetail] = useState<AgentInvestigationDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [triggering, setTriggering] = useState(false);
  const [decidingId, setDecidingId] = useState<number | null>(null);
  const [reasons, setReasons] = useState<Record<number, string>>({});

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const page = await api.listIncidentInvestigations(incidentId, 1);
      const latest = page.items[0];
      if (!latest) {
        setDetail(null);
        return;
      }
      setDetail(await api.getAgentInvestigation(latest.id));
    } catch (err) {
      setError(errorMessage(err));
      setDetail(null);
    } finally {
      setLoading(false);
    }
  }, [incidentId]);

  useEffect(() => {
    void load();
  }, [load]);

  const trigger = async () => {
    setTriggering(true);
    setError(null);
    try {
      setDetail(await api.triggerIncidentInvestigation(incidentId));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setTriggering(false);
    }
  };

  const decide = async (action: AgentProposedAction, approve: boolean) => {
    setDecidingId(action.id);
    setError(null);
    try {
      if (approve) {
        await api.approveAgentAction(action.id);
      } else {
        await api.rejectAgentAction(action.id, reasons[action.id]);
      }
      // Refresh so the proposal row and pending counts reflect the decision.
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDecidingId(null);
    }
  };

  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <p className="inline-flex items-center gap-1.5 text-xs font-medium uppercase tracking-wider text-zinc-500">
          <Bot className="h-3.5 w-3.5" />
          AI commander
        </p>
        {canWrite ? (
          <button
            onClick={() => void trigger()}
            disabled={triggering}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
          >
            {triggering ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Play className="h-3.5 w-3.5" />
            )}
            Run investigation
          </button>
        ) : null}
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
          {error}
        </p>
      ) : null}

      {loading ? (
        <p className="inline-flex items-center gap-2 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" />
          Loading AI commander…
        </p>
      ) : !detail ? (
        <p className="text-sm text-zinc-500">
          No investigation yet. When AI is enabled for this org, one runs
          automatically when an incident opens.
        </p>
      ) : (
        <div className="space-y-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className={chipCls(detail.status === "completed" ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-400" : detail.status === "failed" ? "border-rose-500/30 bg-rose-500/10 text-rose-400" : "border-sky-500/30 bg-sky-500/10 text-sky-400")}>
                {detail.status}
              </span>
              <span className={chipCls(detail.provider === "llm" ? "border-violet-500/30 bg-violet-500/10 text-violet-400" : "border-zinc-700 bg-zinc-500/10 text-zinc-400")}>
                {detail.provider === "llm" ? "LLM" : "Deterministic"}
              </span>
              <span className="text-xs text-zinc-500">
                {fmtTime(detail.started_at)}
                {detail.model_name ? ` · ${detail.model_name}` : ""}
              </span>
            </div>
            <p className="mt-2 text-sm text-zinc-200">{detail.summary}</p>
            {detail.root_cause_hypothesis ? (
              <p className="mt-1 text-sm text-zinc-400">
                <span className="font-medium text-zinc-300">Hypothesis: </span>
                {detail.root_cause_hypothesis}
              </p>
            ) : null}
            <div className="mt-2 flex items-center gap-2">
              <div className="h-1.5 w-32 overflow-hidden rounded-full bg-zinc-800">
                <div
                  className={`h-full ${confidenceCls(detail.confidence_score)}`}
                  style={{ width: `${detail.confidence_score}%` }}
                />
              </div>
              <span className="text-xs text-zinc-500">
                Confidence {detail.confidence_score}/100
              </span>
            </div>
          </div>

          {detail.proposed_actions.length === 0 ? (
            <p className="text-sm text-zinc-500">No proposals from this run.</p>
          ) : (
            <ul className="space-y-3">
              {detail.proposed_actions.map((action) => {
                const deciding = decidingId === action.id;
                const isPending = action.status === "pending";
                return (
                  <li
                    key={action.id}
                    className="space-y-2 rounded-lg border border-zinc-800 px-3 py-2.5"
                  >
                    <div className="flex items-start justify-between gap-3">
                      <div className="min-w-0">
                        <p className="text-sm font-medium text-zinc-200">
                          {ACTION_LABELS[action.action_type] ?? action.action_type}
                        </p>
                        <p className="mt-0.5 text-xs text-zinc-500">
                          {describeProposalPayload(action.action_type, action.payload)}
                        </p>
                        {action.title ? (
                          <p className="mt-1 truncate text-xs text-zinc-400">{action.title}</p>
                        ) : null}
                        {action.rationale ? (
                          <p className="mt-1 text-xs text-zinc-500">{action.rationale}</p>
                        ) : null}
                        {action.execution_result ? (
                          <p className="mt-1 text-xs text-zinc-400">
                            {action.execution_result}
                          </p>
                        ) : null}
                      </div>
                      <ActionStatusBadge status={action.status} />
                    </div>
                    {isPending && canWrite ? (
                      <div className="space-y-2">
                        <div className="flex gap-2">
                          <button
                            onClick={() => void decide(action, true)}
                            disabled={deciding}
                            className={`${primaryBtnCls} inline-flex items-center gap-1.5 px-3 py-1.5 text-xs`}
                          >
                            {deciding ? (
                              <Loader2 className="h-3.5 w-3.5 animate-spin" />
                            ) : (
                              <Check className="h-3.5 w-3.5" />
                            )}
                            Approve
                          </button>
                          <button
                            onClick={() => void decide(action, false)}
                            disabled={deciding}
                            className={`${secondaryBtnCls} inline-flex items-center gap-1.5 px-3 py-1.5 text-xs`}
                          >
                            <X className="h-3.5 w-3.5" />
                            Reject
                          </button>
                        </div>
                        <div>
                          <label className={labelCls} htmlFor={`reject-reason-${action.id}`}>
                            Rejection reason (optional)
                          </label>
                          <input
                            id={`reject-reason-${action.id}`}
                            className={inputCls}
                            value={reasons[action.id] ?? ""}
                            maxLength={REASON_MAX}
                            onChange={(e) =>
                              setReasons((prev) => ({ ...prev, [action.id]: e.target.value }))
                            }
                            placeholder="Why is this proposal being declined?"
                          />
                        </div>
                      </div>
                    ) : null}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}
