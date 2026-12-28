"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { Award, Download, Loader2, TrendingDown, TrendingUp } from "lucide-react";

import { isAiFirstUiEnabled } from "@/lib/ai-first-ui";
import { api, errorMessage } from "@/lib/api";
import type { ScorecardReport, ServiceScorecard } from "@/lib/types";

/** Week-range options for the selector (backend accepts 1-26). */
const WEEK_OPTIONS = [4, 8, 12, 26];

/** Grade -> badge + sparkline colors. The letter always ships beside the
 *  color, so the scale never relies on hue alone. */
const GRADE_CLS: Record<string, string> = {
  A: "border-emerald-500/30 bg-emerald-500/10 text-emerald-400",
  B: "border-lime-500/30 bg-lime-500/10 text-lime-400",
  C: "border-amber-500/30 bg-amber-500/10 text-amber-400",
  D: "border-orange-500/30 bg-orange-500/10 text-orange-400",
  F: "border-rose-500/30 bg-rose-500/10 text-rose-400",
};
const GRADE_STROKE_CLS: Record<string, string> = {
  A: "text-emerald-400",
  B: "text-lime-400",
  C: "text-amber-400",
  D: "text-orange-400",
  F: "text-rose-400",
};

function GradeBadge({ grade }: { grade: string | null }) {
  if (!grade) {
    return <span className="text-xs text-zinc-600">—</span>;
  }
  return (
    <span
      className={`inline-flex h-6 w-6 items-center justify-center rounded-full border text-[11px] font-bold ${GRADE_CLS[grade]}`}
    >
      {grade}
    </span>
  );
}

/** Tiny trend line for one card's weekly scores. Fixed 0-100 domain keeps
 *  rows comparable; weeks without data are skipped (never plotted as 0)
 *  and the line connects the weeks that were observed. Hovering a point
 *  shows its week + score via a native SVG tooltip. */
function TrendSparkline({ card }: { card: ServiceScorecard }) {
  const scores = card.weeks
    .map((week, index) => ({ index, score: week.score, start: week.week_start }))
    .filter((point): point is { index: number; score: number; start: string } =>
      point.score !== null
    );
  if (scores.length === 0) {
    return <span className="text-xs text-zinc-600">no data</span>;
  }
  const width = 120;
  const height = 28;
  const pad = 4;
  const span = Math.max(card.weeks.length - 1, 1);
  const x = (index: number) => pad + (index * (width - 2 * pad)) / span;
  const y = (score: number) => height - pad - (score / 100) * (height - 2 * pad);
  const points = scores.map((point) => `${x(point.index)},${y(point.score)}`).join(" ");
  const strokeCls = GRADE_STROKE_CLS[card.current_grade ?? ""] ?? "text-zinc-500";
  const last = scores[scores.length - 1];
  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      className={strokeCls}
      role="img"
      aria-label={`Weekly score trend for ${card.name}`}
    >
      {scores.length > 1 ? (
        <polyline
          points={points}
          fill="none"
          stroke="currentColor"
          strokeWidth={2}
          strokeLinejoin="round"
          strokeLinecap="round"
        />
      ) : null}
      {scores.map((point) => (
        <circle
          key={point.index}
          cx={x(point.index)}
          cy={y(point.score)}
          r={point.index === last.index ? 2.5 : 6}
          fill={
            point.index === last.index
              ? "currentColor"
              : "transparent"
          }
          className="cursor-default"
        >
          <title>{`${new Date(point.start).toLocaleDateString(undefined, { month: "short", day: "numeric" })}: ${point.score.toFixed(1)}`}</title>
        </circle>
      ))}
    </svg>
  );
}

function fmtMinutes(value: number | null): string {
  if (value === null) return "—";
  if (value < 60) return `${value}m`;
  const hours = Math.floor(value / 60);
  const mins = Math.round(value % 60);
  return mins === 0 ? `${hours}h` : `${hours}h ${mins}m`;
}

