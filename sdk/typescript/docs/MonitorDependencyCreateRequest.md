
# MonitorDependencyCreateRequest

Body of ``POST /monitors/{id}/dependencies``.  Self-dependencies, duplicate edges and edges that would close a cycle are rejected (422 / 409 / 422 — same contract as service dependencies).

## Properties

Name | Type
------------ | -------------
`depends_on_monitor_id` | number

## Example

```typescript
import type { MonitorDependencyCreateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "depends_on_monitor_id": null,
} satisfies MonitorDependencyCreateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorDependencyCreateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


