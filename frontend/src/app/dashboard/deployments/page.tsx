"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader2, Pencil, Plus, Rocket, Search, Trash2 } from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type {
  Deployment,
  DeploymentCorrelation,
  DeploymentStatus,
  Incident,
  MeResponse,
  Service,
} from "@/lib/types";
import {
  DEPLOYMENT_ENVIRONMENTS,
  DEPLOYMENT_STATUSES,
} from "@/lib/types";

/** Environment presets offered in the log form (free text allowed). */
const ENVIRONMENTS = DEPLOYMENT_ENVIRONMENTS;

/** Correlation windows offered in the incident-correlate widget (minutes). */
const WINDOWS = [
  { value: 15, label: "15 minutes" },
  { value: 30, label: "30 minutes" },
  { value: 60, label: "1 hour" },
  { value: 180, label: "3 hours" },
  { value: 360, label: "6 hours" },
  { value: 1440, label: "24 hours" },
];

/** Status → dot + badge classes. */
function statusCls(status: string): string {
  switch (status) {
    case "succeeded":
      return "bg-emerald-500/10 text-emerald-400";
    case "failed":
      return "bg-rose-500/10 text-rose-400";
    case "in_progress":
      return "bg-sky-500/10 text-sky-400";
    case "rolled_back":
      return "bg-amber-500/10 text-amber-400";
    default:
      return "bg-zinc-800 text-zinc-400";
  }
}

function statusDotCls(status: string): string {
  switch (status) {
    case "succeeded":
      return "bg-emerald-400";
    case "failed":
      return "bg-rose-400";
    case "in_progress":
      return "bg-sky-400";
    case "rolled_back":
      return "bg-amber-400";
    default:
      return "bg-zinc-500";
  }
}

function statusLabel(status: string): string {
  return status
    .split("_")
    .map((part) => part.charAt(0).toUpperCase() + part.slice(1))
    .join(" ");
}

function fmtDateTime(value: string | null): string {
  if (!value) return "—";
  try {
    return parseIso(value).toLocaleString();
  } catch {
    return value;
  }
}

