import assert from "node:assert/strict";
import { readFile } from "node:fs/promises";
import { test } from "node:test";

const root = new URL("..", import.meta.url);

async function read(path) {
  return readFile(new URL(path, root), "utf8");
}

test("types expose the sms alert channel type and public config shape", async () => {
  const types = await read("src/lib/types.ts");
  assert.match(types, /export type AlertChannelType =[\s\S]*?\| "sms"/);
  // SMS public config is documented on AlertChannel.config: E.164 from
  // number, recipients, consent flag, optional body template. Credentials
  // are encrypted secrets, never public config.
  assert.match(types, /SMS[\s\S]*?\(Twilio-compatible\): \{ from_number, recipients: string\[\],/);
  assert.match(types, /consent_confirmed, body_template\? \}/);
  assert.match(types, /account_sid \/ auth_token/);
});

test("settings page offers an SMS picker entry and credential/recipient fields", async () => {
  const page = await read("src/app/dashboard/settings/page.tsx");
  assert.match(page, /\{ id: "sms", label: "SMS", Icon: MessageSquare \}/);
  for (const needle of [
    'channelType === "sms"',
    "account_sid",
    "auth_token",
    "from_number",
    "channelRecipients",
    "channelBodyTemplate",
    "channelSmsConsent",
    "consent_confirmed",
    "body_template",
    "+15551234567",
    "one E.164 number per line",
  ]) {
    assert.ok(page.includes(needle), `settings page missing: ${needle}`);
  }
});

test("settings page submits sms secrets only on create and shows an SMS summary", async () => {
  const page = await read("src/app/dashboard/settings/page.tsx");
  assert.match(
    page,
    /channelType === "sms"\s*\?\s*\{[\s\S]*?account_sid: channelAccountSid\.trim\(\),[\s\S]*?auth_token: channelAuthToken\.trim\(\),[\s\S]*?consent_confirmed: channelSmsConsent,/
  );
  assert.match(page, /body_template: channelBodyTemplate\.trim\(\)/);
  assert.match(page, /recipients: channelRecipients\s*\.split\("\\n"\)/);
  assert.match(page, /channel\.type === "sms"[\s\S]*?from \$\{String\(fromNumber\)\} · \$\{count\} recipient/);
  assert.match(page, /Test SMS delivered \(HTTP/);
});

test("sms channels keep the test button writer-gated with real-SMS copy", async () => {
  const page = await read("src/app/dashboard/settings/page.tsx");
  // Web Push joined the testable channel set in the push feature; the
  // button stays writer-gated for every testable type.
  assert.match(
    page,
    /isWriter\s*&&\s*\(\s*ch\.type === "pagerduty"\s*\|\|\s*ch\.type === "opsgenie"\s*\|\|\s*ch\.type === "sms"\s*\|\|\s*ch\.type === "webpush"\s*\)/
  );
  assert.match(
    page,
    /ch\.type === "sms"\s*\?\s*"Sends a real SMS to every recipient\."/
  );
  assert.match(page, /Testing this channel sends a real SMS to every recipient\./);
});
