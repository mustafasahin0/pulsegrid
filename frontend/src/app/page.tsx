"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import {
  Activity,
  ArrowRight,
  BarChart3,
  Globe2,
  Loader2,
  ShieldCheck,
  Timer,
  Users,
  Webhook,
  Zap,
} from "lucide-react";

import { api, errorMessage, setTokens } from "@/lib/api";
import { isMfaChallenge } from "@/lib/types";

const DEMO_EMAIL = "demo@pulsegrid.io";
const DEMO_PASSWORD = "demo1234";

const FEATURES = [
  {
    icon: Activity,
    title: "Real-time uptime checks",
    body: "HTTP(S), TCP and keyword checks from distributed probes with sub-second latency tracking.",
  },
  {
    icon: Timer,
    title: "Synthetic monitoring",
    body: "Schedule synthetic transactions every 30 seconds and catch regressions before your users do.",
  },
  {
    icon: Zap,
    title: "Auto incident management",
    body: "Incidents open and resolve themselves on failure and recovery, with full timeline tracking.",
  },
  {
    icon: Webhook,
    title: "Signed webhooks",
    body: "HMAC-SHA256 signed event delivery to Slack, PagerDuty or your own services.",
  },
  {
    icon: Users,
    title: "Multi-tenant by design",
    body: "Organizations, roles and quotas out of the box — one control plane for every team.",
  },
  {
    icon: BarChart3,
    title: "Uptime analytics",
    body: "24h uptime percentages, latency charts and public status pages per tenant.",
  },
];

export default function LandingPage() {
  const router = useRouter();
  const [demoBusy, setDemoBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function demoLogin() {
    setDemoBusy(true);
    setError(null);
    try {
      const tokens = await api.login(DEMO_EMAIL, DEMO_PASSWORD);
      if (isMfaChallenge(tokens)) {
        // The demo account has no MFA; a challenge here means something is
        // misconfigured, not a state this one-click demo can continue from.
        setError("Demo sign-in is unavailable right now.");
        setDemoBusy(false);
        return;
      }
      setTokens(tokens);
      router.push("/dashboard");
    } catch (err) {
      setError(errorMessage(err));
      setDemoBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-zinc-950">
      {/* Nav */}
      <header className="border-b border-zinc-900">
        <div className="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
          <div className="flex items-center gap-2">
            <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400">
              <Activity className="h-4 w-4" />
            </span>
            <span className="text-sm font-semibold tracking-tight">
              PulseGrid
            </span>
          </div>
          <nav className="flex items-center gap-3 text-sm">
            <Link
              href="/status/acme-cloud"
              className="text-zinc-400 transition hover:text-zinc-100"
            >
              Status page
            </Link>
            <Link
              href="/login"
              className="rounded-lg border border-zinc-800 px-3 py-1.5 text-zinc-300 transition hover:border-zinc-700 hover:text-zinc-100"
            >
              Sign in
            </Link>
            <Link
              href="/register"
              className="rounded-lg bg-emerald-500 px-3 py-1.5 font-semibold text-zinc-950 transition hover:bg-emerald-400"
            >
              Get started
            </Link>
          </nav>
        </div>
      </header>

      {/* Hero */}
      <section className="relative overflow-hidden border-b border-zinc-900">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-0 bg-[radial-gradient(ellipse_at_top,rgba(16,185,129,0.08),transparent_60%)]"
        />
        <div className="mx-auto max-w-6xl px-6 py-24 text-center">
          <span className="inline-flex items-center gap-1.5 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-3 py-1 text-xs font-medium text-emerald-400">
            <Globe2 className="h-3 w-3" />
            Multi-tenant SaaS monitoring
          </span>
          <h1 className="mx-auto mt-6 max-w-3xl text-4xl font-bold tracking-tight text-zinc-50 sm:text-5xl">
            Uptime, synthetic monitoring &{" "}
            <span className="text-emerald-400">incident management</span> in one
            grid
          </h1>
          <p className="mx-auto mt-5 max-w-2xl text-base leading-7 text-zinc-400">
            PulseGrid watches your endpoints every 30 seconds, opens incidents
            automatically when things break, resolves them when they recover and
            keeps your customers informed with a public status page.
          </p>
          <div className="mt-9 flex flex-wrap items-center justify-center gap-3">
            <button
              onClick={demoLogin}
              disabled={demoBusy}
              className="inline-flex items-center gap-2 rounded-lg bg-emerald-500 px-5 py-2.5 text-sm font-semibold text-zinc-950 transition hover:bg-emerald-400 disabled:opacity-60"
            >
              {demoBusy ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Zap className="h-4 w-4" />
              )}
              Demo Login
            </button>
            <Link
              href="/register"
              className="inline-flex items-center gap-2 rounded-lg border border-zinc-700 px-5 py-2.5 text-sm font-medium text-zinc-200 transition hover:border-zinc-600 hover:bg-zinc-900"
            >
              Start monitoring free
              <ArrowRight className="h-4 w-4" />
            </Link>
            <Link
              href="/status/acme-cloud"
              className="inline-flex items-center gap-2 px-2 py-2.5 text-sm text-zinc-400 transition hover:text-emerald-400"
            >
              View live demo status page →
            </Link>
          </div>
          {error ? (
            <p className="mt-4 text-sm text-rose-400">{error}</p>
          ) : (
            <p className="mt-4 text-xs text-zinc-600">
              Demo credentials: {DEMO_EMAIL} / {DEMO_PASSWORD}
            </p>
          )}
        </div>
      </section>

      {/* Features */}
      <section className="mx-auto max-w-6xl px-6 py-20">
        <h2 className="text-center text-2xl font-semibold tracking-tight text-zinc-100">
          Everything between “check” and “resolved”
        </h2>
        <div className="mt-10 grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((f) => (
            <div
              key={f.title}
              className="rounded-xl border border-zinc-800 bg-zinc-900/60 p-5 transition hover:border-zinc-700"
            >
              <f.icon className="h-5 w-5 text-emerald-400" />
              <h3 className="mt-3 text-sm font-semibold text-zinc-100">
                {f.title}
              </h3>
              <p className="mt-1.5 text-sm leading-6 text-zinc-400">{f.body}</p>
            </div>
          ))}
        </div>
      </section>

      {/* Status page CTA */}
      <section className="border-t border-zinc-900">
        <div className="mx-auto flex max-w-6xl flex-col items-center gap-4 px-6 py-16 text-center">
          <ShieldCheck className="h-8 w-8 text-emerald-400" />
          <h2 className="text-xl font-semibold tracking-tight">
            See a live tenant status page
          </h2>
          <p className="max-w-xl text-sm text-zinc-400">
            Every organization gets a public, unauthenticated status page with
            uptime bars, recent checks and incident timelines.
          </p>
          <Link
            href="/status/acme-cloud"
            className="inline-flex items-center gap-2 rounded-lg border border-emerald-500/40 bg-emerald-500/10 px-4 py-2 text-sm font-medium text-emerald-400 transition hover:bg-emerald-500/20"
          >
            open /status/acme-cloud
            <ArrowRight className="h-4 w-4" />
          </Link>
        </div>
      </section>

      <footer className="border-t border-zinc-900 py-8 text-center text-xs text-zinc-600">
        PulseGrid — production-ready monitoring scaffold · FastAPI · Next.js 15 ·
        PostgreSQL · Redis
      </footer>
    </div>
  );
}