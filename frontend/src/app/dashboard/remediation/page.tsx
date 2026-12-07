"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader2, Plus, Trash2, Wrench, Zap } from "lucide-react";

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
  Monitor,
  RemediationAction,
  RemediationRun,
  RemediationTestResult,
} from "@/lib/types";

const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"] as const;

function fmtTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Parse the headers textarea into a string map; throws on invalid input. */
function parseHeaders(raw: string): Record<string, string> | null {
  const trimmed = raw.trim();
  if (!trimmed) return null;
  const parsed: unknown = JSON.parse(trimmed);
  if (typeof parsed !== "object" || parsed === null || Array.isArray(parsed)) {
    throw new Error("Headers must be a JSON object");
  }
  const out: Record<string, string> = {};
  for (const [key, value] of Object.entries(parsed as Record<string, unknown>)) {
    if (typeof value !== "string") {
      throw new Error(`Header "${key}" must have a string value`);
    }
    out[key] = value;
  }
  return out;
}

function statusBadgeCls(status: RemediationRun["status"]): string {
  if (status === "success") return "bg-emerald-500/10 text-emerald-400";
  if (status === "failed") return "bg-rose-500/10 text-rose-400";
  return "bg-amber-500/10 text-amber-400";
}

export default function RemediationPage() {
  const [actions, setActions] = useState<RemediationAction[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Create/edit modal (editing === null => create)
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<RemediationAction | null>(null);
  const [fName, setFName] = useState("");
  const [fMonitorId, setFMonitorId] = useState("");
  const [fMethod, setFMethod] = useState<string>("POST");
  const [fUrl, setFUrl] = useState("");
  const [fHeaders, setFHeaders] = useState("");
  const [fBody, setFBody] = useState("");
  const [fCooldown, setFCooldown] = useState("0");
  const [fEnabled, setFEnabled] = useState(true);
  const [saving, setSaving] = useState(false);

  // Per-action test fire
  const [testingId, setTestingId] = useState<number | null>(null);
  const [testResults, setTestResults] = useState<
    Record<number, RemediationTestResult>
  >({});

  // Run log (selected action)
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [runs, setRuns] = useState<RemediationRun[]>([]);
  const [runsLoading, setRunsLoading] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [actionRows, monitorRows] = await Promise.all([
        api.listRemediationActions(),
        api.listMonitors(),
      ]);
      setActions(actionRows);
      setMonitors(monitorRows);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Load the run log whenever the selection changes.
  useEffect(() => {
    if (selectedId === null) {
      setRuns([]);
      return;
    }
    let cancelled = false;
    setRunsLoading(true);
    api
      .listRemediationRuns(selectedId)
      .then((rows) => {
        if (!cancelled) setRuns(rows);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setRunsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [selectedId]);

  function openCreate() {
    setEditing(null);
    setFName("");
    setFMonitorId("");
    setFMethod("POST");
    setFUrl("");
    setFHeaders("");
    setFBody("");
    setFCooldown("0");
    setFEnabled(true);
    setShowForm(true);
  }

  function openEdit(action: RemediationAction) {
    setEditing(action);
    setFName(action.name);
    setFMonitorId(action.monitor_id === null ? "" : String(action.monitor_id));
    setFMethod(action.method);
    setFUrl(action.url);
    setFHeaders(
      Object.keys(action.headers).length > 0
        ? JSON.stringify(action.headers, null, 2)
        : ""
    );
    setFBody(action.body_template ?? "");
    setFCooldown(String(action.cooldown_seconds));
    setFEnabled(action.enabled);
    setShowForm(true);
  }

  async function submitForm(e: React.FormEvent) {
    e.preventDefault();
    setSaving(true);
    setError(null);
    try {
      const payload = {
        name: fName.trim(),
        monitor_id: fMonitorId === "" ? null : Number(fMonitorId),
        method: fMethod,
        url: fUrl.trim(),
        headers: parseHeaders(fHeaders),
        body_template: fBody.trim() || null,
        cooldown_seconds: Number(fCooldown || 0),
        enabled: fEnabled,
      };
      if (editing) {
        await api.patchRemediationAction(editing.id, payload);
        setNotice("Action updated.");
      } else {
        await api.createRemediationAction(payload);
        setNotice(
          "Action created — it fires automatically when a matching incident opens."
        );
      }
      setShowForm(false);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function toggleEnabled(action: RemediationAction) {
    setError(null);
    try {
      await api.patchRemediationAction(action.id, { enabled: !action.enabled });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function testFire(action: RemediationAction) {
    setTestingId(action.id);
    setError(null);
    try {
      const result = await api.testRemediationAction(action.id);
      setTestResults((prev) => ({ ...prev, [action.id]: result }));
      if (selectedId === action.id) {
        setRuns(await api.listRemediationRuns(action.id));
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setTestingId(null);
    }
  }

  async function remove(action: RemediationAction) {
    if (
      !window.confirm(
        `Delete remediation action "${action.name}"? Its run log is removed too.`
      )
    ) {
      return;
    }
    setError(null);
    try {
      await api.deleteRemediationAction(action.id);
      if (selectedId === action.id) setSelectedId(null);
      setNotice("Action deleted.");
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  const selected = actions.find((a) => a.id === selectedId) ?? null;

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Remediation</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Webhook actions fired automatically when incidents open — org-wide
            or scoped to a single monitor, with cooldowns, body templates
            (
            <code className="text-zinc-400">{"{{monitor.name}}"}</code>,{" "}
            <code className="text-zinc-400">{"{{incident.id}}"}</code>) and a
            full run log.
          </p>
        </div>
        <button onClick={openCreate} className={primaryBtnCls}>
          <Plus className="h-4 w-4" />
          New action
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

      {loading && actions.length === 0 ? (
        <p className="text-sm text-zinc-500">Loading actions…</p>
      ) : actions.length === 0 ? (
        <div className="rounded-xl border border-dashed border-zinc-800 px-6 py-10 text-center">
          <Wrench className="mx-auto h-8 w-8 text-zinc-600" />
          <p className="mt-3 text-sm text-zinc-400">No remediation actions yet.</p>
          <p className="mt-1 text-xs text-zinc-600">
            Create one to fire a webhook automatically whenever an incident
            opens.
          </p>
        </div>
      ) : (
        <ul className="space-y-3">
          {actions.map((action) => {
            const result = testResults[action.id];
            return (
              <li
                key={action.id}
                className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-4"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="text-sm font-semibold text-zinc-100">
                        {action.name}
                      </span>
                      {!action.enabled ? (
                        <span className="rounded-full border border-zinc-700 px-2 py-0.5 text-[11px] text-zinc-500">
                          Disabled
                        </span>
                      ) : null}
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[11px] ${
                          action.monitor_id === null
                            ? "border-zinc-700 text-zinc-400"
                            : "border-sky-500/30 bg-sky-500/10 text-sky-400"
                        }`}
                      >
                        {action.monitor_id === null
                          ? "Org-wide"
                          : `Monitor: ${action.monitor_name ?? `#${action.monitor_id}`}`}
                      </span>
                      {action.cooldown_seconds > 0 ? (
                        <span className="rounded-full border border-zinc-700 px-2 py-0.5 text-[11px] text-zinc-500">
                          cooldown {action.cooldown_seconds}s
                        </span>
                      ) : null}
                    </div>
                    <p className="mt-1 truncate font-mono text-xs text-zinc-500">
                      {action.method} {action.url}
                    </p>
                    <p className="mt-1 text-[11px] text-zinc-600">
                      Trigger: {action.trigger} · created {fmtTime(action.created_at)}
                    </p>
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      onClick={() => void testFire(action)}
                      disabled={testingId === action.id}
                      className={secondaryBtnCls}
                      title="Fire once now (bypasses cooldown, logged as a run)"
                    >
                      {testingId === action.id ? (
                        <Loader2 className="h-3.5 w-3.5 animate-spin" />
                      ) : (
                        <Zap className="h-3.5 w-3.5" />
                      )}
                      Test
                    </button>
                    <button
                      onClick={() =>
                        setSelectedId((cur) => (cur === action.id ? null : action.id))
                      }
                      className={secondaryBtnCls}
                    >
                      Runs
                    </button>
                    <button onClick={() => openEdit(action)} className={secondaryBtnCls}>
                      Edit
                    </button>
                    <button
                      onClick={() => void toggleEnabled(action)}
                      className={secondaryBtnCls}
                    >
                      {action.enabled ? "Disable" : "Enable"}
                    </button>
                    <button
                      onClick={() => void remove(action)}
                      className="rounded-lg border border-zinc-700 bg-zinc-900 p-2 text-zinc-400 transition hover:border-rose-500/50 hover:text-rose-400"
                      title="Delete action"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
                {result ? (
                  <p
                    className={`mt-2 text-xs ${
                      result.success ? "text-emerald-400" : "text-rose-400"
                    }`}
                  >
                    {result.success
                      ? `Test fired (HTTP ${result.status_code ?? "?"}, ${result.duration_ms} ms).`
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
              Run log — {selected ? selected.name : `#${selectedId}`}
            </h2>
            <button
              onClick={() => setSelectedId(null)}
              className="text-xs text-zinc-500 transition hover:text-zinc-300"
            >
              Hide
            </button>
          </div>
          {runsLoading ? (
            <p className="px-4 py-6 text-sm text-zinc-500">Loading runs…</p>
          ) : runs.length === 0 ? (
            <p className="px-4 py-6 text-sm text-zinc-500">
              No runs yet — fires appear here when incidents open (or use Test).
            </p>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-left text-sm">
                <thead>
                  <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wider text-zinc-500">
                    <th className="px-4 py-2 font-medium">Time</th>
                    <th className="px-4 py-2 font-medium">Incident</th>
                    <th className="px-4 py-2 font-medium">Status</th>
                    <th className="px-4 py-2 font-medium">Code</th>
                    <th className="px-4 py-2 font-medium">Duration</th>
                    <th className="px-4 py-2 font-medium">Error</th>
                  </tr>
                </thead>
                <tbody>
                  {runs.map((row) => (
                    <tr
                      key={row.id}
                      className="border-b border-zinc-800/60 transition hover:bg-zinc-800/40"
                    >
                      <td className="px-4 py-2 text-xs text-zinc-500">
                        {fmtTime(row.created_at)}
                      </td>
                      <td className="px-4 py-2 font-mono text-xs text-zinc-300">
                        {row.incident_id === null ? "—" : `#${row.incident_id}`}
                      </td>
                      <td className="px-4 py-2">
                        <span
                          className={`rounded-full px-2 py-0.5 text-[11px] ${statusBadgeCls(row.status)}`}
                        >
                          {row.status}
                        </span>
                      </td>
                      <td className="px-4 py-2 text-xs text-zinc-400">
                        {row.response_code ?? "—"}
                      </td>
                      <td className="px-4 py-2 text-xs text-zinc-400">
                        {row.duration_ms === null ? "—" : `${row.duration_ms} ms`}
                      </td>
                      <td className="max-w-64 truncate px-4 py-2 text-xs text-zinc-500">
                        {row.error ?? "—"}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      ) : null}

      {showForm ? (
        <Modal
          title={editing ? "Edit remediation action" : "New remediation action"}
          onClose={() => setShowForm(false)}
          wide
        >
          <form onSubmit={submitForm} className="space-y-4">
            <div>
              <label htmlFor="rem-name" className={labelCls}>
                Name
              </label>
              <input
                id="rem-name"
                required
                type="text"
                maxLength={120}
                value={fName}
                onChange={(e) => setFName(e.target.value)}
                placeholder="Restart web tier"
                className={inputCls}
              />
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="rem-monitor" className={labelCls}>
                  Scope
                </label>
                <select
                  id="rem-monitor"
                  value={fMonitorId}
                  onChange={(e) => setFMonitorId(e.target.value)}
                  className={inputCls}
                >
                  <option value="">Org-wide (all monitors)</option>
                  {monitors.map((monitor) => (
                    <option key={monitor.id} value={monitor.id}>
                      {monitor.name}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor="rem-method" className={labelCls}>
                  Method
                </label>
                <select
                  id="rem-method"
                  value={fMethod}
                  onChange={(e) => setFMethod(e.target.value)}
                  className={inputCls}
                >
                  {METHODS.map((method) => (
                    <option key={method} value={method}>
                      {method}
                    </option>
                  ))}
                </select>
              </div>
            </div>
            <div>
              <label htmlFor="rem-url" className={labelCls}>
                URL
              </label>
              <input
                id="rem-url"
                required
                type="url"
                value={fUrl}
                onChange={(e) => setFUrl(e.target.value)}
                placeholder="https://ops.example.com/restart"
                className={inputCls}
              />
            </div>
            <div>
              <label htmlFor="rem-headers" className={labelCls}>
                Headers (JSON, optional)
              </label>
              <textarea
                id="rem-headers"
                rows={3}
                value={fHeaders}
                onChange={(e) => setFHeaders(e.target.value)}
                placeholder='{"X-Api-Token": "…"}'
                className={`${inputCls} font-mono text-xs`}
              />
            </div>
            <div>
              <label htmlFor="rem-body" className={labelCls}>
                Body template (optional)
              </label>
              <textarea
                id="rem-body"
                rows={4}
                value={fBody}
                onChange={(e) => setFBody(e.target.value)}
                placeholder='{"monitor": "{{monitor.name}}", "incident": {{incident.id}}}'
                className={`${inputCls} font-mono text-xs`}
              />
              <p className="mt-1 text-xs text-zinc-600">
                Placeholders <code>{`{{monitor.name}}`}</code> and{" "}
                <code>{`{{incident.id}}`}</code> are rendered at fire time.
                Leave empty to send without a body.
              </p>
            </div>
            <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="rem-cooldown" className={labelCls}>
                  Cooldown (seconds)
                </label>
                <input
                  id="rem-cooldown"
                  type="number"
                  min={0}
                  max={604800}
                  value={fCooldown}
                  onChange={(e) => setFCooldown(e.target.value)}
                  className={inputCls}
                />
                <p className="mt-1 text-xs text-zinc-600">
                  0 fires every time; otherwise blocked fires are logged as
                  skipped runs.
                </p>
              </div>
              <label className="flex cursor-pointer items-center gap-2 pt-6 text-sm text-zinc-300">
                <input
                  type="checkbox"
                  checked={fEnabled}
                  onChange={(e) => setFEnabled(e.target.checked)}
                  className="h-3.5 w-3.5 rounded border-zinc-600 bg-zinc-950 accent-emerald-500"
                />
                Enabled
              </label>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowForm(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={saving}
                className={primaryBtnCls}
              >
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {editing ? "Save changes" : "Create action"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}