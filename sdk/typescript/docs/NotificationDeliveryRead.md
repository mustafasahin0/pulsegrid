
# NotificationDeliveryRead

One alert-channel notification attempt from the V14.2 ledger.

## Properties

Name | Type
------------ | -------------
`attempt` | number
`channel_id` | number
`channel_type` | string
`created_at` | Date
`error_message` | string
`event_type` | string
`group_id` | string
`id` | number
`incident_id` | number
`next_attempt_at` | Date
`org_id` | number
`payload_json` | string
`response_status` | number
`status` | string

## Example

```typescript
import type { NotificationDeliveryRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "attempt": null,
  "channel_id": null,
  "channel_type": null,
  "created_at": null,
  "error_message": null,
  "event_type": null,
  "group_id": null,
  "id": null,
  "incident_id": null,
  "next_attempt_at": null,
  "org_id": null,
  "payload_json": null,
  "response_status": null,
  "status": null,
} satisfies NotificationDeliveryRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as NotificationDeliveryRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


