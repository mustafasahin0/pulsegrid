
# UsageSummary

The org\'s plan tier plus every metered resource\'s utilization.  Issue #93: ``plan_tier`` is the org\'s billing-owned plan (derived from ``Organization.plan`` — the same value ``GET /orgs/current`` reports), and the monitors resource\'s limit is ``Organization.max_monitors``, the column monitor creation enforces. The other limits are the informational metering values from the org\'s ``org_quotas`` row.

## Properties

Name | Type
------------ | -------------
`plan_tier` | string
`resources` | [Array&lt;UsageResource&gt;](UsageResource.md)
`updated_at` | Date

## Example

```typescript
import type { UsageSummary } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "plan_tier": null,
  "resources": null,
  "updated_at": null,
} satisfies UsageSummary

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as UsageSummary
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


