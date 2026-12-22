
# MonitorDependencyEdge

One directed edge: ``monitor_id`` depends on ``depends_on_monitor_id``.

## Properties

Name | Type
------------ | -------------
`depends_on_monitor_id` | number
`monitor_id` | number

## Example

```typescript
import type { MonitorDependencyEdge } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "depends_on_monitor_id": null,
  "monitor_id": null,
} satisfies MonitorDependencyEdge

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorDependencyEdge
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


