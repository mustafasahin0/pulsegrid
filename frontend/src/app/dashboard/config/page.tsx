"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Check,
  ClipboardPaste,
  Clock,
  Copy,
  Download,
  FileJson,
  History,
  Loader2,
  MonitorCheck,
  RotateCw,
  Sparkles,
  Target,
  Upload,
} from "lucide-react";

import { KpiCard } from "@/components/kpi-card";
import {
  inputCls,
  labelCls,
  primaryBtnCls,
  secondaryBtnCls,
} from "@/components/modal";
import { api, errorMessage } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type {
  AiConfigDiffRead,
  ConfigExport,
  ConfigImportItem,
  ConfigImportResult,
  ConfigMonitor,
  ConfigSnapshot,
  ConfigSlo,
  MeResponse,
} from "@/lib/types";

function fmtDateTime(value: string | null): string {
  if (!value) return "—";
  try {
    return parseIso(value).toLocaleString();
  } catch {
    return value;
  }
}

/** Import action → badge classes. */
function actionCls(action: ConfigImportItem["action"]): string {
  switch (action) {
    case "create":
      return "bg-emerald-500/10 text-emerald-400";
    case "update":
      return "bg-sky-500/10 text-sky-400";
    case "error":
      return "bg-rose-500/10 text-rose-400";
    default:
      return "bg-zinc-800 text-zinc-400";
  }
}

const SNAPSHOT_PAGE_SIZE = 25;

function actionLabel(action: ConfigImportItem["action"]): string {
  return action.charAt(0).toUpperCase() + action.slice(1);
}

