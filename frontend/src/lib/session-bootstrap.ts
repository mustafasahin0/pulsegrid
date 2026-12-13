import {
  ApiError,
  api,
  clearTokens,
  errorMessage,
  getActiveOrgSlug,
  setActiveOrgSlug,
} from "./api";
import type { MeResponse } from "./types";

/**
 * Outcome of a dashboard session bootstrap (issue #200).
 *
 * The dashboard layout must distinguish three failure classes that the
 * unfixed code collapsed into one "wipe the session" path:
 *
 *   - "resolved"   — /auth/me answered; the caller may render the gated
 *                    dashboard subtree with this identity.
 *   - "signed-out" — the session itself is rejected (HTTP 401 after the
 *                    API client's silent refresh was refused). Tokens are
 *                    already cleared here and the caller's redirect is
 *                    requested; the subtree stays closed while /login loads.
 *   - "failed"     — anything else (HTTP 5xx, a network TypeError, a
 *                    persistent 403 ...). The session is NOT destroyed: the
 *                    caller renders a retryable error shell and keeps the
 *                    tokens so "Try again" can recover without a re-login.
 */
export type BootstrapResult =
  | { kind: "resolved"; me: MeResponse }
  | { kind: "signed-out" }
  | { kind: "failed"; message: string };

/**
 * Classify a /auth/me failure. Only a rejected session (401) signs the user
 * out — mirroring the API client's own contract in `request()`, which clears
 * tokens and bounces to /login on 401 alone. Every other error class is
 * surfaced (console.error + a message for the retry shell) and leaves the
 * session intact so a transient backend outage or a brief network blip does
 * not force a full re-login.
 */
function classifyFailure(err: unknown, redirectToLogin: () => void): BootstrapResult {
  if (err instanceof ApiError && err.status === 401) {
    // request() already cleared the tokens and started the client-side
    // bounce to /login for this 401; the caller only needs to stop rendering
    // the gated subtree (and its redirect is a no-op safety net for the
    // paths NO_REFRESH_PATHS-style skips).
    clearTokens();
    redirectToLogin();
    return { kind: "signed-out" };
  }
  console.error(errorMessage(err));
  return { kind: "failed", message: errorMessage(err) };
}

/**
 * Bootstrap the dashboard session: fetch the caller's identity (/auth/me)
 * and classify any failure WITHOUT destroying the session on transient
 * errors (#200).
 *
 * The stale-org recovery from #80 is preserved: a 403 while an org slug is
 * selected means the selected org's membership was revoked, so the slug is
 * cleared once and /auth/me retried against the default org. If that retry
 * fails, the RETRY's error class decides the outcome — a 401 there is a
 * genuine session rejection, a 5xx/network blip is a retryable failure.
 *
 * @param redirectToLogin called exactly once when the session is rejected
 *                        (401), so the caller can router.replace("/login").
 */
export async function bootstrapSession(
  redirectToLogin: () => void
): Promise<BootstrapResult> {
  try {
    return { kind: "resolved", me: await api.me() };
  } catch (err) {
    if (err instanceof ApiError && err.status === 403 && getActiveOrgSlug()) {
      setActiveOrgSlug(null);
      try {
        return { kind: "resolved", me: await api.me() };
      } catch (retryErr) {
        return classifyFailure(retryErr, redirectToLogin);
      }
    }
    return classifyFailure(err, redirectToLogin);
  }
}