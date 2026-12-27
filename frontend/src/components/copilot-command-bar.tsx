"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Sparkles } from "lucide-react";
import { api, errorMessage } from "@/lib/api";
import type {
  CopilotCommand,
  CopilotConfirmResponse,
  CopilotMonitorDraft,
} from "@/lib/types";
import {
  inputCls,
  labelCls,
  Modal,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";

const METHODS = ["GET", "POST", "PUT", "PATCH", "DELETE", "HEAD"];
const MONITOR_TYPES = ["http", "tcp", "dns", "grpc", "udp", "browser"];

function asMonitorDraft(draft: CopilotCommand["draft"]): CopilotMonitorDraft {
  return draft as CopilotMonitorDraft;
}

/**
 * Natural-language command bar. Submitting creates a *draft only*;
 * the user reviews (and edits) it in a modal, then confirms or
 * discards. Nothing is stored in localStorage; stale errors clear on
 * retry. `onConfirmed` lets the host page refresh after a successful
 * confirm (e.g. reload the monitor list).
 */
export function CopilotCommandBar({
  onConfirmed,
}: {
  onConfirmed?: (result: CopilotConfirmResponse) => void;
}) {
  const router = useRouter();
  const [prompt, setPrompt] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [draft, setDraft] = useState<CopilotCommand | null>(null);
  const [edited, setEdited] = useState<CopilotMonitorDraft | null>(null);
  const [searchQuery, setSearchQuery] = useState("");
  const [confirmBusy, setConfirmBusy] = useState(false);
  const [confirmError, setConfirmError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prompt.trim() || busy) return;
    setBusy(true);
    setError(null);
    setSuccess(null);
    try {
      const command = await api.createCopilotCommand(prompt.trim());
      setDraft(command);
      setEdited(
        command.kind === "monitor" ? { ...asMonitorDraft(command.draft) } : null
      );
      setSearchQuery(
        command.kind === "search"
          ? ((command.draft as { query?: string }).query ?? "")
          : ""
      );
      setConfirmError(null);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const confirm = async () => {
    if (!draft || confirmBusy) return;
    setConfirmBusy(true);
    setConfirmError(null);
    try {
      const payload =
        draft.kind === "monitor"
          ? edited ?? undefined
          : draft.kind === "search"
            ? { query: searchQuery.trim() }
            : undefined;
      const result = await api.confirmCopilotCommand(draft.id, payload);
      setDraft(null);
      setEdited(null);
      setSuccess(
        result.kind === "monitor"
          ? `Monitor "${result.monitor?.name ?? ""}" created.`
          : result.kind === "search"
            ? `Search for "${result.query ?? ""}" ready.`
            : `Navigating to ${result.route ?? ""}…`
      );
      onConfirmed?.(result);
      if (result.kind === "navigate" && result.route) {
        router.push(result.route);
      }
    } catch (err) {
      setConfirmError(errorMessage(err));
    } finally {
      setConfirmBusy(false);
    }
  };

  const discard = async () => {
    if (!draft || confirmBusy) return;
    setConfirmBusy(true);
    setConfirmError(null);
    try {
      await api.discardCopilotCommand(draft.id);
      setDraft(null);
      setEdited(null);
      setSuccess("Draft discarded.");
    } catch (err) {
      setConfirmError(errorMessage(err));
    } finally {
      setConfirmBusy(false);
    }
  };

  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-4">
      <form onSubmit={submit} className="flex flex-col gap-2">
        <label htmlFor="copilot-prompt" className={labelCls}>
          <span className="inline-flex items-center gap-1.5">
            <Sparkles className="h-3.5 w-3.5" aria-hidden />
            AI Copilot — describe what you want to do
          </span>
        </label>
        <div className="flex gap-2">
          <input
            id="copilot-prompt"
            type="text"
            value={prompt}
            maxLength={1000}
            onChange={(e) => {
              setPrompt(e.target.value);
              if (error) setError(null);
            }}
            placeholder="e.g. Watch https://status.example.com every 60 seconds"
            className={inputCls}
            disabled={busy}
          />
          <button type="submit" className={primaryBtnCls} disabled={busy || !prompt.trim()}>
            {busy ? "Drafting…" : "Draft"}
          </button>
        </div>
        <p className="text-xs text-zinc-500">
          Creates a reviewable draft only — nothing runs until you confirm.
        </p>
      </form>
      {error && (
        <p role="alert" className="mt-2 text-sm text-red-400">
          {error}
        </p>
      )}
      {success && (
        <p role="status" className="mt-2 text-sm text-emerald-400">
          {success}
        </p>
      )}

      {draft && (
        <Modal
          title="Review copilot draft"
          onClose={() => {
            setDraft(null);
            setEdited(null);
          }}
          wide
        >
          <div className="flex flex-col gap-3 px-5 py-4">
            {draft.fallback && (
              <div role="alert" className="rounded-lg border border-amber-800 bg-amber-950/40 px-3 py-2 text-sm text-amber-200">
                {draft.hint ??
                  "AI assistant unavailable — this draft was built heuristically. Review before confirming."}
              </div>
            )}
            <p className="text-sm text-zinc-400">
              Prompt: <span className="text-zinc-200">{draft.prompt}</span>
            </p>
            {draft.kind === "monitor" && edited && (
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <label className="flex flex-col gap-1">
                  <span className={labelCls}>Name</span>
                  <input
                    className={inputCls}
                    value={edited.name ?? ""}
                    maxLength={120}
                    onChange={(e) => setEdited({ ...edited, name: e.target.value })}
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className={labelCls}>URL</span>
                  <input
                    className={inputCls}
                    value={edited.url ?? ""}
                    maxLength={2048}
                    onChange={(e) => setEdited({ ...edited, url: e.target.value })}
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className={labelCls}>Method</span>
                  <select
                    className={inputCls}
                    value={edited.method ?? "GET"}
                    onChange={(e) => setEdited({ ...edited, method: e.target.value })}
                  >
                    {METHODS.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  <span className={labelCls}>Monitor type</span>
                  <select
                    className={inputCls}
                    value={edited.monitor_type ?? "http"}
                    onChange={(e) =>
                      setEdited({ ...edited, monitor_type: e.target.value })
                    }
                  >
                    {MONITOR_TYPES.map((t) => (
                      <option key={t} value={t}>
                        {t}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex flex-col gap-1">
                  <span className={labelCls}>Interval (seconds)</span>
                  <input
                    type="number"
                    className={inputCls}
                    value={edited.interval_seconds ?? 60}
                    min={30}
                    max={86400}
                    onChange={(e) =>
                      setEdited({
                        ...edited,
                        interval_seconds: Number(e.target.value),
                      })
                    }
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className={labelCls}>Timeout (ms)</span>
                  <input
                    type="number"
                    className={inputCls}
                    value={edited.timeout_ms ?? 10000}
                    min={100}
                    max={60000}
                    onChange={(e) =>
                      setEdited({ ...edited, timeout_ms: Number(e.target.value) })
                    }
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className={labelCls}>Expected status</span>
                  <input
                    type="number"
                    className={inputCls}
                    value={edited.expected_status ?? 200}
                    min={100}
                    max={599}
                    onChange={(e) =>
                      setEdited({
                        ...edited,
                        expected_status: Number(e.target.value),
                      })
                    }
                  />
                </label>
                <label className="flex flex-col gap-1">
                  <span className={labelCls}>Failure threshold</span>
                  <input
                    type="number"
                    className={inputCls}
                    value={edited.failure_threshold ?? 1}
                    min={1}
                    max={100}
                    onChange={(e) =>
                      setEdited({
                        ...edited,
                        failure_threshold: Number(e.target.value),
                      })
                    }
                  />
                </label>
              </div>
            )}
            {draft.kind === "search" && (
              <label className="flex flex-col gap-1">
                <span className={labelCls}>Search query</span>
                <input
                  className={inputCls}
                  value={searchQuery}
                  maxLength={200}
                  onChange={(e) => setSearchQuery(e.target.value)}
                />
              </label>
            )}
            {draft.kind === "navigate" && (
              <p className="text-sm text-zinc-300">
                Navigate to: <span className="font-mono">{(draft.draft as { route?: string }).route}</span>
              </p>
            )}
            {confirmError && (
              <p role="alert" className="text-sm text-red-400">
                {confirmError}
              </p>
            )}
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                className={secondaryBtnCls}
                onClick={discard}
                disabled={confirmBusy}
              >
                Discard
              </button>
              <button
                type="button"
                className={primaryBtnCls}
                onClick={confirm}
                disabled={confirmBusy}
              >
                {confirmBusy ? "Confirming…" : "Confirm"}
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}
