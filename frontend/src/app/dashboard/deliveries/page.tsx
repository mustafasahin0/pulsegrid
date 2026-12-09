"use client";

import { useCallback, useEffect, useState } from "react";
import { Download, Loader2, RotateCcw } from "lucide-react";

import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type {
  DeadLetterItem,
  DeliveryHealthReport,
} from "@/lib/types";

const WINDOWS = [7, 30, 90] as const;

function fmtTime(iso: string | null): string {
  if (!iso) return "—";
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function fmtRate(rate: number | null): string {
  if (rate === null) return "—";
  return `${Math.round(rate * 100)}%`;
}

function sourceLabel(source: string): string {
  switch (source) {
    case "webhook":
      return "Webhook";
    case "notification":
      return "Alert channel";
    case "subscriber_webhook":
      return "Subscriber webhook";
    default:
      return source;
  }
}

function statusCls(status: string): string {
  switch (status) {
    case "delivered":
    case "sent":
      return "bg-emerald-500/10 text-emerald-400";
    case "retry_scheduled":
      return "bg-amber-500/10 text-amber-400";
    case "dead":
      return "bg-rose-500/20 text-rose-300";
    default:
      return "bg-rose-500/10 text-rose-400";
  }
}

function StatTile({
  label,
  value,
  sub,
}: {
  label: string;
  value: string;
  sub?: string;
}) {
  return (
    <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
      <p className="text-[11px] font-medium uppercase tracking-wide text-zinc-500">
        {label}
      </p>
      <p className="mt-1.5 text-2xl font-semibold text-zinc-100">{value}</p>
      {sub ? <p className="mt-0.5 text-xs text-zinc-500">{sub}</p> : null}
    </div>
  );
}

export default function DeliveriesPage() {
  const [days, setDays] = useState<number>(30);
  const [report, setReport] = useState<DeliveryHealthReport | null>(null);
  const [deadLetters, setDeadLetters] = useState<DeadLetterItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  const [retryingKey, setRetryingKey] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [health, dead] = await Promise.all([
        api.getDeliveryHealth(days),
        api.listDeadLetterDeliveries(),
      ]);
      setReport(health);
      setDeadLetters(dead);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [days]);

  useEffect(() => {
    void load();
  }, [load]);

  const exportCsv = useCallback(async () => {
    setExporting(true);
    setError(null);
    try {
      await api.downloadDeliveryHealthCsv(days);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setExporting(false);
    }
  }, [days]);

  async function retryDeadLetter(item: DeadLetterItem) {
    const key = `${item.source}:${item.delivery_id}`;
    setRetryingKey(key);
    setError(null);
    try {
      if (item.source === "webhook" && item.endpoint_id !== null) {
        await api.replayWebhookDelivery(item.endpoint_id, item.delivery_id);
      } else if (item.source === "notification") {
        await api.retryNotificationDelivery(item.delivery_id);
      } else {
        return; // subscriber-webhook rows have no replay endpoint
      }
      setNotice("Delivery replayed.");
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setRetryingKey(null);
    }
  }

  const totals = report?.totals;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Deliveries</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Outbound delivery health across webhooks, alert channels and
            status subscribers — logical deliveries (one per group), not raw
            attempts.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg border border-zinc-800 p-1">
            {WINDOWS.map((w) => (
              <button
                key={w}
                onClick={() => setDays(w)}
                className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                  days === w
                    ? "bg-zinc-800 text-zinc-100"
                    : "text-zinc-500 hover:text-zinc-300"
                }`}
              >
                {w} days
              </button>
            ))}
          </div>
          <button
            onClick={() => void exportCsv()}
            disabled={exporting}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-3 py-1.5 text-xs font-medium text-zinc-300 transition hover:bg-zinc-900 disabled:opacity-50"
          >
            {exporting ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Download className="h-3.5 w-3.5" />
            )}
            Export CSV
          </button>
        </div>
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

      {loading && !report ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading delivery
          health…
        </div>
      ) : !report ? null : (
        <>
          <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            <StatTile
              label="Logical deliveries"
              value={String(totals?.attempts ?? 0)}
              sub={`last ${days} days`}
            />
            <StatTile
              label="Delivered"
              value={String(totals?.delivered ?? 0)}
            />
            <StatTile
              label="Failed / dead"
              value={String(totals?.failed ?? 0)}
              sub={
                totals?.last_error
                  ? `latest error: ${totals.last_error}`
                  : "no errors in window"
              }
            />
            <StatTile
              label="Success rate"
              value={fmtRate(totals?.success_rate ?? null)}
              sub={
                totals?.last_delivered_at
                  ? `last delivered ${fmtTime(totals.last_delivered_at)}`
                  : undefined
              }
            />
          </div>

          <div className="rounded-xl border border-zinc-800 bg-zinc-900/60">
            <div className="border-b border-zinc-800 px-4 py-3">
              <h2 className="text-sm font-semibold text-zinc-100">
                Health by target
              </h2>
            </div>
            {report.targets.length === 0 ? (
              <p className="px-4 py-6 text-sm text-zinc-500">
                No webhook endpoints, alert channels or webhook subscribers
                yet.
              </p>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead>
                    <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wider text-zinc-500">
                      <th className="px-4 py-2 font-medium">Source</th>
                      <th className="px-4 py-2 font-medium">Target</th>
                      <th className="px-4 py-2 font-medium">Deliveries</th>
                      <th className="px-4 py-2 font-medium">Delivered</th>
                      <th className="px-4 py-2 font-medium">Failed/dead</th>
                      <th className="px-4 py-2 font-medium">Success rate</th>
                      <th className="px-4 py-2 font-medium">Last error</th>
                      <th className="px-4 py-2 font-medium">Last delivered</th>
                    </tr>
                  </thead>
                  <tbody>
                    {report.targets.map((t) => (
                      <tr
                        key={`${t.source}:${t.target_id}`}
                        className="border-b border-zinc-800/60"
                      >
                        <td className="px-4 py-2 text-xs text-zinc-400">
                          {sourceLabel(t.source)}
                        </td>
                        <td className="max-w-56 truncate px-4 py-2 text-xs text-zinc-200">
                          {t.target_label}
                        </td>
                        <td className="px-4 py-2 text-xs text-zinc-300">
                          {t.attempts}
                        </td>
                        <td className="px-4 py-2 text-xs text-emerald-400">
                          {t.delivered}
                        </td>
                        <td className="px-4 py-2 text-xs text-rose-400">
                          {t.failed}
                        </td>
                        <td className="px-4 py-2 text-xs text-zinc-300">
                          {fmtRate(t.success_rate)}
                        </td>
                        <td className="max-w-48 truncate px-4 py-2 text-xs text-zinc-500">
                          {t.last_error ?? "—"}
                        </td>
                        <td className="px-4 py-2 text-xs text-zinc-500">
                          {fmtTime(t.last_delivered_at)}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>

          <div className="rounded-xl border border-zinc-800 bg-zinc-900/60">
            <div className="border-b border-zinc-800 px-4 py-3">
              <h2 className="text-sm font-semibold text-zinc-100">
                Dead-letter queue
              </h2>
              <p className="mt-0.5 text-xs text-zinc-500">
                Latest terminal attempt per logical delivery, newest first.
                Replay re-sends the stored payload as a fresh attempt.
              </p>
            </div>
            {deadLetters.length === 0 ? (
              <p className="px-4 py-6 text-sm text-zinc-500">
                Nothing dead-lettered — every logical delivery is delivered or
                still retrying.
              </p>
            ) : (
              <ul className="divide-y divide-zinc-800/60">
                {deadLetters.map((item) => {
                  const key = `${item.source}:${item.delivery_id}`;
                  const canReplay =
                    item.source === "notification" ||
                    (item.source === "webhook" && item.endpoint_id !== null);
                  return (
                    <li
                      key={key}
                      className="flex flex-wrap items-center gap-3 px-4 py-3"
                    >
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] ${statusCls(
                          item.status
                        )}`}
                      >
                        {item.status}
                      </span>
                      <div className="min-w-0 flex-1">
                        <p className="truncate text-sm text-zinc-200">
                          {sourceLabel(item.source)} · {item.event_type}
                          {item.target_label
                            ? ` · ${item.target_label}`
                            : ""}
                        </p>
                        <p className="mt-0.5 truncate text-xs text-zinc-500">
                          attempt {item.attempt} · {fmtTime(item.occurred_at)}
                          {item.error_message
                            ? ` · ${item.error_message}`
                            : ""}
                        </p>
                      </div>
                      {canReplay ? (
                        <button
                          onClick={() => void retryDeadLetter(item)}
                          disabled={retryingKey === key}
                          className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-200 transition hover:border-zinc-500 disabled:opacity-50"
                          title="Replay this delivery as a fresh attempt"
                        >
                          {retryingKey === key ? (
                            <Loader2 className="h-3.5 w-3.5 animate-spin" />
                          ) : (
                            <RotateCcw className="h-3.5 w-3.5" />
                          )}
                          Retry
                        </button>
                      ) : (
                        <span className="text-xs text-zinc-600" title="Subscriber-webhook rows have no replay endpoint">
                          —
                        </span>
                      )}
                    </li>
                  );
                })}
              </ul>
            )}
          </div>
        </>
      )}
    </div>
  );
}
