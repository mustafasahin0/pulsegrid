
# IncidentRunbookRunRead

One runbook run on an incident, with the runbook\'s live step list.  ``completed_steps`` are indices into ``steps``; the router validates them against the runbook\'s current step count on every write.

## Properties

Name | Type
------------ | -------------
`completed_at` | Date
`completed_steps` | Array&lt;number&gt;
`id` | number
`incident_id` | number
`runbook_id` | number
`runbook_name` | string
`started_at` | Date
`status` | string
`steps` | [Array&lt;RunbookStep&gt;](RunbookStep.md)

## Example

```typescript
import type { IncidentRunbookRunRead } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "completed_at": null,
  "completed_steps": null,
  "id": null,
  "incident_id": null,
  "runbook_id": null,
  "runbook_name": null,
  "started_at": null,
  "status": null,
  "steps": null,
} satisfies IncidentRunbookRunRead

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentRunbookRunRead
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


