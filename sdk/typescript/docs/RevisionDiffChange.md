
# RevisionDiffChange

One field that differs between two revisions.

## Properties

Name | Type
------------ | -------------
`field` | string
`from_value` | any
`to_value` | any

## Example

```typescript
import type { RevisionDiffChange } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "field": null,
  "from_value": null,
  "to_value": null,
} satisfies RevisionDiffChange

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as RevisionDiffChange
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


