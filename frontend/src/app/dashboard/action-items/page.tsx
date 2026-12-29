"use client";

/**
 * V12.4: structured action items — the org-wide follow-up tracker. Summary
 * tiles, status/owner/overdue filters, a table with inline status cycling
 * and a create/edit modal. Members get a read-only view; owner/admin
 * (isWriter) can mutate. Items linked to an incident show a chip naming it.
 */
import { useEffect, useState, type FormEvent } from "react";
import {
  CheckCircle2,
  Circle,
  Clock,
  Loader2,
  Pencil,
  Plus,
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
import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import type {
  ActionItem,
  ActionItemSummary,
  Incident,
  OrgMember,
} from "@/lib/types";

const STATUS_LABEL: Record<ActionItem["status"], string> = {
  open: "Open",
  in_progress: "In progress",
  done: "Done",
};

/** Clicking the status badge advances the item one step (done reopens). */
const NEXT_STATUS: Record<
  ActionItem["status"],
  { next: ActionItem["status"]; label: string }
> = {
  open: { next: "in_progress", label: "Start" },
  in_progress: { next: "done", label: "Mark done" },
  done: { next: "open", label: "Reopen" },
};

const STATUS_CLS: Record<ActionItem["status"], string> = {
  open: "border-zinc-700 text-zinc-300",
  in_progress: "border-amber-500/30 bg-amber-500/10 text-amber-400",
  done: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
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

interface FormState {
  title: string;
  description: string;
  priority: ActionItem["priority"];
  status: ActionItem["status"];
  owner_user_id: string; // "" = unassigned
  due_date: string; // "" = no due date
}

const EMPTY_FORM: FormState = {
  title: "",
  description: "",
  priority: "medium",
  status: "open",
  owner_user_id: "",
  due_date: "",
};

export default function ActionItemsPage() {
  const [items, setItems] = useState<ActionItem[] | null>(null);
  const [summary, setSummary] = useState<ActionItemSummary | null>(null);
  const [members, setMembers] = useState<OrgMember[]>([]);
  const [incidents, setIncidents] = useState<Incident[]>([]);
  const [isWriter, setIsWriter] = useState(false);
  // M7 R1 (A17) follow-up: manual creation is deprecated behind the
  // effective ai_first_ui flag, mirroring action-items-panel. Edit,
  // status cycling, and delete stay available; only creation hides.
  const [deprecated, setDeprecated] = useState(false);

  const [statusFilter, setStatusFilter] = useState("");
  const [ownerFilter, setOwnerFilter] = useState("");
  const [overdueFilter, setOverdueFilter] = useState(false);

  const [modalOpen, setModalOpen] = useState(false);
  const [editing, setEditing] = useState<ActionItem | null>(null);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // One-shot loads: who am I (RBAC), the owner picker, incident titles.
  useEffect(() => {
    let stale = false;
    api
      .me()
      .then((me) => {
        if (!stale) setIsWriter(me.role === "owner" || me.role === "admin");
      })
      .catch(() => undefined);
    api
      .getAiSettings()
      .then((settings) => {
        if (!stale) setDeprecated(isAiFirstUiEnabled(settings));
      })
      .catch(() => {
        // Settings fetch failure fails open: keep the legacy form.
        if (!stale) setDeprecated(false);
      });
    api
      .listMembers()
      .then((data) => {
        if (!stale) setMembers(data.members);
      })
      .catch(() => undefined);
    api
      .listIncidents()
      .then((data) => {
        if (!stale) setIncidents(data);
      })
      .catch(() => undefined);
    return () => {
      stale = true;
    };
  }, []);

  const reload = async () => {
    const params: { status?: string; owner?: number; overdue?: boolean } = {};
    if (statusFilter) params.status = statusFilter;
    if (ownerFilter) params.owner = Number(ownerFilter);
    if (overdueFilter) params.overdue = true;
    const [list, sum] = await Promise.all([
      api.listActionItems(params),
      api.getActionItemSummary(),
    ]);
    setItems(list);
    setSummary(sum);
  };

  // Refetch whenever the filters change.
  useEffect(() => {
    let stale = false;
    setItems(null);
    const params: { status?: string; owner?: number; overdue?: boolean } = {};
    if (statusFilter) params.status = statusFilter;
    if (ownerFilter) params.owner = Number(ownerFilter);
    if (overdueFilter) params.overdue = true;
    Promise.all([api.listActionItems(params), api.getActionItemSummary()])
      .then(([list, sum]) => {
        if (!stale) {
          setItems(list);
          setSummary(sum);
        }
      })
      .catch((err) => {
        if (!stale) setError(errorMessage(err));
      });
    return () => {
      stale = true;
    };
  }, [statusFilter, ownerFilter, overdueFilter]);

  function openCreate() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setError(null);
    setModalOpen(true);
  }

  function openEdit(item: ActionItem) {
    setEditing(item);
    setForm({
      title: item.title,
      description: item.description ?? "",
      priority: item.priority,
      status: item.status,
      owner_user_id: item.owner_user_id ? String(item.owner_user_id) : "",
      due_date: item.due_date ?? "",
    });
    setError(null);
    setModalOpen(true);
  }

  async function saveForm(e: FormEvent) {
    e.preventDefault();
    if (!form.title.trim() || busy) return;
    setBusy(true);
    setError(null);
    try {
      if (editing) {
        // Explicit nulls clear the optional links (the API supports it).
        await api.patchActionItem(editing.id, {
          title: form.title.trim(),
          description: form.description.trim() || null,
          priority: form.priority,
          status: form.status,
          owner_user_id: form.owner_user_id ? Number(form.owner_user_id) : null,
          due_date: form.due_date || null,
        });
      } else {
        await api.createActionItem({
          title: form.title.trim(),
          description: form.description.trim() || undefined,
          priority: form.priority,
          status: form.status,
          owner_user_id: form.owner_user_id ? Number(form.owner_user_id) : null,
          due_date: form.due_date || null,
        });
      }
      setModalOpen(false);
      await reload();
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
      await api.patchActionItem(item.id, { status: next });
      await reload();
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
      await reload();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  const incidentTitle = (id: number | null) =>
    id === null ? null : incidents.find((i) => i.id === id)?.title ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold text-zinc-100">Action items</h1>
          <p className="text-sm text-zinc-500">
            Follow-ups from incidents and postmortems.
          </p>
        </div>
        {isWriter && !deprecated ? (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New action item
          </button>
        ) : null}
      </div>

      {isWriter && deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-4 py-3 text-sm text-amber-200">
          <p className="font-medium">
            Action items are deprecated for manual creation.
          </p>
          <p className="mt-2 text-amber-100/80">
            Action items are now created by the AI agent during incident
            triage. Existing items remain readable and can still be
            edited, advanced, or completed until the API is removed —
            no data is deleted by this change.
          </p>
        </div>
      ) : null}

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {/* Summary tiles */}
      <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
        {(
          [
            { label: "Open", value: summary?.open, cls: "text-zinc-100" },
            {
              label: "In progress",
              value: summary?.in_progress,
              cls: "text-amber-400",
            },
            { label: "Overdue", value: summary?.overdue, cls: "text-rose-400" },
            { label: "Done", value: summary?.done, cls: "text-emerald-400" },
          ] as const
        ).map((tile) => (
          <div
            key={tile.label}
            className="rounded-xl border border-zinc-800 bg-zinc-900/60 px-4 py-3"
          >
            <p className="text-xs font-medium uppercase tracking-wider text-zinc-500">
              {tile.label}
            </p>
            <p className={`mt-1 text-2xl font-semibold ${tile.cls}`}>
              {tile.value ?? "—"}
            </p>
          </div>
        ))}
      </div>

      {/* Filters */}
      <div className="flex flex-wrap items-center gap-2">
        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          className={`${inputCls} w-40`}
          title="Filter by status"
        >
          <option value="">All statuses</option>
          <option value="open">Open</option>
          <option value="in_progress">In progress</option>
          <option value="done">Done</option>
        </select>
        <select
          value={ownerFilter}
          onChange={(e) => setOwnerFilter(e.target.value)}
          className={`${inputCls} w-48`}
          title="Filter by owner"
        >
          <option value="">All owners</option>
          {members.map((member) => (
            <option key={member.id} value={member.id}>
              {member.full_name || member.email}
            </option>
          ))}
        </select>
        <label className="flex cursor-pointer items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/60 px-3 py-2 text-sm text-zinc-300">
          <input
            type="checkbox"
            checked={overdueFilter}
            onChange={(e) => setOverdueFilter(e.target.checked)}
            className="h-3.5 w-3.5 accent-rose-500"
          />
          Overdue only
        </label>
      </div>

      {/* Table */}
      {items === null ? (
        <p className="flex items-center gap-2 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading…
        </p>
      ) : items.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900/60 px-4 py-10 text-center text-sm text-zinc-500">
          No action items match these filters.
        </div>
      ) : (
        <div className="overflow-x-auto rounded-xl border border-zinc-800">
          <table className="w-full text-left text-sm">
            <thead>
              <tr className="border-b border-zinc-800 text-xs uppercase tracking-wider text-zinc-500">
                <th className="px-4 py-3 font-medium">Item</th>
                <th className="px-4 py-3 font-medium">Priority</th>
                <th className="px-4 py-3 font-medium">Status</th>
                <th className="px-4 py-3 font-medium">Owner</th>
                <th className="px-4 py-3 font-medium">Due</th>
                {isWriter ? <th className="px-4 py-3" /> : null}
              </tr>
            </thead>
            <tbody>
              {items.map((item) => {
                const overdue = isOverdue(item);
                const incident = incidentTitle(item.incident_id);
                return (
                  <tr
                    key={item.id}
                    className="border-b border-zinc-800/60 last:border-0 hover:bg-zinc-900/40"
                  >
                    <td className="max-w-72 px-4 py-3">
                      <span
                        className={`block truncate font-medium ${
                          item.status === "done"
                            ? "text-zinc-500 line-through"
                            : "text-zinc-200"
                        }`}
                        title={item.description ?? item.title}
                      >
                        {item.title}
                      </span>
                      {incident ? (
                        <span className="mt-0.5 inline-block max-w-full truncate rounded-full border border-zinc-700 px-2 py-0.5 text-[10px] text-zinc-400">
                          {incident}
                        </span>
                      ) : null}
                    </td>
                    <td className="px-4 py-3">
                      <span
                        className={`rounded-full border px-2 py-0.5 text-[10px] font-semibold ${PRIORITY_CLS[item.priority]}`}
                      >
                        {item.priority}
                      </span>
                    </td>
                    <td className="px-4 py-3">
                      {isWriter ? (
                        <button
                          onClick={() => void cycleStatus(item)}
                          disabled={busy}
                          title={NEXT_STATUS[item.status].label}
                          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium transition hover:opacity-70 disabled:opacity-50 ${STATUS_CLS[item.status]}`}
                        >
                          <StatusIcon status={item.status} />
                          {STATUS_LABEL[item.status]}
                        </button>
                      ) : (
                        <span
                          className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-xs font-medium ${STATUS_CLS[item.status]}`}
                        >
                          <StatusIcon status={item.status} />
                          {STATUS_LABEL[item.status]}
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-3 text-zinc-400">
                      {item.owner_name ?? (
                        <span className="text-zinc-600">Unassigned</span>
                      )}
                    </td>
                    <td className="px-4 py-3">
                      {item.due_date ? (
                        <span className={overdue ? "text-rose-400" : "text-zinc-400"}>
                          {item.due_date}
                          {overdue ? " · overdue" : ""}
                        </span>
                      ) : (
                        <span className="text-zinc-600">—</span>
                      )}
                    </td>
                    {isWriter ? (
                      <td className="px-4 py-3">
                        <div className="flex items-center justify-end gap-1">
                          <button
                            onClick={() => openEdit(item)}
                            disabled={busy}
                            title="Edit action item"
                            className="rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-zinc-600 hover:text-zinc-200 disabled:opacity-50"
                          >
                            <Pencil className="h-3.5 w-3.5" />
                          </button>
                          <button
                            onClick={() => void remove(item)}
                            disabled={busy}
                            title="Delete action item"
                            className="rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>
                      </td>
                    ) : null}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Create / edit modal: creation hides while deprecated; edits stay. */}
      {modalOpen && (!deprecated || editing) ? (
        <Modal
          title={editing ? "Edit action item" : "New action item"}
          onClose={() => setModalOpen(false)}
        >
          <form onSubmit={saveForm} className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="ai-title">
                Title
              </label>
              <input
                id="ai-title"
                value={form.title}
                onChange={(e) => setForm({ ...form, title: e.target.value })}
                placeholder="What needs to happen?"
                className={inputCls}
                required
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="ai-description">
                Description
              </label>
              <textarea
                id="ai-description"
                value={form.description}
                onChange={(e) =>
                  setForm({ ...form, description: e.target.value })
                }
                rows={3}
                className={inputCls}
              />
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className={labelCls} htmlFor="ai-priority">
                  Priority
                </label>
                <select
                  id="ai-priority"
                  value={form.priority}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      priority: e.target.value as ActionItem["priority"],
                    })
                  }
                  className={inputCls}
                >
                  <option value="low">Low</option>
                  <option value="medium">Medium</option>
                  <option value="high">High</option>
                </select>
              </div>
              <div>
                <label className={labelCls} htmlFor="ai-status">
                  Status
                </label>
                <select
                  id="ai-status"
                  value={form.status}
                  onChange={(e) =>
                    setForm({
                      ...form,
                      status: e.target.value as ActionItem["status"],
                    })
                  }
                  className={inputCls}
                >
                  <option value="open">Open</option>
                  <option value="in_progress">In progress</option>
                  <option value="done">Done</option>
                </select>
              </div>
            </div>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label className={labelCls} htmlFor="ai-owner">
                  Owner
                </label>
                <select
                  id="ai-owner"
                  value={form.owner_user_id}
                  onChange={(e) =>
                    setForm({ ...form, owner_user_id: e.target.value })
                  }
                  className={inputCls}
                >
                  <option value="">Unassigned</option>
                  {members.map((member) => (
                    <option key={member.id} value={member.id}>
                      {member.full_name || member.email}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className={labelCls} htmlFor="ai-due">
                  Due date
                </label>
                <input
                  id="ai-due"
                  type="date"
                  value={form.due_date}
                  onChange={(e) => setForm({ ...form, due_date: e.target.value })}
                  className={inputCls}
                />
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                type="button"
                onClick={() => setModalOpen(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy || !form.title.trim()}
                className={primaryBtnCls}
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {editing ? "Save changes" : "Create"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}