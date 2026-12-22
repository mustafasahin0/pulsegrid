
# AgentInvestigationDetailRead

Detail form: the same row plus the full trace and every proposal.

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
`proposed_actions` | [Array&lt;AgentProposedActionRead&gt;](AgentProposedActionRead.md)
`provider` | string
`root_cause_hypothesis` | string
`started_at` | Date
`status` | string
`step_count` | number
`steps` | [Array&lt;AgentInvestigationStepRead&gt;](AgentInvestigationStepRead.md)
`summary` | string
`triggered_by_user_id` | number

## Example

```typescript
import type { AgentInvestigationDetailRead } from '@pulsegrid/sdk'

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
  "proposed_actions": null,
  "provider": null,
  "root_cause_hypothesis": null,
  "started_at": null,
  "status": null,
  "step_count": null,
  "steps": null,
  "summary": null,
  "triggered_by_user_id": null,
} satisfies AgentInvestigationDetailRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as AgentInvestigationDetailRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


