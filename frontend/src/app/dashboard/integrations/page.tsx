"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Check,
  Copy,
  History,
  Loader2,
  Pencil,
  Plug,
  Plus,
  Power,
  Trash2,
} from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { API_BASE, api, errorMessage } from "@/lib/api";
import type {
  InboundEvent,
  InboundIntegration,
  InboundSeverity,
  MeResponse,
} from "@/lib/types";

const INBOUND_SEVERITIES: InboundSeverity[] = [
  "info",
  "warning",
  "critical",
];

/** Source presets offered in the create/edit form (free text allowed). */
const SOURCE_PRESETS = [
  "generic",
  "grafana",
  "sentry",
  "pagerduty",
  "datadog",
  "custom",
];

/** Absolute public ingest URL for a token (works behind the nginx proxy). */
function ingestUrl(token: string): string {
  if (typeof window === "undefined") return `/api/v1/ingest/${token}`;
  const base = API_BASE.startsWith("http")
    ? API_BASE
    : `${window.location.origin}${API_BASE}`;
  return `${base}/ingest/${token}`;
}

function severityCls(severity: string): string {
  switch (severity) {
    case "info":
      return "bg-sky-500/10 text-sky-400";
    case "warning":
      return "bg-amber-500/10 text-amber-400";
    case "critical":
      return "bg-rose-500/10 text-rose-400";
    default:
      return "bg-zinc-800 text-zinc-400";
  }
}

function statusLabel(value: string): string {
  return value.charAt(0).toUpperCase() + value.slice(1);
}

function fmtDateTime(value: string | null): string {
  if (!value) return "—";
  try {
    return new Date(value).toLocaleString();
  } catch {
    return value;
  }
}

interface IntegrationModalState {
  mode: "create" | "edit";
  /** Set when editing. */
  id?: number;
  name: string;
  sourceType: string;
  defaultSeverity: InboundSeverity;
  autoCreateIncident: boolean;
}

