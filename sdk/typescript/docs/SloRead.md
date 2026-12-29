
# SloRead


## Properties

Name | Type
------------ | -------------
`burn_rate` | number
`burn_rate_threshold` | number
`created_at` | Date
`current_uptime_pct` | number
`error_budget_remaining_minutes` | number
`error_budget_remaining_pct` | number
`error_budget_total_minutes` | number
`id` | number
`monitor_id` | number
`monitor_name` | string
`name` | string
`org_id` | number
`status` | string
`target_pct` | number
`window_days` | number

## Example

```typescript
import type { SloRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "burn_rate": null,
  "burn_rate_threshold": null,
  "created_at": null,
  "current_uptime_pct": null,
  "error_budget_remaining_minutes": null,
  "error_budget_remaining_pct": null,
  "error_budget_total_minutes": null,
  "id": null,
  "monitor_id": null,
  "monitor_name": null,
  "name": null,
  "org_id": null,
  "status": null,
  "target_pct": null,
  "window_days": null,
} satisfies SloRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SloRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


