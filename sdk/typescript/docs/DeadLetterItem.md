
# DeadLetterItem

One dead-lettered logical delivery across all sources (V14.4).

## Properties

Name | Type
------------ | -------------
`attempt` | number
`channel_id` | number
`delivery_id` | number
`endpoint_id` | number
`error_message` | string
`event_type` | string
`occurred_at` | Date
`source` | string
`status` | string
`subscriber_id` | number
`target_label` | string

## Example

```typescript
import type { DeadLetterItem } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "attempt": null,
  "channel_id": null,
  "delivery_id": null,
  "endpoint_id": null,
  "error_message": null,
  "event_type": null,
  "occurred_at": null,
  "source": null,
  "status": null,
  "subscriber_id": null,
  "target_label": null,
} satisfies DeadLetterItem

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DeadLetterItem
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


