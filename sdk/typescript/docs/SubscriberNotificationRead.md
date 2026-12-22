
# SubscriberNotificationRead

Broadcast log row with the joined subscriber/incident context.

## Properties

Name | Type
------------ | -------------
`attempts` | number
`channel` | string
`created_at` | Date
`delivered_at` | Date
`event_type` | string
`id` | number
`incident_id` | number
`incident_title` | string
`last_error` | string
`next_attempt_at` | Date
`status` | string
`subscriber_endpoint` | string
`subscriber_id` | number

## Example

```typescript
import type { SubscriberNotificationRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "attempts": null,
  "channel": null,
  "created_at": null,
  "delivered_at": null,
  "event_type": null,
  "id": null,
  "incident_id": null,
  "incident_title": null,
  "last_error": null,
  "next_attempt_at": null,
  "status": null,
  "subscriber_endpoint": null,
  "subscriber_id": null,
} satisfies SubscriberNotificationRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SubscriberNotificationRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


