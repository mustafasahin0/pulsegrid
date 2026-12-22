
# MonitorDependencyGraph

``GET /monitor-dependencies/graph`` — org-scoped nodes + edges.  Nodes cover every monitor referenced by at least one edge (monitors with no dependencies are omitted — the graph shows the dependency structure, not the full monitor inventory).

## Properties

Name | Type
------------ | -------------
`edges` | [Array&lt;MonitorDependencyEdge&gt;](MonitorDependencyEdge.md)
`nodes` | [Array&lt;MonitorDependencyGraphNode&gt;](MonitorDependencyGraphNode.md)

## Example

```typescript
import type { MonitorDependencyGraph } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "edges": null,
  "nodes": null,
} satisfies MonitorDependencyGraph

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as MonitorDependencyGraph
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


