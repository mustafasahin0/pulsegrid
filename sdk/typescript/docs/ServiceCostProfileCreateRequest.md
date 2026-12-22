
# ServiceCostProfileCreateRequest

Register what a slice of the estate costs when it\'s down.  ``service_id`` optionally links the profile to a service (validated to exist within the org); an org-wide profile leaves it null and acts as the fallback for incidents no service profile covers.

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
import type { ServiceCostProfileCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "affected_users_estimate": null,
  "cost_per_minute_usd": null,
  "name": null,
  "service_id": null,
  "sla_penalty_per_hour_usd": null,
} satisfies ServiceCostProfileCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceCostProfileCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


