
# ChaosDrillPatchRequest

Partial update — planning fields only.  Status transitions go through ``/start`` and ``/complete`` so ``started_at`` / ``ended_at`` / ``passed`` stay consistent with the lifecycle. ``service_id`` and ``hypothesis`` are nullable columns, so an explicit ``null`` clears them; ``name`` and ``drill_type`` are NOT NULL, so an explicit ``null`` is rejected.

## Properties

Name | Type
------------ | -------------
`drill_type` | string
`hypothesis` | string
`name` | string
`service_id` | number

## Example

```typescript
import type { ChaosDrillPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "drill_type": null,
  "hypothesis": null,
  "name": null,
  "service_id": null,
} satisfies ChaosDrillPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ChaosDrillPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


