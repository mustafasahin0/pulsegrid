/**
 * Regression guard for native PagerDuty / Opsgenie alert channels.
 *
 * String-level contract checks (no DOM harness in this repo): the
 * TypeScript contract mirrors the backend schema, the API client
 * exposes the test endpoint, and the settings page renders both
 * channel types with their credential fields and a writer-gated Test
 * action. Fails on the pre-feature head and passes once the feature
 * lands.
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

const read = (rel) => fs.readFileSync(path.join(frontendDir, rel), "utf8");

const typesSrc = read(path.join("src", "lib", "types.ts"));
const apiSrc = read(path.join("src", "lib", "api.ts"));
const settingsSrc = read(
  path.join("src", "app", "dashboard", "settings", "page.tsx")
);

test("types.ts mirrors pagerduty/opsgenie channel types and test result", () => {
  assert.match(typesSrc, /"pagerduty"/);
  assert.match(typesSrc, /"opsgenie"/);
  assert.match(typesSrc, /export interface AlertChannelTestResult/);
});

test("api.ts exposes testAlertChannel posting to the test endpoint", () => {
  assert.match(apiSrc, /testAlertChannel:\s*\(id:\s*number\)/);
  assert.match(apiSrc, /`\/alert-channels\/\$\{id\}\/test`/);
  assert.match(apiSrc, /method:\s*"POST"/);
});

test("settings page offers PagerDuty and Opsgenie in the type picker", () => {
  assert.match(settingsSrc, /\{\s*id:\s*"pagerduty",\s*label:\s*"PagerDuty"/);
  assert.match(settingsSrc, /\{\s*id:\s*"opsgenie",\s*label:\s*"Opsgenie"/);
});

test("settings page collects pagerduty routing_key and opsgenie api_key", () => {
  assert.match(settingsSrc, /channelType === "pagerduty"/);
  assert.match(settingsSrc, /channelType === "opsgenie"/);
  assert.match(settingsSrc, /routing_key/);
  assert.match(settingsSrc, /api_key/);
  // Credentials are stored encrypted and never shown again.
  assert.match(settingsSrc, /Stored encrypted, never shown again\./);
});

test("settings page wires a writer-gated Test button for native channels", () => {
  assert.match(settingsSrc, /testChannel\(/);
  assert.match(
    settingsSrc,
    /ch\.type === "pagerduty"\s*\|\|\s*ch\.type === "opsgenie"\s*\|\|\s*ch\.type === "sms"/
  );
  assert.match(settingsSrc, /isWriter/);
});
