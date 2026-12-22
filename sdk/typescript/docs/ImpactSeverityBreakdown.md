
# ImpactSeverityBreakdown

One severity row of the impact report (fixed critical/major/minor order; zero rows are included so the shape is always complete).

## Properties

Name | Type
------------ | -------------
`cost_usd` | number
`downtime_minutes` | number
`incident_count` | number
`severity` | string
`sla_penalty_usd` | number
`total_usd` | number

## Example

```typescript
import type { ImpactSeverityBreakdown } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "cost_usd": null,
  "downtime_minutes": null,
  "incident_count": null,
  "severity": null,
  "sla_penalty_usd": null,
  "total_usd": null,
} satisfies ImpactSeverityBreakdown

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ImpactSeverityBreakdown
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


