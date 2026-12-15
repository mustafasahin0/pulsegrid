/**
 * Regression test for issue #399 — config-snapshot and audit-log pagers must
 * not commit their offset before the fetch succeeds.
 */
import { test, after } from "node:test";
import assert from "node:assert/strict";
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
const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-issue399-"));
after(() => {
  fs.rmSync(tmpDir, { recursive: true, force: true });
});

const require = createRequire(import.meta.url);

function extractFunction(relPath, fnName) {
  const src = fs.readFileSync(path.join(frontendDir, relPath), "utf8");
  const sf = ts.createSourceFile(
    path.basename(relPath),
    src,
    ts.ScriptTarget.ES2022,
    true,
    ts.ScriptKind.TSX
  );
  let found = null;
  (function visit(node) {
    if (ts.isFunctionDeclaration(node) && node.name?.text === fnName) {
      found = node.getText(sf);
    } else if (
      ts.isVariableDeclaration(node) &&
      ts.isIdentifier(node.name) &&
      node.name.text === fnName &&
      node.initializer &&
      ts.isCallExpression(node.initializer)
    ) {
      const arg = node.initializer.arguments[0];
      if (arg) {
        found = `const ${fnName} = ${arg.getText(sf)};`;
      }
    }
    ts.forEachChild(node, visit);
  })(sf);
  assert.ok(found, `${fnName} not found in ${relPath}`);
  return found;
}

test("loadSnapshotsPage commits snapshotOffset only after a successful fetch", async () => {
  const fnText = extractFunction(
    path.join("src", "app", "dashboard", "config", "page.tsx"),
    "loadSnapshotsPage"
  );
  const tsSrc = [
    "export function makeLoader({ api, setSnapshots, setSnapshotTotal, setSnapshotOffset, setError, errorMessage, SNAPSHOT_PAGE_SIZE }: any) {",
    fnText,
    "  return loadSnapshotsPage;",
    "}",
  ].join("\n");
  const jsOut = ts.transpileModule(tsSrc, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }).outputText;
  const modPath = path.join(tmpDir, "snapshots-loader.cjs");
  fs.writeFileSync(modPath, jsOut, "utf8");
  const { makeLoader } = require(modPath);

  let offset = 0;
  let rows = [{ id: 1 }];
  let total = 50;
  let lastErr = null;
  let failNext = true;

  const loadSnapshotsPage = makeLoader({
    SNAPSHOT_PAGE_SIZE: 25,
    api: {
      async listConfigSnapshots({ offset: reqOffset }) {
        if (failNext) {
          failNext = false;
          throw new Error("503 Service Unavailable");
        }
        return { items: [{ id: reqOffset + 1 }], total: 50 };
      },
    },
    setSnapshots: (v) => {
      rows = v;
    },
    setSnapshotTotal: (v) => {
      total = v;
    },
    setSnapshotOffset: (v) => {
      offset = v;
    },
    setError: (v) => {
      lastErr = v;
    },
    errorMessage: (e) => String(e?.message ?? e),
  });

  // Failed Next to offset 25 leaves offset at 0 and rows intact
  await loadSnapshotsPage(25);
  assert.equal(offset, 0);
  assert.deepEqual(rows, [{ id: 1 }]);
  assert.equal(total, 50);
  assert.match(lastErr, /503/);

  // Retry succeeds and advances offset to 25
  await loadSnapshotsPage(25);
  assert.equal(offset, 25);
  assert.deepEqual(rows, [{ id: 26 }]);
});

test("loadAuditLogs commits auditOffset only after a successful fetch", async () => {
  const fnText = extractFunction(
    path.join("src", "app", "dashboard", "settings", "page.tsx"),
    "loadAuditLogs"
  );
  assert.ok(
    /setAuditOffset\(/.test(fnText),
    "loadAuditLogs must commit auditOffset on success"
  );

  const tsSrc = [
    "export function makeLoader({ api, setAuditLoading, setAuditLogs, setAuditTotal, setAuditOffset, setError, errorMessage, AUDIT_PAGE_SIZE }: any) {",
    fnText,
    "  return loadAuditLogs;",
    "}",
  ].join("\n");
  const jsOut = ts.transpileModule(tsSrc, {
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }).outputText;
  const modPath = path.join(tmpDir, "audit-loader.cjs");
  fs.writeFileSync(modPath, jsOut, "utf8");
  const { makeLoader } = require(modPath);

  let offset = 0;
  let rows = [{ id: 1 }];
  let total = 50;
  let lastErr = null;
  let failNext = true;

  const loadAuditLogs = makeLoader({
    AUDIT_PAGE_SIZE: 25,
    api: {
      async listAuditLogs({ offset: reqOffset }) {
        if (failNext) {
          failNext = false;
          throw new Error("502 Bad Gateway");
        }
        return { items: [{ id: reqOffset + 1 }], total: 50 };
      },
    },
    setAuditLoading: () => {},
    setAuditLogs: (v) => {
      rows = v;
    },
    setAuditTotal: (v) => {
      total = v;
    },
    setAuditOffset: (v) => {
      offset = v;
    },
    setError: (v) => {
      lastErr = v;
    },
    errorMessage: (e) => String(e?.message ?? e),
  });

  // Failed Next leaves offset at 0, so a retry targets 25 instead of skipping to 50
  await loadAuditLogs(25, "");
  assert.equal(offset, 0);
  assert.deepEqual(rows, [{ id: 1 }]);
  assert.equal(total, 50);
  assert.match(lastErr, /502/);

  await loadAuditLogs(25, "");
  assert.equal(offset, 25);
  assert.deepEqual(rows, [{ id: 26 }]);
});
