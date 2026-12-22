
# OnCallOverrideCreateRequest


## Properties

Name | Type
------------ | -------------
`ends_at` | Date
`reason` | string
`responder_email` | string
`responder_name` | string
`starts_at` | Date

## Example

```typescript
import type { OnCallOverrideCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ends_at": null,
  "reason": null,
  "responder_email": null,
  "responder_name": null,
  "starts_at": null,
} satisfies OnCallOverrideCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as OnCallOverrideCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


