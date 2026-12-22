
# BillingSubscriptionRead

The org\'s billing state (``GET /billing/subscription``).  ``plan`` / ``max_monitors`` are the billing-owned Organization row (the enforced values); ``status`` is the Stripe subscription status verbatim, or ``\"none\"`` when the org has no billing row yet, in which case ``plan_tier`` falls back to the org\'s current plan. Stripe identifiers and secrets are never included.

## Properties

Name | Type
------------ | -------------
`cancel_at_period_end` | boolean
`current_period_end` | Date
`grace_until` | Date
`max_monitors` | number
`member_count` | number
`org_id` | number
`plan` | string
`plan_tier` | string
`price_id` | string
`quantity` | number
`seat_limit` | number
`status` | string
`trial_end` | Date

## Example

```typescript
import type { BillingSubscriptionRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "cancel_at_period_end": null,
  "current_period_end": null,
  "grace_until": null,
  "max_monitors": null,
  "member_count": null,
  "org_id": null,
  "plan": null,
  "plan_tier": null,
  "price_id": null,
  "quantity": null,
  "seat_limit": null,
  "status": null,
  "trial_end": null,
} satisfies BillingSubscriptionRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as BillingSubscriptionRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


