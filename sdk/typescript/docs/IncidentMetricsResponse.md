
# IncidentMetricsResponse

Org-wide incident metrics: MTTA / MTTR in minutes plus the SLA compliance breakdown by severity.

## Properties

Name | Type
------------ | -------------
`acknowledged_incidents` | number
`by_severity` | [Array&lt;SeveritySlaMetrics&gt;](SeveritySlaMetrics.md)
`mtta_minutes` | number
`mttr_minutes` | number
`resolved_incidents` | number
`total_incidents` | number

## Example

```typescript
import type { IncidentMetricsResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "acknowledged_incidents": null,
  "by_severity": null,
  "mtta_minutes": null,
  "mttr_minutes": null,
  "resolved_incidents": null,
  "total_incidents": null,
} satisfies IncidentMetricsResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentMetricsResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


