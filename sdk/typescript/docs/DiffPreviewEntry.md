
# DiffPreviewEntry


## Properties

Name | Type
------------ | -------------
`after` | any
`before` | any
`field` | string
`kind` | string
`name` | string

## Example

```typescript
import type { DiffPreviewEntry } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "after": null,
  "before": null,
  "field": null,
  "kind": null,
  "name": null,
} satisfies DiffPreviewEntry

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as DiffPreviewEntry
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


