
# BillingPlanRead

One entry in the config-defined plan catalog (``GET /billing/plans``).  ``available`` is False when the plan\'s Stripe Price ID is not configured — checkout for that plan answers 503. ``seat_limit`` is always null in Phase 1 (per-seat pricing is Phase 2).

## Properties

Name | Type
------------ | -------------
`available` | boolean
`label` | string
`max_monitors` | number
`plan_id` | string
`seat_limit` | number
`trial_days` | number

## Example

```typescript
import type { BillingPlanRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "available": null,
  "label": null,
  "max_monitors": null,
  "plan_id": null,
  "seat_limit": null,
  "trial_days": null,
} satisfies BillingPlanRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as BillingPlanRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


