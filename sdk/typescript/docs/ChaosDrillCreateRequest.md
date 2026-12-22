
# ChaosDrillCreateRequest

Plan a drill.  Only the planning parameters live here — the lifecycle fields (``status`` / ``started_at`` / ``ended_at`` / ``passed`` / ``outcome_notes``) are written exclusively by ``/start`` and ``/complete``, never from client input.

## Properties

Name | Type
------------ | -------------
`drill_type` | string
`hypothesis` | string
`name` | string
`service_id` | number

## Example

```typescript
import type { ChaosDrillCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "drill_type": null,
  "hypothesis": null,
  "name": null,
  "service_id": null,
} satisfies ChaosDrillCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ChaosDrillCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


