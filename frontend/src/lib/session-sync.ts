/**
 * Cross-tab coordination for the single-use refresh rotation (issue #259).
 *
 * PR #252 (issue #116) made refresh tokens single-use: the first
 * `POST /auth/refresh` with a token spends its `refresh_tokens` row and mints
 * a replacement in the same `family_id`; a second presentation of that token
 * is a replay, and the backend then revokes the WHOLE family — including the
 * replacement the legitimate first caller was just handed.
 *
 * The API client's per-tab single-flight (#71) collapses concurrent 401s
 * inside one tab, but `localStorage` is shared per origin and every dashboard
 * tab fires its own requests on mount (`layout.tsx` runs `listMyOrgs()` +
 * `me()`). N restored tabs therefore present the SAME refresh token N times:
 * the first wins, the backend kills the family for all of them, and every tab
 * lands on `/login` with no theft and no user error.
 *
 * What was missing is not a notification channel. `localStorage` is already
 * the shared medium, and every consumer re-reads it per request
 * (`authHeaders()` calls `getAccessToken()` on every fetch), so a broadcast
 * would announce a value the listeners already have. What was missing is
 * (a) mutual exclusion across tabs around the exchange and (b) a RE-READ once
 * the lock is held.
 *
 * (b) is the part a naive fix gets wrong, and it is the whole point of this
 * module: a mutex alone only serializes. The losing tab snapshots the refresh
 * token *before* it queues on the lock, so once it acquires it would present
 * the stale value it read — tripping exactly the revocation the coordination
 * exists to avoid. The lock is therefore held around a compare: if another
 * tab rotated while we waited, we adopt its pair and never touch the network.
 *
 * Deliberately NOT here — a backend grace window. Handing a replaying caller
 * the already-minted replacement would silently defeat the theft detection
 * #116 bought, and "allow one extra spend" reinstates the two-spends-of-one-
 * token behaviour #252 removed. The client could not tell the two cases apart
 * anyway: a concurrent-refresh loser and a genuine theft replay get the
 * identical detail from `auth.py`, so treating it as "safe to retry with the
 * stored token" would mask a real revocation. The failure is entirely inside
 * one browser — `localStorage` is per-origin and every login mints its own
 * family, so two devices never share a refresh token — which makes cross-tab
 * coordination sufficient on its own.
 *
 * Pure logic over injected ports: no DOM, no fetch, no globals, so the
 * coordination is testable in Node and all browser I/O stays in `api.ts`.
 */
import type { TokenPair } from "./types";

/** Name of the cross-tab Web Lock that serializes rotation exchanges. */
export const ROTATION_LOCK_NAME = "pulsegrid-refresh-rotation";

/** The token pair as it sits in shared storage. */
export interface StoredTokens {
  access: string | null;
  refresh: string | null;
}

/**
 * Everything the coordinator needs from its environment. `api.ts` binds these
 * to localStorage, fetch and Web Locks; a test binds them to doubles.
 */
export interface RotationPorts {
  /** The pair currently in shared storage (null fields when absent). */
  read(): StoredTokens;
  /** Persist a rotated pair. Called before the exchange resolves to any
   *  caller, so a tab that adopts can never read a storage state that lacks
   *  it — storage is written first, and only then is the result handed on. */
  write(tokens: TokenPair): void;
  /** Mutual exclusion across tabs. A platform without Web Locks passes the
   *  callback straight through; the compare below still narrows the race, and
   *  the failed-exchange recovery stops a loser from wiping the winner. */
  withLock<T>(name: string, fn: () => Promise<T>): Promise<T>;
  /** The network half: exchange one refresh token for a fresh pair, or null
   *  when the backend rejected it or the request failed. Must be called at
   *  most once per expiry, and only while holding the lock. */
  exchange(refreshToken: string): Promise<TokenPair | null>;
}

/**
 * An adopted pair. `token_type` is never persisted with the credentials, and
 * the backend's own default for it is `"bearer"` (`TokenPair.token_type` in
 * `backend/app/schemas.py`), so this fills in the value the server would have
 * sent rather than inventing one.
 */
function adoptedPair(access: string, refresh: string): TokenPair {
  return {
    access_token: access,
    refresh_token: refresh,
    token_type: "bearer",
  };
}

/**
 * Rotate the stored session exactly once per expiry, across every tab in this
 * browser, and resolve with the pair to use for the retry.
 *
 * Resolves null only when the session is genuinely unusable: nothing stored,
 * or the backend rejected the exchange and no other tab has since rotated.
 * Callers then take their normal logged-out path.
 */
export async function coordinateTokenRotation(
  ports: RotationPorts
): Promise<TokenPair | null> {
  const snapshot = ports.read();
  if (!snapshot.refresh) return null;

  return ports.withLock(ROTATION_LOCK_NAME, async () => {
    // RE-READ inside the lock — the step a serialize-only fix omits. `snapshot`
    // was taken before this tab queued, so it may be several network
    // round-trips stale by now.
    const current = ports.read();
    if (!current.refresh) return null;

    // Another tab already rotated while we waited: adopt its pair and do NOT
    // present `snapshot.refresh`. Presenting it would be a replay of a spent
    // token, which revokes the family the winner just minted into.
    if (current.access && current.refresh !== snapshot.refresh) {
      return adoptedPair(current.access, current.refresh);
    }

    const rotated = await ports.exchange(current.refresh);
    if (!rotated) {
      // Recovery for the platform with no mutual exclusion: our exchange lost
      // to another tab's, so the backend has already revoked the family and
      // there is nothing this tab can win by reporting failure — but the
      // winner's fresh pair is now in shared storage, and reporting failure
      // would make the caller wipe it and bounce every tab. Re-read once more
      // and adopt if it moved; only a storage state that still holds the
      // token we just presented means the session is really gone.
      const after = ports.read();
      if (after.access && after.refresh && after.refresh !== current.refresh) {
        return adoptedPair(after.access, after.refresh);
      }
      return null;
    }

    // Write to shared storage BEFORE handing the pair back, so the next tab to
    // acquire the lock (or to re-read per request) sees the rotation and never
    // re-presents the token we just spent.
    ports.write(rotated);
    return rotated;
  });
}