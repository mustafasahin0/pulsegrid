/**
 * Org-invite accept flow (issue #130).
 *
 * Admins create org invites in Settings and are handed a token that "works
 * like a magic link" — but until now nothing in the frontend consumed it, so
 * an invitee had to hand-craft an API call to join. This module is the client
 * side of that flow: it builds the magic-link URL shown in the settings banner
 * and runs the two accept flows the backend endpoint
 * (POST /auth/accept-invite, backend/app/api/v1/auth.py) already supports.
 *
 * Security: invite tokens are secrets. The magic link built here carries the
 * token in the URL *fragment* (`#token=…`), which browsers never send to a
 * server — so it cannot leak through Referer headers, server access logs, or
 * analytics the way a `?token=` query parameter would. The token is also
 * mirrored into sessionStorage (per-tab, never re-entered into a URL) so it
 * survives the sign-in round trip when the invited email already has an
 * account, and is cleared the moment the invite is consumed. Expiry and
 * email-match enforcement stay entirely server-side: the token is the only
 * credential the client holds, and the backend rejects expired (410),
 * already-used, and mismatched (403) invites.
 */
import { api, setTokens } from "./api";
import type { TokenPair } from "./types";

/** Route that consumes an invite token — the magic-link target and the
 *  paste-field page (frontend/src/app/invite/page.tsx). */
export const INVITE_ROUTE = "/invite";

/** sessionStorage key holding the pending invite token within a single tab. */
export const PENDING_INVITE_KEY = "pulsegrid_pending_invite";

/** Build the magic-link URL shown in the settings invite banner.
 *
 *  The token is placed in the URL fragment, not the query string: fragments
 *  are never transmitted to a server (no Referer leak, no access-log leak),
 *  while `?token=…` would be. `encodeURIComponent` keeps the base64url token
 *  URL-safe; {@link parseInviteTokenFromHash} decodes it back symmetrically.
 */
export function buildInviteAcceptUrl(origin: string, token: string): string {
  const base = origin.replace(/\/+$/, "");
  return `${base}${INVITE_ROUTE}#token=${encodeURIComponent(token)}`;
}

/** Extract an invite token from a URL hash fragment (`#token=…`).
 *
 *  Accepts the fragment with or without the leading `#`. Returns null when no
 *  token is present or it is empty — a query string is deliberately NOT read
 *  here, so a token can never be picked up from (or leaked into) `?…`.
 */
export function parseInviteTokenFromHash(hash: string): string | null {
  if (!hash) return null;
  const frag = hash.startsWith("#") ? hash.slice(1) : hash;
  const params = new URLSearchParams(frag);
  const token = params.get("token");
  return token ? token : null;
}

/** Remember the invite token for this browser tab. sessionStorage is
 *  per-tab and is never sent to a server, so this does not widen the token's
 *  exposure; it only keeps it alive across an intra-tab navigation to /login. */
export function storePendingInviteToken(token: string): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.setItem(PENDING_INVITE_KEY, token);
}

/** Read the tab-scoped pending invite token, or null when none is stored. */
export function getPendingInviteToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(PENDING_INVITE_KEY);
}

/** Forget the pending invite token (called once an invite is consumed). */
export function clearPendingInviteToken(): void {
  if (typeof window === "undefined") return;
  window.sessionStorage.removeItem(PENDING_INVITE_KEY);
}

/** Resolve the invite token for the /invite page.
 *
 *  Prefers the magic-link fragment; when absent, falls back to the token
 *  remembered in sessionStorage (so a sign-in round trip does not lose it).
 *  A fragment token is stored as soon as it is seen. */
export function resolveInviteToken(hash: string): string | null {
  const fromHash = parseInviteTokenFromHash(hash);
  if (fromHash) {
    storePendingInviteToken(fromHash);
    return fromHash;
  }
  return getPendingInviteToken();
}

/** Accept an invite as a brand-new user: create the account and join in one
 *  step (POST /auth/accept-invite with token + password + optional name), then
 *  store the returned session. The backend rejects an already-registered email
 *  with 409 and an expired/used invite with 410; those propagate as ApiError
 *  for the page to surface. */
export async function acceptInviteAsNewUser(opts: {
  token: string;
  password: string;
  name?: string;
}): Promise<TokenPair> {
  const tokens = await api.acceptInvite({
    token: opts.token,
    password: opts.password,
    name: opts.name || undefined,
  });
  setTokens(tokens);
  clearPendingInviteToken();
  return tokens;
}

/** Accept an invite as an already-signed-in user. The backend validates that
 *  the account's email matches the invite (403 otherwise) and rotates the
 *  session (#116); the fresh pair is stored before returning. */
export async function acceptInviteAsSignedIn(token: string): Promise<TokenPair> {
  const tokens = await api.acceptInvite({ token });
  setTokens(tokens);
  clearPendingInviteToken();
  return tokens;
}