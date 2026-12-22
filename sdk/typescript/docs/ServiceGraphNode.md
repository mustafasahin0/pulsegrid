
# ServiceGraphNode

One node of the service graph.  ``dependencies`` / ``dependents`` are the outgoing / incoming edge endpoint ids; ``impacted_services`` lists the transitive dependents affected *right now* (non-empty only while the node is down or degraded).

## Properties

Name | Type
------------ | -------------
`dependencies` | Array&lt;number&gt;
`dependents` | Array&lt;number&gt;
`health` | [ServiceHealth](ServiceHealth.md)
`id` | number
`impacted_services` | Array&lt;number&gt;
`name` | string
`slug` | string
`tier` | string

## Example

```typescript
import type { ServiceGraphNode } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "dependencies": null,
  "dependents": null,
  "health": null,
  "id": null,
  "impacted_services": null,
  "name": null,
  "slug": null,
  "tier": null,
} satisfies ServiceGraphNode

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceGraphNode
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


