
# AckLatencyStats

Nearest-rank percentiles of acknowledgement latency (minutes).

## Properties

Name | Type
------------ | -------------
`acknowledged_count` | number
`p50_minutes` | number
`p90_minutes` | number

## Example

```typescript
import type { AckLatencyStats } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "acknowledged_count": null,
  "p50_minutes": null,
  "p90_minutes": null,
} satisfies AckLatencyStats

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AckLatencyStats
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


