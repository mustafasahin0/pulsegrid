
# OrgQuotaRead

The org\'s metering limits as stored (response of ``PATCH /usage/quotas``).  Issue #93: no ``plan_tier`` / ``max_monitors`` — the plan tier and the enforced monitor limit live on the billing-owned Organization row and are surfaced by ``GET /usage/summary`` / ``GET /orgs/current``, not by this quotas-row view.

## Properties

Name | Type
------------ | -------------
`id` | number
`max_members` | number
`max_status_subscribers` | number
`max_webhooks` | number
`org_id` | number
`updated_at` | Date

## Example

```typescript
import type { OrgQuotaRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "id": null,
  "max_members": null,
  "max_status_subscribers": null,
  "max_webhooks": null,
  "org_id": null,
  "updated_at": null,
} satisfies OrgQuotaRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OrgQuotaRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


