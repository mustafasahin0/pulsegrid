
# LatencyMetrics


## Properties

Name | Type
------------ | -------------
`avg_ms` | number
`p50_ms` | number
`p95_ms` | number
`p99_ms` | number
`total_checks` | number
`uptime_pct` | number

## Example

```typescript
import type { LatencyMetrics } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "avg_ms": null,
  "p50_ms": null,
  "p95_ms": null,
  "p99_ms": null,
  "total_checks": null,
  "uptime_pct": null,
} satisfies LatencyMetrics

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as LatencyMetrics
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


