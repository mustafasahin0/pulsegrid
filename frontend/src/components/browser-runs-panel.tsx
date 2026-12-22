"use client";

import { useCallback, useEffect, useState } from "react";
import { ChevronDown, ChevronRight, ImageOff, Loader2, RefreshCw, X } from "lucide-react";

import { StatusBadge } from "@/components/badges";
import { secondaryBtnCls } from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import type { BrowserRun } from "@/lib/types";

function fmtDateTime(iso: string): string {
  return new Date(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/** V18: recorded browser runs for a monitor, with per-step detail and
 *  failure screenshots fetched as authenticated blob URLs (revoked on
 *  close/unmount). Mounted only while its tab is open, so the fetch is lazy. */
export function BrowserRunsPanel({ monitorId }: { monitorId: number }) {
  const [runs, setRuns] = useState<BrowserRun[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expandedRunId, setExpandedRunId] = useState<number | null>(null);
  const [screenshotUrl, setScreenshotUrl] = useState<string | null>(null);
  const [screenshotRunId, setScreenshotRunId] = useState<number | null>(null);
  const [screenshotLoading, setScreenshotLoading] = useState(false);
  const [screenshotError, setScreenshotError] = useState<string | null>(null);

  const load = useCallback(() => {
    setError(null);
    api
      .listBrowserRuns(monitorId, 50)
      .then((rows) => setRuns(rows))
      .catch((err) => setError(errorMessage(err)));
  }, [monitorId]);

  useEffect(() => {
    load();
  }, [load]);

  useEffect(
    () => () => {
      if (screenshotUrl) URL.revokeObjectURL(screenshotUrl);
    },
    [screenshotUrl],
  );

  async function toggleScreenshot(run: BrowserRun) {
    if (screenshotRunId === run.id && screenshotUrl) {
      URL.revokeObjectURL(screenshotUrl);
      setScreenshotUrl(null);
      setScreenshotRunId(null);
      return;
    }
    if (screenshotUrl) URL.revokeObjectURL(screenshotUrl);
    setScreenshotUrl(null);
    setScreenshotRunId(run.id);
    setScreenshotError(null);
    setScreenshotLoading(true);
    try {
      setScreenshotUrl(await api.fetchBrowserScreenshot(monitorId, run.id));
    } catch (err) {
      setScreenshotError(errorMessage(err));
      setScreenshotRunId(null);
    } finally {
      setScreenshotLoading(false);
    }
  }

  if (error) {
    return (
      <div className="space-y-3">
        <p className="text-sm text-rose-400">{error}</p>
        <button type="button" onClick={load} className={secondaryBtnCls}>
          <RefreshCw className="h-4 w-4" /> Retry
        </button>
      </div>
    );
  }
  if (runs === null) {
    return (
      <div className="flex items-center gap-2 text-sm text-zinc-500">
        <Loader2 className="h-4 w-4 animate-spin" /> Loading browser runs…
      </div>
    );
  }
  if (runs.length === 0) {
    return (
      <p className="text-sm text-zinc-500">
        No browser runs yet — use “Check now” to run one.
      </p>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex justify-end">
        <button type="button" onClick={load} className={secondaryBtnCls}>
          <RefreshCw className="h-4 w-4" /> Refresh
        </button>
      </div>
      <div className="overflow-x-auto rounded-lg border border-zinc-800">
        <table className="w-full text-left text-xs">
          <thead className="bg-zinc-900 text-zinc-500">
            <tr>
              <th className="px-3 py-2 font-medium">Status</th>
              <th className="px-3 py-2 font-medium">Duration</th>
              <th className="px-3 py-2 font-medium">Steps</th>
              <th className="px-3 py-2 font-medium">Ran at</th>
              <th className="px-3 py-2 font-medium">Error</th>
              <th className="px-3 py-2 font-medium">Screenshot</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-800/70">
            {runs.map((run) => (
              <tr key={run.id} className="text-zinc-300">
                <td className="px-3 py-2">
                  <button
                    type="button"
                    onClick={() =>
                      setExpandedRunId(expandedRunId === run.id ? null : run.id)
                    }
                    className="inline-flex items-center gap-1.5"
                    aria-expanded={expandedRunId === run.id}
                  >
                    {expandedRunId === run.id ? (
                      <ChevronDown className="h-3.5 w-3.5 text-zinc-500" />
                    ) : (
                      <ChevronRight className="h-3.5 w-3.5 text-zinc-500" />
                    )}
                    <StatusBadge status={run.status} />
                  </button>
                </td>
                <td className="px-3 py-2 tabular-nums">{run.total_duration_ms} ms</td>
                <td className="px-3 py-2 tabular-nums">
                  {run.step_results.filter((s) => s.status === "pass").length}/
                  {run.step_results.length} pass
                </td>
                <td className="px-3 py-2 text-zinc-400">{fmtDateTime(run.ran_at)}</td>
                <td className="max-w-[240px] truncate px-3 py-2 text-rose-400/80">
                  {run.error_message ?? ""}
                </td>
                <td className="px-3 py-2">
                  {run.screenshot_available ? (
                    <button
                      type="button"
                      onClick={() => toggleScreenshot(run)}
                      className="text-zinc-300 underline decoration-zinc-600 underline-offset-2 hover:text-zinc-100"
                    >
                      {screenshotRunId === run.id ? "Hide" : "View"}
                    </button>
                  ) : (
                    <span className="text-zinc-600">—</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {expandedRunId !== null && (
        <div className="rounded-lg border border-zinc-800">
          {(runs.find((r) => r.id === expandedRunId)?.step_results ?? []).map(
            (step, index) => (
              <div
                key={`${step.name}-${index}`}
                className="flex flex-wrap items-baseline gap-x-3 border-b border-zinc-800/70 px-3 py-2 text-xs last:border-b-0"
              >
                <span className={step.status === "pass" ? "text-emerald-400" : "text-rose-400"}>
                  {step.status}
                </span>
                <span className="font-medium text-zinc-200">{step.name}</span>
                <span className="text-zinc-500">{step.action}</span>
                <span className="tabular-nums text-zinc-400">{step.duration_ms} ms</span>
                {step.error ? (
                  <span className="text-rose-400/80">{step.error}</span>
                ) : null}
              </div>
            ),
          )}
          {runs.find((r) => r.id === expandedRunId)?.step_results.length === 0 ? (
            <p className="px-3 py-3 text-xs text-zinc-600">No step results recorded.</p>
          ) : null}
        </div>
      )}

      {screenshotRunId !== null ? (
        <div className="space-y-2 rounded-lg border border-zinc-800 p-3">
          <div className="flex items-center justify-between">
            <span className="text-xs font-medium uppercase tracking-wider text-zinc-500">
              Failure screenshot · run #{screenshotRunId}
            </span>
            <button
              type="button"
              aria-label="Close screenshot"
              onClick={() => {
                if (screenshotUrl) URL.revokeObjectURL(screenshotUrl);
                setScreenshotUrl(null);
                setScreenshotRunId(null);
              }}
              className="rounded-md p-1 text-zinc-400 transition hover:bg-zinc-800 hover:text-zinc-100"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
          {screenshotLoading ? (
            <div className="flex items-center gap-2 text-sm text-zinc-500">
              <Loader2 className="h-4 w-4 animate-spin" /> Loading screenshot…
            </div>
          ) : screenshotError ? (
            <p className="flex items-center gap-2 text-sm text-rose-400">
              <ImageOff className="h-4 w-4" /> {screenshotError}
            </p>
          ) : screenshotUrl ? (
            // eslint-disable-next-line @next/next/no-img-element -- authenticated blob URL, not a remote asset
            <img
              src={screenshotUrl}
              alt={`Failure screenshot for browser run ${screenshotRunId}`}
              className="max-h-96 w-full rounded-lg border border-zinc-800 object-contain"
            />
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
