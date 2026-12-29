"use client";

/**
 * V12.4: structured action items linked to one incident. Rendered on the
 * incident detail panel and inside the postmortem modal — a postmortem is
 * 1:1 with its incident, so both surfaces share this component. Members
 * get a read-only view; owner/admin (canWrite) can advance and delete
 * items.
 *
 * M7 R1 (A17): manual creation is deprecated behind the effective
 * `ai_first_ui` flag — when it is on, writers see a deprecation notice
 * linking to the AI agent triage surface instead of the create form.
 * The list and the status-advance/complete controls stay in both flag
 * states; the backend returns 410 for manual creates (see
 * `backend/src/api/action_items.rs`).
 */
import { useEffect, useState, type FormEvent } from "react";
import Link from "next/link";
import {
  CheckCircle2,
  Circle,
  Clock,
  Loader2,
  Plus,
  Trash2,
} from "lucide-react";

import { inputCls } from "@/components/modal";
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { api, errorMessage } from "@/lib/api";
import type { ActionItem, OrgMember } from "@/lib/types";

/** Clicking the status icon advances the item one step (done reopens). */
const NEXT_STATUS: Record<
  ActionItem["status"],
  { next: ActionItem["status"]; label: string }
> = {
  open: { next: "in_progress", label: "Start" },
  in_progress: { next: "done", label: "Mark done" },
  done: { next: "open", label: "Reopen" },
};

const PRIORITY_CLS: Record<ActionItem["priority"], string> = {
  low: "border-zinc-700 text-zinc-400",
  medium: "border-sky-500/30 bg-sky-500/10 text-sky-400",
  high: "border-rose-500/30 bg-rose-500/10 text-rose-400",
};

