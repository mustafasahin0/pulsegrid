
# RemediationRunRead


## Properties

Name | Type
------------ | -------------
`action_id` | number
`created_at` | Date
`duration_ms` | number
`error` | string
`id` | number
`incident_id` | number
`response_code` | number
`status` | string

## Example

```typescript
import type { RemediationRunRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action_id": null,
  "created_at": null,
  "duration_ms": null,
  "error": null,
  "id": null,
  "incident_id": null,
  "response_code": null,
  "status": null,
} satisfies RemediationRunRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RemediationRunRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


