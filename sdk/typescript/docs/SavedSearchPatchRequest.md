
# SavedSearchPatchRequest

Partial update — only the provided fields change.  Every column is NOT NULL, so an explicit null on any field is a client error.

## Properties

Name | Type
------------ | -------------
`entity_types` | Array&lt;string&gt;
`name` | string
`query` | string

## Example

```typescript
import type { SavedSearchPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "entity_types": null,
  "name": null,
  "query": null,
} satisfies SavedSearchPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SavedSearchPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


