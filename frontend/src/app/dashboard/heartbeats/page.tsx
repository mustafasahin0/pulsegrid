"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Check, Copy, HeartPulse, Loader2, Plus, Trash2 } from "lucide-react";

import { StatusBadge } from "@/components/badges";
import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { useOrgEvents, type OrgEvent } from "@/hooks/useOrgEvents";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { API_BASE, api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type { Heartbeat } from "@/lib/types";

function fmtDateTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** Human-friendly "5m ago" style label for the last check-in. */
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

/** Absolute ping URL for the curl snippet (works behind nginx proxy). */
function pingUrl(token: string): string {
  const base = API_BASE.startsWith("http")
    ? API_BASE.replace(/\/$/, "")
    : `${window.location.origin}${API_BASE}`;
  return `${base}/ping/${token}`;
}

function fmtInterval(seconds: number): string {
  if (seconds % 86_400 === 0) return `${seconds / 86_400}d`;
  if (seconds % 3600 === 0) return `${seconds / 3600}h`;
  if (seconds % 60 === 0) return `${seconds / 60}m`;
  return `${seconds}s`;
}

export default function HeartbeatsPage() {
  const [heartbeats, setHeartbeats] = useState<Heartbeat[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  // R0: manual create/delete hide behind the effective ai_first_ui
  // flag (mirrors action-items / saved-searches); a failed settings
  // fetch fails open and keeps the legacy forms.
  const [deprecated, setDeprecated] = useState(false);

  const [showCreate, setShowCreate] = useState(false);
  const [form, setForm] = useState({
    name: "",
    expected_interval_seconds: "3600",
    grace_seconds: "60",
  });

  const [copiedId, setCopiedId] = useState<number | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setHeartbeats(await api.listHeartbeats());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
    let stale = false;
    api
      .getAiSettings()
      .then((settings) => {
        if (!stale) setDeprecated(isAiFirstUiEnabled(settings));
      })
      .catch(() => {
        // Settings fetch failure fails open: keep the legacy forms.
        if (!stale) setDeprecated(false);
      });
    return () => {
      stale = true;
    };
  }, [load]);

  // Live badges: the worker flips a heartbeat to "down" when it misses its
  // window; a ping flips it back to "up". Patch state in place on those events.
  const handleEvent = useCallback((event: OrgEvent) => {
    if (event.event === "heartbeat.down" || event.event === "heartbeat.up") {
      const { id } = event.heartbeat;
      setHeartbeats((prev) =>
        prev.map((h) =>
          h.id === id
            ? {
                ...h,
                status: event.event === "heartbeat.down" ? "down" : "up",
              }
            : h
        )
      );
    }
  }, []);

  useOrgEvents({ onEvent: handleEvent });

  async function createHeartbeat(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.createHeartbeat({
        name: form.name.trim(),
        expected_interval_seconds: Number(form.expected_interval_seconds),
        grace_seconds: Number(form.grace_seconds),
      });
      setShowCreate(false);
      setForm({ name: "", expected_interval_seconds: "3600", grace_seconds: "60" });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteHeartbeat(hb: Heartbeat) {
    if (!window.confirm(`Delete heartbeat "${hb.name}"? Its ping token stops working immediately.`))
      return;
    try {
      await api.deleteHeartbeat(hb.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function copyPing(hb: Heartbeat) {
    try {
      await navigator.clipboard.writeText(`curl -fsS ${pingUrl(hb.token)}`);
      setCopiedId(hb.id);
      window.setTimeout(() => setCopiedId((cur) => (cur === hb.id ? null : cur)), 2000);
    } catch {
      // Clipboard API unavailable (e.g. non-HTTPS) — fall back to selection.
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Heartbeats</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Cron jobs and scheduled tasks ping a URL on success — a missed
            check-in opens an incident automatically.
          </p>
        </div>
        {!deprecated ? (
          <button onClick={() => setShowCreate(true)} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New heartbeat
          </button>
        ) : null}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Manual heartbeat writes are deprecated.</p>
          <p className="mt-2 text-amber-100/80">
            Heartbeats are now created, edited, and retired through the
            copilot — ask it in natural language instead of using the
            form. The heartbeat list, ping URLs, and check-in history
            are unchanged, and API-key clients (Terraform) keep full
            write access — no heartbeats are deleted by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard"
              className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Ask the copilot
            </Link>
          </p>
        </div>
      ) : null}

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading && heartbeats.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading heartbeats…
        </div>
      ) : heartbeats.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <HeartPulse className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No heartbeats yet.</p>
          <p className="mt-1 text-xs text-zinc-500">
            Create one, then have your cron job curl the ping URL on success.
          </p>
        </div>
      ) : (
        <ul className="space-y-2">
          {heartbeats.map((hb) => (
            <li
              key={hb.id}
              className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
            >
              <div className="flex items-center gap-4">
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {hb.name}
                    </p>
                    <StatusBadge status={hb.is_active ? hb.status : null} />
                    {hb.is_active ? null : (
                      <span className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-zinc-500">
                        Paused
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs text-zinc-500">
                    Every {fmtInterval(hb.expected_interval_seconds)}
                    {hb.grace_seconds > 0
                      ? ` + ${fmtInterval(hb.grace_seconds)} grace`
                      : ""}
                    {hb.last_ping_at
                      ? ` · Last check-in ${fmtDateTime(hb.last_ping_at)} (${fmtRelative(hb.last_ping_at)})`
                      : " · Never checked in"}
                  </p>
                </div>
                <button
                  onClick={() => void copyPing(hb)}
                  className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1.5 text-xs font-medium text-zinc-300 transition hover:border-emerald-500/50 hover:text-emerald-400"
                  title="Copy curl ping snippet"
                >
                  {copiedId === hb.id ? (
                    <>
                      <Check className="h-3.5 w-3.5" /> Copied
                    </>
                  ) : (
                    <>
                      <Copy className="h-3.5 w-3.5" /> Copy curl
                    </>
                  )}
                </button>
                {!deprecated ? (
                  <button
                    onClick={() => void deleteHeartbeat(hb)}
                    className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                    title="Delete heartbeat"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                ) : null}
              </div>
              <p className="mt-2.5 truncate rounded-lg bg-zinc-950 px-3 py-2 font-mono text-[11px] text-zinc-500">
                curl -fsS {pingUrl(hb.token)}
              </p>
            </li>
          ))}
        </ul>
      )}

      {/* Create modal */}
      {showCreate && !deprecated ? (
        <Modal title="New Heartbeat" onClose={() => setShowCreate(false)}>
          <form onSubmit={createHeartbeat} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="hb-name">
                Name
              </label>
              <input
                id="hb-name"
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="Nightly backup job"
                className={inputCls}
              />
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="hb-interval">
                  Expected interval (seconds)
                </label>
                <input
                  id="hb-interval"
                  required
                  type="number"
                  min={30}
                  max={31536000}
                  value={form.expected_interval_seconds}
                  onChange={(e) =>
                    setForm({ ...form, expected_interval_seconds: e.target.value })
                  }
                  className={inputCls}
                />
                <p className="mt-1 text-[11px] text-zinc-600">
                  How often your job pings (3600 = hourly, 86400 = daily).
                </p>
              </div>
              <div>
                <label className={labelCls} htmlFor="hb-grace">
                  Grace period (seconds)
                </label>
                <input
                  id="hb-grace"
                  required
                  type="number"
                  min={0}
                  max={86400}
                  value={form.grace_seconds}
                  onChange={(e) =>
                    setForm({ ...form, grace_seconds: e.target.value })
                  }
                  className={inputCls}
                />
                <p className="mt-1 text-[11px] text-zinc-600">
                  Extra buffer after the interval before it counts as missed.
                </p>
              </div>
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
                Create heartbeat
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}