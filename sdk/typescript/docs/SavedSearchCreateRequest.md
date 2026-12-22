
# SavedSearchCreateRequest

Save the current search for later (personal to the caller).  ``entity_types`` defaults to the four browseable types (the same default as the column\'s server default); empty or unknown selections are rejected.

## Properties

Name | Type
------------ | -------------
`entity_types` | Array&lt;string&gt;
`name` | string
`query` | string

## Example

```typescript
import type { SavedSearchCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "entity_types": null,
  "name": null,
  "query": null,
} satisfies SavedSearchCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SavedSearchCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


