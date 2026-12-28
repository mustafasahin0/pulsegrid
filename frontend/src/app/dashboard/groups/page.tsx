"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Layers, Loader2, Pencil, Plus, Trash2 } from "lucide-react";

import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";

import {
  Modal,
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import type { Monitor, MonitorGroup } from "@/lib/types";

const DEFAULT_COLOR = "#3b82f6";

const EMPTY_FORM = {
  name: "",
  slug: "",
  description: "",
  color: DEFAULT_COLOR,
};

export default function GroupsPage() {
  const [groups, setGroups] = useState<MonitorGroup[]>([]);
  const [monitors, setMonitors] = useState<Monitor[]>([]);
  // M7 R0: when the AI-first UI is on, create/edit/delete controls
  // are hidden behind a deprecation notice (writes are 410 on the
  // backend); the read-only group listing stays visible. A settings
  // fetch failure fails open.
  const [deprecated, setDeprecated] = useState(false);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  // One modal serves create & edit — `editing === null` means "create".
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<MonitorGroup | null>(null);
  const [form, setForm] = useState(EMPTY_FORM);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    // Resolve the AI-first flag first; the read-only listing loads
    // either way, only the management controls are gated.
    try {
      const settings = await api.getAiSettings();
      setDeprecated(isAiFirstUiEnabled(settings));
    } catch {
      // Settings fetch failure fails open: keep the legacy controls.
      setDeprecated(false);
    }
    try {
      const [groupList, monitorList] = await Promise.all([
        api.listMonitorGroups(),
        api.listMonitors(),
      ]);
      setGroups(groupList);
      setMonitors(monitorList);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const countInGroup = (groupId: number) =>
    monitors.filter((m) => m.group_id === groupId).length;

  function openCreate() {
    setEditing(null);
    setForm(EMPTY_FORM);
    setShowForm(true);
  }

  function openEdit(group: MonitorGroup) {
    setEditing(group);
    setForm({
      name: group.name,
      slug: group.slug,
      description: group.description ?? "",
      color: group.color,
    });
    setShowForm(true);
  }

  async function submitForm(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      if (editing) {
        // slug/color reject explicit nulls server-side — omit when blank.
        await api.patchMonitorGroup(editing.id, {
          name: form.name,
          ...(form.slug.trim() === "" ? {} : { slug: form.slug.trim() }),
          description: form.description.trim() === "" ? null : form.description.trim(),
          color: form.color,
        });
      } else {
        await api.createMonitorGroup({
          name: form.name,
          slug: form.slug.trim() === "" ? null : form.slug.trim(),
          description: form.description.trim() === "" ? null : form.description.trim(),
          color: form.color,
        });
      }
      setShowForm(false);
      setEditing(null);
      setForm(EMPTY_FORM);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function deleteGroup(group: MonitorGroup) {
    const count = countInGroup(group.id);
    const msg =
      count === 0
        ? `Delete group "${group.name}"?`
        : `Delete group "${group.name}"? ${count} monitor(s) will be ungrouped — they keep running.`;
    if (!window.confirm(msg)) return;
    try {
      await api.deleteMonitorGroup(group.id);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Groups</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Organize monitors into named, colored groups. Deleting a group
            ungroups its monitors — it never deletes them.
          </p>
        </div>
        {deprecated ? null : (
          <button onClick={openCreate} className={primaryBtnCls}>
            <Plus className="h-4 w-4" />
            New group
          </button>
        )}
      </div>

      {deprecated ? (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">
            Monitor groups are deprecated and read-only.
          </p>
          <p className="mt-2 text-amber-100/80">
            Monitors are now clustered automatically by AI. Use AI
            clustering on the Services page instead of creating,
            editing, or deleting groups manually. Existing groups
            remain readable and exportable through the API until
            the API is removed — no data is deleted by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard/services"
              className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Open AI clustering
            </Link>
            <Link
              href="/dashboard/config"
              className="rounded-lg border border-amber-500/40 px-4 py-2 font-medium text-amber-100 transition hover:bg-amber-500/10"
            >
              Open AI config
            </Link>
          </p>
        </div>
      ) : null}

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {loading && groups.length === 0 ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading groups…
        </div>
      ) : groups.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
          <Layers className="mx-auto h-6 w-6 text-emerald-400" />
          <p className="mt-3 text-sm text-zinc-300">No groups yet.</p>
          <p className="mt-1 text-xs text-zinc-500">
            {deprecated
              ? "Use AI clustering on the Services page to organize monitors."
              : 'Create groups (e.g. "Production", "Staging") to organize monitors and filter the dashboard by them.'}
          </p>
        </div>
      ) : (
        <ul className="space-y-2">
          {groups.map((g) => (
            <li
              key={g.id}
              className="flex items-center gap-4 rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4"
            >
              <span
                className="h-3 w-3 shrink-0 rounded-full"
                style={{ backgroundColor: g.color }}
                title={g.color}
              />
              <div className="min-w-0 flex-1">
                <div className="flex items-center gap-2">
                  <p className="truncate text-sm font-medium text-zinc-100">
                    {g.name}
                  </p>
                  <span className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 font-mono text-[10px] text-zinc-500">
                    {g.slug}
                  </span>
                  <span
                    className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 text-[10px] font-semibold text-zinc-400"
                    title="Monitors in this group"
                  >
                    {countInGroup(g.id)} monitor{countInGroup(g.id) === 1 ? "" : "s"}
                  </span>
                </div>
                {g.description ? (
                  <p className="mt-1 truncate text-xs text-zinc-500">
                    {g.description}
                  </p>
                ) : null}
              </div>
              {deprecated ? null : (
                <>
                  <button
                    onClick={() => openEdit(g)}
                    className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-sky-500/40 hover:text-sky-400"
                    title="Edit group"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => void deleteGroup(g)}
                    className="rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400"
                    title="Delete group"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}

      {/* Create / edit modal (hidden while deprecated) */}
      {showForm && !deprecated ? (
        <Modal
          title={editing ? `Edit Group — ${editing.name}` : "New Monitor Group"}
          onClose={() => setShowForm(false)}
        >
          <form onSubmit={submitForm} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label className={labelCls} htmlFor="g-name">
                  Name
                </label>
                <input
                  id="g-name"
                  required
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  placeholder="Production APIs"
                  className={inputCls}
                />
              </div>
              <div>
                <label className={labelCls} htmlFor="g-slug">
                  Slug{" "}
                  <span className="text-zinc-600">
                    (optional — derived from the name)
                  </span>
                </label>
                <input
                  id="g-slug"
                  value={form.slug}
                  onChange={(e) => setForm({ ...form, slug: e.target.value })}
                  placeholder="production-apis"
                  pattern="^[a-z0-9]+(?:-[a-z0-9]+)*$"
                  className={`${inputCls} font-mono`}
                />
              </div>
            </div>
            <div>
              <label className={labelCls} htmlFor="g-desc">
                Description <span className="text-zinc-600">(optional)</span>
              </label>
              <input
                id="g-desc"
                value={form.description}
                onChange={(e) =>
                  setForm({ ...form, description: e.target.value })
                }
                placeholder="Customer-facing services"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="g-color">
                Color
              </label>
              <div className="flex items-center gap-3">
                <input
                  id="g-color"
                  type="color"
                  value={form.color}
                  onChange={(e) => setForm({ ...form, color: e.target.value })}
                  className="h-9 w-14 cursor-pointer rounded-lg border border-zinc-700 bg-zinc-950 p-1"
                />
                <span className="font-mono text-xs text-zinc-500">
                  {form.color}
                </span>
              </div>
            </div>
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
                {editing ? "Save changes" : "Create group"}
              </button>
            </div>
          </form>
        </Modal>
      ) : null}
    </div>
  );
}