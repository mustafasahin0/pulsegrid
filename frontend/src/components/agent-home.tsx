"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Bot, Loader2, AlertTriangle } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type { AgentInvestigation, Incident, Monitor } from "@/lib/types";
import { CopilotCommandBar } from "@/components/copilot-command-bar";
import { primaryBtnCls } from "@/components/modal";
import { parseIso } from "@/lib/time";

function fmtTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/**
 * AI-first home: autonomous agent overview. Shows open incidents the
 * agent can investigate, recent investigations, and a copilot bar —
 * no manual approval queue. Renders only when both the global
 * operator flag and the per-org `ai_first_ui` toggle are on (gated by
 * the dashboard wrapper).
 */
export function AgentHome() {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [investigations, setInvestigations] = useState<AgentInvestigation[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [incidentList, investigationList, monitorList] = await Promise.all([
        api.listIncidents({ status: "investigating" }),
        api.listAgentInvestigations({ limit: 10 }),
        api.listMonitors(),
      ]);
      setIncidents(incidentList.slice(0, 10));
      setInvestigations(investigationList.items);
      setMonitors(monitorList.slice(0, 5));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight">
          <Bot className="h-5 w-5 text-amber-400" /> Agent Home
        </h1>
        <p className="mt-0.5 text-sm text-zinc-500">
          The agent investigates incidents and executes follow-ups automatically
          when AI is enabled. No approval queue.
        </p>
      </div>

      <CopilotCommandBar onExecuted={() => void load()} />

      {error ? (
        <p role="alert" className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}{" "}
          <button onClick={() => void load()} className={primaryBtnCls}>
            Retry
          </button>
        </p>
      ) : null}

      {loading ? (
        <p className="flex items-center gap-2 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading agent home…
        </p>
      ) : (
        <>
          <section className="rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3">
              <h2 className="text-sm font-medium text-zinc-200">Open incidents</h2>
              <Link href="/dashboard/incidents" className="text-xs text-zinc-400 hover:text-zinc-200">
                All incidents
              </Link>
            </div>
            {incidents.length === 0 ? (
              <p className="px-6 py-8 text-center text-sm text-zinc-600">No open incidents.</p>
            ) : (
              <ul className="divide-y divide-zinc-800/60">
                {incidents.map((incident) => (
                  <li key={incident.id}>
                    <Link href={`/dashboard/incidents/${incident.id}`} className="flex items-center gap-3 px-5 py-3 hover:bg-zinc-800/40">
                      <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
                      <span className="min-w-0 flex-1 truncate text-sm text-zinc-200">{incident.title}</span>
                      <span className="text-xs text-zinc-500">{incident.status}</span>
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3">
              <h2 className="text-sm font-medium text-zinc-200">Recent investigations</h2>
              <Link href="/dashboard/agent-triage" className="text-xs text-zinc-400 hover:text-zinc-200">
                AI Triage
              </Link>
            </div>
            {investigations.length === 0 ? (
              <p className="px-6 py-8 text-center text-sm text-zinc-600">No investigations yet.</p>
            ) : (
              <ul className="divide-y divide-zinc-800/60">
                {investigations.map((inv) => (
                  <li key={inv.id} className="flex items-center gap-3 px-5 py-3">
                    <span className="min-w-0 flex-1 truncate text-sm text-zinc-200">
                      Investigation #{inv.id}
                    </span>
                    <span className="text-xs text-zinc-500">{inv.status}</span>
                    <span className="text-xs text-zinc-600">{fmtTime(inv.created_at)}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="rounded-xl border border-zinc-800 bg-zinc-900">
            <div className="flex items-center justify-between border-b border-zinc-800 px-5 py-3">
              <h2 className="text-sm font-medium text-zinc-200">Monitors</h2>
              <Link href="/dashboard/monitors" className="text-xs text-zinc-400 hover:text-zinc-200">
                All monitors
              </Link>
            </div>
            {monitors.length === 0 ? (
              <p className="px-6 py-8 text-center text-sm text-zinc-600">No monitors yet — create one with the command bar above.</p>
            ) : (
              <ul className="divide-y divide-zinc-800/60">
                {monitors.map((monitor) => (
                  <li key={monitor.id} className="flex items-center gap-3 px-5 py-3">
                    <span className="min-w-0 flex-1 truncate text-sm text-zinc-200">{monitor.name}</span>
                    <span className="text-xs text-zinc-500">{monitor.is_active ? "active" : "paused"}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}
