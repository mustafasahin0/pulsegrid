
# AgentInvestigationRead

One triage run, list form.  ``provider`` is ``deterministic`` when the heuristic engine produced the synthesis and ``llm`` when a configured endpoint did; ``fallback_reason`` is a sanitized explanation of why an ``llm`` run degraded to the heuristic engine (never the key, never a raw exception string). ``step_count`` / ``pending_action_count`` let a list render without fetching the trace; the detail endpoint carries the rows themselves.

## Properties

Name | Type
------------ | -------------
`completed_at` | Date
`confidence_score` | number
`created_at` | Date
`fallback_reason` | string
`id` | number
`incident_id` | number
`incident_title` | string
`model_name` | string
`org_id` | number
`pending_action_count` | number
`provider` | string
`root_cause_hypothesis` | string
`started_at` | Date
`status` | string
`step_count` | number
`summary` | string
`triggered_by_user_id` | number

## Example

```typescript
import type { AgentInvestigationRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "completed_at": null,
  "confidence_score": null,
  "created_at": null,
  "fallback_reason": null,
  "id": null,
  "incident_id": null,
  "incident_title": null,
  "model_name": null,
  "org_id": null,
  "pending_action_count": null,
  "provider": null,
  "root_cause_hypothesis": null,
  "started_at": null,
  "status": null,
  "step_count": null,
  "summary": null,
  "triggered_by_user_id": null,
} satisfies AgentInvestigationRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AgentInvestigationRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


