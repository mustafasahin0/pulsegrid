
# ProbeAgentResultCreate

One executed check posted back by a probe agent (V16.3).  ``checked_at`` must be timezone-aware; the endpoint additionally bounds it to [now-24h, now+5min] (422 outside) and enforces a monotonicity guard (#183): a result older than the monitor\'s last applied one is rejected (409), and an exact retry of the last applied result is an idempotent no-op (200) — only a strictly newer result creates a row.

## Properties

Name | Type
------------ | -------------
`assertion_error` | string
`checked_at` | Date
`error_message` | string
`latency_ms` | number
`monitor_id` | number
`status` | string
`status_code` | number

## Example

```typescript
import type { ProbeAgentResultCreate } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "assertion_error": null,
  "checked_at": null,
  "error_message": null,
  "latency_ms": null,
  "monitor_id": null,
  "status": null,
  "status_code": null,
} satisfies ProbeAgentResultCreate

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ProbeAgentResultCreate
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


