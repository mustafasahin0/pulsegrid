"use client";

import { Suspense, useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Loader2 } from "lucide-react";

import { api, errorMessage, setTokens } from "@/lib/api";
import {
  isMfaChallenge,
  isOidcAuthenticated,
  isOidcLinkRequired,
  isOidcLoginChallenge,
  type OidcCallbackResponse,
} from "@/lib/types";
import { inputCls, labelCls, primaryBtnCls } from "@/components/modal";

/** OIDC callback landing page.
 *
 * The IdP redirects here with ``?code=…&state=…`` (or ``?error=…``).
 * The code/state are stripped from the URL immediately (``router.replace``
 * on the bare path) and exchanged server-side via ``POST
 * /auth/oidc/callback`` — the browser never sees a token endpoint, a
 * client secret, or a PKCE verifier. One-time tokens (link token, MFA
 * challenge token) live in React state only and are never persisted.
 */
function OidcCallbackInner() {
  const router = useRouter();
  const [response, setResponse] = useState<OidcCallbackResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [exchanged, setExchanged] = useState(false);

  // MFA step (login_challenge).
  const [mfaCode, setMfaCode] = useState("");
  // Link step (link_required): password sign-in, then complete the link.
  const [linkEmail, setLinkEmail] = useState("");
  const [linkPassword, setLinkPassword] = useState("");

  useEffect(() => {
    const params = new URLSearchParams(window.location.search);
    const code = params.get("code");
    const state = params.get("state");
    const idpError = params.get("error");
    // Strip code/state/error from the address bar before anything else.
    router.replace("/auth/oidc/callback");
    if (idpError) {
      setError("The identity provider declined the sign-in request.");
      setExchanged(true);
      return;
    }
    if (!code || !state) {
      setError("Missing authorization code or state. Please try signing in again.");
      setExchanged(true);
      return;
    }
    setBusy(true);
    api
      .oidcCallback(code, state)
      .then((result) => {
        if (isOidcAuthenticated(result)) {
          setTokens(result);
          router.push("/dashboard");
          return;
        }
        setResponse(result);
        setExchanged(true);
      })
      .catch((err) => {
        setError(errorMessage(err));
        setExchanged(true);
      })
      .finally(() => setBusy(false));
  }, [router]);

  useEffect(() => {
    return () => {
      setResponse(null);
      setMfaCode("");
      setLinkEmail("");
      setLinkPassword("");
    };
  }, []);

  async function onMfaSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!response || !isOidcLoginChallenge(response)) return;
    setBusy(true);
    setError(null);
    try {
      const tokens = await api.mfaVerify(response.challenge_token, mfaCode);
      setTokens(tokens);
      router.push("/dashboard");
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  async function onLinkSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (!response || !isOidcLinkRequired(response)) return;
    setBusy(true);
    setError(null);
    try {
      const login = await api.login(linkEmail, linkPassword);
      if (isMfaChallenge(login)) {
        setError(
          "This account has two-factor authentication enabled. Sign in with a code, then retry linking.",
        );
        setBusy(false);
        return;
      }
      setTokens(login);
      await api.oidcLink(response.link_token);
      router.push("/dashboard");
    } catch (err) {
      setError(errorMessage(err));
      setBusy(false);
    }
  }

  const errorBanner = error ? (
    <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
      {error}
    </p>
  ) : null;

  const backLink = (
    <p className="mt-5 text-center text-sm text-zinc-500">
      <Link href="/login" className="text-emerald-400 hover:text-emerald-300">
        Back to sign in
      </Link>
    </p>
  );

  return (
    <div className="flex min-h-screen items-center justify-center px-4">
      <div className="w-full max-w-sm">
        <div className="rounded-xl border border-zinc-800 bg-zinc-900 p-6">
          {busy && !exchanged ? (
            <div className="flex items-center gap-2 text-sm text-zinc-400">
              <Loader2 className="h-4 w-4 animate-spin" />
              Signing you in…
            </div>
          ) : response && isOidcLoginChallenge(response) ? (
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
                  <label htmlFor="oidc-mfa-code" className={labelCls}>
                    Code
                  </label>
                  <input
                    id="oidc-mfa-code"
                    required
                    autoComplete="one-time-code"
                    inputMode="numeric"
                    maxLength={32}
                    value={mfaCode}
                    onChange={(e) => setMfaCode(e.target.value)}
                    placeholder="123456"
                    className={inputCls}
                  />
                </div>
                {errorBanner}
                <button
                  type="submit"
                  disabled={busy}
                  className={`${primaryBtnCls} w-full`}
                >
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  Verify
                </button>
              </form>
            </>
          ) : response && isOidcLinkRequired(response) ? (
            <>
              <h1 className="text-lg font-semibold tracking-tight">
                Link your account
              </h1>
              <p className="mt-1 text-sm text-zinc-500">
                Your identity provider confirmed an email that matches an
                existing PulseGrid account. Sign in with your password to
                link this identity — linking never happens automatically.
              </p>
              <form onSubmit={onLinkSubmit} className="mt-6 space-y-4">
                <div>
                  <label htmlFor="oidc-link-email" className={labelCls}>
                    Email
                  </label>
                  <input
                    id="oidc-link-email"
                    type="email"
                    required
                    autoComplete="email"
                    value={linkEmail}
                    onChange={(e) => setLinkEmail(e.target.value)}
                    placeholder="you@company.com"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label htmlFor="oidc-link-password" className={labelCls}>
                    Password
                  </label>
                  <input
                    id="oidc-link-password"
                    type="password"
                    required
                    autoComplete="current-password"
                    value={linkPassword}
                    onChange={(e) => setLinkPassword(e.target.value)}
                    placeholder="••••••••"
                    className={inputCls}
                  />
                </div>
                {errorBanner}
                <button
                  type="submit"
                  disabled={busy}
                  className={`${primaryBtnCls} w-full`}
                >
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  Sign in and link
                </button>
              </form>
            </>
          ) : response && response.status === "no_account" ? (
            <>
              <h1 className="text-lg font-semibold tracking-tight">No account yet</h1>
              <p className="mt-1 text-sm text-zinc-500">
                No PulseGrid account exists for the email your identity
                provider verified. Create an account first, then link your
                identity from Settings.
              </p>
              {backLink}
            </>
          ) : response && response.status === "unverified_email" ? (
            <>
              <h1 className="text-lg font-semibold tracking-tight">
                Email not verified
              </h1>
              <p className="mt-1 text-sm text-zinc-500">
                Your identity provider did not confirm ownership of the
                email it returned, so it cannot be linked or used to sign
                in. Verify the email at your identity provider and try
                again.
              </p>
              {backLink}
            </>
          ) : error ? (
            <>
              <h1 className="text-lg font-semibold tracking-tight">
                Sign-in could not be completed
              </h1>
              <div className="mt-4">{errorBanner}</div>
              {backLink}
            </>
          ) : null}
        </div>
      </div>
    </div>
  );
}

export default function OidcCallbackPage() {
  return (
    <Suspense fallback={null}>
      <OidcCallbackInner />
    </Suspense>
  );
}
