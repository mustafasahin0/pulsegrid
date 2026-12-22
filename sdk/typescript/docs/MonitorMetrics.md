
# MonitorMetrics


## Properties

Name | Type
------------ | -------------
`days` | number
`generated_at` | Date
`monitor_id` | number
`overall` | [LatencyMetrics](LatencyMetrics.md)
`regions` | [{ [key: string]: LatencyMetrics; }](LatencyMetrics.md)

## Example

```typescript
import type { MonitorMetrics } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "days": null,
  "generated_at": null,
  "monitor_id": null,
  "overall": null,
  "regions": null,
} satisfies MonitorMetrics

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorMetrics
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


