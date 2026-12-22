// Smoke test for the generated @pulsegrid/sdk client (node:test).
// Stubs fetch and asserts the client sends the X-API-Key header and
// decodes a typed response. Runs against the built dist/ (npm ci runs
// the package's prepare/build script first).
import { test } from "node:test";
import assert from "node:assert/strict";
import { Configuration, MonitorsApi } from "../dist/index.js";

function stubFetch(capture) {
  return async (url, init) => {
    capture.url = String(url);
    capture.init = init;
    return new Response(
      JSON.stringify([
        {
          id: 7,
          org_id: 1,
          name: "example",
          url: "https://example.com",
          method: "GET",
          interval_seconds: 60,
          timeout_ms: 10000,
          expected_status: 200,
          keyword: null,
          monitor_type: "http",
          dns_record_type: "A",
          dns_expected_value: null,
          grpc_method: null,
          grpc_use_tls: null,
          udp_payload: null,
          udp_expected_response: null,
          browser_steps: null,
          ssl_expiry_warn_days: 14,
          request_headers_json: null,
          request_body: null,
          json_path_assertion: null,
          degraded_threshold_ms: null,
          escalation_policy_id: null,
          probe_agent_id: null,
          regions: ["us-east"],
          failure_threshold: 1,
          group_id: null,
          tags: [],
          is_active: true,
          last_status: null,
          last_latency_ms: null,
          last_checked_at: null,
          created_at: "2026-01-01T00:00:00Z",
        },
      ]),
      { status: 200, headers: { "Content-Type": "application/json" } },
    );
  };
}

test("list monitors sends X-API-Key and decodes MonitorRead", async () => {
  const capture = {};
  const config = new Configuration({
    basePath: "http://pulsegrid.test",
    apiKey: "pg_live_testkey",
    fetchApi: stubFetch(capture),
  });
  const api = new MonitorsApi(config);
  const monitors = await api.listMonitorsApiV1MonitorsGet();
  assert.equal(capture.url, "http://pulsegrid.test/api/v1/monitors");
  assert.equal(capture.init.headers["X-API-Key"], "pg_live_testkey");
  assert.equal(monitors.length, 1);
  assert.equal(monitors[0].id, 7);
  assert.equal(monitors[0].name, "example");
  assert.deepEqual(monitors[0].regions, ["us-east"]);
});
