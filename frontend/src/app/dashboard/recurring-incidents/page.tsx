"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { ChevronLeft, Loader2, Repeat } from "lucide-react";

import { IncidentStatusBadge } from "@/components/badges";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type { Incident, IncidentCluster } from "@/lib/types";

const WINDOWS = [30, 90, 365] as const;

function fmtDateTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function RecurringIncidentsPage() {
  const [days, setDays] = useState<number>(90);
  const [clusters, setClusters] = useState<IncidentCluster[]>([]);
  const [loading, setLoading] = useState(true);
  // M7 R0: when the AI-first UI is on, this page shows a deprecation
  // notice instead of the cluster list/detail. The API stays
  // read-only/exportable; the incident_clusters table is kept because
  // triage still writes it. A settings fetch failure fails open.
  const [deprecated, setDeprecated] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Detail drill-down: the selected cluster plus every incident sharing its
  // fingerprint (the incidents list is fetched and filtered client-side).
  const [selected, setSelected] = useState<IncidentCluster | null>(null);
  const [members, setMembers] = useState<Incident[]>([]);
  const [membersLoading, setMembersLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setClusters(await api.listIncidentClusters(days));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [days]);

  // Resolve the AI-first flag before fetching clusters (mirrors the
  // templates page, M7 R0): when on, render the deprecation notice
  // without calling listIncidentClusters at all.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const settings = await api.getAiSettings();
        if (cancelled) return;
        if (isAiFirstUiEnabled(settings)) {
          setDeprecated(true);
          setLoading(false);
          return;
        }
      } catch {
        // Settings fetch failure fails open: keep the legacy list.
      }
      if (!cancelled) void load();
    })();
    return () => {
      cancelled = true;
    };
  }, [load]);

  const openCluster = useCallback(async (cluster: IncidentCluster) => {
    setSelected(cluster);
    setMembersLoading(true);
    setError(null);
    try {
      const incidents = await api.listIncidents();
      setMembers(
        incidents
          .filter((i) => i.fingerprint === cluster.fingerprint)
          .sort(
            (a, b) =>
              new Date(b.started_at).getTime() - new Date(a.started_at).getTime()
          )
      );
    } catch (err) {
      setError(errorMessage(err));
      setMembers([]);
    } finally {
      setMembersLoading(false);
    }
  }, []);

  const backToList = useCallback(() => {
    setSelected(null);
    setMembers([]);
  }, []);

  if (deprecated) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            Recurring incidents
          </h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Recurring-incident patterns are deprecated.
          </p>
        </div>
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">
            Recurring incidents have been replaced by the AI Incident
            Commander.
          </p>
          <p className="mt-2 text-amber-100/80">
            Patterns are now clustered automatically as incidents are
            triaged. Recurring-incident data remains readable and
            exportable through the API (incident clusters and
            similar-incident lookup) until the API is removed — no
            data is deleted by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard/incidents"
              className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Manage incidents
            </Link>
            <Link
              href="/dashboard/agent-triage"
              className="rounded-lg border border-amber-500/40 px-4 py-2 font-medium text-amber-100 transition hover:bg-amber-500/10"
            >
              Open AI triage
            </Link>
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            Recurring incidents
          </h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Incident patterns that keep coming back, grouped by a fingerprint of
            the source and normalized title. Most-recurring first.
          </p>
        </div>
        {!selected ? (
          <div className="flex items-center gap-1 rounded-lg border border-zinc-800 p-1">
            {WINDOWS.map((w) => (
              <button
                key={w}
                onClick={() => setDays(w)}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  days === w
                    ? "bg-zinc-800 text-zinc-100"
                    : "text-zinc-500 hover:text-zinc-300"
                }`}
              >
                {w === 365 ? "1 year" : `${w} days`}
              </button>
            ))}
          </div>
        ) : null}
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {selected ? (
        // --- Cluster detail -------------------------------------------------
        <div className="space-y-4">
          <button
            onClick={backToList}
            className="inline-flex items-center gap-1 text-sm text-zinc-400 transition hover:text-zinc-200"
          >
            <ChevronLeft className="h-4 w-4" /> All patterns
          </button>

          <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
            <div className="flex items-start justify-between gap-4">
              <div className="min-w-0">
                <h2 className="truncate text-base font-medium text-zinc-100">
                  {selected.title}
                </h2>
                <p className="mt-1 truncate font-mono text-xs text-zinc-600">
                  {selected.fingerprint}
                </p>
              </div>
              <span className="shrink-0 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-center">
                <span className="block text-lg font-semibold leading-none text-amber-400">
                  {selected.occurrence_count}
                </span>
                <span className="mt-0.5 block text-[10px] uppercase tracking-wide text-amber-400/70">
                  occurrences
                </span>
              </span>
            </div>
            <p className="mt-3 text-xs text-zinc-500">
              First seen {fmtDateTime(selected.first_seen)} · last seen{" "}
              {fmtDateTime(selected.last_seen)}
            </p>
          </div>

          <h3 className="text-sm font-semibold tracking-tight text-zinc-300">
            Occurrences
          </h3>
          {membersLoading ? (
            <div className="flex items-center justify-center gap-2 py-10 text-sm text-zinc-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading occurrences…
            </div>
          ) : members.length === 0 ? (
            <p className="text-sm text-zinc-500">
              No matching incidents in the current list.
            </p>
          ) : (
            <ul className="space-y-2">
              {members.map((inc) => (
                <li key={inc.id}>
                  <Link
                    href="/dashboard/incidents"
                    className="flex items-center justify-between gap-4 rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-3 transition hover:border-zinc-700"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm text-zinc-100">
                        {inc.title}
                      </p>
                      <p className="mt-0.5 text-xs text-zinc-500">
                        {fmtDateTime(inc.started_at)}
                      </p>
                    </div>
                    <IncidentStatusBadge status={inc.status} />
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      ) : loading && clusters.length === 0 ? (
        // --- List loading ---------------------------------------------------
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading patterns…
        </div>
      ) : clusters.length === 0 ? (
        // --- Empty state ----------------------------------------------------
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <Repeat className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No recurring incidents.</p>
          <p className="mt-1 text-xs text-zinc-500">
            When the same incident pattern shows up more than once, it gets
            grouped here so you can spot what keeps breaking.
          </p>
        </div>
      ) : (
        // --- Cluster list ---------------------------------------------------
        <ul className="space-y-2">
          {clusters.map((c) => (
            <li key={c.id}>
              <button
                onClick={() => void openCluster(c)}
                className="flex w-full items-center gap-4 rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4 text-left transition hover:border-zinc-700"
              >
                <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-amber-500/15 text-amber-400">
                  <Repeat className="h-4 w-4" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium text-zinc-100">
                    {c.title}
                  </p>
                  <p className="mt-0.5 truncate text-xs text-zinc-500">
                    First seen {fmtDateTime(c.first_seen)} · last seen{" "}
                    {fmtDateTime(c.last_seen)}
                  </p>
                </div>
                <span className="shrink-0 rounded-lg border border-zinc-800 px-3 py-1.5 text-center">
                  <span className="block text-base font-semibold leading-none text-zinc-100">
                    {c.occurrence_count}
                  </span>
                  <span className="mt-0.5 block text-[10px] uppercase tracking-wide text-zinc-500">
                    ×
                  </span>
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}