"use client";

import { useCallback, useEffect, useState } from "react";
import {
  ExternalLink,
  History,
  Loader2,
  Network,
  Pencil,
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
import { safeHttpUrl } from "@/lib/safe-url";
import type {
  DependencyStatus,
  DependencySummary,
  ExternalDependency,
  ExternalDependencyEvent,
  MeResponse,
} from "@/lib/types";

const DEPENDENCY_STATUSES: DependencyStatus[] = [
  "operational",
  "degraded",
  "outage",
  "maintenance",
];

/** Provider presets offered in the create/edit form (free text allowed). */
const PROVIDER_PRESETS = [
  "aws",
  "cloudflare",
  "stripe",
  "github",
  "custom",
];

/** Status → badge classes + label. */
function statusCls(status: string): string {
  switch (status) {
    case "operational":
      return "bg-emerald-500/10 text-emerald-400";
    case "degraded":
      return "bg-amber-500/10 text-amber-400";
    case "outage":
      return "bg-rose-500/10 text-rose-400";
    case "maintenance":
      return "bg-sky-500/10 text-sky-400";
    default:
      return "bg-zinc-800 text-zinc-400";
  }
}

function statusLabel(status: string): string {
  return status.charAt(0).toUpperCase() + status.slice(1);
}

function fmtDateTime(value: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

interface DepModalState {
  mode: "create" | "edit";
  /** Set when editing. */
  id?: number;
  name: string;
  provider: string;
  statusUrl: string;
}

interface StatusModalState {
  dependency: ExternalDependency;
  status: DependencyStatus;
  note: string;
}

export default function DependenciesPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [deps, setDeps] = useState<ExternalDependency[]>([]);
  const [summary, setSummary] = useState<DependencySummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [depModal, setDepModal] = useState<DepModalState | null>(null);
  const [statusModal, setStatusModal] = useState<StatusModalState | null>(
    null
  );
  // Dependency whose transition history is being inspected.
  const [historyFor, setHistoryFor] = useState<ExternalDependency | null>(
    null
  );
  const [history, setHistory] = useState<ExternalDependencyEvent[]>([]);
  const [historyLoading, setHistoryLoading] = useState(false);

  // Only owners/admins may mutate dependencies (backend 403s members).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const refresh = useCallback(async () => {
    const [depList, sum] = await Promise.all([
      api.listExternalDependencies(),
      api.getDependencySummary(),
    ]);
    setDeps(depList);
    setSummary(sum);
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.me(), refresh()])
      .then(([meResp]) => {
        if (!cancelled) setMe(meResp);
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

  function openCreate() {
    setDepModal({ mode: "create", name: "", provider: "custom", statusUrl: "" });
  }

  function openEdit(dep: ExternalDependency) {
    setDepModal({
      mode: "edit",
      id: dep.id,
      name: dep.name,
      provider: dep.provider,
      statusUrl: dep.status_url ?? "",
    });
  }

  /** Create or patch the dependency in the modal, then refresh. */
  async function saveDep(e: React.FormEvent) {
    e.preventDefault();
    if (!depModal) return;
    const name = depModal.name.trim();
    if (!name) {
      setError("Name is required.");
      return;
    }
    const provider = depModal.provider.trim() || "custom";
    const statusUrl = depModal.statusUrl.trim();
    setBusy(true);
    setError(null);
    try {
      if (depModal.mode === "create") {
        await api.createExternalDependency({
          name,
          provider,
          status_url: statusUrl || null,
        });
      } else if (depModal.id !== undefined) {
        await api.patchExternalDependency(depModal.id, {
          name,
          provider,
          status_url: statusUrl || null,
        });
      }
      await refresh();
      setDepModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteDep(dep: ExternalDependency) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteExternalDependency(dep.id);
      if (historyFor?.id === dep.id) setHistoryFor(null);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  function openStatus(dep: ExternalDependency) {
    setStatusModal({
      dependency: dep,
      status: dep.current_status,
      note: "",
    });
  }

  /** Record a status transition (with an optional note), then refresh. */
  async function saveStatus(e: React.FormEvent) {
    e.preventDefault();
    if (!statusModal) return;
    setBusy(true);
    setError(null);
    try {
      const note = statusModal.note.trim();
      await api.updateDependencyStatus(statusModal.dependency.id, {
        status: statusModal.status,
        note: note || null,
      });
      await refresh();
      setStatusModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function openHistory(dep: ExternalDependency) {
    setHistoryFor(dep);
    setHistory([]);
    setHistoryLoading(true);
    try {
      setHistory(await api.listDependencyEvents(dep.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setHistoryLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            External dependencies
          </h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Track third-party providers — update their status with notes and
            keep a history of every transition.
          </p>
        </div>
        {isWriter && !loading ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New dependency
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
          <Loader2 className="h-4 w-4 animate-spin" /> Loading dependencies…
        </div>
      ) : (
        <div className="space-y-6">
          {/* Summary tiles */}
          {summary ? (
            <div className="grid gap-3 sm:grid-cols-5">
              <div className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3">
                <p className="text-lg font-semibold text-zinc-100">
                  {summary.total}
                </p>
                <p className="text-[11px] text-zinc-500">Total</p>
              </div>
              {DEPENDENCY_STATUSES.map((status) => (
                <div
                  key={status}
                  className="rounded-lg border border-zinc-800 bg-zinc-950/60 p-3"
                >
                  <p
                    className={`text-lg font-semibold ${
                      summary[status] > 0
                        ? status === "operational"
                          ? "text-emerald-400"
                          : status === "degraded"
                            ? "text-amber-400"
                            : status === "outage"
                              ? "text-rose-400"
                              : "text-sky-400"
                        : "text-zinc-100"
                    }`}
                  >
                    {summary[status]}
                  </p>
                  <p className="text-[11px] text-zinc-500">
                    {statusLabel(status)}
                  </p>
                </div>
              ))}
            </div>
          ) : null}

          {/* Dependency list */}
          {deps.length === 0 ? (
            <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-6 py-16 text-center">
              <Network className="mx-auto h-8 w-8 text-zinc-700" />
              <p className="mt-3 text-sm font-medium text-zinc-300">
                No external dependencies tracked
              </p>
              <p className="mt-1 text-sm text-zinc-500">
                Add AWS, Cloudflare, Stripe, GitHub or any custom provider to
                track its status alongside your own monitors.
              </p>
              {isWriter ? (
                <button
                  onClick={openCreate}
                  className={`${primaryBtnCls} mx-auto mt-4`}
                >
                  <Plus className="h-4 w-4" />
                  New dependency
                </button>
              ) : null}
            </div>
          ) : (
            <div className="space-y-3">
              {deps.map((dep) => (
                <div
                  key={dep.id}
                  className="rounded-xl border border-zinc-800 bg-zinc-900"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2.5">
                        <p className="truncate text-sm font-medium text-zinc-100">
                          {dep.name}
                        </p>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${statusCls(
                            dep.current_status
                          )}`}
                        >
                          {statusLabel(dep.current_status)}
                        </span>
                        {dep.provider && dep.provider !== "custom" ? (
                          <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-[11px] font-medium uppercase text-zinc-400">
                            {dep.provider}
                          </span>
                        ) : null}
                      </div>
                      <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-zinc-500">
                        <span>Last checked: {fmtDateTime(dep.last_checked_at)}</span>
                        {dep.last_note ? (
                          <span className="truncate" title={dep.last_note}>
                            “{dep.last_note}”
                          </span>
                        ) : null}
                        {safeHttpUrl(dep.status_url) ? (
                          // Defensive: absolute http(s) URLs only (#81).
                          <a
                            href={safeHttpUrl(dep.status_url)}
                            target="_blank"
                            rel="noreferrer"
                            className="inline-flex items-center gap-1 text-emerald-400 transition hover:text-emerald-300"
                          >
                            <ExternalLink className="h-3 w-3" />
                            Status page
                          </a>
                        ) : null}
                      </p>
                    </div>
                    <div className="flex shrink-0 items-center gap-2">
                      <button
                        onClick={() => void openHistory(dep)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100"
                      >
                        <History className="h-3.5 w-3.5" />
                        History
                      </button>
                      {isWriter ? (
                        <>
                          <button
                            onClick={() => openStatus(dep)}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-2.5 py-1 text-xs font-medium text-emerald-400 transition hover:bg-emerald-500/20"
                          >
                            Update status
                          </button>
                          <button
                            onClick={() => openEdit(dep)}
                            disabled={busy}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                            Edit
                          </button>
                          <button
                            onClick={() => void deleteDep(dep)}
                            disabled={busy}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-2.5 py-1 text-xs font-medium text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                            Delete
                          </button>
                        </>
                      ) : null}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Create / edit dependency modal */}
      {depModal ? (
        <Modal
          title={
            depModal.mode === "create"
              ? "New external dependency"
              : "Edit external dependency"
          }
          onClose={() => setDepModal(null)}
        >
          <form onSubmit={saveDep} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="dep-name">
                Name
              </label>
              <input
                id="dep-name"
                type="text"
                required
                maxLength={120}
                value={depModal.name}
                onChange={(e) =>
                  setDepModal({ ...depModal, name: e.target.value })
                }
                placeholder="Stripe"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="dep-provider">
                Provider
              </label>
              <input
                id="dep-provider"
                type="text"
                list="provider-presets"
                maxLength={30}
                value={depModal.provider}
                onChange={(e) =>
                  setDepModal({ ...depModal, provider: e.target.value })
                }
                placeholder="aws, cloudflare, stripe, github, custom…"
                className={inputCls}
              />
              <datalist id="provider-presets">
                {PROVIDER_PRESETS.map((p) => (
                  <option key={p} value={p} />
                ))}
              </datalist>
            </div>
            <div>
              <label className={labelCls} htmlFor="dep-status-url">
                Status page URL (optional)
              </label>
              <input
                id="dep-status-url"
                type="url"
                maxLength={500}
                value={depModal.statusUrl}
                onChange={(e) =>
                  setDepModal({ ...depModal, statusUrl: e.target.value })
                }
                placeholder="https://status.example.com"
                className={inputCls}
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setDepModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {depModal.mode === "create" ? "Create dependency" : "Save"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* Status update modal */}
      {statusModal ? (
        <Modal
          title={`Update status — ${statusModal.dependency.name}`}
          onClose={() => setStatusModal(null)}
        >
          <form onSubmit={saveStatus} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="status-select">
                New status
              </label>
              <select
                id="status-select"
                value={statusModal.status}
                onChange={(e) =>
                  setStatusModal({
                    ...statusModal,
                    status: e.target.value as DependencyStatus,
                  })
                }
                className={inputCls}
              >
                {DEPENDENCY_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {statusLabel(s)}
                  </option>
                ))}
              </select>
              <p className="mt-1 text-[11px] text-zinc-600">
                Current: {statusLabel(statusModal.dependency.current_status)} ·
                the transition is recorded in the dependency&apos;s history.
              </p>
            </div>
            <div>
              <label className={labelCls} htmlFor="status-note">
                Note (optional)
              </label>
              <textarea
                id="status-note"
                rows={3}
                maxLength={2000}
                value={statusModal.note}
                onChange={(e) =>
                  setStatusModal({ ...statusModal, note: e.target.value })
                }
                placeholder="Elevated API latency since 14:05 UTC…"
                className={inputCls}
              />
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setStatusModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Record status
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* History modal */}
      {historyFor ? (
        <Modal
          title={`${historyFor.name} — status history`}
          onClose={() => setHistoryFor(null)}
          wide
        >
          {historyLoading ? (
            <div className="flex items-center gap-2 py-6 text-sm text-zinc-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading history…
            </div>
          ) : history.length === 0 ? (
            <p className="py-4 text-center text-sm text-zinc-600">
              No transitions recorded yet — update the status to start the
              history.
            </p>
          ) : (
            <div className="divide-y divide-zinc-800/60">
              {history.map((event) => (
                <div key={event.id} className="py-2.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${statusCls(
                        event.previous_status
                      )}`}
                    >
                      {statusLabel(event.previous_status)}
                    </span>
                    <span className="text-zinc-600">→</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${statusCls(
                        event.new_status
                      )}`}
                    >
                      {statusLabel(event.new_status)}
                    </span>
                    <span className="ml-auto text-[11px] text-zinc-500">
                      {fmtDateTime(event.recorded_at)}
                    </span>
                  </div>
                  {event.note ? (
                    <p className="mt-1 text-xs text-zinc-400">“{event.note}”</p>
                  ) : null}
                </div>
              ))}
            </div>
          )}
        </Modal>
      ) : null}
    </div>
  );
}