
# OnCallScheduleRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`handoff_hour_utc` | number
`has_calendar_token` | boolean
`id` | number
`name` | string
`org_id` | number
`participants` | [Array&lt;OnCallParticipant&gt;](OnCallParticipant.md)
`rotation_type` | string
`timezone` | string

## Example

```typescript
import type { OnCallScheduleRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "handoff_hour_utc": null,
  "has_calendar_token": null,
  "id": null,
  "name": null,
  "org_id": null,
  "participants": null,
  "rotation_type": null,
  "timezone": null,
} satisfies OnCallScheduleRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OnCallScheduleRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


