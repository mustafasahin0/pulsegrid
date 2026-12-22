
# AgentInvestigationStepRead

One tool step of an investigation trace.  ``evidence`` is the parsed, **already-redacted** ``evidence_json`` (the model\'s ``evidence`` property), so a member-facing read never has to re-scrub it. ``status`` is ``completed``, ``skipped`` (precondition absent — e.g. a heartbeat incident has no monitor to inspect) or ``failed`` (the tool raised; the run continued).

## Properties

Name | Type
------------ | -------------
`created_at` | Date
`duration_ms` | number
`evidence` | { [key: string]: any; }
`id` | number
`investigation_id` | number
`org_id` | number
`status` | string
`step_order` | number
`summary` | string
`tool_name` | string

## Example

```typescript
import type { AgentInvestigationStepRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "created_at": null,
  "duration_ms": null,
  "evidence": null,
  "id": null,
  "investigation_id": null,
  "org_id": null,
  "status": null,
  "step_order": null,
  "summary": null,
  "tool_name": null,
} satisfies AgentInvestigationStepRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AgentInvestigationStepRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


