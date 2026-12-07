"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Check,
  Copy,
  LayoutGrid,
  Loader2,
  Pencil,
  Plus,
  RefreshCw,
  Share2,
  Trash2,
} from "lucide-react";

import { WidgetGrid } from "@/components/widget-cards";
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
  CustomDashboard,
  DashboardDataResponse,
  DashboardWidget,
  DashboardWidgetType,
} from "@/lib/types";

const WIDGET_OPTIONS: { type: DashboardWidgetType; label: string; hint: string }[] = [
  {
    type: "uptime_summary",
    label: "Uptime summary",
    hint: "24h uptime percentage and monitor state counts",
  },
  {
    type: "open_incidents",
    label: "Open incidents",
    hint: "Open incident count, severity breakdown and newest incidents",
  },
  {
    type: "slo_summary",
    label: "SLO summary",
    hint: "Error budget and burn rate for every SLO",
  },
  {
    type: "monitor_group_status",
    label: "Monitor groups",
    hint: "Per-group up / degraded / down tallies",
  },
];

const iconBtnCls =
  "rounded-lg border border-zinc-800 p-1.5 text-zinc-500 transition hover:border-zinc-600 hover:text-zinc-200";
const iconBtnDangerCls =
  "rounded-lg border border-zinc-800 p-1.5 text-zinc-600 transition hover:border-rose-500/40 hover:text-rose-400";

function fmtDateTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export default function ViewsPage() {
  const [dashboards, setDashboards] = useState<CustomDashboard[]>([]);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [data, setData] = useState<DashboardDataResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [dataLoading, setDataLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<number | null>(null);

  // Create / edit modal state.
  const [showForm, setShowForm] = useState(false);
  const [editing, setEditing] = useState<CustomDashboard | null>(null);
  const [formName, setFormName] = useState("");
  const [formDescription, setFormDescription] = useState("");
  const [formWidgets, setFormWidgets] = useState<DashboardWidgetType[]>([]);
  const [saving, setSaving] = useState(false);

  const selected = dashboards.find((d) => d.id === selectedId) ?? null;

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const list = await api.listDashboards();
      setDashboards(list);
      // Keep the current selection when it still exists; otherwise fall back
      // to the newest dashboard.
      setSelectedId((current) =>
        current !== null && list.some((d) => d.id === current)
          ? current
          : list.length > 0
            ? list[0].id
            : null
      );
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  const loadData = useCallback(async (id: number) => {
    setDataLoading(true);
    try {
      const result = await api.getDashboardData(id);
      setData(result);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDataLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (selectedId === null) {
      setData(null);
      return;
    }
    void loadData(selectedId);
  }, [selectedId, loadData]);

  function openCreate() {
    setEditing(null);
    setFormName("");
    setFormDescription("");
    setFormWidgets(["uptime_summary", "open_incidents"]);
    setShowForm(true);
  }

  function openEdit(dashboard: CustomDashboard) {
    setEditing(dashboard);
    setFormName(dashboard.name);
    setFormDescription(dashboard.description ?? "");
    setFormWidgets(dashboard.widgets.map((w) => w.type));
    setShowForm(true);
  }

  function toggleWidgetType(type: DashboardWidgetType) {
    setFormWidgets((current) =>
      current.includes(type) ? current.filter((t) => t !== type) : [...current, type]
    );
  }

  async function submitForm() {
    const name = formName.trim();
    if (!name) return;
    setSaving(true);
    setError(null);
    try {
      const description = formDescription.trim() || null;
      if (editing) {
        // Keep the stored specs (incl. any monitor/group scoping) for types
        // that stay checked, drop unchecked ones, add newly checked types.
        const kept = editing.widgets.filter((w) => formWidgets.includes(w.type));
        const keptTypes = new Set(kept.map((w) => w.type));
        const added: DashboardWidget[] = formWidgets
          .filter((type) => !keptTypes.has(type))
          .map((type) => ({ type }));
        await api.patchDashboard(editing.id, {
          name,
          description,
          widgets: [...kept, ...added],
        });
      } else {
        await api.createDashboard({
          name,
          description,
          widgets: formWidgets.map((type) => ({ type })),
        });
      }
      setShowForm(false);
      await load();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setSaving(false);
    }
  }

  async function toggleShare(dashboard: CustomDashboard) {
    setError(null);
    try {
      await api.patchDashboard(dashboard.id, { is_public: !dashboard.is_public });
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  async function removeDashboard(dashboard: CustomDashboard) {
    if (!window.confirm(`Delete dashboard "${dashboard.name}"?`)) return;
    setError(null);
    try {
      await api.deleteDashboard(dashboard.id);
      if (selectedId === dashboard.id) {
        setSelectedId(null);
        setData(null);
      }
      await load();
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  function shareUrl(dashboard: CustomDashboard): string {
    return `${window.location.origin}/d/${dashboard.share_token}`;
  }

  async function copyShareLink(dashboard: CustomDashboard) {
    try {
      await navigator.clipboard.writeText(shareUrl(dashboard));
      setCopiedId(dashboard.id);
      window.setTimeout(() => setCopiedId(null), 1500);
    } catch {
      setError("Could not copy the link — clipboard access was denied.");
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Views</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Custom dashboards built from live widgets. Share a read-only view with
            anyone — no account needed.
          </p>
        </div>
        <button onClick={openCreate} className={primaryBtnCls}>
          <Plus className="h-4 w-4" /> New view
        </button>
      </div>

      {error ? (
        <div className="rounded-lg border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      ) : null}

      {loading && dashboards.length === 0 ? (
        <div className="flex justify-center py-16">
          <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
        </div>
      ) : dashboards.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-16 text-center">
          <LayoutGrid className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm text-zinc-400">No custom views yet.</p>
          <p className="mt-1 text-xs text-zinc-600">
            Create one to combine uptime, incidents, SLOs and groups on a single
            page.
          </p>
          <button onClick={openCreate} className={`${primaryBtnCls} mt-4`}>
            <Plus className="h-4 w-4" /> New view
          </button>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[300px_1fr]">
          {/* Dashboard list */}
          <div className="space-y-2">
            {dashboards.map((dashboard) => (
              <div
                key={dashboard.id}
                className={`rounded-xl border p-4 transition ${
                  selectedId === dashboard.id
                    ? "border-emerald-500/50 bg-zinc-900"
                    : "border-zinc-800 bg-zinc-900/60 hover:border-zinc-700"
                }`}
              >
                <button
                  onClick={() => setSelectedId(dashboard.id)}
                  className="w-full text-left"
                >
                  <p className="truncate text-sm font-medium text-zinc-100">
                    {dashboard.name}
                  </p>
                  {dashboard.description ? (
                    <p className="mt-0.5 truncate text-xs text-zinc-500">
                      {dashboard.description}
                    </p>
                  ) : null}
                  <p className="mt-1.5 text-[10px] uppercase tracking-wider text-zinc-600">
                    {dashboard.widgets.length} widget
                    {dashboard.widgets.length === 1 ? "" : "s"}
                    {dashboard.is_public ? " · public" : ""}
                  </p>
                </button>
                <div className="mt-3 flex items-center gap-1.5 border-t border-zinc-800 pt-3">
                  <button
                    onClick={() => void toggleShare(dashboard)}
                    className={iconBtnCls}
                    title={dashboard.is_public ? "Make private" : "Make public"}
                  >
                    <Share2 className="h-3.5 w-3.5" />
                  </button>
                  {dashboard.is_public ? (
                    <button
                      onClick={() => void copyShareLink(dashboard)}
                      className={iconBtnCls}
                      title="Copy share link"
                    >
                      {copiedId === dashboard.id ? (
                        <Check className="h-3.5 w-3.5 text-emerald-400" />
                      ) : (
                        <Copy className="h-3.5 w-3.5" />
                      )}
                    </button>
                  ) : null}
                  <button
                    onClick={() => openEdit(dashboard)}
                    className={iconBtnCls}
                    title="Edit view"
                  >
                    <Pencil className="h-3.5 w-3.5" />
                  </button>
                  <button
                    onClick={() => void removeDashboard(dashboard)}
                    className={`ml-auto ${iconBtnDangerCls}`}
                    title="Delete view"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
                {dashboard.is_public ? (
                  <p
                    className="mt-2 truncate text-[10px] text-zinc-600"
                    title={shareUrl(dashboard)}
                  >
                    {shareUrl(dashboard)}
                  </p>
                ) : null}
              </div>
            ))}
          </div>

          {/* Live widget pane */}
          <div>
            {selected === null ? (
              <p className="py-16 text-center text-sm text-zinc-500">
                Select a view to see its widgets.
              </p>
            ) : (
              <div className="space-y-4">
                <div className="flex items-center justify-between gap-4">
                  <div className="min-w-0">
                    <h2 className="truncate text-sm font-semibold text-zinc-200">
                      {selected.name}
                    </h2>
                    {data ? (
                      <p className="text-xs text-zinc-600">
                        Updated {fmtDateTime(data.generated_at)}
                      </p>
                    ) : null}
                  </div>
                  <button
                    onClick={() => void loadData(selected.id)}
                    disabled={dataLoading}
                    className={secondaryBtnCls}
                  >
                    <RefreshCw
                      className={`h-3.5 w-3.5 ${dataLoading ? "animate-spin" : ""}`}
                    />
                    Refresh
                  </button>
                </div>
                {data && data.dashboard_id === selected.id ? (
                  <WidgetGrid
                    widgets={data.widgets}
                    emptyText="This view has no widgets yet — edit it to add some."
                  />
                ) : (
                  <div className="flex justify-center py-16">
                    <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {showForm ? (
        <Modal
          title={editing ? "Edit view" : "New view"}
          onClose={() => setShowForm(false)}
        >
          <div className="space-y-4">
            <div>
              <label className={labelCls}>Name</label>
              <input
                className={inputCls}
                value={formName}
                onChange={(e) => setFormName(e.target.value)}
                maxLength={120}
                placeholder="Ops overview"
              />
            </div>
            <div>
              <label className={labelCls}>Description (optional)</label>
              <input
                className={inputCls}
                value={formDescription}
                onChange={(e) => setFormDescription(e.target.value)}
                maxLength={500}
                placeholder="What is this view for?"
              />
            </div>
            <div>
              <label className={labelCls}>Widgets</label>
              <div className="space-y-2">
                {WIDGET_OPTIONS.map((option) => (
                  <label
                    key={option.type}
                    className="flex cursor-pointer items-start gap-3 rounded-lg border border-zinc-800 bg-zinc-950/60 px-3 py-2.5"
                  >
                    <input
                      type="checkbox"
                      checked={formWidgets.includes(option.type)}
                      onChange={() => toggleWidgetType(option.type)}
                      className="mt-0.5 h-4 w-4 accent-emerald-500"
                    />
                    <span>
                      <span className="block text-sm text-zinc-100">
                        {option.label}
                      </span>
                      <span className="block text-xs text-zinc-500">
                        {option.hint}
                      </span>
                    </span>
                  </label>
                ))}
              </div>
            </div>
            <div className="flex justify-end gap-2 pt-1">
              <button
                onClick={() => setShowForm(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button
                onClick={() => void submitForm()}
                disabled={saving || !formName.trim()}
                className={primaryBtnCls}
              >
                {saving ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                {editing ? "Save changes" : "Create view"}
              </button>
            </div>
          </div>
        </Modal>
      ) : null}
    </div>
  );
}