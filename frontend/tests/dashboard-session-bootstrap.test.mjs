/**
 * Held-out regression test for issue #200 — the dashboard layout must not
 * wipe the session on any /auth/me error, and must not mount gated children
 * with no identity.
 *
 * The issue says:
 *
 *   "The dashboard layout fetches /auth/me on mount and, in the catch
 *    handler, unconditionally calls clearTokens() and router.replace(/login)
 *    for EVERY error class - HTTP 500, network TypeError ..., and 401 alike.
 *    ... Separately, .finally(() => setReady(true)) flips the gate the moment
 *    the failed request settles, so all dashboard children mount and fire
 *    their own requests with me=null while the /login redirect is still in
 *    flight. ... Suggested fix direction: clear tokens and redirect only on
 *    401 in the layout catch (matching api.ts), surface other errors with a
 *    retryable/recoverable state instead of destroying the session, and do
 *    not flip ready/setReady(true) into the gated subtree on failure - keep
 *    the leaf gate closed (or render an error/retry shell) until me resolves
 *    or the user is actually redirected."
 *
 * Assertions are derived from that requirement text, NOT from the
 * implementation. The behavioral tests drive the real lib/api.ts request()
 * path against a mock backend (exactly like auth-refresh.test.mjs) through
 * the extracted bootstrap unit, so the error-classification contract —
 * "only a rejected session (401) signs the user out" — is proven by
 * execution. The source-text tests are the wiring provers: they fail on the
 * unfixed layout (catch-all clearTokens + finally-flip setReady gate, no
 * bootstrap delegation, no retryable shell) and pass once the layout routes
 * the /auth/me failure classes through the tested module and gates the
 * subtree on a resolved identity.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies —
 * src/lib/api.ts and src/lib/session-bootstrap.ts are compiled with the
 * repo's existing typescript devDep and driven against a local mock API
 * server.)
 *
 * Covered paths:
 *   1. HTTP 500 on /auth/me      -> retryable failure; tokens preserved;
 *                                   no redirect; no refresh exchange
 *   2. network failure (TypeError) -> retryable failure; tokens preserved
 *   3. rejected session (401, refresh refused) -> signed-out: tokens
 *      cleared, redirect requested (API client bounce preserved)
 *   4. expired access + valid refresh  -> resolved via the client's silent
 *      refresh; no sign-out
 *   5. stale-org 403 (#80)        -> slug cleared once, retry resolves;
 *      session preserved
 *   6. stale-org 403 whose retry 500s -> retryable failure; session
 *      preserved (the retry's error class is classified, not the original)
 *   7. persistent 403 without a stale slug -> retryable failure; only 401
 *      ever signs out
 *   8. successful bootstrap       -> resolved with the identity payload
 *   9. layout wiring: bootstrapSession imported + called; exactly one
 *      clearTokens() left (the explicit sign-out handler); the finally-flip
 *      setReady gate is gone; the identity gate precedes {children}
 *  10. layout failure state is retryable (setAttempt re-run affordance)
 */
import { test, after } from "node:test";
import assert from "node:assert/strict";
import http from "node:http";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";
import ts from "typescript";

const frontendDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);

// --- Mock backend -----------------------------------------------------------
const state = { meMode: "ok", meCalls: 0, refreshCalls: 0 };

const ME = {
  user: { id: 1, email: "user@example.com", full_name: "Test User" },
  organization: {
    id: 10,
    name: "Acme",
    slug: "acme",
    plan: "pro",
    max_monitors: 50,
    brand_color: null,
    logo_url: null,
    announcement_banner: null,
    created_at: "2026-01-01T00:00:00Z",
  },
  role: "admin",
};

function sendJson(res, status, obj) {
  const json = JSON.stringify(obj);
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Content-Length": Buffer.byteLength(json),
  });
  res.end(json);
}

