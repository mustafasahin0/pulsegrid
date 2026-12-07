"use client";

import { Fragment, useCallback, useEffect, useState } from "react";
import { Check, Copy, Loader2, Plus, Trash2, Webhook, Zap } from "lucide-react";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import {
  WEBHOOK_EVENT_TYPES,
  type WebhookDelivery,
  type WebhookEndpoint,
  type WebhookTestResult,
} from "@/lib/types";

function fmtTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Short label for an endpoint's subscription list. */
function eventsLabel(events: string[] | null): string {
  if (events === null) return "All events";
  if (events.length === 0) return "No events";
  return `${events.length} event${events.length === 1 ? "" : "s"}`;
}

export default function WebhooksPage() {
  const [hooks, setHooks] = useState<WebhookEndpoint[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create modal
  const [showCreate, setShowCreate] = useState(false);
  const [newUrl, setNewUrl] = useState("");
  const [newName, setNewName] = useState("");
  const [newEvents, setNewEvents] = useState<string[]>([...WEBHOOK_EVENT_TYPES]);
  const [creating, setCreating] = useState(false);

  // Per-endpoint actions
  const [testingId, setTestingId] = useState<number | null>(null);
  const [testResults, setTestResults] = useState<
    Record<number, WebhookTestResult>
  >({});
  const [copiedId, setCopiedId] = useState<number | null>(null);

  // Delivery log (selected endpoint)
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [deliveries, setDeliveries] = useState<WebhookDelivery[]>([]);
  const [deliveriesLoading, setDeliveriesLoading] = useState(false);
  const [expandedId, setExpandedId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setHooks(await api.listWebhooks());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const refreshDeliveries = useCallback(async (id: number) => {
    setDeliveriesLoading(true);
    try {
      setDeliveries(await api.listWebhookDeliveries(id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDeliveriesLoading(false);
    }
  }, []);

  // Load the delivery log whenever the selection changes.
  useEffect(() => {
    if (selectedId === null) {
      setDeliveries([]);
      return;
    }
    let cancelled = false;
    setDeliveriesLoading(true);
    api
      .listWebhookDeliveries(selectedId)
      .then((rows) => {
        if (!cancelled) setDeliveries(rows);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setDeliveriesLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  function toggleEvent(event: string) {
    setNewEvents((prev) =>
      prev.includes(event) ? prev.filter((e) => e !== event) : [...prev, event]
    );
  }

  async function submitCreate(e: React.FormEvent) {
    e.preventDefault();
    setCreating(true);
    setError(null);
    try {
      await api.createWebhook({
        url: newUrl.trim(),
        name: newName.trim() || null,
        // Everything checked => null ("all events"), which also picks up
        // event types added in future releases.
        events:
          newEvents.length === WEBHOOK_EVENT_TYPES.length ? null : newEvents,
      });
      setShowCreate(false);
      setNewUrl("");
      setNewName("");
      setNewEvents([...WEBHOOK_EVENT_TYPES]);
      setNotice(
        "Endpoint created — verify with Test Fire, then copy the signing secret."
      );
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setCreating(false);
    }
  }

  async function toggleActive(hook: WebhookEndpoint) {
    setError(null);
    try {
      await api.patchWebhook(hook.id, { is_active: !hook.is_active });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function testFire(hook: WebhookEndpoint) {
    setTestingId(hook.id);
    setError(null);
    try {
      const result = await api.testWebhook(hook.id);
      setTestResults((prev) => ({ ...prev, [hook.id]: result }));
      if (selectedId === hook.id) await refreshDeliveries(hook.id);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setTestingId(null);
    }
  }

  async function copySecret(hook: WebhookEndpoint) {
    setError(null);
    try {
      const { secret } = await api.getWebhookSecret(hook.id);
      await navigator.clipboard.writeText(secret);
      setCopiedId(hook.id);
      window.setTimeout(
        () => setCopiedId((cur) => (cur === hook.id ? null : cur)),
        1500
      );
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function remove(hook: WebhookEndpoint) {
    if (
      !window.confirm(
        `Delete webhook "${hook.name || hook.url}"? Its delivery log is removed too.`
      )
    ) {
      return;
    }
    setError(null);
    try {
      await api.deleteWebhook(hook.id);
      if (selectedId === hook.id) setSelectedId(null);
      setNotice("Webhook deleted.");
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const selected = hooks.find((h) => h.id === selectedId) ?? null;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Webhooks</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Signed outbound notifications for incident &amp; heartbeat events.
            Every delivery is signed with HMAC-SHA256 (
            <code className="text-zinc-400">X-PulseGrid-Signature</code>) and
            logged below.
          </p>
        </div>
        <button onClick={() => setShowCreate(true)} className={primaryBtnCls}>
          <Plus className="h-4 w-4" />
          New endpoint
        </button>
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}
      {notice ? (
        <p className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-4 py-3 text-sm text-emerald-400">
          {notice}
        </p>
      ) : null}

      {loading && hooks.length === 0 ? (
        <p className="text-sm text-zinc-500">Loading webhooks…</p>
      ) : hooks.length === 0 ? (
        <div className="rounded-xl border border-dashed border-zinc-800 px-6 py-10 text-center">
          <Webhook className="mx-auto h-8 w-8 text-zinc-600" />
          <p className="mt-3 text-sm text-zinc-400">No webhook endpoints yet.</p>
          <p className="mt-1 text-xs text-zinc-600">
            Create one to receive signed incident and heartbeat events.
          </p>
        </div>
      ) : (
        <ul className="space-y-3">
          {hooks.map((hook) => {
            const result = testResults[hook.id];
            return (
              <li
                key={hook.id}
                className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-zinc-100">
                        {hook.name || hook.url}
                      </span>
                      {!hook.is_active ? (
                        <span className="rounded-full border border-zinc-700 px-2 py-0.5 text-[11px] text-zinc-500">
                          Inactive
                        </span>
                      ) : null}
                      <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[11px] text-emerald-400">
                        {eventsLabel(hook.events)}
                      </span>
                    </div>
                    <p className="mt-1 truncate font-mono text-xs text-zinc-500">
                      {hook.url}
                    </p>
                    <p className="mt-1 text-[11px] text-zinc-600">
                      Secret {hook.secret_hint} · created {fmtTime(hook.created_at)}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      onClick={() => void testFire(hook)}
                      disabled={testingId === hook.id}
                      className={secondaryBtnCls}
                      title="Send a signed test delivery (always logged)"
                    >
                      {testingId === hook.id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Zap className="h-3.5 w-3.5" />
                      )}
                      Test fire
                    </button>
                    <button
                      onClick={() => void copySecret(hook)}
                      className={secondaryBtnCls}
                      title="Copy the full signing secret"
                    >
                      {copiedId === hook.id ? (
                        <Check className="h-3.5 w-3.5 text-emerald-400" />
                      ) : (
                        <Copy className="h-3.5 w-3.5" />
                      )}
                      {copiedId === hook.id ? "Copied" : "Secret"}
                    </button>
                    <button
                      onClick={() =>
                        setSelectedId((cur) => (cur === hook.id ? null : hook.id))
                      }
                      className={secondaryBtnCls}
                    >
                      Deliveries
                    </button>
                    <button
                      onClick={() => void toggleActive(hook)}
                      className={secondaryBtnCls}
                    >
                      {hook.is_active ? "Disable" : "Enable"}
                    </button>
                    <button
                      onClick={() => void remove(hook)}
                      className="rounded-lg border border-zinc-700 bg-zinc-900 p-2 text-zinc-400 transition hover:border-rose-500/50 hover:text-rose-400"
                      title="Delete endpoint"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                {hook.events !== null && hook.events.length > 0 ? (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {hook.events.map((event) => (
                      <span
                        key={event}
                        className="rounded border border-zinc-700 bg-zinc-950 px-1.5 py-0.5 font-mono text-[11px] text-zinc-400"
                      >
                        {event}
                      </span>
                    ))}
                  </div>
                ) : null}
                {result ? (
                  <p
                    className={`mt-2 text-xs ${
                      result.delivered ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {result.delivered
                      ? `Test delivered (HTTP ${result.status_code ?? "?"}).`
                      : `Test failed: ${result.error ?? `HTTP ${result.status_code ?? "?"}`}.`}
                  </p>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}

      {selectedId !== null ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60">
          <div className="flex items-center justify-between border-b border-zinc-800 px-4 py-3">
            <h2 className="text-sm font-semibold text-zinc-100">
              Delivery log — {selected ? selected.name || selected.url : `#${selectedId}`}
            </h2>
            <button
              onClick={() => setSelectedId(null)}
              className="text-xs text-zinc-500 transition hover:text-zinc-300"
            >
              Hide
            </button>
          </div>
          {deliveriesLoading ? (
            <p className="px-4 py-6 text-sm text-zinc-500">Loading deliveries…</p>
          ) : deliveries.length === 0 ? (
            <p className="px-4 py-6 text-sm text-zinc-500">
              No deliveries yet — use Test fire to send one.
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wider text-zinc-500">
                    <th className="px-4 py-2 font-medium">Event</th>
                    <th className="px-4 py-2 font-medium">Time</th>
                    <th className="px-4 py-2 font-medium">Status</th>
                    <th className="px-4 py-2 font-medium">Result</th>
                    <th className="px-4 py-2 font-medium">Error</th>
                  </tr>
                </thead>
                <tbody>
                  {deliveries.map((row) => (
                    <Fragment key={row.id}>
                      <tr
                        onClick={() =>
                          setExpandedId((cur) => (cur === row.id ? null : row.id))
                        }
                        className="cursor-pointer border-b border-zinc-800/60 transition hover:bg-zinc-800/40"
                      >
                        <td className="px-4 py-2 font-mono text-xs text-zinc-300">
                          {row.event_type}
                        </td>
                        <td className="px-4 py-2 text-xs text-zinc-500">
                          {fmtTime(row.delivered_at)}
                        </td>
                        <td className="px-4 py-2 text-xs text-zinc-400">
                          {row.response_status ?? "—"}
                        </td>
                        <td className="px-4 py-2">
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] ${
                              row.success
                                ? "bg-emerald-500/10 text-emerald-400"
                                : "bg-rose-500/10 text-rose-400"
                            }`}
                          >
                            {row.success ? "success" : "failed"}
                          </span>
                        </td>
                        <td className="max-w-48 truncate px-4 py-2 text-xs text-zinc-500">
                          {row.error_message ?? "—"}
                        </td>
                      </tr>
                      {expandedId === row.id ? (
                        <tr className="border-b border-zinc-800/60 bg-zinc-950/60">
                          <td colSpan={5} className="px-4 py-3">
                            <pre className="overflow-x-auto whitespace-pre-wrap break-all font-mono text-[11px] text-zinc-400">
                              {row.payload_json}
                            </pre>
                          </td>
                        </tr>
                      ) : null}
                    </Fragment>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : null}

      {showCreate ? (
        <Modal title="New webhook endpoint" onClose={() => setShowCreate(false)}>
          <form onSubmit={submitCreate} className="space-y-4">
            <div>
              <label htmlFor="wh-new-url" className={labelCls}>
                Payload URL
              </label>
              <input
                id="wh-new-url"
                required
                type="url"
                value={newUrl}
                onChange={(e) => setNewUrl(e.target.value)}
                placeholder="https://hooks.example.com/pulsegrid"
                className={inputCls}
              />
            </div>
            <div>
              <label htmlFor="wh-new-name" className={labelCls}>
                Name (optional)
              </label>
              <input
                id="wh-new-name"
                type="text"
                maxLength={120}
                value={newName}
                onChange={(e) => setNewName(e.target.value)}
                placeholder="Production Slack"
                className={inputCls}
              />
            </div>
            <div>
              <span className={labelCls}>Subscribed events</span>
              <div className="space-y-1.5">
                {WEBHOOK_EVENT_TYPES.map((event) => (
                  <label
                    key={event}
                    className="flex cursor-pointer items-center gap-2 text-sm text-zinc-300"
                  >
                    <input
                      type="checkbox"
                      checked={newEvents.includes(event)}
                      onChange={() => toggleEvent(event)}
                      className="h-3.5 w-3.5 rounded border-zinc-600 bg-zinc-950 accent-emerald-500"
                    />
                    <span className="font-mono text-xs">{event}</span>
                  </label>
                ))}
              </div>
              <p className="mt-2 text-xs text-zinc-600">
                Leave everything checked to receive all events, including ones
                added in future releases.
              </p>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowCreate(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={creating}
                className={primaryBtnCls}
              >
                {creating ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Create endpoint
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}
