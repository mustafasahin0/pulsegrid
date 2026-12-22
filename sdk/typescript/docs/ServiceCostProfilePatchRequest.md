
# ServiceCostProfilePatchRequest

Partial update — only the provided fields change.  An explicit ``null`` for ``service_id`` detaches the profile (it becomes org-wide); every other column is NOT NULL, so nulling it is rejected.

## Properties

Name | Type
------------ | -------------
`affected_users_estimate` | number
`cost_per_minute_usd` | number
`name` | string
`service_id` | number
`sla_penalty_per_hour_usd` | number

## Example

```typescript
import type { ServiceCostProfilePatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "affected_users_estimate": null,
  "cost_per_minute_usd": null,
  "name": null,
  "service_id": null,
  "sla_penalty_per_hour_usd": null,
} satisfies ServiceCostProfilePatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceCostProfilePatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


