
# ExternalDependencyStatusUpdateRequest

Status change body — the transition is recorded in the event history and ``last_checked_at`` is stamped to now.

## Properties

Name | Type
------------ | -------------
`note` | string
`status` | string

## Example

```typescript
import type { ExternalDependencyStatusUpdateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "note": null,
  "status": null,
} satisfies ExternalDependencyStatusUpdateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ExternalDependencyStatusUpdateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