const server = http.createServer((req, res) => {
  const url = new URL(req.url, "http://127.0.0.1");
  // Simulate a connection-level network failure: destroy the socket before
  // any response is sent, so fetch() rejects with a TypeError like a backend
  // that is briefly down. This must happen SYNCHRONOUSLY — destroying from
  // inside the request's "end" handler over a reused keep-alive connection
  // leaves undici's request promise dangling forever with no pending handles
  // (reproduced on Node 26: the test hangs instead of rejecting).
  if (state.meMode === "network-down" && url.pathname === "/api/v1/auth/me") {
    req.destroy();
    return;
  }
  let body = "";
  req.on("data", (chunk) => (body += chunk));
  req.on("end", () => {
    if (req.method === "POST" && url.pathname === "/api/v1/auth/refresh") {
      state.refreshCalls += 1;
      const parsed = body ? JSON.parse(body) : {};
      if (parsed.refresh_token === "refresh-good") {
        sendJson(res, 200, {
          access_token: "access-new",
          refresh_token: "refresh-new",
          token_type: "bearer",
        });
      } else {
        sendJson(res, 401, { detail: "Invalid refresh token" });
      }
      return;
    }
    if (req.method === "GET" && url.pathname === "/api/v1/auth/me") {
      state.meCalls += 1;
      const orgSlug = req.headers["x-org-slug"];
      switch (state.meMode) {
        case "ok":
          sendJson(res, 200, ME);
          break;
        case "500":
          sendJson(res, 500, { detail: "Internal server error" });
          break;
        case "401":
          sendJson(res, 401, { detail: "Not authenticated" });
          break;
        case "403":
          sendJson(res, 403, { detail: "Forbidden" });
          break;
        case "403-stale":
          // The stale selected org 403s; once the client drops X-Org-Slug
          // the default org answers normally (issue #80 semantics).
          if (orgSlug) {
            sendJson(res, 403, { detail: "Forbidden: org membership revoked" });
          } else {
            sendJson(res, 200, ME);
          }
          break;
        case "403-then-500":
          // First attempt: stale-org 403. The bootstrap clears the slug and
          // retries; the retry hits a transient 500 (#200 must NOT sign out).
          if (state.meCalls === 1) {
            sendJson(res, 403, { detail: "Forbidden" });
          } else {
            sendJson(res, 500, { detail: "Internal server error" });
          }
          break;
        case "401-then-ok-on-fresh":
          // Expired access token; after the silent refresh the client retries
          // with the rotated access token (#71 path).
          if (req.headers.authorization === "Bearer access-new") {
            sendJson(res, 200, ME);
          } else {
            sendJson(res, 401, { detail: "Not authenticated" });
          }
          break;
        default:
          sendJson(res, 404, { detail: "not found" });
      }
      return;
    }
    sendJson(res, 404, { detail: "not found" });
  });
});

await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const port = server.address().port;
after(() => server.close());

// --- Browser-environment stubs ----------------------------------------------
const store = new Map();
const windowStub = {
  localStorage: {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key),
  },
  location: { pathname: "/dashboard", href: "" },
};
globalThis.window = windowStub;

// The bootstrap surfaces non-401 failures via console.error (preserved from
// the unfixed layout's "surface other errors" behavior); capture instead of
// printing, and assert the failure was surfaced rather than swallowed.
const logged = [];
const origConsoleError = console.error;
console.error = (...args) => logged.push(args.map(String).join(" "));
after(() => {
  console.error = origConsoleError;
});

// --- Compile the real modules against the mock server ------------------------
// session-bootstrap.js require()s ./api at load, and api.js require()s
// ./session-sync at load (#259), so all three land as CommonJS .js files in
// the same temp dir.
process.env.NEXT_PUBLIC_API_URL = `http://127.0.0.1:${port}/api/v1`;
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-issue200-"));
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const compilerOptions = {
  module: ts.ModuleKind.CommonJS,
  target: ts.ScriptTarget.ES2022,
};
for (const [srcRel, outName] of [
  ["src/lib/api.ts", "api.js"],
  ["src/lib/session-sync.ts", "session-sync.js"],
  ["src/lib/session-bootstrap.ts", "session-bootstrap.js"],
]) {
  const compiled = ts.transpileModule(
    fs.readFileSync(path.join(frontendDir, srcRel), "utf8"),
    { fileName: srcRel, compilerOptions }
  );
  fs.writeFileSync(path.join(tmpDir, outName), compiled.outputText);
}
const { bootstrapSession } = createRequire(import.meta.url)(
  path.join(tmpDir, "session-bootstrap.js")
);

