/**
 * Regression tests for the incident-comment mention helpers
 * (src/lib/comment-mentions.ts). Compiled with the repo's typescript
 * devDep, like browser-steps.test.mjs.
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

const tmpDir = fs.mkdtempSync(path.join(os.tmpdir(), "pulsegrid-comment-mentions-"));
after(() => fs.rmSync(tmpDir, { recursive: true, force: true }));

const compiled = ts.transpileModule(
  fs.readFileSync(path.join(frontendDir, "src", "lib", "comment-mentions.ts"), "utf8"),
  {
    fileName: "comment-mentions.ts",
    compilerOptions: {
      module: ts.ModuleKind.CommonJS,
      target: ts.ScriptTarget.ES2022,
    },
  }
);
fs.writeFileSync(path.join(tmpDir, "comment-mentions.js"), compiled.outputText);
const { splitCommentBody, mentionPickerQuery } = createRequire(import.meta.url)(
  path.join(tmpDir, "comment-mentions.js")
);

test("splitCommentBody separates mentions from plain text", () => {
  assert.deepEqual(splitCommentBody("hi @[Jane Doe]:42 please look"), [
    { kind: "text", text: "hi " },
    { kind: "mention", name: "Jane Doe", userId: 42, raw: "@[Jane Doe]:42" },
    { kind: "text", text: " please look" },
  ]);
});

test("splitCommentBody leaves malformed tokens as plain text", () => {
  assert.deepEqual(splitCommentBody("@[Jane] and @Name"), [
    { kind: "text", text: "@[Jane] and @Name" },
  ]);
  assert.deepEqual(splitCommentBody(""), []);
});

test("mentionPickerQuery activates only on a trailing @ token", () => {
  assert.equal(mentionPickerQuery("ping @Ja"), "Ja");
  assert.equal(mentionPickerQuery("ping @"), "");
  assert.equal(mentionPickerQuery("ping Jane"), null);
  assert.equal(mentionPickerQuery("ping @Ja done"), null);
  assert.equal(mentionPickerQuery(""), null);
});
