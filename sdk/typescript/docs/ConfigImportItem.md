
# ConfigImportItem

Per-item outcome of an import — one per payload monitor/SLO, in order.  ``error`` items are skipped (they never block the rest of the payload); ``detail`` explains why.

## Properties

Name | Type
------------ | -------------
`action` | string
`detail` | string
`kind` | string
`name` | string

## Example

```typescript
import type { ConfigImportItem } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action": null,
  "detail": null,
  "kind": null,
  "name": null,
} satisfies ConfigImportItem

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ConfigImportItem
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


