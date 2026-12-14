/**
 * Held-out regression test for issue #130 — the org-invite accept flow must be
 * reachable from the frontend. The issue says:
 *
 *   "Add an accept-invite page/route (token via query param or paste field)
 *    that calls api.acceptInvite: anonymous invitees set name+password
 *    (existing-account collision error already handled backend-side),
 *    signed-in users accept with their matching account; on success call
 *    setTokens and redirect to /dashboard. Show a real magic-link URL in the
 *    settings invite banner instead of the bare token."
 *
 * The assertions below are derived from that requirement text — NOT from the
 * implementation. The security constraint (invite tokens are secrets) is
 * asserted directly: the magic link must carry the token in the URL *fragment*
 * so it is never sent to a server, leaked via Referer, or logged.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies —
 * src/lib/api.ts and src/lib/invite.ts are compiled with the repo's existing
 * typescript devDep and driven against a local mock API server, exactly like
 * auth-refresh.test.mjs.)
 *
 * Covered paths:
 *   1. the settings banner magic link puts the token in #fragment, never ?query
 *   2. the hash parser reads #token=… and ignores anything else
 *   3. anonymous invitee posts token+password+name; setTokens stores the session
 *   4. signed-in user posts the bare token with an Authorization header
 *   5. existing-account collision surfaces the backend 409 (no session stored)
 *   6. an expired invite surfaces the backend 410 (expiry semantics preserved)
 *   7. an email mismatch for a signed-in user surfaces the backend 403
 *   8. the pending token is remembered per-tab in sessionStorage (survives the
 *      /login round trip without ever re-entering a URL)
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
const seen = { calls: 0, bodies: [], headers: [] };
const TOKENS = {
  access_token: "access-joined",
  refresh_token: "refresh-joined",
  token_type: "bearer",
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
  let body = "";
  req.on("data", (chunk) => (body += chunk));
  req.on("end", () => {
    if (req.method === "POST" && url.pathname === "/api/v1/auth/accept-invite") {
      seen.calls += 1;
      const parsed = body ? JSON.parse(body) : {};
      seen.bodies.push(parsed);
      seen.headers.push(req.headers);
      // Mirror the backend's real error contract (backend/app/api/v1/auth.py).
      if (parsed.token === "expired-token") {
        return sendJson(res, 410, { detail: "Invite has expired" });
      }
      if (parsed.token === "taken-token") {
        return sendJson(res, 409, {
          detail: "Email already registered — sign in, then accept the invite",
        });
      }
      if (parsed.token === "mismatch-token") {
        if (req.headers.authorization) {
          return sendJson(res, 403, {
            detail: "This invite was sent to a different email address",
          });
        }
        return sendJson(res, 401, {
          detail:
            "Provide a password to create an account, or sign in and retry to join an existing account",
        });
      }
      return sendJson(res, 200, TOKENS);
    }
    sendJson(res, 404, { detail: "not found" });
  });
});

await new Promise((resolve) => server.listen(0, "127.0.0.1", resolve));
const port = server.address().port;
after(() => server.close());

// --- Browser-environment stubs ----------------------------------------------
function backing(store) {
  return {
    getItem: (key) => (store.has(key) ? store.get(key) : null),
    setItem: (key, value) => store.set(key, String(value)),
    removeItem: (key) => store.delete(key),
  };
}
const localStore = new Map();
const sessionStore = new Map();
const windowStub = {
  localStorage: backing(localStore),
  sessionStorage: backing(sessionStore),
  location: { pathname: "/invite", href: "", hash: "" },
};
globalThis.window = windowStub;

// --- Compile the real modules against the mock server ------------------------
process.env.NEXT_PUBLIC_API_URL = `http://127.0.0.1:${port}/api/v1`;
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-issue130-"));
function compile(srcFile, outFile) {
  const compiled = ts.transpileModule(
    fs.readFileSync(path.join(frontendDir, srcFile), "utf8"),
    {
      fileName: path.basename(srcFile),
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2022,
      },
    }
  );
  fs.writeFileSync(path.join(tmpDir, outFile), compiled.outputText);
}
// invite.ts requires ./api at load time, and api.js requires ./session-sync at
// load (#259), so all three must sit in the same tmp dir (plain .js in a
// package-less dir is CommonJS, and Node caches the shared api instance).
compile("src/lib/api.ts", "api.js");
compile("src/lib/session-sync.ts", "session-sync.js");
compile("src/lib/invite.ts", "invite.js");
const requireFn = createRequire(import.meta.url);
const { api, ApiError, getAccessToken } = requireFn(path.join(tmpDir, "api.js"));
const invite = requireFn(path.join(tmpDir, "invite.js"));
fs.rmSync(tmpDir, { recursive: true, force: true });

// --- Helpers ----------------------------------------------------------------
function reset({ access = null, refresh = null } = {}) {
  localStore.clear();
  sessionStore.clear();
  if (access) localStore.set("pulsegrid_access", access);
  if (refresh) localStore.set("pulsegrid_refresh", refresh);
  windowStub.location.pathname = "/invite";
  windowStub.location.href = "";
  windowStub.location.hash = "";
  seen.calls = 0;
  seen.bodies.length = 0;
  seen.headers.length = 0;
}

// --- Tests ------------------------------------------------------------------

test("the banner magic link carries the token in the fragment, never the query", () => {
  const url = invite.buildInviteAcceptUrl(
    "https://app.pulsegrid.example",
    "abc123"
  );
  assert.equal(url, "https://app.pulsegrid.example/invite#token=abc123");
  // A query-param token leaks via Referer headers, server access logs, browser
  // history and analytics; the fragment is never sent to any server.
  assert.ok(!url.includes("?token="), "token must not be a query parameter");
  assert.ok(url.includes("#token=abc123"), "token must travel in the fragment");
  assert.ok(
    url.endsWith("/invite#token=abc123"),
    "must target the invite accept route"
  );
  // Trailing slashes on the origin must not produce a double slash.
  const slashed = invite.buildInviteAcceptUrl("https://app.example/", "t");
  assert.equal(slashed, "https://app.example/invite#token=t");
});

test("parseInviteTokenFromHash reads #token=… and ignores everything else", () => {
  assert.equal(invite.parseInviteTokenFromHash("#token=xyz"), "xyz");
  assert.equal(invite.parseInviteTokenFromHash("token=xyz"), "xyz");
  assert.equal(invite.parseInviteTokenFromHash("#foo=bar"), null);
  assert.equal(invite.parseInviteTokenFromHash("#token="), null);
  assert.equal(invite.parseInviteTokenFromHash(""), null);
  assert.equal(invite.parseInviteTokenFromHash("#a=1&token=xyz"), "xyz");
});

test("anonymous invitee accepts with token+password+name; session stored", async () => {
  reset();
  invite.storePendingInviteToken("good-token"); // as the page does after resolving
  const tokens = await invite.acceptInviteAsNewUser({
    token: "good-token",
    password: "password123",
    name: "Ada Lovelace",
  });
  assert.equal(seen.calls, 1, "exactly one accept-invite call");
  assert.deepEqual(seen.bodies[0], {
    token: "good-token",
    password: "password123",
    name: "Ada Lovelace",
  });
  assert.deepEqual(tokens, TOKENS);
  // setTokens ran: the joined session is in localStorage.
  assert.equal(getAccessToken(), "access-joined");
  assert.equal(localStore.get("pulsegrid_refresh"), "refresh-joined");
  assert.equal(
    invite.getPendingInviteToken(),
    null,
    "pending token cleared on success"
  );
});

test("signed-in user accepts with their account; Authorization is sent", async () => {
  reset({ access: "access-existing", refresh: "refresh-existing" });
  const tokens = await invite.acceptInviteAsSignedIn("good-token");
  assert.equal(seen.calls, 1);
  assert.deepEqual(seen.bodies[0], { token: "good-token" });
  assert.equal(
    seen.headers[0].authorization,
    "Bearer access-existing",
    "the signed-in session authenticates the accept"
  );
  // The backend rotates the session on join (#116); the fresh pair is stored.
  assert.equal(getAccessToken(), "access-joined");
  assert.equal(localStore.get("pulsegrid_refresh"), "refresh-joined");
});

test("existing-account collision surfaces the backend 409 and stores nothing", async () => {
  reset();
  await assert.rejects(
    () =>
      invite.acceptInviteAsNewUser({
        token: "taken-token",
        password: "password123",
      }),
    (err) => {
      assert.ok(err instanceof ApiError);
      assert.equal(err.status, 409);
      assert.match(err.message, /already registered/i);
      return true;
    }
  );
  assert.equal(getAccessToken(), null, "no session is stored on collision");
});

test("expired invite surfaces the backend 410 (expiry semantics preserved)", async () => {
  reset();
  await assert.rejects(
    () =>
      invite.acceptInviteAsNewUser({
        token: "expired-token",
        password: "password123",
      }),
    (err) => {
      assert.ok(err instanceof ApiError);
      assert.equal(err.status, 410);
      assert.match(err.message, /expired/i);
      return true;
    }
  );
  assert.equal(getAccessToken(), null);
});

test("email mismatch for a signed-in user surfaces the backend 403", async () => {
  reset({ access: "access-wrong-account" });
  await assert.rejects(
    () => invite.acceptInviteAsSignedIn("mismatch-token"),
    (err) => {
      assert.ok(err instanceof ApiError);
      assert.equal(err.status, 403);
      assert.match(err.message, /different email/i);
      return true;
    }
  );
});

test("the pending token is remembered per-tab in sessionStorage, not a URL", () => {
  reset();
  const resolved = invite.resolveInviteToken("#token=roundtrip");
  assert.equal(resolved, "roundtrip");
  // Stored for this tab so a /login round trip does not lose it …
  assert.equal(
    sessionStore.get(invite.PENDING_INVITE_KEY),
    "roundtrip"
  );
  assert.equal(invite.getPendingInviteToken(), "roundtrip");
  // … and can be cleared once the invite is consumed.
  invite.clearPendingInviteToken();
  assert.equal(invite.getPendingInviteToken(), null);
  // With no fragment and nothing stored, resolution yields null.
  reset();
  assert.equal(invite.resolveInviteToken(""), null);
  assert.equal(invite.resolveInviteToken("#nope=1"), null);
});