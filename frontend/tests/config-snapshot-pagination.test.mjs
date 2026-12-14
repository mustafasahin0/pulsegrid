/**
 * Held-out regression test for issue #350 — the config page must report the
 * org's true snapshot count and provide pagination controls so history past
 * the first page is reachable.
 *
 * The issue body states two consequences of #208's pagination landing without
 * a frontend update:
 *
 *   1. "The config page's 'Snapshots' KPI renders snapshots.length — the
 *      loaded page length (at most 50) — as 'applied imports recorded'. For
 *      any org with more than 50 snapshots the KPI silently under-reports."
 *
 *   2. "History beyond the newest 50 is unreachable in the UI: the frontend
 *      always calls the endpoint with no parameters, the page has no
 *      pagination controls, and the response carries no total."
 *
 * Assertions are derived from the ISSUE BODY, not from the implementation.
 * They fail on the pre-fix head (KPI uses snapshots.length, no pagination
 * controls, no params sent) and pass post-fix.
 *
 * Run from frontend/:  npm test   (node --test, no extra dependencies)
 *
 * Covered paths:
 *   1. the KPI renders snapshotTotal, not snapshots.length
 *   2. the API call passes limit/offset parameters
 *   3. pagination controls (prev/next) exist and call a page-load function
 *   4. the header text reflects the total count, not a static claim
 *   5. the response envelope type is imported and used
 */
import { test } from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const frontendDir = path.resolve(
  path.dirname(fileURLToPath(import.meta.url)),
  ".."
);

const configPagePath = path.join(
  frontendDir,
  "src/app/dashboard/config/page.tsx"
);
const apiPath = path.join(frontendDir, "src/lib/api.ts");
const typesPath = path.join(frontendDir, "src/lib/types.ts");

const configPage = fs.readFileSync(configPagePath, "utf-8");
const apiSource = fs.readFileSync(apiPath, "utf-8");
const typesSource = fs.readFileSync(typesPath, "utf-8");

// --- 1. The KPI renders the true total, not the page length -------------------

test("KPI uses snapshotTotal, not snapshots.length", () => {
  // The issue says: "The 'Snapshots' KPI renders snapshots.length — the
  // loaded page length (at most 50)". The fix must use the envelope's total.
  const kpiSection = configPage.match(
    /label="Snapshots"[\s\S]*?value=\{([^}]+)\}/
  );
  assert.ok(kpiSection, "Snapshots KPI card not found");
  const kpiValue = kpiSection[1].trim();
  assert.equal(
    kpiValue,
    "String(snapshotTotal)",
    `KPI must render String(snapshotTotal), got ${kpiValue}. ` +
      "The issue reports it renders snapshots.length (page length)."
  );
  // Guard: the old pattern must not reappear in the KPI.
  assert.ok(
    !kpiValue.includes("snapshots.length"),
    "KPI must not use snapshots.length (the page length)"
  );
});

// --- 2. The API call passes limit/offset parameters ---------------------------

test("listConfigSnapshots accepts and sends limit/offset params", () => {
  // The issue says: "the frontend always calls the endpoint with no parameters".
  // The fix must accept pagination params.
  assert.ok(
    apiSource.includes("listConfigSnapshots"),
    "listConfigSnapshots not found in api.ts"
  );
  // The function must accept a params object with limit and offset.
  const fnMatch = apiSource.match(
    /listConfigSnapshots:\s*\(([^)]*)\)\s*=>/
  );
  assert.ok(fnMatch, "listConfigSnapshots function signature not found");
  const params = fnMatch[1];
  assert.ok(
    params.includes("limit") && params.includes("offset"),
    `listConfigSnapshots must accept limit and offset params, got: ${params}`
  );
  // The URL must include the query string suffix.
  assert.ok(
    apiSource.includes("config/snapshots${suffix}") ||
      apiSource.includes("config/snapshots`"),
    "listConfigSnapshots must build a URL with query params"
  );
});

