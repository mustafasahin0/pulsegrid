
# SloTargetRead

SLO configuration plus live error-budget metrics.  Built explicitly in the API layer (the computed fields are not ORM attributes). Uptime counts ``degraded`` checks as good and estimates downtime as down checks x monitor interval — the same conventions as the V3.4 SLA report. ``current_uptime_pct`` is None when the window holds no checks.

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
import type { SloTargetRead } from '@pulsegrid/sdk'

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
} satisfies SloTargetRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SloTargetRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