// --- Helpers -------------------------------------------------------------------
let redirects = 0;
const redirectToLogin = () => {
  redirects += 1;
};

function resetSession({
  access = "access-old",
  refresh = "refresh-good",
  orgSlug = null,
  meMode = "ok",
} = {}) {
  store.clear();
  if (access !== null) store.set("pulsegrid_access", access);
  if (refresh !== null) store.set("pulsegrid_refresh", refresh);
  if (orgSlug !== null) store.set("pulsegrid_org", orgSlug);
  windowStub.location.pathname = "/dashboard";
  windowStub.location.href = "";
  state.meMode = meMode;
  state.meCalls = 0;
  state.refreshCalls = 0;
  redirects = 0;
  logged.length = 0;
}

// --- Behavioral tests: error-class classification ------------------------------
test("a 500 on /auth/me keeps the session and reports a retryable failure (#200)", async () => {
  resetSession({ meMode: "500" });
  const result = await bootstrapSession(redirectToLogin);
  assert.equal(result.kind, "failed", "a 500 must not sign the user out");
  assert.match(result.message, /Internal server error/);
  assert.equal(
    store.get("pulsegrid_access"),
    "access-old",
    "access token preserved across a transient server error"
  );
  assert.equal(
    store.get("pulsegrid_refresh"),
    "refresh-good",
    "refresh token preserved across a transient server error"
  );
  assert.equal(redirects, 0, "no redirect to /login on a 500");
  assert.equal(state.refreshCalls, 0, "a 500 is not a 401 — no refresh exchange");
  assert.ok(
    logged.some((line) => line.includes("Internal server error")),
    "the failure must be surfaced, not swallowed"
  );
});

test("a network failure on /auth/me keeps the session and reports a retryable failure (#200)", async () => {
  resetSession({ meMode: "network-down" });
  const result = await bootstrapSession(redirectToLogin);
  assert.equal(result.kind, "failed", "a network blip must not sign the user out");
  assert.ok(
    typeof result.message === "string" && result.message.length > 0,
    "the failure must carry a message for the retry shell"
  );
  assert.equal(store.get("pulsegrid_access"), "access-old");
  assert.equal(store.get("pulsegrid_refresh"), "refresh-good");
  assert.equal(redirects, 0, "no redirect to /login on a network failure");
});

test("a rejected session (401, refresh refused) clears the tokens and redirects", async () => {
  resetSession({ access: "access-old", refresh: "refresh-bad", meMode: "401" });
  const result = await bootstrapSession(redirectToLogin);
  assert.equal(result.kind, "signed-out");
  assert.equal(redirects, 1, "the layout's redirect is requested exactly once");
  assert.equal(store.has("pulsegrid_access"), false, "access cleared");
  assert.equal(store.has("pulsegrid_refresh"), false, "refresh cleared");
  assert.equal(
    windowStub.location.href,
    "/login",
    "the API client's own 401 bounce is preserved"
  );
});

test("an expired access token with a valid refresh resolves without signing out", async () => {
  resetSession({
    access: "access-old",
    refresh: "refresh-good",
    meMode: "401-then-ok-on-fresh",
  });
  const result = await bootstrapSession(redirectToLogin);
  assert.equal(result.kind, "resolved");
  assert.deepEqual(result.me, ME);
  assert.equal(redirects, 0, "a silently renewed session is not rejected");
  assert.equal(store.get("pulsegrid_access"), "access-new", "tokens rotated");
});

test("a stale-org 403 clears the slug and resolves on retry (#80 preserved)", async () => {
  resetSession({ orgSlug: "stale-org", meMode: "403-stale" });
  const result = await bootstrapSession(redirectToLogin);
  assert.equal(result.kind, "resolved");
  assert.deepEqual(result.me, ME);
  assert.equal(store.has("pulsegrid_org"), false, "stale slug cleared once");
  assert.equal(store.get("pulsegrid_access"), "access-old", "session preserved");
  assert.equal(redirects, 0);
  assert.equal(state.meCalls, 2, "one retry after clearing the slug");
});

