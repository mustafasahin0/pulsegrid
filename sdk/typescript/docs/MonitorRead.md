
# MonitorRead


## Properties

Name | Type
------------ | -------------
`browser_steps` | [Array&lt;ConfigMonitorExportBrowserStepsInner&gt;](ConfigMonitorExportBrowserStepsInner.md)
`created_at` | Date
`degraded_threshold_ms` | number
`dns_expected_value` | string
`dns_record_type` | string
`escalation_policy_id` | number
`expected_status` | number
`failure_threshold` | number
`group_id` | number
`grpc_method` | string
`grpc_use_tls` | boolean
`id` | number
`interval_seconds` | number
`is_active` | boolean
`json_path_assertion` | string
`keyword` | string
`last_checked_at` | Date
`last_latency_ms` | number
`last_status` | string
`method` | string
`monitor_type` | string
`name` | string
`org_id` | number
`probe_agent_id` | number
`probe_agent_name` | string
`regions` | Array&lt;string&gt;
`request_body` | string
`request_headers_json` | string
`ssl_expiry_days` | number
`ssl_expiry_warn_days` | number
`tags` | Array&lt;string&gt;
`timeout_ms` | number
`udp_expected_response` | string
`udp_payload` | string
`url` | string

## Example

```typescript
import type { MonitorRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "browser_steps": null,
  "created_at": null,
  "degraded_threshold_ms": null,
  "dns_expected_value": null,
  "dns_record_type": null,
  "escalation_policy_id": null,
  "expected_status": null,
  "failure_threshold": null,
  "group_id": null,
  "grpc_method": null,
  "grpc_use_tls": null,
  "id": null,
  "interval_seconds": null,
  "is_active": null,
  "json_path_assertion": null,
  "keyword": null,
  "last_checked_at": null,
  "last_latency_ms": null,
  "last_status": null,
  "method": null,
  "monitor_type": null,
  "name": null,
  "org_id": null,
  "probe_agent_id": null,
  "probe_agent_name": null,
  "regions": null,
  "request_body": null,
  "request_headers_json": null,
  "ssl_expiry_days": null,
  "ssl_expiry_warn_days": null,
  "tags": null,
  "timeout_ms": null,
  "udp_expected_response": null,
  "udp_payload": null,
  "url": null,
} satisfies MonitorRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


