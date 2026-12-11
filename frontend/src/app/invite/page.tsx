"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Activity, Loader2, MailPlus } from "lucide-react";

import { ApiError, errorMessage, isAuthenticated } from "@/lib/api";
import {
  acceptInviteAsNewUser,
  acceptInviteAsSignedIn,
  resolveInviteToken,
  storePendingInviteToken,
} from "@/lib/invite";
import { inputCls, labelCls, primaryBtnCls } from "@/components/modal";

/** Status-aware helper text for the backend's accept-invite errors, so an
 *  invitee knows how to recover instead of staring at a bare code. The
 *  enforcement itself stays server-side — this only phrases the rejection. */
function acceptErrorHint(err: unknown): string {
  if (err instanceof ApiError) {
    switch (err.status) {
      case 409:
        return "This email already has an account. Sign in with it, then return here to finish joining — your invite is remembered in this tab.";
      case 403:
        return "This invite was sent to a different email address. Sign in with the invited address, or ask an admin to resend it.";
      case 410:
        return "This invite has expired or was already used. Ask an admin to send a new one.";
      case 404:
        return "Invite not found. Check the link or token and try again.";
      default:
        break;
    }
  }
  return errorMessage(err);
}

export default function InviteAcceptPage() {
  const router = useRouter();
  const [ready, setReady] = useState(false);
  const [token, setToken] = useState<string | null>(null);
  const [signedIn, setSignedIn] = useState(false);
  const [pasted, setPasted] = useState("");
  const [name, setName] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Client-only: read the magic-link fragment (or the tab-remembered token) and
  // the auth state. Deferred to an effect so the server render and the first
  // client render agree (no hydration mismatch on token-dependent UI).
  useEffect(() => {
    setToken(resolveInviteToken(window.location.hash));
    setSignedIn(isAuthenticated());
    setReady(true);
  }, []);

  function onPaste(e: React.FormEvent) {
    e.preventDefault();
    const trimmed = pasted.trim();
    if (!trimmed) return;
    storePendingInviteToken(trimmed);
    setToken(trimmed);
    setError(null);
  }

  async function onAcceptNewUser(e: React.FormEvent) {
    e.preventDefault();
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      await acceptInviteAsNewUser({ token, password, name });
      router.push("/dashboard");
    } catch (err) {
      setError(acceptErrorHint(err));
      setBusy(false);
    }
  }

  async function onAcceptSignedIn() {
    if (!token) return;
    setBusy(true);
    setError(null);
    try {
      await acceptInviteAsSignedIn(token);
      router.push("/dashboard");
    } catch (err) {
      setError(acceptErrorHint(err));
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center px-4 py-10">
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
          {!ready ? (
            <p className="py-8 text-center text-sm text-zinc-500">
              Loading your invite…
            </p>
          ) : !token ? (
            <>
              <h1 className="text-lg font-semibold tracking-tight">
                Join your organization
              </h1>
              <p className="mt-1 text-sm text-zinc-500">
                Open the invite link you were sent, or paste your invite token
                below.
              </p>
              <form onSubmit={onPaste} className="mt-6 space-y-4">
                <div>
                  <label htmlFor="invite-token" className={labelCls}>
                    Invite token
                  </label>
                  <input
                    id="invite-token"
                    required
                    autoComplete="off"
                    value={pasted}
                    onChange={(e) => setPasted(e.target.value)}
                    placeholder="Paste your invite token"
                    className={inputCls}
                  />
                </div>
                {error ? (
                  <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
                    {error}
                  </p>
                ) : null}
                <button type="submit" className={`${primaryBtnCls} w-full`}>
                  Continue
                </button>
              </form>
              <p className="mt-5 text-center text-sm text-zinc-500">
                Already have an account?{" "}
                <Link href="/login" className="text-emerald-400 hover:text-emerald-300">
                  Sign in
                </Link>
                , then reopen your invite link.
              </p>
            </>
          ) : signedIn ? (
            <>
              <h1 className="flex items-center gap-2 text-lg font-semibold tracking-tight">
                <MailPlus className="h-5 w-5 text-emerald-400" />
                Accept your invite
              </h1>
              <p className="mt-1 text-sm text-zinc-500">
                You&apos;re signed in. Accept to join the organization this
                invite was sent for.
              </p>
              {error ? (
                <p className="mt-4 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
                  {error}
                </p>
              ) : null}
              <button
                type="button"
                onClick={() => void onAcceptSignedIn()}
                disabled={busy}
                className={`${primaryBtnCls} mt-6 w-full`}
              >
                {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                Accept invite
              </button>
              <p className="mt-5 text-center text-sm text-zinc-500">
                Not the right account?{" "}
                <Link href="/login" className="text-emerald-400 hover:text-emerald-300">
                  Sign in with another
                </Link>
                .
              </p>
            </>
          ) : (
            <>
              <h1 className="flex items-center gap-2 text-lg font-semibold tracking-tight">
                <MailPlus className="h-5 w-5 text-emerald-400" />
                Join your organization
              </h1>
              <p className="mt-1 text-sm text-zinc-500">
                Create your account to accept this invite. Use the email the
                invite was sent to.
              </p>
              <form onSubmit={onAcceptNewUser} className="mt-6 space-y-4">
                <div>
                  <label htmlFor="invite-name" className={labelCls}>
                    Full name
                  </label>
                  <input
                    id="invite-name"
                    autoComplete="name"
                    value={name}
                    onChange={(e) => setName(e.target.value)}
                    placeholder="Ada Lovelace"
                    className={inputCls}
                  />
                </div>
                <div>
                  <label htmlFor="invite-password" className={labelCls}>
                    Password
                  </label>
                  <input
                    id="invite-password"
                    type="password"
                    required
                    minLength={8}
                    autoComplete="new-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    placeholder="min. 8 characters"
                    className={inputCls}
                  />
                </div>
                {error ? (
                  <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-sm text-rose-400">
                    {error}
                  </p>
                ) : null}
                <button
                  type="submit"
                  disabled={busy}
                  className={`${primaryBtnCls} w-full`}
                >
                  {busy ? <Loader2 className="h-4 w-4 animate-spin" /> : null}
                  Create account &amp; join
                </button>
              </form>
              <p className="mt-5 text-center text-sm text-zinc-500">
                Already have an account?{" "}
                <Link href="/login" className="text-emerald-400 hover:text-emerald-300">
                  Sign in
                </Link>
                , then return here — your invite is remembered in this tab.
              </p>
            </>
          )}
        </div>
      </div>
    </div>
  );
}