export default function IntegrationsPage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [integrations, setIntegrations] = useState<InboundIntegration[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [modal, setModal] = useState<IntegrationModalState | null>(null);
  // Integration whose recent events are being inspected.
  const [eventsFor, setEventsFor] = useState<InboundIntegration | null>(null);
  const [events, setEvents] = useState<InboundEvent[]>([]);
  const [eventsLoading, setEventsLoading] = useState(false);
  // Token currently copied to the clipboard (for the "Copied" check).
  const [copiedToken, setCopiedToken] = useState<string | null>(null);

  // Only owners/admins may mutate integrations (backend 403s members).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const refresh = useCallback(async () => {
    setIntegrations(await api.listInboundIntegrations());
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
    setModal({
      mode: "create",
      name: "",
      sourceType: "generic",
      defaultSeverity: "warning",
      autoCreateIncident: true,
    });
  }

  function openEdit(integration: InboundIntegration) {
    setModal({
      mode: "edit",
      id: integration.id,
      name: integration.name,
      sourceType: integration.source_type,
      defaultSeverity: integration.default_severity,
      autoCreateIncident: integration.auto_create_incident,
    });
  }

  /** Create or patch the integration in the modal, then refresh. */
  async function saveIntegration(e: React.FormEvent) {
    e.preventDefault();
    if (!modal) return;
    const name = modal.name.trim();
    if (!name) {
      setError("Name is required.");
      return;
    }
    const sourceType = modal.sourceType.trim() || "generic";
    setBusy(true);
    setError(null);
    try {
      if (modal.mode === "create") {
        await api.createInboundIntegration({
          name,
          source_type: sourceType,
          default_severity: modal.defaultSeverity,
          auto_create_incident: modal.autoCreateIncident,
        });
      } else if (modal.id !== undefined) {
        await api.patchInboundIntegration(modal.id, {
          name,
          source_type: sourceType,
          default_severity: modal.defaultSeverity,
          auto_create_incident: modal.autoCreateIncident,
        });
      }
      await refresh();
      setModal(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function toggleField(
    integration: InboundIntegration,
    field: "is_active" | "auto_create_incident"
  ) {
    setBusy(true);
    setError(null);
    try {
      await api.patchInboundIntegration(integration.id, {
        [field]: !integration[field],
      });
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteIntegration(integration: InboundIntegration) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteInboundIntegration(integration.id);
      if (eventsFor?.id === integration.id) setEventsFor(null);
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function copyToken(token: string) {
    try {
      await navigator.clipboard.writeText(ingestUrl(token));
      setCopiedToken(token);
      setTimeout(() => setCopiedToken(null), 1500);
    } catch {
      setError("Clipboard unavailable — copy the URL manually.");
    }
  }

  async function openEvents(integration: InboundIntegration) {
    setEventsFor(integration);
    setEvents([]);
    setEventsLoading(true);
    try {
      setEvents(await api.listInboundEvents(integration.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setEventsLoading(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            Inbound integrations
          </h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Hand an external alert source a webhook URL — Grafana, Sentry,
            cron jobs — and let PulseGrid ingest alerts and (optionally)
            open incidents automatically.
          </p>
        </div>
        {isWriter && !loading ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New integration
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
          <Loader2 className="h-4 w-4 animate-spin" /> Loading integrations…
        </div>
      ) : integrations.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-6 py-16 text-center">
          <Plug className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm font-medium text-zinc-300">
            No inbound integrations yet
          </p>
          <p className="mt-1 text-sm text-zinc-500">
            Create one to get a public ingest URL your monitoring stack can
            POST alerts to.
          </p>
          {isWriter ? (
            <button
              onClick={openCreate}
              className={`${primaryBtnCls} mx-auto mt-4`}
            >
              <Plus className="h-4 w-4" />
              New integration
            </button>
          ) : null}
        </div>
      ) : (
        <div className="space-y-3">
          {integrations.map((integration) => (
            <div
              key={integration.id}
              className="rounded-xl border border-zinc-800 bg-zinc-900"
            >
              <div className="flex flex-wrap items-start justify-between gap-3 px-5 py-4">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2.5">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {integration.name}
                    </p>
                    {integration.source_type &&
                    integration.source_type !== "generic" ? (
                      <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-[11px] font-medium uppercase text-zinc-400">
                        {integration.source_type}
                      </span>
                    ) : null}
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                        integration.is_active
                          ? "bg-emerald-500/10 text-emerald-400"
                          : "bg-zinc-800 text-zinc-500"
                      }`}
                    >
                      {integration.is_active ? "Active" : "Inactive"}
                    </span>
                  </div>

                  {/* Ingest URL + copy */}
                  <div className="mt-2 flex items-center gap-2">
                    <code className="min-w-0 flex-1 truncate rounded-lg border border-zinc-800 bg-zinc-950 px-2.5 py-1.5 text-xs text-zinc-400">
                      {ingestUrl(integration.ingest_token)}
                    </code>
                    <button
                      onClick={() => void copyToken(integration.ingest_token)}
                      className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100"
                    >
                      {copiedToken === integration.ingest_token ? (
                        <Check className="h-3.5 w-3.5 text-emerald-400" />
                      ) : (
                        <Copy className="h-3.5 w-3.5" />
                      )}
                      {copiedToken === integration.ingest_token
                        ? "Copied"
                        : "Copy URL"}
                    </button>
                  </div>

                  <p className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-0.5 text-xs text-zinc-500">
                    <span>
                      {integration.events_received.toLocaleString()} events
                      received
                    </span>
                    <span>
                      Default severity:{" "}
                      <span
                        className={`rounded-full px-1.5 py-0.5 text-[10px] font-medium ${severityCls(
                          integration.default_severity
                        )}`}
                      >
                        {statusLabel(integration.default_severity)}
                      </span>
                    </span>
                    <span>
                      Auto-create incidents:{" "}
                      {integration.auto_create_incident ? "on" : "off"}
                    </span>
                  </p>
                </div>

                <div className="flex shrink-0 items-center gap-2">
                  <button
                    onClick={() => void openEvents(integration)}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100"
                  >
                    <History className="h-3.5 w-3.5" />
                    Events
                  </button>
                  {isWriter ? (
                    <>
                      <button
                        onClick={() =>
                          void toggleField(integration, "is_active")
                        }
                        disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                      >
                        <Power className="h-3.5 w-3.5" />
                        {integration.is_active ? "Deactivate" : "Activate"}
                      </button>
                      <button
                        onClick={() =>
                          void toggleField(integration, "auto_create_incident")
                        }
                        disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                      >
                        Auto-incident:{" "}
                        {integration.auto_create_incident ? "On" : "Off"}
                      </button>
                      <button
                        onClick={() => openEdit(integration)}
                        disabled={busy}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                      >
                        <Pencil className="h-3.5 w-3.5" />
                        Edit
                      </button>
                      <button
                        onClick={() => void deleteIntegration(integration)}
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

      {/* Create / edit integration modal */}
      {modal ? (
        <Modal
          title={
            modal.mode === "create"
              ? "New inbound integration"
              : "Edit inbound integration"
          }
          onClose={() => setModal(null)}
        >
          <form onSubmit={saveIntegration} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="int-name">
                Name
              </label>
              <input
                id="int-name"
                type="text"
                required
                maxLength={120}
                value={modal.name}
                onChange={(e) =>
                  setModal({ ...modal, name: e.target.value })
                }
                placeholder="Grafana Cloud alerts"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="int-source">
                Source type
              </label>
              <input
                id="int-source"
                type="text"
                list="source-presets"
                maxLength={30}
                value={modal.sourceType}
                onChange={(e) =>
                  setModal({ ...modal, sourceType: e.target.value })
                }
                placeholder="generic, grafana, sentry, pagerduty…"
                className={inputCls}
              />
              <datalist id="source-presets">
                {SOURCE_PRESETS.map((s) => (
                  <option key={s} value={s} />
                ))}
              </datalist>
            </div>
            <div>
              <label className={labelCls} htmlFor="int-severity">
                Default severity
              </label>
              <select
                id="int-severity"
                value={modal.defaultSeverity}
                onChange={(e) =>
                  setModal({
                    ...modal,
                    defaultSeverity: e.target.value as InboundSeverity,
                  })
                }
                className={inputCls}
              >
                {INBOUND_SEVERITIES.map((s) => (
                  <option key={s} value={s}>
                    {statusLabel(s)}
                  </option>
                ))}
              </select>
              <p className="mt-1 text-[11px] text-zinc-600">
                Used when an alert payload omits a severity.
              </p>
            </div>
            {modal.mode === "create" ? (
              <label className="flex items-center gap-2 text-sm text-zinc-300">
                <input
                  type="checkbox"
                  checked={modal.autoCreateIncident}
                  onChange={(e) =>
                    setModal({
                      ...modal,
                      autoCreateIncident: e.target.checked,
                    })
                  }
                  className="h-4 w-4 rounded border-zinc-700 bg-zinc-950"
                />
                Auto-create an incident for each alert
              </label>
            ) : null}
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setModal(null)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {modal.mode === "create" ? "Create integration" : "Save"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* Recent events modal */}
      {eventsFor ? (
        <Modal
          title={`${eventsFor.name} — recent events`}
          onClose={() => setEventsFor(null)}
          wide
        >
          {eventsLoading ? (
            <div className="flex items-center gap-2 py-6 text-sm text-zinc-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading events…
            </div>
          ) : events.length === 0 ? (
            <p className="py-4 text-center text-sm text-zinc-600">
              No events ingested yet — POST to the ingest URL to see them
              here.
            </p>
          ) : (
            <div className="divide-y divide-zinc-800/60">
              {events.map((event) => (
                <div key={event.id} className="py-2.5">
                  <div className="flex flex-wrap items-center gap-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${severityCls(
                        event.severity
                      )}`}
                    >
                      {statusLabel(event.severity)}
                    </span>
                    <p className="min-w-0 flex-1 truncate text-xs font-medium text-zinc-200">
                      {event.title}
                    </p>
                    <span className="ml-auto text-[11px] text-zinc-500">
                      {fmtDateTime(event.received_at)}
                    </span>
                  </div>
                  <p className="mt-1 flex flex-wrap items-center gap-x-3 text-[11px] text-zinc-500">
                    {event.external_id ? (
                      <span>external_id: {event.external_id}</span>
                    ) : null}
                    {event.incident_id ? (
                      <span className="text-emerald-400">
                        incident #{event.incident_id} created
                      </span>
                    ) : null}
                  </p>
                </div>
              ))}
            </div>
          )}
        </Modal>
      ) : null}
    </div>
  );
}