export default function ScorecardsPage() {
  const [weeks, setWeeks] = useState(8);
  const [report, setReport] = useState<ScorecardReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [exporting, setExporting] = useState(false);
  // M7 R0: when the AI-first UI is on, this page shows a deprecation
  // notice instead of the scorecard grid. The API stays read-only
  // (reads and CSV export still work); there are no write endpoints
  // to gate. A settings fetch failure fails open.
  const [deprecated, setDeprecated] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setReport(await api.getScorecards(weeks));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, [weeks]);

  // Resolve the AI-first flag before fetching scorecards (mirrors the
  // recurring-incidents page, M7 R0): when on, render the deprecation
  // notice without calling getScorecards at all.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const settings = await api.getAiSettings();
        if (cancelled) return;
        if (isAiFirstUiEnabled(settings)) {
          setDeprecated(true);
          setLoading(false);
          return;
        }
      } catch {
        // Settings fetch failure fails open: keep the legacy grid.
      }
      if (!cancelled) void load();
    })();
    return () => {
      cancelled = true;
    };
  }, [load]);

  const exportCsv = async () => {
    setExporting(true);
    setError(null);
    try {
      await api.downloadScorecardsCsv(weeks);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setExporting(false);
    }
  };

  const weights = report?.weights ?? {};
  const weightNote = Object.entries(weights)
    .map(([name, weight]) => `${name.replace(/_/g, " ")} ${weight}%`)
    .join(" · ");

  if (deprecated) {
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Scorecards</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Scorecards are deprecated.
          </p>
        </div>
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-5 py-4 text-sm text-amber-200">
          <p className="font-medium">
            Scorecards have been replaced by AI-generated SLO and cost
            explanations.
          </p>
          <p className="mt-2 text-amber-100/80">
            Reliability is now explained in context — breach-risk
            explanations on each SLO and cost explanations on the
            downtime impact report. Scorecard reads and CSV export
            remain available through the API during the deprecation
            window — no data is deleted by this change.
          </p>
          <p className="mt-4 flex flex-wrap gap-3">
            <Link
              href="/dashboard/slos"
              className="rounded-lg bg-emerald-500 px-4 py-2 font-medium text-zinc-950 transition hover:bg-emerald-400"
            >
              Open SLOs &amp; error budgets
            </Link>
            <Link
              href="/dashboard/impact"
              className="rounded-lg border border-amber-500/40 px-4 py-2 font-medium text-amber-100 transition hover:bg-amber-500/10"
            >
              Open downtime impact
            </Link>
          </p>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Scorecards</h1>
          <p className="mt-0.5 text-sm text-zinc-500">
            Weekly 0-100 reliability score per service — uptime, error
            budget, MTTR and incident volume in one grade.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <div className="flex items-center gap-1 rounded-lg border border-zinc-800 bg-zinc-900 p-1">
            {WEEK_OPTIONS.map((option) => (
              <button
                key={option}
                onClick={() => setWeeks(option)}
                className={`rounded-md px-2.5 py-1 text-xs font-medium transition-colors ${
                  weeks === option
                    ? "bg-zinc-700 text-zinc-100"
                    : "text-zinc-500 hover:text-zinc-300"
                }`}
              >
                {option}w
              </button>
            ))}
          </div>
          <button
            onClick={() => void exportCsv()}
            disabled={exporting || loading}
            className="inline-flex items-center gap-1.5 rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-1.5 text-xs font-medium text-zinc-200 transition-colors hover:bg-zinc-700 disabled:opacity-50"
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

      {loading ? (
        <div className="flex items-center justify-center gap-2 py-20 text-sm text-zinc-500">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading scorecards…
        </div>
      ) : !report || report.scorecards.length === 0 ? (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 px-6 py-16 text-center">
          <Award className="mx-auto h-8 w-8 text-zinc-700" />
          <p className="mt-3 text-sm font-medium text-zinc-300">
            No scorecards yet
          </p>
          <p className="mt-1 text-xs text-zinc-500">
            Create monitor groups and add monitors — scores appear once the
            checks start landing.
          </p>
        </div>
      ) : (
        <div className="rounded-xl border border-zinc-800 bg-zinc-900">
          <div className="overflow-x-auto">
            <table className="w-full text-left text-sm">
              <thead>
                <tr className="border-b border-zinc-800 text-[11px] uppercase tracking-wide text-zinc-600">
                  <th className="px-5 py-2.5 font-medium">Service</th>
                  <th className="px-3 py-2.5 font-medium">Trend</th>
                  <th className="px-3 py-2.5 font-medium">Score</th>
                  <th className="px-3 py-2.5 font-medium">Grade</th>
                  <th className="px-3 py-2.5 font-medium">Δ week</th>
                  <th className="px-3 py-2.5 font-medium">Uptime</th>
                  <th className="px-3 py-2.5 font-medium">Incidents</th>
                  <th className="px-3 py-2.5 font-medium">MTTR</th>
                </tr>
              </thead>
              <tbody>
                {report.scorecards.map((card) => {
                  const current = card.weeks[card.weeks.length - 1];
                  const delta = card.trend_delta;
                  return (
                    <tr
                      key={card.group_id ?? "ungrouped"}
                      className="border-b border-zinc-800/60 last:border-0"
                    >
                      <td className="px-5 py-3">
                        <div className="flex items-center gap-2">
                          <span
                            className="h-2.5 w-2.5 shrink-0 rounded-full"
                            style={{
                              backgroundColor: card.color ?? "#71717a",
                            }}
                          />
                          <span className="font-medium text-zinc-200">
                            {card.name}
                          </span>
                          <span className="text-xs text-zinc-600">
                            {card.monitor_count}{" "}
                            {card.monitor_count === 1 ? "monitor" : "monitors"}
                          </span>
                        </div>
                      </td>
                      <td className="px-3 py-3">
                        <TrendSparkline card={card} />
                      </td>
                      <td className="px-3 py-3">
                        <span className="font-semibold tabular-nums text-zinc-100">
                          {card.current_score !== null
                            ? card.current_score.toFixed(1)
                            : "—"}
                        </span>
                      </td>
                      <td className="px-3 py-3">
                        <GradeBadge grade={card.current_grade} />
                      </td>
                      <td className="px-3 py-3">
                        {delta === null ? (
                          <span className="text-xs text-zinc-600">—</span>
                        ) : (
                          <span
                            className={`inline-flex items-center gap-1 text-xs font-medium tabular-nums ${
                              delta > 0
                                ? "text-emerald-400"
                                : delta < 0
                                  ? "text-rose-400"
                                  : "text-zinc-500"
                            }`}
                          >
                            {delta > 0 ? (
                              <TrendingUp className="h-3.5 w-3.5" />
                            ) : delta < 0 ? (
                              <TrendingDown className="h-3.5 w-3.5" />
                            ) : null}
                            {delta > 0 ? "+" : ""}
                            {delta.toFixed(1)}
                          </span>
                        )}
                      </td>
                      <td className="px-3 py-3 tabular-nums text-zinc-300">
                        {current?.uptime_pct !== null &&
                        current?.uptime_pct !== undefined
                          ? `${current.uptime_pct.toFixed(2)}%`
                          : "—"}
                      </td>
                      <td className="px-3 py-3 tabular-nums text-zinc-300">
                        {current ? current.incident_count : "—"}
                      </td>
                      <td className="px-3 py-3 tabular-nums text-zinc-300">
                        {fmtMinutes(current?.mttr_minutes ?? null)}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="border-t border-zinc-800 px-5 py-3 text-[11px] leading-relaxed text-zinc-600">
            Score = weighted mean of the week&apos;s components: {weightNote}.
            Components with no data that week (no checks, no SLO, no resolved
            or started incidents) are dropped and the remaining weights
            renormalized. Grades: A ≥ 90, B ≥ 80, C ≥ 70, D ≥ 60, else F.
            Suppressed (cascade) incidents never count against a downstream
            service.
          </p>
        </div>
      )}
    </div>
  );
}