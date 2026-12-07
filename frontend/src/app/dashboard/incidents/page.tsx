"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  CheckCheck,
  Loader2,
  Lock,
  Plus,
  Send,
} from "lucide-react";

import {
  IncidentStatusBadge,
  SeverityBadge,
} from "@/components/badges";
import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { useOrgEvents, type OrgEvent } from "@/hooks/useOrgEvents";
import { api, errorMessage } from "@/lib/api";
import type {
  Heartbeat,
  Incident,
  IncidentStatus,
  IncidentUpdate,
  Monitor,
} from "@/lib/types";

const STATUS_FLOW: IncidentStatus[] = [
  "investigating",
  "identified",
  "monitoring",
  "resolved",
];

function fmtDateTime(iso: string): string {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function IncidentsPage() {
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [heartbeats, setHeartbeats] = useState<Heartbeat[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [updates, setUpdates] = useState<IncidentUpdate[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [showCreate, setShowCreate] = useState(false);
  const [createForm, setCreateForm] = useState({
    monitor_id: "",
    title: "",
    severity: "major",
  });

  const [newUpdate, setNewUpdate] = useState("");
  const [newUpdatePublic, setNewUpdatePublic] = useState(true);

  const selected = incidents.find((i) => i.id === selectedId) ?? null;

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [inc, mons, hbs] = await Promise.all([
        api.listIncidents(),
        api.listMonitors(),
        api.listHeartbeats(),
      ]);
      setIncidents(inc);
      setMonitors(mons);
      setHeartbeats(hbs);
      setSelectedId((prev) =>
        prev !== null && inc.some((i) => i.id === prev) ? prev : inc[0]?.id ?? null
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

  useEffect(() => {
    if (selectedId === null) {
      setUpdates([]);
      return;
    }
    let cancelled = false;
    api
      .listIncidentUpdates(selectedId)
      .then((u) => {
        if (!cancelled) setUpdates(u);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId, incidents]);

  // Realtime updates: incidents opened/resolved by monitors appear and
  // resolve in place; the timeline effect above refetches on incidents
  // change, so auto-resolution notes show up without a reload.
  const orgIdRef = useRef(0);
  const handleEvent = useCallback((event: OrgEvent) => {
    if (event.event === "connected") {
      orgIdRef.current = event.org_id;
      return;
    }
    if (event.event === "incident.opened") {
      const body = event.incident;
      setIncidents((prev) => {
        if (prev.some((i) => i.id === body.id)) return prev;
        const fresh: Incident = {
          id: body.id,
          org_id: orgIdRef.current,
          // V4.1: heartbeat incidents arrive with monitor: null.
          monitor_id: body.monitor?.id ?? null,
          heartbeat_id: body.heartbeat?.id ?? null,
          title: body.title,
          severity: body.severity,
          status: body.status,
          started_at: event.timestamp,
          resolved_at: null,
          acknowledged_at: null,
          acknowledged_by: null,
          created_at: event.timestamp,
        };
        return [fresh, ...prev];
      });
    } else if (event.event === "incident.resolved") {
      const { id } = event.incident;
      setIncidents((prev) =>
        prev.map((i) =>
          i.id === id
            ? {
                ...i,
                status: "resolved" as IncidentStatus,
                resolved_at: event.timestamp,
              }
            : i
        )
      );
    } else if (event.event === "incident.updated") {
      // V3.2: acknowledgement (or another field change) — update in place;
      // the timeline effect refetches because `incidents` changed.
      const { id } = event.incident;
      setIncidents((prev) =>
        prev.map((i) =>
          i.id === id
            ? {
                ...i,
                status: event.incident.status,
                acknowledged_at: event.incident.acknowledged_at,
                acknowledged_by: event.incident.acknowledged_by,
              }
            : i
        )
      );
    }
  }, []);

  useOrgEvents({ onEvent: handleEvent });

  /** "Monitor: X" / "Heartbeat: Y" label for an incident's source (V4.1). */
  function targetLabel(inc: Incident): string {
    if (inc.heartbeat_id !== null) {
      const hb = heartbeats.find((h) => h.id === inc.heartbeat_id);
      return `Heartbeat: ${hb?.name ?? `#${inc.heartbeat_id}`}`;
    }
    const name =
      inc.monitor_id !== null
        ? monitors.find((m) => m.id === inc.monitor_id)?.name ??
          `#${inc.monitor_id}`
        : "?";
    return `Monitor: ${name}`;
  }

  async function acknowledge() {
    if (!selected) return;
    setBusy(true);
    try {
      await api.acknowledgeIncident(selected.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function setStatus(status: IncidentStatus) {
    if (!selected || selected.status === status) return;
    setBusy(true);
    try {
      await api.patchIncident(selected.id, { status });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function addUpdate(e: React.FormEvent) {
    e.preventDefault();
    if (!selected || !newUpdate.trim()) return;
    setBusy(true);
    try {
      await api.addIncidentUpdate(selected.id, newUpdate.trim(), newUpdatePublic);
      setNewUpdate("");
      setNewUpdatePublic(true);
      const u = await api.listIncidentUpdates(selected.id);
      setUpdates(u);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function createIncident(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const created = await api.createIncident({
        monitor_id: Number(createForm.monitor_id),
        title: createForm.title,
        severity: createForm.severity as "critical" | "major" | "minor",
      });
      setShowCreate(false);
      setCreateForm({ monitor_id: "", title: "", severity: "major" });
      await load();
      setSelectedId(created.id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Incidents</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Auto-created on monitor failure — manage the lifecycle here.
          </p>
        </div>
        <button
          onClick={() => setShowCreate(true)}
          className={primaryBtnCls}
          disabled={monitors.length === 0}
        >
          <Plus className="h-4 w-4" />
          Create incident
        </button>
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading && incidents.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading incidents…
        </div>
      ) : incidents.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <AlertTriangle className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No incidents.</p>
          <p className="mt-1 text-xs text-zinc-500">
            Incidents open automatically when a monitor goes down or a
            heartbeat misses its check-in.
          </p>
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,380px)_1fr]">
          {/* List */}
          <div className="space-y-2">
            {incidents.map((inc) => (
              <button
                key={inc.id}
                onClick={() => setSelectedId(inc.id)}
                className={`w-full rounded-xl border p-4 text-left transition ${
                  selectedId === inc.id
                    ? "border-emerald-500/40 bg-zinc-900"
                    : "border-zinc-800 bg-zinc-900/60 hover:border-zinc-700"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="text-sm font-medium text-zinc-100">
                    {inc.title}
                  </p>
                  <SeverityBadge severity={inc.severity} />
                </div>
                <p className="mt-1 text-xs text-zinc-500">
                  {targetLabel(inc)}
                </p>
                <div className="mt-2.5 flex items-center justify-between">
                  <IncidentStatusBadge status={inc.status} />
                  <span className="text-[11px] text-zinc-600">
                    {fmtDateTime(inc.started_at)}
                  </span>
                </div>
              </button>
            ))}
          </div>

          {/* Detail */}
          <div className="rounded-xl border border-zinc-800 bg-zinc-900">
            {selected ? (
              <div className="space-y-6 p-5">
                <div>
                  <div className="flex items-center gap-3">
                    <h2 className="text-base font-semibold tracking-tight">
                      {selected.title}
                    </h2>
                    <SeverityBadge severity={selected.severity} />
                  </div>
                  <p className="mt-1 text-xs text-zinc-500">
                    {targetLabel(selected)} · Started{" "}
                    {fmtDateTime(selected.started_at)}
                    {selected.resolved_at
                      ? ` · Resolved ${fmtDateTime(selected.resolved_at)}`
                      : ""}
                  </p>
                  {/* Acknowledgement (V3.2) — feeds the MTTA dashboard stat. */}
                  {selected.acknowledged_at ? (
                    <p className="mt-2 inline-flex items-center gap-1.5 rounded-full border border-sky-500/30 bg-sky-500/10 px-2.5 py-1 text-[11px] font-medium text-sky-400">
                      <CheckCheck className="h-3 w-3" />
                      Acknowledged {fmtDateTime(selected.acknowledged_at)}
                    </p>
                  ) : selected.status !== "resolved" ? (
                    <button
                      onClick={() => void acknowledge()}
                      disabled={busy}
                      className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-sky-500/40 bg-sky-500/10 px-3 py-1.5 text-xs font-medium text-sky-400 transition hover:bg-sky-500/20 disabled:opacity-50"
                    >
                      <CheckCheck className="h-3.5 w-3.5" />
                      Acknowledge incident
                    </button>
                  ) : null}
                </div>

                {/* Status pipeline */}
                <div>
                  <p className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
                    Status
                  </p>
                  <div className="flex flex-wrap gap-2">
                    {STATUS_FLOW.map((s) => (
                      <button
                        key={s}
                        onClick={() => void setStatus(s)}
                        disabled={busy}
                        className={`rounded-lg border px-3 py-1.5 text-xs font-medium capitalize transition disabled:opacity-50 ${
                          selected.status === s
                            ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-400"
                            : "border-zinc-700 text-zinc-400 hover:border-zinc-600 hover:text-zinc-200"
                        }`}
                      >
                        {s}
                      </button>
                    ))}
                  </div>
                </div>

                {/* Timeline */}
                <div>
                  <p className="mb-3 text-xs font-medium uppercase tracking-wider text-zinc-500">
                    Timeline
                  </p>
                  <ol className="space-y-3 border-l border-zinc-800 pl-4">
                    {updates.map((u) => (
                      <li key={u.id} className="relative">
                        <span
                          className={`absolute -left-[21px] top-1.5 h-2 w-2 rounded-full ${
                            u.is_public ? "bg-emerald-500/70" : "bg-amber-500/70"
                          }`}
                        />
                        <p className="text-sm text-zinc-200">
                          {u.message}
                          {u.is_public ? null : (
                            <span className="ml-2 inline-flex items-center gap-1 rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 align-middle text-[10px] font-semibold uppercase tracking-wide text-amber-400">
                              <Lock className="h-2.5 w-2.5" />
                              Internal
                            </span>
                          )}
                        </p>
                        <p className="mt-0.5 text-[11px] text-zinc-600">
                          {fmtDateTime(u.created_at)} ·{" "}
                          <span className="capitalize">{u.status}</span>
                        </p>
                      </li>
                    ))}
                    {updates.length === 0 ? (
                      <li className="text-sm text-zinc-600">
                        No updates yet.
                      </li>
                    ) : null}
                  </ol>
                </div>

                {/* Add update */}
                <form onSubmit={addUpdate} className="space-y-2">
                  <input
                    value={newUpdate}
                    onChange={(e) => setNewUpdate(e.target.value)}
                    placeholder="Post a timeline update…"
                    className={inputCls}
                  />
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setNewUpdatePublic((p) => !p)}
                      className={`rounded-lg border px-3 py-1.5 text-xs font-medium transition ${
                        newUpdatePublic
                          ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-400"
                          : "border-amber-500/40 bg-amber-500/10 text-amber-400"
                      }`}
                      title={
                        newUpdatePublic
                          ? "Visible on the public status page — click to mark as internal note"
                          : "Internal note — hidden from the public status page"
                      }
                    >
                      {newUpdatePublic ? "Public" : "Internal"}
                    </button>
                    <button
                      type="submit"
                      disabled={busy || !newUpdate.trim()}
                      className={primaryBtnCls}
                    >
                      <Send className="h-4 w-4" />
                      Post
                    </button>
                  </div>
                </form>
              </div>
            ) : (
              <div className="py-20 text-center text-sm text-zinc-500">
                Select an incident to view its timeline.
              </div>
            )}
          </div>
        </div>
      )}

      {/* Create modal */}
      {showCreate ? (
        <Modal title="Create Incident" onClose={() => setShowCreate(false)}>
          <form onSubmit={createIncident} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="inc-monitor">
                Monitor
              </label>
              <select
                id="inc-monitor"
                required
                value={createForm.monitor_id}
                onChange={(e) =>
                  setCreateForm({ ...createForm, monitor_id: e.target.value })
                }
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
            </div>
            <div>
              <label className={labelCls} htmlFor="inc-title">
                Title
              </label>
              <input
                id="inc-title"
                required
                value={createForm.title}
                onChange={(e) =>
                  setCreateForm({ ...createForm, title: e.target.value })
                }
                placeholder="Elevated error rate on API"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="inc-severity">
                Severity
              </label>
              <select
                id="inc-severity"
                value={createForm.severity}
                onChange={(e) =>
                  setCreateForm({ ...createForm, severity: e.target.value })
                }
                className={inputCls}
              >
                <option value="critical">Critical</option>
                <option value="major">Major</option>
                <option value="minor">Minor</option>
              </select>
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
                Open incident
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}