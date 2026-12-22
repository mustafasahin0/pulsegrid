"use client";

import { useCallback, useEffect, useState } from "react";
import {
  AlertTriangle,
  Check,
  Copy,
  Loader2,
  Pencil,
  Plus,
  Server,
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
import { parseIso } from "@/lib/time";
import type {
  MeResponse,
  ProbeAgent,
  ProbeAgentCreated,
  ProbeAgentRotateResponse,
  ProbeAgentSignedCreated,
} from "@/lib/types";

function fmtDateTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Human-friendly "5m ago" style label for the last heartbeat. */
function fmtRelative(iso: string): string {
  const diffMs = Date.now() - parseIso(iso).getTime();
  const diffSec = Math.round(diffMs / 1000);
  if (diffSec < 60) return "just now";
  const diffMin = Math.round(diffSec / 60);
  if (diffMin < 60) return `${diffMin}m ago`;
  const diffHr = Math.round(diffMin / 60);
  if (diffHr < 24) return `${diffHr}h ago`;
  return `${Math.round(diffHr / 24)}d ago`;
}

export default function AgentsPage() {
  const [agents, setAgents] = useState<ProbeAgent[]>([]);
  const [me, setMe] = useState<MeResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // Create / rename modal. `editing` set => rename mode (no token shown).
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<ProbeAgent | null>(null);
  const [agentName, setAgentName] = useState("");
  // UI defaults to signed; the API default stays legacy for compatibility.
  const [createAuthMode, setCreateAuthMode] = useState<"legacy" | "signed">(
    "signed"
  );

  // Secret shown exactly once, right after creation / rotation.
  const [created, setCreated] = useState<
    ProbeAgentCreated | ProbeAgentSignedCreated | null
  >(null);
  const [copied, setCopied] = useState(false);
  const [rotated, setRotated] = useState<ProbeAgentRotateResponse | null>(null);
  const [rotatedCopied, setRotatedCopied] = useState(false);

  const isWriter = me?.role === "owner" || me?.role === "admin";

  const load = useCallback(async (showSpinner = true) => {
    if (showSpinner) setLoading(true);
    setError(null);
    try {
      const [list, meResp] = await Promise.all([
        api.listProbeAgents(),
        api.me().catch(() => null),
      ]);
      setAgents(list);
      if (meResp) setMe(meResp);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      if (showSpinner) setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Keep the online badge fresh without a manual reload.
  useEffect(() => {
    const timer = window.setInterval(() => void load(false), 30_000);
    return () => window.clearInterval(timer);
  }, [load]);

  function openCreate() {
    setEditing(null);
    setAgentName("");
    setShowForm(true);
  }

  function openRename(agent: ProbeAgent) {
    setEditing(agent);
    setAgentName(agent.name);
    setShowForm(true);
  }

  async function submitForm(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (editing) {
        await api.patchProbeAgent(editing.id, { name: agentName.trim() });
        setShowForm(false);
        await load(false);
      } else {
        const newAgent = await api.createProbeAgent(
          agentName.trim(),
          createAuthMode
        );
        setShowForm(false);
        setCreated(newAgent);
        setCopied(false);
        await load(false);
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function toggleActive(agent: ProbeAgent) {
    setError(null);
    try {
      await api.patchProbeAgent(agent.id, { is_active: !agent.is_active });
      await load(false);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function deleteAgent(agent: ProbeAgent) {
    if (
      !window.confirm(
        `Delete probe agent "${agent.name}"? Its token/credentials stop working immediately.`
      )
    )
      return;
    try {
      await api.deleteProbeAgent(agent.id);
      await load(false);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function rotateSigningKey(agent: ProbeAgent) {
    setError(null);
    try {
      const result = await api.rotateProbeAgentSigningKey(agent.id);
      setRotated(result);
      setRotatedCopied(false);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function copyText(value: string, setDone: (v: boolean) => void) {
    try {
      await navigator.clipboard.writeText(value);
      setDone(true);
      window.setTimeout(() => setDone(false), 2000);
    } catch {
      // Clipboard API unavailable (e.g. non-HTTPS) — the value stays
      // selectable in the modal for manual copy.
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Probe Agents</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Self-hosted runners enrol (signed agents exchange a one-time
            enrollment token for an HMAC signing secret; legacy agents use
            a bearer token), then poll for assigned monitors and post
            results back. Enrol only machines you trust — agents can reach
            the targets they check.
          </p>
        </div>
        {isWriter ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New probe agent
          </button>
        ) : null}
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading && agents.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading probe agents…
        </div>
      ) : agents.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <Server className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No probe agents yet.</p>
          <p className="mt-1 text-xs text-zinc-500">
            Create one to enrol a self-hosted runner with a one-time token.
          </p>
        </div>
      ) : (
        <ul className="space-y-2">
          {agents.map((agent) => (
            <li
              key={agent.id}
              className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
            >
              <div className="flex items-center gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {agent.name}
                    </p>
                    {agent.is_online ? (
                      <span className="rounded-full bg-emerald-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-emerald-400">
                        Online
                      </span>
                    ) : (
                      <span className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-zinc-500">
                        Offline
                      </span>
                    )}
                    {agent.is_active ? null : (
                      <span className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-zinc-500">
                        Disabled
                      </span>
                    )}
                    {agent.auth_mode === "signed" ? (
                      agent.key_id ? (
                        <span className="rounded-full bg-sky-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-sky-400">
                          Signed (hmac-sha256)
                        </span>
                      ) : (
                        <span className="rounded-full border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-amber-400">
                          Pending enrollment
                        </span>
                      )
                    ) : (
                      <span className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-zinc-500">
                        Legacy token
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-zinc-500">
                    {agent.auth_mode === "signed" && agent.key_id
                      ? `key ${agent.key_id}`
                      : `${agent.token_prefix}…`}{" "}
                    ·{" "}
                    {agent.last_seen_at
                      ? `Last seen ${fmtDateTime(agent.last_seen_at)} (${fmtRelative(agent.last_seen_at)})`
                      : "Never seen"}{" "}
                    · {agent.assigned_monitors}{" "}
                    {agent.assigned_monitors === 1
                      ? "assigned monitor"
                      : "assigned monitors"}
                    {agent.auth_mode === "signed" && agent.key_id ? null : agent.enrollment_expires_at ? (
                      <> · enrollment expires {fmtDateTime(agent.enrollment_expires_at)}</>
                    ) : null}
                  </p>
                </div>
                {isWriter ? (
                  <>
                    {agent.auth_mode === "signed" && agent.key_id ? (
                      <button
                        onClick={() => void rotateSigningKey(agent)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-emerald-500/50 hover:text-emerald-400"
                        title="Rotate the HMAC signing secret (old key keeps working during the grace window)"
                      >
                        Rotate signing key
                      </button>
                    ) : null}
                    <button
                      onClick={() => void toggleActive(agent)}
                      className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-emerald-500/50 hover:text-emerald-400"
                      title={agent.is_active ? "Disable agent" : "Enable agent"}
                    >
                      {agent.is_active ? "Disable" : "Enable"}
                    </button>
                    <button
                      onClick={() => openRename(agent)}
                      className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-zinc-600 hover:text-zinc-300"
                      title="Rename agent"
                    >
                      <Pencil className="h-3.5 w-3.5" />
                    </button>
                    <button
                      onClick={() => void deleteAgent(agent)}
                      className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                      title="Delete agent"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </>
                ) : null}
              </div>
            </li>
          ))}
        </ul>
      )}

      {/* Create / rename modal */}
      {showForm ? (
        <Modal
          title={editing ? "Rename Probe Agent" : "New Probe Agent"}
          onClose={() => setShowForm(false)}
        >
          <form onSubmit={submitForm} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="agent-name">
                Agent name
              </label>
              <input
                id="agent-name"
                required
                maxLength={120}
                value={agentName}
                onChange={(e) => setAgentName(e.target.value)}
                placeholder="Office runner"
                className={inputCls}
              />
            </div>
            {editing ? null : (
              <fieldset>
                <legend className={labelCls}>Auth mode</legend>
                <div className="space-y-2">
                  <label className="flex cursor-pointer items-start gap-2 text-sm text-zinc-200">
                    <input
                      type="radio"
                      name="agent-auth-mode"
                      checked={createAuthMode === "signed"}
                      onChange={() => setCreateAuthMode("signed")}
                      className="mt-0.5"
                    />
                    <span>
                      <span className="font-medium">Signed (hmac-sha256)</span>
                      <span className="block text-xs text-zinc-500">
                        You get a one-time enrollment token. The runner
                        exchanges it for a per-agent signing secret and
                        signs every request — no bearer token on the wire.
                      </span>
                    </span>
                  </label>
                  <label className="flex cursor-pointer items-start gap-2 text-sm text-zinc-200">
                    <input
                      type="radio"
                      name="agent-auth-mode"
                      checked={createAuthMode === "legacy"}
                      onChange={() => setCreateAuthMode("legacy")}
                      className="mt-0.5"
                    />
                    <span>
                      <span className="font-medium">Legacy token</span>
                      <span className="block text-xs text-zinc-500">
                        A bearer token shown exactly once; only its
                        SHA-256 hash is stored.
                      </span>
                    </span>
                  </label>
                </div>
                <p className="mt-2 text-xs text-zinc-500">
                  The API default remains legacy; this form defaults to
                  signed.
                </p>
              </fieldset>
            )}
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setShowForm(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button type="submit" disabled={busy} className={primaryBtnCls}>
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {editing ? "Save name" : "Create agent"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}

      {/* Secret shown exactly once after creation */}
      {created ? (
        <Modal
          title={
            "enrollment_token" in created
              ? "Enrollment Token"
              : "Probe Agent Token"
          }
          onClose={() => setCreated(null)}
        >
          <div className="space-y-4">
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4">
              <p className="flex items-center gap-2 text-sm font-medium text-amber-300">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                “{created.name}” created — copy this{" "}
                {"enrollment_token" in created ? "enrollment token" : "token"}{" "}
                now
              </p>
              <p className="mt-1 text-xs text-zinc-400">
                This is the <strong>only time</strong> the full value is
                shown. Once you close this dialog it cannot be recovered —
                you would need to delete the agent and create a new one.
                {"enrollment_token" in created ? (
                  <>
                    {" "}
                    Give it to the runner with{" "}
                    <code className="font-mono">--enroll {created.id} --enrollment-token …</code>{" "}
                    before it expires ({fmtDateTime(created.enrollment_expires_at)});
                    the enrollment returns the signing secret, also shown
                    only once.
                  </>
                ) : null}
              </p>
            </div>
            <div className="flex items-center gap-2">
              <code className="min-w-0 flex-1 truncate rounded-lg bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-200">
                {"enrollment_token" in created
                  ? created.enrollment_token
                  : created.token}
              </code>
              <button
                type="button"
                onClick={() =>
                  void copyText(
                    "enrollment_token" in created
                      ? created.enrollment_token
                      : created.token,
                    setCopied
                  )
                }
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-emerald-500/50 hover:text-emerald-400"
                title="Copy value"
              >
                {copied ? (
                  <>
                    <Check className="h-3.5 w-3.5" /> Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" /> Copy
                  </>
                )}
              </button>
            </div>
            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={() => setCreated(null)}
                className={primaryBtnCls}
              >
                Done — I saved it
              </button>
            </div>
          </div>
        </Modal>
      ) : null}

      {/* New signing secret shown exactly once after rotation */}
      {rotated ? (
        <Modal title="New Signing Secret" onClose={() => setRotated(null)}>
          <div className="space-y-4">
            <div className="rounded-lg border border-amber-500/30 bg-amber-500/10 p-4">
              <p className="flex items-center gap-2 text-sm font-medium text-amber-300">
                <AlertTriangle className="h-4 w-4 shrink-0" />
                Signing key rotated — copy the new secret now
              </p>
              <p className="mt-1 text-xs text-zinc-400">
                The new key (<code className="font-mono">{rotated.key_id}</code>)
                is the <strong>only time</strong> the full secret is shown.
                The previous key keeps working until{" "}
                {fmtDateTime(rotated.previous_key_expires_at)}, then it
                returns 401 — update the runner before then.
              </p>
            </div>
            <div className="flex items-center gap-2">
              <code className="min-w-0 flex-1 truncate rounded-lg bg-zinc-950 px-3 py-2 font-mono text-xs text-zinc-200">
                {rotated.signing_secret}
              </code>
              <button
                type="button"
                onClick={() =>
                  void copyText(rotated.signing_secret, setRotatedCopied)
                }
                className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-emerald-500/50 hover:text-emerald-400"
                title="Copy signing secret"
              >
                {rotatedCopied ? (
                  <>
                    <Check className="h-3.5 w-3.5" /> Copied
                  </>
                ) : (
                  <>
                    <Copy className="h-3.5 w-3.5" /> Copy secret
                  </>
                )}
              </button>
            </div>
            <div className="flex justify-end pt-1">
              <button
                type="button"
                onClick={() => setRotated(null)}
                className={primaryBtnCls}
              >
                Done — I saved the secret
              </button>
            </div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}