/** Local YYYY-MM-DD — matches the backend's calendar-date due dates. */
function todayStr(): string {
  const d = new Date();
  return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(
    d.getDate()
  ).padStart(2, "0")}`;
}

function isOverdue(item: ActionItem): boolean {
  return (
    item.due_date !== null && item.status !== "done" && item.due_date < todayStr()
  );
}

function StatusIcon({ status }: { status: ActionItem["status"] }) {
  if (status === "done") {
    return <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />;
  }
  if (status === "in_progress") {
    return <Clock className="h-4 w-4 shrink-0 text-amber-400" />;
  }
  return <Circle className="h-4 w-4 shrink-0 text-zinc-500" />;
}

export function ActionItemsPanel({
  incidentId,
  canWrite,
}: {
  incidentId: number;
  canWrite: boolean;
}) {
  const [items, setItems] = useState<ActionItem[] | null>(null);
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [title, setTitle] = useState("");
  const [priority, setPriority] = useState<ActionItem["priority"]>("medium");
  const [dueDate, setDueDate] = useState("");
  const [ownerId, setOwnerId] = useState("");
  // M7 R1 (A17): manual creation is deprecated behind the effective
  // ai_first_ui flag. Resolved before loading rows so the create form
  // never flashes before the deprecation notice appears; a settings
  // fetch failure fails open and keeps the legacy form.
  const [deprecated, setDeprecated] = useState(false);

  useEffect(() => {
    let stale = false;
    setItems(null);
    setError(null);
    void (async () => {
      try {
        setDeprecated(isAiFirstUiEnabled(await api.getAiSettings()));
      } catch {
        // Settings fetch failure fails open: keep the legacy form.
        setDeprecated(false);
      }
      if (stale) return;
      try {
        const data = await api.listIncidentActionItems(incidentId);
        if (!stale) setItems(data);
      } catch (err) {
        if (!stale) setError(errorMessage(err));
      }
      if (canWrite && !stale) {
        api
          .listMembers()
          .then((data) => {
            if (!stale) setMembers(data.members);
          })
          .catch(() => {
            // Owner picker is best-effort; the list still works without it.
          });
      }
    })();
    return () => {
      stale = true;
    };
  }, [incidentId, canWrite]);

  async function addItem(e: FormEvent) {
    e.preventDefault();
    if (!title.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      const created = await api.createActionItem({
        title: title.trim(),
        incident_id: incidentId,
        priority,
        due_date: dueDate || null,
        owner_user_id: ownerId ? Number(ownerId) : null,
      });
      setItems((prev) => [...(prev ?? []), created]);
      setTitle("");
      setPriority("medium");
      setDueDate("");
      setOwnerId("");
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function cycleStatus(item: ActionItem) {
    const { next } = NEXT_STATUS[item.status];
    setBusy(true);
    setError(null);
    try {
      const updated = await api.patchActionItem(item.id, { status: next });
      setItems((prev) =>
        (prev ?? []).map((row) => (row.id === item.id ? updated : row))
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function remove(item: ActionItem) {
    setBusy(true);
    setError(null);
    try {
      await api.deleteActionItem(item.id);
      setItems((prev) => (prev ?? []).filter((row) => row.id !== item.id));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div>
      <p className="mb-2 text-xs font-medium uppercase tracking-wider text-zinc-500">
        Action items
      </p>
      {error ? (
        <p className="mb-2 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-400">
          {error}
        </p>
      ) : null}
      {items === null ? (
        <p className="flex items-center gap-2 text-sm text-zinc-500">
          <Loader2 className="h-3.5 w-3.5 animate-spin" /> Loading…
        </p>
      ) : items.length === 0 ? (
        <p className="text-sm text-zinc-600">
          {canWrite && !deprecated
            ? "No action items yet — add the follow-ups below."
            : canWrite
              ? "No action items yet — the AI agent creates follow-ups during triage."
              : "No action items yet."}
        </p>
      ) : (
        <ul className="space-y-1.5">
          {items.map((item) => {
            const overdue = isOverdue(item);
            return (
              <li
                key={item.id}
                className="flex items-center gap-2.5 rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2"
              >
                {canWrite ? (
                  <button
                    onClick={() => void cycleStatus(item)}
                    disabled={busy}
                    title={NEXT_STATUS[item.status].label}
                    className="shrink-0 transition hover:opacity-70 disabled:opacity-50"
                  >
                    <StatusIcon status={item.status} />
                  </button>
                ) : (
                  <StatusIcon status={item.status} />
                )}
                <span className="min-w-0 flex-1">
                  <span
                    className={`block truncate text-sm ${
                      item.status === "done"
                        ? "text-zinc-500 line-through"
                        : "text-zinc-200"
                    }`}
                    title={item.description ?? item.title}
                  >
                    {item.title}
                  </span>
                  <span className="block text-[11px] text-zinc-500">
                    {item.owner_name ?? "Unassigned"}
                    {item.due_date ? (
                      <>
                        {" · "}
                        <span className={overdue ? "text-rose-400" : undefined}>
                          due {item.due_date}
                          {overdue ? " (overdue)" : ""}
                        </span>
                      </>
                    ) : null}
                  </span>
                </span>
                <span
                  className={`shrink-0 rounded-full border px-2 py-0.5 text-[10px] font-semibold ${PRIORITY_CLS[item.priority]}`}
                >
                  {item.priority}
                </span>
                {canWrite ? (
                  <button
                    onClick={() => void remove(item)}
                    disabled={busy}
                    title="Delete action item"
                    className="shrink-0 rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                ) : null}
              </li>
            );
          })}
        </ul>
      )}
      {canWrite && deprecated ? (
        <div className="mt-2 rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
          <p className="font-medium">
            Action items are deprecated for manual creation.
          </p>
          <p className="mt-2 text-amber-100/80">
            Action items are now created by the AI agent during incident
            triage. Existing items remain readable and can still be
            advanced or completed until the API is removed — no data is
            deleted by this change.
          </p>
          <p className="mt-3">
            <Link
              href="/dashboard/agent-triage"
              className="inline-block rounded-lg bg-emerald-500 px-3 py-1.5 text-xs font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Open AI agent triage
            </Link>
          </p>
        </div>
      ) : null}
      {canWrite && !deprecated ? (
        <form onSubmit={addItem} className="mt-2 flex flex-wrap items-center gap-2">
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="New action item…"
            className={`${inputCls} min-w-40 flex-1`}
          />
          <select
            value={priority}
            onChange={(e) => setPriority(e.target.value as ActionItem["priority"])}
            className={`${inputCls} w-24 shrink-0`}
            title="Priority"
          >
            <option value="low">Low</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
          </select>
          <input
            type="date"
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            className={`${inputCls} w-36 shrink-0`}
            title="Due date"
          />
          <select
            value={ownerId}
            onChange={(e) => setOwnerId(e.target.value)}
            className={`${inputCls} w-36 shrink-0`}
            title="Owner"
          >
            <option value="">Unassigned</option>
            {members.map((member) => (
              <option key={member.id} value={member.id}>
                {member.full_name || member.email}
              </option>
            ))}
          </select>
          <button
            type="submit"
            disabled={busy || !title.trim()}
            className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-2 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-700 disabled:opacity-50"
          >
            {busy ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <Plus className="h-3.5 w-3.5" />
            )}
            Add
          </button>
        </form>
      ) : null}
    </div>
  );
}