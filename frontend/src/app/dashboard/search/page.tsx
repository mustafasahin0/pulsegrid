"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import {
  Activity,
  AlertTriangle,
  Boxes,
  Bookmark,
  Loader2,
  Play,
  Rocket,
  Search,
  SearchX,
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
import { CopilotCommandBar } from "@/components/copilot-command-bar";
import { parseIso } from "@/lib/time";
import type {
  GlobalSearchResponse,
  SavedSearch,
  SearchEntityType,
  SearchResultItem,
} from "@/lib/types";

/** Display order + labels + links for the five searchable entity types. */
const TYPE_META: Record<
  SearchEntityType,
  { label: string; href: string; icon: typeof Activity }
> = {
  monitors: { label: "Monitors", href: "/dashboard", icon: Activity },
  incidents: { label: "Incidents", href: "/dashboard/incidents", icon: AlertTriangle },
  services: { label: "Services", href: "/dashboard/services", icon: Boxes },
  runbooks: { label: "Runbooks", href: "/dashboard/runbooks", icon: Bookmark },
  deployments: {
    label: "Deployments",
    href: "/dashboard/deployments",
    icon: Rocket,
  },
};

const ALL_TYPES = Object.keys(TYPE_META) as SearchEntityType[];

function fmtDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  try {
    return parseIso(value).toLocaleString();
  } catch {
    return value;
  }
}

/** Severity / status pill — incidents carry a severity, monitors &
 *  deployments a status; everything else gets a neutral dot. */
function badgeCls(kind: "severity" | "status", value: string): string {
  if (kind === "severity") {
    switch (value) {
      case "critical":
        return "bg-rose-500/10 text-rose-400";
      case "major":
        return "bg-amber-500/10 text-amber-400";
      case "minor":
        return "bg-sky-500/10 text-sky-400";
      default:
        return "bg-zinc-800 text-zinc-400";
    }
  }
  switch (value) {
    case "up":
    case "succeeded":
    case "resolved":
      return "bg-emerald-500/10 text-emerald-400";
    case "down":
    case "failed":
      return "bg-rose-500/10 text-rose-400";
    case "degraded":
    case "in_progress":
    case "rolled_back":
      return "bg-amber-500/10 text-amber-400";
    default:
      return "bg-zinc-800 text-zinc-400";
  }
}

