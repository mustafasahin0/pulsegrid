
# ProbeAgentUpdateRequest

Partial update — only the provided fields change.  ``name`` is a NOT NULL column and ``is_active`` is a defaulted NOT NULL column, so an explicit ``null`` on either is a client error and is rejected here (issue #156: the null used to fall through the handler\'s ``is not None`` guards to a misleading 200 no-op that still wrote an update audit row). Omitting a field remains the no-op path.

## Properties

Name | Type
------------ | -------------
`is_active` | boolean
`name` | string

## Example

```typescript
import type { ProbeAgentUpdateRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "is_active": null,
  "name": null,
} satisfies ProbeAgentUpdateRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as ProbeAgentUpdateRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


