
# AgentProposedActionRejectRequest

``POST /agent-proposed-actions/{action_id}/reject`` body.  ``reason`` is optional free text the decider supplies for the audit log and for the next reader of this trace. Length-capped like every other user-authored note field; it is stored verbatim and never interpreted.

## Properties

Name | Type
------------ | -------------
`reason` | string

## Example

```typescript
import type { AgentProposedActionRejectRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "reason": null,
} satisfies AgentProposedActionRejectRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AgentProposedActionRejectRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


