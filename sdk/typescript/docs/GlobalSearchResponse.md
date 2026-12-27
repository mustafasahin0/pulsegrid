
# GlobalSearchResponse


## Properties

Name | Type
------------ | -------------
`query` | string
`results` | { [key: string]: any | null; }
`total` | number

## Example

```typescript
import type { GlobalSearchResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "query": null,
  "results": null,
  "total": null,
} satisfies GlobalSearchResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as GlobalSearchResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