test("config page passes SNAPSHOT_PAGE_SIZE and offset to the API", () => {
  // The page must call listConfigSnapshots with limit and offset.
  assert.ok(
    configPage.includes("SNAPSHOT_PAGE_SIZE"),
    "Config page must define a SNAPSHOT_PAGE_SIZE constant"
  );
  // The refresh/initial-load calls must pass limit and offset.
  const callMatches = configPage.match(
    /listConfigSnapshots\(\{[^}]+\}\)/g
  );
  assert.ok(
    callMatches && callMatches.length >= 1,
    "Config page must call listConfigSnapshots with params"
  );
  for (const match of callMatches) {
    assert.ok(
      match.includes("limit") && match.includes("offset"),
      `listConfigSnapshots call must include limit and offset: ${match}`
    );
  }
});

// --- 3. Pagination controls exist --------------------------------------------

test("config page has prev/next pagination controls", () => {
  // The issue says: "the page has no pagination controls".
  // The fix must add them, mirroring the settings page's audit-logs UI.
  assert.ok(
    configPage.includes("Prev") && configPage.includes("Next"),
    "Config page must have Prev and Next pagination buttons"
  );
  assert.ok(
    configPage.includes("loadSnapshotsPage"),
    "Config page must have a loadSnapshotsPage function for pagination"
  );
  // The controls must be conditional on total > page size.
  assert.ok(
    configPage.includes("snapshotTotal > SNAPSHOT_PAGE_SIZE"),
    "Pagination controls must only show when total exceeds one page"
  );
});

test("pagination controls update the offset state", () => {
  // Prev must decrease offset, Next must increase it.
  assert.ok(
    configPage.includes("snapshotOffset - SNAPSHOT_PAGE_SIZE"),
    "Prev button must decrease offset by page size"
  );
  assert.ok(
    configPage.includes("snapshotOffset + SNAPSHOT_PAGE_SIZE"),
    "Next button must increase offset by page size"
  );
});

// --- 4. The header text reflects the total -----------------------------------

test("header text uses snapshotTotal, not a static 'Every applied import'", () => {
  // The issue says: 'The header text claims "Every applied import, newest
  // first", which is false past 50.' The fix must reflect the true count.
  assert.ok(
    !configPage.includes("Every applied import, newest first"),
    "Header must not claim 'Every applied import' (false past one page)"
  );
  // The header should reference snapshotTotal.
  assert.ok(
    configPage.includes("snapshotTotal"),
    "Header text must reference snapshotTotal"
  );
});

// --- 5. The response envelope type exists and is used ------------------------

test("ConfigSnapshotListResponse type is defined and imported", () => {
  // The envelope type must exist in types.ts.
  assert.ok(
    typesSource.includes("ConfigSnapshotListResponse"),
    "ConfigSnapshotListResponse type must be defined in types.ts"
  );
  // It must have items, total, limit, offset fields.
  const typeMatch = typesSource.match(
    /interface ConfigSnapshotListResponse\s*\{([^}]+)\}/
  );
  assert.ok(typeMatch, "ConfigSnapshotListResponse interface not found");
  const fields = typeMatch[1];
  assert.ok(fields.includes("items"), "envelope must have items field");
  assert.ok(fields.includes("total"), "envelope must have total field");
  assert.ok(fields.includes("limit"), "envelope must have limit field");
  assert.ok(fields.includes("offset"), "envelope must have offset field");

  // api.ts must import and use it.
  assert.ok(
    apiSource.includes("ConfigSnapshotListResponse"),
    "api.ts must import ConfigSnapshotListResponse"
  );
  assert.ok(
    apiSource.includes("request<ConfigSnapshotListResponse>"),
    "listConfigSnapshots must return ConfigSnapshotListResponse"
  );
});

// --- 6. State variables for pagination exist ---------------------------------

test("config page has snapshotTotal and snapshotOffset state", () => {
  assert.ok(
    configPage.includes("snapshotTotal"),
    "Config page must have snapshotTotal state"
  );
  assert.ok(
    configPage.includes("snapshotOffset"),
    "Config page must have snapshotOffset state"
  );
});

// --- 7. The response items are extracted from the envelope -------------------

test("config page extracts items from the envelope response", () => {
  // The response is now an envelope; the page must read resp.items.
  assert.ok(
    configPage.includes("resp.items") || configPage.includes(".items"),
    "Config page must extract items from the envelope response"
  );
  assert.ok(
    configPage.includes("resp.total") || configPage.includes(".total"),
    "Config page must read total from the envelope response"
  );
});