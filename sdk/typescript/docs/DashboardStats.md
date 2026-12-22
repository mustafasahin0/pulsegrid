
# DashboardStats

Org-wide dashboard aggregates including MTTA/MTTR incident averages.

## Properties

Name | Type
------------ | -------------
`active_monitors` | number
`degraded_monitors` | number
`down_monitors` | number
`mtta_seconds` | number
`mttr_seconds` | number
`open_incidents` | number
`total_monitors` | number
`up_monitors` | number

## Example

```typescript
import type { DashboardStats } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "active_monitors": null,
  "degraded_monitors": null,
  "down_monitors": null,
  "mtta_seconds": null,
  "mttr_seconds": null,
  "open_incidents": null,
  "total_monitors": null,
  "up_monitors": null,
} satisfies DashboardStats

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DashboardStats
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


