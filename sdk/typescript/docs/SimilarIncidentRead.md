
# SimilarIncidentRead

One ranked \"similar incident\" hit with its match metadata.

## Properties

Name | Type
------------ | -------------
`incident` | [IncidentRead](IncidentRead.md)
`same_fingerprint` | boolean
`similarity` | number

## Example

```typescript
import type { SimilarIncidentRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "incident": null,
  "same_fingerprint": null,
  "similarity": null,
} satisfies SimilarIncidentRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as SimilarIncidentRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


