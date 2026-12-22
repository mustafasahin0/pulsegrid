
# SearchTypeResults

Matches for one entity type (capped at 50 hits per type).

## Properties

Name | Type
------------ | -------------
`count` | number
`items` | [Array&lt;SearchResultItem&gt;](SearchResultItem.md)

## Example

```typescript
import type { SearchTypeResults } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "count": null,
  "items": null,
} satisfies SearchTypeResults

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SearchTypeResults
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


