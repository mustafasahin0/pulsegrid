/**
 * Regression tests for the TOTP MFA login flow — the two-step password ->
 * challenge exchange in src/lib/api.ts.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies —
 * src/lib/api.ts is compiled with the repo's existing typescript devDep and
 * driven against a local mock API server.)
 *
 * Covered paths:
 *   1. password login for an MFA-enabled user returns a challenge (no
 *      tokens), and the client stores nothing yet
 *   2. mfaVerify with a valid code returns a TokenPair that setTokens stores
 *   3. mfaVerify with a bad code (401) stores nothing, attempts no
 *      /auth/refresh exchange, and does not bounce off the login page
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
const state = { refreshCalls: 0, loginCalls: 0, verifyCalls: 0 };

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
      sendJson(res, 200, {
        access_token: "access-refreshed",
        refresh_token: "refresh-refreshed",
        token_type: "bearer",
      });
      return;
    }
    if (req.method === "POST" && url.pathname === "/api/v1/auth/login") {
      state.loginCalls += 1;
      const parsed = body ? JSON.parse(body) : {};
      if (parsed.password === "mfa-password") {
        sendJson(res, 200, {
          mfa_required: true,
          challenge_token: "challenge-token-1",
          expires_in: 300,
        });
      } else {
        sendJson(res, 401, { detail: "Invalid email or password" });
      }
      return;
    }
    if (req.method === "POST" && url.pathname === "/api/v1/auth/mfa/verify") {
      state.verifyCalls += 1;
      const parsed = body ? JSON.parse(body) : {};
      if (
        parsed.challenge_token === "challenge-token-1" &&
        parsed.code === "123456"
      ) {
        sendJson(res, 200, {
          access_token: "access-mfa",
          refresh_token: "refresh-mfa",
          token_type: "bearer",
        });
      } else {
        sendJson(res, 401, { detail: "Invalid code" });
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
  location: { pathname: "/login", href: "" },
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
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-mfa-flow-"));
const apiModulePath = path.join(tmpDir, "api.cjs");
fs.writeFileSync(apiModulePath, compiled.outputText);
// api.ts require()s ./session-sync at load, so the sibling has to sit in the
// same temp dir. Plain .js in a package-less dir is CommonJS, which is what
// api.cjs's require resolves to.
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
const { api, ApiError, setTokens, getAccessToken } = createRequire(
  import.meta.url
)(apiModulePath);
fs.rmSync(tmpDir, { recursive: true, force: true });

// --- Helpers -------------------------------------------------------------------
function resetLoginPage() {
  store.clear();
  windowStub.location.pathname = "/login";
  windowStub.location.href = "";
  state.refreshCalls = 0;
  state.loginCalls = 0;
  state.verifyCalls = 0;
}

// --- Tests ---------------------------------------------------------------------
test("password login for an MFA user returns a challenge and stores no tokens", async () => {
  resetLoginPage();
  const result = await api.login("user@example.com", "mfa-password");
  assert.deepEqual(result, {
    mfa_required: true,
    challenge_token: "challenge-token-1",
    expires_in: 300,
  });
  assert.equal(state.loginCalls, 1);
  assert.equal(store.has("pulsegrid_access"), false, "no access token stored");
  assert.equal(store.has("pulsegrid_refresh"), false, "no refresh token stored");
  assert.equal(windowStub.location.href, "", "stays on the login page");
});

test("mfaVerify with a valid code returns a TokenPair that setTokens stores", async () => {
  resetLoginPage();
  const tokens = await api.mfaVerify("challenge-token-1", "123456");
  assert.deepEqual(tokens, {
    access_token: "access-mfa",
    refresh_token: "refresh-mfa",
    token_type: "bearer",
  });
  assert.equal(state.verifyCalls, 1);
  // The login page calls setTokens only after a successful verify.
  setTokens(tokens);
  assert.equal(getAccessToken(), "access-mfa");
  assert.equal(store.get("pulsegrid_refresh"), "refresh-mfa");
});

test("mfaVerify 401 stores nothing, never refreshes, and does not bounce", async () => {
  resetLoginPage();
  // A stale refresh token is present: a bad code must not spend it on a
  // /auth/refresh exchange ("/auth/mfa/verify" is in NO_REFRESH_PATHS).
  store.set("pulsegrid_refresh", "refresh-stale");
  await assert.rejects(() => api.mfaVerify("challenge-token-1", "000000"), (err) => {
    assert.ok(err instanceof ApiError);
    assert.equal(err.status, 401);
    return true;
  });
  assert.equal(state.verifyCalls, 1);
  assert.equal(state.refreshCalls, 0, "no refresh exchange for a bad code");
  assert.equal(store.has("pulsegrid_access"), false, "no access token stored");
  assert.equal(store.get("pulsegrid_refresh"), "refresh-stale", "session untouched");
  assert.equal(windowStub.location.href, "", "no bounce off the login page");
});