export default function ConfigAsCodePage() {
  const [me, setMe] = useState<MeResponse | null>(null);
  const [exportDoc, setExportDoc] = useState<ConfigExport | null>(null);
  const [snapshots, setSnapshots] = useState<ConfigSnapshot[]>([]);
  const [snapshotTotal, setSnapshotTotal] = useState(0);
  const [snapshotOffset, setSnapshotOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  // Import form state.
  const [importName, setImportName] = useState("");
  const [importJson, setImportJson] = useState("");
  const [importResult, setImportResult] = useState<ConfigImportResult | null>(
    null
  );
  // AI config diff state — proposals preview exactly what changes and
  // nothing applies until explicitly confirmed.
  const [diffPrompt, setDiffPrompt] = useState("");
  const [diffProposal, setDiffProposal] = useState<AiConfigDiffRead | null>(null);
  const [diffBusy, setDiffBusy] = useState(false);
  const [diffError, setDiffError] = useState<string | null>(null);

  // Only owners/admins may import (backend 403s members, even dry runs).
  const isWriter = me?.role === "owner" || me?.role === "admin";

  const refresh = useCallback(async () => {
    const [doc, resp] = await Promise.all([
      api.exportConfig(),
      api.listConfigSnapshots({ limit: SNAPSHOT_PAGE_SIZE, offset: 0 }),
    ]);
    setExportDoc(doc);
    setSnapshots(resp.items);
    setSnapshotTotal(resp.total);
    setSnapshotOffset(0);
  }, []);

  useEffect(() => {
    let cancelled = false;
    Promise.all([
      api.me(),
      api.exportConfig(),
      api.listConfigSnapshots({ limit: SNAPSHOT_PAGE_SIZE, offset: 0 }),
    ])
      .then(([meResp, doc, resp]) => {
        if (cancelled) return;
        setMe(meResp);
        setExportDoc(doc);
        setSnapshots(resp.items);
        setSnapshotTotal(resp.total);
      })
      .catch((err) => {
        if (!cancelled) setError(errorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function reExport() {
    setBusy(true);
    setError(null);
    try {
      await refresh();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function copyExport() {
    if (!exportDoc) return;
    try {
      await navigator.clipboard.writeText(JSON.stringify(exportDoc, null, 2));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  function downloadExport() {
    if (!exportDoc) return;
    const blob = new Blob([JSON.stringify(exportDoc, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `pulsegrid-config-${new Date()
      .toISOString()
      .slice(0, 10)}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
  }

  /** Feed a JSON string (export doc or snapshot payload) into the import box. */
  function loadIntoImport(json: string) {
    setImportJson(json);
    setImportResult(null);
    setError(null);
  }

  /** Load a specific page of snapshot history (pagination). */
  async function loadSnapshotsPage(offset: number) {
    try {
      const resp = await api.listConfigSnapshots({
        limit: SNAPSHOT_PAGE_SIZE,
        offset,
      });
      setSnapshots(resp.items);
      setSnapshotTotal(resp.total);
      // Commit the offset only once the page is actually on screen, so a
      // rejected fetch leaves the pager describing the page still shown
      // instead of advancing past rows that were never loaded (#399).
      setSnapshotOffset(offset);
    } catch (err) {
      setError(errorMessage(err));
    }
  }

  /**
   * Run an import (preview or apply). Accepts a full export document or a
   * bare {monitors, slos} object — anything else is a client-side error.
   */
  async function runImport(dryRun: boolean) {
    const name = importName.trim();
    if (!name) {
      setError("Snapshot name is required.");
      return;
    }
    let parsed: unknown;
    try {
      parsed = JSON.parse(importJson);
    } catch {
      setError("Import document is not valid JSON.");
      return;
    }
    if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
      setError("Import document must be a JSON object with monitors and/or slos.");
      return;
    }
    const doc = parsed as { monitors?: unknown; slos?: unknown };
    const monitors = Array.isArray(doc.monitors) ? doc.monitors : [];
    const slos = Array.isArray(doc.slos) ? doc.slos : [];
    if (monitors.length === 0 && slos.length === 0) {
      setError("Document contains no monitors or slos to import.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const result = await api.importConfig({
        name,
        dry_run: dryRun,
        monitors: monitors as Partial<ConfigMonitor>[],
        slos: slos as Partial<ConfigSlo>[],
      });
      setImportResult(result);
      if (!dryRun) {
        // The apply changed the config and added history — re-sync both.
        await refresh();
      }
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  async function proposeDiff() {
    const prompt = diffPrompt.trim();
    if (!prompt) {
      setDiffError("Describe the change in plain language first.");
      return;
    }
    setDiffBusy(true);
    setDiffError(null);
    try {
      setDiffProposal(await api.createAiConfigDiff(prompt));
    } catch (err) {
      setDiffError(errorMessage(err));
    } finally {
      setDiffBusy(false);
    }
  }

  async function applyDiff() {
    if (!diffProposal) return;
    setDiffBusy(true);
    setDiffError(null);
    try {
      setDiffProposal(await api.applyAiConfigDiff(diffProposal.id));
      await refresh();
    } catch (err) {
      setDiffError(errorMessage(err));
    } finally {
      setDiffBusy(false);
    }
  }

  async function discardDiff() {
    if (!diffProposal) return;
    setDiffBusy(true);
    setDiffError(null);
    try {
      await api.discardAiConfigDiff(diffProposal.id);
      setDiffProposal(null);
      setDiffPrompt("");
    } catch (err) {
      setDiffError(errorMessage(err));
    } finally {
      setDiffBusy(false);
    }
  }

  function fmtDiffValue(v: unknown): string {
    if (v === null || v === undefined) return "—";
    if (typeof v === "string") return v;
    return JSON.stringify(v);
  }

  const counts = importResult
    ? importResult.items.reduce(
        (acc, item) => {
          acc[item.action] += 1;
          return acc;
        },
        { create: 0, update: 0, unchanged: 0, error: 0 }
      )
    : null;

  return (
    <div className="space-y-6">
      <div className="flex items-start justify-between gap-4">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">
            Config as Code
          </h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Export your monitors and SLOs as a portable JSON document,
            preview or apply imports idempotently, and keep a snapshot
            history of every applied config.
          </p>
        </div>
        <button
          onClick={() => void reExport()}
          disabled={busy || loading}
          className={secondaryBtnCls}
        >
          {busy ? (
            <Loader2 className="h-4 w-4 animate-spin" />
          ) : (
            <RotateCw className="h-4 w-4" />
          )}
          Refresh
        </button>
      </div>

      {error ? (
        <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-400">
          {error}
        </p>
      ) : null}

      {/* KPI summary */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <KpiCard
          label="Monitors"
          value={String(exportDoc?.monitors.length ?? 0)}
          sub="in current config"
          icon={MonitorCheck}
          accent="text-emerald-400"
        />
        <KpiCard
          label="SLOs"
          value={String(exportDoc?.slos.length ?? 0)}
          sub="availability targets"
          icon={Target}
          accent="text-sky-400"
        />
        <KpiCard
          label="Snapshots"
          value={String(snapshotTotal)}
          sub="applied imports recorded"
          icon={History}
          accent="text-emerald-400"
        />
        <KpiCard
          label="Last Apply"
          value={fmtDateTime(snapshots[0]?.created_at ?? null)}
          sub={snapshots[0]?.name}
          icon={Clock}
          accent="text-zinc-400"
        />
      </div>

      {/* Export */}
      <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <FileJson className="h-4 w-4 text-emerald-400" />
            <div>
              <p className="text-sm font-medium text-zinc-100">Export</p>
              <p className="text-xs text-zinc-500">
                Configuration only — no ids, no runtime state. Copy it,
                download it, or feed it straight back into an import.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <button
              onClick={() => void copyExport()}
              disabled={!exportDoc}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
            >
              {copied ? (
                <Check className="h-3.5 w-3.5 text-emerald-400" />
              ) : (
                <Copy className="h-3.5 w-3.5" />
              )}
              {copied ? "Copied" : "Copy"}
            </button>
            <button
              onClick={downloadExport}
              disabled={!exportDoc}
              className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
            >
              <Download className="h-3.5 w-3.5" />
              Download
            </button>
            <button
              onClick={() =>
                exportDoc && loadIntoImport(JSON.stringify(exportDoc, null, 2))
              }
              disabled={!exportDoc || !isWriter}
              className="inline-flex items-center gap-1.5 rounded-lg border border-emerald-500/40 px-2.5 py-1 text-xs font-medium text-emerald-400 transition hover:border-emerald-500/60 hover:text-emerald-300 disabled:opacity-50"
            >
              <ClipboardPaste className="h-3.5 w-3.5" />
              Use as import base
            </button>
          </div>
        </div>
        {loading ? (
          <div className="mt-4 flex items-center gap-2 py-6 text-sm text-zinc-500">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading config…
          </div>
        ) : exportDoc ? (
          <pre className="mt-4 max-h-80 overflow-auto rounded-lg border border-zinc-800 bg-zinc-950 p-4 text-xs leading-relaxed text-zinc-300">
            {JSON.stringify(exportDoc, null, 2)}
          </pre>
        ) : (
          <p className="mt-4 py-6 text-center text-sm text-zinc-500">
            No config available.
          </p>
        )}
      </div>

      {/* AI config diff — owner/admin only; proposals never auto-apply */}
      {isWriter && !loading ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Sparkles className="h-4 w-4 text-violet-400" />
            <div>
              <p className="text-sm font-medium text-zinc-100">
                AI config change
              </p>
              <p className="text-xs text-zinc-500">
                Describe a change in plain language. You will see exactly
                what changes before anything is applied. Secrets are never
                proposed or changed by a diff.
              </p>
            </div>
          </div>
          <div className="mt-4 flex gap-2">
            <input
              className={`${inputCls} flex-1`}
              value={diffPrompt}
              onChange={(e) => setDiffPrompt(e.target.value)}
              placeholder='e.g. Set the api monitor interval to 120 seconds'
              maxLength={1000}
            />
            <button
              onClick={() => void proposeDiff()}
              disabled={diffBusy}
              className={primaryBtnCls}
            >
              {diffBusy ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              Propose diff
            </button>
          </div>
          {diffError ? (
            <p className="mt-3 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
              {diffError}
            </p>
          ) : null}
          {diffProposal ? (
            <div className="mt-4">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="rounded-full border border-zinc-700 bg-zinc-800/60 px-2 py-0.5 font-semibold text-zinc-300">
                  {diffProposal.status}
                </span>
                {diffProposal.fallback ? (
                  <span className="rounded-full border border-amber-500/30 bg-amber-500/10 px-2 py-0.5 font-semibold text-amber-400">
                    deterministic fallback
                  </span>
                ) : null}
              </div>
              {diffProposal.hint ? (
                <p className="mt-2 text-xs text-amber-400">{diffProposal.hint}</p>
              ) : null}
              {diffProposal.preview.length === 0 ? (
                <p className="mt-3 text-sm text-zinc-500">
                  No changes could be derived from this prompt. Try naming a
                  monitor and a field (interval, timeout, expected status,
                  pause/enable).
                </p>
              ) : (
                <div className="mt-3 overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead>
                      <tr className="text-xs uppercase tracking-wide text-zinc-500">
                        <th className="py-1.5 pr-3">Type</th>
                        <th className="py-1.5 pr-3">Name</th>
                        <th className="py-1.5 pr-3">Field</th>
                        <th className="py-1.5 pr-3">Before</th>
                        <th className="py-1.5 pr-3">After</th>
                      </tr>
                    </thead>
                    <tbody>
                      {diffProposal.preview.map((entry, i) => (
                        <tr
                          key={`${entry.kind}-${entry.name}-${entry.field}-${i}`}
                          className="border-t border-zinc-800"
                        >
                          <td className="py-1.5 pr-3 text-zinc-400">{entry.kind}</td>
                          <td className="py-1.5 pr-3 text-zinc-200">{entry.name}</td>
                          <td className="py-1.5 pr-3 font-mono text-xs text-zinc-400">
                            {entry.field}
                          </td>
                          <td className="py-1.5 pr-3 text-zinc-400">
                            {fmtDiffValue(entry.before)}
                          </td>
                          <td className="py-1.5 pr-3 text-emerald-400">
                            {fmtDiffValue(entry.after)}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
              {diffProposal.status === "draft" &&
              diffProposal.preview.length > 0 ? (
                <div className="mt-4 flex gap-2">
                  <button
                    onClick={() => void applyDiff()}
                    disabled={diffBusy}
                    className={primaryBtnCls}
                  >
                    {diffBusy ? (
                      <Loader2 className="h-4 w-4 animate-spin" />
                    ) : (
                      <Check className="h-4 w-4" />
                    )}
                    Apply diff
                  </button>
                  <button
                    onClick={() => void discardDiff()}
                    disabled={diffBusy}
                    className={secondaryBtnCls}
                  >
                    Discard
                  </button>
                </div>
              ) : null}
            </div>
          ) : null}
        </div>
      ) : null}

      {/* Import — owner/admin only (the backend 403s members) */}
      {isWriter && !loading ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
          <div className="flex items-center gap-2.5">
            <Upload className="h-4 w-4 text-sky-400" />
            <div>
              <p className="text-sm font-medium text-zinc-100">Import</p>
              <p className="text-xs text-zinc-500">
                Upserts by name — monitors by name, SLOs by monitor + name.
                Dry run previews without writing; apply is idempotent and
                records a snapshot.
              </p>
            </div>
          </div>
          <div className="mt-4 space-y-4">
            <div>
              <label className={labelCls} htmlFor="import-name">
                Snapshot name
              </label>
              <input
                id="import-name"
                type="text"
                maxLength={120}
                value={importName}
                onChange={(e) => setImportName(e.target.value)}
                placeholder="e.g. prod config 2026-12-07"
                className={inputCls}
              />
            </div>
            <div>
              <label className={labelCls} htmlFor="import-json">
                Config document (JSON)
              </label>
              <textarea
                id="import-json"
                rows={10}
                value={importJson}
                onChange={(e) => setImportJson(e.target.value)}
                placeholder='{
  "monitors": [
    { "name": "API", "url": "https://api.example.com/health" }
  ],
  "slos": [
    { "monitor": "API", "name": "99.9 availability", "target_pct": 99.9 }
  ]
}'
                className={`${inputCls} font-mono text-xs`}
              />
            </div>
            <div className="flex items-center gap-2">
              <button
                onClick={() => void runImport(true)}
                disabled={busy}
                className={secondaryBtnCls}
              >
                {busy ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <History className="h-4 w-4" />
                )}
                Dry run
              </button>
              <button
                onClick={() => void runImport(false)}
                disabled={busy}
                className={primaryBtnCls}
              >
                {busy ? (
                  <Loader2 className="h-4 w-4 animate-spin" />
                ) : (
                  <Upload className="h-4 w-4" />
                )}
                Apply
              </button>
            </div>

            {/* Preview / result feedback */}
            {importResult && counts ? (
              <div className="rounded-lg border border-zinc-800 bg-zinc-950 p-4">
                <div className="flex flex-wrap items-center gap-2">
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                      importResult.dry_run
                        ? "bg-sky-500/10 text-sky-400"
                        : "bg-emerald-500/10 text-emerald-400"
                    }`}
                  >
                    {importResult.dry_run ? "Preview only" : "Applied"}
                  </span>
                  <p className="text-xs text-zinc-400">
                    {counts.create} created · {counts.update} updated ·{" "}
                    {counts.unchanged} unchanged · {counts.error} skipped
                  </p>
                  {importResult.snapshot_id != null ? (
                    <p className="text-xs text-zinc-500">
                      Snapshot #{importResult.snapshot_id} recorded
                    </p>
                  ) : null}
                </div>
                {importResult.dry_run ? (
                  <p className="mt-2 text-xs text-zinc-500">
                    Nothing was written — press Apply to make these changes
                    live.
                  </p>
                ) : null}
                <ul className="mt-3 space-y-1.5">
                  {importResult.items.map((item, idx) => (
                    <li
                      key={`${item.kind}-${item.name}-${idx}`}
                      className="flex flex-wrap items-center gap-2 text-xs"
                    >
                      <span className="rounded bg-zinc-800 px-1.5 py-0.5 font-medium uppercase text-zinc-500">
                        {item.kind}
                      </span>
                      <span className="font-medium text-zinc-200">
                        {item.name}
                      </span>
                      <span
                        className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${actionCls(
                          item.action
                        )}`}
                      >
                        {actionLabel(item.action)}
                      </span>
                      {item.detail ? (
                        <span className="text-rose-400">{item.detail}</span>
                      ) : null}
                    </li>
                  ))}
                </ul>
              </div>
            ) : null}
          </div>
        </div>
      ) : null}

      {/* Snapshot history */}
      <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-5 py-4">
        <div className="flex items-center gap-2.5">
          <History className="h-4 w-4 text-zinc-400" />
          <div>
            <p className="text-sm font-medium text-zinc-100">
              Snapshot history
            </p>
            <p className="text-xs text-zinc-500">
              {snapshotTotal} applied {snapshotTotal === 1 ? "import" : "imports"},
              newest first — payloads are re-importable as-is.
            </p>
          </div>
        </div>
        {loading ? (
          <div className="mt-4 flex items-center gap-2 py-6 text-sm text-zinc-500">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading snapshots…
          </div>
        ) : snapshots.length === 0 ? (
          <div className="mt-4 py-10 text-center">
            <FileJson className="mx-auto h-8 w-8 text-zinc-700" />
            <p className="mt-3 text-sm font-medium text-zinc-300">
              No snapshots yet
            </p>
            <p className="mt-1 text-sm text-zinc-500">
              Applied imports are recorded here as re-importable history.
            </p>
          </div>
        ) : (
          <ul className="mt-4 space-y-2">
            {snapshots.map((snap) => (
              <li
                key={snap.id}
                className="flex flex-wrap items-center justify-between gap-3 rounded-lg border border-zinc-800 bg-zinc-950 px-4 py-3"
              >
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <p className="truncate text-sm font-medium text-zinc-100">
                      {snap.name}
                    </p>
                    <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-[11px] font-medium uppercase text-zinc-400">
                      {snap.format}
                    </span>
                  </div>
                  <p className="mt-0.5 text-xs text-zinc-500">
                    {snap.monitors_count} monitors · {snap.slos_count} SLOs ·{" "}
                    {fmtDateTime(snap.created_at)}
                    {snap.created_by_id != null &&
                    me?.user.id === snap.created_by_id
                      ? " · by you"
                      : ""}
                  </p>
                </div>
                {isWriter ? (
                  <button
                    onClick={() =>
                      loadIntoImport(
                        JSON.stringify(JSON.parse(snap.payload_json), null, 2)
                      )
                    }
                    disabled={busy}
                    className="inline-flex shrink-0 items-center gap-1.5 rounded-lg border border-zinc-700 px-2.5 py-1 text-xs font-medium text-zinc-300 transition hover:border-zinc-600 hover:text-zinc-100 disabled:opacity-50"
                  >
                    <ClipboardPaste className="h-3.5 w-3.5" />
                    Load into import
                  </button>
                ) : null}
              </li>
            ))}
          </ul>
        )}
        {snapshotTotal > SNAPSHOT_PAGE_SIZE && !loading ? (
          <div className="mt-4 flex items-center justify-between">
            <p className="text-xs text-zinc-600">
              {snapshotTotal} {snapshotTotal === 1 ? "snapshot" : "snapshots"}
            </p>
            <div className="flex gap-2">
              <button
                disabled={snapshotOffset === 0}
                onClick={() =>
                  loadSnapshotsPage(Math.max(0, snapshotOffset - SNAPSHOT_PAGE_SIZE))
                }
                className={`${secondaryBtnCls} disabled:cursor-not-allowed disabled:opacity-50`}
              >
                Prev
              </button>
              <button
                disabled={
                  snapshotOffset + SNAPSHOT_PAGE_SIZE >= snapshotTotal
                }
                onClick={() =>
                  loadSnapshotsPage(snapshotOffset + SNAPSHOT_PAGE_SIZE)
                }
                className={`${secondaryBtnCls} disabled:cursor-not-allowed disabled:opacity-50`}
              >
                Next
              </button>
            </div>
          </div>
        ) : null}
      </div>
    </div>
  );
}