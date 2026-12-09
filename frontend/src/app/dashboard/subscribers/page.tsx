"use client";

import { useCallback, useEffect, useState } from "react";
import { Loader2, Mail, Trash2, Users, Webhook } from "lucide-react";

import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type { StatusSubscriber, SubscriberNotification } from "@/lib/types";

function fmtDateTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

const NOTIF_STATUS_CLS: Record<SubscriberNotification["status"], string> = {
  queued: "border-zinc-700 bg-zinc-800/60 text-zinc-400",
  sent: "border-emerald-500/40 bg-emerald-500/10 text-emerald-400",
  failed: "border-rose-500/40 bg-rose-500/10 text-rose-400",
  retry_scheduled: "border-amber-500/40 bg-amber-500/10 text-amber-400",
};

export default function SubscribersPage() {
  const [subscribers, setSubscribers] = useState<StatusSubscriber[]>([]);
  const [notifications, setNotifications] = useState<
    SubscriberNotification[]
  >([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [subs, notifs] = await Promise.all([
        api.listStatusSubscribers(),
        api.listSubscriberNotifications(),
      ]);
      setSubscribers(subs);
      setNotifications(notifs);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function deleteSubscriber(sub: StatusSubscriber) {
    if (!window.confirm(`Remove subscriber "${sub.endpoint}"?`)) return;
    try {
      await api.deleteStatusSubscriber(sub.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-xl font-semibold tracking-tight">Subscribers</h1>
        <p className="mt-0.5 text-sm text-zinc-500">
          People and systems subscribed to your public status page. Each open
          incident queues a broadcast for every active subscriber.
        </p>
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading && subscribers.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading subscribers…
        </div>
      ) : subscribers.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <Users className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No subscribers yet.</p>
          <p className="mt-1 text-xs text-zinc-500">
            Share your public status page — visitors can subscribe by email or
            webhook and get notified when incidents are posted.
          </p>
        </div>
      ) : (
        <ul className="space-y-2">
          {subscribers.map((s) => (
            <li
              key={s.id}
              className="flex items-center gap-4 rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
            >
              <span
                className={`flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${
                  s.channel === "email"
                    ? "bg-sky-500/15 text-sky-400"
                    : "bg-violet-500/15 text-violet-400"
                }`}
                title={s.channel === "email" ? "Email subscriber" : "Webhook subscriber"}
              >
                {s.channel === "email" ? (
                  <Mail className="h-4 w-4" />
                ) : (
                  <Webhook className="h-4 w-4" />
                )}
              </span>
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <p className="truncate text-sm font-medium text-zinc-100">
                    {s.endpoint}
                  </p>
                  <span
                    className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${
                      s.is_active
                        ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-400"
                        : "border-zinc-700 bg-zinc-800/60 text-zinc-500"
                    }`}
                  >
                    {s.is_active ? "active" : "inactive"}
                  </span>
                </div>
                <p className="mt-1 text-xs capitalize text-zinc-500">
                  {s.channel} · subscribed {fmtDateTime(s.created_at)}
                </p>
              </div>
              <button
                onClick={() => void deleteSubscriber(s)}
                className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                title="Remove subscriber"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {/* Broadcast log */}
      <div className="border-t border-zinc-800 pt-6">
        <h2 className="text-sm font-semibold tracking-tight text-zinc-300">
          Broadcast log
        </h2>
        <p className="mt-0.5 text-xs text-zinc-500">
          Most recent incident broadcasts queued for subscribers.
        </p>
        {notifications.length === 0 ? (
          <p className="mt-4 text-xs text-zinc-600">
            No broadcasts yet — they appear here when an incident is opened or
            publicly updated.
          </p>
        ) : (
          <ul className="mt-4 space-y-2">
            {notifications.map((n) => (
              <li
                key={n.id}
                className="flex items-center gap-4 rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-3"
              >
                <span
                  className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold uppercase ${NOTIF_STATUS_CLS[n.status]}`}
                >
                  {n.status}
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm text-zinc-100">
                    {n.incident_title}
                  </p>
                  <p className="mt-0.5 truncate text-xs capitalize text-zinc-500">
                    {n.subscriber_endpoint} · {n.channel} ·{" "}
                    {fmtDateTime(n.created_at)}
                    {n.channel === "webhook"
                      ? ` · ${n.attempts} attempt${n.attempts === 1 ? "" : "s"}`
                      : ""}
                    {n.next_attempt_at
                      ? ` · next retry ${fmtDateTime(n.next_attempt_at)}`
                      : ""}
                    {n.delivered_at
                      ? ` · delivered ${fmtDateTime(n.delivered_at)}`
                      : ""}
                  </p>
                  {n.last_error ? (
                    <p className="mt-0.5 truncate text-xs text-rose-400">
                      {n.last_error}
                    </p>
                  ) : null}
                </div>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}