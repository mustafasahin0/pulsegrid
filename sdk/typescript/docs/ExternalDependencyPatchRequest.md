
# ExternalDependencyPatchRequest

Partial update. ``name`` / ``provider`` are NOT NULL columns, so an explicit null on them is a 422; ``status_url`` / ``last_note`` are nullable and may be cleared with an explicit null.

## Properties

Name | Type
------------ | -------------
`last_note` | string
`name` | string
`provider` | string
`status_url` | string

## Example

```typescript
import type { ExternalDependencyPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "last_note": null,
  "name": null,
  "provider": null,
  "status_url": null,
} satisfies ExternalDependencyPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ExternalDependencyPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


