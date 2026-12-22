
# MonitorStats


## Properties

Name | Type
------------ | -------------
`avg_latency_ms` | number
`degraded_checks` | number
`down_checks` | number
`last_status` | string
`monitor_id` | number
`total_checks` | number
`up_checks` | number
`uptime_percent` | number
`window_hours` | number

## Example

```typescript
import type { MonitorStats } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "avg_latency_ms": null,
  "degraded_checks": null,
  "down_checks": null,
  "last_status": null,
  "monitor_id": null,
  "total_checks": null,
  "up_checks": null,
  "uptime_percent": null,
  "window_hours": null,
} satisfies MonitorStats

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorStats
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


