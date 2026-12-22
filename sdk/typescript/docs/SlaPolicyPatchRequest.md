
# SlaPolicyPatchRequest

Partial update — only the targets change; ``severity`` identifies the policy and is not editable (both columns are NOT NULL, so an explicit null is a 422).

## Properties

Name | Type
------------ | -------------
`ack_target_minutes` | number
`resolve_target_minutes` | number

## Example

```typescript
import type { SlaPolicyPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "ack_target_minutes": null,
  "resolve_target_minutes": null,
} satisfies SlaPolicyPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SlaPolicyPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


