
# ServiceGraphResponse

Nodes with computed health + edges + per-node downstream impact.

## Properties

Name | Type
------------ | -------------
`edges` | [Array&lt;ServiceGraphEdge&gt;](ServiceGraphEdge.md)
`nodes` | [Array&lt;ServiceGraphNode&gt;](ServiceGraphNode.md)

## Example

```typescript
import type { ServiceGraphResponse } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "edges": null,
  "nodes": null,
} satisfies ServiceGraphResponse

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ServiceGraphResponse
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


