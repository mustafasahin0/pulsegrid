
# WebhookDeliveryRead


## Properties

Name | Type
------------ | -------------
`attempt` | number
`delivered_at` | Date
`duration_ms` | number
`endpoint_id` | number
`error_message` | string
`event_type` | string
`group_id` | string
`id` | number
`next_attempt_at` | Date
`payload_json` | string
`response_status` | number
`status` | string
`success` | boolean

## Example

```typescript
import type { WebhookDeliveryRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "attempt": null,
  "delivered_at": null,
  "duration_ms": null,
  "endpoint_id": null,
  "error_message": null,
  "event_type": null,
  "group_id": null,
  "id": null,
  "next_attempt_at": null,
  "payload_json": null,
  "response_status": null,
  "status": null,
  "success": null,
} satisfies WebhookDeliveryRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as WebhookDeliveryRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


