
# MonitorGroupPatchRequest

Partial update — omitted fields are untouched. ``description`` can be cleared with null; ``name``, ``slug`` and ``color`` cannot (all three are NOT NULL columns on ``MonitorGroup`` — #133 added ``name`` to the guard, which previously covered only ``slug`` and ``color``).

## Properties

Name | Type
------------ | -------------
`color` | string
`description` | string
`name` | string
`slug` | string

## Example

```typescript
import type { MonitorGroupPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "color": null,
  "description": null,
  "name": null,
  "slug": null,
} satisfies MonitorGroupPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorGroupPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


