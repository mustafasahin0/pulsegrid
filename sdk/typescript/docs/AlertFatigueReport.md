
# AlertFatigueReport

Org-wide alert-fatigue analytics for the trailing window (V11.3).  Computed entirely from existing rows (incidents, incident updates, check results, on-call schedules/overrides) — no cache table.

## Properties

Name | Type
------------ | -------------
`ack_latency` | [AckLatencyStats](AckLatencyStats.md)
`auto_resolved_fast_count` | number
`auto_resolved_fast_ratio` | number
`days` | number
`noisiest_monitors` | [Array&lt;NoisiestMonitorStats&gt;](NoisiestMonitorStats.md)
`off_hours_incidents` | number
`resolved_count` | number
`timezone` | string
`total_incidents` | number
`users` | [Array&lt;AlertFatigueUserStats&gt;](AlertFatigueUserStats.md)
`window_start` | Date

## Example

```typescript
import type { AlertFatigueReport } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ack_latency": null,
  "auto_resolved_fast_count": null,
  "auto_resolved_fast_ratio": null,
  "days": null,
  "noisiest_monitors": null,
  "off_hours_incidents": null,
  "resolved_count": null,
  "timezone": null,
  "total_incidents": null,
  "users": null,
  "window_start": null,
} satisfies AlertFatigueReport

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AlertFatigueReport
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