function ResultRow({ item, type }: { item: SearchResultItem; type: SearchEntityType }) {
  const meta = TYPE_META[type];
  return (
    <Link
      href={meta.href}
      className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900/60 px-4 py-3 transition hover:border-zinc-700 hover:bg-zinc-900"
    >
      <div className="min-w-0 flex-1">
        <div className="flex items-center gap-2">
          <span className="truncate text-sm font-medium text-zinc-100">
            {item.title}
          </span>
          {item.severity && (
            <span
              className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${badgeCls("severity", item.severity)}`}
            >
              {item.severity}
            </span>
          )}
          {item.status && (
            <span
              className={`shrink-0 rounded-full px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide ${badgeCls("status", item.status)}`}
            >
              {item.status}
            </span>
          )}
        </div>
        {(item.subtitle || item.timestamp) && (
          <div className="mt-0.5 flex items-center gap-2 text-xs text-zinc-500">
            {item.subtitle && <span className="truncate">{item.subtitle}</span>}
            {item.timestamp && (
              <span className="shrink-0">{fmtDateTime(item.timestamp)}</span>
            )}
          </div>
        )}
      </div>
    </Link>
  );
}

export default function SearchPage() {
  const [input, setInput] = useState("");
  const [submitted, setSubmitted] = useState<string | null>(null);
  const [types, setTypes] = useState<SearchEntityType[]>([]);
  const [results, setResults] = useState<GlobalSearchResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [saved, setSaved] = useState<SavedSearch[]>([]);
  const [saveOpen, setSaveOpen] = useState(false);
  const [saveName, setSaveName] = useState("");
  const [saveBusy, setSaveBusy] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  // M7 R1: manual saved-search writes are deprecated behind the
  // effective ai_first_ui flag. Reads (list + run) stay visible.
  const [deprecated, setDeprecated] = useState(false);

  const loadSaved = useCallback(async () => {
    // Resolve the deprecation flag before loading rows so the write
    // controls never flash before the notice appears.
    try {
      setDeprecated(isAiFirstUiEnabled(await api.getAiSettings()));
    } catch {
      // Settings fetch failure fails open: keep the legacy controls.
      setDeprecated(false);
    }
    try {
      setSaved(await api.listSavedSearches());
    } catch {
      // A failed saved-queries fetch shouldn't block the search itself.
    }
  }, []);

  useEffect(() => {
    void loadSaved();
  }, [loadSaved]);

  const runSearch = useCallback(
    async (q: string, selectedTypes: SearchEntityType[]) => {
      const trimmed = q.trim();
      if (!trimmed) {
        setError("Enter a search query first.");
        return;
      }
      setLoading(true);
      setError(null);
      setSubmitted(trimmed);
      try {
        const body = await api.globalSearch(
          trimmed,
          selectedTypes.length ? selectedTypes : undefined,
        );
        setResults(body);
      } catch (err) {
        setError(errorMessage(err));
        setResults(null);
      } finally {
        setLoading(false);
      }
    },
    [],
  );

  /** Toggling a type chip re-runs the current search when there is one. */
  const toggleType = (type: SearchEntityType) => {
    const next = types.includes(type)
      ? types.filter((t) => t !== type)
      : [...types, type];
    setTypes(next);
    if (submitted) void runSearch(submitted, next);
  };

  const runSaved = (s: SavedSearch) => {
    setInput(s.query);
    setTypes(s.entity_types);
    void runSearch(s.query, s.entity_types);
  };

  const deleteSaved = async (id: number) => {
    setDeletingId(id);
    try {
      await api.deleteSavedSearch(id);
      await loadSaved();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setDeletingId(null);
    }
  };

  const submitSave = async () => {
    const name = saveName.trim();
    if (!name || !submitted) return;
    setSaveBusy(true);
    setSaveError(null);
    try {
      await api.createSavedSearch({
        name,
        query: submitted,
        // No chips selected → let the backend apply its default set.
        entity_types: types.length ? types : undefined,
      });
      setSaveOpen(false);
      setSaveName("");
      await loadSaved();
    } catch (err) {
      setSaveError(errorMessage(err));
    } finally {
      setSaveBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-semibold tracking-tight text-zinc-100">
            Global Search
          </h1>
          <p className="mt-1 text-sm text-zinc-500">
            Search monitors, incidents, services, runbooks and deployments —
            {deprecated
              ? " ask the copilot in natural language for the fastest path."
              : " and save queries for later."}
          </p>
        </div>
      </div>

      {deprecated && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">Saved searches are deprecated for manual writes.</p>
          <p className="mt-2 text-amber-100/80">
            Searches are now run in natural language through the copilot —
            use the command bar below or ask the copilot on the dashboard
            instead of saving or deleting queries manually. Search itself
            is unchanged, and existing saved queries remain readable and
            runnable until the API is removed — no data is deleted by
            this change.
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
      )}

      {error && (
        <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-4 py-3 text-sm text-rose-300">
          {error}
        </div>
      )}

      <CopilotCommandBar onExecuted={(result) => {
        if (result.kind === "search" && result.query) {
          setInput(result.query);
          void runSearch(result.query, types);
        }
      }} />

      {/* Search bar + type filter toggles */}
      <div className="space-y-3">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void runSearch(input, types);
          }}
          className="flex gap-2"
        >
          <div className="relative flex-1">
            <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-zinc-500" />
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Search everything… (name, URL, title, version, commit…)"
              className={`${inputCls} pl-9`}
              data-testid="search-input"
            />
          </div>
          <button
            type="submit"
            disabled={loading || !input.trim()}
            className={primaryBtnCls}
          >
            {loading ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Search className="h-4 w-4" />
            )}
            Search
          </button>
          {!deprecated && (
            <button
              type="button"
              onClick={() => {
                setSaveOpen(true);
                setSaveError(null);
              }}
              disabled={!submitted}
              className={secondaryBtnCls}
              title={submitted ? "Save the current query" : "Run a search first"}
            >
              <Bookmark className="h-4 w-4" />
              Save query
            </button>
          )}
        </form>
        <div className="flex flex-wrap gap-2">
          {ALL_TYPES.map((type) => {
            const active = types.includes(type);
            const Icon = TYPE_META[type].icon;
            return (
              <button
                key={type}
                type="button"
                onClick={() => toggleType(type)}
                className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-medium transition ${
                  active
                    ? "border-emerald-500/50 bg-emerald-500/10 text-emerald-300"
                    : "border-zinc-700 bg-zinc-900 text-zinc-400 hover:border-zinc-600 hover:text-zinc-200"
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {TYPE_META[type].label}
              </button>
            );
          })}
          {types.length > 0 && (
            <button
              type="button"
              onClick={() => {
                setTypes([]);
                if (submitted) void runSearch(submitted, []);
              }}
              className="rounded-full px-3 py-1 text-xs text-zinc-500 transition hover:text-zinc-300"
            >
              Clear filters
            </button>
          )}
        </div>
      </div>

      {/* Grouped results */}
      {loading && (
        <div className="flex justify-center py-10">
          <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
        </div>
      )}

      {!loading && results && (
        <div className="space-y-5">
          <p className="text-xs uppercase tracking-wider text-zinc-500">
            {results.total} {results.total === 1 ? "match" : "matches"} for “
            {results.query}”
          </p>
          {results.total === 0 && (
            <div className="flex flex-col items-center gap-2 rounded-lg border border-zinc-800 bg-zinc-900/60 py-10 text-zinc-500">
              <SearchX className="h-6 w-6" />
              <p className="text-sm">No matches — try a different query.</p>
            </div>
          )}
          {ALL_TYPES.filter((t) => results.results[t]).map((type) => {
            const group = results.results[type]!;
            const meta = TYPE_META[type];
            const Icon = meta.icon;
            return (
              <section key={type} className="space-y-2">
                <div className="flex items-center gap-2 text-sm font-medium text-zinc-300">
                  <Icon className="h-4 w-4 text-zinc-500" />
                  {meta.label}
                  <span className="rounded-full bg-zinc-800 px-2 py-0.5 text-[10px] font-semibold text-zinc-400">
                    {group.count}
                  </span>
                </div>
                <div className="space-y-2">
                  {group.items.map((item) => (
                    <ResultRow key={`${type}-${item.id}`} item={item} type={type} />
                  ))}
                </div>
              </section>
            );
          })}
        </div>
      )}

      {!loading && !results && !error && (
        <div className="rounded-lg border border-zinc-800 bg-zinc-900/60 px-4 py-8 text-center text-sm text-zinc-500">
          Type a query above to search across your whole workspace.
        </div>
      )}

      {/* Saved queries */}
      <section className="space-y-3 border-t border-zinc-800 pt-6">
        <h2 className="text-sm font-semibold text-zinc-200">Saved queries</h2>
        {saved.length === 0 ? (
          <p className="text-sm text-zinc-500">
            {deprecated
              ? "No saved queries — ask the copilot in natural language instead."
              : "Nothing saved yet — run a search and hit “Save query”."}
          </p>
        ) : (
          <div className="space-y-2">
            {saved.map((s) => (
              <div
                key={s.id}
                className="flex items-center gap-3 rounded-lg border border-zinc-800 bg-zinc-900/60 px-4 py-3"
              >
                <div className="min-w-0 flex-1">
                  <div className="truncate text-sm font-medium text-zinc-100">
                    {s.name}
                  </div>
                  <div className="mt-0.5 flex flex-wrap items-center gap-1.5 text-xs text-zinc-500">
                    <span className="truncate font-mono">{s.query}</span>
                    {s.entity_types.map((t) => (
                      <span
                        key={t}
                        className="rounded-full bg-zinc-800 px-2 py-0.5 text-[10px] text-zinc-400"
                      >
                        {TYPE_META[t]?.label ?? t}
                      </span>
                    ))}
                  </div>
                </div>
                <button
                  type="button"
                  onClick={() => runSaved(s)}
                  className={secondaryBtnCls}
                  title="Run this saved query"
                >
                  <Play className="h-3.5 w-3.5" />
                  Run
                </button>
                {!deprecated && (
                  <button
                    type="button"
                    onClick={() => void deleteSaved(s.id)}
                    disabled={deletingId === s.id}
                    className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-800 px-2.5 py-1 text-xs font-medium text-zinc-500 transition hover:border-rose-500/40 hover:text-rose-400 disabled:opacity-50"
                    title="Delete this saved query"
                  >
                    {deletingId === s.id ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Trash2 className="h-3.5 w-3.5" />
                    )}
                  </button>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Save-current-query modal */}
      {saveOpen && !deprecated && (
        <Modal title="Save current query" onClose={() => setSaveOpen(false)}>
          <div className="space-y-4">
            <div>
              <label className={labelCls} htmlFor="save-name">
                Name
              </label>
              <input
                id="save-name"
                value={saveName}
                onChange={(e) => setSaveName(e.target.value)}
                placeholder="e.g. Payment incidents"
                className={inputCls}
                autoFocus
              />
            </div>
            <p className="text-xs text-zinc-500">
              Saves “{submitted}”
              {types.length
                ? ` across ${types.map((t) => TYPE_META[t].label).join(", ")}`
                : " across the default entity types"}
              .
            </p>
            {saveError && <p className="text-sm text-rose-400">{saveError}</p>}
            <div className="flex justify-end gap-2">
              <button
                type="button"
                onClick={() => setSaveOpen(false)}
                className={secondaryBtnCls}
              >
                Cancel
              </button>
              <button
                type="button"
                onClick={() => void submitSave()}
                disabled={saveBusy || !saveName.trim()}
                className={primaryBtnCls}
              >
                {saveBusy && <Loader2 className="h-4 w-4 animate-spin" />}
                Save
              </button>
            </div>
          </div>
        </Modal>
      )}
    </div>
  );
}