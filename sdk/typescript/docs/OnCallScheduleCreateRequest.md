
# OnCallScheduleCreateRequest


## Properties

Name | Type
------------ | -------------
`handoff_hour_utc` | number
`name` | string
`participants` | [Array&lt;OnCallParticipant&gt;](OnCallParticipant.md)
`rotation_type` | string
`timezone` | string

## Example

```typescript
import type { OnCallScheduleCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "handoff_hour_utc": null,
  "name": null,
  "participants": null,
  "rotation_type": null,
  "timezone": null,
} satisfies OnCallScheduleCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OnCallScheduleCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


