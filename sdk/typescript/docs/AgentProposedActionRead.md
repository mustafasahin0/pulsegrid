
# AgentProposedActionRead

A proposal awaiting (or carrying) a human decision.  ``status`` is ``pending`` until an ``owner``/``admin`` decides, then ``approved`` (executed — ``execution_result`` and ``executed_resource_id`` record what happened) or ``rejected``. ``failed`` marks an approval whose execution raised, which is deliberately distinguishable from a decline.

## Properties

Name | Type
------------ | -------------
`action_type` | string
`created_at` | Date
`decided_at` | Date
`decided_by_user_id` | number
`executed_resource_id` | number
`execution_result` | string
`id` | number
`investigation_id` | number
`org_id` | number
`payload` | { [key: string]: any; }
`rationale` | string
`status` | string
`title` | string

## Example

```typescript
import type { AgentProposedActionRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "action_type": null,
  "created_at": null,
  "decided_at": null,
  "decided_by_user_id": null,
  "executed_resource_id": null,
  "execution_result": null,
  "id": null,
  "investigation_id": null,
  "org_id": null,
  "payload": null,
  "rationale": null,
  "status": null,
  "title": null,
} satisfies AgentProposedActionRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AgentProposedActionRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


