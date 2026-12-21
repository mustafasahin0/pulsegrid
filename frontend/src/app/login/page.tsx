"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Activity, Loader2 } from "lucide-react";

import {
  api,
  errorMessage,
  oidcAuthorizeUrl,
  setTokens,
} from "@/lib/api";
import { isMfaChallenge, type OidcPublicProvider } from "@/lib/types";
import {
  inputCls,
  labelCls,
  primaryBtnCls,
} from "@/components/modal";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [step, setStep] = useState<"password" | "mfa">("password");
  // Held in React state only — never persisted, never rendered.
  const [challengeToken, setChallengeToken] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // SSO: org slug prefilled from ?org= (set by the callback page when it
  // needs a password sign-in to complete a link). Read client-side so
  // the page stays statically renderable.
  const [orgSlug, setOrgSlug] = useState("");
  const [providers, setProviders] = useState<OidcPublicProvider[]>([]);

  useEffect(() => {
    return () => setChallengeToken(null);
  }, []);

  useEffect(() => {
    const slug = new URLSearchParams(window.location.search).get("org") ?? "";
    setOrgSlug(slug);
  }, []);

  useEffect(() => {
    if (!orgSlug) return;
    let cancelled = false;
    api
      .listPublicOidcProviders(orgSlug)
      .then((rows) => {
        if (!cancelled) setProviders(rows);
      })
      .catch(() => {
        // Unknown org or no providers: the password form remains the path.
        if (!cancelled) setProviders([]);
      });
    return () => {
      cancelled = true;
    };
  }, [orgSlug]);

  function backToPassword() {
    setChallengeToken(null);
    setCode("");
    setError(null);
    setStep("password");
  }

  async function onSubmit(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const response = await api.login(email, password);
      if (isMfaChallenge(response)) {
        setChallengeToken(response.challenge_token);
        setStep("mfa");
      } else {
        setTokens(response);
        router.push("/dashboard");
      }
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  async function onMfaSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!challengeToken) return;
    setBusy(true);
    setError(null);
    try {
      const tokens = await api.mfaVerify(challengeToken, code);
      setChallengeToken(null);
      setTokens(tokens);
      router.push("/dashboard");
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <Link
          href="/"
          className="mb-8 flex items-center justify-center gap-2 text-sm font-semibold"
        >
          <span className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-500/15 text-emerald-400">
            <Activity className="h-4 w-4" />
          </span>
          PulseGrid
        </Link>
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-6">
          {step === "password" ? (
            <>
              <h1 className="text-lg font-semibold tracking-tight">Welcome back</h1>
              <p className="mt-1 text-sm text-zinc-500">
                Sign in to your monitoring workspace.
              </p>
              <form onSubmit={onSubmit} className="mt-6 space-y-4">
                <div>
                  <label htmlFor="email" className={labelCls}>
                    Email
                  </label>
                  <input
                    id="email"
                    type="email"
                    required
                    autoComplete="email"
                    value={email}
                    onChange={(e) => setEmail(e.target.value)}
                    placeholder="you@company.com"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label htmlFor="password" className={labelCls}>
                    Password
                  </label>
                  <input
                    id="password"
                    type="password"
                    required
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="••••••••"
                    className={inputCls}
                  />
                </div>
                {error ? (
                  <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
                    {error}
                  </p>
                ) : null}
                <button type="submit" disabled={busy} className={`${primaryBtnCls} w-full`}>
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  Sign in
                </button>
              </form>
              <div className="mt-6">
                <label htmlFor="oidc-org" className={labelCls}>
                  Organization slug
                </label>
                <input
                  id="oidc-org"
                  type="text"
                  autoComplete="organization"
                  value={orgSlug}
                  onChange={(e) => setOrgSlug(e.target.value.trim().toLowerCase())}
                  placeholder="acme"
                  className={inputCls}
                />
                {providers.length > 0 ? (
                  <div className="mt-3 space-y-2">
                    <p className="text-xs text-zinc-500">
                      Continue with your identity provider:
                    </p>
                    {providers.map((provider) => (
                      <a
                        key={provider.provider_slug}
                        href={oidcAuthorizeUrl(provider.org_slug, provider.provider_slug)}
                        className="block rounded-lg border border-zinc-700 bg-zinc-800 px-3 py-2 text-center text-sm font-medium text-zinc-200 hover:border-zinc-600 hover:text-white"
                      >
                        Sign in with {provider.display_name}
                      </a>
                    ))}
                  </div>
                ) : null}
              </div>
            </>
          ) : (
            <>
              <h1 className="text-lg font-semibold tracking-tight">
                Two-factor authentication
              </h1>
              <p className="mt-1 text-sm text-zinc-500">
                Enter the 6-digit code from your authenticator app, or one of
                your backup codes.
              </p>
              <form onSubmit={onMfaSubmit} className="mt-6 space-y-4">
                <div>
                  <label htmlFor="mfa-code" className={labelCls}>
                    Code
                  </label>
                  <input
                    id="mfa-code"
                    required
                    autoComplete="one-time-code"
                    inputMode="numeric"
                    maxLength={32}
                    value={code}
                    onChange={(e) => setCode(e.target.value)}
                    placeholder="123456"
                    className={inputCls}
                  />
                </div>
                {error ? (
                  <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
                    {error}
                  </p>
                ) : null}
                <button type="submit" disabled={busy || !challengeToken} className={`${primaryBtnCls} w-full`}>
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  Verify
                </button>
              </form>
              <button
                type="button"
                onClick={backToPassword}
                disabled={busy}
                className="mt-4 w-full text-center text-sm text-zinc-500 hover:text-zinc-300"
              >
                Back to sign in
              </button>
            </>
          )}
          <p className="mt-5 text-center text-sm text-zinc-500">
            No account?{" "}
            <Link href="/register" className="text-emerald-400 hover:text-emerald-300">
              Create one
            </Link>
          </p>
        </div>
      </div>
    </div>
  );
}
