/**
 * Regression test for issue #71 — the API client must use the stored refresh
 * token to silently renew an expired access session instead of bouncing every
 * 401 to /login.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies —
 * src/lib/api.ts is compiled with the repo's existing typescript devDep and
 * driven against a local mock API server.)
 *
 * Covered paths:
 *   1. expired access + valid refresh  -> exactly one exchange, request
 *      retried once, caller gets the 200 payload, tokens rotated in storage
 *   2. concurrent 401s                 -> single-flight: one POST /auth/refresh
 *      for the whole burst, every request still succeeds
 *   3. refresh rejected (401)          -> tokens cleared, bounce to /login,
 *      no retry of the original request
 *   4. 401 from an auth endpoint       -> credential failure: no refresh
 *      exchange is attempted (retrying could never succeed)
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
const state = { refreshCalls: 0, meCalls: 0, loginCalls: 0 };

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
    if (req.method === "POST" && url.pathname === "/api/v1/auth/login") {
      // Credentials always fail here: exercises the no-refresh-on-login path.
      state.loginCalls += 1;
      sendJson(res, 401, { detail: "Invalid email or password" });
      return;
    }
    if (req.method === "GET" && url.pathname === "/api/v1/auth/me") {
      state.meCalls += 1;
      if (req.headers.authorization === "Bearer access-new") {
        sendJson(res, 200, { user: { id: 1, email: "user@example.com" } });
      } else {
        sendJson(res, 401, { detail: "Not authenticated" });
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

// --- Compile src/lib/api.ts against the mock server --------------------------
process.env.NEXT_PUBLIC_API_URL = `http://127.0.0.1:${port}/api/v1`;
const compiled = ts.transpileModule(
  fs.readFileSync(path.join(frontendDir, "src/lib/api.ts"), "utf8"),
  {
    fileName: "api.ts",
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }
);
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-issue71-"));
const apiModulePath = path.join(tmpDir, "api.cjs");
fs.writeFileSync(apiModulePath, compiled.outputText);
// api.ts require()s ./session-sync at load (the cross-tab rotation policy,
// #259), so the sibling has to sit in the same temp dir. Plain .js in a
// package-less dir is CommonJS, which is what api.cjs's require resolves to.
fs.writeFileSync(
  path.join(tmpDir, "session-sync.js"),
  ts.transpileModule(
    fs.readFileSync(path.join(frontendDir, "src/lib/session-sync.ts"), "utf8"),
    {
      fileName: "session-sync.ts",
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        target: ts.ScriptTarget.ES2022,
      },
    }
  ).outputText
);
const { api, ApiError, getAccessToken } = createRequire(import.meta.url)(
  apiModulePath
);
fs.rmSync(tmpDir, { recursive: true, force: true });

// --- Helpers -------------------------------------------------------------------
function resetSession({ access = "access-old", refresh = "refresh-good" } = {}) {
  store.clear();
  if (access !== null) store.set("pulsegrid_access", access);
  if (refresh !== null) store.set("pulsegrid_refresh", refresh);
  windowStub.location.pathname = "/dashboard";
  windowStub.location.href = "";
  state.refreshCalls = 0;
  state.meCalls = 0;
  state.loginCalls = 0;
}

// --- Tests ---------------------------------------------------------------------
test("expired access token is refreshed once and the request retried", async () => {
  resetSession();
  const me = await api.me();
  assert.deepEqual(me, { user: { id: 1, email: "user@example.com" } });
  assert.equal(state.refreshCalls, 1, "exactly one /auth/refresh exchange");
  assert.equal(state.meCalls, 2, "original request + one retry");
  assert.equal(getAccessToken(), "access-new", "rotated tokens stored");
  assert.equal(store.get("pulsegrid_refresh"), "refresh-new");
  assert.equal(windowStub.location.href, "", "no bounce to /login");
});

test("concurrent 401s share a single refresh exchange (single-flight)", async () => {
  resetSession();
  const [first, second] = await Promise.all([api.me(), api.me()]);
  assert.deepEqual(first, second);
  assert.equal(state.refreshCalls, 1, "one exchange for the whole burst");
  assert.equal(state.meCalls, 4, "2 original requests + 2 retries");
  assert.equal(getAccessToken(), "access-new");
  assert.equal(windowStub.location.href, "");
});

test("rejected refresh token clears the session and bounces to /login", async () => {
  resetSession({ refresh: "refresh-bad" });
  await assert.rejects(() => api.me(), (err) => {
    assert.ok(err instanceof ApiError);
    assert.equal(err.status, 401);
    return true;
  });
  assert.equal(state.refreshCalls, 1, "the exchange was attempted once");
  assert.equal(state.meCalls, 1, "no retry after a failed refresh");
  assert.equal(store.has("pulsegrid_access"), false, "access cleared");
  assert.equal(store.has("pulsegrid_refresh"), false, "refresh cleared");
  assert.equal(windowStub.location.href, "/login");
});

test("401 from an auth endpoint never triggers a refresh exchange", async () => {
  resetSession();
  await assert.rejects(
    () => api.login("user@example.com", "wrong-password"),
    (err) => {
      assert.ok(err instanceof ApiError);
      assert.equal(err.status, 401);
      return true;
    }
  );
  assert.equal(state.loginCalls, 1);
  assert.equal(state.refreshCalls, 0, "credential failures are not retried");
  // Existing bounce semantics for non-login-page 401s are unchanged.
  assert.equal(windowStub.location.href, "/login");
});