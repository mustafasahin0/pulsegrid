"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Sparkles } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type { CopilotExecuteResponse } from "@/lib/types";
import { inputCls, primaryBtnCls } from "@/components/modal";

function isLocalPath(route: string): boolean {
  return route.startsWith("/") && !route.startsWith("//") && !route.includes(":") && !route.includes("\\");
}

function describeResult(result: CopilotExecuteResponse): string {
  switch (result.kind) {
    case "monitor":
      return result.monitor
        ? `Monitor "${result.monitor.name}" created.`
        : "Monitor created.";
    case "heartbeat":
      return result.heartbeat
        ? `Heartbeat "${result.heartbeat.name}" created.`
        : "Heartbeat created.";
    case "maintenance":
      return result.maintenance_window
        ? `Maintenance window "${result.maintenance_window.title}" created.`
        : "Maintenance window created.";
    case "silence":
      return result.silence ? `Silence "${result.silence.name}" created.` : "Silence created.";
    case "update_monitor":
      return result.monitor
        ? `Monitor "${result.monitor.name}" updated.`
        : "Monitor updated.";
    case "delete_monitor":
      return result.deleted_name
        ? `Monitor "${result.deleted_name}" deleted.`
        : "Monitor deleted.";
    case "update_heartbeat":
      return result.heartbeat
        ? `Heartbeat "${result.heartbeat.name}" updated.`
        : "Heartbeat updated.";
    case "delete_heartbeat":
      return result.deleted_name
        ? `Heartbeat "${result.deleted_name}" deleted.`
        : "Heartbeat deleted.";
    case "patch_maintenance":
      return result.maintenance_window
        ? `Maintenance window "${result.maintenance_window.title}" updated.`
        : "Maintenance window updated.";
    case "delete_maintenance":
      return result.deleted_name
        ? `Maintenance window "${result.deleted_name}" deleted.`
        : "Maintenance window deleted.";
    case "create_runbook":
      return result.runbook ? `Runbook "${result.runbook.name}" created.` : "Runbook created.";
    case "create_slo":
      return result.slo ? `SLO "${result.slo.name}" created.` : "SLO created.";
    case "create_sla_policy":
      return result.sla_policy
        ? `SLA policy for ${result.sla_policy.severity} created.`
        : "SLA policy created.";
    case "post_incident_comment":
      return result.incident_comment
        ? `Comment posted on incident #${result.incident_comment.incident_id}.`
        : "Comment posted.";
    case "create_escalation_policy":
      return result.escalation_policy
        ? `Escalation policy "${result.escalation_policy.name}" created with ${result.escalation_policy.steps.length} step(s).`
        : "Escalation policy created.";
    case "update_escalation_policy":
      return result.escalation_policy
        ? `Escalation policy "${result.escalation_policy.name}" updated.`
        : "Escalation policy updated.";
    case "create_routing_rule":
      return result.routing_rule
        ? `Routing rule "${result.routing_rule.name}" created.`
        : "Routing rule created.";
    case "update_routing_rule":
      return result.routing_rule
        ? `Routing rule "${result.routing_rule.name}" updated.`
        : "Routing rule updated.";
    case "create_service":
      return result.service
        ? `Created service "${result.service.name}" (slug "${result.service.slug}").`
        : "Service created.";
    case "update_service":
      return result.service
        ? `Updated service "${result.service.name}".`
        : "Service updated.";
    case "restore_monitor_revision":
      return result.monitor
        ? `Monitor "${result.monitor.name}" restored.`
        : "Monitor restored.";
    case "create_oncall_schedule":
      return result.oncall_schedule
        ? `Created on-call schedule "${result.oncall_schedule.name}" (${result.oncall_schedule.rotation_type}, handoff ${result.oncall_schedule.handoff_hour_utc}:00 UTC, ${result.oncall_schedule.participants.length} participant(s)).`
        : "On-call schedule created.";
    case "update_oncall_schedule":
      return result.oncall_schedule
        ? `Updated on-call schedule "${result.oncall_schedule.name}".`
        : "On-call schedule updated.";
    case "search":
      return result.query ? `Search for "${result.query}".` : "Search.";
    case "navigate":
      return "Navigating…";
  }
}

/**
 * Natural-language command bar. Submitting executes the intent
 * immediately (mutating intents go through the normal form validation
 * paths server-side); the result is shown inline. Nothing is stored
 * in localStorage; stale errors clear on retry. `onExecuted` lets the
 * host page refresh after a successful execution (e.g. reload the
 * monitor list).
 */
export function CopilotCommandBar({
  onExecuted,
}: {
  onExecuted?: (result: CopilotExecuteResponse) => void;
}) {
  const router = useRouter();
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<CopilotExecuteResponse | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim() || busy) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const res = await api.createCopilotCommand(prompt.trim());
      setResult(res);
      if (res.kind === "navigate" && res.route && isLocalPath(res.route)) {
        router.push(res.route);
      }
      onExecuted?.(res);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={submit} className="w-full">
      <div className="flex items-center gap-2 rounded-xl border border-zinc-800 bg-zinc-900 px-3 py-2">
        <Sparkles className="h-4 w-4 shrink-0 text-amber-400" />
        <input
          value={prompt}
          onChange={(e) => setPrompt(e.target.value)}
          placeholder="Ask PulseGrid… e.g. monitor https://example.com, update a heartbeat, or delete a monitor"
          aria-label="Copilot prompt"
          className={inputCls + " flex-1 border-0 bg-transparent px-1 py-1 shadow-none focus:ring-0"}
        />
        <button type="submit" disabled={busy || !prompt.trim()} className={primaryBtnCls}>
          {busy ? "Working…" : "Run"}
        </button>
      </div>
      {error ? (
        <p role="alert" className="mt-2 text-sm text-rose-400">
          {error}
        </p>
      ) : null}
      {result ? (
        <div className="mt-2 rounded-xl border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-300">
          {describeResult(result)}
          {result.kind === "search" && result.query ? (
            <p className="mt-1 text-xs text-zinc-400">Query: {result.query}</p>
          ) : null}
          {result.fallback ? (
            <p className="mt-1 text-xs text-zinc-400">
              Deterministic fallback{result.fallback_reason ? ` (${result.fallback_reason})` : ""}.
            </p>
          ) : null}
        </div>
      ) : null}
    </form>
  );
}
