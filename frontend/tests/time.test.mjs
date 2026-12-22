/**
 * Unit tests for the pure timestamp helper `parseIso`
 * (src/lib/time.ts) — the only exported pure lib function with no test
 * references. Compiled with the repo's typescript devDep, like
 * browser-steps.test.mjs.
 *
 * The backend (SQLite) returns naive UTC datetimes without an offset
 * designator; parseIso must treat those as UTC, not browser-local time.
 *
 * Run from frontend/:  npm test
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

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-time-"));
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const compiled = ts.transpileModule(
  fs.readFileSync(path.join(frontendDir, "src", "lib", "time.ts"), "utf8"),
  {
    fileName: "time.ts",
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }
);
fs.writeFileSync(path.join(tmpDir, "time.js"), compiled.outputText);
const { parseIso } = createRequire(import.meta.url)(path.join(tmpDir, "time.js"));

test("naive timestamp is interpreted as UTC, not browser-local time", () => {
  assert.equal(parseIso("2026-01-01T12:00:00").toISOString(), "2026-01-01T12:00:00.000Z");
});

test("Z-suffixed input passes through unchanged", () => {
  assert.equal(parseIso("2026-01-01T12:00:00Z").toISOString(), "2026-01-01T12:00:00.000Z");
});

test("offset input is honoured and normalised via Date semantics", () => {
  assert.equal(parseIso("2026-01-01T14:00:00+02:00").toISOString(), "2026-01-01T12:00:00.000Z");
});

test("compact offset input is honoured", () => {
  assert.equal(parseIso("2026-01-01T14:00:00+0200").toISOString(), "2026-01-01T12:00:00.000Z");
});

test("fractional-second naive input is treated as UTC", () => {
  assert.equal(parseIso("2026-01-01T12:00:00.250").toISOString(), "2026-01-01T12:00:00.250Z");
});

test("date-only naive input is treated as UTC midnight", () => {
  assert.equal(parseIso("2026-01-01").toISOString(), "2026-01-01T00:00:00.000Z");
});
