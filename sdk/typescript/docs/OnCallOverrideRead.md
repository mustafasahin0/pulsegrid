
# OnCallOverrideRead


## Properties

Name | Type
------------ | -------------
`created_at` | Date
`ends_at` | Date
`id` | number
`reason` | string
`responder_email` | string
`responder_name` | string
`schedule_id` | number
`starts_at` | Date

## Example

```typescript
import type { OnCallOverrideRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "ends_at": null,
  "id": null,
  "reason": null,
  "responder_email": null,
  "responder_name": null,
  "schedule_id": null,
  "starts_at": null,
} satisfies OnCallOverrideRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OnCallOverrideRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


