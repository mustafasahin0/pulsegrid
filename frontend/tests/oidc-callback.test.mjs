/**
 * Regression tests for the OIDC SSO client in src/lib/api.ts: public
 * provider discovery, callback handling (authenticated / link_required),
 * explicit linking, and the authorize-URL builder.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies —
 * src/lib/api.ts is compiled with the repo's existing typescript devDep and
 * driven against a local mock API server.)
 *
 * Covered paths:
 *   1. listPublicOidcProviders returns the org's enabled providers
 *   2. oidcCallback authenticated passes tokens through untouched
 *   3. oidcCallback 401 does NOT trigger a /auth/refresh exchange
 *      ("/auth/oidc/callback" is in NO_REFRESH_PATHS)
 *   4. oidcCallback link_required passes the link token through, and
 *      oidcLink 410 does not refresh either
 *   5. oidcAuthorizeUrl builds an encoded authorize URL
 *   6. admin create/list and unlink round-trip against the mock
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
const state = { refreshCalls: 0, callbackCalls: 0, linkCalls: 0 };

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
    if (req.method === "GET" && url.pathname === "/api/v1/auth/oidc/providers") {
      sendJson(res, 200, [
        {
          org_slug: url.searchParams.get("org_slug"),
          provider_slug: "corporate",
          display_name: "Corporate IdP",
        },
      ]);
      return;
    }
    if (req.method === "POST" && url.pathname === "/api/v1/auth/oidc/callback") {
      state.callbackCalls += 1;
      const parsed = body ? JSON.parse(body) : {};
      if (parsed.code === "good-code" && parsed.state === "state-1") {
        sendJson(res, 200, {
          status: "authenticated",
          access_token: "access-oidc",
          refresh_token: "refresh-oidc",
          token_type: "bearer",
        });
      } else if (parsed.code === "link-code" && parsed.state === "state-1") {
        sendJson(res, 200, {
          status: "link_required",
          link_token: "link-token-1",
          expires_in: 600,
        });
      } else {
        sendJson(res, 401, { detail: "Invalid IdP response" });
      }
      return;
    }
    if (req.method === "POST" && url.pathname === "/api/v1/auth/oidc/link") {
      state.linkCalls += 1;
      const parsed = body ? JSON.parse(body) : {};
      if (parsed.link_token === "link-token-1") {
        sendJson(res, 200, { status: "linked" });
      } else {
        sendJson(res, 410, { detail: "Link token is expired or already used" });
      }
      return;
    }
    if (req.method === "GET" && url.pathname === "/api/v1/auth/oidc/links") {
      sendJson(res, 200, [
        {
          provider_id: 7,
          provider_slug: "corporate",
          display_name: "Corporate IdP",
          issuer: "https://idp.example",
          linked_at: "2026-01-01T00:00:00Z",
        },
      ]);
      return;
    }
    if (req.method === "DELETE" && url.pathname === "/api/v1/auth/oidc/link/7") {
      res.writeHead(204);
      res.end();
      return;
    }
    if (req.method === "GET" && url.pathname === "/api/v1/oidc-providers") {
      sendJson(res, 200, {
        items: [
          {
            id: 1,
            org_id: 1,
            slug: "corporate",
            display_name: "Corporate IdP",
            issuer_url: "https://idp.example",
            client_id: "pulsegrid-client",
            enabled: true,
            scopes: "openid email profile",
            has_client_secret: true,
            discovery_verified_at: null,
            created_at: "2026-01-01T00:00:00Z",
            updated_at: "2026-01-01T00:00:00Z",
          },
        ],
        total: 1,
        limit: 50,
        offset: 0,
      });
      return;
    }
    if (req.method === "POST" && url.pathname === "/api/v1/oidc-providers") {
      const parsed = body ? JSON.parse(body) : {};
      sendJson(res, 201, {
        id: 1,
        org_id: 1,
        slug: parsed.slug,
        display_name: parsed.display_name,
        issuer_url: parsed.issuer_url,
        client_id: parsed.client_id,
        enabled: true,
        scopes: "openid email profile",
        has_client_secret: true,
        discovery_verified_at: null,
        created_at: "2026-01-01T00:00:00Z",
        updated_at: "2026-01-01T00:00:00Z",
        client_secret: parsed.client_secret,
      });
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
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-oidc-flow-"));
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
const { api, ApiError, oidcAuthorizeUrl } = createRequire(import.meta.url)(
  apiModulePath
);
fs.rmSync(tmpDir, { recursive: true, force: true });

// --- Helpers -------------------------------------------------------------------
function resetState() {
  store.clear();
  windowStub.location.pathname = "/login";
  windowStub.location.href = "";
  state.refreshCalls = 0;
  state.callbackCalls = 0;
  state.linkCalls = 0;
}

// --- Tests ---------------------------------------------------------------------
test("listPublicOidcProviders returns the org's enabled providers", async () => {
  resetState();
  const providers = await api.listPublicOidcProviders("acme corp");
  assert.equal(providers.length, 1);
  assert.equal(providers[0].provider_slug, "corporate");
  assert.equal(providers[0].org_slug, "acme corp", "slug is URL-encoded");
});

test("oidcCallback authenticated passes tokens through untouched", async () => {
  resetState();
  const result = await api.oidcCallback("good-code", "state-1");
  assert.deepEqual(result, {
    status: "authenticated",
    access_token: "access-oidc",
    refresh_token: "refresh-oidc",
    token_type: "bearer",
  });
  assert.equal(state.callbackCalls, 1);
  assert.equal(store.has("pulsegrid_access"), false, "caller owns setTokens");
});

test("oidcCallback 401 never triggers a refresh exchange", async () => {
  resetState();
  store.set("pulsegrid_refresh", "refresh-stale");
  await assert.rejects(() => api.oidcCallback("bad-code", "state-1"), (err) => {
    assert.ok(err instanceof ApiError);
    assert.equal(err.status, 401);
    return true;
  });
  assert.equal(state.callbackCalls, 1);
  assert.equal(state.refreshCalls, 0, "no refresh exchange for a bad callback");
  assert.equal(store.get("pulsegrid_refresh"), "refresh-stale", "session untouched");
});

test("link_required passes the link token through; oidcLink 410 never refreshes", async () => {
  resetState();
  store.set("pulsegrid_refresh", "refresh-stale");
  const result = await api.oidcCallback("link-code", "state-1");
  assert.deepEqual(result, {
    status: "link_required",
    link_token: "link-token-1",
    expires_in: 600,
  });
  await assert.rejects(() => api.oidcLink("spent-token"), (err) => {
    assert.ok(err instanceof ApiError);
    assert.equal(err.status, 410);
    return true;
  });
  assert.equal(state.refreshCalls, 0, "no refresh exchange for a spent link token");
  assert.equal(store.has("pulsegrid_access"), false, "link token is not persisted");
  assert.deepEqual(await api.oidcLink("link-token-1"), { status: "linked" });
  assert.equal(state.linkCalls, 2);
});

test("oidcAuthorizeUrl builds an encoded authorize URL", () => {
  resetState();
  assert.equal(
    oidcAuthorizeUrl("acme corp", "corp/idp"),
    `http://127.0.0.1:${port}/api/v1/auth/oidc/acme%20corp/corp%2Fidp/authorize`
  );
});

test("admin provider create/list and unlink round-trip", async () => {
  resetState();
  const created = await api.createOidcProvider({
    slug: "corporate",
    display_name: "Corporate IdP",
    issuer_url: "https://idp.example",
    client_id: "pulsegrid-client",
    client_secret: "initial-secret",
  });
  assert.equal(created.id, 1);
  assert.equal(created.client_secret, "initial-secret", "shown once on create");
  const listed = await api.listOidcProviders();
  assert.equal(listed.total, 1);
  assert.equal("client_secret" in listed.items[0], false, "reads hide the secret");
  assert.equal(listed.items[0].has_client_secret, true);
  assert.equal((await api.listMyOidcLinks()).length, 1);
  assert.equal(await api.oidcUnlink(7), undefined, "204 maps to undefined");
});