test("a stale-org 403 whose retry 500s keeps the session (#200)", async () => {
  resetSession({ orgSlug: "stale-org", meMode: "403-then-500" });
  const result = await bootstrapSession(redirectToLogin);
  assert.equal(
    result.kind,
    "failed",
    "the retry's transient 500 must not sign the user out"
  );
  assert.equal(store.has("pulsegrid_org"), false, "stale slug still cleared");
  assert.equal(store.get("pulsegrid_access"), "access-old", "session preserved");
  assert.equal(redirects, 0);
});

test("a persistent 403 without a stale slug keeps the session (#200: only 401 signs out)", async () => {
  resetSession({ meMode: "403" });
  const result = await bootstrapSession(redirectToLogin);
  assert.equal(result.kind, "failed");
  assert.equal(store.get("pulsegrid_access"), "access-old");
  assert.equal(store.get("pulsegrid_refresh"), "refresh-good");
  assert.equal(redirects, 0, "403 is not a session rejection");
});

test("a successful bootstrap resolves with the identity payload", async () => {
  resetSession({ meMode: "ok" });
  const result = await bootstrapSession(redirectToLogin);
  assert.equal(result.kind, "resolved");
  assert.deepEqual(result.me, ME);
  assert.equal(store.get("pulsegrid_access"), "access-old");
  assert.equal(redirects, 0);
});

// --- Source-text tests: the layout wiring (#200 bug provers) -------------------
const LAYOUT_REL = path.join("src", "app", "dashboard", "layout.tsx");
const layoutSrc = fs.readFileSync(path.join(frontendDir, LAYOUT_REL), "utf8");

test("the dashboard layout delegates /auth/me failures to bootstrapSession (#200)", () => {
  // The unfixed layout inlined a catch-all sign-out in the /auth/me catch;
  // the fixed layout routes the failure classes through the tested module.
  assert.match(
    layoutSrc,
    /import\s*\{[^}]*\bbootstrapSession\b[^}]*\}\s*from\s*["']@\/lib\/session-bootstrap["']/,
    "dashboard layout does not import bootstrapSession — the #200 fix is not wired"
  );
  assert.match(
    layoutSrc,
    /bootstrapSession\(/,
    "bootstrapSession is imported but never called"
  );
});

test("the layout destroys the session only in the explicit sign-out handler (#200)", () => {
  // The unfixed layout called clearTokens() twice: once in the /auth/me catch
  // (every error class) and once in the sign-out handler. After the fix the
  // ONLY session destruction left in the layout is the user-initiated
  // sign-out; the 401 path lives in the bootstrap module (which the
  // behavioral tests above pin).
  const clearCalls = layoutSrc.match(/clearTokens\(\)/g) || [];
  assert.equal(
    clearCalls.length,
    1,
    `expected exactly one clearTokens() call (the sign-out handler); found ` +
      `${clearCalls.length} — the /auth/me failure path must not destroy the session (#200)`
  );
});

test("the finally-flip readiness gate is gone and the identity gate precedes {children} (#200)", () => {
  // The unfixed layout flipped setReady(true) in a .finally(), mounting the
  // gated subtree with me=null the moment the failed request settled.
  assert.ok(
    !/setReady/.test(layoutSrc),
    "the finally-flip setReady gate is still present — gated children can " +
      "mount with a null identity (#200)"
  );
  // Readiness is now derived from the resolved identity: the layout bails
  // out while me === null (loading, 401 redirect in flight, or retrying)
  // BEFORE the {children} mount point can render.
  const gate = layoutSrc.indexOf("me === null");
  const childrenMount = layoutSrc.indexOf("{children}");
  assert.ok(gate !== -1, "no `me === null` gate before the dashboard renders");
  assert.ok(childrenMount !== -1, "expected the gated {children} mount point");
  assert.ok(
    gate < childrenMount,
    "the identity gate must precede the {children} mount"
  );
});

test("the failure state is retryable, not a dead end (#200)", () => {
  assert.match(
    layoutSrc,
    /meError/,
    "no retryable error state in the layout — a non-401 failure would be " +
      "invisible or fatal"
  );
  assert.match(
    layoutSrc,
    /setAttempt\(/,
    "no retry affordance wired in the layout — the error shell must be able " +
      "to re-run the bootstrap"
  );
});