/** datetime-local value for a Date, in the browser's local timezone. */
function toLocalInput(d: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(
    d.getHours()
  )}:${pad(d.getMinutes())}`;
}

interface DepModalState {
  mode: "create" | "edit";
  /** Set when editing. */
  id?: number;
  version: string;
  environment: string;
  /** "" = org-wide (no service). */
  serviceId: string;
  commitSha: string;
  deployedBy: string;
  status: DeploymentStatus;
  /** datetime-local value; "" on create means "now". */
  deployedAt: string;
  summary: string;
}

export default function DeploymentsPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [deployments, setDeployments] = useState<Deployment[]>([]);
  const [services, setServices] = useState<Service[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // Timeline filters (sent to the backend).
  const [envFilter, setEnvFilter] = useState("");
  const [serviceFilter, setServiceFilter] = useState("");
  const [depModal, setDepModal] = useState<DepModalState | null>(null);

  // Incident-correlation widget state.
  const [incidentId, setIncidentId] = useState("");
  const [windowMinutes, setWindowMinutes] = useState(60);
  const [correlation, setCorrelation] = useState<DeploymentCorrelation | null>(
    null
  );
  const [correlating, setCorrelating] = useState(false);

  // Only owners/admins may mutate deployments (backend 403s members).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const serviceName = useCallback(
    (id: number | null | undefined) =>
      id == null
        ? null
        : services.find((s) => s.id === id)?.name ?? `Service #${id}`,
    [services]
  );

  const refresh = useCallback(async () => {
    const params: { environment?: string; service_id?: number } = {};
    if (envFilter) params.environment = envFilter;
    if (serviceFilter) params.service_id = Number(serviceFilter);
    const list = await api.listDeployments(
      envFilter || serviceFilter ? params : undefined
    );
    setDeployments(list);
  }, [envFilter, serviceFilter]);

  useEffect(() => {
    let cancelled = false;
    Promise.all([api.me(), api.listServices(), api.listIncidents()])
      .then(([meResp, svcList, incList]) => {
        if (cancelled) return;
        setMe(meResp);
        setServices(svcList);
        setIncidents(incList);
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
  }, []);

  // Re-fetch the timeline whenever a filter changes.
  useEffect(() => {
    if (loading) return;
    let cancelled = false;
    refresh().catch((err) => {
      if (!cancelled) setError(errorMessage(err));
    });
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [envFilter, serviceFilter]);

  function openCreate() {
    setDepModal({
      mode: "create",
      version: "",
      environment: "production",
      serviceId: "",
      commitSha: "",
      deployedBy: "",
      status: "succeeded",
      deployedAt: "",
      summary: "",
    });
  }

  function openEdit(dep: Deployment) {
    setDepModal({
      mode: "edit",
      id: dep.id,
      version: dep.version,
      environment: dep.environment,
      serviceId: dep.service_id != null ? String(dep.service_id) : "",
      commitSha: dep.commit_sha ?? "",
      deployedBy: dep.deployed_by ?? "",
      status: dep.status,
      deployedAt: toLocalInput(parseIso(dep.deployed_at)),
      summary: dep.summary ?? "",
    });
  }

  /** Create or patch the deployment in the modal, then refresh. */
  async function saveDep(e: React.FormEvent) {
    e.preventDefault();
    if (!depModal) return;
    const version = depModal.version.trim();
    if (!version) {
      setError("Version is required.");
      return;
    }
    const environment = depModal.environment.trim() || "production";
    const serviceId = depModal.serviceId ? Number(depModal.serviceId) : null;
    // Blank on create → backend defaults to now; on edit the field is
    // always prefilled, so it converts back to an ISO timestamp.
    const deployedAt = depModal.deployedAt
      ? new Date(depModal.deployedAt).toISOString()
      : undefined;
    setBusy(true);
    setError(null);
    try {
      if (depModal.mode === "create") {
        await api.createDeployment({
          version,
          environment,
          service_id: serviceId,
          commit_sha: depModal.commitSha.trim() || null,
          summary: depModal.summary.trim() || null,
          deployed_by: depModal.deployedBy.trim() || null,
          status: depModal.status,
          ...(deployedAt ? { deployed_at: deployedAt } : {}),
        });
      } else if (depModal.id !== undefined) {
        await api.patchDeployment(depModal.id, {
          version,
          environment,
          service_id: serviceId,
          commit_sha: depModal.commitSha.trim() || null,
          summary: depModal.summary.trim() || null,
          deployed_by: depModal.deployedBy.trim() || null,
          status: depModal.status,
          ...(deployedAt ? { deployed_at: deployedAt } : {}),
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

  async function deleteDep(dep: Deployment) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteDeployment(dep.id);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  /** Run the incident-correlation lookup for the selected incident. */
  async function runCorrelate() {
    if (!incidentId) return;
    setCorrelating(true);
    setError(null);
    try {
      setCorrelation(
        await api.correlateDeployments(Number(incidentId), windowMinutes)
      );
    } catch (err) {
      setError(errorMessage(err));
      setCorrelation(null);
    } finally {
      setCorrelating(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Deployments</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Log every change event — version, environment, service and who
            shipped it — and correlate incidents with the deployments that
            landed right before them.
          </p>
        </div>
        {isWriter && !loading ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            Log deployment
          </button>
        ) : null}
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {/* Incident correlation widget */}
      <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-5">
        <div className="flex flex-wrap items-end gap-3">
          <div className="min-w-52 flex-1">
            <label className={labelCls} htmlFor="corr-incident">
              Incident
            </label>
            <select
              id="corr-incident"
              value={incidentId}
              onChange={(e) => {
                setIncidentId(e.target.value);
                setCorrelation(null);
              }}
              className={inputCls}
            >
              <option value="">Select an incident…</option>
              {incidents.map((inc) => (
                <option key={inc.id} value={inc.id}>
                  #{inc.id} — {inc.title} ({inc.status})
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className={labelCls} htmlFor="corr-window">
              Look-back window
            </label>
            <select
              id="corr-window"
              value={windowMinutes}
              onChange={(e) => setWindowMinutes(Number(e.target.value))}
              className={inputCls}
            >
              {WINDOWS.map((w) => (
                <option key={w.value} value={w.value}>
                  {w.label}
                </option>
              ))}
            </select>
          </div>
          <button
            onClick={() => void runCorrelate()}
            disabled={!incidentId || correlating}
            className={secondaryBtnCls}
          >
            {correlating ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Search className="h-4 w-4" />
            )}
            Find suspects
          </button>
        </div>

        {correlation ? (
          <div className="mt-4 border-t border-zinc-800/60 pt-4">
            {correlation.deployments.length === 0 ? (
              <p className="text-sm text-zinc-500">
                No deployments landed in the{" "}
                {windowMinutes === 1
                  ? "minute"
                  : `${windowMinutes} minutes`}{" "}
                before “{correlation.incident_title}” started (
                {fmtDateTime(correlation.incident_started_at)}).
              </p>
            ) : (
              <>
                <p className="text-xs text-zinc-500">
                  {correlation.deployments.length} deployment
                  {correlation.deployments.length === 1 ? "" : "s"} landed
                  between {fmtDateTime(correlation.window_start)} and{" "}
                  {fmtDateTime(correlation.incident_started_at)} — prime
                  suspects for “{correlation.incident_title}”.
                </p>
                <div className="mt-3 space-y-2">
                  {correlation.deployments.map((dep) => (
                    <div
                      key={dep.id}
                      className="flex flex-wrap items-center gap-2 rounded-lg bg-zinc-950/60 px-3 py-2 text-sm"
                    >
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${statusCls(
                          dep.status
                        )}`}
                      >
                        {statusLabel(dep.status)}
                      </span>
                      <span className="font-mono text-zinc-100">
                        {dep.version}
                      </span>
                      <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-[11px] font-medium uppercase text-zinc-400">
                        {dep.environment}
                      </span>
                      {serviceName(dep.service_id) ? (
                        <span className="text-xs text-zinc-500">
                          {serviceName(dep.service_id)}
                        </span>
                      ) : null}
                      <span className="ml-auto text-[11px] text-zinc-500">
                        {fmtDateTime(dep.deployed_at)}
                      </span>
                    </div>
                  ))}
                </div>
              </>
            )}
          </div>
        ) : null}
      </div>

      {/* Timeline filters */}
      <div className="flex flex-wrap items-end gap-3">
        <div>
          <label className={labelCls} htmlFor="filter-env">
            Environment
          </label>
          <select
            id="filter-env"
            value={envFilter}
            onChange={(e) => setEnvFilter(e.target.value)}
            className={inputCls}
          >
            <option value="">All environments</option>
            {ENVIRONMENTS.map((env) => (
              <option key={env} value={env}>
                {env}
              </option>
            ))}
          </select>
        </div>
        <div>
          <label className={labelCls} htmlFor="filter-service">
            Service
          </label>
          <select
            id="filter-service"
            value={serviceFilter}
            onChange={(e) => setServiceFilter(e.target.value)}
            className={inputCls}
          >
            <option value="">All services</option>
            {services.map((svc) => (
              <option key={svc.id} value={svc.id}>
                {svc.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading deployments…
        </div>
      ) : deployments.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-6 py-16 text-center">
          <Rocket className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm font-medium text-zinc-300">
            No deployments logged
          </p>
          <p className="mt-1 text-sm text-zinc-500">
            Record what shipped, where and when — the timeline doubles as the
            prime-suspect list when an incident hits.
          </p>
          {isWriter ? (
            <button
              onClick={openCreate}
              className={`${primaryBtnCls} mx-auto mt-4`}
            >
              <Plus className="h-4 w-4" />
              Log deployment
            </button>
          ) : null}
        </div>
      ) : (
        /* Deployment timeline — newest first */
        <div className="relative space-y-0 pl-5">
          <div
            className="absolute inset-y-1 left-[5px] w-px bg-zinc-800"
            aria-hidden
          />
          {deployments.map((dep) => (
            <div key={dep.id} className="relative pb-4">
              <span
                className={`absolute -left-5 top-4 h-[11px] w-[11px] rounded-full ring-4 ring-zinc-950 ${statusDotCls(
                  dep.status
                )}`}
                aria-hidden
              />
              <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
                <div className="flex flex-wrap items-center justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2.5">
                      <p className="truncate font-mono text-sm font-medium text-zinc-100">
                        {dep.version}
                      </p>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${statusCls(
                          dep.status
                        )}`}
                      >
                        {statusLabel(dep.status)}
                      </span>
                      <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-[11px] font-medium uppercase text-zinc-400">
                        {dep.environment}
                      </span>
                      {serviceName(dep.service_id) ? (
                        <span className="rounded-full border border-zinc-700 px-2 py-0.5 text-[11px] font-medium text-zinc-300">
                          {serviceName(dep.service_id)}
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-zinc-500">
                      <span>{fmtDateTime(dep.deployed_at)}</span>
                      {dep.deployed_by ? (
                        <span>by {dep.deployed_by}</span>
                      ) : null}
                      {dep.commit_sha ? (
                        <span className="font-mono">{dep.commit_sha.slice(0, 10)}</span>
                      ) : null}
                    </p>
                    {dep.summary ? (
                      <p className="mt-1.5 text-sm text-zinc-400">
                        {dep.summary}
                      </p>
                    ) : null}
                  </div>
                  {isWriter ? (
                    <div className="flex shrink-0 items-center gap-2">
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
                    </div>
                  ) : null}
                </div>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Create / edit deployment modal */}
      {depModal ? (
        <Modal
          title={
            depModal.mode === "create"
              ? "Log a deployment"
              : "Edit deployment"
          }
          onClose={() => setDepModal(null)}
        >
          <form onSubmit={saveDep} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="dep-version">
                  Version
                </label>
                <input
                  id="dep-version"
                  type="text"
                  required
                  maxLength={120}
                  value={depModal.version}
                  onChange={(e) =>
                    setDepModal({ ...depModal, version: e.target.value })
                  }
                  placeholder="v2.4.1"
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="dep-environment">
                  Environment
                </label>
                <input
                  id="dep-environment"
                  type="text"
                  required
                  maxLength={50}
                  list="dep-env-presets"
                  value={depModal.environment}
                  onChange={(e) =>
                    setDepModal({ ...depModal, environment: e.target.value })
                  }
                  placeholder="production"
                  className={inputCls}
                />
                <datalist id="dep-env-presets">
                  {ENVIRONMENTS.map((env) => (
                    <option key={env} value={env} />
                  ))}
                </datalist>
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="dep-service">
                  Service
                </label>
                <select
                  id="dep-service"
                  value={depModal.serviceId}
                  onChange={(e) =>
                    setDepModal({ ...depModal, serviceId: e.target.value })
                  }
                  className={inputCls}
                >
                  <option value="">Org-wide (no service)</option>
                  {services.map((svc) => (
                    <option key={svc.id} value={svc.id}>
                      {svc.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelCls} htmlFor="dep-status">
                  Status
                </label>
                <select
                  id="dep-status"
                  value={depModal.status}
                  onChange={(e) =>
                    setDepModal({
                      ...depModal,
                      status: e.target.value as DeploymentStatus,
                    })
                  }
                  className={inputCls}
                >
                  {DEPLOYMENT_STATUSES.map((s) => (
                    <option key={s} value={s}>
                      {statusLabel(s)}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="dep-commit">
                  Commit SHA (optional)
                </label>
                <input
                  id="dep-commit"
                  type="text"
                  maxLength={64}
                  value={depModal.commitSha}
                  onChange={(e) =>
                    setDepModal({ ...depModal, commitSha: e.target.value })
                  }
                  placeholder="a1b2c3d…"
                  className={`${inputCls} font-mono`}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="dep-deployed-by">
                  Deployed by (optional)
                </label>
                <input
                  id="dep-deployed-by"
                  type="text"
                  maxLength={255}
                  value={depModal.deployedBy}
                  onChange={(e) =>
                    setDepModal({ ...depModal, deployedBy: e.target.value })
                  }
                  placeholder="@mustafa"
                  className={inputCls}
                />
              </div>
            </div>
            <div>
              <label className={labelCls} htmlFor="dep-deployed-at">
                Deployed at
              </label>
              <input
                id="dep-deployed-at"
                type="datetime-local"
                value={depModal.deployedAt}
                onChange={(e) =>
                  setDepModal({ ...depModal, deployedAt: e.target.value })
                }
                className={inputCls}
              />
              <p className="mt-1 text-[11px] text-zinc-600">
                {depModal.mode === "create"
                  ? "Leave blank to log it as happening now."
                  : "Backdating is allowed — correlation uses this timestamp."}
              </p>
            </div>
            <div>
              <label className={labelCls} htmlFor="dep-summary">
                Summary (optional)
              </label>
              <textarea
                id="dep-summary"
                rows={3}
                maxLength={4000}
                value={depModal.summary}
                onChange={(e) =>
                  setDepModal({ ...depModal, summary: e.target.value })
                }
                placeholder="Shipped the new routing layer + hotfix…"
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
                {depModal.mode === "create" ? "Log deployment" : "Save"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}