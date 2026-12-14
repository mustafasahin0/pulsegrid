/**
 * Regression test for issue #214 — the five blob-download export helpers must
 * ride the same silent token refresh (#71) as the JSON request helper instead
 * of surfacing a 401 as an auth error on an idle tab.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies —
 * src/lib/api.ts is compiled with the repo's existing typescript devDep and
 * driven against a local mock API server, mirroring auth-refresh.test.mjs.)
 *
 * Covered paths (every helper named in #214):
 *   1. expired access + valid refresh -> exactly one single-flighted exchange,
 *      the export re-issued once, and the file saved from the RETRIED response
 *      body (a retry must re-issue the request, not re-read a consumed body)
 *   2. content-disposition filename parsing preserved, and the generated
 *      fallback name used when the response carries no disposition
 *   3. all five exports — postmortem, SLA report, delivery health, alert
 *      fatigue, scorecards — individually refresh and retry
 *   4. persistently rejected export -> the second consecutive 401 falls
 *      through to the logged-out path (tokens cleared, bounce to /login)
 *   5. concurrent 401s on exports -> single-flight: one exchange for the whole
 *      burst. The backend rotates both tokens on every refresh, so two
 *      in-flight exchanges could invalidate each other and log the user out.
 *   6. no stored refresh token -> bounce to /login without an exchange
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
/** The five blob-export endpoints named in #214. `filename: null` means the
 *  response carries no content-disposition, exercising the helpers' generated
 *  fallback name; `serverName` deliberately differs from the fallback so the
 *  disposition parse is proven, not assumed. */
const EXPORTS = {
  "/api/v1/incidents/7/postmortem.md": {
    body: "# Postmortem for incident 7\n",
    serverName: "server-postmortem.md",
    fallback: "postmortem-7.md",
  },
  "/api/v1/reports/sla": {
    body: "days,uptime_pct\n30,99.91\n",
    serverName: "server-sla-report.csv",
    fallback: "sla-report-30d.csv",
  },
  "/api/v1/analytics/delivery-health/export.csv": {
    body: "sent,failed\n120,3\n",
    serverName: "server-delivery-health.csv",
    fallback: "delivery-health-30d.csv",
  },
  "/api/v1/analytics/alert-fatigue/export.csv": {
    body: "hour,count\n0,7\n",
    serverName: null, // no content-disposition -> fallback name must be used
    fallback: "alert-fatigue-30d.csv",
  },
  "/api/v1/scorecards/export.csv": {
    body: "week,score\n50,91.5\n",
    serverName: "server-scorecards.csv",
    fallback: "scorecards-4w.csv",
  },
};

/** Every export helper from #214, in the issue's order, each bound to the
 *  endpoint it downloads. */
const FIVE_EXPORTS = [
  {
    helper: "downloadPostmortem",
    path: "/api/v1/incidents/7/postmortem.md",
    call: (api) => api.downloadPostmortem(7),
  },
  {
    helper: "downloadSlaReport",
    path: "/api/v1/reports/sla",
    call: (api) => api.downloadSlaReport(30, "csv"),
  },
  {
    helper: "downloadDeliveryHealthCsv",
    path: "/api/v1/analytics/delivery-health/export.csv",
    call: (api) => api.downloadDeliveryHealthCsv(30),
  },
  {
    helper: "downloadAlertFatigueCsv",
    path: "/api/v1/analytics/alert-fatigue/export.csv",
    call: (api) => api.downloadAlertFatigueCsv(30),
  },
  {
    helper: "downloadScorecardsCsv",
    path: "/api/v1/scorecards/export.csv",
    call: (api) => api.downloadScorecardsCsv(4),
  },
];

const state = {
  refreshCalls: 0,
  exportCalls: 0,
  perPath: {},
  /** Paths that answer 401 even with a fresh access token — models a session
   *  the backend keeps rejecting, i.e. the "second consecutive 401" case. */
  always401: new Set(),
};

function sendJson(res, status, obj) {
  const json = JSON.stringify(obj);
  res.writeHead(status, {
    "Content-Type": "application/json",
    "Content-Length": Buffer.byteLength(json),
  });
  res.end(json);
}

