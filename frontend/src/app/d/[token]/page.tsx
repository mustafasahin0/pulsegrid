"use client";

import { useEffect, useState } from "react";
import { Activity, Loader2 } from "lucide-react";
import { useParams } from "next/navigation";

import { WidgetGrid } from "@/components/widget-cards";
import { api } from "@/lib/api";
import { parseIso } from "@/lib/time";
import type { PublicDashboard } from "@/lib/types";

function fmtDateTime(iso: string): string {
  return parseIso(iso).toLocaleString([], {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

/**
 * Public, read-only dashboard view (`/d/<share_token>`). No auth required —
 * the backend only serves dashboards explicitly marked public, and returns
 * the same 404 for unknown tokens and private dashboards.
 */
export default function PublicDashboardPage() {
  const params = useParams<{ token: string }>();
  const token = params?.token;
  const [dashboard, setDashboard] = useState<PublicDashboard | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!token) return;
    let cancelled = false;
    (async () => {
      setLoading(true);
      setError(null);
      try {
        const result = await api.getPublicDashboard(token);
        if (!cancelled) setDashboard(result);
      } catch {
        if (!cancelled) {
          setDashboard(null);
          setError("not found");
        }
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [token]);

  return (
    <div className="min-h-screen bg-zinc-950 px-6 py-10 text-zinc-100">
      <div className="mx-auto max-w-5xl">
        <div className="mb-8 flex items-center gap-2">
          <span className="flex h-7 w-7 items-center justify-center rounded-md bg-emerald-500/15 text-emerald-400">
            <Activity className="h-3.5 w-3.5" />
          </span>
          <span className="text-sm font-semibold tracking-tight">PulseGrid</span>
        </div>

        {loading ? (
          <div className="flex justify-center py-24">
            <Loader2 className="h-6 w-6 animate-spin text-emerald-400" />
          </div>
        ) : error !== null || dashboard === null ? (
          <div className="rounded-xl border border-zinc-800 bg-zinc-900 py-20 text-center">
            <p className="text-lg font-semibold text-zinc-200">
              This view is not available.
            </p>
            <p className="mx-auto mt-2 max-w-md text-sm text-zinc-500">
              The dashboard may have been deleted, or sharing was switched off.
              Check the link and try again.
            </p>
          </div>
        ) : (
          <>
            <div className="mb-8">
              {dashboard.org_name ? (
                <p className="text-xs font-semibold uppercase tracking-wider text-emerald-400">
                  {dashboard.org_name}
                </p>
              ) : null}
              <h1 className="mt-1 text-2xl font-semibold tracking-tight">
                {dashboard.name}
              </h1>
              {dashboard.description ? (
                <p className="mt-1.5 max-w-2xl text-sm text-zinc-400">
                  {dashboard.description}
                </p>
              ) : null}
              <p className="mt-2 text-xs text-zinc-600">
                Last updated {fmtDateTime(dashboard.generated_at)}
              </p>
            </div>
            <WidgetGrid
              widgets={dashboard.widgets}
              emptyText="This dashboard has no widgets."
            />
            <p className="mt-10 text-center text-xs text-zinc-700">
              Powered by PulseGrid
            </p>
          </>
        )}
      </div>
    </div>
  );
}