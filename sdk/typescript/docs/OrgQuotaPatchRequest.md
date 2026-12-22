
# OrgQuotaPatchRequest

Partial update of the org\'s metering limits (``PATCH /usage/quotas``).  Every field is optional; an omitted field is left untouched. The columns are all NOT NULL, so an *explicit* null is rejected — there is no &ldquo;clear a limit&rdquo; semantics here (unlike the V9.3 routing-rule filters, which are nullable by design).  Issue #93 / #61: ``plan_tier`` and ``max_monitors`` are deliberately absent — the plan tier and the enforced monitor limit are billing-owned (``Organization.plan`` / ``Organization.max_monitors``) and not tenant-writable. ``extra=\"forbid\"`` makes attempts to send them fail with 422 instead of silently rewriting a displayed limit.

## Properties

Name | Type
------------ | -------------
`max_members` | number
`max_status_subscribers` | number
`max_webhooks` | number

## Example

```typescript
import type { OrgQuotaPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "max_members": null,
  "max_status_subscribers": null,
  "max_webhooks": null,
} satisfies OrgQuotaPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OrgQuotaPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