function sendAttachment(res, entry) {
  const headers = {
    "Content-Type": "application/octet-stream",
    "Content-Length": Buffer.byteLength(entry.body),
  };
  if (entry.serverName) {
    headers["Content-Disposition"] = `attachment; filename="${entry.serverName}"`;
  }
  res.writeHead(200, headers);
  res.end(entry.body);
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
    if (req.method === "GET" && Object.hasOwn(EXPORTS, url.pathname)) {
      state.exportCalls += 1;
      state.perPath[url.pathname] = (state.perPath[url.pathname] || 0) + 1;
      // Only the freshly rotated access token is accepted; anything else is
      // the expired-session 401 an idle tab hits.
      const fresh = req.headers.authorization === "Bearer access-new";
      if (!fresh || state.always401.has(url.pathname)) {
        sendJson(res, 401, { detail: "Not authenticated" });
        return;
      }
      sendAttachment(res, EXPORTS[url.pathname]);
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

/** Records what the download plumbing did, so the blob-specific behaviour
 *  (anchor click, filename, object-URL cleanup) is asserted, not assumed. */
const clicked = [];
const appended = [];
const revoked = [];
const createdUrls = [];
globalThis.document = {
  createElement(tag) {
    assert.equal(tag, "a", "a download only ever creates an anchor element");
    return {
      href: "",
      download: "",
      click() {
        clicked.push({ href: this.href, download: this.download });
      },
      remove() {},
    };
  },
  body: {
    appendChild(el) {
      appended.push(el);
    },
  },
};
URL.createObjectURL = (blob) => {
  const url = `blob:mock-${createdUrls.length}`;
  createdUrls.push({ url, blob });
  return url;
};
URL.revokeObjectURL = (url) => {
  revoked.push(url);
};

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
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-issue214-"));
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
  state.exportCalls = 0;
  state.perPath = {};
  state.always401 = new Set();
  clicked.length = 0;
  appended.length = 0;
  revoked.length = 0;
  createdUrls.length = 0;
}

/** Assert the download actually happened: one anchor, attached before the
 *  click, named from the disposition (or the fallback), carrying the bytes of
 *  the response, and its object URL revoked afterwards. */
function assertSavedFile(entry) {
  assert.equal(clicked.length, 1, "exactly one download was triggered");
  assert.equal(appended.length, 1, "the anchor was attached to the document");
  const expectedName = entry.serverName || entry.fallback;
  assert.equal(clicked[0].download, expectedName);
  assert.ok(
    String(clicked[0].href).startsWith("blob:mock-"),
    "the anchor points at an object URL"
  );
  assert.deepEqual(revoked, [clicked[0].href], "the object URL was revoked");
  return createdUrls[0].blob.text();
}

// --- Tests ---------------------------------------------------------------------
test("expired access token refreshes once and the blob export is retried", async () => {
  resetSession();
  const entry = EXPORTS["/api/v1/scorecards/export.csv"];
  await api.downloadScorecardsCsv(4);
  assert.equal(state.refreshCalls, 1, "exactly one /auth/refresh exchange");
  assert.equal(
    state.perPath["/api/v1/scorecards/export.csv"],
    2,
    "original export + one retry"
  );
  assert.equal(getAccessToken(), "access-new", "rotated tokens stored");
  assert.equal(store.get("pulsegrid_refresh"), "refresh-new");
  assert.equal(windowStub.location.href, "", "no bounce to /login");
  const text = await assertSavedFile(entry);
  assert.equal(text, entry.body, "the file holds the retried response body");
});

test("a missing content-disposition falls back to the generated filename", async () => {
  resetSession();
  const entry = EXPORTS["/api/v1/analytics/alert-fatigue/export.csv"];
  await api.downloadAlertFatigueCsv(30);
  assert.equal(state.refreshCalls, 1);
  assert.equal(state.perPath["/api/v1/analytics/alert-fatigue/export.csv"], 2);
  const text = await assertSavedFile(entry);
  assert.equal(text, entry.body);
});

test("all five blob exports named in #214 ride the refresh path", async () => {
  for (const spec of FIVE_EXPORTS) {
    const entryPath = spec.path;
    const entry = EXPORTS[entryPath];
    resetSession();
    await spec.call(api);
    assert.equal(
      state.refreshCalls,
      1,
      `${spec.helper}: one exchange for an expired session`
    );
    assert.equal(
      state.perPath[entryPath],
      2,
      `${spec.helper}: export re-issued once after the refresh`
    );
    assert.equal(
      getAccessToken(),
      "access-new",
      `${spec.helper}: rotated tokens stored`
    );
    assert.equal(
      windowStub.location.href,
      "",
      `${spec.helper}: no bounce to /login`
    );
    const text = await assertSavedFile(entry);
    assert.equal(text, entry.body, `${spec.helper}: file body preserved`);
  }
});

test("a persistently rejected export falls through to the logged-out path", async () => {
  resetSession();
  state.always401.add("/api/v1/reports/sla");
  await assert.rejects(
    () => api.downloadSlaReport(30, "csv"),
    (err) => {
      assert.ok(err instanceof ApiError);
      assert.equal(err.status, 401);
      assert.equal(err.message, "Not authenticated");
      return true;
    }
  );
  assert.equal(state.refreshCalls, 1, "the exchange was attempted once");
  assert.equal(
    state.perPath["/api/v1/reports/sla"],
    2,
    "retried once, then gave up"
  );
  assert.equal(store.has("pulsegrid_access"), false, "access cleared");
  assert.equal(store.has("pulsegrid_refresh"), false, "refresh cleared");
  assert.equal(windowStub.location.href, "/login", "bounced to /login");
  assert.equal(clicked.length, 0, "nothing was downloaded");
});

test("concurrent 401s on exports share a single refresh exchange", async () => {
  resetSession();
  // Both helpers resolve to void; success is proven by the two saved files.
  await Promise.all([
    api.downloadScorecardsCsv(4),
    api.downloadDeliveryHealthCsv(30),
  ]);
  assert.equal(
    state.refreshCalls,
    1,
    "one exchange for the whole burst — the backend rotates both tokens"
  );
  assert.equal(
    state.perPath["/api/v1/scorecards/export.csv"],
    2,
    "scorecards retried once"
  );
  assert.equal(
    state.perPath["/api/v1/analytics/delivery-health/export.csv"],
    2,
    "delivery health retried once"
  );
  assert.equal(getAccessToken(), "access-new", "tokens rotated exactly once");
  assert.equal(windowStub.location.href, "");
  assert.equal(clicked.length, 2, "both files were saved");
  assert.deepEqual(
    clicked.map((a) => a.download).sort(),
    ["server-delivery-health.csv", "server-scorecards.csv"].sort()
  );
  assert.deepEqual(revoked.sort(), clicked.map((a) => a.href).sort());
  const bodies = await Promise.all(createdUrls.map((c) => c.blob.text()));
  assert.deepEqual(
    bodies.sort(),
    [
      EXPORTS["/api/v1/scorecards/export.csv"].body,
      EXPORTS["/api/v1/analytics/delivery-health/export.csv"].body,
    ].sort(),
    "each file holds its own retried response body"
  );
});

test("a blob export with no stored refresh token bounces without an exchange", async () => {
  resetSession({ refresh: null });
  await assert.rejects(
    () => api.downloadScorecardsCsv(4),
    (err) => {
      assert.ok(err instanceof ApiError);
      assert.equal(err.status, 401);
      return true;
    }
  );
  assert.equal(state.refreshCalls, 0, "no refresh token, no exchange");
  assert.equal(
    state.perPath["/api/v1/scorecards/export.csv"],
    1,
    "no retry without a refresh"
  );
  assert.equal(store.has("pulsegrid_access"), false, "access cleared");
  assert.equal(windowStub.location.href, "/login", "bounced to /login");
  assert.equal(clicked.length, 0, "nothing was downloaded");
});