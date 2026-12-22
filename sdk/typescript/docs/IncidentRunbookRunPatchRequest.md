
# IncidentRunbookRunPatchRequest

Check off / uncheck steps or flip the run\'s status.  Indices are validated against the runbook\'s current step count by the router (out of range → 422). Completing every step auto-flips the run to ``completed`` and stamps ``completed_at``.  Neither field can be cleared with null: both map to ``NOT NULL`` columns (``completed_steps_json`` and ``status``, ``models.py``) and neither is clearable by design. An explicit null is therefore a client error (422), not a silent 200 no-op — ``update_incident_runbook_run`` skips ``is not None`` fields, so without this guard the null would be ignored while still being audited as changed and returned as a success (#166). An empty ``completed_steps`` list is still valid and clears the checklist.

## Properties

Name | Type
------------ | -------------
`completed_steps` | Array&lt;number&gt;
`status` | string

## Example

```typescript
import type { IncidentRunbookRunPatchRequest } from '@pulsegrid/sdk'

// TODO: Update the object below with actual values
const example = {
  "completed_steps": null,
  "status": null,
} satisfies IncidentRunbookRunPatchRequest

console.log(example)

// Convert the instance to a JSON string
const exampleJSON: string = JSON.stringify(example)
console.log(exampleJSON)

// Parse the JSON string back to an object
const exampleParsed = JSON.parse(exampleJSON) as IncidentRunbookRunPatchRequest
console.log(exampleParsed)
```

[[Back to top]](#) [[Back to API list]](../README.md#api-endpoints) [[Back to Model list]](../README.md#models) [[Back to README]](../README.md)


