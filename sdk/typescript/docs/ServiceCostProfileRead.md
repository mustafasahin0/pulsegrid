
# ServiceCostProfileRead


## Properties

Name | Type
------------ | -------------
`affected_users_estimate` | number
`cost_per_minute_usd` | number
`created_at` | Date
`id` | number
`name` | string
`org_id` | number
`service_id` | number
`sla_penalty_per_hour_usd` | number

## Example

```typescript
import type { ServiceCostProfileRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "affected_users_estimate": null,
  "cost_per_minute_usd": null,
  "created_at": null,
  "id": null,
  "name": null,
  "org_id": null,
  "service_id": null,
  "sla_penalty_per_hour_usd": null,
} satisfies ServiceCostProfileRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceCostProfileRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


