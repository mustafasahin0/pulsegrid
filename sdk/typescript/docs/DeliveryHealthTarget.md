
# DeliveryHealthTarget

Per-target delivery health for one window.

## Properties

Name | Type
------------ | -------------
`attempts` | number
`delivered` | number
`failed` | number
`last_delivered_at` | Date
`last_error` | string
`source` | string
`success_rate` | number
`target_id` | number
`target_label` | string

## Example

```typescript
import type { DeliveryHealthTarget } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "attempts": null,
  "delivered": null,
  "failed": null,
  "last_delivered_at": null,
  "last_error": null,
  "source": null,
  "success_rate": null,
  "target_id": null,
  "target_label": null,
} satisfies DeliveryHealthTarget

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DeliveryHealthTarget
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


